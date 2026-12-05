"""CL-PHYS-09: the objective air-quality class vs the per-genre application.

The architect's review of CL-PHYS-08 found four defects; each one has a named
regression here:

  FIX 1  the class is objective (numbers only) — same place + same hour gives
         the same class whatever genre asks; the genre only decides how that
         class is USED.
  FIX 2  a cloud sea is split by CAMERA ALTITUDE at 800 m (boundary layer).
  FIX 3  dust is judged, not merely published (A / B / C1 + the class table).
  FIX 4  the rules live in data/v2/policy/air-quality-rules.json and the
         evaluator LOADS that file (single source of truth).
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
POLICY = ROOT / "data/v2/policy/air-quality-rules.json"
spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(spec)
sys.modules["evaluate_batch"] = eb
spec.loader.exec_module(eb)


def available(value, unit=None):
    cell = {"value": value, "state": "AVAILABLE", "reason_code": None}
    if unit:
        cell["unit"] = unit
    return cell


def unavailable():
    return {"value": None, "state": "UNAVAILABLE", "reason_code": "NULL_OR_INVALID"}


def air(pm=10.0, aod=0.10, dust=5.0, vis=None, missing=()):
    cells = {}
    for name, value, unit in (("pm_2_5", pm, "µg/m³"),
                              ("aod_550nm", aod, "1"),
                              ("dust", dust, "µg/m³"),
                              ("visibility", vis, "km")):
        cells[name] = (unavailable() if (name in missing or value is None)
                       else available(value, unit))
    return cells


def assess(genre, altitude=None, **kwargs):
    return eb.air_quality_assessment(air(**kwargs), genre=genre,
                                     altitude_m=altitude)


class Fix1ObjectiveClassSamePlaceSameHourTests(unittest.TestCase):
    """Same numbers, three genres => one class, three different applications."""

    def test_same_place_same_hour_three_genres_identical_class(self):
        # PM2.5 40 / AOD 0.20 / dust 10 at one place for one hour.
        results = {genre: assess(genre, pm=40.0, aod=0.20, dust=10.0)
                   for genre in ("city_night", "night_sky", "sunset",
                                 "waterfall")}
        # cloud_sea needs a camera altitude, but the AIR's class is the same.
        results["cloud_sea"] = assess("cloud_sea", altitude=1200.0,
                                      pm=40.0, aod=0.20, dust=10.0)
        classes = {genre: r["air_quality_class"] for genre, r in results.items()}
        self.assertEqual(set(classes.values()), {eb.AIR_QUALITY_HAZY},
                         "the same air must carry one class for every genre")

    def test_same_class_different_application(self):
        results = {genre: assess(genre, pm=40.0, aod=0.20, dust=10.0)
                   for genre in ("city_night", "night_sky", "sunset",
                                 "waterfall")}
        self.assertTrue(results["city_night"]["degrade"])   # A: HAZY demotes
        self.assertTrue(results["night_sky"]["degrade"])    # C1 guard hit
        self.assertFalse(results["sunset"]["degrade"])      # C2 tolerates 40
        self.assertFalse(results["waterfall"]["degrade"])   # D ignores haze
        self.assertFalse(any(r["fail"] for r in results.values()))


class Fix2CloudSeaAltitudeSplitTests(unittest.TestCase):
    """799 m ignores the valley's particulates; 800 m is the camera's own air."""

    def test_799m_inside_the_boundary_layer_is_not_degraded_by_particulates(self):
        result = assess("cloud_sea", altitude=799.0, pm=60.0, aod=0.20,
                        dust=80.0)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertFalse(result["degrade"], "the valley's air is not the camera's")
        self.assertFalse(result["fail"])
        self.assertEqual(result["rule_id"], "inside_boundary_layer")

    def test_800m_above_the_boundary_layer_is_degraded(self):
        result = assess("cloud_sea", altitude=800.0, pm=60.0, aod=0.20,
                        dust=80.0)
        self.assertTrue(result["degrade"], "the grid air is the camera's air")
        self.assertEqual(result["rule_id"], "above_boundary_layer")

    def test_unknown_altitude_abstains(self):
        result = assess("cloud_sea", altitude=None, pm=60.0, aod=0.20, dust=80.0)
        self.assertEqual(result["state"], eb.AIR_QUALITY_ABSENT)
        self.assertIsNone(result["air_quality_class"])
        self.assertFalse(result["degrade"])
        self.assertFalse(result["fail"])
        self.assertEqual(result["reason_code"], eb.AIR_QUALITY_ALTITUDE_REASON)

    def test_high_altitude_pm_and_dust_fail_lines(self):
        self.assertFalse(assess("cloud_sea", altitude=1500.0, pm=75.0,
                                aod=0.2, dust=10.0)["fail"])
        self.assertTrue(assess("cloud_sea", altitude=1500.0, pm=75.1,
                               aod=0.2, dust=10.0)["fail"])
        self.assertFalse(assess("cloud_sea", altitude=1500.0, pm=10.0,
                                aod=0.2, dust=150.0)["fail"])
        self.assertTrue(assess("cloud_sea", altitude=1500.0, pm=10.0,
                               aod=0.2, dust=150.1)["fail"])

    def test_aod_guard_applies_at_both_altitudes(self):
        for altitude in (300.0, 1800.0):
            with self.subTest(altitude=altitude):
                self.assertFalse(assess("cloud_sea", altitude=altitude, pm=10.0,
                                        aod=0.50, dust=5.0)["degrade"])
                self.assertTrue(assess("cloud_sea", altitude=altitude, pm=10.0,
                                       aod=0.51, dust=5.0)["degrade"])


class Fix3DustBoundaryTests(unittest.TestCase):
    """dust > 50 degrades, dust > 150 is HEAVY_HAZE — on an A-class subject."""

    def test_dust_boundaries_on_an_a_class_subject(self):
        below_good = assess("mountain_view", pm=10.0, aod=0.10, dust=49.9)
        self.assertEqual(below_good["air_quality_class"], eb.AIR_QUALITY_GOOD)
        self.assertFalse(below_good["degrade"])

        above_good = assess("mountain_view", pm=10.0, aod=0.10, dust=50.1)
        self.assertEqual(above_good["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertTrue(above_good["degrade"])
        self.assertFalse(above_good["fail"])

        below_heavy = assess("mountain_view", pm=10.0, aod=0.10, dust=149.9)
        self.assertEqual(below_heavy["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertTrue(below_heavy["degrade"])

        above_heavy = assess("mountain_view", pm=10.0, aod=0.10, dust=150.1)
        self.assertEqual(above_heavy["air_quality_class"],
                         eb.AIR_QUALITY_HEAVY_HAZE)
        self.assertTrue(above_heavy["fail"])

    def test_dust_guard_on_c1_and_d(self):
        self.assertTrue(assess("night_sky", pm=10.0, aod=0.1,
                               dust=50.1)["degrade"])
        self.assertFalse(assess("night_sky", pm=10.0, aod=0.1,
                                dust=49.9)["degrade"])
        self.assertTrue(assess("waterfall", pm=10.0, aod=0.1,
                               dust=150.1)["fail"])
        self.assertFalse(assess("waterfall", pm=10.0, aod=0.1,
                                dust=149.9)["fail"])


class Fix4ObjectiveTableBoundaryTests(unittest.TestCase):
    """The class table's own boundaries (11.9 / 12.1, 34.9 / 35.1, 74.9 / 75.1)."""

    def class_of(self, pm):
        klass, missing = eb.air_quality_objective_class(
            air(pm=pm, aod=0.10, dust=5.0))
        self.assertEqual(missing, [])
        return klass

    def test_pm_boundaries(self):
        # 2026-12 Taiwan-AQI alignment: GOOD=良好 (<=15.4), FAIR=普通 (<=35.4),
        # HAZY=敏感族群不健康 (<=54.4), above that HEAVY_HAZE.
        self.assertEqual(self.class_of(11.9), eb.AIR_QUALITY_EXTREME_CLEAR)
        self.assertEqual(self.class_of(12.1), eb.AIR_QUALITY_GOOD)
        self.assertEqual(self.class_of(15.3), eb.AIR_QUALITY_GOOD)
        self.assertEqual(self.class_of(15.5), eb.AIR_QUALITY_FAIR)
        self.assertEqual(self.class_of(34.9), eb.AIR_QUALITY_FAIR)
        self.assertEqual(self.class_of(35.5), eb.AIR_QUALITY_HAZY)  # >35.4 普通上限
        self.assertEqual(self.class_of(74.9), eb.AIR_QUALITY_HAZY)
        self.assertEqual(self.class_of(75.1), eb.AIR_QUALITY_HEAVY_HAZE)

    def test_aod_and_dust_boundaries(self):
        cases = ((0.15, 20.0, eb.AIR_QUALITY_EXTREME_CLEAR),
                 (0.16, 5.0, eb.AIR_QUALITY_GOOD),
                 (0.20, 5.0, eb.AIR_QUALITY_GOOD),
                 (0.21, 5.0, eb.AIR_QUALITY_FAIR),
                 (0.45, 5.0, eb.AIR_QUALITY_FAIR),
                 (0.46, 5.0, eb.AIR_QUALITY_HAZY),
                 (0.75, 5.0, eb.AIR_QUALITY_HAZY),
                 (0.76, 5.0, eb.AIR_QUALITY_HEAVY_HAZE),
                 (0.10, 20.0, eb.AIR_QUALITY_EXTREME_CLEAR),
                 (0.10, 20.1, eb.AIR_QUALITY_GOOD))
        for aod, dust, expected in cases:
            with self.subTest(aod=aod, dust=dust):
                klass, _missing = eb.air_quality_objective_class(
                    air(pm=5.0, aod=aod, dust=dust))
                self.assertEqual(klass, expected)


