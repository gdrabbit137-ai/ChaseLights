"""CL-PHYS-06: a waterfall's flow level is a category (○ 可拍 at `low`), and
golden_hour_window stops being REQUIRED for the waterfall genre.

Defect (tw-151 內洞國家森林遊樂區, real 459-place / 721-opportunity run): the
waterfall genre vetoed waterfall subjects on two conditions that do not govern
waterfalls. All 19 evaluated hours were UNFAVORABLE on
  * `river_flow_state = low` (REQUIRED, every hour) — derived from a trailing
    72 h precipitation sum < 5 mm; and
  * `golden_hour_window = unsatisfied` (REQUIRED, every hour except
    16:35–17:00).
內洞 is a spring-fed stream that runs all year: a dry November thins the water,
it does not stop the fall. Gating it on rainfall is the same class of error as
gating a city night on cirrus (CL-PHYS-05).

Owner ruling (CL-PHYS-06), implemented through the EXISTING CL-PHYS-05 marginal
machinery — no second state machine:
  1. `river_flow_state`: `low` -> ○ 可拍 (marginal, GUIDANCE_SATISFIED, tier
     capped below recommend); `mid`/`high` -> ✓ 推薦 (they already PASS). Only
     an explicit dry/closed level, if one ever exists, may exclude. The band is
     CATEGORICAL (the clause is operator "none" / threshold None and the cell
     value is a level string), so it is an explicit extension of the one band
     table, not a numeric key.
  2. `golden_hour_window` is demoted to QUALITY (BONUS) for waterfall only:
     waterfalls prefer soft diffuse light, and the hard golden gate left 內洞
     only 16:35–17:00. The REQUIRED gates stay daylight_subject_window
     (sun >= -6°) and venue_hours_policy.
  3. Because pinned contracts cannot be edited, the demotion is a runtime
     re-gate in the evaluator; the template already carries the same shape, and
     the two are tested for parity.

Every fixture is a fixed coordinate + fixed UTC instants with a stubbed
provider: no live clock, no network, no provider run.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(spec)
sys.modules["evaluate_batch"] = eb
spec.loader.exec_module(eb)

TEMPLATE_DIR = ROOT / "data/v2/templates"
LOCAL = timezone(timedelta(hours=8))
# 2026-11-28 08:00 local through 2026-11-30 08:00 local (fixed instants).
START = datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)
HOURS = 48


def available(value):
    return {"value": value, "state": "AVAILABLE", "reason_code": None}


def weather(vis=31.0, precip=0.0, low=0.0, mid=0.0, high=0.0, total=0.0):
    """The ticket's measured cells: trailing-72h rain 0 mm, low cloud 0 %,
    visibility 31 km."""
    return {
        "temperature_2m": available(21.0),
        "dew_point_2m": available(16.0),
        "relative_humidity_2m": available(70.0),
        "cloud_cover_low": available(low),
        "cloud_cover_mid": available(mid),
        "cloud_cover_high": available(high),
        "cloud_cover_total": available(total),
        "cloud_cover_mid_and_high": available(max(mid, high)),
        "wind_speed_10m": available(2.0),
        "visibility": available(vis),
        "precipitation": available(precip),
        "precipitation_probability": available(0.0),
        "relative_humidity_925hpa": available(70.0),
        "relative_humidity_850hpa": available(60.0),
        "wind_speed_850hpa": available(3.0),
        "aod_550nm": available(0.17),
    }


def artifact(lat, lon, values):
    rows = [{"valid_at_utc": (START + timedelta(hours=i))
             .strftime("%Y-%m-%dT%H:%M:%SZ"), "values": dict(values)}
            for i in range(HOURS)]
    return {
        "adapter_version": "open-meteo-batch-0.1", "provider": "open-meteo",
        "place_coordinate": {"latitude": lat, "longitude": lon},
        "grid": {"latitude": round(lat, 2), "longitude": round(lon, 2),
                 "elevation_m": 300.0},
        "retrieved_at_utc": START.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [
            {"source_url": "stub://forecast", "source_sha256": "0" * 64,
             "kind": "forecast", "fields": []},
            {"source_url": "stub://air-quality", "source_sha256": "0" * 64,
             "kind": "air_quality", "fields": []}],
        "freshness_policy": {}, "notes": {}, "hours": rows,
    }


_RUNS = {}


def run_place(place_id, values, trailing_mm=None, golden_required=False):
    """Evaluate one place through evaluate_batch.main() with a stub provider.

    `trailing_mm` is the stubbed trailing-72h hourly precipitation series
    (default: 72 zeros -> river_flow_state `low`). `golden_required` reshapes
    the loaded contract's golden_hour_window clause to REQUIRED, i.e. the
    legacy/pinned shape the re-gate has to repair.
    """
    trailing = tuple(trailing_mm if trailing_mm is not None else [0.0] * 72)
    key = (place_id, tuple(sorted((name, cell.get("value"))
                                  for name, cell in values.items())),
           trailing, golden_required)
    if key in _RUNS:
        return _RUNS[key]
    docs = eb.load_contracted()
    doc = next(d for d in docs if d["place_id"] == place_id)
    coordinate = eb.coordinate_of(doc)
    assert coordinate is not None, place_id
    lat, lon = coordinate[0], coordinate[1]
    scratch = Path(tempfile.mkdtemp(prefix=f"cl-phys06-{place_id}-"))

    def fake_fetch(lat_, lon_, forecast_hours):
        return artifact(lat, lon, values)

    def fake_docs():
        if not golden_required:
            return docs
        out = []
        for d in docs:
            if d["place_id"] != place_id:
                out.append(d)
                continue
            d = json.loads(json.dumps(d))
            for c in (d.get("condition_contract") or {}).get("conditions") or []:
                if c.get("metric") == "golden_hour_window":
                    c["role"] = "REQUIRED"
                    c["condition_tier"] = "MAIN"
            out.append(d)
        return out

    out = scratch / "bundle.json"
    details_dir = scratch / "details"
    argv = ["evaluate_batch.py", "--forecast-hours", str(HOURS),
            "--only-place-id", place_id, "--out", str(out),
            "--archive", str(scratch / "archive"),
            "--details-dir", str(details_dir)]
    with mock.patch.object(eb.adapter, "fetch_places",
                           lambda coords, hours: [fake_fetch(lat, lon, hours) for lat, lon in coords]), \
            mock.patch.object(eb.adapter, "fetch_trailing_precipitation",
                              lambda *a, **k: (list(trailing), "stub://past",
                                               "0" * 64)), \
            mock.patch.object(eb, "load_contracted", fake_docs), \
            mock.patch.object(sys, "argv", argv):
        eb.main()
    bundle = json.loads(out.read_text(encoding="utf-8"))
    detail_file = next(details_dir.glob("*.json"))
    _RUNS[key] = (bundle, json.loads(detail_file.read_text(encoding="utf-8")))
    return _RUNS[key]


def opportunity(bundle, oid):
    return next(o for place in bundle["places"] for o in place["opportunities"]
                if o["opportunity_id"] == oid)


def day(opp, iso_date):
    return next(d for d in opp["days"] if d["local_date"] == iso_date)


def detail_hour(details, oid, iso_date, local):
    opp = next(o for o in details["opportunities"] if o["opportunity_id"] == oid)
    d = next(x for x in opp["days"] if x["local_date"] == iso_date)
    return next(h for h in d["hours"] if h["local"] == local)


def hour_verdict(hour, cid):
    return next(c["verdict"] for c in hour["conditions"] if c["id"] == cid)


def required_fails(hour):
    """The REQUIRED clauses that actually gate this hour (role semantics)."""
    return [c["id"] for c in hour["conditions"]
            if c["verdict"] == "FAIL" and c["role"] == "REQUIRED"]


class CategoricalBandTests(unittest.TestCase):
    """§1: the categorical band, at its exact clause shape."""

    def _conditions(self, operator="none", threshold=None, role="REQUIRED"):
        return [{"id": "C1", "metric": "river_flow_state",
                 "operator": operator, "role": role, "threshold": threshold}]

    def test_low_is_the_only_banded_level(self):
        self.assertEqual(
            eb.marginal_band_for("waterfall", "river_flow_state", "none", None),
            {"operator": "none", "threshold": None, "values": ("low",)})
        for level in ("low", "mid", "high", "dry"):
            got = eb.marginal_condition_ids(
                self._conditions(), {"C1": "FAIL" if level == "low" else "PASS"},
                {"river_flow_state": available(level)}, "waterfall")
            self.assertEqual(bool(got), level == "low", level)

    def test_the_band_needs_the_categorical_clause_shape(self):
        # A clause that excludes a LEVEL for some other reason (`eq low` /
        # `neq high`) is a different requirement and gets no band.
        for operator, threshold in (("eq", "low"), ("neq", "high"),
                                    ("lt", 5.0), ("lte", 5.0)):
            self.assertIsNone(eb.marginal_band_for(
                "waterfall", "river_flow_state", operator, threshold),
                (operator, threshold))
        self.assertEqual(eb.marginal_condition_ids(
            self._conditions("eq", "low"), {"C1": "FAIL"},
            {"river_flow_state": available("low")}, "waterfall"), set())

    def test_the_band_is_scoped_to_the_waterfall_genre(self):
        for genre in ("city_night", "sunset", "golden_hour", "misty_forest",
                      None):
            self.assertIsNone(eb.marginal_band_for(
                genre, "river_flow_state", "none", None), genre)
            self.assertEqual(eb.marginal_condition_ids(
                self._conditions(), {"C1": "FAIL"},
                {"river_flow_state": available("low")}, genre), set())

    def test_an_unavailable_cell_is_never_a_near_miss(self):
        self.assertEqual(eb.marginal_condition_ids(
            self._conditions(), {"C1": "FAIL"},
            {"river_flow_state": {"value": None, "state": "UNKNOWN",
                                  "reason_code": "X"}}, "waterfall"), set())

    def test_a_declared_categorical_band_is_honoured_only_on_that_shape(self):
        declared = {"operator": "none", "threshold": None, "values": ["low"]}
        ok = {"id": "C1", "metric": "river_flow_state", "operator": "none",
              "threshold": None, "role": "REQUIRED", "marginal_band": declared}
        bad = dict(ok, operator="eq", threshold="low")
        self.assertIsNotNone(eb.marginal_band_for(
            "waterfall", "river_flow_state", "none", None, ok))
        self.assertIsNone(eb.marginal_band_for(
            "waterfall", "river_flow_state", "eq", "low", bad))

    def test_a_banded_fail_keeps_other_hard_fails_gating(self):
        roles = {"C1": "REQUIRED", "C2": "REQUIRED"}
        status, fails, _ = eb.hour_status(
            roles, {"C1": "FAIL", "C2": "FAIL"}, marginal={"C1"})
        self.assertEqual(status, "UNFAVORABLE")
        self.assertEqual(fails, ["C2"])


class GoldenHourRegateTests(unittest.TestCase):
    """§2: golden_hour_window is advisory for waterfall, REQUIRED elsewhere."""

    def test_required_golden_hour_is_demoted_for_waterfall(self):
        conditions = [
            {"id": "F1", "metric": "river_flow_state", "operator": "none",
             "threshold": None, "role": "REQUIRED"},
            {"id": "G1", "metric": "golden_hour_window", "operator": "none",
             "threshold": None, "role": "REQUIRED",
             "condition_tier": "MAIN"},
        ]
        out = {c["id"]: c for c in eb.regate_waterfall_flow(
            conditions, {"genre_template": "waterfall"})}
        self.assertEqual(out["G1"]["role"], "QUALITY")
        self.assertEqual(out["G1"]["condition_tier"], "BONUS")
        # Flow keeps its REQUIRED role — it is banded, not demoted.
        self.assertEqual(out["F1"]["role"], "REQUIRED")

    def test_other_genres_keep_the_required_golden_hour(self):
        conditions = [{"id": "G1", "metric": "golden_hour_window",
                       "operator": "none", "threshold": None,
                       "role": "REQUIRED", "condition_tier": "MAIN"}]
        for genre in ("golden_hour", "sunset", "alpenglow",
                      "geological_landform", None):
            out = eb.regate_waterfall_flow(
                conditions, {"genre_template": genre})
            self.assertEqual(out[0]["role"], "REQUIRED", genre)
            self.assertNotIn("cl_phys_06", out[0])

    def test_a_required_golden_hour_no_longer_vetoes_a_noon_hour(self):
        conditions = eb.regate_waterfall_flow(
            [{"id": "G1", "metric": "golden_hour_window", "operator": "none",
              "threshold": None, "role": "REQUIRED"}],
            {"genre_template": "waterfall"})
        roles = {c["id"]: c["role"] for c in conditions}
        status, fails, _ = eb.hour_status(roles, {"G1": "FAIL"})
        self.assertEqual(status, "GUIDANCE_SATISFIED")
        self.assertEqual(fails, [])

    def test_template_and_regate_share_the_same_shape(self):
        """Parity: the template's expanded clause and the re-gate agree."""
        template = json.loads(
            (TEMPLATE_DIR / "waterfall.json").read_text(encoding="utf-8"))
        clause = next(c for c in template["conditions"]
                      if c["metric"] == "golden_hour_window")
        self.assertEqual(clause["role"], "QUALITY")
        self.assertEqual(clause["condition_tier"], "BONUS")
        regated = eb.regate_waterfall_flow(
            [dict(clause, role="REQUIRED", condition_tier="MAIN")],
            {"genre_template": template["template_id"]})[0]
        self.assertEqual((regated["role"], regated["condition_tier"]),
                         (clause["role"], clause["condition_tier"]))


