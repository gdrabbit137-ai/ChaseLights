"""CL-DATA-123 — 象山 tw-002-P03 is a New Year fireworks subject, not a
year-round city-night subject.

The fix keeps the existing machinery instead of inventing a `fireworks` genre:
the contract already declares ``condition_contract.windows.seasonal =
"calendar"`` and carries a REQUIRED ``seasonal_state`` condition, so the missing
piece was the spot's entry in ``data/v2/seasonal-calendar.json``. That entry
gives tw-002-P03 an annual 12-31..01-01 event window (wrap-aware, the same
MM-DD rule as CL-COND-A8), which the evaluation layer already resolves to
window_open / window_closed.

What these tests pin:
  1. tw-002-P03 is closed on 2026-07-15 (and 12-30 / 01-02) and open on
     2026-12-31 and 2027-01-01; the condition reports FAIL, never UNKNOWN.
  2. its en/ja names are real translations, not Chinese placeholders.
  3. tw-002-P02 (夜間天際線) is untouched: no calendar entry, no seasonal
     window, names still the published ones — still year-round.
  4. the two rows are distinguishable by name (all three locales) and by
     window (P03 has one, P02 does not).

Genre expectation note: no test that pinned the old genre had to be weakened —
the genre is intentionally *kept* as city_night (there is no fireworks/event
genre template in data/v2/templates/), and the assertions below pin that
decision explicitly so a future genre change has to update this file on purpose.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(spec)
sys.modules["evaluate_batch"] = eb
spec.loader.exec_module(eb)

OPPS = ROOT / "data/v2/opportunities"
OID = "tw-002-P03"
SIBLING = "tw-002-P02"

# The published (pre-fix) P02 strings: the sibling must stay exactly as it was.
P02_NAMES = {
    "zh-TW": "台北101與信義天際線夜景",
    "en": "台北101與信義天際線夜景",
    "ja": "台北101與信義天際線夜景",
}


def load(oid):
    return json.loads((OPPS / f"{oid}.json").read_text(encoding="utf-8"))


def _has_cjk(text):
    return any("\u3400" <= ch <= "\u9fff" for ch in text)


class XiangshanFireworksWindowTests(unittest.TestCase):
    def setUp(self):
        self.doc = load(OID)
        self.cal = eb.load_seasonal_calendar()

    def test_contract_declares_the_calendar_window(self):
        cc = self.doc["condition_contract"]
        # genre is deliberately unchanged (no fireworks/event genre template)
        self.assertEqual(cc["genre_template"], "city_night")
        self.assertEqual(cc["template_version"], "city_night-v0.1")
        self.assertEqual((cc.get("windows") or {}).get("seasonal"), "calendar")
        seasonal = [c for c in cc["conditions"] if c["metric"] == "seasonal_state"]
        self.assertEqual(len(seasonal), 1)
        self.assertEqual(seasonal[0]["operator"], "eq")
        self.assertEqual(seasonal[0]["threshold"], "window_open")

    def test_calendar_entry_is_the_annual_event_window(self):
        self.assertIn(OID, self.cal, "tw-002-P03 has no seasonal-calendar entry")
        entry = next(e for e in self.cal[OID]
                     if e["plant_id"] == "new_year_fireworks")
        self.assertEqual(entry["typical_window"],
                         {"start": "12-31", "end": "01-01"})
        self.assertIsNone(entry["current_season"])

    def test_summer_is_outside_the_window(self):
        verdict, detail = eb.seasonal_window_verdict(self.cal[OID],
                                                     date(2026, 7, 15))
        self.assertEqual(verdict, "FAIL", detail)
        self.assertIn("SEASONAL_WINDOW_CLOSED", detail)

    def test_new_year_eve_and_first_hours_are_inside(self):
        for iso in ("2026-12-31", "2027-01-01"):
            verdict, detail = eb.seasonal_window_verdict(
                self.cal[OID], date.fromisoformat(iso))
            self.assertEqual(verdict, "PASS", f"{iso}: {detail}")

    def test_neighbouring_dates_are_outside(self):
        for iso in ("2026-12-30", "2027-01-02"):
            verdict, detail = eb.seasonal_window_verdict(
                self.cal[OID], date.fromisoformat(iso))
            self.assertEqual(verdict, "FAIL", f"{iso}: {detail}")

    def test_condition_fails_instead_of_passing_unknown_through(self):
        cond = next(c for c in self.doc["condition_contract"]["conditions"]
                    if c["metric"] == "seasonal_state")
        bound = dict(cond, seasonal_entries=self.cal[OID])
        # before the fix (no calendar entry) the hour was honestly UNKNOWN,
        # which let a year-round 夜景 label through; now it is a hard FAIL.
        self.assertEqual(
            eb.condition_verdict(dict(cond, seasonal_entries=[]), {}, None,
                                 local_date=date(2026, 7, 15))[0], "UNKNOWN")
        self.assertEqual(
            eb.condition_verdict(bound, {}, None,
                                 local_date=date(2026, 7, 15))[0], "FAIL")
        self.assertEqual(
            eb.condition_verdict(bound, {}, None,
                                 local_date=date(2026, 12, 31))[0], "PASS")


class TranslatedNamesTests(unittest.TestCase):
    def setUp(self):
        self.doc = load(OID)

    def test_opportunity_names_are_translated(self):
        names = self.doc["name_i18n"]
        self.assertEqual(names["zh-TW"], "台北101跨年煙火全景")
        self.assertFalse(_has_cjk(names["en"]), names["en"])
        self.assertNotEqual(names["en"], names["zh-TW"])
        self.assertNotEqual(names["ja"], names["zh-TW"])
        # Japanese must be kana-bearing Japanese, not copied Chinese
        self.assertTrue(any("\u3040" <= ch <= "\u30ff" for ch in names["ja"]),
                        names["ja"])
        self.assertIn("Xiangshan", names["en"])
        self.assertIn("象山", names["ja"])

    def test_target_name_is_translated(self):
        names = self.doc["targets"][0]["name_i18n"]
        self.assertEqual(names["zh-TW"], "台北101跨年煙火全景")
        self.assertFalse(_has_cjk(names["en"]), names["en"])
        self.assertTrue(any("\u3040" <= ch <= "\u30ff" for ch in names["ja"]),
                        names["ja"])

    def test_descriptions_are_translated(self):
        desc = self.doc["description_i18n"]
        for lang in ("en", "ja"):
            self.assertNotIn("跨年限定", desc[lang], lang)
            self.assertNotIn("活動時段", desc[lang], lang)
        self.assertFalse(_has_cjk(desc["en"]) and "台北" in desc["en"],
                         desc["en"])


class SiblingStillYearRoundTests(unittest.TestCase):
    def setUp(self):
        self.cal = eb.load_seasonal_calendar()
        self.p02 = load(SIBLING)
        self.p03 = load(OID)

    def test_p02_has_no_window(self):
        cc = self.p02["condition_contract"]
        self.assertIsNone((cc.get("windows") or {}).get("seasonal"))
        self.assertNotIn(SIBLING, self.cal)
        self.assertEqual(
            [c for c in cc["conditions"] if c["metric"] == "seasonal_state"], [])

    def test_p02_names_unchanged(self):
        self.assertEqual(self.p02["name_i18n"], P02_NAMES)

    def test_rows_are_distinguishable_by_name(self):
        for lang in ("zh-TW", "en", "ja"):
            self.assertNotEqual(self.p02["name_i18n"][lang],
                                self.p03["name_i18n"][lang], lang)

    def test_rows_are_distinguishable_by_window(self):
        self.assertIn(OID, self.cal)
        self.assertNotIn(SIBLING, self.cal)
        self.assertEqual(
            (self.p03["condition_contract"].get("windows") or {}).get("seasonal"),
            "calendar")
        self.assertIsNone(
            (self.p02["condition_contract"].get("windows") or {}).get("seasonal"))

    def test_shipped_catalog_rows_agree(self):
        cat_path = ROOT / "apps/web-v2/catalog.v2.json"
        if not cat_path.exists():
            self.skipTest("catalog.v2.json not built in this checkout")
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        rows = {o["opportunity_id"]: o for o in cat["opportunities"]}
        self.assertEqual(rows[OID]["name_i18n"]["en"],
                         self.p03["name_i18n"]["en"])
        self.assertNotEqual(rows[SIBLING]["name_i18n"]["en"],
                            rows[OID]["name_i18n"]["en"])


if __name__ == "__main__":
    unittest.main()
