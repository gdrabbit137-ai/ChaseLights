"""CL-PHYS-10: the air-quality INJECTOR is genre-aware (fix round 2).

The CL-P1-NOSOURCE review reproduced a product-breaking bug that the contract
test could not see: `evaluate_batch.py` injected an `EVALGATE-air-quality`
clause into EVERY subject, `volcanic_glow` declared no policy class, so it
silently inherited class A and an erupting Kilauea hour at PM2.5 = 180 /
AOD = 3.0 evaluated REQUIRED-FAIL — "the more the volcano smokes, the more we
call it unsuitable".

These tests run at the level the bug lives: the REAL injector
(`air_quality_conditions_for`), the REAL per-hour verdict (`condition_verdict`)
and the REAL role gate (`hour_status`), over the contracts as they sit on disk.
Nothing here calls the contract validator and nothing re-implements a rule.

  a. volcanic hour at PM2.5 180 / AOD 3.0: the air gate does NOT fail it;
  b. control genre (mountain_view) at the SAME numbers: the air gate fails it
     (so the test proves both directions, not just the lenient one);
  c. a genre with no declaration injects no clause and publishes
     AIR_QUALITY_CLASS_UNSPECIFIED (never a fabricated class A);
  d. every shipped genre_template declares a class (coverage cannot regress);
  e. the eight redesigned contracts are no longer graded as long panoramas;
  f. jp-078's wind gate sits on its evidence breakpoint (2.0), with the
     stricter 1.5 kept as a QUALITY bonus.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for entry in (str(ROOT / "packages" / "core-v2"), str(ROOT / "packages" / "models-v2"),
              str(ROOT)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

_spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(_spec)
sys.modules["evaluate_batch"] = eb
_spec.loader.exec_module(eb)

OPP = ROOT / "data/v2/opportunities"
VOLCANIC = "us-161-P01"
CONTROL = "jp-021-P01"          # Nishi-Hodaka 360 deg North Alps panorama (class A)
REDESIGNED = ("us-161-P01", "tw-060-P01", "tw-059-P01", "tw-078-P01",
              "tw-026-P03", "tw-015-P02", "jp-051-P01", "jp-078-P01")


def load(oid):
    return json.loads((OPP / f"{oid}.json").read_text(encoding="utf-8"))


def camera_altitude(doc):
    for ctx in doc.get("camera_contexts") or []:
        if isinstance(ctx.get("altitude_m"), (int, float)):
            return float(ctx["altitude_m"])
    return None


def cells(pm=10.0, aod=0.10, dust=5.0, vis=20.0):
    return {name: {"value": value, "state": "AVAILABLE"}
            for name, value in (("pm_2_5", pm), ("aod_550nm", aod),
                                ("dust", dust), ("visibility", vis))}


def injected(oid):
    """The clauses the batch run injects for this opportunity."""
    doc = load(oid)
    contract = doc["condition_contract"]
    return doc, contract, eb.air_quality_conditions_for(
        doc, contract, camera_altitude(doc))


def air_verdict(oid, values):
    """One hour through the engine: gate clause -> verdict -> role gate."""
    _, _, gates = injected(oid)
    gates = [g for g in gates if g["metric"] == eb.AIR_QUALITY_METRIC]
    verdicts, roles = {}, {}
    for gate in gates:
        verdicts[gate["id"]] = eb.condition_verdict(gate, values, {})[0]
        roles[gate["id"]] = gate["role"]
    status, fails, unknowns = eb.hour_status(roles, verdicts)
    return gates, verdicts, status, fails


class VolcanicHourTests(unittest.TestCase):
    """P3: an eruption RAISES PM2.5 and AOD - they are the subject."""

    def test_injector_binds_class_v_not_class_a(self):
        _, _, gates = injected(VOLCANIC)
        air = [g for g in gates if g["metric"] == eb.AIR_QUALITY_METRIC]
        self.assertEqual(len(air), 1, "the volcanic contract must carry one air clause")
        self.assertEqual(air[0]["subject_class"], "V")
        self.assertEqual(eb.subject_class_for_genre("volcanic_glow"), "V")

    def test_pm180_aod3_hour_does_not_fail_the_air_gate(self):
        gates, verdicts, status, fails = air_verdict(
            VOLCANIC, cells(pm=180.0, aod=3.0, dust=30.0))
        self.assertEqual(len(gates), 1)
        self.assertEqual(verdicts[gates[0]["id"]], "PASS",
                         "an erupting hour was vetoed by the air gate")
        self.assertNotEqual(status, "UNFAVORABLE", f"hour vetoed: {fails}")

    def test_the_class_is_still_COMPUTED_it_is_just_not_used(self):
        """Blindness is not the fix: the smoke is published, not graded.

        us-161 sits 1972 m from the crater (>= 1 km), so owner ruling
        2026-12-02 leaves ONE ceiling: AOD 3.0 degrades, never fails.
        """
        doc, contract, _ = injected(VOLCANIC)
        assessment = eb.air_quality_assessment(
            cells(pm=180.0, aod=3.0, dust=30.0), genre="volcanic_glow",
            subject_class="V", altitude_m=camera_altitude(doc),
            sightline_m=eb.contract_sightline_m(doc))
        self.assertEqual(assessment["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)
        self.assertFalse(assessment["fail"])
        self.assertTrue(assessment["degrade"],
                        "a 2 km AOD-3.0 smoke column must cost the recommendation")

    def test_control_genre_fails_at_the_same_numbers(self):
        """Both directions: a long panorama at PM2.5 180 / AOD 3.0 IS 不宜."""
        gates, verdicts, status, fails = air_verdict(
            CONTROL, cells(pm=180.0, aod=3.0, dust=30.0))
        self.assertEqual(len(gates), 1)
        self.assertEqual(gates[0]["subject_class"], eb.SUBJECT_CLASS_A)
        self.assertEqual(verdicts[gates[0]["id"]], "FAIL")
        self.assertEqual(status, "UNFAVORABLE")

    def test_hazy_hour_passes_the_volcanic_gate_and_demotes_the_panorama(self):
        # HAZY: pm 60 / aod 0.60 / dust 100 (all inside A's HAZY row).
        _, verdicts, status, _ = air_verdict(VOLCANIC, cells(pm=60.0, aod=0.6, dust=100.0))
        self.assertEqual(list(verdicts.values()), ["PASS"])
        self.assertEqual(status, "GUIDANCE_SATISFIED")
        gates, verdicts_c, status_c, _ = air_verdict(CONTROL, cells(pm=60.0, aod=0.6, dust=100.0))
        self.assertEqual(verdicts_c[gates[0]["id"]], "PASS")   # HAZY is a demotion, not a veto
        self.assertEqual(status_c, "GUIDANCE_SATISFIED")


class UndeclaredGenreTests(unittest.TestCase):
    def test_undeclared_genre_injects_no_clause(self):
        gates = eb.air_quality_conditions_for(
            {"opportunity_id": "future-P01"},
            {"genre_template": "future_genre"}, None)
        self.assertEqual(gates, [])

    def test_undeclared_genre_publishes_the_explicit_reason(self):
        assessment = eb.air_quality_assessment(
            cells(pm=180.0, aod=3.0), genre="future_genre")
        self.assertEqual(assessment["state"], eb.AIR_QUALITY_ABSENT)
        self.assertEqual(assessment["reason_code"],
                         eb.AIR_QUALITY_UNSPECIFIED_REASON)
        self.assertIsNone(assessment["air_quality_class"])
        self.assertFalse(assessment["fail"])


class GenreCoverageTests(unittest.TestCase):
    def test_every_shipped_genre_declares_a_class(self):
        """CL-PHYS-10: the silent class-A inheritance cannot come back."""
        genres = {
            json.loads(p.read_text(encoding="utf-8"))["condition_contract"]
            .get("genre_template")
            for p in OPP.glob("*.json")
        }
        genres.discard(None)
        undeclared = sorted(g for g in genres
                            if eb.subject_class_for_genre(g) is None)
        self.assertEqual(undeclared, [], f"genres with no declared class: {undeclared}")

    def test_previously_inheriting_genres_are_declared(self):
        # The six genres that inherited class A silently (17 contracts).
        for genre, klass in (("snow_ice", "D"), ("snow_ice_night", "D"),
                             ("tidal", "D"), ("blue_tears", "D"),
                             ("drift_ice", "D"), ("volcanic_glow", "V")):
            with self.subTest(genre=genre):
                self.assertEqual(eb.subject_class_for_genre(genre), klass)


class NearFieldClassificationTests(unittest.TestCase):
    """The eight redesigned subjects are 0-460 m; class A is a panorama rule."""

    def test_none_of_the_eight_is_graded_as_a_long_panorama(self):
        for oid in REDESIGNED:
            doc, contract, gates = injected(oid)
            classes = {g["subject_class"] for g in gates
                       if g["metric"] == eb.AIR_QUALITY_METRIC}
            with self.subTest(oid=oid):
                self.assertEqual(len(classes), 1, f"{oid}: {classes}")
                self.assertIn(classes.pop(), ("D", "V"),
                              f"{oid} still wears the class-A panorama policy")

    def test_overrides_are_grounded_in_a_recorded_sightline(self):
        overrides = eb.contract_class_overrides()
        self.assertTrue(overrides)
        for oid, entry in overrides.items():
            distance = eb.contract_sightline_m(load(oid))
            with self.subTest(oid=oid):
                self.assertIsNotNone(distance, f"{oid}: no distance anchor")
                self.assertLess(float(distance), eb.AIR_QUALITY_NEAR_FIELD_MAX_M)

    def test_override_class_is_what_the_gate_uses(self):
        for oid, entry in eb.contract_class_overrides().items():
            _, _, gates = injected(oid)
            air = [g for g in gates if g["metric"] == eb.AIR_QUALITY_METRIC]
            with self.subTest(oid=oid):
                self.assertEqual(air[0]["subject_class"], entry["class"])


class DistanceEvidenceTests(unittest.TestCase):
    """Block 3: relation, rationale text and gate must agree on ONE number."""

    def test_us_161_relation_is_the_ellipsoidal_1972(self):
        doc = load(VOLCANIC)
        self.assertAlmostEqual(doc["observation_relations"][0]["distance_m"],
                               1972.2, places=1)
        blob = json.dumps(doc["condition_contract"], ensure_ascii=False)
        self.assertIn("1972.2 m", blob)
        self.assertNotIn("1980.6", blob, "the spherical figure is still quoted")

    def test_tw_060_relation_carries_the_97_metre_sightline(self):
        doc = load("tw-060-P01")
        self.assertAlmostEqual(doc["observation_relations"][0]["distance_m"],
                               96.7, places=1)

    def test_jp_051_relation_is_215_not_zero_and_not_160(self):
        doc = load("jp-051-P01")
        relation = doc["observation_relations"][0]
        self.assertAlmostEqual(relation["distance_m"], 215.1, places=1)
        self.assertNotEqual(relation["distance_m"], 0.0)
        blob = json.dumps(doc, ensure_ascii=False)
        self.assertNotIn("160 m", blob, "the 160 m copy contradicts the 215.1 m relation")


class Jp078WindGateTests(unittest.TestCase):
    """Block 5: the REQUIRED gate must sit on the evidence breakpoint (2.0)."""

    def _wind(self, role):
        doc, contract, _ = injected("jp-078-P01")
        return [c for c in contract["conditions"]
                if c["metric"] == "wind_speed_10m" and c["role"] == role]

    def test_required_gate_is_two_point_zero(self):
        required = self._wind("REQUIRED")
        self.assertEqual(len(required), 1)
        self.assertEqual(required[0]["threshold"], 2.0)

    def test_stricter_one_point_five_is_a_quality_bonus(self):
        quality = self._wind("QUALITY")
        self.assertEqual([c["threshold"] for c in quality], [1.5])

    def test_boundary_flips_at_two_point_zero(self):
        doc = load("jp-078-P01")
        gate = next(c for c in doc["condition_contract"]["conditions"]
                    if c["metric"] == "wind_speed_10m" and c["role"] == "REQUIRED")
        for wind, expected in ((1.99, "PASS"), (2.0, "PASS"), (2.01, "FAIL")):
            values = cells()
            values["wind_speed_10m"] = {"value": wind, "state": "AVAILABLE"}
            with self.subTest(wind=wind):
                self.assertEqual(eb.condition_verdict(gate, values, {})[0], expected)

    def test_one_point_seven_passes_required_and_fails_the_bonus(self):
        doc = load("jp-078-P01")
        values = cells()
        values["wind_speed_10m"] = {"value": 1.75, "state": "AVAILABLE"}
        verdicts = {c["role"]: eb.condition_verdict(c, values, {})[0]
                    for c in doc["condition_contract"]["conditions"]
                    if c["metric"] == "wind_speed_10m"}
        self.assertEqual(verdicts["REQUIRED"], "PASS")
        self.assertEqual(verdicts["QUALITY"], "FAIL")


if __name__ == "__main__":
    unittest.main()
