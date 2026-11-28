"""CL-PHYS-05: ground-urban subjects gate on LOW cloud, with a marginal band.

Defect (tw-179-P01 台北101, 2026-11-28 18:00–22:00, measured from Open-Meteo):
cloud_cover_total 88–99 %, cloud_cover_low 0 %, cloud_cover_mid 0 %, high
cloud (cirrus) 95 %, visibility 31 km, precip 0.0, aod 0.17 — the live camera
showed Taipei 101 crisply, and the ONLY failing condition was
`cloud_cover_total lte 30`. A ground-judged subject (city lights / skyline)
is hidden by LOW cloud, never by cirrus.

Rules under test (owner ruling, CL-PHYS-05):
  1. the REQUIRED total-cloud clause is replaced by a REQUIRED low-cloud
     clause (low cloud <= 30 %); high cloud does not gate at all;
  2. mid cloud is a QUALITY advisory weight, never a veto;
  3. a near miss keeps its hour: low cloud 31–50 % and visibility 6–9.9 km are
     marginal (○ 可拍) — GUIDANCE_SATISFIED with the QUALITY tier capped below
     recommend — not UNFAVORABLE.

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

sys.path.insert(0, str(ROOT / "data/v2/tools"))
import build_subject_cards as bsc  # noqa: E402

TEMPLATE_DIR = ROOT / "data/v2/templates"
LOCAL = timezone(timedelta(hours=8))
# 2026-11-28 08:00 local through 2026-11-29 08:00 local (fixed instants).
START = datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)
HOURS = 48


def available(value):
    return {"value": value, "state": "AVAILABLE", "reason_code": None}


def weather(low=0.0, mid=0.0, high=95.0, total=95.0, vis=31.0, precip=0.0):
    """The ticket's measured cells by default (cirrus 95 %, low cloud 0 %)."""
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
                 "elevation_m": 9.0},
        "retrieved_at_utc": START.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [
            {"source_url": "stub://forecast", "source_sha256": "0" * 64,
             "kind": "forecast", "fields": []},
            {"source_url": "stub://air-quality", "source_sha256": "0" * 64,
             "kind": "air_quality", "fields": []}],
        "freshness_policy": {}, "notes": {}, "hours": rows,
    }


_RUNS = {}


def run_place(place_id, values):
    """Evaluate one place through evaluate_batch.main() with a stub provider."""
    key = (place_id, tuple(sorted((name, cell.get("value"))
                                  for name, cell in values.items())))
    if key in _RUNS:
        return _RUNS[key]
    doc = next(d for d in eb.load_contracted() if d["place_id"] == place_id)
    coordinate = eb.coordinate_of(doc)
    assert coordinate is not None, place_id
    lat, lon = coordinate[0], coordinate[1]
    scratch = Path(tempfile.mkdtemp(prefix=f"cl-phys05-{place_id}-"))

    def fake_fetch(lat_, lon_, forecast_hours):
        return artifact(lat, lon, values)

    out = scratch / "bundle.json"
    argv = ["evaluate_batch.py", "--forecast-hours", str(HOURS),
            "--only-place-id", place_id, "--out", str(out),
            "--archive", str(scratch / "archive"),
            "--details-dir", str(scratch / "details")]
    with mock.patch.object(eb.adapter, "fetch_place", fake_fetch), \
            mock.patch.object(eb.adapter, "fetch_trailing_precipitation",
                              lambda *a, **k: ([0.0] * 72, "stub://past",
                                               "0" * 64)), \
            mock.patch.object(sys, "argv", argv):
        eb.main()
    bundle = json.loads(out.read_text(encoding="utf-8"))
    _RUNS[key] = bundle
    return bundle


def opportunity(bundle, oid):
    return next(o for place in bundle["places"] for o in place["opportunities"]
                if o["opportunity_id"] == oid)


def day(opp, iso_date):
    return next(d for d in opp["days"] if d["local_date"] == iso_date)


