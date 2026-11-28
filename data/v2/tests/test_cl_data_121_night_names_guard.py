"""CL-DATA-121: city-night opportunity names must not describe 琉璃光.

Guard against the regression this ticket fixed: five `city_night` opportunities
had been named after the 琉璃光 (glazed-light) subject, so the shipped copy
mixed two distinct genres. The canonical records are pinned, `i18n_extract.py`
rebuilds zh-TW names from `apps/web-v2/catalog.v2.json`, and any locale name
containing 琉璃/glazed/liuli for a 夜景 opportunity is a revert.

Reads the SHIPPED bundle (`apps/web-v2/catalog.v2.json`) and every locale under
`locales/*/catalog.json` (locales enumerated dynamically, never hard-coded), and
scopes the check to opportunities whose genre template is `city_night` or whose
zh-TW name carries 夜景. Names only — descriptions may legitimately mention the
other subject. tw-020-P03 / tw-023-P03 / tw-098-P01 keep 琉璃光 wording because
their genre is blue_hour_city / cloud_sea, so the scope excludes them by genre
rather than by an allow-list of ids.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "apps/web-v2/catalog.v2.json"
LOCALES = ROOT / "locales"

FORBIDDEN = re.compile("琉璃|glazed|liuli", re.IGNORECASE)
CITY_NIGHT_GENRE = "city_night"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class CityNightNameGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = _load(CATALOG)
        cls.opps = {o["opportunity_id"]: o for o in cls.catalog["opportunities"]}
        cls.locale_files = sorted(LOCALES.glob("*/catalog.json"))
        cls.locale_names = {p.parent.name: _load(p) for p in cls.locale_files}

    def _scoped_ids(self) -> list[str]:
        scoped = []
        for oid, doc in self.opps.items():
            genre = (doc.get("condition_contract") or {}).get("genre_template")
            zh = (doc.get("name_i18n") or {}).get("zh-TW", "")
            if genre == CITY_NIGHT_GENRE or "夜景" in zh:
                scoped.append(oid)
        return sorted(scoped)

    def test_scope_is_not_vacuous(self):
        scoped = self._scoped_ids()
        self.assertGreater(len(scoped), 20, "city-night scope collapsed")
        # the five renamed records must all be inside the guarded scope
        for oid in ("tw-128-P01", "tw-145-P01", "tw-148-P01",
                    "tw-163-P01", "tw-179-P01"):
            self.assertIn(oid, scoped)
        # the legitimate 琉璃光 subjects must stay OUT of the guarded scope
        for oid in ("tw-020-P03", "tw-023-P03", "tw-098-P01"):
            if oid in self.opps:
                self.assertNotIn(oid, scoped, f"{oid} legitimately describes 琉璃光")

    def test_shipped_catalog_names_are_clean(self):
        failures = []
        for oid in self._scoped_ids():
            for lang, name in (self.opps[oid].get("name_i18n") or {}).items():
                if name and FORBIDDEN.search(name):
                    failures.append(f"catalog.v2.json {oid} [{lang}]: {name}")
        self.assertEqual([], failures, "琉璃/liuli wording on a 夜景 name:\n" + "\n".join(failures))

    def test_every_locale_names_are_clean(self):
        self.assertGreaterEqual(len(self.locale_files), 1, "no locale catalogs found")
        failures = []
        for oid in self._scoped_ids():
            for loc, cat in self.locale_names.items():
                node = (cat.get("opportunities") or {}).get(oid) or {}
                for field in ("name", "short_name"):
                    value = node.get(field) or ""
                    if FORBIDDEN.search(value):
                        failures.append(f"locales/{loc} {oid}.{field}: {value}")
        self.assertEqual([], failures, "琉璃/liuli wording on a 夜景 name:\n" + "\n".join(failures))

    def test_five_targets_carry_expected_names(self):
        expected = {
            "tw-128-P01": ("墨硯山苗栗夜景", "Moyanshan Miaoli Night View", "墨硯山の苗栗夜景"),
            "tw-145-P01": ("東華聖宮夜景", "Donghua Temple Night View", "東華聖宮の夜景"),
            "tw-148-P01": ("中寮山蓮花亭夜景", "Zhongliaoshan Lianhuating Night View", "中寮山蓮花亭の夜景"),
            "tw-163-P01": ("半天岩嘉義市區夜景", "Bantianyan Chiayi City Night View", "半天岩から嘉義市街の夜景"),
            "tw-179-P01": ("碧山巖台北盆地夜景", "Bishanyan Taipei Basin Night View", "碧山巖から台北盆地の夜景"),
        }
        for oid, (zh, en, ja) in expected.items():
            names = self.opps[oid]["name_i18n"]
            self.assertEqual(zh, names["zh-TW"], oid)
            self.assertEqual(en, names["en"], oid)
            self.assertEqual(ja, names["ja"], oid)
            for loc, want in (("zh-TW", zh), ("en", en), ("ja", ja)):
                shipped = self.locale_names[loc]["opportunities"][oid]["name"]
                self.assertEqual(want, shipped, f"locales/{loc} {oid}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
