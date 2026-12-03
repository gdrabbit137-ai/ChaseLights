"""Anti-clone linter for overlook `cloud_cover_low` rationales.

The overlook template's owner-correction prose was copied verbatim into every
contract instantiated from it, so 94 contracts shipped the identical sentence in
all three languages: a rationale that told a reviewer nothing about the place it
governed. This guard fails the build if any two live overlook contracts again
share a byte-identical `cloud_cover_low` rationale, if a translation is missing
or blank, or if the rationale carries no number (altitude / distance) to rest on.

Failure messages name the offending opportunity ids so the next person gets a
list, not a mystery.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
OPP_DIR = ROOT / "data" / "v2" / "opportunities"
LANGS = ("zh-TW", "en", "ja")


def _overlook_low_cloud() -> dict[str, dict]:
    out = {}
    for path in sorted(OPP_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        contract = doc.get("condition_contract") or {}
        if contract.get("genre_template") != "overlook":
            continue
        if doc.get("lifecycle_status") == "retired":
            continue
        for cond in contract.get("conditions") or []:
            if cond.get("metric") == "cloud_cover_low" and cond.get("threshold") == 30:
                out[doc["opportunity_id"]] = cond
    return out


def test_overlook_low_cloud_rationales_are_not_clones():
    rows = _overlook_low_cloud()
    assert rows, "no overlook contracts with cloud_cover_low <= 30 found"

    clones: dict[tuple[str, str], list[str]] = {}
    for lang in LANGS:
        seen: dict[str, list[str]] = {}
        for oid, cond in rows.items():
            text = (cond.get("rationale_i18n") or {}).get(lang)
            if not text:
                continue
            seen.setdefault(text.strip(), []).append(oid)
        for text, ids in seen.items():
            if len(ids) > 1:
                clones[(lang, text[:60])] = sorted(ids)

    assert not clones, (
        "%d cloned overlook rationale group(s) — every rationale must come from "
        "that place's own geography. First offenders: %s"
        % (len(clones), list(clones.values())[:3])
    )


def test_overlook_low_cloud_rationales_are_trilingual_and_grounded():
    rows = _overlook_low_cloud()
    incomplete, ungrounded = [], []
    for oid, cond in rows.items():
        rationale = cond.get("rationale_i18n") or {}
        if any(not (rationale.get(lang) or "").strip() for lang in LANGS):
            incomplete.append(oid)
        if not any(ch.isdigit() for ch in (rationale.get("zh-TW") or "")):
            ungrounded.append(oid)
            continue
        # the grounding number must be a distance/altitude or the band itself
        if not any(token in (rationale.get("en") or "") for token in (
                " m", " km", "0 m", "<=30", "30%")):
            ungrounded.append(oid)

    assert not incomplete, "rationale_i18n missing a language: %s" % incomplete[:6]
    assert not ungrounded, (
        "rationale cites no concrete number (altitude/distance/band): %s" % ungrounded[:6])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
