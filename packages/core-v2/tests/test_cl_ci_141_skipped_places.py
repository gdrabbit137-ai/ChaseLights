"""CL-CI-141 — a place the evaluator cannot evaluate must be NAMED.

CI run #79, step 「Run batch evaluation」, published

    {"status": "PASS", "places": 458, "opportunities": 720, "failures": 1, ...}

One place had silently disappeared: `failures` carried only a coordinate, the
place row was simply absent from `places`, and the log never named it. Step 10
then failed with `the artifact carries 459 places (got 458)` and the same code
against the same shards returns 459/0 locally — the drop is a per-place
transient, and a transient that is not named cannot be reproduced.

This file pins the contract that makes the next drop self-explaining:

  (a) a place whose fetch/shard fails is reported with a reason, lands in
      `skipped_places`, and the OTHER places still evaluate (run stays PASS);
  (b) an all-good run emits `skipped_places: []`;
  (c) a bundle carrying a non-empty `skipped_places` validates against
      `specs/v2/schema/evaluation-bundle-v0.2.0.schema.json` (the schema is
      the half a previous ticket forgot — the field must be declared there);
  (d) the identity `place_count + len(skipped_places) == scope` holds;
  (e) ALL places of one region failing is a hard failure, not a thin bundle.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import jsonschema

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(spec)
sys.modules["evaluate_batch"] = eb
spec.loader.exec_module(eb)

SCHEMA = ROOT / "specs/v2/schema/evaluation-bundle-v0.2.0.schema.json"
BUNDLE = ROOT / "apps/web-v2/evaluations-latest.json"
OPPORTUNITIES_DIR = ROOT / "data/v2/opportunities"
HOURS = 168


def available(value):
    return {"value": value, "state": "AVAILABLE", "reason_code": None}


def stub_artifact(lat, lon):
    """A 168 h provider artifact with every core cell available."""
    start = datetime(2026, 11, 26, 0, 0, tzinfo=timezone.utc)
    hours = []
    for index in range(HOURS):
        hours.append({
            "valid_at_utc": (start + timedelta(hours=index))
            .strftime("%Y-%m-%dT%H:%M:%SZ"),
            "values": {
                "temperature_2m": available(18.0),
                "dew_point_2m": available(12.0),
                "relative_humidity_2m": available(70.0),
                "relative_humidity_925hpa": available(70.0),
                "relative_humidity_850hpa": available(60.0),
                "cloud_cover_low": available(20.0),
                "cloud_cover_mid": available(20.0),
                "cloud_cover_high": available(10.0),
                "cloud_cover_total": available(30.0),
                "cloud_cover_mid_and_high": available(30.0),
                "wind_speed_10m": available(2.0),
                "wind_speed_850hpa": available(3.0),
                "visibility": available(24.0),
                "precipitation": available(0.0),
                "precipitation_probability": available(0.0),
                "aod_550nm": available(0.1),
                "temperature_delta_850_925_c": available(1.0),
                "lcl_height_m_agl": available(900.0),
            }})
    return {
        "adapter_version": "open-meteo-batch-0.1", "provider": "open-meteo",
        "place_coordinate": {"latitude": lat, "longitude": lon},
        "grid": {"latitude": lat, "longitude": lon, "elevation_m": 100.0},
        "retrieved_at_utc": "2026-11-26T00:00:00Z",
        "sources": [
            {"source_url": "stub://forecast", "source_sha256": "0" * 64,
             "kind": "forecast", "fields": []},
            {"source_url": "stub://air-quality", "source_sha256": "0" * 64,
             "kind": "air_quality", "fields": []}],
        "freshness_policy": {}, "notes": {},
        "hours": hours,
    }


def load_docs(place_ids):
    """Real opportunity docs for the given place ids (one contract each)."""
    docs = []
    for place_id in place_ids:
        for path in sorted(OPPORTUNITIES_DIR.glob(f"{place_id}-P*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            contract = doc.get("condition_contract") or {}
            if not contract.get("genre_template"):
                continue
            if doc.get("lifecycle_status") == "retired":
                continue
            if eb.coordinate_of(doc) is None:
                continue
            docs.append(doc)
            break
        else:  # pragma: no cover - fixture guard
            raise AssertionError(f"no evaluable contracted doc for {place_id}")
    return docs


class SkippedPlacesTests(unittest.TestCase):
    """Drive the real main() with a stubbed provider (no network)."""

    PLACES = ("tw-001", "tw-002")

    def run_main(self, docs, failing_place_ids):
        scratch = Path(tempfile.mkdtemp(prefix="cl-ci-141-"))
        docs_by_place = {doc["place_id"]: doc for doc in docs}

        def fake_fetch(lat, lon, forecast_hours):
            self.assertEqual(forecast_hours, HOURS)
            for place_id in failing_place_ids:
                coord = eb.coordinate_of(docs_by_place[place_id])
                if (round(coord[0], 4), round(coord[1], 4)) == (round(lat, 4),
                                                                round(lon, 4)):
                    raise eb.adapter.FetchFailure("HTTP_502")
            return stub_artifact(lat, lon)

        def fake_fetch_places(coords, forecast_hours):
            # CL-CI-143: main() fetches a CHUNK per request. The batch contract
            # is "one outcome per coordinate", so a failed place is returned as
            # its own FetchFailure instead of aborting the whole chunk.
            outcomes = []
            for lat, lon in coords:
                try:
                    outcomes.append(fake_fetch(lat, lon, forecast_hours))
                except eb.adapter.FetchFailure as failure:
                    outcomes.append(failure)
            return outcomes

        out = scratch / "bundle.json"
        argv = ["evaluate_batch.py", "--forecast-hours", str(HOURS),
                "--out", str(out), "--archive", str(scratch / "archive"),
                "--details-dir", str(scratch / "details")]
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(eb, "load_contracted", lambda: docs), \
                mock.patch.object(eb.adapter, "fetch_places",
                                  fake_fetch_places), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(stderr):
            status = eb.main()
        bundle = json.loads(out.read_text(encoding="utf-8"))
        return status, bundle, stdout.getvalue(), stderr.getvalue()

    # (a) + (d): one place drops, is NAMED, the others still evaluate.
    def test_fetch_failure_is_named_and_other_places_still_evaluate(self):
        docs = load_docs(self.PLACES)
        status, bundle, stdout, _ = self.run_main(docs, {"tw-002"})

        self.assertEqual(status, 0, "one named drop must not fail the run (§3)")
        published = {p["place_id"] for p in bundle["places"]}
        self.assertIn("tw-001", published, "the healthy place still evaluates")
        self.assertNotIn("tw-002", published)

        self.assertEqual(bundle["skipped_places"],
                         [{"place_id": "tw-002", "reason": "FETCH_FAILED"}])
        # the log NAMES the id and the reason — the whole ticket
        self.assertIn(
            "SKIPPED_PLACE id=tw-002 reason=FETCH_FAILED detail=HTTP_502",
            stdout)
        # `failures` stays in the summary, and the list rides beside it
        summary = json.loads([line for line in stdout.splitlines()
                              if line.startswith("{")][-1])
        self.assertEqual(summary["failures"], 1)
        self.assertEqual(summary["skipped_places"],
                         [{"place_id": "tw-002", "reason": "FETCH_FAILED"}])
        self.assertEqual(summary["status"], "PASS")

        # (d) the identity: nothing vanished unnamed.
        self.assertEqual(bundle["place_count"] + len(bundle["skipped_places"]),
                         len(docs))

    # (b) an all-good run says so explicitly.
    def test_all_good_run_emits_empty_skipped_places(self):
        docs = load_docs(self.PLACES)
        status, bundle, stdout, _ = self.run_main(docs, set())
        self.assertEqual(status, 0)
        self.assertEqual(bundle["skipped_places"], [])
        self.assertEqual(len({p["place_id"] for p in bundle["places"]}), 2)
        self.assertNotIn("SKIPPED_PLACE", stdout,
                         "a clean run prints no drop lines")
        self.assertEqual(bundle["place_count"] + len(bundle["skipped_places"]),
                         len(docs))

    # (c) the schema half: a non-empty list is legal AND typed.
    def test_bundle_with_skipped_places_validates_against_schema(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertIn("skipped_places", schema["properties"],
                      "the bundle schema must DECLARE the new top-level field "
                      "(additionalProperties: false rejects it otherwise)")
        item = (schema["properties"]["skipped_places"]["items"])
        self.assertEqual(sorted(item.get("required") or []),
                         ["place_id", "reason"])
        self.assertFalse(item.get("additionalProperties", True),
                         "the skip entry stays strict: id + reason only")

        docs = load_docs(self.PLACES)
        _, bundle, _, _ = self.run_main(docs, {"tw-002"})
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(bundle))
        self.assertFalse(errors, errors[:3])

        # an empty list is equally valid (all-good run)
        good = json.loads(json.dumps(bundle))
        good["skipped_places"] = []
        self.assertFalse(list(
            jsonschema.Draft202012Validator(schema).iter_errors(good)))

        # …and malformed entries are rejected
        bad = json.loads(json.dumps(bundle))
        bad["skipped_places"] = [{"place_id": "tw-002"}]
        self.assertTrue(list(
            jsonschema.Draft202012Validator(schema).iter_errors(bad)),
            "a skip entry without a reason must be rejected")
        bad = json.loads(json.dumps(bundle))
        bad["skipped_places"] = [{"place_id": "tw-002", "reason": "FETCH_FAILED",
                                  "why": "an undeclared key"}]
        self.assertTrue(list(
            jsonschema.Draft202012Validator(schema).iter_errors(bad)),
            "an undeclared key in a skip entry must be rejected")

    # (e) §3 second half: a whole region gone is a hard failure.
    def test_every_place_of_one_region_failing_is_a_hard_failure(self):
        docs = load_docs(self.PLACES)
        status, bundle, stdout, stderr = self.run_main(
            docs, {"tw-001", "tw-002"})
        self.assertEqual(status, 1, "a dead region must fail the run")
        self.assertEqual({e["place_id"] for e in bundle["skipped_places"]},
                         {"tw-001", "tw-002"})
        summary = json.loads([line for line in stdout.splitlines()
                              if line.startswith("{")][-1])
        self.assertEqual(summary["status"], "FAIL")
        self.assertEqual(summary["dropped_regions"], ["tw"])
        self.assertIn("EVALUATION_REGION_DEAD", stderr)
        self.assertEqual(bundle["place_count"], 0)

    def test_reason_mapping_separates_shard_from_transport(self):
        self.assertEqual(eb.skip_reason_for_failure("HTTP_404"), "SHARD_STALE")
        self.assertEqual(eb.skip_reason_for_failure("NOT_JSON"), "SHARD_STALE")
        self.assertEqual(eb.skip_reason_for_failure("EMPTY_HOURS"),
                         "NO_FORECAST")
        self.assertEqual(eb.skip_reason_for_failure("HTTP_502"), "FETCH_FAILED")
        self.assertEqual(eb.skip_reason_for_failure("TRANSPORT_TIMEOUT"),
                         "FETCH_FAILED")


if __name__ == "__main__":
    unittest.main()
