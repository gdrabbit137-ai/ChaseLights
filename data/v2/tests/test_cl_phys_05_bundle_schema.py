"""CL-PHYS-05 schema guard.

The batch evaluator began emitting `day.marginal_hours` while
`specs/v2/schema/evaluation-bundle-v0.2.0.schema.json` still declared
`additionalProperties: false` on the day object. Every scheduled
`update_evaluations` run then died at step "Validate bundle against schema"
with `Additional properties are not allowed ('marginal_hours' was unexpected)`
— a field the evaluator writes and the schema had never been told about.

This test pins the two halves together: the day subschema must declare every
optional day key the evaluator can emit, and a real bundle carrying those keys
must validate.
"""
import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = ROOT / "specs/v2/schema/evaluation-bundle-v0.2.0.schema.json"
BUNDLE = ROOT / "apps/web-v2/evaluations-latest.json"

# Day keys the evaluator may write. A key added to the evaluator without a schema
# entry is exactly the outage this file guards against.
EXPECTED_DAY_KEYS = {
    "local_date", "state", "good_hours", "capped_only",
    "hour_counts", "conditions", "good_hours_v2", "marginal_hours",
}


def day_subschema():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    return (schema["properties"]["places"]["items"]["properties"]["opportunities"]
            ["items"]["properties"]["days"]["items"])


def test_day_subschema_declares_every_evaluator_key():
    subschema = day_subschema()
    assert subschema.get("additionalProperties") is False, \
        "the day object must stay strict; new keys are added deliberately"
    declared = set(subschema["properties"])
    missing = EXPECTED_DAY_KEYS - declared
    assert not missing, f"evaluator emits day keys the schema forbids: {sorted(missing)}"


def test_bundle_with_marginal_hours_validates():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    bundle = json.loads(BUNDLE.read_text(encoding="utf-8"))

    # a bundle without the optional key must still pass (old artifacts stay valid)
    assert not list(jsonschema.Draft202012Validator(schema).iter_errors(bundle))

    scored = 0
    for place in bundle["places"]:
        for opp in place["opportunities"]:
            for day in opp.get("days") or []:
                day["marginal_hours"] = ["18:00", "19:00"]
                scored += 1
                break
            if scored:
                break
        if scored:
            break
    assert scored, "fixture bundle has no day to annotate"

    errors = list(jsonschema.Draft202012Validator(schema).iter_errors(bundle))
    assert not errors, errors[:3]

    # and the pattern must still reject a malformed hour
    bad = json.loads(BUNDLE.read_text(encoding="utf-8"))
    bad["places"][0]["opportunities"][0]["days"][0]["marginal_hours"] = ["6pm"]
    assert list(jsonschema.Draft202012Validator(schema).iter_errors(bad)), \
        "a non HH:MM marginal hour must be rejected"
