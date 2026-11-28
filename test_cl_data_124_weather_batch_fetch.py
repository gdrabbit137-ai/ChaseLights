"""CL-DATA-124: weather refresh must survive Open-Meteo 429 rate limiting.

Offline only — every provider hop is replaced by a fake transport, so these
tests never spend quota and never touch the network.

What is pinned:
  * batching: N Places cost ceil(N / chunk) HTTP calls, not N, and each
    response element is split back to the Place whose coordinate produced it;
  * retry: 429/5xx are retried with 6/12/24 s jittered backoff, Retry-After
    wins when the provider sends one, and other 4xx still fail fast;
  * pacing: a token bucket spaces consecutive requests;
  * failure policy: a Place that stays missing is skipped, the run exits 0
    while coverage is at or above the floor, and exits non-zero with the
    missing ids named when it is not;
  * a skipped Place keeps its previous shard BYTE-IDENTICAL, so its
    `updated_at` never claims a refresh that did not happen.
"""
import email.message
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import analyze_weather
import fetch_data


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def _http_error(code, retry_after=None):
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(
        "https://api.open-meteo.com/v1/forecast", code, "provider error", headers, io.BytesIO(b"")
    )


class _FakeTransport:
    """Replays a scripted list of payloads/errors; records every URL."""

    def __init__(self, script):
        self.script = list(script)
        self.urls = []

    def __call__(self, req, timeout=None):
        self.urls.append(req.full_url)
        if not self.script:
            raise AssertionError("unexpected extra provider request")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return _FakeResponse(item)


class _WeatherTestBase(unittest.TestCase):
    def setUp(self):
        self._saved = (
            fetch_data._HTTP_OPEN,
            fetch_data._SLEEP,
            fetch_data.WEATHER_REQUESTS_PER_SECOND,
            fetch_data.WEATHER_BATCH_SIZE,
            dict(fetch_data._WEATHER_RESPONSE_CACHE),
        )
        self.sleeps = []
        fetch_data._SLEEP = self.sleeps.append
        fetch_data._WEATHER_RESPONSE_CACHE.clear()
        fetch_data.WEATHER_REQUESTS_PER_SECOND = 0
        # Keep jitter deterministic so backoff windows can be asserted.
        patcher = mock.patch.object(fetch_data.random, "uniform", lambda low, high: 0.0)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        (
            fetch_data._HTTP_OPEN,
            fetch_data._SLEEP,
            fetch_data.WEATHER_REQUESTS_PER_SECOND,
            fetch_data.WEATHER_BATCH_SIZE,
            cached,
        ) = self._saved
        fetch_data._WEATHER_RESPONSE_CACHE.clear()
        fetch_data._WEATHER_RESPONSE_CACHE.update(cached)

    def use(self, script):
        transport = _FakeTransport(script)
        fetch_data._HTTP_OPEN = transport
        return transport


def _spot(spot_id, lat, lon, elevation=1200.0):
    return {
        "spot_id": spot_id,
        "name_i18n": {"zh-TW": spot_id},
        "lat": lat,
        "lon": lon,
        "elevation": elevation,
    }


def _weather_payload(lat, lon, token):
    """Provider-shaped payload; `token` stands in for the weather itself."""
    return {
        "latitude": lat,
        "longitude": lon,
        "timezone": "Asia/Taipei",
        "utc_offset_seconds": 28800,
        "elevation": 1200.0,
        "hourly": {"time": [1, 2, 3], "temperature_2m": [token, token, token]},
        "daily": {"sunrise": [1], "sunset": [2]},
    }


def _split_lists(url):
    query = url.split("?", 1)[1]
    fields = {}
    for part in query.split("&"):
        key, _, value = part.partition("=")
        fields.setdefault(key, []).append(value)
    return fields["latitude"][0].split(","), fields["longitude"][0].split(",")


