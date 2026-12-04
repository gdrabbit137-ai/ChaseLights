"""CL-CI-152: the max_tier cap is an owner POLICY decision, not bundle data.

The 160-contract cohort bound `max_tier` onto the evaluation bundle so the
derived card layer could read it. That leaked a product-tier decision into the
OWNER-GATED W1 artifact (`specs/v2/schema/evaluation-bundle-v0.1.schema.json`
and v0.2.0 both forbid additional properties), and the schema is correct: it
must stay untouched.

Locks the corrected shape:
  * the published bundle validates against BOTH schemas and carries zero
    `max_tier` keys anywhere (the builder never emits one — checked on the
    builder's own string constants, so it cannot be reintroduced silently);
  * build_subject_cards resolves caps from data/v2/policy/max-tier-caps.json
    through one cached loader, and the cap still binds (recommend -> shootable
    naming the subject) while an uncapped subject still earns recommend;
  * a missing/malformed table or a key naming no canonical opportunity raises
    instead of silently lifting the cap (a dropped cap publishes ✓ 推薦 for a
    subject the owner capped at ○ 可拍);
  * specs/v2 stays byte-identical to origin/main.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "data/v2/tools"
sys.path.insert(0, str(TOOLS))
import build_subject_cards as bsc  # noqa: E402

BUNDLE = ROOT / "apps/web-v2/evaluations-latest.json"
SCHEMAS = (ROOT / "specs/v2/schema/evaluation-bundle-v0.1.schema.json",
           ROOT / "specs/v2/schema/evaluation-bundle-v0.2.0.schema.json")
POLICY = ROOT / "data/v2/policy/max-tier-caps.json"
EVALUATE_BATCH = ROOT / "packages/core-v2/tools/evaluate_batch.py"

try:
    import jsonschema
except ImportError:  # pragma: no cover - the CI validator installs it
    jsonschema = None


def max_tier_paths(node, path="$"):
    """Every JSON path whose object key is exactly 'max_tier'."""
    hits = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "max_tier":
                hits.append("%s.%s" % (path, key))
            hits.extend(max_tier_paths(value, "%s.%s" % (path, key)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            hits.extend(max_tier_paths(value, "%s[%d]" % (path, index)))
    return hits


def v01_bundle():
    """A minimal v0.1.0-shaped bundle (the shipped artifact is 0.2.0)."""
    return {
        "evaluation_bundle_version": "0.1.0",
        "generated_at": "2026-12-10T00:00:00Z",
        "forecast_hours": 168,
        "guidance_only": True,
        "live_recommendation": False,
        "calibration_status": "PROVISIONAL_THRESHOLDS",
        "provider": {"name": "Open-Meteo", "licence": "CC BY 4.0",
                     "urls": {"terms": "https://open-meteo.com/en/terms",
                              "licence": "https://creativecommons.org/licenses/by/4.0/"}},
        "limitations_i18n": {"zh-TW": "僅供參考", "en": "Guidance only", "ja": "参考情報"},
        "place_count": 1,
        "opportunity_count": 1,
        "places": [{
            "place_id": "jp-003", "coordinate": [42.985, 144.382],
            "coordinate_source": "catalog",
            "timezone_display": {"iana": "Asia/Tokyo", "utc_offset_hours": 9,
                                 "status": "DISPLAY_APPROXIMATION"},
            "opportunities": [{
                "opportunity_id": "jp-003-P02", "genre_template": "overlook",
                "condition_contract_id": "CC-1",
                "condition_contract_sha256": "0" * 64,
                "days": [{"local_date": "2026-12-10",
                          "state": "GUIDANCE_SATISFIED",
                          "good_hours": ["10:00"],
                          "hour_counts": {"GUIDANCE_SATISFIED": 1,
                                          "UNFAVORABLE": 0, "NOT_EVALUABLE": 0},
                          "conditions": [{"id": "c1", "metric": "visibility",
                                          "tier": "MAIN", "role": "REQUIRED",
                                          "day_verdict": "PASS", "pass_hours": 1}]}],
            }],
        }],
    }


class BundleCleanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))

    def test_bundle_carries_zero_max_tier_keys(self):
        self.assertEqual(max_tier_paths(self.bundle), [])

    def test_v0_1_schema_accepts_a_clean_v0_1_bundle(self):
        if jsonschema is None:
            self.skipTest("jsonschema not installed")
        schema = json.loads(SCHEMAS[0].read_text(encoding="utf-8"))
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(v01_bundle()))
        self.assertEqual([str(e).splitlines()[0] for e in errors], [])

    def test_shipped_bundle_validates_against_v0_2_0_schema(self):
        if jsonschema is None:
            self.skipTest("jsonschema not installed")
        schema = json.loads(SCHEMAS[1].read_text(encoding="utf-8"))
        errors = list(jsonschema.Draft202012Validator(schema).iter_errors(self.bundle))
        self.assertEqual([str(e).splitlines()[0] for e in errors[:3]], [])

    def test_both_schemas_reject_max_tier_on_an_opportunity(self):
        """The coordinator: neither schema ever allows the key (owner gate)."""
        if jsonschema is None:
            self.skipTest("jsonschema not installed")
        cases = ((SCHEMAS[0], v01_bundle()),)
        for path, doc in cases:
            doc["places"][0]["opportunities"][0]["max_tier"] = None
            schema = json.loads(path.read_text(encoding="utf-8"))
            messages = [str(e).splitlines()[0] for e in
                        jsonschema.Draft202012Validator(schema).iter_errors(doc)]
            self.assertTrue(any("max_tier" in m for m in messages), (path.name, messages[:3]))
        doc = json.loads(json.dumps(self.bundle))
        doc["places"][0]["opportunities"][0]["max_tier"] = None
        schema = json.loads(SCHEMAS[1].read_text(encoding="utf-8"))
        messages = [str(e).splitlines()[0] for e in
                    jsonschema.Draft202012Validator(schema).iter_errors(doc)]
        self.assertTrue(any("max_tier" in m for m in messages), messages[:3])

    def test_builder_emits_no_max_tier_constant(self):
        """The builder cannot republish the cap: no 'max_tier' string literal."""
        import ast
        tree = ast.parse(EVALUATE_BATCH.read_text(encoding="utf-8"))
        literals = {node.value for node in ast.walk(tree)
                    if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        self.assertNotIn("max_tier", literals)

    def test_derivation_never_reads_max_tier_from_the_bundle(self):
        import inspect
        source = inspect.getsource(bsc.derive_place_days)
        self.assertNotIn('opp.get("max_tier")', source)
        self.assertNotIn('opp["max_tier"]', source)

    def test_specs_v2_matches_origin_main(self):
        try:
            has_ref = subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", "origin/main"],
                cwd=str(ROOT), capture_output=True, text=True)
        except OSError:
            self.skipTest("git unavailable")
        if has_ref.returncode != 0:
            self.skipTest("origin/main not resolvable in this checkout")
        diff = subprocess.run(
            ["git", "diff", "--name-only", "origin/main", "--", "specs/v2"],
            cwd=str(ROOT), capture_output=True, text=True)
        self.assertEqual(diff.returncode, 0, diff.stderr)
        self.assertEqual(diff.stdout.strip(), "")


class PolicyLoaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.registry = self.dir / "opportunities"
        self.registry.mkdir()
        for oid in ("place-1-P01", "place-2-P01"):
            (self.registry / ("%s.json" % oid)).write_text("{}", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def write_policy(self, caps):
        path = self.dir / "max-tier-caps.json"
        path.write_text(json.dumps({"caps": caps}), encoding="utf-8")
        return path

    def load(self, caps):
        return bsc.load_max_tier_caps(self.write_policy(caps),
                                      opportunity_dir=self.registry)

    def test_real_policy_table_loads_with_153_caps(self):
        caps = bsc.max_tier_caps()
        # Owner 2026-12 waterfall spec: 7 flow-based waterfall contracts were
        # removed from the policy table (160 -> 153); removing a key lifts the cap.
        self.assertEqual(len(caps), 153)
        self.assertEqual(set(caps.values()), {bsc.MAX_TIER_PLAYABLE})
        self.assertIn("jp-003-P02", caps)

    def test_missing_policy_file_fails_loudly(self):
        with self.assertRaises(bsc.MaxTierPolicyError) as ctx:
            bsc.load_max_tier_caps(self.dir / "absent.json",
                                   opportunity_dir=self.registry)
        self.assertIn("missing", str(ctx.exception))

    def test_unknown_opportunity_id_fails_loudly(self):
        """A typo'd key would silently lift a cap — it is a table error."""
        with self.assertRaises(bsc.MaxTierPolicyError) as ctx:
            self.load({"place-1-P01": "PLAYABLE", "ghost-9-P01": "PLAYABLE"})
        self.assertIn("ghost-9-P01", str(ctx.exception))

    def test_unknown_cap_value_fails_loudly(self):
        with self.assertRaises(bsc.MaxTierPolicyError) as ctx:
            self.load({"place-1-P01": "NEVER"})
        self.assertIn("place-1-P01", str(ctx.exception))

    def test_missing_caps_object_fails_loudly(self):
        path = self.dir / "max-tier-caps.json"
        path.write_text(json.dumps({"_meta": {}}), encoding="utf-8")
        with self.assertRaises(bsc.MaxTierPolicyError):
            bsc.load_max_tier_caps(path, opportunity_dir=self.registry)

    def test_missing_registry_fails_loudly(self):
        path = self.write_policy({"place-1-P01": "PLAYABLE"})
        with self.assertRaises(bsc.MaxTierPolicyError):
            bsc.load_max_tier_caps(path, opportunity_dir=self.dir / "nowhere")

    def test_loader_is_cached(self):
        self.assertIs(bsc.max_tier_caps(), bsc.max_tier_caps())


