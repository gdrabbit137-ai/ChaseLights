"""CL-CI-143: evaluate_batch fetches Open-Meteo data in ~25-coordinate batches.

Offline only — every provider hop is a fake transport, so these tests never
spend quota and never touch the network.

What is pinned:
  * batching: N coordinate groups cost ceil(N / BATCH_SIZE) forecast requests
    (plus the same number of air-quality requests), each carrying 25..30
    coordinates at most;
  * index mapping: a response element that cannot be trusted fails ONLY its own
    coordinate — a middle failure never shifts its neighbours' weather;
  * count mismatch: a response whose element count does not match the request
    is refused, and the chunk is bisected until the offending coordinate is
    isolated (never a neighbour's payload handed to a place);
  * single-place fallback: fetch_place still works on its own, and
    fetch_places([one]) produces the SAME artifact;
  * regression: the batch path and the single path produce identical cells for
    the same coordinate and the same provider payload.
"""
import hashlib
import json
import sys
import urllib.error
import urllib.parse
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in (str(ROOT / "packages/core-v2"), str(ROOT / "packages/models-v2"),
              str(ROOT)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from adapters import open_meteo_batch as adapter  # noqa: E402

HOURS = 24
START = 1764547200  # 2026-12-01T00:00:00Z, an exact hour


def _forecast_payload(lat, lon, seed=0.0):
    """Provider-shaped single-location forecast response."""
    times = [START + 3600 * i for i in range(HOURS)]
    hourly = {"time": times}
    for offset, field in enumerate(adapter.FORECAST_FIELDS):
        hourly[field] = [round(seed + offset + i * 0.5, 3) for i in range(HOURS)]
    return {
        "latitude": round(lat, 2), "longitude": round(lon, 2),
        "elevation": 500.0, "timezone": "GMT", "utc_offset_seconds": 0,
        "hourly_units": {"time": "unixtime"},
        "hourly": hourly,
    }


def _aq_payload(lat, lon, seed=0.0):
    times = [datetime.fromtimestamp(START + 3600 * i, timezone.utc)
             .strftime("%Y-%m-%dT%H:00") for i in range(HOURS)]
    return {
        "latitude": round(lat, 2), "longitude": round(lon, 2),
        "hourly": {"time": times,
                   "aerosol_optical_depth": [round(seed + 0.1, 3)] * HOURS},
    }


def _seed(lat, lon):
    return round((lat * 7.0 + lon * 13.0) % 5.0, 3)


class _FakeResponse:
    def __init__(self, payload):
        self.status = 200
        self._body = json.dumps(payload).encode("utf-8")

    def read(self, limit=None):
        return self._body if limit is None else self._body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


class _Transport:
    """Answers a batched request the way Open-Meteo does: a LIST in order.

    `mutate(rows, kind)` may corrupt the rows to script a provider defect; it
    returns the rows actually sent back.
    """

    def __init__(self, mutate=None):
        self.urls = []
        self.mutate = mutate

    def __call__(self, request, timeout=None):
        url = request.full_url
        self.urls.append(url)
        parsed = urllib.parse.urlparse(url)
        fields = urllib.parse.parse_qs(parsed.query)
        lats = [float(v) for v in fields["latitude"][0].split(",")]
        lons = [float(v) for v in fields["longitude"][0].split(",")]
        assert len(lats) == len(lons), (lats, lons)
        kind = "aq" if "air-quality" in parsed.netloc else "forecast"
        rows = []
        for lat, lon in zip(lats, lons):
            # Seeded from the COORDINATE, so the same place answers identically
            # whether it travels alone or inside a batch.
            seed = _seed(lat, lon)
            rows.append(_aq_payload(lat, lon, seed) if kind == "aq"
                        else _forecast_payload(lat, lon, seed))
        if self.mutate is not None:
            rows = self.mutate(rows, kind)
        return _FakeResponse(rows if len(rows) != 1 else rows[0])

    def forecast_urls(self):
        return [u for u in self.urls if "air-quality" not in u]

    def aq_urls(self):
        return [u for u in self.urls if "air-quality" in u]


class _FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 1, 6, 30, 0, tzinfo=timezone.utc)


def _without_digests(artifact):
    """The artifact minus its provider digests.

    source_sha256 differs BY CONSTRUCTION between the paths: the single-place
    path digests the raw body, the batch path digests this location's element
    of the multi-location body (a standalone body does not exist there). The
    digest is provenance, never an evaluation input — the cells, grid and
    source URLs must be identical, and that is what the regression asserts.
    """
    clone = json.loads(json.dumps(artifact))
    for source in clone["sources"]:
        source.pop("source_sha256", None)
    return clone


def _coords(count):
    return [(24.0 + 0.37 * i, 120.0 + 0.53 * i) for i in range(count)]