class OwnerFairAirTests(unittest.TestCase):
    """2026-12 owner report (tw-005): PM2.5 23.6 / AOD 0.34 is Taiwan-AQI 普通,
    not 空氣良 — the class must be FAIR and the label 空氣普通."""

    def test_tw005_peak_hour_is_fair_not_good(self):
        result = assess("mountain_view", pm=23.6, aod=0.34, dust=30.0)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_FAIR)
        self.assertEqual(eb.AIR_QUALITY_LABELS[result["air_quality_class"]]["zh-TW"],
                         "空氣普通")


class Fix5TwilightTighteningTests(unittest.TestCase):
    """C2 tightened from 55/0.65 to 40/0.50."""

    def test_pm_41_degrades_and_39_does_not(self):
        self.assertTrue(assess("sunset", pm=41.0, aod=0.20, dust=10.0)["degrade"])
        self.assertFalse(assess("sunset", pm=39.0, aod=0.20, dust=10.0)["degrade"])

    def test_aod_051_degrades_and_049_does_not(self):
        self.assertTrue(assess("alpenglow", pm=10.0, aod=0.51,
                               dust=10.0)["degrade"])
        self.assertFalse(assess("alpenglow", pm=10.0, aod=0.49,
                                dust=10.0)["degrade"])

    def test_all_four_twilight_genres(self):
        for genre in ("sunrise", "sunset", "golden_hour", "alpenglow"):
            with self.subTest(genre=genre):
                self.assertTrue(assess(genre, pm=41.0, aod=0.20,
                                       dust=10.0)["degrade"])
                # 52 / 0.60 used to be tolerated by the old 55 / 0.65 line.
                self.assertTrue(assess(genre, pm=52.0, aod=0.20,
                                       dust=10.0)["degrade"])
                self.assertTrue(assess(genre, pm=10.0, aod=0.60,
                                       dust=10.0)["degrade"])
                # A greyed-out sunset is never recommended (no badge at all).
                self.assertFalse(assess(genre, pm=2.0, aod=0.02, dust=2.0,
                                        vis=60.0)["bonus"])