class RetryBackoffTests(_WeatherTestBase):
    def test_429_twice_then_200_retries_and_succeeds(self):
        transport = self.use([_http_error(429), _http_error(429), {"ok": 1}])

        payload = fetch_data._request_json("https://api.open-meteo.com/v1/forecast?x=1")

        self.assertEqual(payload, {"ok": 1})
        self.assertEqual(len(transport.urls), 3)
        self.assertEqual(len(self.sleeps), 2)
        self.assertAlmostEqual(self.sleeps[0], 6.0)
        self.assertAlmostEqual(self.sleeps[1], 12.0)

    def test_retry_after_header_overrides_the_backoff_schedule(self):
        self.use([_http_error(429, retry_after=3), {"ok": 1}])

        fetch_data._request_json("https://api.open-meteo.com/v1/forecast?x=1")

        self.assertEqual(self.sleeps, [3.0])

    def test_5xx_is_retried_but_other_4xx_fails_fast(self):
        transport = self.use([_http_error(503), {"ok": 1}])
        self.assertEqual(fetch_data._request_json("https://x/y"), {"ok": 1})
        self.assertEqual(len(transport.urls), 2)

        transport = self.use([_http_error(400)])
        with self.assertRaises(urllib.error.HTTPError):
            fetch_data._request_json("https://x/y")
        self.assertEqual(len(transport.urls), 1)
        self.assertEqual(self.sleeps, [6.0])

    def test_exhausted_retries_raise_the_last_429(self):
        self.use([_http_error(429), _http_error(429), _http_error(429)])
        with self.assertRaises(urllib.error.HTTPError) as caught:
            fetch_data._request_json("https://x/y")
        self.assertEqual(caught.exception.code, 429)
        self.assertEqual(len(self.sleeps), 2)

    def test_pacing_spaces_consecutive_requests(self):
        fetch_data.WEATHER_REQUESTS_PER_SECOND = 2.0
        fetch_data._LAST_WEATHER_REQUEST_AT[0] = 0.0
        transport = self.use([{"ok": 1}, {"ok": 2}])

        fetch_data._request_json("https://x/1")
        fetch_data._request_json("https://x/2")

        self.assertEqual(len(transport.urls), 2)
        self.assertEqual(len(self.sleeps), 1)
        self.assertGreater(self.sleeps[0], 0.0)
        self.assertLessEqual(self.sleeps[0], 0.5)


