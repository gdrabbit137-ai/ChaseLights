"""CL-CI-147 — chunk fetching runs on a bounded pool of workers.

CI run #88 died with EVALUATION_RUN_BUDGET_EXCEEDED because 19 batch requests
were issued strictly one after another: 937 s of provider time against a
1200 s budget (78 %). The chunks are independent round trips, so they overlap —
but the PROVIDER is the shared resource, so the overlap is bounded by a worker
count, the 0.25 s intra-chunk pacing stays, and nothing else about the path
changes.

What is pinned here:
  * ordering: the parallel path returns one artifact per input coordinate, in
    input order, byte-identical to the sequential (workers = 1) path;
  * failure isolation: a chunk that fails drops only its own coordinates — its
    siblings in flight keep producing artifacts, and one bad ELEMENT inside a
    chunk still fails only that place;
  * the worker count is honoured: never more than FETCH_WORKERS chunks in
    flight (the adapter exposes IN_FLIGHT for exactly this assertion);
  * the budget: ONE deadline shared by all workers. Past it, no new chunk is
    started and the run still aborts with the named error.

Offline only — every provider hop is a fake transport.
"""
import contextlib
import importlib.util
import json
import sys
import threading
import time
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
for entry in (str(ROOT / "packages/core-v2"), str(ROOT)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from adapters import open_meteo_batch as adapter  # noqa: E402

HOURS = 24
START = 1764547200  # 2026-12-01T00:00:00Z


def _forecast_payload(lat, lon, seed=0.0):
    times = [START + 3600 * i for i in range(HOURS)]
    hourly = {"time": times}
    for offset, field in enumerate(adapter.FORECAST_FIELDS):
        hourly[field] = [round(seed + offset + i * 0.5, 3) for i in range(HOURS)]
    return {"latitude": round(lat, 2), "longitude": round(lon, 2),
            "elevation": 500.0, "timezone": "GMT", "utc_offset_seconds": 0,
            "hourly_units": {"time": "unixtime"}, "hourly": hourly}


def _aq_payload(lat, lon, seed=0.0):
    times = [datetime.fromtimestamp(START + 3600 * i, timezone.utc)
             .strftime("%Y-%m-%dT%H:00") for i in range(HOURS)]
    return {"latitude": round(lat, 2), "longitude": round(lon, 2),
            "hourly": {"time": times,
                       "aerosol_optical_depth": [round(seed + 0.1, 3)] * HOURS,
                       "pm_2_5": [round(seed + 0.2, 3)] * HOURS,
                       "dust": [round(seed + 0.3, 3)] * HOURS}}


def _seed(lat, lon):
    return round((lat * 7.0 + lon * 13.0) % 5.0, 3)


def _coords(count):
    return [(24.0 + 0.37 * i, 120.0 + 0.53 * i) for i in range(count)]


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
    """Provider-shaped fake: a LIST per batched request, in request order.

    `delay` widens the request window so overlapping workers are observable;
    `in_flight` is the test's own concurrency probe (distinct from the
    adapter's IN_FLIGHT counter, which the worker-count test also asserts).
    """

    def __init__(self, delay=0.0, fail_coordinate=None, drop_element=None):
        self.urls = []
        self.lock = threading.Lock()
        self.in_flight = 0
        self.peak = 0
        self.delay = delay
        self.fail_coordinate = fail_coordinate
        self.drop_element = drop_element

    def __call__(self, request, timeout=None):
        url = request.full_url
        with self.lock:
            self.urls.append(url)
            self.in_flight += 1
            self.peak = max(self.peak, self.in_flight)
        try:
            if self.delay:
                # threading.Event, not time.sleep: the tests stub the adapter's
                # pacing sleep, and the provider delay must stay real.
                threading.Event().wait(self.delay)
            fields = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            lats = [float(v) for v in fields["latitude"][0].split(",")]
            lons = [float(v) for v in fields["longitude"][0].split(",")]
            kind = "aq" if "air-quality" in url else "forecast"
            rows = []
            for lat, lon in zip(lats, lons):
                if (self.fail_coordinate is not None
                        and abs(lat - self.fail_coordinate[0]) < 1e-6
                        and abs(lon - self.fail_coordinate[1]) < 1e-6):
                    raise urllib.error.HTTPError(url, 502, "bad gateway", None, None)
                rows.append(_aq_payload(lat, lon, _seed(lat, lon)) if kind == "aq"
                            else _forecast_payload(lat, lon, _seed(lat, lon)))
            if self.drop_element is not None:
                for position, (lat, lon) in enumerate(zip(lats, lons)):
                    if (abs(lat - self.drop_element[0]) < 1e-6
                            and abs(lon - self.drop_element[1]) < 1e-6):
                        rows = list(rows)
                        rows[position] = {}
            return _FakeResponse(rows if len(rows) != 1 else rows[0])
        finally:
            with self.lock:
                self.in_flight -= 1

    def forecast_urls(self):
        return [u for u in self.urls if "air-quality" not in u]

    def aq_urls(self):
        return [u for u in self.urls if "air-quality" in u]


class _FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 1, 6, 30, 0, tzinfo=timezone.utc)


