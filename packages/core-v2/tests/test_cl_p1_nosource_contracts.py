"""CL-P1-NOSOURCE: the eight redesigned contracts must be RESOLVABLE.

The 2026-12-02 dead-gate audit (D:/tmp/cl-audit-3/dead_gates.json) found eight
contracts whose REQUIRED condition named a source no provider supplies:

  us-161-P01  volcanic_activity      (in ['erupting','lava-lake'])
  tw-060-P01  water_surface_state    (no operator, no threshold)
  tw-059-P01  water_surface_state
  tw-078-P01  water_surface_state
  tw-026-P03  water_surface_state
  tw-015-P02  water_surface_state
  jp-051-P01  water_surface_state
  jp-078-P01  legacy_tide            (+ a second water_surface_state)

Each one was redesigned against the owner's three physical principles:
P1 keep what people can photograph and caveat the live conditions; P2 a short
sightline needs no strict air-quality gate, only "no fog"; P3 never gate a
volcanic plume on PM2.5/AOD (an eruption raises both).

The assertions here are about the RULES, not about today's weather:
  a. the dead metric is gone from every one of the eight;
  b. every surviving condition resolves against the evaluator's vocabulary
     (metric-vocabulary.json + the evaluator's own derived/window branches),
     and a fully-populated hour yields PASS/FAIL - never UNKNOWN;
  c. the volcanic contract passes a high-PM2.5 / high-AOD hour;
  d. no two of the eight end on the same threshold block (template residue);
  e. the live-condition caveat is present in all three locales;
  f. every numeric threshold has a boundary regression (N-eps / N+eps flip).

The 168 h replay that proves non-zero passing hours is a provider run
(tools/evaluate_batch.py --only-place-id ...); it is not asserted here because
the forecast is not in the repository.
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

VOCAB = json.loads((ROOT / "data/v2/templates/metric-vocabulary.json")
                   .read_text(encoding="utf-8"))["metrics"]

REGRESSION_IDS = ("us-161-P01", "tw-060-P01", "tw-059-P01", "tw-078-P01",
                  "tw-026-P03", "tw-015-P02", "jp-051-P01", "jp-078-P01")

DEAD_METRICS = ("volcanic_activity", "legacy_tide", "water_surface_state")

# Metrics the evaluator resolves through its own branches rather than the
# numeric field bridge (windows, derived states, evaluation-layer gates).
EVAL_HANDLED = (set(eb.TIME_WINDOW_METRICS) | set(eb.PHYS_GATE_METRICS)
                | {"seasonal_state", "water_reflection_state", "river_flow_state",
                   "spring_tide_state", "fog_state", "snow_cover_state",
                   "venue_open_window", "light_direction", "seasonal_window"})

# Contracts whose subject depends on a live external condition -> the note
# that says so, per locale.
CAVEAT_IDS = {
    "us-161-P01": ("HVO",),
    "tw-060-P01": ("潮汐", "tide", "潮汐"),
    "tw-059-P01": ("潮汐", "tide", "潮汐"),
    "tw-078-P01": ("潮汐", "tide", "潮汐"),
    "tw-015-P02": ("潮汐", "tide", "潮汐"),
    "jp-051-P01": ("潮汐", "tide", "潮汐"),
    "jp-078-P01": ("潮汐", "tide", "潮汐"),
    "tw-026-P03": ("營運", "operator", "運営"),
}


def load(oid):
    return json.loads((ROOT / "data/v2/opportunities" / f"{oid}.json")
                      .read_text(encoding="utf-8"))


def contract(oid):
    return load(oid)["condition_contract"]


def avail(value, unit=None):
    cell = {"value": value, "state": "AVAILABLE"}
    if unit:
        cell["unit"] = unit
    return cell


def camera_altitude(oid):
    for ctx in load(oid)["camera_contexts"]:
        if isinstance(ctx.get("altitude_m"), (int, float)):
            return float(ctx["altitude_m"])
    return None


# A values dict in which every requirement of the eight contracts is satisfied.
HAPPY = {
    "visibility": 20.0,
    "precipitation": 0.0,
    "wind_speed_10m": 1.0,
    "cloud_cover_total": 40.0,
    "lcl_height_m_agl": 600.0,     # AGL; compared as grid + this (ASL)
    "grid_elevation_m": 1100.0,
    "water_reflection_state": "mirror",
}


def values_for(metric=None, value=None):
    values = {k: avail(v) for k, v in HAPPY.items()}
    if metric is not None:
        values[metric] = avail(value)
    return values


def bound(oid, condition):
    """Mirror the batch runner: cloud-base conditions carry the viewpoint."""
    c = dict(condition)
    if c["metric"] in ("cloud_base_height", "lcl_height_m_agl"):
        c["viewpoint_elevation_m"] = camera_altitude(oid)
    return c


class DeadMetricGoneTests(unittest.TestCase):
    def test_no_contract_names_a_source_that_does_not_exist(self):
        for oid in REGRESSION_IDS:
            metrics = {c["metric"] for c in contract(oid)["conditions"]}
            for dead in DEAD_METRICS:
                self.assertNotIn(dead, metrics, f"{oid} still gates on {dead}")
            self.assertFalse(metrics & set(eb.NO_SOURCE_METRICS),
                             f"{oid} keeps a NO_SOURCE metric")

    def test_every_condition_resolves_against_the_vocabulary(self):
        for oid in REGRESSION_IDS:
            conds = contract(oid)["conditions"]
            self.assertTrue(conds, oid)
            for c in conds:
                metric = c["metric"]
                self.assertIn(metric, set(VOCAB) | EVAL_HANDLED,
                              f"{oid}: {metric} is not a known metric")
                if metric in eb.TIME_WINDOW_METRICS or metric in EVAL_HANDLED:
                    continue
                # numeric bridge: a real operator + a comparable threshold
                self.assertIn(metric, eb.METRIC_FIELDS,
                              f"{oid}: {metric} has no provider field")
                self.assertIn(c["operator"], ("gt", "gte", "lt", "lte", "between"),
                              f"{oid}: {c['id']} operator {c['operator']}")

    def test_a_satisfying_hour_is_never_unknown(self):
        for oid in REGRESSION_IDS:
            for c in contract(oid)["conditions"]:
                if c["role"] != "REQUIRED" or c["metric"] in eb.TIME_WINDOW_METRICS:
                    continue
                verdict, detail = eb.condition_verdict(
                    bound(oid, c), values_for(), {"sun_azimuth_deg": 200.0,
                                                  "phase": "dusk"})
                self.assertEqual(verdict, "PASS",
                                 f"{oid}:{c['id']} ({c['metric']}) -> {detail}")


class VolcanicAirTests(unittest.TestCase):
    """P3: an eruption RAISES PM2.5 and AOD - never gate the plume on them."""

    def test_volcanic_contract_carries_no_air_quality_condition(self):
        metrics = {c["metric"] for c in contract("us-161-P01")["conditions"]}
        for banned in ("pm_2_5", "pm2_5", "aod_550nm", "aerosol_optical_depth",
                       "air_quality_class", "dust"):
            self.assertNotIn(banned, metrics,
                             f"us-161-P01 gates the plume on {banned}")

    def test_high_pm_high_aod_hour_still_passes_every_air_condition(self):
        oid = "us-161-P01"
        values = values_for()
        values["pm_2_5"] = avail(180.0)          # eruption-grade vog
        values["aod_550nm"] = avail(3.0)
        for c in contract(oid)["conditions"]:
            if c["role"] != "REQUIRED" or c["metric"] in eb.TIME_WINDOW_METRICS:
                continue
            verdict, detail = eb.condition_verdict(bound(oid, c), values, {})
            self.assertEqual(verdict, "PASS",
                             f"{c['metric']} vetoed an eruption hour: {detail}")

    def test_cloud_base_gate_does_not_fire_on_a_high_plume(self):
        # A plume pushed to 4000 m ASL is still 'cloud base above camera';
        # the gate is about the deck, not about the ash column.
        oid = "us-161-P01"
        c = bound(oid, next(x for x in contract(oid)["conditions"]
                            if x["metric"] == "lcl_height_m_agl"))
        verdict, _ = eb.condition_verdict(c, values_for("lcl_height_m_agl", 2900.0), {})
        self.assertEqual(verdict, "PASS")


class NoTemplateResidueTests(unittest.TestCase):
    def test_no_two_redesigned_contracts_share_a_threshold_block(self):
        blocks = {}
        for oid in REGRESSION_IDS:
            conds = contract(oid)["conditions"]
            sig = tuple(sorted((c["metric"], str(c["operator"]), str(c["threshold"]))
                               for c in conds))
            blocks.setdefault(sig, []).append(oid)
        clashes = [v for v in blocks.values() if len(v) > 1]
        self.assertEqual(clashes, [], f"identical threshold blocks: {clashes}")

    def test_wind_gates_follow_the_sightline_not_one_number(self):
        """P2: the same 2 m/s 'mirror' number must not be pasted everywhere."""
        wind = {}
        for oid in REGRESSION_IDS:
            for c in contract(oid)["conditions"]:
                if c["metric"] == "wind_speed_10m":
                    wind[oid] = c["threshold"]
        self.assertGreaterEqual(len(set(wind.values())), 6,
                                f"wind gates collapsed to {sorted(set(wind.values()))}")
        # the mirror-grade subject is the tightest, the 2 km glow the loosest
        self.assertEqual(wind["jp-078-P01"], min(wind.values()))
        self.assertEqual(wind["us-161-P01"], max(wind.values()))


class CaveatCopyTests(unittest.TestCase):
    def test_live_condition_caveat_in_three_locales(self):
        for oid, needles in CAVEAT_IDS.items():
            blob = json.dumps(contract(oid), ensure_ascii=False)
            for locale in ("zh-TW", "en", "ja"):
                self.assertIn(f'"{locale}":', blob, f"{oid} missing {locale} copy")
            for needle in needles:
                self.assertIn(needle, blob, f"{oid} caveat lacks {needle}")

    def test_caveat_sits_on_a_condition_note(self):
        for oid in CAVEAT_IDS:
            notes = [c.get("notes_i18n") for c in contract(oid)["conditions"]
                     if c.get("notes_i18n")]
            self.assertTrue(notes, f"{oid} carries no condition-level note")
            for n in notes:
                self.assertEqual(set(n), {"zh-TW", "en", "ja"}, oid)


class BoundaryRegressionTests(unittest.TestCase):
    """Skill §4: N-eps and N+eps must land on opposite sides."""

    def _check(self, oid, c, eps):
        metric, op, n = c["metric"], c["operator"], c["threshold"]
        if metric == "lcl_height_m_agl":
            def at(x_asl):
                return values_for("lcl_height_m_agl", x_asl - HAPPY["grid_elevation_m"])
        else:
            def at(x):
                return values_for(metric, x)
        if op == "lte":
            self.assertEqual(eb.condition_verdict(bound(oid, c), at(n), {})[0], "PASS")
            self.assertEqual(eb.condition_verdict(bound(oid, c), at(n + eps), {})[0], "FAIL")
        elif op == "lt":
            self.assertEqual(eb.condition_verdict(bound(oid, c), at(n - eps), {})[0], "PASS")
            self.assertEqual(eb.condition_verdict(bound(oid, c), at(n), {})[0], "FAIL")
        else:  # gte
            self.assertEqual(eb.condition_verdict(bound(oid, c), at(n), {})[0], "PASS")
            self.assertEqual(eb.condition_verdict(bound(oid, c), at(n - eps), {})[0], "FAIL")

    def test_every_numeric_threshold_flips_at_the_boundary(self):
        checked = 0
        for oid in REGRESSION_IDS:
            for c in contract(oid)["conditions"]:
                if c["role"] != "REQUIRED" or c["operator"] not in ("lt", "lte", "gte"):
                    continue
                n = float(c["threshold"])
                eps = 0.01 if abs(n) < 100 else 1.0
                self._check(oid, c, eps)
                checked += 1
        self.assertGreaterEqual(checked, 18, f"only {checked} thresholds exercised")


if __name__ == "__main__":
    unittest.main()