class BatchingTests(_WeatherTestBase):
    def test_request_count_is_ceil_n_over_chunk(self):
        spots = [_spot(f"p-{i}", 23.0 + i * 0.01, 120.0 + i * 0.01) for i in range(57)]

        def responder(req, timeout=None):
            lats, lons = _split_lists(req.full_url)
            return _FakeResponse(
                [
                    _weather_payload(float(lat), float(lon), f"token-{lat}")
                    for lat, lon in zip(lats, lons)
                ]
            )

        fetch_data._HTTP_OPEN = responder
        stats = fetch_data.prefetch_weather_batches(spots, chunk_size=20, log=lambda *_: None)

        self.assertEqual(stats["requests"], 3)  # ceil(57 / 20)
        self.assertEqual(stats["requests"], -(-len(spots) // 20))
        self.assertEqual(stats["cached"], 57)
        self.assertEqual(stats["failed_spot_ids"], [])
        self.assertEqual(len(fetch_data._WEATHER_RESPONSE_CACHE), 57)

    def test_each_batched_row_lands_on_its_own_spot(self):
        spots = [_spot(f"p-{i}", 23.0 + i * 0.01, 120.0 + i * 0.01) for i in range(6)]

        def responder(req, timeout=None):
            lats, lons = _split_lists(req.full_url)
            return _FakeResponse(
                [
                    _weather_payload(float(lat), float(lon), f"token-{lat}")
                    for lat, lon in zip(lats, lons)
                ]
            )

        fetch_data._HTTP_OPEN = responder
        fetch_data.prefetch_weather_batches(spots, chunk_size=25, log=lambda *_: None)

        for spot in spots:
            row = fetch_data._WEATHER_RESPONSE_CACHE[fetch_data._weather_cache_key(spot)]
            self.assertEqual(row["hourly"]["temperature_2m"][0], f"token-{float(spot['lat']):.6f}")
            self.assertAlmostEqual(row["latitude"], spot["lat"])

    def test_misaligned_row_is_dropped_not_attributed_to_a_neighbour(self):
        spots = [_spot("p-a", 23.0, 120.0), _spot("p-b", 25.0, 121.0)]

        # Both rows echo coordinates that are nowhere near the request.
        payload = [
            _weather_payload(23.0, 120.0, "A"),
            _weather_payload(48.0, 11.0, "foreign"),
        ]
        fetch_data._HTTP_OPEN = self.use([payload])

        stats = fetch_data.prefetch_weather_batches(spots, chunk_size=2, log=lambda *_: None)

        self.assertEqual(stats["failed_spot_ids"], ["p-b"])
        self.assertEqual(stats["cached"], 1)
        self.assertNotIn(fetch_data._weather_cache_key(spots[1]), fetch_data._WEATHER_RESPONSE_CACHE)

    def test_length_mismatch_fails_the_chunk_without_raising(self):
        spots = [_spot("p-a", 23.0, 120.0), _spot("p-b", 25.0, 121.0)]
        fetch_data._HTTP_OPEN = self.use([[_weather_payload(23.0, 120.0, "A")]])

        stats = fetch_data.prefetch_weather_batches(spots, chunk_size=2, log=lambda *_: None)

        self.assertEqual(stats["failed_spot_ids"], ["p-a", "p-b"])
        self.assertEqual(stats["cached"], 0)
        self.assertEqual(fetch_data._WEATHER_RESPONSE_CACHE, {})

    def test_batched_url_carries_one_elevation_per_coordinate(self):
        spots = [_spot("p-a", 23.0, 120.0, 100.0), _spot("p-b", 24.0, 121.0, 250.5)]
        url = fetch_data.build_batched_forecast_url(spots)
        self.assertIn("latitude=23.000000,24.000000", url)
        self.assertIn("longitude=120.000000,121.000000", url)
        self.assertIn("elevation=100.0,250.5", url)
        self.assertIn(f"forecast_hours={fetch_data.FORECAST_HOURS}", url)
        self.assertIn(f"models={fetch_data.OPEN_METEO_WEATHER_MODEL}", url)


class CoveragePolicyTests(unittest.TestCase):
    """Drives analyze_weather.main with a scripted per-Place analyzer."""

    REGION = "tw"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self._saved_cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self._saved_cwd)

    def _spots(self, count):
        return [
            {
                "spot_id": f"p-{i}",
                "name_i18n": {"zh-TW": f"p-{i}"},
                "lat": 23.0 + i * 0.01,
                "lon": 120.0 + i * 0.01,
                "elevation": 1200.0,
            }
            for i in range(count)
        ]

    def _write_previous(self, spot_id, updated_at="2026-11-27T21:02:00Z"):
        shard_dir = self.root / "weather_details" / self.REGION
        shard_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 10,
            "updated_at": updated_at,
            "region": self.REGION,
            "spot_id": spot_id,
            "data_stale": False,
            "spot": {"spot_id": spot_id, "hourly_forecast": []},
        }
        path = shard_dir / f"{spot_id}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def _run(self, spots, failures, floor=0.95):
        summary_rows, detail_rows = {}, {}

        def fake_analyze_spot(spot, kp_rows=None):
            spot_id = spot["spot_id"]
            if spot_id in failures:
                return None, None
            if spot_id not in summary_rows:
                summary_rows[spot_id] = {"spot_id": spot_id, "daily": []}
                detail_rows[spot_id] = {"spot_id": spot_id, "hourly_forecast": []}
            return dict(summary_rows[spot_id]), dict(detail_rows[spot_id])

        with mock.patch.object(analyze_weather, "_active_spots", return_value=spots), \
                mock.patch.object(analyze_weather, "analyze_spot", side_effect=fake_analyze_spot), \
                mock.patch.object(analyze_weather, "prefetch_weather_batches",
                                  return_value={"places": len(spots), "requests": 1, "cached": 0, "chunks": 1, "failed_spot_ids": []}), \
                mock.patch.object(analyze_weather, "fetch_noaa_kp", return_value={}), \
                mock.patch.object(analyze_weather, "fetch_noaa_kp_series", return_value=[]), \
                mock.patch.object(analyze_weather, "WEATHER_MIN_COVERAGE_FRACTION", floor), \
                mock.patch.object(analyze_weather.sys, "argv", ["analyze_weather.py", self.REGION]):
            analyze_weather.main()

    def test_one_failed_place_out_of_twenty_still_publishes(self):
        spots = self._spots(20)
        stale_shard = self._write_previous("p-0")
        before = stale_shard.read_bytes()
        summary_path = self.root / f"{self.REGION}_weather.json"
        summary_path.write_text(
            json.dumps({"spots": [{"spot_id": "p-0", "daily": []}]}), encoding="utf-8"
        )

        with mock.patch("builtins.print"):
            self._run(spots, failures={"p-0"})  # returns normally => exit 0

        published = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(published["total_spots"], 20)
        self.assertEqual(published["stale_spot_ids"], ["p-0"])
        written = list((self.root / "weather_details" / self.REGION).glob("*.json"))
        self.assertEqual(len(written), 20)
        for shard in written:
            if shard.name == "p-0.json":
                continue
            self.assertEqual(json.loads(shard.read_text(encoding="utf-8"))["updated_at"],
                             published["updated_at"])

    def test_skipped_place_keeps_its_previous_shard_byte_identical(self):
        spots = self._spots(20)
        stale_shard = self._write_previous("p-0")
        before = stale_shard.read_bytes()
        (self.root / f"{self.REGION}_weather.json").write_text(
            json.dumps({"spots": [{"spot_id": "p-0", "daily": []}]}), encoding="utf-8"
        )

        with mock.patch("builtins.print"):
            self._run(spots, failures={"p-0"})

        self.assertEqual(stale_shard.read_bytes(), before)
        self.assertEqual(
            json.loads(stale_shard.read_text(encoding="utf-8"))["updated_at"],
            "2026-11-27T21:02:00Z",
        )

    def test_coverage_below_floor_exits_nonzero_and_names_missing_places(self):
        spots = self._spots(20)
        # 4 of 20 places (80%) have no data and no previous shard.
        failures = {"p-16", "p-17", "p-18", "p-19"}

        with mock.patch("builtins.print"):
            with self.assertRaises(SystemExit) as caught:
                self._run(spots, failures=failures)

        message = str(caught.exception.code)
        self.assertIn("WEATHER_COVERAGE_FLOOR", message)
        for spot_id in sorted(failures):
            self.assertIn(spot_id, message)
        self.assertFalse((self.root / f"{self.REGION}_weather.json").exists())
        self.assertFalse((self.root / "weather_details").exists())

    def test_floor_is_met_exactly_at_the_documented_fraction(self):
        spots = self._spots(20)
        (self.root / f"{self.REGION}_weather.json").write_text(
            json.dumps({"spots": [{"spot_id": "p-0", "daily": []}]}), encoding="utf-8"
        )
        self._write_previous("p-0")

        with mock.patch("builtins.print"):
            self._run(spots, failures={"p-0"})  # 19/20 == 0.95 exactly

        self.assertTrue((self.root / f"{self.REGION}_weather.json").exists())


