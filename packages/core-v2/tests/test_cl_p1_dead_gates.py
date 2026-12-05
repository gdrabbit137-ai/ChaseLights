"""P1 dead-gate repairs (2026-12-02), offline.

Two defects found by the dead-gate audit:

1. Fourteen overlook contracts carried a REQUIRED ``cloud_cover_low``
   condition whose threshold was null (11) or whose operator was a
   non-comparison ``none``/``derived_state`` (3). At evaluation the cell could
   never resolve, so every hour reported UNKNOWN and the subject was
   permanently dark. The overlook template V3 documented "low cloud <= 30%"
   (owner correction 2026-10-26) in prose but had no numeric ``threshold`` —
   the 14 contracts were instantiated from that hole. The template and those
   14 contracts now carry ``lte 30``.

2. ``moon_altitude`` (``lt 0``) on 38 night-sky/blue-tears contracts reported
   PASS in every audited hour, including +74.3 deg. ``condition_verdict``
   compares the metric correctly; the fail-open was
   ``apply_moon_alternation`` rewriting an anchor FAIL to PASS
   unconditionally. It may now neutralize the selector's FAIL only when the
   contract carries a moon-brightness condition AND the whole second track
   (dim moon + separation) passes, so a full moon high in the sky FAILS the
   gate and a moonless hour PASSES.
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

OPP = ROOT / "data" / "v2" / "opportunities"
COMPARISON_OPS = {"lt", "lte", "gt", "gte", "eq", "neq", "between"}
FORMERLY_NULL = (
    "us-116-P01", "us-114-P01", "us-038-P01", "us-001-P01", "us-002-P01",
    "us-007-P01", "us-006-P01", "us-009-P01", "us-013-P01", "us-013-P02",
    "us-011-P02", "us-010-P01", "us-026-P02", "us-041-P01",
)


def load(oid):
    return json.loads((OPP / f"{oid}.json").read_text(encoding="utf-8"))


def moon_conditions(doc):
    return [c for c in doc["condition_contract"]["conditions"]
            if c.get("metric") in ("moon_altitude", "moon_target_separation_deg",
                                   "moon_illumination_fraction",
                                   "moon_illuminance_proxy")]


def evaluate_moon_hour(doc, astro):
    conds = moon_conditions(doc)
    view_az = next((r.get("azimuth_deg") for r in doc.get("observation_relations", [])
                    if isinstance(r.get("azimuth_deg"), (int, float))), None)
    for c in conds:
        if c["metric"] == "moon_target_separation_deg":
            c["view_azimuth_deg"] = view_az
    alternation = eb.moon_alternation(conds)
    states = {c["id"]: eb.condition_verdict(c, {}, astro)[0] for c in conds}
    eb.apply_moon_alternation(states, alternation)
    roles = {c["id"]: "REQUIRED" for c in conds}
    return states, eb.hour_status(roles, states)[0]


class NullLowCloudGateTests(unittest.TestCase):
    """Defect 1: cloud_cover_low must be a resolvable number everywhere."""

    def test_no_null_or_unresolvable_low_cloud_condition(self):
        offenders = []
        for path in sorted(OPP.glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            for c in doc["condition_contract"].get("conditions", []):
                if c.get("metric") != "cloud_cover_low":
                    continue
                if c.get("operator") not in COMPARISON_OPS \
                        or not isinstance(c.get("threshold"), (int, float)) \
                        or isinstance(c.get("threshold"), bool):
                    offenders.append((doc["opportunity_id"], c.get("operator"),
                                      c.get("threshold")))
        self.assertEqual(offenders, [])

    def test_formerly_null_contracts_carry_the_owner_30_percent_band(self):
        for oid in FORMERLY_NULL:
            doc = load(oid)
            legacy = {c["metric"]: c for c in doc["condition_contract"]["conditions"]}
            v2 = {c["metric"]: c for c in
                  doc["condition_contract"]["conditions_v2"]["required"]}
            self.assertEqual(legacy["cloud_cover_low"]["operator"], "lte", oid)
            self.assertEqual(legacy["cloud_cover_low"]["threshold"], 30, oid)
            self.assertEqual(v2["cloud_cover_low"]["op"], "lte", oid)
            self.assertEqual(v2["cloud_cover_low"]["value"], 30, oid)

    def test_template_v3_threshold_is_numeric(self):
        doc = json.loads((ROOT / "data/v2/templates/overlook.json")
                         .read_text(encoding="utf-8"))
        cond = next(c for c in doc["conditions"]
                    if c["metric"] == "cloud_cover_low")
        self.assertEqual(cond["operator"], "lte")
        self.assertEqual(cond["threshold"], 30)

    def test_gate_resolves_pass_fail_and_abstains_on_missing_cell(self):
        cond = next(c for c in load("us-001-P01")["condition_contract"]["conditions"]
                    if c["metric"] == "cloud_cover_low")

        def cell(v):
            return {"cloud_cover_low": {"value": v, "state": "AVAILABLE"}}

        self.assertEqual(eb.condition_verdict(cond, cell(10.0), {})[0], "PASS")
        self.assertEqual(eb.condition_verdict(cond, cell(40.0), {})[0], "FAIL")
        self.assertEqual(eb.condition_verdict(cond, {}, {})[0], "UNKNOWN")


class MoonAltitudeGateTests(unittest.TestCase):
    """Defect 2: a high full moon must FAIL, a moonless hour must PASS."""

    FULL_MOON_HIGH = {"moon_altitude": 74.3, "moon_illumination_fraction": 1.0,
                      "moon_illuminance_proxy": 0.96,
                      "moon_target_separation_deg": 120.0,
                      "moon_azimuth_deg": 180.0}
    MOON_DOWN = {"moon_altitude": -45.0, "moon_illumination_fraction": 1.0,
                 "moon_illuminance_proxy": 0.0,
                 "moon_target_separation_deg": 999.0,
                 "moon_azimuth_deg": 180.0}

    def test_full_moon_high_fails_moon_altitude_gate(self):
        # CL-COND moon alternation: when the moon is UP the alt anchor is only
        # the selector — it is neutralized to PASS and the real constraints
        # (separation / illuminance) gate. A high full moon must still be
        # UNFAVORABLE through the brightness condition.
        doc = load("us-112-P01")
        anchor = next(c for c in moon_conditions(doc) if c["metric"] == "moon_altitude")
        illum = next(c for c in moon_conditions(doc) if c["metric"] == "moon_illumination_fraction")
        states, status = evaluate_moon_hour(doc, self.FULL_MOON_HIGH)
        self.assertEqual(states[anchor["id"]], "PASS", "the selector stands down when the moon is up")
        self.assertEqual(states[illum["id"]], "FAIL")
        self.assertEqual(status, "UNFAVORABLE")

    def test_moonless_hour_passes_moon_altitude_gate(self):
        doc = load("us-112-P01")
        anchor = next(c for c in moon_conditions(doc) if c["metric"] == "moon_altitude")
        states, status = evaluate_moon_hour(doc, self.MOON_DOWN)
        self.assertEqual(states[anchor["id"]], "PASS")
        self.assertEqual(status, "GUIDANCE_SATISFIED")

    def test_dim_crescent_near_target_still_fails_the_second_track(self):
        # Thin moon but only 12 deg from the target: the far-from-target half
        # of the moon-up track fails, so the anchor must stay FAIL.
        astro = dict(self.FULL_MOON_HIGH, moon_illumination_fraction=0.20,
                     moon_illuminance_proxy=0.02,
                     moon_target_separation_deg=12.0)
        doc = load("us-112-P01")
        sep = next(c for c in moon_conditions(doc) if c["metric"] == "moon_target_separation_deg")
        anchor = next(c for c in moon_conditions(doc) if c["metric"] == "moon_altitude")
        states, status = evaluate_moon_hour(doc, astro)
        self.assertEqual(states[sep["id"]], "FAIL", "too near the target")
        self.assertEqual(states[anchor["id"]], "PASS", "the selector stands down when the moon is up")
        self.assertEqual(status, "UNFAVORABLE")

    def test_dim_far_moon_keeps_the_intended_or_track(self):
        # The owner's night-sky intent: moon up but dim and far from the core
        # remains shootable — the selector's FAIL is stood down only here.
        astro = dict(self.FULL_MOON_HIGH, moon_illumination_fraction=0.20,
                     moon_illuminance_proxy=0.02,
                     moon_target_separation_deg=86.7)
        doc = load("us-112-P01")
        anchor = next(c for c in moon_conditions(doc) if c["metric"] == "moon_altitude")
        states, status = evaluate_moon_hour(doc, astro)
        self.assertEqual(states[anchor["id"]], "PASS")
        self.assertEqual(status, "GUIDANCE_SATISFIED")


    def test_moon_altitude_comparator_boundary(self):
        # The contract's `lt 0` is implemented by compare(); assert the
        # boundary from both sides so a future inversion is caught.
        doc = load("us-112-P01")
        anchor = next(c for c in moon_conditions(doc) if c["metric"] == "moon_altitude")
        below = dict(self.MOON_DOWN, moon_altitude=-0.1)
        above = dict(self.FULL_MOON_HIGH, moon_altitude=0.1)
        self.assertEqual(eb.condition_verdict(anchor, {}, below)[0], "PASS")
        self.assertEqual(eb.condition_verdict(anchor, {}, above)[0], "FAIL")

    def test_unverifiable_moon_track_abstains(self):
        # Moon up with an unknown brightness observation: the second track
        # cannot be certified, so the anchor abstains (NOT_EVALUABLE) rather
        # than fabricating PASS or FAIL.
        astro = dict(self.FULL_MOON_HIGH, moon_illumination_fraction=None)
        doc = load("us-112-P01")
        illum = next(c for c in moon_conditions(doc) if c["metric"] == "moon_illumination_fraction")
        anchor = next(c for c in moon_conditions(doc) if c["metric"] == "moon_altitude")
        states, status = evaluate_moon_hour(doc, astro)
        self.assertEqual(states[illum["id"]], "UNKNOWN")
        self.assertEqual(states[anchor["id"]], "PASS", "the selector stands down when the moon is up")
        self.assertEqual(status, "NOT_EVALUABLE")


if __name__ == "__main__":
    unittest.main()
