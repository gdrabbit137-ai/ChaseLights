"""CL-UI-62: subject-card derived layer — dictionaries, generator, artifact.

Covers: genre short-name dictionary coverage (every genre_template), failure
short-word coverage (every contract/override/bundle metric), trilingual key
presence, generator determinism (fresh derivation == committed artifact),
dominant-reason rule invariants, LF bytes, CLI regeneration equality.
"""
from __future__ import annotations

import json
import re
import unittest
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
COPY_DIR = ROOT / "data/v2/copy"
EVAL_DIR = ROOT / "data/v2/evaluations"
OPP_DIR = ROOT / "data/v2/opportunities"
ARTIFACT = EVAL_DIR / "subject-cards-20261112T202312Z.json"
LANGS = ("zh-TW", "en", "ja")


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bsc = _load_module("build_subject_cards", ROOT / "data/v2/tools/build_subject_cards.py")


class DictionaryCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.genres_doc = json.loads((COPY_DIR / "genre_short_names.json").read_bytes().decode("utf-8"))
        cls.fails_doc = json.loads((COPY_DIR / "fail_reason_short.json").read_bytes().decode("utf-8"))
        cls.genres: set[str] = set()
        cls.metrics: set[str] = set()
        for f in OPP_DIR.glob("*.json"):
            txt = f.read_text(encoding="utf-8")
            cls.genres.update(re.findall(r'"genre_template"\s*:\s*"([^"]+)"', txt))
            cls.metrics.update(re.findall(r'"metric"\s*:\s*"([^"]+)"', txt))
        overrides = json.loads((COPY_DIR / "fail_reason_overrides.json").read_bytes().decode("utf-8"))
        for per_opp in overrides.values():
            cls.metrics.update(per_opp)

    def test_every_genre_has_trilingual_short_name(self):
        self.assertGreaterEqual(len(self.genres), 20)
        for g in self.genres:
            entry = self.genres_doc["genres"].get(g)
            self.assertIsNotNone(entry, g)
            for lang in LANGS:
                self.assertTrue(entry.get(lang), f"{g} missing {lang}")
            # CL-DATA-73: bound relaxed 3 -> 6 (CL-UI-63 card-chip <=6-char
            # contract): misty_forest ships the owner-directed short name
            # 迷霧森林 (4 chars) under the ticket's <=6-char rule.
            self.assertLessEqual(len(entry["zh-TW"]), 6, f"{g} zh-TW short name must be <=6 chars")

    def test_every_metric_has_trilingual_short_word(self):
        for m in self.metrics:
            entry = self.fails_doc["words"].get(m)
            self.assertIsNotNone(entry, m)
            for lang in LANGS:
                self.assertTrue(entry.get(lang), f"{m} missing {lang}")

    def test_metric_priority_has_no_dangling_entries_and_no_duplicates(self):
        self.assertEqual(len(set(self.fails_doc["metric_priority"])), len(self.fails_doc["metric_priority"]))
        for m in self.fails_doc["metric_priority"]:
            self.assertIn(m, self.fails_doc["words"], m)
        self.assertEqual(self.fails_doc["metric_priority"][0], "precipitation")
        self.assertEqual(self.fails_doc["metric_priority"][1], "visibility")

    def test_dominant_reason_rule_is_documented(self):
        rule = self.fails_doc["dominant_reason_rule"]
        # CL-UI-70: rule_version 1.1 — window metrics abstain when the window
        # occurred; qualification metrics never vote at place-day level.
        # CL-PHYS-02 rule_version 1.2 — sky vetoes are decisive, the
        # data-quality caveat is demoted below every weather reason.
        self.assertEqual(rule["rule_version"], "1.2")
        for lang in ("zh-TW", "en"):
            self.assertGreater(len(rule[lang]), 40)


class DerivedArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifact = json.loads(ARTIFACT.read_bytes().decode("utf-8"))
        source_name = cls.artifact["derived_from"]["source_bundle"]
        cls.bundle = json.loads((EVAL_DIR / source_name).read_bytes().decode("utf-8"))
        # CL-CI-37: the committed same-run weather input snapshot is the
        # derivation's frozen input — the sliding weather_details window (and
        # the CI sparse checkout, which carries no /weather_details/ at all)
        # can no longer change the answer. The snapshot filename rides the
        # artifact provenance (dynamic pointer, never a hardcoded name).
        snap_name = cls.artifact["derived_from"].get("weather_snapshot")
        assert snap_name is not None, (
            "artifact derived_from.weather_snapshot missing — regenerate via "
            "build_subject_cards --write-weather-snapshot")
        snap_path = EVAL_DIR / snap_name
        import hashlib
        sha = hashlib.sha256(snap_path.read_bytes()).hexdigest()
        assert sha == cls.artifact["derived_from"]["weather_snapshot_sha256"], (
            "weather input snapshot drifted from the artifact provenance")
        cls.snapshot_doc = bsc.load_weather_snapshot(snap_path)
        cls.snapshot_path = snap_path

    def test_provenance(self):
        d = self.artifact["derived_from"]
        self.assertEqual(d["generator"], "data/v2/tools/build_subject_cards.py")
        self.assertEqual(d["rule_version"], "1.2")
        self.assertTrue((EVAL_DIR / d["source_bundle"]).exists())

    def test_generator_determinism_fresh_derivation_equals_artifact(self):
        genres, fails = bsc.load_copy()
        # CL-CI-37: derive from the committed same-run weather input snapshot
        # (dynamic pointer via artifact provenance), never the moving
        # weather_details window.
        prev = bsc.WEATHER_SNAPSHOT
        bsc.WEATHER_SNAPSHOT = self.snapshot_doc
        try:
            payload, unknown = bsc.derive_place_days(
                bsc.read_bundle(EVAL_DIR / self.artifact["derived_from"]["source_bundle"]), genres, fails)
        finally:
            bsc.WEATHER_SNAPSHOT = prev
        # CL-CI-37: main() stamps the snapshot provenance onto derived_from;
        # the direct-derivation comparison must carry the same dynamic stamp
        # (name + sha read from the snapshot file itself).
        import hashlib
        payload["derived_from"]["weather_snapshot"] = self.snapshot_path.name
        payload["derived_from"]["weather_snapshot_sha256"] = hashlib.sha256(
            self.snapshot_path.read_bytes()).hexdigest()
        self.assertEqual(unknown, set())
        self.assertEqual(json.loads(json.dumps(payload, sort_keys=True)), json.loads(json.dumps(self.artifact, sort_keys=True)))

    def test_row_invariants(self):
        genres, fails = bsc.load_copy()
        words = fails["words"]
        rows = 0
        for place in self.bundle["places"]:
            days = self.artifact["places"].get(place["place_id"])
            self.assertIsNotNone(days, place["place_id"])
            for date, row in days.items():
                rows += 1
                self.assertIn(row["status"], ("clear", "failed", "not_evaluable"))
                self.assertIn(date, {d["local_date"] for o in place["opportunities"] for d in o["days"]})
                for s in row["suitable"]:
                    self.assertTrue(s["window"], f"{place['place_id']} {date} empty window")
                    self.assertTrue(s["subject_short"].get("zh-TW"))
                if row["dominant_reason"] is not None:
                    self.assertIn(row["dominant_metric"], words)
                    self.assertEqual(row["dominant_reason"], words[row["dominant_metric"]])
                    self.assertIn(row["dominant_source"], ("curated_votes", "general_baseline"))
                else:
                    self.assertIsNone(row["dominant_metric"])
                    self.assertIsNone(row["dominant_source"])
                # CL-UI-65: every row carries the general baseline
                gb = row["general_baseline"]
                self.assertIsInstance(gb["ok"], bool)
                if gb["ok"]:
                    self.assertIsNone(gb["reason_short"])
                elif gb["reason_short"] is not None:
                    self.assertIn(gb["reason_short"], words.values())
                # CL-UI-65: three-tier semantics consistent with the row body.
                # CL-DATA-68: today rows (tier_basis=remaining) judge the
                # REMAINING period after tier_evaluated_at — the full-day
                # body (suitable / general_baseline) may legitimately
                # disagree with the remaining verdict (windows passed or
                # weather turned); the time-aware rule itself is asserted in
                # test_cl_data_68_time_aware_tier.py.
                if row.get("tier_basis") == "remaining":
                    self.assertIn(row["tier"],
                                  ("recommend", "shootable", "not_recommended",
                                   None))
                    if row["tier"] == "shootable":
                        # CL-PHYS-05 §2 marginal ceiling can lower a recommend
                        # day to shootable without the remaining baseline.
                        self.assertTrue(row["tier_reason"])
                    elif row["tier"] == "not_recommended":
                        self.assertFalse(row["remaining_baseline"]["ok"])
                elif row["suitable"]:
                    # Marginal-only suitable days are capped to ○可拍 (CL-PHYS-05
                    # §2); everything else keeps ✓推薦.
                    if row["tier"] != "recommend":
                        self.assertEqual(row["tier"], "shootable")
                        self.assertTrue(row["tier_reason"])
                elif gb["ok"]:
                    self.assertEqual(row["tier"], "shootable")
                else:
                    self.assertIn(row["tier"], ("not_recommended", None))
                    if row["tier"] == "not_recommended":
                        self.assertEqual(row["tier"] == "not_recommended",
                                         gb["reason_short"] is not None
                                         or row["status"] != "not_evaluable")
                    else:
                        # tier None: no complete weather hour for the date —
                        # the row stays honest-null even when the curated day
                        # failed. Regenerating from a newer run reaches dates
                        # the committed weather_details do not cover yet
                        # (CHALLENGER-14/A: same-run regeneration, us-* on the
                        # furthest forecast day).
                        self.assertIsNone(gb["reason_short"])
        self.assertGreater(rows, 3000)

    def test_dominant_metric_voted_by_failed_subjects(self):
        """dominant_metric must be the day rule applied to the failed-subject votes.

        The expectation is computed with the BUILDER's own helpers
        (place_day_votes -> day_dominant_metric), never a re-implementation:
        the rules that decide a subject's core violation and the place-day
        precedence (sky veto decisive, data-quality caveat demoted below any
        weather reason) live in build_subject_cards and are asserted here by
        calling them. A hardcoded order here previously drifted from the
        generator (tw-188 2026-11-26 read 「資料矛盾」 over 「厚雲」).
        """
        genres, fails = bsc.load_copy()
        priority = {m: i for i, m in enumerate(fails["metric_priority"])}
        for place in self.bundle["places"]:
            dates = {d["local_date"] for o in place["opportunities"] for d in o["days"]}
            for date in dates:
                row = self.artifact["places"][place["place_id"]][date]
                day_votes = bsc.place_day_votes(place, date, priority)
                expected = bsc.day_dominant_metric(day_votes, priority)
                if day_votes and row["dominant_reason"] is not None:
                    self.assertEqual(row["dominant_metric"], expected,
                                     f"{place['place_id']} {date} votes={day_votes}")
                    self.assertEqual(row["dominant_source"], "curated_votes",
                                     f"{place['place_id']} {date}")
                    # The owner rule, stated as an invariant of the row
                    # itself: a data-quality caveat may only name a day whose
                    # every vote is a caveat — never one that has a weather
                    # or sky reason to show.
                    if row["dominant_metric"] in bsc.CAVEAT_METRICS:
                        self.assertEqual(set(day_votes), bsc.CAVEAT_METRICS,
                                         f"{place['place_id']} {date}: caveat hides {day_votes}")
                elif not day_votes:
                    # CL-UI-65: without curated votes the reason may only come
                    # from the general-baseline fallback (or stay honestly null).
                    if row["dominant_reason"] is not None:
                        self.assertEqual(row["dominant_source"], "general_baseline",
                                         f"{place['place_id']} {date}")
                        self.assertEqual(row["dominant_reason"],
                                         row["general_baseline"]["reason_short"])
                    else:
                        self.assertEqual(row["dominant_source"], None)

    def test_day_precedence_sky_veto_over_weather_over_caveat(self):
        """CL-PHYS-02 precedence, as a rule (not an artifact expectation).

        in_cloud_fog (hard sky veto) outranks any weather vote, which in turn
        outranks data_contradiction (data-quality caveat); the caveat only
        names a day when nothing else is wrong.
        """
        priority = {m: i for i, m in enumerate(
            json.loads((COPY_DIR / "fail_reason_short.json").read_bytes().decode("utf-8"))["metric_priority"])}
        self.assertEqual(bsc.day_dominant_metric(
            {"data_contradiction": 2, "cloud_cover_mid_and_high": 1}, priority),
            "cloud_cover_mid_and_high")
        self.assertEqual(bsc.day_dominant_metric(
            {"in_cloud_fog": 1, "cloud_cover_mid_and_high": 3}, priority),
            "in_cloud_fog")
        self.assertEqual(bsc.day_dominant_metric({"data_contradiction": 2}, priority),
                         "data_contradiction")
        # a contradiction condition never outranks the weather condition of
        # the SAME failed subject either (tw-188-P02 shape)
        conds = [
            {"metric": "sunset_window", "role": "REQUIRED", "tier": "MAIN",
             "day_verdict": "FAIL", "pass_hours": 0},
            {"metric": "cloud_cover_mid_and_high", "role": "QUALITY",
             "tier": "MODIFIER", "day_verdict": "FAIL", "pass_hours": 0},
            {"metric": "data_contradiction", "role": "REQUIRED", "tier": "MAIN",
             "day_verdict": "PARTIAL", "pass_hours": 4},
        ]
        self.assertEqual(bsc._core_violation_metric(conds, priority),
                         "cloud_cover_mid_and_high")
        # the sky veto still wins over that same weather condition
        conds.append({"metric": "in_cloud_fog", "role": "REQUIRED",
                      "tier": "MAIN", "day_verdict": "FAIL", "pass_hours": 3})
        self.assertEqual(bsc._core_violation_metric(conds, priority),
                         "in_cloud_fog")

    def test_lf_bytes_for_committed_data_files(self):
        for path in (ARTIFACT, COPY_DIR / "genre_short_names.json", COPY_DIR / "fail_reason_short.json"):
            raw = path.read_bytes()
            self.assertNotIn(b"\r\n", raw, str(path))

    def test_cli_regen_matches_artifact(self):
        import tempfile
        import os
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            out = Path(tmp) / "regen.json"
            rc = bsc.main(["--bundle", str(EVAL_DIR / self.artifact["derived_from"]["source_bundle"]),
                           # CL-CI-37: regen from the committed same-run snapshot,
                           # not the sliding weather_details window.
                           "--weather-snapshot", str(self.snapshot_path),
                           "--out", str(out)])
            self.assertEqual(rc, 0)
            self.assertEqual(out.read_bytes(), ARTIFACT.read_bytes())


if __name__ == "__main__":
    unittest.main()
