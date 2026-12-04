"""CL-COORD-01: V1 weather-fetch coordinate == V2 canonical coordinate.

The dual-track bug this locks: `us-041`'s V2 camera was repaired to
63.738321,-149.252487 (CL-P0-COORDS) while the V1 weather pipeline kept
geocoding the superseded Mile-1 point 63.73209,-148.90273 — 17 km apart, so the
same hour showed 18.2 km and 88.3 km visibility on two surfaces of one product.

The gate is `ops/v2/coordinate_consistency.py --check` (CI runs the same
entrypoint, so local and CI cannot diverge). Places with owner-opened per-place
tickets are listed in `coordinate_divergence_baseline.json`: they may stay
divergent but may not worsen, and every other place must agree to <= 1 m.

Failures NAME the place ids — a count-only failure is a defect report without a
subject (CL-CI-141), and this ticket exists because a 17 km offset was invisible
for days.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "ops/v2/coordinate_consistency.py"

_spec = importlib.util.spec_from_file_location("coordinate_consistency", SCRIPT)
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


class CoordinateConsistencyGateTest(unittest.TestCase):
    def test_every_place_matches_or_has_an_open_ticket(self):
        report = cc.build_report()
        base = cc.load_baseline()
        lines, failed = cc.gate_failures(report, base)
        self.assertEqual(
            failed, [],
            "V1 weather-fetch and V2 canonical coordinates disagree. Places: "
            + ", ".join(sorted(set(failed))) + "\n" + "\n".join(lines))

    def test_scan_covers_every_index_place(self):
        report = cc.build_report()
        self.assertEqual(report["summary"]["places_in_index"], 456)  # CL-OVERCAST 2026-12
        self.assertEqual(report["summary"]["places_compared"], 456,
                         "every one of the 459 index places must be compared")
        uncompared = sorted(r["place_id"] for r in report["coordinate_offsets"]
                            if r["in_place_index"] and r["offset_m"] is None)
        self.assertEqual(uncompared, [], "index places with no comparison: "
                         + ", ".join(uncompared))

    def test_a_new_divergence_names_the_place(self):
        """Drift not in the baseline must fail NAMING the place, not a count."""
        report = {
            "summary": {"places_compared": 3},
            "coordinate_offsets": [
                {"place_id": "us-001", "offset_m": 0.0, "v1": {}, "v2": {}},
                {"place_id": "us-041", "offset_m": 17224.1,
                 "v1": {"lat": 63.73209, "lon": -148.90273},
                 "v2": {"lat": 63.738321, "lon": -149.252487}},
                {"place_id": "zz-999", "offset_m": 812.5,
                 "v1": {"lat": 1.0, "lon": 2.0}, "v2": {"lat": 1.01, "lon": 2.0}},
            ],
        }
        base = {"places": {"us-041": {"place_id": "us-041", "offset_m": 17224.1}},
                "unpaired": set()}
        lines, failed = cc.gate_failures(report, base)
        self.assertEqual(failed, ["zz-999"])
        self.assertTrue(any("place=zz-999" in line for line in lines), lines)
        self.assertFalse(any("place=us-041" in line for line in lines),
                         "a baselined place must not be re-reported while it holds steady")

    def test_drift_growing_beyond_the_baseline_fails(self):
        report = {"summary": {"places_compared": 1},
                  "coordinate_offsets": [{"place_id": "us-041", "offset_m": 20000.0,
                                          "v1": {}, "v2": {}}]}
        base = {"places": {"us-041": {"place_id": "us-041", "offset_m": 17224.1}},
                "unpaired": set()}
        lines, failed = cc.gate_failures(report, base)
        self.assertEqual(failed, ["us-041"])
        self.assertTrue(any("COORDINATE_DRIFT_WORSE place=us-041" in line for line in lines))

    def test_fixed_place_only_warns(self):
        report = {"summary": {"places_compared": 1},
                  "coordinate_offsets": [{"place_id": "us-041", "offset_m": 0.0,
                                          "v1": {}, "v2": {}}]}
        base = {"places": {"us-041": {"place_id": "us-041", "offset_m": 17224.1}},
                "unpaired": set()}
        lines, failed = cc.gate_failures(report, base)
        self.assertEqual(failed, [], "fixing a place must never turn the gate red")
        self.assertTrue(any("baseline_stale place=us-041" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
