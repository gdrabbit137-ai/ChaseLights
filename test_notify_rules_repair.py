"""CL-UX-03: the notify-rules repair tool must remove ONLY the polluted rule.

Proves, on a real fixture payload of the GET /api/v1/notify/rules shape, that
ops/notify_rules_repair.py selects rules with no place and no subject and deletes
exactly those through the public DELETE route — never a legitimate place-level,
subject or custom-conditions rule.
"""
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "ops" / "notify_rules_repair.py"
FIXTURE = ROOT / "ops" / "notify_rules_sample.json"


def load_tool():
    spec = importlib.util.spec_from_file_location("notify_rules_repair", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RepairSelectionTest(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool()
        self.rules = json.loads(FIXTURE.read_text(encoding="utf-8"))["rules"]

    def test_only_the_placeless_subjectless_rule_is_an_orphan(self):
        doomed = self.tool.select_orphans(self.rules)
        self.assertEqual(sorted(r["id"] for r in doomed), ["r_orphan_1", "r_orphan_2"])
        # blank string and missing field are the same class as null
        self.assertTrue(self.tool.is_orphan({"place_id": "  ", "opportunity_id": None}))
        self.assertTrue(self.tool.is_orphan({"opportunity_id": None}))

    def test_legitimate_rules_are_never_orphans(self):
        by_id = {r["id"]: r for r in self.rules}
        for keep in ("r_place_level_keep", "r_subject_keep", "r_custom_keep"):
            self.assertFalse(self.tool.is_orphan(by_id[keep]), keep)
        # a custom-conditions rule stores opportunity_id NULL by contract —
        # it must never be swept up by an opportunity_id-only filter.
        self.assertFalse(self.tool.is_orphan(
            {"place_id": "cp_1", "opportunity_id": None,
             "custom_conditions": {"windows": []}}))

    def test_classify_counts_every_class(self):
        summary = self.tool.classify(self.rules)
        self.assertEqual(summary, {"total": 5, "orphan": 2, "place_level": 1,
                                  "subject": 1, "custom": 1})

    def test_apply_deletes_only_the_orphans_through_the_public_route(self):
        alive = {r["id"] for r in self.rules}
        calls = []

        def fake_http(method, url):
            calls.append((method, url))
            if method == "GET":
                return 200, {"rules": [r for r in self.rules if r["id"] in alive]}
            rid = url.rsplit("/", 1)[-1]
            if rid in alive:
                alive.discard(rid)
                return 200, {"ok": True, "deleted": rid}
            return 404, {"error": "rule not found"}

        result = self.tool.repair(self.rules, "https://example.test", "cl_at=x",
                                  apply=True, http=fake_http)
        self.assertEqual(sorted(result["deleted"]), ["r_orphan_1", "r_orphan_2"])
        self.assertEqual(result["failed"], [])
        self.assertEqual(alive, {"r_place_level_keep", "r_subject_keep", "r_custom_keep"})
        # every delete went to DELETE /api/v1/notify/rules/<id>
        deletes = [u for m, u in calls if m == "DELETE"]
        self.assertEqual(sorted(deletes), [
            "https://example.test/api/v1/notify/rules/r_orphan_1",
            "https://example.test/api/v1/notify/rules/r_orphan_2",
        ])

    def test_dry_run_deletes_nothing(self):
        calls = []

        def fake_http(method, url):
            calls.append((method, url))
            return 200, {}

        result = self.tool.repair(self.rules, "https://example.test", "cl_at=x",
                                  apply=False, http=fake_http)
        self.assertEqual(result["deleted"], [])
        self.assertEqual([m for m, _ in calls], [])

    def test_cli_dry_run_on_the_fixture_payload(self):
        proc = subprocess.run([sys.executable, str(SCRIPT), "--payload", str(FIXTURE)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("orphan=2", proc.stdout)
        self.assertIn("r_orphan_1", proc.stdout)
        self.assertNotIn("r_place_level_keep", proc.stdout)
        self.assertIn("dry run", proc.stdout)


class LegacyPlaceLevelTest(unittest.TestCase):
    """CL-UX-04: the pre-CL-UX-03 place-level rule on a spot WITH subjects."""

    def setUp(self):
        self.tool = load_tool()
        self.rules = json.loads(FIXTURE.read_text(encoding="utf-8"))["rules"]
        # tw-006 has subject opportunities; a synthetic place has none.
        self.places = {"tw-006", "tw-086"}

    def test_default_mode_still_never_touches_place_level(self):
        self.assertEqual(self.tool.select_legacy_place_level(self.rules, None), [])
        result = self.tool.repair(self.rules, "https://example.test", "cl_at=x", apply=False)
        self.assertEqual(result["legacy_place_level"], [])
        self.assertEqual(sorted(result["orphans"]), ["r_orphan_1", "r_orphan_2"])

    def test_legacy_class_is_the_place_level_rule_of_a_spot_with_subjects(self):
        doomed = self.tool.select_legacy_place_level(self.rules, self.places)
        self.assertEqual([r["id"] for r in doomed], ["r_place_level_keep"])
        # a subject rule, a custom-conditions rule and an orphan are never legacy
        self.assertFalse(self.tool.is_legacy_place_level(
            {"place_id": "tw-006", "opportunity_id": "tw-006-P02"}, self.places))
        self.assertFalse(self.tool.is_legacy_place_level(
            {"place_id": "tw-006", "opportunity_id": None, "custom_conditions": {"windows": []}}, self.places))
        self.assertFalse(self.tool.is_legacy_place_level(
            {"place_id": None, "opportunity_id": None}, self.places))
        # a place-level rule for a spot WITHOUT subjects stays legitimate
        self.assertFalse(self.tool.is_legacy_place_level(
            {"place_id": "cp_no_subjects", "opportunity_id": None}, self.places))

    def test_legacy_apply_deletes_orphans_and_legacy_only(self):
        alive = {r["id"] for r in self.rules}
        calls = []

        def fake_http(method, url):
            calls.append((method, url))
            if method == "GET":
                return 200, {"rules": [r for r in self.rules if r["id"] in alive]}
            rid = url.rsplit("/", 1)[-1]
            if rid in alive:
                alive.discard(rid)
                return 200, {"ok": True, "deleted": rid}
            return 404, {"error": "rule not found"}

        result = self.tool.repair(self.rules, "https://example.test", "cl_at=x",
                                  apply=True, http=fake_http, legacy_places=self.places)
        self.assertEqual(sorted(result["deleted"]),
                         ["r_orphan_1", "r_orphan_2", "r_place_level_keep"])
        self.assertEqual(alive, {"r_subject_keep", "r_custom_keep"})
        deletes = sorted(u for m, u in calls if m == "DELETE")
        self.assertIn("https://example.test/api/v1/notify/rules/r_place_level_keep", deletes)

    def test_cli_flag_picks_up_the_real_catalog(self):
        places = self.tool.places_with_subjects()
        self.assertIn("tw-086", places)  # 八里左岸公園 has subjects in the catalog
        proc = subprocess.run([sys.executable, str(SCRIPT), "--payload", str(FIXTURE),
                               "--legacy-place-level"],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("legacy-place-level: 1 rule(s)", proc.stdout)
        self.assertIn("r_place_level_keep", proc.stdout)
        self.assertIn("dry run", proc.stdout)
        # without the flag the line is absent
        proc2 = subprocess.run([sys.executable, str(SCRIPT), "--payload", str(FIXTURE)],
                               capture_output=True, text=True, encoding="utf-8")
        self.assertNotIn("legacy-place-level:", proc2.stdout)


if __name__ == "__main__":
    unittest.main()