class BandPredicateTests(unittest.TestCase):
    """The ONE band table + the hour_status degrade, at their boundaries."""

    def _conditions(self, metric, operator, threshold, role="REQUIRED", cid="C1"):
        return [{"id": cid, "metric": metric, "operator": operator,
                 "role": role, "threshold": threshold}]

    def test_low_cloud_31_to_50_is_inside_the_band(self):
        for low, expect in ((30.0, False), (30.1, True), (40.0, True),
                            (50.0, True), (50.1, False), (60.0, False)):
            values = {"cloud_cover_low": available(low)}
            got = eb.marginal_condition_ids(
                self._conditions("cloud_cover_low", "lte", 30),
                {"C1": "FAIL" if low > 30 else "PASS"}, values, "city_night")
            self.assertEqual(bool(got), expect, low)

    def test_visibility_6_to_10_is_inside_the_band(self):
        for vis, expect in ((10.0, False), (9.9, True), (8.0, True),
                            (6.0, True), (5.9, False), (5.0, False)):
            values = {"visibility": available(vis)}
            got = eb.marginal_condition_ids(
                self._conditions("visibility", "gte", 10),
                {"C1": "FAIL" if vis < 10 else "PASS"}, values, "city_night")
            self.assertEqual(bool(got), expect, vis)

    def test_blue_hour_city_shares_the_low_cloud_band(self):
        values = {"cloud_cover_low": available(45.0)}
        self.assertTrue(eb.marginal_condition_ids(
            self._conditions("cloud_cover_low", "lte", 30), {"C1": "FAIL"},
            values, "blue_hour_city"))

    def test_genres_without_a_declared_band_never_degrade(self):
        values = {"cloud_cover_total": available(40.0)}
        self.assertEqual(eb.marginal_condition_ids(
            self._conditions("cloud_cover_total", "lte", 30), {"C1": "FAIL"},
            values, "sunset"), set())

    def test_hour_status_without_the_argument_is_unchanged(self):
        roles = {"C1": "REQUIRED"}
        self.assertEqual(
            eb.hour_status(roles, {"C1": "FAIL"})[0], "UNFAVORABLE")
        self.assertEqual(
            eb.hour_status(roles, {"C1": "FAIL"}, marginal={"C1"})[0],
            "GUIDANCE_SATISFIED")

    def test_a_marginal_fail_never_masks_a_hard_fail(self):
        roles = {"C1": "REQUIRED", "C2": "REQUIRED"}
        status, fails, _ = eb.hour_status(
            roles, {"C1": "FAIL", "C2": "FAIL"}, marginal={"C1"})
        self.assertEqual(status, "UNFAVORABLE")
        self.assertEqual(fails, ["C2"])


class RegateTests(unittest.TestCase):
    """§1: the total-cloud clause stops gating; low cloud takes its place."""

    def test_city_night_total_cloud_becomes_advisory(self):
        conditions = [{"id": "C1", "metric": "cloud_cover_total",
                       "operator": "lte", "threshold": 30, "role": "REQUIRED"}]
        out = eb.regate_ground_urban_cloud(conditions, {"genre_template": "city_night"})
        metrified = {c["metric"]: c for c in out}
        self.assertEqual(metrified["cloud_cover_total"]["role"], "QUALITY")
        self.assertEqual(metrified["cloud_cover_low"]["role"], "REQUIRED")
        self.assertEqual(metrified["cloud_cover_low"]["threshold"], 30)
        self.assertEqual(metrified["cloud_cover_mid"]["role"], "QUALITY")

    def test_a_contract_with_its_own_low_cloud_clause_is_not_double_gated(self):
        # The cloud-sea copies filed under blue_hour_city require a DECK
        # (cloud_cover_low >= 60). Injecting `<= 30` would pin them at 不宜
        # forever, so an existing low-cloud clause wins.
        conditions = [{"id": "C1", "metric": "cloud_cover_low",
                       "operator": "gte", "threshold": 60, "role": "REQUIRED"}]
        out = eb.regate_ground_urban_cloud(
            conditions, {"genre_template": "blue_hour_city"})
        lows = [c for c in out if c["metric"] == "cloud_cover_low"]
        self.assertEqual(len(lows), 1)
        self.assertEqual(lows[0]["threshold"], 60)

    def test_other_genres_are_untouched(self):
        conditions = [{"id": "C1", "metric": "cloud_cover_total",
                       "operator": "lte", "threshold": 20, "role": "REQUIRED"}]
        out = eb.regate_ground_urban_cloud(conditions, {"genre_template": "night_sky"})
        self.assertEqual(out, conditions)


