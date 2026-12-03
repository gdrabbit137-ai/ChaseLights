"""CL-PHYS-08 (as corrected by CL-PHYS-09): atmospheric transparency.

One OBJECTIVE class computed from the numbers, then a separate per-subject
application. The old CL-PHYS-08 file asserted the genre-bound thresholds that
CL-PHYS-09 removed (a place labelled 空氣良 on one card and 空氣略霾 on another);
every assertion here is on the corrected model:

  objective class (numbers only, all-of, any missing input => abstain)
    EXTREME_CLEAR  pm <= 12 AND aod <= 0.15 AND dust <= 20
    GOOD           pm <= 35 AND aod <= 0.45 AND dust <= 50
    HAZY           pm <= 75 AND aod <= 0.75 AND dust <= 150
    HEAVY_HAZE     above the HAZY row

  application (per subject class)
    A  HAZY -> degrade, HEAVY_HAZE -> fail, ✦ at EXTREME_CLEAR + vis >= 35 km
    B  camera altitude split at 800 m (see test_cl_phys_09_air_quality)
    C1 pm > 35 OR aod > 0.35 OR dust > 50 degrade; ✦ only at EXTREME_CLEAR
    C2 pm > 40 OR aod > 0.50 degrade; never a badge
    D  pm > 150 OR dust > 150 fail; never a degrade, never a badge

The threshold table itself lives in data/v2/policy/air-quality-rules.json and
is asserted there (test_cl_phys_09_air_quality.ThePolicySheetTests).
"""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(spec)
sys.modules["evaluate_batch"] = eb
spec.loader.exec_module(eb)

# CL-VIS-SRC: the leg marker is read from the adapter that produces the value —
# never restated as a literal in the engine or in this test.
def _adapter_visibility_source():
    path = ROOT / "packages/core-v2/adapters/open_meteo_batch.py"
    aspec = importlib.util.spec_from_file_location("open_meteo_batch", path)
    amod = importlib.util.module_from_spec(aspec)
    aspec.loader.exec_module(amod)
    return amod.VISIBILITY_SOURCE


ADAPTER_VISIBILITY_SOURCE = _adapter_visibility_source()


def eb_adapter_source():
    return ADAPTER_VISIBILITY_SOURCE


def available(value, unit=None):
    cell = {"value": value, "state": "AVAILABLE", "reason_code": None}
    if unit:
        cell["unit"] = unit
    return cell


def unavailable():
    return {"value": None, "state": "UNAVAILABLE", "reason_code": "NULL_OR_INVALID"}


def air(pm=10.0, aod=0.10, dust=5.0, vis=None, missing=(), vis_source=None):
    """An hour's cells; a name in `missing` is UNAVAILABLE (never a 0).

    `vis_source` mirrors the adapter's per-cell leg marker (CL-VIS-SRC): a
    visibility cell that carries no marker is exactly what the old producer
    emitted, and the published `visibility_source` must then be None.
    """
    cells = {}
    for name, value, unit in (("pm_2_5", pm, "µg/m³"),
                              ("aod_550nm", aod, "1"),
                              ("dust", dust, "µg/m³"),
                              ("visibility", vis, "km")):
        cells[name] = (unavailable() if (name in missing or value is None)
                       else available(value, unit))
    if vis_source:
        cells["visibility"]["source"] = vis_source
    return cells


def assess(genre, altitude=None, **kwargs):
    return eb.air_quality_assessment(air(**kwargs), genre=genre,
                                     altitude_m=altitude)