class Fix6MissingInputAbstainsTests(unittest.TestCase):
    """Missing pm / aod / dust each => class null + abstain, never GOOD."""

    GENRES = ("mountain_view", "cloud_sea", "night_sky", "sunset", "waterfall")

    def test_missing_pm_aod_or_dust_abstains_for_every_subject_class(self):
        for genre in self.GENRES:
            for name in ("pm_2_5", "aod_550nm", "dust"):
                with self.subTest(genre=genre, missing=name):
                    result = eb.air_quality_assessment(
                        air(missing=(name,)), genre=genre, altitude_m=1200.0)
                    self.assertEqual(result["state"], eb.AIR_QUALITY_ABSENT)
                    self.assertIsNone(result["air_quality_class"])
                    self.assertNotEqual(result["air_quality_class"],
                                        eb.AIR_QUALITY_GOOD)
                    self.assertFalse(result["degrade"])
                    self.assertFalse(result["fail"])
                    self.assertFalse(result["bonus"])
                    self.assertIn(name, result["missing_inputs"])

    def test_empty_values_abstain(self):
        result = eb.air_quality_assessment({}, genre="mountain_view")
        self.assertIsNone(result["air_quality_class"])
        self.assertEqual(result["missing_inputs"],
                         ["pm_2_5", "aod_550nm", "dust"])


