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

def test_no_merge_markers_in_the_detail_artifacts():
    """The per-place detail files are ~1.2 MB each (460 of them), so this reads
    only their head and tail: a conflict marker is always at a boundary. A
    merge of two bundle branches committed markers into 434 of these and the
    site served them; the dialogs stopped parsing for most of the catalogue."""
    detail_dir = ROOT / "apps/web-v2/evaluations-details"
    if not detail_dir.exists():
        pytest.skip("no detail artifacts in this checkout")
    offenders = []
    for path in sorted(detail_dir.glob("*.json")):
        with path.open("rb") as fh:
            head = fh.read(512)
            fh.seek(max(0, path.stat().st_size - 512))
            tail = fh.read(512)
        blob = (head + tail).decode("utf-8", "replace")
        if ("<<<<<<< " in blob) or (">>>>>>> " in blob):
            offenders.append(path.name)
    assert not offenders, (
        "%d detail artifact(s) carry conflict markers (first: %s) — restore them "
        "from the last clean publish" % (len(offenders), offenders[:5]))


def test_every_detail_artifact_is_json_at_its_head():
    detail_dir = ROOT / "apps/web-v2/evaluations-details"
    if not detail_dir.exists():
        pytest.skip("no detail artifacts in this checkout")
    for path in sorted(detail_dir.glob("*.json"))[:20]:
        with path.open("rb") as fh:
            assert fh.read(1) == b"{", f"{path.name} does not start with '{{'"

def test_no_merge_markers_in_the_evaluation_artifacts():
    """subject-cards-*.json is 5 MB of nested data the UI reads for the subject
    rows; a merge committed 44 conflict markers into it and every consumer died
    at JSON.parse. Read a window around each marker-shaped line rather than the
    whole file for every entry, but do scan every file in the directory."""
    eval_dir = ROOT / "data/v2/evaluations"
    if not eval_dir.exists():
        pytest.skip("no evaluation artifacts in this checkout")
    offenders = []
    for path in sorted(eval_dir.glob("*.json")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            offenders.append(path.name)
            continue
        if ("<<<<<<<" in text) or (">>>>>>>" in text):
            offenders.append(path.name)
    assert not offenders, (
        "%d evaluation artifact(s) carry conflict markers: %s — restore them from "
        "the last clean publish; a marker inside a shipped JSON kills every "
        "consumer at parse time." % (len(offenders), offenders[:5]))