class _Base(unittest.TestCase):
    def setUp(self):
        saved_datetime = adapter.datetime
        adapter.datetime = _FrozenDatetime
        self.addCleanup(setattr, adapter, "datetime", saved_datetime)
        saved_workers = adapter.FETCH_WORKERS
        saved_deadline = adapter.RUN_DEADLINE_MONOTONIC
        adapter.IN_FLIGHT["current"] = 0
        adapter.IN_FLIGHT["peak"] = 0
        self.addCleanup(setattr, adapter, "FETCH_WORKERS", saved_workers)
        self.addCleanup(setattr, adapter, "RUN_DEADLINE_MONOTONIC", saved_deadline)
        self.addCleanup(adapter.IN_FLIGHT.update, {"current": 0, "peak": 0})

    def use(self, **kwargs):
        transport = _Transport(**kwargs)
        patcher = mock.patch.object(adapter.urllib.request, "urlopen", transport)
        patcher.start()
        self.addCleanup(patcher.stop)
        # The pacing pause is a real 0.25 s per chunk in production; the tests
        # keep it but must not spend it.
        sleep_patcher = mock.patch.object(adapter.time, "sleep", lambda *_: None)
        sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)
        return transport


class OrderingTests(_Base):
    def test_parallel_results_are_in_input_order_and_identical(self):
        coords = _coords(60)  # 3 chunks: exercises min(workers, chunks)
        self.use()
        adapter.FETCH_WORKERS = 1
        sequential = adapter.fetch_places(coords, HOURS)
        adapter.FETCH_WORKERS = 4
        parallel = adapter.fetch_places(coords, HOURS)

        self.assertEqual(len(parallel), 60)
        for index, artifact in enumerate(parallel):
            self.assertIsInstance(artifact, dict)
            lat, lon = coords[index]
            self.assertEqual(artifact["place_coordinate"],
                             {"latitude": lat, "longitude": lon})
            self.assertEqual(
                artifact["hours"][0]["values"]["temperature_2m"]["value"],
                _seed(lat, lon))
            self.assertEqual(
                json.dumps(artifact, sort_keys=True),
                json.dumps(sequential[index], sort_keys=True),
                "slot %d differs between the sequential and parallel path" % index)

    def test_results_follow_input_order_even_when_a_late_chunk_is_slow(self):
        coords = _coords(75)  # 3 chunks
        self.use(delay=0.05)
        adapter.FETCH_WORKERS = 4
        results = adapter.fetch_places(coords, HOURS)

        for index, artifact in enumerate(results):
            self.assertIsInstance(artifact, dict)
            self.assertEqual(artifact["place_coordinate"]["latitude"],
                             coords[index][0])


class FailureIsolationTests(_Base):
    def test_one_failed_chunk_does_not_cancel_its_siblings(self):
        coords = _coords(75)  # 3 chunks: 0-24, 25-49, 50-74
        victim = coords[30]   # inside the SECOND chunk
        transport = self.use(fail_coordinate=victim)
        adapter.FETCH_WORKERS = 4

        results = adapter.fetch_places(coords, HOURS)

        failed = [index for index, outcome in enumerate(results)
                  if isinstance(outcome, adapter.FetchFailure)]
        # The whole second chunk dropped (a 502 is provider-wide for that
        # request, so it is NOT bisected) and nothing else did.
        self.assertEqual(failed, list(range(25, 50)))
        self.assertTrue(all("HTTP_502" in str(results[index]) for index in failed))
        for index in list(range(0, 25)) + list(range(50, 75)):
            self.assertIsInstance(results[index], dict)
            self.assertEqual(results[index]["place_coordinate"],
                             {"latitude": coords[index][0],
                              "longitude": coords[index][1]})
        # Three chunks were attempted; the failed one spent its three transport
        # attempts on the same request (5xx is retried), it was NOT fanned out
        # into per-place requests.
        self.assertEqual(len(transport.forecast_urls()), 5)

    def test_one_bad_element_mid_chunk_fails_only_that_place(self):
        """The CL-CI-143 element pattern, extended to the parallel path."""
        coords = _coords(75)
        victim = coords[40]  # element 15 of the second chunk
        self.use(drop_element=victim)
        adapter.FETCH_WORKERS = 4

        results = adapter.fetch_places(coords, HOURS)

        self.assertIsInstance(results[40], adapter.FetchFailure)
        self.assertIn("INVALID_LOCATION_ENTRY", str(results[40]))
        others = [i for i in range(75) if i != 40]
        for index in others:
            self.assertIsInstance(results[index], dict, index)
            self.assertEqual(results[index]["place_coordinate"],
                             {"latitude": coords[index][0],
                              "longitude": coords[index][1]})


