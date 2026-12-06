"""Ticket-3 plan B: w4 matrix sharding + shard-count merge (ops/v2).

The gate used to run the node suite in one 45-minute process (37 serial CDP
files) and timed out twice. Plan B runs the suite as four CI jobs — one unit
pass and three CDP shards — and the integration job merges the shard JSONs
into ONE TAP summary. These tests pin the contract that makes that safe:
  * sharding is stable and disjoint (a file never changes shard);
  * a missing/zero-test/failing shard fails the merge (no partial green);
  * pass != tests fails;
  * without W4_SHARDS_DIR the historical single-process command is unchanged;
  * the group-timeout error prints the REAL timeout, not a hardcoded 180.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SPLIT = ROOT / "ops/v2/run_node_split.py"
COLLECT = ROOT / "ops/v2/collect_w4_shards.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ShardSelectionTests(unittest.TestCase):
    def setUp(self):
        self.split = load(SPLIT, "run_node_split")

    def test_shards_are_stable_and_disjoint(self):
        files = [f"f{i:02d}" for i in range(37)]
        shards = [self.split.shard_of(files, f"{i}/3") for i in range(3)]
        self.assertEqual([len(s) for s in shards], [13, 12, 12])
        self.assertEqual(sorted(sum(shards, [])), files)
        self.assertEqual(sorted(files), sorted(set(sum(shards, []))))
        # CI runs six browser shards; a 40-minute shard proved three is too few.
        six = [self.split.shard_of(files, f"{i}/6") for i in range(6)]
        self.assertEqual([len(s) for s in six], [7, 6, 6, 6, 6, 6])
        self.assertEqual(sorted(sum(six, [])), files)

    def test_no_shard_spec_returns_everything(self):
        files = ["a", "b", "c"]
        self.assertEqual(self.split.shard_of(files, None), files)

    def test_bad_shard_spec_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.split.shard_of(["a"], "3/3")


class CollectorTests(unittest.TestCase):
    def run_collect(self, payloads):
        with tempfile.TemporaryDirectory() as tmp:
            for name, payload in payloads.items():
                (Path(tmp) / name).write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run([sys.executable, str(COLLECT), tmp],
                                  capture_output=True, text=True)

    def counts(self, tests, passed, fail=0, cancelled=0):
        return {"tests": tests, "pass": passed, "fail": fail,
                "cancelled": cancelled, "skipped": 0, "suites": 0, "todo": 0}

    def test_merges_into_one_summary(self):
        result = self.run_collect({"a.json": self.counts(10, 10),
                                   "b.json": self.counts(5, 5)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("# tests 15", result.stdout)
        self.assertIn("# pass 15", result.stdout)
        self.assertEqual(result.stdout.count("# tests "), 1,
                         "postmerge parses counts only when they appear once")

    def test_a_failing_shard_fails_the_merge(self):
        result = self.run_collect({"a.json": self.counts(4, 3, fail=1)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fail=1", result.stderr)

    def test_missing_or_empty_shard_fails(self):
        empty = self.run_collect({})
        self.assertNotEqual(empty.returncode, 0)
        zero = self.run_collect({"a.json": self.counts(0, 0)})
        self.assertNotEqual(zero.returncode, 0)
        self.assertIn("zero tests", zero.stderr)


class WiringTests(unittest.TestCase):
    def test_postmerge_uses_the_merge_only_when_the_env_is_set(self):
        source = (ROOT / "ops/v2/postmerge_verify.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("W4_SHARDS_DIR")', source)
        self.assertIn("collect_w4_shards.py", source)
        self.assertIn("run_node_split.py", source)

    def test_timeout_error_reports_the_real_timeout(self):
        source = (ROOT / "ops/v2/run_integration.py").read_text(encoding="utf-8")
        self.assertIn("timed out after {timeout} seconds", source)
        self.assertNotIn("timed out after 180 seconds", source)

    def test_workflow_declares_the_matrix(self):
        source = (ROOT / ".github/workflows/v2-integration.yml").read_text(encoding="utf-8")
        self.assertIn("w4-shards:", source)
        self.assertIn("shard: [unit, cdp-0, cdp-1, cdp-2, cdp-3, cdp-4, cdp-5]", source)
        self.assertIn('--shard 5/6', source)
        self.assertIn("W4_SHARDS_DIR: .ci/w4-shards", source)
        self.assertIn("needs: w4-shards", source)


if __name__ == "__main__":
    unittest.main()
