"""CL-AERO visibility temporal-consistency guard (build_now_sidecar).

Owner report 2026-12-05 (tw-005 大稻埕碼頭): the 16:00 row published
「能見度 24.6 km」 while the neighbouring hours were 22.2 / 13.6 km and the AOD
column read 0.34 (hazy air). A single best_match sample must not be presented
as "extremely clear" when both neighbours and the aerosol column disagree.

The guard is deliberately narrow:
  * needs BOTH neighbours and a known AOD — no neighbours, no judgement;
  * needs a local maximum that is >=40 % above the dimmer neighbour;
  * needs AOD >= 0.25 (dirty air corroborates the spike);
  * NEVER raises a value, and publishes the raw number + neighbours for audit.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MODULE = ROOT / "data/v2/tools/build_now_sidecar.py"
spec = importlib.util.spec_from_file_location("build_now_sidecar", MODULE)
sidecar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sidecar)


def rows(*vis):
    return [{"local_date": "2026-12-05", "time": "2026-12-05 %02d:00" % (14 + i),
             "visibility": v} for i, v in enumerate(vis)]


class VisibilityTemporalGuardTests(unittest.TestCase):
    def setUp(self):
        self.rows = rows(22.2, 24.6, 13.6)
        self.pick = sidecar.row_parts(self.rows[1])

    def test_isolated_peak_is_replaced_by_the_neighbour_mean(self):
        published, raw, note = sidecar.visibility_temporal_guard(
            self.rows, self.pick, 0.34)
        self.assertEqual(raw, 24.6)
        self.assertEqual(published, 17.9, "neighbour mean (22.2 + 13.6) / 2")
        self.assertEqual(note["flag"], "isolated_peak")
        self.assertEqual(note["neighbours_km"], [22.2, 13.6])
        self.assertEqual(note["aod_550nm"], 0.34)

    def test_clean_air_keeps_the_value(self):
        published, _raw, note = sidecar.visibility_temporal_guard(
            self.rows, self.pick, 0.10)
        self.assertEqual(published, 24.6)
        self.assertIsNone(note)

    def test_missing_neighbour_keeps_the_value(self):
        edge = sidecar.row_parts(self.rows[0])
        published, _raw, note = sidecar.visibility_temporal_guard(
            self.rows, edge, 0.34)
        self.assertEqual(published, 22.2)
        self.assertIsNone(note)

    def test_unknown_aod_keeps_the_value(self):
        published, _raw, note = sidecar.visibility_temporal_guard(
            self.rows, self.pick, None)
        self.assertEqual(published, 24.6)
        self.assertIsNone(note)

    def test_a_sustained_high_is_not_suppressed(self):
        flat = rows(24.0, 24.6, 23.8)
        published, _raw, note = sidecar.visibility_temporal_guard(
            flat, sidecar.row_parts(flat[1]), 0.34)
        self.assertEqual(published, 24.6)
        self.assertIsNone(note)

    def test_never_raises_a_value(self):
        dip = rows(30.0, 20.0, 32.0)
        published, _raw, note = sidecar.visibility_temporal_guard(
            dip, sidecar.row_parts(dip[1]), 0.34)
        self.assertEqual(published, 20.0)
        self.assertIsNone(note)


if __name__ == "__main__":
    unittest.main()
