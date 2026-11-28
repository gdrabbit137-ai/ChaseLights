"""Re-extraction must never wipe resolved sub-landmark anchors.

`scripts/i18n_extract.py` regenerates `locales/*/catalog.json` from the shipped
catalog. The failure mode behind CL-DATA-121 was a re-extract that silently
reverted copy: zh-TW must follow the canonical source, target languages keep
their last translated value, and `places[*].sub_landmarks` (resolved anchors
written back by `i18n_sync.py`) must survive untouched.

Runs against a throwaway tree — the extractor's prior-locale lookup is rooted at
its module ROOT, so that is rebound for the duration of the test.
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _load_extractor():
    path = ROOT / "scripts" / "i18n_extract.py"
    spec = importlib.util.spec_from_file_location("i18n_extract_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ReextractPreservesSubLandmarks(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "apps/web-v2").mkdir(parents=True)
        catalog = {
            "places": [
                {"place_id": "tw-128", "name_i18n": {"zh-TW": "墨硯山", "en": "Moyanshan", "ja": "墨硯山"},
                 "aliases_i18n": {}},
            ],
            "opportunities": [
                {"opportunity_id": "tw-128-P01",
                 "name_i18n": {"zh-TW": "墨硯山苗栗夜景", "en": "Moyanshan Miaoli Night View",
                               "ja": "墨硯山の苗栗夜景"},
                 "description_i18n": {"zh-TW": "山頂平臺。", "en": "Summit platform.", "ja": "山頂。"},
                 "condition_contract": {"genre_template": "city_night"}},
            ],
        }
        (self.root / "apps/web-v2/catalog.v2.json").write_text(
            json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        # prior locale state: resolved anchor + a stale target name
        for lang, name in (("zh-TW", "墨硯山苗栗琉璃光"),
                           ("en", "Moyanshan glowing city lights (liuli)"),
                           ("ja", "墨硯山の苗栗夜景")):
            d = self.root / "locales" / lang
            d.mkdir(parents=True)
            (d / "catalog.json").write_text(json.dumps({
                "places": {"tw-128": {"name": "墨硯山", "aliases": [],
                                      "sub_landmarks": {"苗栗": {"name": "Miaoli", "confidence": 0.99}}}},
                "opportunities": {"tw-128-P01": {"name": name, "short_name": "", "description": "",
                                                 "seasonal_note": ""}},
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        self.mod = _load_extractor()
        self._orig_root = self.mod.ROOT
        self.mod.ROOT = self.root

    def tearDown(self):
        self.mod.ROOT = self._orig_root
        self._tmp.cleanup()

    def _build(self):
        return self.mod.build_catalog(self.root)

    def test_sub_landmarks_survive_reextract(self):
        out = self._build()
        for lang in ("zh-TW", "en", "ja"):
            anchors = out[lang]["places"]["tw-128"]["sub_landmarks"]
            self.assertEqual({"苗栗": {"name": "Miaoli", "confidence": 0.99}}, anchors, lang)

    def test_zh_tw_follows_canonical_and_targets_keep_translation(self):
        out = self._build()
        self.assertEqual("墨硯山苗栗夜景", out["zh-TW"]["opportunities"]["tw-128-P01"]["name"])
        # target languages are not blindly overwritten by a re-extract
        self.assertEqual("Moyanshan glowing city lights (liuli)",
                         out["en"]["opportunities"]["tw-128-P01"]["name"])

    def test_reextract_is_idempotent(self):
        first = self._build()
        for lang, payload in first.items():
            d = self.root / "locales" / lang
            (d / "catalog.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8", newline="\n")
        second = self._build()
        self.assertEqual(json.dumps(first, ensure_ascii=False, sort_keys=True),
                         json.dumps(second, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
