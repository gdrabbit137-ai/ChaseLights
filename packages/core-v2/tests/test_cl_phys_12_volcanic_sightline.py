"""CL-PHYS-12 (owner ruling 2026-12-02): class V splits at 1 km of sightline.

The ruling: the volcanic_glow exemption from the class-A degrade/fail table is
honest only UNDER 1 km. At or beyond 1 km a routine steam plume must still not
be punished, but ONE ceiling survives — ``aod_550nm > 1.0`` degrades to
○ 可拍 and never fails, because an extreme smoke column really does hide the
crater at 2 km. An unknown sightline abstains (AIR_QUALITY_SIGHTLINE_UNKNOWN)
rather than defaulting to the lenient branch.

These tests drive the REAL engine path — the injector binds the sightline onto
the clause, ``condition_verdict`` runs the clause, ``hour_status`` reads the
role — plus ``air_quality_demotes`` for the tier demotion. They do not read the
policy file to decide a verdict (only to pin that both numbers are DATA).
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
for entry in (str(ROOT / "packages" / "core-v2"),
              str(ROOT / "packages" / "models-v2"), str(ROOT)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

_spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(_spec)
sys.modules["evaluate_batch"] = eb
_spec.loader.exec_module(eb)

OPP = ROOT / "data/v2/opportunities"
VOLCANIC = "us-161-P01"       # Halemaʻumaʻu, 1972.2 m camera->crater


def cells(pm=10.0, aod=0.10, dust=5.0, vis=20.0):
    return {name: {"value": value, "state": "AVAILABLE"}
            for name, value in (("pm_2_5", pm), ("aod_550nm", aod),
                                ("dust", dust), ("visibility", vis))}


def gate_for(sightline_m, genre="volcanic_glow"):
    """The injector's clause for a class-V subject at a given sightline."""
    gates = eb.air_quality_gate_for({"genre_template": genre}, None,
                                    sightline_m, None)
    assert len(gates) == 1, gates
    return gates[0]


def judge(sightline_m, values, genre="volcanic_glow"):
    """Clause -> per-hour verdict -> role gate, exactly as the batch run does."""
    gate = gate_for(sightline_m, genre)
    verdict, reason = eb.condition_verdict(gate, values, {})
    status, fails, _ = eb.hour_status({gate["id"]: gate["role"]},
                                      {gate["id"]: verdict})
    assessment = eb.air_quality_state(gate, values)["air_quality"]
    return gate, verdict, reason, status, fails, assessment


