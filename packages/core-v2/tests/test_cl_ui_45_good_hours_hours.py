"""CL-UI-45 (2S): good_hours_hours — the table gate's whole-hour view.

good_hours keeps the engine's precise stamp (05:55, 16:35) for the card; the
hourly table judges :00 rows, so the bundle also publishes the folded list.
These cases pin the folding rule only (no clock, no weather).
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "packages/core-v2/tools/evaluate_batch.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("evaluate_batch_2s", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("evaluate_batch_2s", module)
    spec.loader.exec_module(module)
    return module


class GoodHoursHoursTests(unittest.TestCase):
    def setUp(self):
        self.fn = load_tool().bucket_hours

    def test_sub_hour_stamp_folds_into_its_containing_hour(self):
        self.assertEqual(self.fn(["05:55", "06:00", "07:00"]),
                         ["05:00", "06:00", "07:00"])
        self.assertEqual(self.fn(["16:35"]), ["16:00"])

    def test_whole_hours_are_untouched_and_order_is_kept(self):
        self.assertEqual(self.fn(["08:00", "09:00", "15:00"]),
                         ["08:00", "09:00", "15:00"])

    def test_duplicates_collapse(self):
        # 16:10 and 16:35 live in the same bucket; the table renders it once.
        self.assertEqual(self.fn(["16:10", "16:35", "17:00"]), ["16:00", "17:00"])

    def test_empty_and_malformed_inputs_are_ignored_safely(self):
        self.assertEqual(self.fn([]), [])
        self.assertEqual(self.fn(None), [])
        self.assertEqual(self.fn([None, "", "25:00"]), [])

    def test_hhmm_only_short_strings_are_not_routable(self):
        # Anything the hourly grid cannot address is dropped, never published.
        self.assertEqual(self.fn(["9"]), [])


if __name__ == "__main__":
    unittest.main()