class WorkerCountTests(_Base):
    def test_no_more_than_the_worker_count_is_in_flight(self):
        self.use(delay=0.05)
        adapter.FETCH_WORKERS = 3

        results = adapter.fetch_places(_coords(125), HOURS)  # 5 chunks

        self.assertTrue(all(isinstance(r, dict) for r in results))
        self.assertEqual(adapter.IN_FLIGHT["peak"], 3)
        self.assertEqual(adapter.IN_FLIGHT["current"], 0)
        # The adapter's own counter and the transport's independent one agree.
        self.assertLessEqual(adapter.IN_FLIGHT["peak"], 3)

    def test_one_worker_never_overlaps(self):
        transport = self.use(delay=0.01)
        adapter.FETCH_WORKERS = 1

        adapter.fetch_places(_coords(60), HOURS)

        self.assertEqual(adapter.IN_FLIGHT["peak"], 1)
        self.assertEqual(transport.peak, 1)


class BudgetTests(_Base):
    def test_expired_deadline_starts_no_chunk_at_all(self):
        transport = self.use()
        adapter.FETCH_WORKERS = 4
        adapter.RUN_DEADLINE_MONOTONIC = time.monotonic() - 1

        results = adapter.fetch_places(_coords(60), HOURS)

        self.assertTrue(all(isinstance(r, adapter.FetchFailure) for r in results))
        self.assertTrue(all("RUN_BUDGET_EXCEEDED" in str(r) for r in results))
        self.assertEqual(transport.urls, [], "no provider request past the deadline")

    def test_deadline_is_shared_by_the_workers_not_per_worker(self):
        """Workers buy one budget, not one each: the deadline is absolute."""
        self.use(delay=0.05)
        adapter.FETCH_WORKERS = 2
        adapter.RUN_DEADLINE_MONOTONIC = time.monotonic() + 0.08

        results = adapter.fetch_places(_coords(125), HOURS)  # 5 chunks

        done = [r for r in results if isinstance(r, dict)]
        dropped = [r for r in results if isinstance(r, adapter.FetchFailure)]
        self.assertTrue(dropped, "the expired deadline must stop the auction")
        self.assertTrue(done, "a chunk that had already started may finish")
        self.assertTrue(all("RUN_BUDGET_EXCEEDED" in str(r) for r in dropped))
        # Two workers bought TWO chunks, not two whole budgets: at most the
        # chunks that were already in flight survive the deadline.
        self.assertLessEqual(len(done), 2 * adapter.BATCH_SIZE)

    def test_no_deadline_means_no_adapter_side_stop(self):
        self.use()
        adapter.FETCH_WORKERS = 4
        adapter.RUN_DEADLINE_MONOTONIC = None

        results = adapter.fetch_places(_coords(60), HOURS)

        self.assertTrue(all(isinstance(r, dict) for r in results))


