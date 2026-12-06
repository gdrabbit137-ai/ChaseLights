"""CL-VIS-SERIES: mixed-source visibility sawtooth guard.

Core regression: tw-191 鐵砧山 2026-12-07 00:00-09:00 measured
27.3 -> 7.0 -> 4.1 -> 27.4 km with weather_code / low cloud / wind unchanged
(mixed `best_match` + `gfs_seamless` stitching). 07:00 and 08:00 must be
marked, 09:00 (series end) must not, and a genuinely corroborated dip (fog
code, rain, low-cloud jump) must never be marked.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "visibility_series_guard", ROOT / "visibility_series_guard.py")
vg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vg)

TW191 = [27.3, 27.0, 26.8, 27.1, 26.9, 27.2, 27.3, 7.0, 4.1, 27.4]
TIMES = [f"2026-12-07 {h:02d}:00" for h in range(10)]


def hours(values, codes=None, lows=None, winds=None):
    out = []
    for i, v in enumerate(values):
        out.append({
            "time": TIMES[i] if i < len(TIMES) else f"2026-12-07 {i:02d}:00",
            "visibility": v,
            "weather_code": (codes or {}).get(i, 1),
            "c_low": (lows or {}).get(i, 10.0),
            "wind": (winds or {}).get(i, 3.0),
            "precipitation": 0.0,
        })
    return out


class Tw191Tests(unittest.TestCase):
    def test_tw191_marks_0700_and_0800_only(self):
        flags = vg.visibility_series_guard(hours(TW191))
        marked = [i for i, f in enumerate(flags) if f["unstable"]]
        self.assertEqual(marked, [7, 8], flags)
        self.assertEqual(flags[7]["reason"], "segment_dip_down")
        self.assertTrue(flags[8]["reason"].endswith("dip_down"), flags[8])
        self.assertGreater(flags[7]["ratio"], 1.4)
        self.assertFalse(flags[9]["unstable"], "series edge 09:00 is not judged")

    def test_stable_series_never_flags(self):
        flags = vg.visibility_series_guard(hours([26.5] * 10))
        self.assertEqual([f for f in flags if f["unstable"]], [])

    def test_corroborating_fog_code_is_not_flagged(self):
        flags = vg.visibility_series_guard(hours(TW191, codes={7: 45, 8: 45}))
        self.assertEqual([f for f in flags if f["unstable"]], [],
                         "a fog code explains the dip — never mark it")

    def test_corroborating_precipitation_is_not_flagged(self):
        h = hours(TW191)
        h[7]["precipitation"] = 0.6
        flags = vg.visibility_series_guard(h)
        self.assertFalse(flags[7]["unstable"] or flags[8]["unstable"])

    def test_corroborating_low_cloud_jump_is_not_flagged(self):
        flags = vg.visibility_series_guard(hours(TW191, lows={7: 85.0, 8: 85.0}))
        self.assertFalse(any(f["unstable"] for f in flags))

    def test_corroborating_wind_jump_is_not_flagged(self):
        flags = vg.visibility_series_guard(hours(TW191, winds={7: 9.0, 8: 9.0}))
        self.assertFalse(any(f["unstable"] for f in flags))

    def test_missing_values_are_skipped(self):
        h = hours(TW191)
        h[8]["visibility"] = None
        flags = vg.visibility_series_guard(h)
        self.assertFalse(flags[8]["unstable"])

    def test_annotate_hours_writes_flags_and_summary(self):
        h = hours(TW191)
        summary = vg.annotate_hours(h)
        self.assertEqual(summary["count"], 2)
        self.assertTrue(h[7]["visibility_unstable"])
        self.assertEqual(h[7]["visibility_unstable_reason"], "segment_dip_down")
        expected_max = max(f["ratio"] for f in vg.visibility_series_guard(hours(TW191)) if f["unstable"])
        self.assertAlmostEqual(summary["max_ratio"], expected_max, places=3)
        self.assertEqual(h[7]["visibility"], TW191[7], "values are never rewritten")

    def test_a_real_clear_vs_hazy_daylight_curve_is_not_flagged(self):
        # A slow, corroborated-by-nothing-but-monotonic curve stays unflagged:
        # the guard is a sawtooth detector, not a variance detector.
        curve = [12.0, 13.0, 14.5, 16.0, 18.0, 20.0, 22.0, 24.0, 24.0, 23.0]
        flags = vg.visibility_series_guard(hours(curve))
        self.assertEqual([f for f in flags if f["unstable"]], [])


if __name__ == "__main__":
    unittest.main()