class TaipeiOneOhOneCityNightTests(unittest.TestCase):
    """tw-179-P01 through the real main() path — the ticket's measured night."""

    OID = "tw-179-P01"

    def test_cirrus_95_low_cloud_0_is_satisfied_from_1800_to_2200(self):
        opp = opportunity(run_place("tw-179", weather()), self.OID)
        d = day(opp, "2026-11-28")
        self.assertEqual(d["state"], "GUIDANCE_SATISFIED")
        for hour in ("18:00", "19:00", "20:00", "21:00", "22:00"):
            self.assertIn(hour, d["good_hours"],
                          f"{hour} blocked by 95 % cirrus: {d['good_hours']}")
        # Not a marginal night: low cloud 0 %, visibility 31 km.
        self.assertEqual(d["marginal_hours"], [])

    def test_total_cloud_is_advisory_and_low_cloud_is_the_gate(self):
        opp = opportunity(run_place("tw-179", weather()), self.OID)
        conds = {c["metric"]: c for c in day(opp, "2026-11-28")["conditions"]}
        self.assertEqual(conds["cloud_cover_total"]["role"], "QUALITY")
        self.assertEqual(conds["cloud_cover_low"]["role"], "REQUIRED")
        self.assertEqual(conds["cloud_cover_mid"]["role"], "QUALITY")
        # The low-cloud gate passes all day (low cloud 0 %) while the advisory
        # total-cloud clause is the only clause that missed.
        self.assertEqual(conds["cloud_cover_low"]["day_verdict"], "PASS")
        self.assertEqual(conds["cloud_cover_total"]["day_verdict"], "FAIL")

    def test_low_cloud_40_visibility_20_is_marginal_not_unfavorable(self):
        opp = opportunity(
            run_place("tw-179", weather(low=40.0, total=40.0, vis=20.0)),
            self.OID)
        d = day(opp, "2026-11-28")
        self.assertEqual(d["state"], "GUIDANCE_SATISFIED", d["hour_counts"])
        self.assertTrue(d["good_hours"])
        self.assertEqual(sorted(d["marginal_hours"]), sorted(d["good_hours"]))
        # ○ 可拍, never ✓ 推薦: the QUALITY tier ceiling moved.
        tiers = {h["tier_v2"] for h in d.get("good_hours_v2") or []}
        self.assertNotIn("recommend", tiers, tiers)

    def test_low_cloud_60_is_unfavorable(self):
        opp = opportunity(run_place("tw-179", weather(low=60.0, total=60.0,
                                                      vis=20.0)), self.OID)
        d = day(opp, "2026-11-28")
        self.assertEqual(d["state"], "UNFAVORABLE")
        self.assertEqual(d["good_hours"], [])
        self.assertEqual(d["marginal_hours"], [])

    def test_visibility_8_is_marginal(self):
        opp = opportunity(run_place("tw-179", weather(vis=8.0)), self.OID)
        d = day(opp, "2026-11-28")
        self.assertEqual(d["state"], "GUIDANCE_SATISFIED")
        self.assertTrue(d["marginal_hours"])
        self.assertEqual(sorted(d["marginal_hours"]), sorted(d["good_hours"]))

    def test_visibility_5_is_unfavorable(self):
        opp = opportunity(run_place("tw-179", weather(vis=5.0)), self.OID)
        d = day(opp, "2026-11-28")
        self.assertEqual(d["state"], "UNFAVORABLE")
        self.assertEqual(d["good_hours"], [])


class BlueHourCityTests(unittest.TestCase):
    """The sweep's second ground-urban genre, on the same real path."""

    OID = "tw-002-P01"

    def _blue_hour_ok(self, opp, iso_date):
        d = day(opp, iso_date)
        self.assertEqual(d["state"], "GUIDANCE_SATISFIED", d["hour_counts"])
        self.assertTrue(d["good_hours"])
        return d

    def test_cirrus_95_does_not_block_the_blue_hour(self):
        opp = opportunity(run_place("tw-002", weather()), self.OID)
        d = self._blue_hour_ok(opp, "2026-11-28")
        self.assertTrue(any(h.startswith("17:") or h.startswith("18:")
                            for h in d["good_hours"]), d["good_hours"])
        self.assertEqual(d["marginal_hours"], [])

    def test_low_cloud_40_is_marginal(self):
        opp = opportunity(run_place("tw-002", weather(low=40.0, total=40.0,
                                                      vis=20.0)), self.OID)
        d = self._blue_hour_ok(opp, "2026-11-28")
        self.assertTrue(d["marginal_hours"])
        self.assertEqual(sorted(d["marginal_hours"]), sorted(d["good_hours"]))

    def test_low_cloud_60_is_unfavorable(self):
        opp = opportunity(run_place("tw-002", weather(low=60.0, total=60.0,
                                                      vis=20.0)), self.OID)
        d = day(opp, "2026-11-28")
        self.assertEqual(d["state"], "UNFAVORABLE")
        self.assertEqual(d["good_hours"], [])


