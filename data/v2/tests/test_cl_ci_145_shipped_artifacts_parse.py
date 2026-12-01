"""CL-CI-145: every shipped artifact must parse. No conflict markers, ever.

A merge of two generated-snapshot branches left git conflict markers inside
`apps/web-v2/evaluations-latest.json` and the file was published: the live site
served `<<<<<<< HEAD` as the first bytes of the bundle the whole UI reads. The
merge tooling treats that path as a "generated" file, so nothing in the suite
ever parsed it — the deployment was the only thing that noticed, and it did not
notice at all.

This guard parses every JSON artifact the site actually serves and fails hard if
any of them is unreadable or still carries a merge marker.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]

SHIPPED_JSON = [
    "apps/web-v2/evaluations-latest.json",
    "apps/web-v2/catalog.v2.json",
    "apps/web-v2/browse-index.v2.json",
    "apps/web-v2/opportunity-contracts.json",
    "apps/web-v2/now-latest.json",
    "data/v2/seasonal-calendar.json",
]

MARKERS = ("<<<<<<<", ">>>>>>>", "\n=======\n")


def _check(path: str) -> None:
    p = ROOT / path
    if not p.exists():
        pytest.skip(f"{path} is not present in this checkout")
    raw = p.read_text(encoding="utf-8")
    for marker in MARKERS:
        assert marker not in raw[:4000] and marker not in raw[-4000:], (
            f"{path} carries a git conflict marker ({marker.strip()!r}) — "
            "resolve the merge properly; this file is published to the site")
    try:
        json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"{path} is not valid JSON: {exc}") from exc


@pytest.mark.parametrize("path", SHIPPED_JSON)
def test_shipped_artifact_parses(path):
    _check(path)


def test_no_merge_markers_anywhere_in_shipped_json():
    """A marker deep inside a 12 MB bundle would slip past a head/tail check."""
    offenders = []
    for path in SHIPPED_JSON:
        p = ROOT / path
        if not p.exists():
            continue
        raw = p.read_text(encoding="utf-8")
        if any(m in raw for m in ("<<<<<<< ", ">>>>>>> ")):
            offenders.append(path)
    assert not offenders, f"conflict markers left inside published artifacts: {offenders}"