class CacheWiringTests(_WeatherTestBase):
    def test_single_place_fetch_reuses_the_batched_payload(self):
        spot = _spot("p-a", 23.0, 120.0)
        transport = self.use([[_weather_payload(23.0, 120.0, "A")]])

        fetch_data.prefetch_weather_batches([spot], chunk_size=5, log=lambda *_: None)
        raw = fetch_data._fetch_weather_response(spot)

        self.assertEqual(raw["hourly"]["temperature_2m"][0], "A")
        self.assertEqual(len(transport.urls), 1, "per-Place path must not re-request a cached row")


class WorkflowWiringTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parent
        self.text = (root / ".github" / "workflows" / "update_weather.yml").read_text(encoding="utf-8")

    def test_region_step_runs_under_a_paced_batched_budget(self):
        self.assertIn('WEATHER_BATCH_SIZE: "25"', self.text)
        self.assertIn('WEATHER_REQUESTS_PER_SECOND: "1.0"', self.text)
        self.assertIn('WEATHER_MIN_COVERAGE_FRACTION: "0.95"', self.text)

    def test_region_step_attempts_every_region_and_still_fails_the_job(self):
        self.assertIn("for region in tw jp us; do", self.text)
        self.assertIn("python -u analyze_weather.py \"${region}\"", self.text)
        self.assertIn('exit "${status}"', self.text)


if __name__ == "__main__":
    unittest.main()
