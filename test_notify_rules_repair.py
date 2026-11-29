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


if __name__ == "__main__":
    unittest.main()