class VolcanicSightlineSplitTests(unittest.TestCase):
    def test_under_1km_aod3_pm180_passes_with_no_degrade(self):
        # The plume IS the frame: 500 m, thick smoke, no clause at all.
        gate, verdict, _, status, _, aq = judge(500.0, cells(pm=180.0, aod=3.0,
                                                             dust=30.0))
        self.assertEqual(gate["sightline_m"], 500.0)
        self.assertEqual(verdict, "PASS")
        self.assertEqual(status, "GUIDANCE_SATISFIED")
        self.assertFalse(aq["degrade"])
        self.assertFalse(aq["fail"])
        self.assertEqual(aq["rule_id"], "plume_within_1km")
        self.assertEqual(aq["air_quality_class"], eb.AIR_QUALITY_HEAVY_HAZE)

    def test_beyond_1km_normal_plume_pm180_passes(self):
        # A routine steam plume at 2 km is not an extreme column.
        _, verdict, _, status, _, aq = judge(1972.2, cells(pm=180.0, aod=0.6,
                                                           dust=30.0))
        self.assertEqual(verdict, "PASS")
        self.assertEqual(status, "GUIDANCE_SATISFIED")
        self.assertFalse(aq["degrade"])
        self.assertFalse(aq["fail"])
        self.assertEqual(aq["rule_id"], "plume_beyond_1km")

    def test_beyond_1km_aod_1_2_degrades_but_never_fails(self):
        gate, verdict, _, status, fails, aq = judge(1972.2,
                                                    cells(pm=60.0, aod=1.2))
        self.assertEqual(verdict, "PASS", "an AOD ceiling must never veto the hour")
        self.assertEqual(status, "GUIDANCE_SATISFIED")
        self.assertEqual(fails, [])
        self.assertTrue(aq["degrade"])
        self.assertFalse(aq["fail"])
        # ... and the tier demotion really fires (推荐 -> 可拍).
        self.assertTrue(eb.air_quality_demotes(aq, verdict))

    def test_unknown_sightline_abstains_with_a_named_reason(self):
        gate = gate_for(None)
        self.assertNotIn("sightline_m", gate,
                         "no distance must never be bound as a fake 0 m")
        verdict, reason = eb.condition_verdict(gate, cells(pm=60.0, aod=1.2), {})
        self.assertEqual(verdict, "PASS")          # abstain is not a veto
        self.assertIn(eb.AIR_QUALITY_SIGHTLINE_REASON, reason)
        aq = eb.air_quality_state(gate, cells(pm=60.0, aod=1.2))["air_quality"]
        self.assertEqual(aq["state"], eb.AIR_QUALITY_ABSENT)
        self.assertEqual(aq["reason_code"], eb.AIR_QUALITY_SIGHTLINE_REASON)
        self.assertEqual(aq["missing_inputs"], ["sightline_m"])
        self.assertIsNone(aq["air_quality_class"])
        self.assertFalse(aq["degrade"])
        self.assertFalse(aq["fail"])

    def test_non_volcanic_subject_at_the_same_numbers_is_unchanged(self):
        # Both directions: class A still fails what V merely demotes.
        for aod in (1.2, 3.0):
            values = cells(pm=180.0, aod=aod, dust=30.0)
            gate = gate_for(500.0, "mountain_view")
            verdict, _ = eb.condition_verdict(gate, values, {})
            status, fails, _ = eb.hour_status({gate["id"]: gate["role"]},
                                              {gate["id"]: verdict})
            with self.subTest(aod=aod):
                self.assertEqual(gate["subject_class"], eb.SUBJECT_CLASS_A)
                self.assertEqual(verdict, "FAIL")
                self.assertEqual(status, "UNFAVORABLE")
                self.assertTrue(fails)


class ThresholdBoundaryTests(unittest.TestCase):
    """Every number in the ruling gets N-0.1 / N+0.1 (skill §4)."""

    def _degrade(self, sightline_m, aod):
        return judge(sightline_m, cells(pm=60.0, aod=aod))[5]["degrade"]

    def test_aod_ceiling_flips_at_1_0(self):
        for aod, expected in ((0.9, False), (1.0, False), (1.01, True),
                              (3.0, True)):
            with self.subTest(aod=aod):
                self.assertEqual(self._degrade(1972.2, aod), expected)

    def test_sightline_split_at_1000_m(self):
        # 999.9 m is still the full exemption even at AOD 3.0; 1000.0 m is not.
        for sightline, expected in ((0.0, False), (999.9, False),
                                    (1000.0, True), (1000.1, True)):
            with self.subTest(sightline=sightline):
                self.assertEqual(self._degrade(sightline, 3.0), expected)

    def test_us_161_is_on_the_beyond_side_of_the_split(self):
        doc = json.loads((OPP / f"{VOLCANIC}.json").read_text(encoding="utf-8"))
        distance = eb.contract_sightline_m(doc)
        self.assertGreaterEqual(distance, eb.air_quality_subject_rules()
                                ["V"]["sightline_split_m"])


