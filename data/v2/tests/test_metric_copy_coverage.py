"""Every metric a template or contract can gate on must have a fail-reason word
and a priority slot, or `build_subject_cards.py` refuses to run.

CL-PHYS-04 added `daylight_subject_window` to the waterfall and other daytime
templates but not to `data/v2/copy/fail_reason_short.json`. The scheduled
pipeline then died at step "Regenerate subject-cards from the same bundle" with
`FAIL: metrics/genres missing from the copy dictionaries: ['daylight_subject_window']`,
which skipped the bundle commit, the gate, and the now sidecar — the site kept
serving an old bundle for hours. This test fails the moment a new metric is
introduced without its copy.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
COPY = ROOT / "data/v2/copy/fail_reason_short.json"
TEMPLATES = ROOT / "data/v2/templates"
CONTRACTS = ROOT / "apps/web-v2/opportunity-contracts.json"


def metrics_used():
    used = set()
    for path in sorted(TEMPLATES.glob("*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for cond in doc.get("conditions") or []:
            if cond.get("metric"):
                used.add(cond["metric"])
    contracts = json.loads(CONTRACTS.read_text(encoding="utf-8"))["opportunities"]
    for opp in contracts.values():
        for cond in opp.get("conditions") or []:
            if cond.get("metric"):
                used.add(cond["metric"])
    return used


def test_every_gated_metric_has_a_priority_slot():
    copy = json.loads(COPY.read_text(encoding="utf-8"))
    priority = set(copy["metric_priority"])
    missing = sorted(metrics_used() - priority)
    assert not missing, (
        "these metrics gate templates/contracts but have no metric_priority entry, so "
        f"build_subject_cards.py will refuse the run: {missing}"
    )


def test_every_gated_metric_has_a_trilingual_word():
    copy = json.loads(COPY.read_text(encoding="utf-8"))
    words = copy["words"]
    used = metrics_used()
    missing = sorted(m for m in used if m not in words)
    assert not missing, f"metrics without a short-word entry: {missing}"
    for metric in used & set(words):
        entry = words[metric]
        for lang in ("zh-TW", "en", "ja"):
            assert entry.get(lang), f"{metric} is missing the {lang} word"
