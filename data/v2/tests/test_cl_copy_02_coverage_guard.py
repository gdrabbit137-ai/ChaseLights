"""CL-COPY-02: copy coverage is a CI gate, not something a person notices.

CL-COPY-01 checks the shipped overrides behaviourally but only for the `tw`
catalogue, and nothing forced the copy dictionaries to move when new
opportunities or new metrics landed. Every expansion wave has produced the same
drift: a ticket adds subjects, the card silently falls back to a generic line
(or to nothing), and the gap is found by a human reading the audit sheet.

This is the CI guard, modelled on CL-CI-144 (contracts ↔ catalog):
  1. every opportunity the catalog ships has a handwritten override, and every
     entry is complete in zh-TW / en / ja;
  2. every metric that appears in ANY live contract has mechanical words and a
     priority, also trilingual — so the fallback path can never be wordless;
  3. failures name the offending opportunity ids / metrics, which is the whole
     point: the next person gets a list, not a mystery.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
LANGS = ("zh-TW", "en", "ja")
CATALOG = ROOT / "apps/web-v2/catalog.v2.json"
OVERRIDES = ROOT / "data/v2/copy/fail_reason_overrides.json"
SHORT = ROOT / "data/v2/copy/fail_reason_short.json"
OPP_DIR = ROOT / "data/v2/opportunities"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _catalog_opportunities() -> dict:
    doc = _load(CATALOG)
    return {o["opportunity_id"]: o for o in doc["opportunities"]}


def _live_contracts() -> dict:
    out = {}
    for path in sorted(OPP_DIR.glob("*.json")):
        doc = _load(path)
        if doc.get("lifecycle_status") == "retired":
            continue
        contract = doc.get("condition_contract") or {}
        out[doc["opportunity_id"]] = contract
    return out


def test_every_shipped_opportunity_has_handwritten_copy():
    catalog = _catalog_opportunities()
    overrides = _load(OVERRIDES)
    missing = sorted(set(catalog) - set(overrides))
    assert not missing, (
        "%d catalog opportunit(y/ies) have no fail-reason copy (first: %s). "
        "Add them to data/v2/copy/fail_reason_overrides.json — the card falls "
        "back to a generic line without them." % (len(missing), missing[:6]))


def _retired_opportunities() -> set:
    """CL-DATA-62: a retired product keeps its id on disk and out of the catalog,
    so its copy entry is reserved, not orphaned."""
    out = set()
    for path in sorted(OPP_DIR.glob("*.json")):
        doc = _load(path)
        if doc.get("lifecycle_status") == "retired":
            out.add(doc["opportunity_id"])
    return out


def test_no_orphaned_copy_entries():
    catalog = _catalog_opportunities()
    overrides = _load(OVERRIDES)
    orphaned = sorted(set(overrides) - set(catalog) - _retired_opportunities())
    assert not orphaned, (
        "%d copy entr(y/ies) describe opportunities the catalog no longer ships "
        "(first: %s) — they hide a rename or a retirement that never reached the "
        "dictionary." % (len(orphaned), orphaned[:6]))


def test_every_copy_entry_is_trilingual():
    overrides = _load(OVERRIDES)
    offenders = []
    for oid, metrics in overrides.items():
        if not isinstance(metrics, dict) or not metrics:
            offenders.append(f"{oid}: no metrics")
            continue
        for metric, words in metrics.items():
            if not isinstance(words, dict):
                offenders.append(f"{oid}.{metric}: not an object")
                continue
            missing = [lang for lang in LANGS
                       if not isinstance(words.get(lang), str) or not words[lang].strip()]
            if missing:
                offenders.append(f"{oid}.{metric}: missing {missing}")
    assert not offenders, "incomplete copy (first 8): %s" % offenders[:8]


def test_every_contract_metric_has_mechanical_words():
    """The fallback path must never be wordless, in any of the three languages."""
    short = _load(SHORT)
    words = short.get("words") or {}
    metrics = set()
    for contract in _live_contracts().values():
        for cond in contract.get("conditions") or []:
            metric = cond.get("metric")
            if metric:
                metrics.add(metric)
    wordless = sorted(m for m in metrics if m not in words)
    assert not wordless, (
        "%d metric(s) have no mechanical words in fail_reason_short.json "
        "(first: %s) — a card reporting that metric would have nothing to say."
        % (len(wordless), wordless[:8]))
    incomplete = sorted(m for m in metrics
                        if isinstance(words.get(m), dict)
                        and any(not isinstance(words[m].get(lang), str)
                                or not words[m][lang].strip() for lang in LANGS))
    assert not incomplete, (
        "metric(s) with incomplete trilingual words (first: %s)" % incomplete[:8])


def test_every_contract_metric_has_a_priority():
    """A metric with words but no priority can never become the dominant reason."""
    short = _load(SHORT)
    priority = short.get("metric_priority") or []
    metrics = set()
    for contract in _live_contracts().values():
        for cond in contract.get("conditions") or []:
            metric = cond.get("metric")
            if metric:
                metrics.add(metric)
    unranked = sorted(m for m in metrics if m not in priority)
    assert not unranked, (
        "%d metric(s) are missing from metric_priority (first: %s) — add them so "
        "the dominant-reason rule can rank them." % (len(unranked), unranked[:8]))


@pytest.mark.parametrize("lang", LANGS)
def test_overrides_do_not_fall_back_to_chinese(lang):
    """A non-Chinese entry that is byte-identical to the zh-TW line is untranslated."""
    overrides = _load(OVERRIDES)
    if lang == "zh-TW":
        pytest.skip("zh-TW is the source language")
    offenders = []
    for oid, metrics in overrides.items():
        for metric, words in metrics.items():
            if not isinstance(words, dict):
                continue
            if words.get(lang) and words.get(lang) == words.get("zh-TW"):
                offenders.append(f"{oid}.{metric}")
    assert not offenders, (
        "%d %s entr(y/ies) are identical to the Chinese line (first: %s) — "
        "that is the shape of an untranslated placeholder."
        % (len(offenders), lang, offenders[:8]))
