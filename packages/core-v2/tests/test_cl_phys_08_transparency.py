"""CL-PHYS-08: atmospheric transparency (PM2.5 + AOD), four subject classes.

Everything here is a pure predicate plus one adapter-shape test. The physics
table is the owner's (2026-11-30) and is asserted EXACTLY at each boundary
(34.9 / 35.0 / 35.1 µg/m³, AOD 0.44 / 0.45 / 0.46, ...), because an off-by-one
here silently mislabels a shootable sky.

Class table (one function, `air_quality_assessment`, used by every genre):
  A  long sight line      degrade PM2.5 > 35 OR AOD > 0.45; FAIL > 75 / > 0.75;
                          bonus vis >= 35 km AND (PM2.5 <= 12 OR AOD <= 0.15)
  B  above boundary layer degrade AOD > 0.50 only (valley PM2.5 irrelevant);
                          no FAIL; bonus vis >= 40 km AND AOD <= 0.15
  C  night sky            degrade PM2.5 > 35 OR AOD > 0.35;
                          bonus PM2.5 <= 10 AND AOD <= 0.12
  CT twilight genres      degrade PM2.5 > 55 OR AOD > 0.65; no bonus
  D  close subject        FAIL PM2.5 > 150 only; no degrade, no bonus ever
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


def available(value, unit=None):
    cell = {"value": value, "state": "AVAILABLE", "reason_code": None}
    if unit:
        cell["unit"] = unit
    return cell


def unavailable():
    return {"value": None, "state": "UNAVAILABLE", "reason_code": "NULL_OR_INVALID"}


def air(pm=None, aod=None, dust=None, vis=None, pm_missing=False):
    values = {}
    values["pm_2_5"] = unavailable() if pm_missing else (available(pm, "µg/m³") if pm is not None else unavailable())
    if aod is not None:
        values["aod_550nm"] = available(aod, "1")
    if dust is not None:
        values["dust"] = available(dust, "µg/m³")
    if vis is not None:
        values["visibility"] = available(vis, "km")
    return values


def assess(genre, **kwargs):
    return eb.air_quality_assessment(air(**kwargs), genre=genre)


class ClassADegradeBoundaryTests(unittest.TestCase):
    """PM2.5 35 and AOD 0.45 — the ✓ 推薦 -> ○ 可拍 line."""

    def test_pm_just_below_the_line_is_good(self):
        result = assess("mountain_view", pm=34.9, aod=0.2)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)
        self.assertFalse(result["degrade"])

    def test_pm_exactly_at_the_line_is_not_degraded(self):
        # The owner's rule is `> 35`, not `>= 35`.
        result = assess("mountain_view", pm=35.0, aod=0.2)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)

    def test_pm_just_above_the_line_is_hazy(self):
        result = assess("mountain_view", pm=35.1, aod=0.2)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HAZY)
        self.assertTrue(result["degrade"])

    def test_aod_just_below_the_line_is_good(self):
        result = assess("overlook", pm=10, aod=0.44, vis=20)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)

    def test_aod_just_above_the_line_is_hazy(self):
        result = assess("overlook", pm=10, aod=0.46, vis=20)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HAZY)

    def test_all_four_class_a_genres_share_the_rule(self):
        for genre in ("city_night", "blue_hour_city", "overlook", "mountain_view"):
            with self.subTest(genre=genre):
                self.assertTrue(assess(genre, pm=40, aod=0.2)["degrade"])
                self.assertFalse(assess(genre, pm=30, aod=0.2)["degrade"])


class ClassAFailTests(unittest.TestCase):
    """PM2.5 75 / AOD 0.75 — the ONLY hard vetoes for a long sight line."""

    def test_pm_below_the_fail_line_only_degrades(self):
        result = assess("city_night", pm=74.9, aod=0.2)
        self.assertTrue(result["degrade"])
        self.assertFalse(result["fail"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HAZY)

    def test_pm_above_the_fail_line_fails_the_subject(self):
        result = assess("city_night", pm=75.1, aod=0.2)
        self.assertTrue(result["fail"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)

    def test_aod_above_the_fail_line_fails_the_subject(self):
        result = assess("mountain_view", pm=10, aod=0.76)
        self.assertTrue(result["fail"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)

    def test_aod_below_the_fail_line_only_degrades(self):
        result = assess("mountain_view", pm=10, aod=0.74)
        self.assertFalse(result["fail"])
        self.assertTrue(result["degrade"])


class ClassABonusTests(unittest.TestCase):
    """EXTREME_CLEAR: visibility >= 35 km AND (PM2.5 <= 12 OR AOD <= 0.15)."""

    def test_bonus_at_the_boundary(self):
        result = assess("mountain_view", pm=12.0, aod=0.2, vis=35.0)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_EXTREME_CLEAR)
        self.assertTrue(result["bonus"])

    def test_no_bonus_one_tenth_of_a_km_short(self):
        result = assess("mountain_view", pm=12.0, aod=0.2, vis=34.9)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)

    def test_no_bonus_just_above_the_pm_line(self):
        result = assess("mountain_view", pm=12.1, aod=0.3, vis=40.0)
        self.assertFalse(result["bonus"])

    def test_aod_branch_of_the_bonus(self):
        result = assess("mountain_view", pm=25.0, aod=0.15, vis=40.0)
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_EXTREME_CLEAR)
        self.assertFalse(assess("mountain_view", pm=25.0, aod=0.16, vis=40.0)["bonus"])

    def test_missing_visibility_never_bonuses(self):
        result = assess("mountain_view", pm=2.0, aod=0.05)
        self.assertFalse(result["bonus"])


class ClassBCloudSeaTests(unittest.TestCase):
    """A cloud sea is judged ABOVE the boundary layer: the valley cannot veto it."""

    def test_polluted_valley_does_not_veto_a_clean_upper_air_cloud_sea(self):
        # PM2.5 90 would FAIL class A outright; at the viewpoint AOD 0.20 is
        # clean, so the subject is untouched by the basin's pollution.
        result = assess("cloud_sea", pm=90.0, aod=0.20, vis=20.0)
        self.assertFalse(result["fail"])
        self.assertFalse(result["degrade"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)
        self.assertEqual(result["subject_class"], eb.SUBJECT_CLASS_B)

    def test_high_altitude_aod_degrades(self):
        self.assertFalse(assess("cloud_sea", pm=10, aod=0.50)["degrade"])
        self.assertTrue(assess("cloud_sea", pm=10, aod=0.51)["degrade"])

    def test_bonus_requires_both_visibility_and_aod(self):
        self.assertEqual(assess("cloud_sea", aod=0.15, vis=40.0)["air_quality_class"],
                         eb.AIR_QUALITY_EXTREME_CLEAR)
        self.assertFalse(assess("cloud_sea", aod=0.15, vis=39.9)["bonus"])
        self.assertFalse(assess("cloud_sea", aod=0.16, vis=45.0)["bonus"])

    def test_cloud_sea_never_fails_on_particulates(self):
        result = assess("cloud_sea", pm=300.0, aod=0.9, vis=5.0)
        self.assertFalse(result["fail"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HAZY)


class ClassCNightSkyTests(unittest.TestCase):
    def test_degrade_boundaries(self):
        self.assertFalse(assess("night_sky", pm=35.0, aod=0.2)["degrade"])
        self.assertTrue(assess("night_sky", pm=35.1, aod=0.2)["degrade"])
        self.assertFalse(assess("star_trails", pm=10, aod=0.35)["degrade"])
        self.assertTrue(assess("star_trails", pm=10, aod=0.36)["degrade"])

    def test_extreme_clear_needs_both(self):
        self.assertEqual(assess("night_sky", pm=10.0, aod=0.12)["air_quality_class"],
                         eb.AIR_QUALITY_EXTREME_CLEAR)
        self.assertFalse(assess("night_sky", pm=10.1, aod=0.12)["bonus"])
        self.assertFalse(assess("night_sky", pm=10.0, aod=0.13)["bonus"])

    def test_night_sky_never_fails(self):
        self.assertFalse(assess("night_sky", pm=200.0, aod=1.2)["fail"])


class TwilightToleranceTests(unittest.TestCase):
    """Aerosol helps the afterglow: high tolerance AND no low-AOD bonus."""

    def test_degrade_boundaries(self):
        for genre in ("sunrise", "sunset", "golden_hour", "alpenglow"):
            with self.subTest(genre=genre):
                self.assertEqual(assess(genre, pm=55.0, aod=0.2)["subject_class"],
                                 eb.SUBJECT_CLASS_C_TWILIGHT)
                self.assertFalse(assess(genre, pm=55.0, aod=0.2)["degrade"])
                self.assertTrue(assess(genre, pm=55.1, aod=0.2)["degrade"])
                self.assertFalse(assess(genre, pm=10, aod=0.65)["degrade"])
                self.assertTrue(assess(genre, pm=10, aod=0.66)["degrade"])

    def test_no_bonus_however_clear(self):
        for genre in ("sunrise", "sunset", "golden_hour", "alpenglow"):
            with self.subTest(genre=genre):
                result = assess(genre, pm=2.0, aod=0.02, vis=60.0)
                self.assertFalse(result["bonus"])
                self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)


class ClassDCloseSubjectTests(unittest.TestCase):
    """Sight line < 500 m: no haze degrade, no bonus, only an extreme."""

    def test_pm_at_the_extreme_line_is_not_a_failure(self):
        result = assess("waterfall", pm=150.0, aod=0.9, vis=45.0)
        self.assertFalse(result["fail"])
        self.assertFalse(result["degrade"])

    def test_pm_above_the_extreme_line_fails(self):
        result = assess("waterfall", pm=150.1)
        self.assertTrue(result["fail"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)

    def test_no_degrade_between_the_extremes(self):
        # PM2.5 120 is extreme for class A but a gorge waterfall is 200 m away.
        result = assess("misty_forest", pm=120.0, aod=0.8)
        self.assertFalse(result["degrade"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)

    def test_never_a_bonus_even_with_45_km_visibility(self):
        for genre in ("waterfall", "misty_forest", "geological_landform",
                      "seasonal_plant", "firefly", "overcast_soft"):
            with self.subTest(genre=genre):
                result = assess(genre, pm=8.0, aod=0.05, vis=45.0)
                self.assertEqual(result["subject_class"], eb.SUBJECT_CLASS_D)
                self.assertFalse(result["bonus"])
                self.assertNotEqual(result["air_quality_class"],
                                    eb.AIR_QUALITY_EXTREME_CLEAR)


class UnavailableInputTests(unittest.TestCase):
    """A missing PM2.5 is never a 0 and never a silent 'clean air'."""

    def test_missing_pm_and_aod_abstains(self):
        result = eb.air_quality_assessment(air(pm_missing=True), genre="mountain_view")
        self.assertEqual(result["state"], eb.AIR_QUALITY_ABSENT)
        self.assertIsNone(result["air_quality_class"])
        self.assertFalse(result["degrade"])
        self.assertFalse(result["bonus"])
        self.assertIn("pm_2_5", result["missing_inputs"])
        self.assertEqual(result["reason_code"], eb.AIR_QUALITY_ABSENT_REASON)

    def test_missing_pm_never_degrades_or_bonuses(self):
        # AOD neutral, visibility excellent: nothing to degrade, nothing to
        # award — the PM2.5 half simply abstains.
        result = eb.air_quality_assessment(
            air(pm_missing=True, aod=0.2, vis=45.0), genre="mountain_view")
        self.assertFalse(result["degrade"])
        self.assertFalse(result["bonus"])
        self.assertEqual(result["air_quality_class"], eb.AIR_QUALITY_GOOD)
        self.assertIn("pm_2_5", result["missing_inputs"])

    def test_missing_pm_is_reported_but_aod_evidence_still_counts(self):
        # An AOD of 0.8 IS heavy haze; the judgement uses the evidence it has
        # and names the missing half instead of pretending the air is clean.
        result = eb.air_quality_assessment(
            air(pm_missing=True, aod=0.8), genre="mountain_view")
        self.assertTrue(result["fail"])
        self.assertIn("pm_2_5", result["missing_inputs"])

    def test_class_b_does_not_depend_on_pm(self):
        result = eb.air_quality_assessment(air(pm_missing=True, aod=0.2),
                                           genre="cloud_sea")
        self.assertEqual(result["state"], "JUDGED")
        self.assertFalse(result["fail"])
        self.assertFalse(result["degrade"])

    def test_class_d_without_pm_abstains(self):
        result = eb.air_quality_assessment(air(pm_missing=True, aod=0.05),
                                           genre="waterfall")
        self.assertEqual(result["state"], eb.AIR_QUALITY_ABSENT)

    def test_absent_cells_are_not_zero(self):
        result = eb.air_quality_assessment({}, genre="city_night")
        self.assertIsNone(result["pm_2_5"])
        self.assertIsNone(result["aod_550nm"])
        self.assertIsNone(result["air_quality_class"])


class GatePlumbingTests(unittest.TestCase):
    """The gate clause, the demotion predicate and the published fields."""

    def gate(self, genre):
        return eb.air_quality_gate_for({"genre_template": genre})[0]

    def test_gate_is_required_and_class_bound(self):
        self.assertEqual(self.gate("cloud_sea")["subject_class"], eb.SUBJECT_CLASS_B)
        self.assertEqual(self.gate("city_night")["role"], "REQUIRED")
        self.assertEqual(self.gate("city_night")["metric"], eb.AIR_QUALITY_METRIC)

    def test_gate_verdict_passes_a_hazy_hour(self):
        # HAZY is a demotion, not a veto: the clause PASSES so the hour keeps
        # its status and only its tier ceiling moves.
        condition = self.gate("mountain_view")
        verdict, detail = eb.condition_verdict(condition, air(pm=40, aod=0.2), {})
        self.assertEqual(verdict, "PASS")
        self.assertIn("HAZY", detail)

    def test_gate_verdict_fails_heavy_haze(self):
        condition = self.gate("mountain_view")
        verdict, _detail = eb.condition_verdict(condition, air(pm=90, aod=0.2), {})
        self.assertEqual(verdict, "FAIL")

    def test_gate_abstains_without_evidence(self):
        condition = self.gate("mountain_view")
        verdict, detail = eb.condition_verdict(condition, air(pm_missing=True), {})
        self.assertEqual(verdict, "PASS")
        self.assertIn("AIR_QUALITY_UNVERIFIED", detail)
        self.assertIsNone(eb.condition_value(condition, air(pm_missing=True), {}))

    def test_hour_status_turns_a_fail_into_unfavorable(self):
        condition = self.gate("city_night")
        states = {condition["id"]: eb.condition_verdict(
            condition, air(pm=90, aod=0.2), {})[0]}
        roles = {condition["id"]: "REQUIRED"}
        status, fails, _unknowns = eb.hour_status(roles, states)
        self.assertEqual(status, "UNFAVORABLE")
        self.assertEqual(fails, [condition["id"]])

    def test_demotion_predicate(self):
        hazy = eb.air_quality_assessment(air(pm=40, aod=0.2), genre="city_night")
        heavy = eb.air_quality_assessment(air(pm=90, aod=0.2), genre="city_night")
        absent = eb.air_quality_assessment(air(pm_missing=True), genre="city_night")
        self.assertTrue(eb.air_quality_demotes(hazy, "PASS"))
        self.assertFalse(eb.air_quality_demotes(heavy, "FAIL"))
        self.assertFalse(eb.air_quality_demotes(absent, "PASS"))

    def test_published_fields_carry_the_numbers_and_the_class(self):
        assessment = eb.air_quality_assessment(
            air(pm=21.5, aod=0.15, dust=3.0, vis=24.1), genre="city_night")
        fields = eb.air_quality_hour_fields(assessment)
        self.assertEqual(fields, {"air_quality_class": eb.AIR_QUALITY_GOOD,
                                  "pm_2_5": 21.5, "dust": 3.0,
                                  "aod_550nm": 0.15, "visibility": 24.1})
        detail = eb.air_quality_detail(assessment)
        self.assertEqual(detail["labels"]["zh-TW"], "空氣良")
        self.assertEqual(detail["subject_class"], eb.SUBJECT_CLASS_A)

    def test_only_the_four_owner_classes_are_produced(self):
        samples = [air(pm=2, aod=0.02, vis=60), air(pm=21, aod=0.2, vis=10),
                   air(pm=40, aod=0.5), air(pm=90, aod=0.9)]
        for values in samples:
            for genre in ("city_night", "cloud_sea", "night_sky", "sunset",
                          "waterfall"):
                produced = eb.air_quality_assessment(values, genre=genre)[
                    "air_quality_class"]
                if produced is not None:
                    self.assertIn(produced, eb.AIR_QUALITY_CLASSES)

    def test_labels_are_the_four_level_vocabulary(self):
        self.assertEqual(
            [eb.AIR_QUALITY_LABELS[k]["zh-TW"] for k in eb.AIR_QUALITY_CLASSES],
            ["極澄澈", "空氣良", "空氣略霾", "霧霾濃重"])


class GenreCoverageTests(unittest.TestCase):
    def test_every_shipped_genre_has_a_subject_class(self):
        genres = set()
        for path in sorted((ROOT / "data/v2/templates").glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc.get("template_id"):
                genres.add(doc["template_id"])
        self.assertGreater(len(genres), 15)
        missing = sorted(g for g in genres if g not in eb.SUBJECT_CLASS_BY_GENRE)
        self.assertEqual(missing, [], "genres with no CL-PHYS-08 subject class")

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

    def test_unclassified_genre_defaults_to_the_strict_class(self):
        self.assertEqual(eb.subject_class_for_genre("future_genre"),
                         eb.SUBJECT_CLASS_DEFAULT)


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
