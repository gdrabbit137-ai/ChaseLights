#!/usr/bin/env python3
"""CL-COPY-03 — field-aware lint for Japanese leaking into zh-TW copy.

The corpus was machine-translated out of Japanese and the Japanese source kept
surviving in `zh-TW`: whole sentences in `description_i18n`, and Japanese place
names in `name_i18n` / `navigation_targets[].label_i18n`. A blanket "kana in
zh-TW" rule cannot work, because a large part of the Japanese is *legitimate*:
`伊根の舟屋`, `吹割の滝`, `血の池地獄` are the real names of the places and
translating them away would be wrong.

So the rule is field-aware, exactly as the owner specified:

  long-form fields  (description / rationale / notes / access notes /
                     evidence_claims[].scope_note / any string over 40 chars)
      Japanese is only allowed *inside* 「…」/（…）/(…) — a proper noun must be
      quoted so a reader can tell a name from a sentence. Anything else fails.

  short fields      (name_i18n, label_i18n, title*, …)
      Quoting is ugly on a card, so a short title must NOT gain 「」. A
      legitimate official name instead goes into `zh_copy_whitelist.json` and is
      matched as a COMPLETE string — `伊根の舟屋` passes, `伊根の舟屋展望台`
      does not, because a substring match would whitelist any sentence that
      happens to start with a known name.

Detection outside quotes: any hiragana (U+3040–U+309F), plus the Japanese
particles/endings から / まで / です / ます / を / と / の, so a fully-Japanese
sentence without the tell-tale の is still caught.

Usage:
    python data/v2/tools/lint_zh_copy.py            # whole corpus, text report
    python data/v2/tools/lint_zh_copy.py --json     # machine-readable report
    python data/v2/tools/lint_zh_copy.py --root DIR # another corpus (fixtures)

Exit status is 1 when any violation is found, so it can be a CI gate.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROOT = REPO_ROOT / "data/v2/opportunities"
DEFAULT_WHITELIST = Path(__file__).resolve().with_name("zh_copy_whitelist.json")

# U+3040–U+309F: hiragana. Katakana (U+30A0–U+30FF) is deliberately NOT flagged
# on its own — foreign proper nouns written in katakana are a case-by-case call
# and a machine cannot decide them (spec: 片假名需個案判斷).
HIRAGANA_RE = re.compile(r"[\u3040-\u309F]")
# Japanese function words. の/まで/です are hiragana and already covered, but the
# list is spelled out because it is the owner's contract and it catches the
# "kanji sentence with one particle" shape that a naive kana count misses.
PARTICLE_RE = re.compile(r"から|まで|です|ます|を|と|の")

# 「…」 『…』 and both bracket styles; stripped pairwise, innermost first.
QUOTE_PATTERNS = (
    re.compile(r"「[^「」]*」"),
    re.compile(r"『[^『』]*』"),
    re.compile(r"（[^（）]*）"),
    re.compile(r"\([^()]*\)"),
)

# Field names whose value is a short label on a card. Anything else is long-form.
SHORT_FIELDS = frozenset({
    "name_i18n",
    "label_i18n",
    "title_i18n",
    "short_name_i18n",
    "title",
    "name",
    "subject_short",
})
LONG_FIELDS = frozenset({
    "description_i18n",
    "rationale_i18n",
    "notes_i18n",
    "access_notes_i18n",
    "safety_notes_i18n",
    "scope_note",
})
LONG_FORM_MIN_CHARS = 40  # "any string over ~40 chars" is long-form by size

_CODE_FIELD_KEY = "zh-TW"


@dataclass(frozen=True)
class Violation:
    opportunity_id: str
    path: str
    rule: str  # "short_title" | "long_form"
    code: str  # "hiragana" | "particle" | "quote_in_short_title"
    snippet: str
    message: str

    def as_dict(self) -> dict:
        return asdict(self)


def strip_quoted_spans(text: str) -> str:
    """Blank every quoted span so only *unquoted* prose is examined."""
    prev = None
    while prev != text:
        prev = text
        for pattern in QUOTE_PATTERNS:
            text = pattern.sub("", text)
    return text


def _snippet(text: str, index: int, width: int = 34) -> str:
    """The sentence-ish window around an offending character."""
    start = max(0, index - width)
    end = min(len(text), index + width)
    return text[start:end].replace("\n", " ")


def classify_rule(field_key: str, value: str) -> str:
    """'short_title' or 'long_form' for a zh-TW leaf."""
    if field_key in LONG_FIELDS:
        return "long_form"
    if field_key in SHORT_FIELDS:
        # A "short" field that is actually a paragraph is long-form.
        return "long_form" if len(value) > LONG_FORM_MIN_CHARS else "short_title"
    return "long_form"


def _iter_zh_strings(node, path: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], str, str]]:
    """Yield (path segments, field key, value) for every zh-TW string."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _iter_zh_strings(value, path + (key,))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _iter_zh_strings(value, path + (f"[{index}]",))
    elif isinstance(node, str) and path and path[-1] == _CODE_FIELD_KEY:
        field_key = path[-2] if len(path) >= 2 else ""
        # drop the trailing `[i]` marker of a parent list: conditions[3]/notes_i18n
        yield path[:-1], field_key, node