class NeidongWaterfallTests(unittest.TestCase):
    """tw-151-P01 內洞三層瀑布 through the real main() path."""

    OID = "tw-151-P01"
    PLACE = "tw-151"

    def test_dry_day_0900_is_shootable_not_unfavorable(self):
        bundle, details = run_place(self.PLACE, weather())
        opp = opportunity(bundle, self.OID)
        d = day(opp, "2026-11-28")
        self.assertNotEqual(d["state"], "UNFAVORABLE", d["hour_counts"])
        self.assertEqual(d["state"], "GUIDANCE_SATISFIED")
        self.assertIn("09:00", d["marginal_hours"])
        # ○ 可拍, never ✓ 推薦: if 09:00 is published it carries tier "good".
        tiers = {h["local"]: h["tier_v2"] for h in d.get("good_hours_v2") or []}
        self.assertNotEqual(tiers.get("09:00"), "recommend")
        hour = detail_hour(details, self.OID, "2026-11-28", "09:00")
        self.assertEqual(hour["status"], "GUIDANCE_SATISFIED", hour)
        # The flow clause genuinely FAILED (thin water) — it is the band, not
        # a passing verdict, that keeps the hour shootable.
        flow = next(c for c in hour["conditions"]
                    if c["metric"] == "river_flow_state")
        self.assertEqual(flow["verdict"], "FAIL")
        self.assertEqual(flow["role"], "REQUIRED")
        self.assertEqual(flow["value"], "low")

    def test_mid_flow_0900_is_recommended(self):
        bundle, details = run_place(
            self.PLACE, weather(), trailing_mm=[0.2] * 72)
        opp = opportunity(bundle, self.OID)
        d = day(opp, "2026-11-28")
        self.assertIn("09:00", d["good_hours"])
        tiers = {h["local"]: h["tier_v2"] for h in d.get("good_hours_v2") or []}
        self.assertEqual(tiers.get("09:00"), "recommend")
        self.assertEqual(d["marginal_hours"], [])
        conds = {c["metric"]: c for c in d["conditions"]}
        self.assertEqual(conds["river_flow_state"]["day_verdict"], "PASS")

    def test_golden_hour_unsatisfied_at_noon_does_not_fail_the_hour(self):
        # The legacy/pinned shape: golden_hour_window REQUIRED.
        bundle, details = run_place(
            self.PLACE, weather(), trailing_mm=[0.2] * 72,
            golden_required=True)
        opp = opportunity(bundle, self.OID)
        d = day(opp, "2026-11-28")
        conds = {c["metric"]: c for c in d["conditions"]}
        self.assertEqual(conds["golden_hour_window"]["role"], "QUALITY")
        hour = detail_hour(details, self.OID, "2026-11-28", "12:00")
        self.assertEqual(hour["status"], "GUIDANCE_SATISFIED", hour)
        self.assertNotIn("C-tw-151-P01-LW1", required_fails(hour))
        self.assertEqual(
            hour_verdict(hour, "C-tw-151-P01-LW1"), "FAIL")
        self.assertIn("12:00", d["good_hours"])

    def test_2300_stays_blocked_by_venue_and_daylight(self):
        bundle, details = run_place(
            self.PLACE, weather(), trailing_mm=[0.2] * 72)
        opp = opportunity(bundle, self.OID)
        for iso in ("2026-11-28", "2026-11-29"):
            d = day(opp, iso) if any(x["local_date"] == iso
                                     for x in opp["days"]) else None
            if d is None:
                continue
            self.assertNotIn("23:00", d["good_hours"], iso)
        hour = detail_hour(details, self.OID, "2026-11-28", "23:00")
        self.assertEqual(hour["status"], "UNFAVORABLE", hour)
        failed = set(required_fails(hour))
        self.assertIn("EVALGATE-venue-hours", failed)
        self.assertIn("EVALGATE-daylight-only", failed)


class SunsetGenreRegressionTests(unittest.TestCase):
    """The demotion is scoped: a real sunset/genre contract keeps REQUIRED."""

    PLACE = "tw-005"
    OID = "tw-005-P01"  # golden_hour 大稻埕淡水河夕照

    def test_real_golden_hour_contract_keeps_golden_hour_required(self):
        bundle, details = run_place(self.PLACE, weather())
        opp = opportunity(bundle, self.OID)
        self.assertEqual(opp["genre_template"], "golden_hour")
        conds = {c["metric"]: c for c in day(opp, "2026-11-28")["conditions"]}
        self.assertEqual(conds["golden_hour_window"]["role"], "REQUIRED")
        # ...and it still gates: a 12:00 hour outside the window is failed by
        # it (the scoping proof — the waterfall demotion did not leak).
        hour = detail_hour(details, self.OID, "2026-11-28", "12:00")
        self.assertIn("C-tw-005-P01-01", required_fails(hour))


if __name__ == "__main__":
    unittest.main()