class ObjectiveClassTests(unittest.TestCase):
    """The class is a property of the air, never of the card's subject."""

    def test_class_is_identical_for_four_genres_at_the_same_hour(self):
        for genre in ("mountain_view", "night_sky", "sunset", "waterfall"):
            with self.subTest(genre=genre):
                self.assertEqual(assess(genre, pm=40.0, aod=0.20, dust=10.0)
                                 ["air_quality_class"], eb.AIR_QUALITY_HAZY)

    def test_class_boundaries_pm(self):
        self.assertEqual(assess("overlook", pm=11.9, aod=0.10, dust=5)
                         ["air_quality_class"], eb.AIR_QUALITY_EXTREME_CLEAR)
        self.assertEqual(assess("overlook", pm=12.1, aod=0.10, dust=5)
                         ["air_quality_class"], eb.AIR_QUALITY_GOOD)
        self.assertEqual(assess("overlook", pm=35.0, aod=0.10, dust=5)
                         ["air_quality_class"], eb.AIR_QUALITY_GOOD)
        self.assertEqual(assess("overlook", pm=35.1, aod=0.10, dust=5)
                         ["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertEqual(assess("overlook", pm=75.0, aod=0.10, dust=5)
                         ["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertEqual(assess("overlook", pm=75.1, aod=0.10, dust=5)
                         ["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)

    def test_all_three_inputs_must_hold_for_a_level(self):
        # PM2.5 alone would be EXTREME_CLEAR; the haze / dust vetoes the level.
        self.assertEqual(assess("city_night", pm=5.0, aod=0.60, dust=5.0)
                         ["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertEqual(assess("city_night", pm=5.0, aod=0.10, dust=60.0)
                         ["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertEqual(assess("city_night", pm=5.0, aod=0.10, dust=160.0)
                         ["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)

    def test_only_the_four_owner_classes_are_produced(self):
        samples = [dict(pm=2, aod=0.02, dust=1, vis=60),
                   dict(pm=21, aod=0.2, dust=10, vis=10),
                   dict(pm=40, aod=0.5, dust=80),
                   dict(pm=90, aod=0.9, dust=200)]
        for values in samples:
            for genre in ("city_night", "cloud_sea", "night_sky", "sunset",
                          "waterfall"):
                produced = eb.air_quality_assessment(
                    air(**values), genre=genre, altitude_m=1200.0)[
                        "air_quality_class"]
                self.assertIn(produced, eb.AIR_QUALITY_CLASSES)

    def test_labels_are_the_four_level_vocabulary(self):
        self.assertEqual(
            [eb.AIR_QUALITY_LABELS[k]["zh-TW"] for k in eb.AIR_QUALITY_CLASSES],
            ["極澄澈", "空氣良", "空氣略霾", "霧霾濃重"])


class ClassAApplicationTests(unittest.TestCase):
    """A long sight line consumes the class: HAZY demotes, HEAVY_HAZE vetoes."""

    def test_hazy_degrades_and_heavy_haze_fails(self):
        hazy = assess("mountain_view", pm=40.0, aod=0.20, dust=10.0)
        self.assertEqual(hazy["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertTrue(hazy["degrade"])
        self.assertFalse(hazy["fail"])
        heavy = assess("mountain_view", pm=90.0, aod=0.20, dust=10.0)
        self.assertEqual(heavy["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)
        self.assertTrue(heavy["fail"])

    def test_good_and_extreme_clear_do_not_degrade(self):
        for pm, aod, dust in ((30.0, 0.30, 30.0), (10.0, 0.10, 5.0)):
            with self.subTest(pm=pm):
                result = assess("city_night", pm=pm, aod=aod, dust=dust)
                self.assertFalse(result["degrade"])
                self.assertFalse(result["fail"])

    def test_all_four_class_a_genres_share_the_application(self):
        for genre in ("city_night", "blue_hour_city", "overlook", "mountain_view"):
            with self.subTest(genre=genre):
                self.assertTrue(assess(genre, pm=40, aod=0.2, dust=10)["degrade"])
                self.assertFalse(assess(genre, pm=30, aod=0.2, dust=10)["degrade"])

    def test_badge_needs_rare_aerosol_purity_and_no_visibility_term(self):
        # Owner ruling (policy badge: pm<=8, aod<=0.06, dust<=15, NO visibility
        # term - the TW/JP visibility column saturates near 24 km, so a
        # visibility threshold was a silent zero). These assertions follow the
        # POLICY FILE, not the 35 km rule the sheet carried before the ruling.
        self.assertTrue(assess("mountain_view", pm=8.0, aod=0.06, dust=15.0,
                               vis=5.0)["bonus"])
        self.assertFalse(assess("mountain_view", pm=8.1, aod=0.06, dust=15.0,
                                vis=60.0)["bonus"])
        # A GOOD class never earns the badge, however far it can see.
        self.assertFalse(assess("mountain_view", pm=30.0, aod=0.30, dust=30.0,
                                vis=60.0)["bonus"])


class ClassBCloudSeaTests(unittest.TestCase):
    """A cloud sea needs to know which air mass the camera stands in."""

    def test_unknown_altitude_abstains(self):
        result = assess("cloud_sea", pm=10.0, aod=0.10, dust=5.0)
        self.assertEqual(result["state"], eb.AIR_QUALITY_ABSENT)
        self.assertIsNone(result["air_quality_class"])
        self.assertEqual(result["reason_code"], eb.AIR_QUALITY_ALTITUDE_REASON)
        self.assertIn("altitude_m", result["missing_inputs"])

    def test_high_camera_sees_the_grid_particulates(self):
        result = assess("cloud_sea", altitude=1200.0, pm=60.0, aod=0.20,
                        dust=10.0)
        self.assertEqual(result["subject_class"], eb.SUBJECT_CLASS_B)
        self.assertTrue(result["degrade"])
        self.assertTrue(assess("cloud_sea", altitude=1200.0, pm=90.0,
                               aod=0.20, dust=10.0)["fail"])

    def test_badge_uses_the_rare_thresholds_on_both_sides_of_the_split(self):
        self.assertTrue(assess("cloud_sea", altitude=1200.0, pm=8.0,
                               aod=0.06, dust=15.0, vis=5.0)["bonus"])
        self.assertTrue(assess("cloud_sea", altitude=400.0, pm=8.0,
                               aod=0.06, dust=15.0, vis=5.0)["bonus"])


class ClassCNightSkyTests(unittest.TestCase):
    def test_degrade_boundaries(self):
        self.assertFalse(assess("night_sky", pm=35.0, aod=0.2, dust=10)["degrade"])
        self.assertTrue(assess("night_sky", pm=35.1, aod=0.2, dust=10)["degrade"])
        self.assertFalse(assess("star_trails", pm=10, aod=0.35, dust=10)["degrade"])
        self.assertTrue(assess("star_trails", pm=10, aod=0.36, dust=10)["degrade"])
        self.assertFalse(assess("night_sky", pm=10, aod=0.2, dust=50.0)["degrade"])
        self.assertTrue(assess("night_sky", pm=10, aod=0.2, dust=50.1)["degrade"])

    def test_badge_only_at_extreme_clear(self):
        # C1 rare thresholds: pm<=8, aod<=0.10, dust<=15 (owner ruling).
        self.assertTrue(assess("night_sky", pm=8.0, aod=0.10, dust=15.0)["bonus"])
        self.assertFalse(assess("night_sky", pm=8.1, aod=0.10, dust=15.0)["bonus"])
        self.assertFalse(assess("night_sky", pm=8.0, aod=0.11, dust=15.0)["bonus"])

    def test_night_sky_never_vetoes(self):
        result = assess("night_sky", pm=200.0, aod=1.2, dust=300.0)
        self.assertFalse(result["fail"])
        self.assertTrue(result["degrade"])


class TwilightToleranceTests(unittest.TestCase):
    """Tightened to 40 / 0.50, and never a badge."""

    def test_degrade_boundaries(self):
        for genre in ("sunrise", "sunset", "golden_hour", "alpenglow"):
            with self.subTest(genre=genre):
                result = assess(genre, pm=39.0, aod=0.20, dust=10.0)
                self.assertEqual(result["subject_class"],
                                 eb.SUBJECT_CLASS_C_TWILIGHT)
                self.assertFalse(result["degrade"])
                self.assertTrue(assess(genre, pm=41.0, aod=0.20,
                                       dust=10.0)["degrade"])
                self.assertFalse(assess(genre, pm=10.0, aod=0.49,
                                        dust=10.0)["degrade"])
                self.assertTrue(assess(genre, pm=10.0, aod=0.51,
                                       dust=10.0)["degrade"])

    def test_no_bonus_however_clear(self):
        for genre in ("sunrise", "sunset", "golden_hour", "alpenglow"):
            with self.subTest(genre=genre):
                result = assess(genre, pm=2.0, aod=0.02, dust=2.0, vis=60.0)
                self.assertFalse(result["bonus"])
                self.assertEqual(result["air_quality_class"],
                                 eb.AIR_QUALITY_EXTREME_CLEAR)


class ClassDCloseSubjectTests(unittest.TestCase):
    """Sight line < 500 m: no haze degrade, no badge, only an extreme."""

    def test_pm_at_the_extreme_line_is_not_a_failure(self):
        result = assess("waterfall", pm=150.0, aod=0.9, dust=100.0, vis=45.0)
        self.assertFalse(result["fail"])
        self.assertFalse(result["degrade"])
        self.assertFalse(result["bonus"])

    def test_pm_above_the_extreme_line_fails(self):
        result = assess("waterfall", pm=150.1, aod=0.1, dust=10.0)
        self.assertTrue(result["fail"])

    def test_dust_above_the_extreme_line_fails(self):
        result = assess("misty_forest", pm=10.0, aod=0.1, dust=150.1)
        self.assertTrue(result["fail"])
        self.assertFalse(assess("misty_forest", pm=10.0, aod=0.1,
                                dust=149.9)["fail"])

    def test_no_degrade_in_between(self):
        # PM2.5 120 / AOD 0.9 is a HEAVY_HAZE class, but a 200 m subject is not
        # degraded by it — only the explicit extreme vetoes.
        result = assess("misty_forest", pm=120.0, aod=0.8, dust=100.0)
        self.assertFalse(result["degrade"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)

    def test_never_a_bonus(self):
        for genre in ("waterfall", "misty_forest", "geological_landform",
                      "seasonal_plant", "firefly", "overcast_soft"):
            with self.subTest(genre=genre):
                result = assess(genre, pm=8.0, aod=0.05, dust=2.0, vis=45.0)
                self.assertEqual(result["subject_class"], eb.SUBJECT_CLASS_D)
                self.assertFalse(result["bonus"])
                self.assertEqual(result["air_quality_class"],
                                 eb.AIR_QUALITY_EXTREME_CLEAR)


class UnavailableInputTests(unittest.TestCase):
    """A missing input is never a 0 and never a silent 'clean air'."""

    def test_any_missing_input_abstains(self):
        for name in ("pm_2_5", "aod_550nm", "dust"):
            with self.subTest(missing=name):
                result = eb.air_quality_assessment(
                    air(missing=(name,)), genre="mountain_view")
                self.assertEqual(result["state"], eb.AIR_QUALITY_ABSENT)
                self.assertIsNone(result["air_quality_class"])
                self.assertFalse(result["degrade"])
                self.assertFalse(result["fail"])
                self.assertFalse(result["bonus"])
                self.assertIn(name, result["missing_inputs"])
                self.assertEqual(result["reason_code"],
                                 eb.AIR_QUALITY_ABSENT_REASON)

    def test_absent_cells_are_not_zero(self):
        result = eb.air_quality_assessment({}, genre="city_night")
        self.assertIsNone(result["pm_2_5"])
        self.assertIsNone(result["aod_550nm"])
        self.assertIsNone(result["dust"])
        self.assertIsNone(result["air_quality_class"])


class GatePlumbingTests(unittest.TestCase):
    """The gate clause, the demotion predicate and the published fields."""

    def gate(self, genre, altitude=None):
        return eb.air_quality_gate_for({"genre_template": genre}, altitude)[0]

    def test_gate_is_required_and_class_bound(self):
        self.assertEqual(self.gate("cloud_sea")["subject_class"],
                         eb.SUBJECT_CLASS_B)
        self.assertEqual(self.gate("city_night")["role"], "REQUIRED")
        self.assertEqual(self.gate("city_night")["metric"], eb.AIR_QUALITY_METRIC)

    def test_gate_binds_the_camera_altitude(self):
        gate = self.gate("cloud_sea", 1200.0)
        bound = eb.air_quality_state(gate, air(pm=60.0, aod=0.20, dust=10.0))
        self.assertEqual(bound["state"], "AVAILABLE")
        self.assertTrue(bound["air_quality"]["degrade"])

    def test_gate_verdict_passes_a_hazy_hour(self):
        # HAZY is a demotion, not a veto: the clause PASSES so the hour keeps
        # its status and only its tier ceiling moves.
        condition = self.gate("mountain_view")
        verdict, detail = eb.condition_verdict(
            condition, air(pm=40, aod=0.2, dust=10), {})
        self.assertEqual(verdict, "PASS")
        self.assertIn("HAZY", detail)

    def test_gate_verdict_fails_heavy_haze(self):
        condition = self.gate("mountain_view")
        verdict, _detail = eb.condition_verdict(
            condition, air(pm=90, aod=0.2, dust=10), {})
        self.assertEqual(verdict, "FAIL")

    def test_gate_abstains_without_evidence(self):
        condition = self.gate("mountain_view")
        verdict, detail = eb.condition_verdict(
            condition, air(missing=("dust",)), {})
        self.assertEqual(verdict, "PASS")
        self.assertIn("AIR_QUALITY_UNVERIFIED", detail)
        self.assertIsNone(eb.condition_value(
            condition, air(missing=("dust",)), {}))

    def test_hour_status_turns_a_fail_into_unfavorable(self):
        condition = self.gate("city_night")
        states = {condition["id"]: eb.condition_verdict(
            condition, air(pm=90, aod=0.2, dust=10), {})[0]}
        roles = {condition["id"]: "REQUIRED"}
        status, fails, _unknowns = eb.hour_status(roles, states)
        self.assertEqual(status, "UNFAVORABLE")
        self.assertEqual(fails, [condition["id"]])

    def test_demotion_predicate(self):
        hazy = eb.air_quality_assessment(air(pm=40, aod=0.2, dust=10),
                                         genre="city_night")
        heavy = eb.air_quality_assessment(air(pm=90, aod=0.2, dust=10),
                                          genre="city_night")
        absent = eb.air_quality_assessment(air(missing=("pm_2_5",)),
                                           genre="city_night")
        self.assertTrue(eb.air_quality_demotes(hazy, "PASS"))
        self.assertFalse(eb.air_quality_demotes(heavy, "FAIL"))
        self.assertFalse(eb.air_quality_demotes(absent, "PASS"))

    def test_published_fields_carry_the_numbers_and_the_class(self):
        assessment = eb.air_quality_assessment(
            air(pm=21.5, aod=0.15, dust=3.0, vis=24.1,
                vis_source=eb_adapter_source()), genre="city_night")
        fields = eb.air_quality_hour_fields(assessment)
        self.assertEqual(fields, {"air_quality_class": eb.AIR_QUALITY_GOOD,
                                  "pm_2_5": 21.5, "dust": 3.0,
                                  "aod_550nm": 0.15, "visibility": 24.1,
                                  # CL-VIS-SRC: the leg the number came from
                                  # rides the same published row.
                                  "visibility_source": eb_adapter_source()})
        detail = eb.air_quality_detail(assessment)
        self.assertEqual(detail["labels"]["zh-TW"], "空氣良")
        self.assertEqual(detail["subject_class"], eb.SUBJECT_CLASS_A)
        self.assertEqual(detail["visibility_source"], eb_adapter_source())


class GenreCoverageTests(unittest.TestCase):
    def test_every_shipped_genre_has_a_subject_class(self):
        genres = set()
        for path in sorted((ROOT / "data/v2/templates").glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc.get("template_id"):
                genres.add(doc["template_id"])
        self.assertGreater(len(genres), 15)
        rules = eb.air_quality_subject_rules()
        mapped = {genre for rule in rules.values()
                  for genre in rule.get("genres") or ()}
        missing = sorted(g for g in genres if g not in mapped)
        self.assertEqual(missing, [], "genres with no subject class")

    def test_owner_named_genres_map_to_the_owner_classes(self):
        expected = {
            "city_night": eb.SUBJECT_CLASS_A,
            "blue_hour_city": eb.SUBJECT_CLASS_A,
            "overlook": eb.SUBJECT_CLASS_A,
            "mountain_view": eb.SUBJECT_CLASS_A,
            "cloud_sea": eb.SUBJECT_CLASS_B,
            "night_sky": eb.SUBJECT_CLASS_C,
            "star_trails": eb.SUBJECT_CLASS_C,
            "sunrise": eb.SUBJECT_CLASS_C_TWILIGHT,
            "sunset": eb.SUBJECT_CLASS_C_TWILIGHT,
            "golden_hour": eb.SUBJECT_CLASS_C_TWILIGHT,
            "alpenglow": eb.SUBJECT_CLASS_C_TWILIGHT,
        }
        for genre, klass in expected.items():
            with self.subTest(genre=genre):
                self.assertEqual(eb.subject_class_for_genre(genre), klass)

    def test_unclassified_genre_is_skipped_not_judged_as_class_a(self):
        """CL-PHYS-10: no declaration => skip, never a fabricated class A.

        The old rule ("judged as the strictest reasonable case") is what
        graded an erupting Kilauea hour on PM2.5 and failed it.
        """
        default = eb.air_quality_policy()["default_subject_class"]
        self.assertEqual(default, "UNSPECIFIED")
        self.assertIsNone(eb.subject_class_for_genre("future_genre"))
        assessment = eb.air_quality_assessment(
            air(pm=180.0, aod=3.0, dust=20.0), genre="future_genre")
        self.assertEqual(assessment["reason_code"],
                         eb.AIR_QUALITY_UNSPECIFIED_REASON)
        self.assertFalse(assessment["fail"])
        self.assertFalse(assessment["degrade"])
        self.assertEqual(eb.air_quality_conditions_for({}, {"genre_template": "future_genre"}), [])


class AdapterCellTests(unittest.TestCase):
    """The AQ request carries pm_2_5 + dust and never zero-fills them."""

    HOURS = 3

    def _payload(self, **overrides):
        from datetime import datetime, timezone
        base = 1750000000 - (1750000000 % 3600)
        times = [base + 3600 * i for i in range(self.HOURS)]
        forecast = {"latitude": 25.0, "longitude": 121.6, "elevation": 12.0,
                    "hourly": {"time": times}}
        for field in ("temperature_2m", "dew_point_2m", "relative_humidity_2m",
                      "cloudcover_low", "cloudcover_mid", "cloudcover_high",
                      "cloudcover", "wind_speed_10m", "visibility", "precipitation",
                      "precipitation_probability", "snowfall", "snow_depth",
                      "temperature_925hPa", "relative_humidity_925hPa",
                      "temperature_850hPa", "relative_humidity_850hPa",
                      "wind_speed_850hPa", "temperature_700hPa",
                      "relative_humidity_700hPa", "wind_speed_700hPa",
                      "temperature_600hPa", "relative_humidity_600hPa",
                      "wind_speed_600hPa"):
            forecast["hourly"][field] = [1.0] * self.HOURS
        stamps = [datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:00")
                  for t in times]
        aq = {"hourly": {"time": stamps,
                         "aerosol_optical_depth": [0.2] * self.HOURS,
                         "pm2_5": [21.5, 36.0, None],
                         "dust": [3.0, 4.0, None]}}
        aq.update(overrides)
        return forecast, aq

    def _artifact(self, **overrides):
        forecast, aq = self._payload(**overrides)
        return _adapter()._artifact_from_payload(
            25.0, 121.6, forecast, "https://f", "sha-f", aq,
            "https://aq", "sha-aq", "2026-11-30T14:00:00Z")

    def test_resident_particulate_cells(self):
        artifact = self._artifact()
        first = artifact["hours"][0]["values"]
        self.assertEqual(first["pm_2_5"], {"value": 21.5, "unit": "µg/m³",
                                           "state": "AVAILABLE",
                                           "reason_code": None})
        self.assertEqual(first["dust"]["value"], 3.0)
        self.assertEqual(first["dust"]["unit"], "µg/m³")

    def test_null_provider_values_stay_unavailable(self):
        artifact = self._artifact()
        third = artifact["hours"][2]["values"]
        self.assertEqual(third["pm_2_5"]["state"], "UNAVAILABLE")
        self.assertIsNone(third["pm_2_5"]["value"])
        self.assertEqual(third["dust"]["state"], "UNAVAILABLE")

    def test_absent_field_is_unavailable_not_zero(self):
        forecast, aq = self._payload()
        del aq["hourly"]["dust"]
        artifact = _adapter()._artifact_from_payload(
            25.0, 121.6, forecast, "https://f", "sha-f", aq,
            "https://aq", "sha-aq", "2026-11-30T14:00:00Z")
        for row in artifact["hours"]:
            self.assertEqual(row["values"]["dust"]["state"], "UNAVAILABLE")
            self.assertIsNone(row["values"]["dust"]["value"])

    def test_hours_past_the_aq_axis_stay_unavailable(self):
        # The AQ axis ends earlier than the forecast axis (the 168 h CAMS
        # ceiling): those hours must carry UNAVAILABLE particles, not 0.
        forecast, aq = self._payload()
        aq_hourly = aq["hourly"]
        aq_hourly["time"] = aq_hourly["time"][:1]
        for field in ("aerosol_optical_depth", "pm2_5", "dust"):
            aq_hourly[field] = aq_hourly[field][:1]
        artifact = _adapter()._artifact_from_payload(
            25.0, 121.6, forecast, "https://f", "sha-f", aq,
            "https://aq", "sha-aq", "2026-11-30T14:00:00Z")
        self.assertEqual(artifact["hours"][0]["values"]["pm_2_5"]["state"],
                         "AVAILABLE")
        for row in artifact["hours"][1:]:
            self.assertEqual(row["values"]["pm_2_5"]["state"], "UNAVAILABLE")
            self.assertEqual(row["values"]["aod_550nm"]["state"], "UNAVAILABLE")

    def test_request_and_provenance_list_both_fields(self):
        adapter = _adapter()
        self.assertIn("pm2_5", adapter.AQ_FIELDS)
        self.assertIn("dust", adapter.AQ_FIELDS)
        params = adapter._aq_params(25.0, 121.6, 384)
        self.assertIn("pm2_5", params["hourly"])
        self.assertIn("dust", params["hourly"])
        self.assertEqual(params["forecast_hours"],
                         str(adapter.AQ_MAX_FORECAST_HOURS))
        artifact = self._artifact()
        self.assertEqual(artifact["sources"][1]["fields"], adapter.AQ_FIELDS)

    def test_missing_aq_payload_degrades_to_unavailable(self):
        # The batch path can hand over aq=None when the AQ chunk failed; the
        # artifact must still be produced with UNAVAILABLE particles.
        forecast, _aq = self._payload()
        artifact = _adapter()._artifact_from_payload(
            25.0, 121.6, forecast, "https://f", "sha-f", None,
            "https://aq", None, "2026-11-30T14:00:00Z")
        for row in artifact["hours"]:
            self.assertEqual(row["values"]["pm_2_5"]["state"], "UNAVAILABLE")


ADAPTER_MODULE = None


def _adapter():
    """The real batch adapter module (loaded once per test process)."""
    global ADAPTER_MODULE
    if ADAPTER_MODULE is None:
        path = ROOT / "packages/core-v2/adapters/open_meteo_batch.py"
        spec = importlib.util.spec_from_file_location("open_meteo_batch_phys08",
                                                      path)
        ADAPTER_MODULE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ADAPTER_MODULE)
    return ADAPTER_MODULE


if __name__ == "__main__":
    unittest.main()