class _Base(unittest.TestCase):
    def setUp(self):
        self._saved_datetime = adapter.datetime
        adapter.datetime = _FrozenDatetime
        self.addCleanup(lambda: setattr(adapter, "datetime", self._saved_datetime))

    def use(self, mutate=None):
        transport = _Transport(mutate)
        patcher = mock.patch.object(adapter.urllib.request, "urlopen", transport)
        patcher.start()
        self.addCleanup(patcher.stop)
        return transport


class BatchSplittingTests(_Base):
    def test_sixty_places_cost_three_requests_of_at_most_thirty(self):
        transport = self.use()

        results = adapter.fetch_places(_coords(60), HOURS)

        self.assertEqual(len(results), 60)
        self.assertTrue(all(isinstance(r, dict) for r in results))
        self.assertEqual(len(transport.forecast_urls()), 3)
        self.assertEqual(len(transport.aq_urls()), 3)
        sizes = []
        for url in transport.forecast_urls():
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            sizes.append(len(query["latitude"][0].split(",")))
        self.assertEqual(sizes, [25, 25, 10])
        self.assertTrue(all(1 <= size <= 30 for size in sizes))
        # The hourly variable list of a batched request is the single-place one.
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(transport.forecast_urls()[0]).query)
        self.assertEqual(query["hourly"][0].split(","), adapter.FORECAST_FIELDS)

    def test_round_trip_count_is_chunks_not_places(self):
        transport = self.use()

        adapter.fetch_places(_coords(459), HOURS)

        total = len(transport.urls)
        self.assertEqual(total, 2 * -(-459 // adapter.BATCH_SIZE))
        self.assertLess(total, 459)


class FailureIsolationTests(_Base):
    def test_middle_coordinate_failure_skips_only_that_place(self):
        def mutate(rows, kind):
            if kind == "forecast" and len(rows) >= 3:
                rows = list(rows)
                rows[1] = {}  # provider shipped no hourly block for the middle
            return rows

        transport = self.use(mutate)
        coords = _coords(3)

        results = adapter.fetch_places(coords, HOURS)

        self.assertIsInstance(results[1], adapter.FetchFailure)
        self.assertIn("INVALID_LOCATION_ENTRY", str(results[1]))
        for index in (0, 2):
            self.assertIsInstance(results[index], dict)
            self.assertEqual(results[index]["place_coordinate"],
                             {"latitude": coords[index][0],
                              "longitude": coords[index][1]})
        # Place 0 carries place 0's payload, place 2 carries place 2's.
        for index in (0, 2):
            lat, lon = coords[index]
            self.assertEqual(
                results[index]["hours"][0]["values"]["temperature_2m"]["value"],
                _seed(lat, lon))
        # The chunk itself succeeded, so no extra round trip was spent: the
        # bad element is dropped in place, never re-fetched place by place.
        self.assertEqual(len(transport.forecast_urls()), 1)

    def test_impossible_coordinate_echo_is_refused_for_that_place_only(self):
        def mutate(rows, kind):
            if kind == "forecast" and len(rows) >= 3:
                rows = list(rows)
                rows[1] = dict(rows[1], latitude=rows[1]["latitude"] + 12.0)
            return rows

        self.use(mutate)
        results = adapter.fetch_places(_coords(3), HOURS)

        self.assertIsInstance(results[1], adapter.FetchFailure)
        self.assertIn("COORDINATE_DRIFT", str(results[1]))
        self.assertIsInstance(results[0], dict)
        self.assertIsInstance(results[2], dict)

    def test_count_mismatch_guard_bisects_and_never_mislabels(self):
        def mutate(rows, kind):
            return rows[:-1]  # always one element short

        transport = self.use(mutate)

        results = adapter.fetch_places(_coords(4), HOURS)

        self.assertTrue(all(isinstance(r, adapter.FetchFailure) for r in results),
                        results)
        self.assertTrue(any("COUNT_MISMATCH" in str(r) for r in results))
        # Bisection reaches single coordinates; it never returns an artifact.
        sizes = [len(urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
                     ["latitude"][0].split(",")) for u in transport.forecast_urls()]
        self.assertEqual(sizes[:1], [4])
        self.assertIn(1, sizes)


class ProviderWideFailureTests(_Base):
    """A failing PROVIDER is never split into more requests."""

    def test_5xx_fails_the_whole_chunk_without_bisecting(self):
        def boom(request, timeout=None):
            transport.urls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 503, "unavailable",
                                        None, None)

        transport = _Transport()
        self.use()
        with mock.patch.object(adapter.urllib.request, "urlopen", boom), \
                mock.patch.object(adapter.time, "sleep", lambda *_: None):
            results = adapter.fetch_places(_coords(5), HOURS)

        self.assertTrue(all(isinstance(r, adapter.FetchFailure) for r in results))
        self.assertTrue(all("HTTP_503" in str(r) for r in results))
        # Three transport attempts for ONE chunk: no per-place fan-out.
        self.assertEqual(len(transport.urls), 3)


class RejectedCoordinateTests(_Base):
    """A 4xx caused by ONE coordinate is isolated by bisection."""

    def test_one_rejected_coordinate_fails_alone(self):
        bad = 2

        def picky(request, timeout=None):
            transport.urls.append(request.full_url)
            query = urllib.parse.parse_qs(urllib.parse.urlparse(request.full_url).query)
            lats = query["latitude"][0].split(",")
            if any(abs(float(v) - _coords(4)[bad][0]) < 1e-6 for v in lats):
                raise urllib.error.HTTPError(request.full_url, 400,
                                             "bad coordinate", None, None)
            build = (_aq_payload if "air-quality" in request.full_url
                     else _forecast_payload)
            rows = [build(float(a), float(b), _seed(float(a), float(b)))
                    for a, b in zip(lats, query["longitude"][0].split(","))]
            return _FakeResponse(rows if len(rows) != 1 else rows[0])

        transport = _Transport()
        self.use()
        with mock.patch.object(adapter.urllib.request, "urlopen", picky), \
                mock.patch.object(adapter.time, "sleep", lambda *_: None):
            results = adapter.fetch_places(_coords(4), HOURS)

        self.assertIsInstance(results[bad], adapter.FetchFailure)
        self.assertIn("HTTP_400", str(results[bad]))
        for index in (0, 1, 3):
            self.assertIsInstance(results[index], dict)
        # The AQ endpoint is untouched by the forecast rejection: only the
        # surviving coordinates are asked for, in one request.
        self.assertEqual(len([u for u in transport.urls if "air-quality" in u]), 1)


class SinglePlaceFallbackTests(_Base):
    def test_fetch_place_still_works_alone(self):
        transport = self.use()

        artifact = adapter.fetch_place(24.15, 120.68, HOURS)

        self.assertEqual(len(transport.urls), 2)
        self.assertEqual(len(artifact["hours"]), HOURS)
        self.assertEqual(artifact["sources"][0]["kind"], "forecast")
        self.assertIn("latitude=24.150000", artifact["sources"][0]["source_url"])

    def test_fetch_places_of_one_matches_fetch_place(self):
        self.use()
        single = adapter.fetch_place(24.15, 120.68, HOURS)

        batched = adapter.fetch_places([(24.15, 120.68)], HOURS)

        self.assertEqual(len(batched), 1)
        self.assertEqual(_without_digests(batched[0]), _without_digests(single))
        self.assertEqual(batched[0]["sources"][0]["source_url"],
                         single["sources"][0]["source_url"])


class BatchMatchesSingleTests(_Base):
    """The byte-identity regression: same payload, same cells, either path."""

    def test_batch_and_single_produce_identical_cells(self):
        self.use()
        coords = [(24.15, 120.68), (35.68, 139.69), (47.60, -122.33)]

        single = [adapter.fetch_place(lat, lon, HOURS) for lat, lon in coords]
        batched = adapter.fetch_places(coords, HOURS)

        self.assertEqual(json.dumps([_without_digests(a) for a in batched],
                                     sort_keys=True),
                         json.dumps([_without_digests(a) for a in single],
                                     sort_keys=True))
        for before, after in zip(single, batched):
            self.assertEqual(before["hours"], after["hours"])
            self.assertEqual(before["grid"], after["grid"])
            self.assertEqual(before["sources"][0]["source_url"],
                             after["sources"][0]["source_url"])
            self.assertEqual(before["sources"][1]["source_url"],
                             after["sources"][1]["source_url"])
            self.assertEqual(
                hashlib.sha256(json.dumps(before["hours"], sort_keys=True)
                               .encode("utf-8")).hexdigest(),
                hashlib.sha256(json.dumps(after["hours"], sort_keys=True)
                               .encode("utf-8")).hexdigest())

    def test_hourly_variable_list_is_the_single_place_list(self):
        transport = self.use()
        adapter.fetch_places(_coords(2), HOURS)
        params = adapter._batched_params(adapter._forecast_params,
                                         _coords(2), HOURS)

        self.assertEqual(params["hourly"], ",".join(adapter.FORECAST_FIELDS))
        self.assertEqual(params["wind_speed_unit"], "ms")
        self.assertEqual(params["temperature_unit"], "celsius")
        self.assertEqual(params["precipitation_unit"], "mm")
        self.assertEqual(params["cell_selection"], "land")
        self.assertTrue(transport.forecast_urls())


if __name__ == "__main__":
    unittest.main()