class CapStillBindsTests(unittest.TestCase):
    """End-to-end through the derivation: the cap ladder is unchanged."""

    CAPPED = "jp-003-P02"      # canonical id present in the policy table
    UNCAPPED = "jp-001-P01"    # canonical id absent from the policy table
    DATE = "2026-12-10"

    def setUp(self):
        self._saved = bsc.WEATHER_SNAPSHOT
        hours = [{"time": "%s %s" % (self.DATE, hh), "local_date": self.DATE,
                  "visibility": 40.0, "precipitation": 0.0, "rh": 60.0,
                  "sun_elevation": 30.0} for hh in ("10:00", "11:00", "12:00")]
        bsc.WEATHER_SNAPSHOT = {"places": {"jp-003": {self.DATE: hours}}}
        self.genres, self.fails = bsc.load_copy()

    def tearDown(self):
        bsc.WEATHER_SNAPSHOT = self._saved

    def derive(self, oid, genre="overlook"):
        name = {"zh-TW": "細岡展望台 晝景", "en": "Hosooka deck", "ja": "細岡展望台"}
        bundle = {
            "_source_path": "/tmp/bundle-test.json", "_source_sha256": "0" * 64,
            "places": [{
                "place_id": "jp-003", "coordinate": [42.985, 144.382],
                "timezone_display": {"utc_offset_hours": 9},
                "opportunities": [{
                    "opportunity_id": oid, "genre_template": genre,
                    "name_i18n": dict(name),
                    "days": [{"local_date": self.DATE,
                              "state": "GUIDANCE_SATISFIED",
                              "good_hours": ["10:00", "11:00"],
                              "conditions": [{
                                  "id": "c1", "metric": "visibility",
                                  "tier": "MAIN", "role": "REQUIRED",
                                  "operator": "gte", "threshold": 2,
                                  "value": 40, "pass_hours": 2,
                                  "day_verdict": "PASS"}],
                              "hour_counts": {}, "marginal_hours": []}],
                }],
            }],
        }
        doc, unknown = bsc.derive_place_days(bundle, self.genres, self.fails)
        self.assertEqual(unknown, set())
        return doc["places"]["jp-003"][self.DATE], name

    def test_capped_subject_publishes_shootable_with_its_name(self):
        day, name = self.derive(self.CAPPED)
        self.assertEqual(day["tier"], "shootable")
        self.assertEqual(day["tier_reason"], name)
        entry = day["suitable"][0]
        self.assertEqual(entry["opportunity_id"], self.CAPPED)
        self.assertNotIn("max_tier", entry)
        # The chip keeps the genre dictionary entry (CL-UI-62/63): a cap never
        # swaps a long contract name into subject_short, which is what made the
        # card render a sentence instead of a label.
        self.assertEqual(entry["subject_short"], self.genres["overlook"])
        self.assertEqual(entry["name"], name)

    def test_capped_general_subject_never_becomes_a_chip(self):
        """`general` is the baseline genre — no chip, capped or not (CL-UI-65 §4)."""
        self.CAPPED_GENERAL = "jp-005-P03"   # capped, genre_template "general"
        day, _ = self.derive(self.CAPPED_GENERAL, genre="general")
        self.assertEqual(day["suitable"], [])

    def test_uncapped_subject_still_reaches_recommend(self):
        day, _ = self.derive(self.UNCAPPED)
        self.assertEqual(day["tier"], "recommend")
        self.assertIsNone(day["tier_reason"])
        self.assertNotIn("opportunity_id", day["suitable"][0])


if __name__ == "__main__":
    unittest.main()