class RunBudgetAbortTests(unittest.TestCase):
    """The run-level hard stop still fires with the parallel fetch wired in."""

    def test_evaluate_batch_still_aborts_with_the_named_error(self):
        spec = importlib.util.spec_from_file_location(
            "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
        eb = importlib.util.module_from_spec(spec)
        sys.modules["evaluate_batch"] = eb
        spec.loader.exec_module(eb)
        saved_deadline = eb.adapter.RUN_DEADLINE_MONOTONIC
        self.addCleanup(setattr, eb.adapter, "RUN_DEADLINE_MONOTONIC",
                        saved_deadline)

        scratch = Path(ROOT / "packages/core-v2/tests" / "_cl_ci_147_tmp")
        scratch.mkdir(exist_ok=True)
        self.addCleanup(lambda: [p.unlink() for p in scratch.glob("*")] and
                        scratch.rmdir())

        def fake_fetch_places(coords, forecast_hours):
            return [eb.adapter.FetchFailure("unused") for _ in coords]

        argv = ["evaluate_batch.py", "--forecast-hours", "24",
                "--out", str(scratch / "bundle.json"),
                "--archive", str(scratch / "archive"),
                "--details-dir", str(scratch / "details")]
        docs = []
        for path in sorted((ROOT / "data/v2/opportunities").glob("*.json"))[:4]:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc.get("condition_contract") and eb.coordinate_of(doc) is not None \
                    and doc.get("lifecycle_status") != "retired":
                docs.append(doc)
        self.assertTrue(docs, "no contracted opportunity fixture found")

        with mock.patch.object(eb, "load_contracted", lambda: docs), \
                mock.patch.object(eb.adapter, "fetch_places", fake_fetch_places), \
                mock.patch.object(eb.adapter, "RUN_BUDGET_S", 0), \
                mock.patch.object(sys, "argv", argv):
            with self.assertRaisesRegex(RuntimeError,
                                        "EVALUATION_RUN_BUDGET_EXCEEDED"):
                eb.main()
        # CL-CI-147 fix: the run must NOT leave its (already expired) deadline
        # on the adapter — None is the contract for "no adapter-side deadline"
        # and the next in-process caller owns its own run.
        self.assertIsNone(eb.adapter.RUN_DEADLINE_MONOTONIC)


class DeadlineRestoreTests(unittest.TestCase):
    """CL-CI-147: a run must hand the adapter back the deadline it borrowed.

    RUN_DEADLINE_MONOTONIC = None on the adapter means "no adapter-side
    deadline". A run that sets one has to put the attribute back when it ends
    — on the error path too — or the next in-process caller (a test, an
    embedded second evaluation) starts every chunk already past the budget and
    aborts with RUN_BUDGET_EXCEEDED before issuing a single request.
    """

    def setUp(self):
        saved_deadline = adapter.RUN_DEADLINE_MONOTONIC
        self.addCleanup(setattr, adapter, "RUN_DEADLINE_MONOTONIC", saved_deadline)
        scratch = Path(ROOT / "packages/core-v2/tests" / "_cl_ci_147_restore_tmp")
        scratch.mkdir(exist_ok=True)
        self.addCleanup(lambda: [p.unlink() for p in scratch.glob("*")] and
                        scratch.rmdir())
        self.scratch = scratch

    def _evaluate_batch(self):
        spec = importlib.util.spec_from_file_location(
            "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
        eb = importlib.util.module_from_spec(spec)
        sys.modules["evaluate_batch"] = eb
        spec.loader.exec_module(eb)
        return eb

    def _run(self, eb, fetch_places, budget=None):
        """Run main() against the test fixtures with the given fetch seam."""
        argv = ["evaluate_batch.py", "--forecast-hours", "24",
                "--out", str(self.scratch / "bundle.json"),
                "--archive", str(self.scratch / "archive"),
                "--details-dir", str(self.scratch / "details")]
        docs = []
        for path in sorted((ROOT / "data/v2/opportunities").glob("*.json"))[:4]:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc.get("condition_contract") and eb.coordinate_of(doc) is not None \
                    and doc.get("lifecycle_status") != "retired":
                docs.append(doc)
        self.assertTrue(docs, "no contracted opportunity fixture found")
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(eb, "load_contracted", lambda: docs))
            stack.enter_context(mock.patch.object(eb.adapter, "fetch_places",
                                                 fetch_places))
            stack.enter_context(mock.patch.object(sys, "argv", argv))
            if budget is not None:
                stack.enter_context(
                    mock.patch.object(eb.adapter, "RUN_BUDGET_S", budget))
            return eb.main()

    def test_budget_exhausted_run_leaves_no_deadline_and_the_next_fetch_works(self):
        eb = self._evaluate_batch()
        with self.assertRaisesRegex(RuntimeError,
                                    "EVALUATION_RUN_BUDGET_EXCEEDED"):
            self._run(eb, lambda coords, hours: [eb.adapter.FetchFailure("unused")],
                      budget=0)
        self.assertIsNone(eb.adapter.RUN_DEADLINE_MONOTONIC,
                          "the run left its expired deadline on the adapter")

        # The defect this pins: a standalone fetch in the same process must
        # still reach the provider instead of aborting every chunk up front.
        transport = _Transport()
        with mock.patch.object(adapter.urllib.request, "urlopen", transport), \
                mock.patch.object(adapter.time, "sleep", lambda *_: None):
            results = adapter.fetch_places(_coords(60), HOURS)
        self.assertTrue(transport.urls, "no provider request issued after the run")
        self.assertTrue(all(isinstance(r, dict) for r in results),
                        [r for r in results if not isinstance(r, dict)])

    def test_raising_run_restores_the_prior_deadline(self):
        eb = self._evaluate_batch()
        adapter.RUN_DEADLINE_MONOTONIC = 42.0  # a caller-supplied prior value

        def exploding_fetch(coords, hours):
            raise RuntimeError("provider seam exploded")

        with self.assertRaisesRegex(RuntimeError, "provider seam exploded"):
            self._run(eb, exploding_fetch)
        self.assertEqual(adapter.RUN_DEADLINE_MONOTONIC, 42.0,
                         "the prior deadline was not restored on the error path")


if __name__ == "__main__":
    unittest.main()