class PolicyIsTheSourceTests(unittest.TestCase):
    """Both numbers live in the policy file; the engine reads them."""

    def test_policy_carries_split_and_ceiling(self):
        rule = eb.air_quality_subject_rules()["V"]
        self.assertEqual(rule["sightline_split_m"], 1000)
        self.assertEqual(rule["sightline_unknown"], "abstain")
        far = [v for v in rule["variants"] if v["id"] == "plume_beyond_1km"][0]
        self.assertEqual(far["degrade"], [{"metric": "aod_550nm", "gt": 1.0}])
        self.assertEqual(far["fail"], [])

    def test_the_engine_reads_the_policy_not_a_literal(self):
        """Move the split to 3000 m and 1972 m must become exempt."""
        doc = json.loads(eb.air_quality_policy_path().read_text(encoding="utf-8"))
        doc["subject_classes"]["V"]["sightline_split_m"] = 3000
        for variant in doc["subject_classes"]["V"]["variants"]:
            for clause in variant["when"]["sightline_m"]:
                for op in ("lt", "gte"):
                    if op in clause:
                        clause[op] = 3000
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        Path(path).write_text(json.dumps(doc), encoding="utf-8")
        old = os.environ.get(eb.AIR_QUALITY_POLICY_ENV)
        os.environ[eb.AIR_QUALITY_POLICY_ENV] = path
        try:
            assessment = eb.air_quality_assessment(
                cells(pm=60.0, aod=1.2), genre="volcanic_glow",
                sightline_m=1972.2)
            self.assertEqual(assessment["rule_id"], "plume_within_1km")
            self.assertFalse(assessment["degrade"],
                             "1972 m is now inside the 3 km exemption")
            beyond = eb.air_quality_assessment(
                cells(pm=60.0, aod=1.2), genre="volcanic_glow",
                sightline_m=4000.0)
            self.assertEqual(beyond["rule_id"], "plume_beyond_1km")
            self.assertTrue(beyond["degrade"],
                            "AOD 1.2 is still > the 1.0 ceiling beyond 3 km")
        finally:
            if old is None:
                os.environ.pop(eb.AIR_QUALITY_POLICY_ENV, None)
            else:
                os.environ[eb.AIR_QUALITY_POLICY_ENV] = old
            Path(path).unlink()

    def test_a_policy_without_the_split_fails_loudly(self):
        doc = json.loads(eb.air_quality_policy_path().read_text(encoding="utf-8"))
        del doc["subject_classes"]["V"]["sightline_split_m"]
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        Path(path).write_text(json.dumps(doc), encoding="utf-8")
        old = os.environ.get(eb.AIR_QUALITY_POLICY_ENV)
        os.environ[eb.AIR_QUALITY_POLICY_ENV] = path
        try:
            with self.assertRaises(eb.AirQualityPolicyError):
                eb.air_quality_assessment(cells(pm=60.0, aod=1.2),
                                          genre="volcanic_glow",
                                          sightline_m=500.0)
        finally:
            if old is None:
                os.environ.pop(eb.AIR_QUALITY_POLICY_ENV, None)
            else:
                os.environ[eb.AIR_QUALITY_POLICY_ENV] = old
            Path(path).unlink()

    def test_a_policy_whose_far_side_judges_nothing_fails_loudly(self):
        doc = json.loads(eb.air_quality_policy_path().read_text(encoding="utf-8"))
        for variant in doc["subject_classes"]["V"]["variants"]:
            if variant["id"] == "plume_beyond_1km":
                variant["degrade"] = []
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        Path(path).write_text(json.dumps(doc), encoding="utf-8")
        old = os.environ.get(eb.AIR_QUALITY_POLICY_ENV)
        os.environ[eb.AIR_QUALITY_POLICY_ENV] = path
        try:
            with self.assertRaises(eb.AirQualityPolicyError):
                eb.air_quality_assessment(cells(pm=60.0, aod=1.2),
                                          genre="volcanic_glow",
                                          sightline_m=5000.0)
        finally:
            if old is None:
                os.environ.pop(eb.AIR_QUALITY_POLICY_ENV, None)
            else:
                os.environ[eb.AIR_QUALITY_POLICY_ENV] = old
            Path(path).unlink()


if __name__ == "__main__":
    unittest.main()