class TemplateSweepTests(unittest.TestCase):
    """§4: every template that gates on cloud was inspected; the verdicts pinned.

    ground_urban   — judged from the ground: MUST gate on LOW cloud (fixed).
    clear_sky      — the cloud-free sky IS the subject: total cloud is right.
    sky_colour     — the sky itself is the subject: total cloud stays.
    """

    GROUND_URBAN = {"city_night", "blue_hour_city"}
    CLEAR_SKY = {"night_sky", "star_trails", "moonlit_scene"}
    SKY_COLOUR = {"golden_hour", "reflection", "overcast_soft"}
    # Every template whose conditions mention cloud_cover_total after the fix.
    REMAINING_TOTAL_CLOUD = {"golden_hour", "moonlit_scene", "night_sky",
                             "overcast_soft", "reflection", "star_trails"}

    @classmethod
    def setUpClass(cls):
        cls.templates = {}
        for path in sorted(TEMPLATE_DIR.glob("*.json")):
            if path.stem in ("metric-vocabulary",):
                continue
            cls.templates[path.stem] = json.loads(
                path.read_text(encoding="utf-8"))

    def _conditions(self, template_id, metric):
        return [c for c in self.templates[template_id]["conditions"]
                if c.get("metric") == metric]

    def test_ground_urban_templates_gate_on_low_cloud_only(self):
        for template_id in sorted(self.GROUND_URBAN):
            total = [c for c in self._conditions(template_id, "cloud_cover_total")
                     if c.get("role") == "REQUIRED"]
            low = [c for c in self._conditions(template_id, "cloud_cover_low")
                   if c.get("role") == "REQUIRED"]
            self.assertEqual(total, [], f"{template_id} still gates on total cloud")
            self.assertEqual(len(low), 1, template_id)
            self.assertEqual(low[0]["operator"], "lte", template_id)
            self.assertEqual(low[0]["threshold"], 30, template_id)
            self.assertEqual(low[0]["marginal_band"],
                             {"operator": "lte", "limit": 50}, template_id)
            self.assertTrue(self._conditions(template_id, "cloud_cover_mid"),
                            f"{template_id} lost its mid-cloud advisory")
            for c in self._conditions(template_id, "cloud_cover_mid"):
                self.assertEqual(c.get("role"), "QUALITY", template_id)

    def test_clear_sky_genres_keep_the_total_cloud_gate(self):
        # A star field / moonlit ridge needs an actually cloud-free sky: the
        # total-cloud gate is CORRECT here and is intentionally NOT swept.
        for template_id in sorted(self.CLEAR_SKY):
            total = [c for c in self._conditions(template_id, "cloud_cover_total")
                     if c.get("role") == "REQUIRED"]
            self.assertEqual(len(total), 1, template_id)
            self.assertEqual(total[0]["operator"], "lte", template_id)

    def test_no_unreviewed_template_gates_on_total_cloud(self):
        gating = set()
        for template_id, doc in self.templates.items():
            for c in doc.get("conditions") or []:
                if (c.get("metric") == "cloud_cover_total"
                        and c.get("role") == "REQUIRED"):
                    gating.add(template_id)
        self.assertEqual(gating, self.REMAINING_TOTAL_CLOUD,
                         "a template gates on total cloud without a sweep verdict")
        self.assertEqual(self.REMAINING_TOTAL_CLOUD,
                         self.CLEAR_SKY | self.SKY_COLOUR)

    def test_the_swept_set_is_exactly_the_two_ground_urban_genres(self):
        self.assertEqual(eb.GROUND_URBAN_GENRES, frozenset(self.GROUND_URBAN))


class SubjectCardTierTests(unittest.TestCase):
    """§3: the card's ○ 可拍 — a marginal-only window is shootable, not 推薦."""

    @classmethod
    def setUpClass(cls):
        cls.genres, cls.fails = bsc.load_copy()

    def _derive(self, days_for_genre):
        place = {"place_id": "xx-000", "name_i18n": {"zh-TW": "x"},
                 "opportunities": [{"opportunity_id": "xx-000-P01",
                                    "genre_template": genre, "days": days}
                                   for genre, days in days_for_genre]}
        real_load = bsc.load_place_hourly_weather
        bsc.load_place_hourly_weather = lambda pid: {}
        try:
            out, _ = bsc.derive_place_days(
                {"places": [place], "_source_path": "x",
                 "_source_sha256": "0"}, self.genres, self.fails)
        finally:
            bsc.load_place_hourly_weather = real_load
        return out["places"]["xx-000"]["2026-11-28"]

    def _day(self, marginal_hours):
        return {"local_date": "2026-11-28", "state": "GUIDANCE_SATISFIED",
                "good_hours": ["18:00", "19:00"],
                "marginal_hours": marginal_hours, "conditions": []}

    def test_marginal_only_window_is_shootable_with_a_note(self):
        row = self._derive([("city_night", [self._day(["18:00", "19:00"])])])
        self.assertEqual(row["tier"], "shootable")
        self.assertEqual(row["tier_reason"], bsc.TIER_NOTE_MARGINAL)

    def test_a_clean_window_keeps_recommend(self):
        row = self._derive([("city_night", [self._day([])])])
        self.assertEqual(row["tier"], "recommend")

    def test_one_clean_hour_keeps_the_top_tier(self):
        row = self._derive([("city_night", [self._day(["18:00"])])])
        self.assertEqual(row["tier"], "recommend")


if __name__ == "__main__":
    unittest.main()