class Fix7BadgeScopeTests(unittest.TestCase):
    """✦ only for A / B / C1 at EXTREME_CLEAR, never for D or C2."""

    CLEAR = dict(pm=5.0, aod=0.05, dust=5.0)

    def test_a_b_c1_earn_the_badge_at_extreme_clear(self):
        self.assertTrue(assess("mountain_view", vis=35.0, **self.CLEAR)["bonus"])
        self.assertTrue(assess("cloud_sea", altitude=1200.0, vis=40.0,
                               **self.CLEAR)["bonus"])
        self.assertTrue(assess("night_sky", **self.CLEAR)["bonus"])

    def test_d_and_c2_never_earn_it(self):
        for genre in ("waterfall", "misty_forest", "geological_landform",
                      "seasonal_plant", "firefly", "overcast_soft",
                      "sunrise", "sunset", "golden_hour", "alpenglow"):
            with self.subTest(genre=genre):
                result = assess(genre, vis=60.0, **self.CLEAR)
                self.assertEqual(result["air_quality_class"],
                                 eb.AIR_QUALITY_EXTREME_CLEAR)
                self.assertFalse(result["bonus"], "no ✦ on a D or C2 subject")


class ThePolicySheetTests(unittest.TestCase):
    """FIX 4: the rules are DATA and the evaluator LOADS that file."""

    def setUp(self):
        self.sheet = json.loads(POLICY.read_text(encoding="utf-8"))

    def test_evaluator_loads_this_exact_file(self):
        self.assertEqual(Path(eb.air_quality_policy_path()).resolve(),
                         POLICY.resolve())
        self.assertEqual(eb.air_quality_policy()["schema"],
                         self.sheet["schema"])

    def test_sheet_carries_the_class_rows(self):
        levels = self.sheet["objective_class"]["levels"]
        self.assertEqual([level["class"] for level in levels],
                         list(eb.AIR_QUALITY_CLASSES))
        self.assertEqual(levels[0]["max"],
                         {"pm_2_5": 12.0, "aod_550nm": 0.15, "dust": 20.0})
        # 2026-12 Taiwan-AQI alignment: GOOD=良好, FAIR=普通.
        self.assertEqual(levels[1]["max"],
                         {"pm_2_5": 15.4, "aod_550nm": 0.20, "dust": 50.0})
        self.assertEqual(levels[2]["max"],
                         {"pm_2_5": 35.4, "aod_550nm": 0.45, "dust": 50.0})
        self.assertEqual(levels[3]["max"],
                         {"pm_2_5": 75.0, "aod_550nm": 0.75, "dust": 150.0})
        self.assertNotIn("max", levels[4], "HEAVY_HAZE is the catch-all row")

    def test_sheet_carries_each_subject_classes_application(self):
        subjects = self.sheet["subject_classes"]
        self.assertEqual(subjects["A"]["badge"]["class"], "EXTREME_CLEAR")
        self.assertEqual(subjects["B"]["altitude_split_m"], 800)
        self.assertEqual({v["id"] for v in subjects["B"]["variants"]},
                         {"inside_boundary_layer", "above_boundary_layer"})
        self.assertEqual(subjects["C2"]["degrade"],
                         [{"metric": "pm_2_5", "gt": 40.0},
                          {"metric": "aod_550nm", "gt": 0.50}])
        self.assertIsNone(subjects["C2"]["badge"])
        self.assertIsNone(subjects["D"]["badge"])
        self.assertEqual(subjects["D"]["degrade"], [])
        self.assertIn({"metric": "dust", "gt": 150.0}, subjects["D"]["fail"])
        self.assertIn({"metric": "dust", "gt": 50.0}, subjects["C1"]["degrade"])

    def test_engine_follows_the_file_not_a_hard_coded_table(self):
        # Point the engine at an edited copy: pm 35 -> 50 must move the class.
        edited = json.loads(POLICY.read_text(encoding="utf-8"))
        edited["objective_class"]["levels"][1]["max"]["pm_2_5"] = 50.0
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "air-quality-rules.json"
            path.write_text(json.dumps(edited), encoding="utf-8")
            old = os.environ.get(eb.AIR_QUALITY_POLICY_ENV)
            os.environ[eb.AIR_QUALITY_POLICY_ENV] = str(path)
            try:
                self.assertEqual(Path(eb.air_quality_policy_path()), path)
                klass = eb.air_quality_assessment(
                    air(pm=40.0, aod=0.10, dust=5.0),
                    genre="mountain_view")["air_quality_class"]
                self.assertEqual(klass, eb.AIR_QUALITY_GOOD)
            finally:
                if old is None:
                    os.environ.pop(eb.AIR_QUALITY_POLICY_ENV, None)
                else:
                    os.environ[eb.AIR_QUALITY_POLICY_ENV] = old
        # ... and the shipped sheet still says 35.
        self.assertEqual(eb.air_quality_assessment(
            air(pm=40.0, aod=0.10, dust=5.0),
            genre="mountain_view")["air_quality_class"], eb.AIR_QUALITY_HAZY)

    def test_a_malformed_sheet_fails_loud(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text('{"schema": "x"}', encoding="utf-8")
            old = os.environ.get(eb.AIR_QUALITY_POLICY_ENV)
            os.environ[eb.AIR_QUALITY_POLICY_ENV] = str(path)
            try:
                with self.assertRaises(eb.AirQualityPolicyError):
                    eb.air_quality_policy()
            finally:
                if old is None:
                    os.environ.pop(eb.AIR_QUALITY_POLICY_ENV, None)
                else:
                    os.environ[eb.AIR_QUALITY_POLICY_ENV] = old


class SidecarFieldsTests(unittest.TestCase):
    """The published bundle keeps its frozen field names."""

    def test_sidecar_publishes_the_same_five_fields(self):
        path = ROOT / "data/v2/tools/build_now_sidecar.py"
        spec2 = importlib.util.spec_from_file_location("build_now_sidecar", path)
        sidecar = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(sidecar)
        place = {"opportunities": [{"genre_template": "marker"}]}
        fields = sidecar.air_quality_fields(
            place,
            {"pm_2_5": 21.5, "dust": 3.0, "aod_550nm": 0.15, "visibility": 28.0},
            altitude_m=1200.0)
        # air_quality_bonus carries the engine's ✦ verdict: the badge is rarer
        # than the class, so the client must not re-derive it from the class.
        self.assertEqual(sorted(fields),
                         ["air_quality_bonus", "air_quality_class",
                          "air_quality_genre", "aod_550nm", "dust", "pm_2_5"])

    def test_unknown_altitude_cloud_sea_card_carries_no_class(self):
        path = ROOT / "data/v2/tools/build_now_sidecar.py"
        spec2 = importlib.util.spec_from_file_location("build_now_sidecar_b", path)
        sidecar = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(sidecar)
        place = {"opportunities": [{"genre_template": "cloud_sea"}]}
        fields = sidecar.air_quality_fields(
            place,
            {"pm_2_5": 60.0, "dust": 80.0, "aod_550nm": 0.20, "visibility": 20.0},
            altitude_m=None)
        self.assertIsNone(fields["air_quality_class"])
        self.assertEqual(fields["air_quality_genre"], "cloud_sea")


if __name__ == "__main__":
    unittest.main()

class RareBadgeTests(unittest.TestCase):
    """Owner ruling 2026-12-02: the ✦ badge is RARER than EXTREME_CLEAR.

    A and B: pm<=8 / aod<=0.06 / dust<=15. C1: pm<=8 / aod<=0.10 / dust<=15.
    Visibility is NOT part of the badge gate: Open-Meteo caps it near 24 km in
    East Asia, so every TW place passed it unconditionally — a gate that never
    discriminates is not a gate. AOD carries the optical depth, which is what
    the badge is actually claiming.
    """

    def test_aod_012_is_extreme_clear_but_earns_no_badge(self):
        result = assess("mountain_view", vis=60.0, pm=5.0, aod=0.12, dust=5.0)
        self.assertEqual(result["air_quality_class"],
                         eb.AIR_QUALITY_EXTREME_CLEAR)
        self.assertFalse(result["bonus"], "AOD 0.12 is clear, not crystal-clear")

    def test_a_earns_it_exactly_at_the_rare_thresholds(self):
        result = assess("mountain_view", pm=8.0, aod=0.06, dust=15.0)
        self.assertTrue(result["bonus"])

    def test_visibility_never_decides_the_badge(self):
        # the source caps visibility at ~24 km in TW; a capped column must not
        # be able to veto a badge, so a low visibility still earns it.
        self.assertTrue(assess("mountain_view", pm=5.0, aod=0.05, dust=5.0, vis=3.0)["bonus"])

    def test_a_loses_it_one_step_past_any_single_input(self):
        cases = [dict(pm=8.1, aod=0.05, dust=5.0),
                 dict(pm=5.0, aod=0.07, dust=5.0),
                 dict(pm=5.0, aod=0.05, dust=15.1)]
        for kwargs in cases:
            with self.subTest(case=kwargs):
                self.assertFalse(assess("mountain_view", **kwargs)["bonus"])

    def test_c1_requires_pm_8_and_aod_0_10(self):
        self.assertTrue(assess("night_sky", pm=8.0, aod=0.10, dust=15.0)["bonus"])
        self.assertFalse(assess("night_sky", pm=8.1, aod=0.10, dust=15.0)["bonus"])
        self.assertFalse(assess("night_sky", pm=5.0, aod=0.11, dust=5.0)["bonus"])

    def test_b_uses_the_rare_thresholds_on_both_sides_of_the_split(self):
        for altitude in (400.0, 1200.0):
            with self.subTest(altitude=altitude):
                self.assertTrue(assess("cloud_sea", altitude=altitude,
                                       pm=8.0, aod=0.06, dust=15.0)["bonus"])
                self.assertFalse(assess("cloud_sea", altitude=altitude,
                                        pm=5.0, aod=0.07, dust=5.0)["bonus"])