def _join_path(path: tuple[str, ...]) -> str:
    out = ""
    for part in path:
        if part.startswith("["):
            out += part
        else:
            out += ("/" if out else "") + part
    return out


def check_string(
    opportunity_id: str,
    path: tuple[str, ...],
    field_key: str,
    value: str,
    whitelist: dict,
) -> list[Violation]:
    rule = classify_rule(field_key, value)
    where = _join_path(path)
    bare = strip_quoted_spans(value)
    violations: list[Violation] = []

    if rule == "short_title":
        if "「" in value or "」" in value:
            violations.append(Violation(
                opportunity_id, where, rule, "quote_in_short_title",
                value[:80],
                "short titles must not be wrapped in 「」 — whitelist the exact "
                "official name in zh_copy_whitelist.json instead",
            ))
            return violations
        match = HIRAGANA_RE.search(bare) or PARTICLE_RE.search(bare)
        if match is None:
            return violations
        if value in (whitelist.get("short_titles") or {}):
            return violations
        violations.append(Violation(
            opportunity_id, where, rule, "untranslated_title",
            _snippet(value, match.start()),
            "Japanese in a short title: translate it to zh-TW, or — if the whole "
            "string is a legitimate official name — add the COMPLETE string to "
            "zh_copy_whitelist.json",
        ))
        return violations

    # long form: hiragana / particles are only legal inside quoted spans
    match = HIRAGANA_RE.search(bare)
    code = "hiragana"
    if match is None:
        match = PARTICLE_RE.search(bare)
        code = "particle"
    if match is None:
        return violations
    violations.append(Violation(
        opportunity_id, where, rule, code, _snippet(value, match.start()),
        "untranslated Japanese sentence in a long-form zh-TW field: translate it "
        "to zh-TW and, if a proper noun survives, wrap that noun in 「」",
    ))
    return violations


def lint_document(doc: dict, whitelist: dict) -> list[Violation]:
    oid = doc.get("opportunity_id", "<no-id>")
    out: list[Violation] = []
    for path, field_key, value in _iter_zh_strings(doc):
        if not isinstance(value, str) or not value.strip():
            continue
        out.extend(check_string(oid, path, field_key, value, whitelist))
    return out


def load_whitelist(path: Path | str = DEFAULT_WHITELIST) -> dict:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    titles = doc.get("short_titles") or {}
    if not isinstance(titles, dict):
        raise SystemExit(f"{path}: short_titles must be an object of exact strings")
    return doc


def lint_corpus(root: Path | str = DEFAULT_ROOT, whitelist: dict | None = None) -> list[Violation]:
    whitelist = whitelist if whitelist is not None else load_whitelist()
    root = Path(root)
    violations: list[Violation] = []
    for file in sorted(root.glob("*.json")):
        doc = json.loads(file.read_text(encoding="utf-8"))
        violations.extend(lint_document(doc, whitelist))
    return violations


def format_report(violations: list[Violation], scanned: int | None = None) -> str:
    lines = []
    if scanned is not None:
        lines.append(f"scanned {scanned} opportunity files")
    lines.append(f"{len(violations)} zh-TW violation(s)")
    for v in violations:
        lines.append(f"  {v.opportunity_id}  {v.path}  [{v.rule}/{v.code}]")
        lines.append(f"      {v.snippet}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="lint Japanese leakage in zh-TW copy")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="opportunities directory")
    parser.add_argument("--whitelist", default=str(DEFAULT_WHITELIST), help="whitelist JSON")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of text")
    parser.add_argument("--max", type=int, default=0, help="limit printed violations (0 = all)")
    args = parser.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        raise SystemExit(f"not a directory: {root}")
    whitelist = load_whitelist(args.whitelist)
    violations = lint_corpus(root, whitelist)
    files = len(list(root.glob("*.json")))

    if args.max:
        violations = violations[: args.max]
    if args.json:
        print(json.dumps(
            {"files": files, "violations": [v.as_dict() for v in violations]},
            ensure_ascii=False, indent=1))
    else:
        print(format_report(violations, files))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
