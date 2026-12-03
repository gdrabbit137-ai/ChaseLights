"""CL-COPY-03: zh-TW copy must not contain Japanese sentences.

`zh-TW` had whole Japanese sentences in it (`細岡展望台から釧路川蛇行帯とヨシ原の
昼景`) because the corpus was machine-translated out of Japanese and only the
`name` layer was ever cleaned. A blanket "any kana" rule cannot ship, because
`伊根の舟屋` / `血の池地獄` are the real names of the places.

So `data/v2/tools/lint_zh_copy.py` is field-aware:
  * long-form fields (description / rationale / notes / any string > ~40 chars)
    must translate the sentence and keep only proper nouns, wrapped in 「」;
  * short titles must NOT gain quotes — a legitimate official name is whitelisted
    as a COMPLETE string in `zh_copy_whitelist.json`.

These tests pin the four behaviours the owner asked for, plus the corpus gate.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
LINT_PATH = ROOT / "data/v2/tools/lint_zh_copy.py"
WHITELIST = ROOT / "data/v2/tools/zh_copy_whitelist.json"


def _load_lint():
    spec = importlib.util.spec_from_file_location("lint_zh_copy", LINT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolve the defining module through sys.modules, so register
    # the module BEFORE executing it (a bare exec_module leaves __module__ None).
    sys.modules["lint_zh_copy"] = module
    spec.loader.exec_module(module)
    return module


lint = _load_lint()


def _doc(**zh_fields) -> dict:
    """Minimal opportunity carrying the given zh-TW fields."""
    doc = {"opportunity_id": "jp-test-P01", "name_i18n": {}, "description_i18n": {}}
    doc.update(zh_fields)
    return doc


def _write_corpus(tmp_path: Path, doc: dict) -> Path:
    (tmp_path / f"{doc['opportunity_id']}.json").write_text(
        json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return tmp_path


@pytest.fixture(scope="module")
def whitelist() -> dict:
    return lint.load_whitelist(WHITELIST)


def test_corpus_has_no_japanese_left_in_zh_tw():
    """The gate: every opportunity file lints clean."""
    violations = lint.lint_corpus(ROOT / "data/v2/opportunities", lint.load_whitelist(WHITELIST))
    assert not violations, (
        "%d zh-TW field(s) still carry untranslated Japanese (first 8):\n%s"
        % (len(violations), "\n".join(
            f"  {v.opportunity_id}  {v.path}  [{v.code}]  {v.snippet}"
            for v in violations[:8])))


def test_unquoted_japanese_sentence_in_description_fails_naming_id_and_path(
        tmp_path, whitelist):
    """Fixture with a Japanese sentence in `description` FAILS, naming id + path."""
    doc = _doc(
        name_i18n={"zh-TW": "細岡展望台眺望釧路川蛇行帶的日景"},
        description_i18n={"zh-TW": "細岡展望台から釧路川蛇行帯とヨシ原の昼景。機位位於展望台。"},
    )
    root = _write_corpus(tmp_path, doc)
    violations = lint.lint_corpus(root, whitelist)

    assert len(violations) == 1, violations
    v = violations[0]
    assert v.opportunity_id == "jp-test-P01"
    assert v.path == "description_i18n"
    assert v.rule == "long_form"
    assert "細岡展望台" in v.snippet


def test_untranslated_long_form_beside_a_quoted_name_still_fails(tmp_path, whitelist):
    """Quoting a proper noun is the escape hatch, not a blanket exemption."""
    doc = _doc(description_i18n={
        "zh-TW": "從「細岡展望台」可见釧路川蛇行帯とヨシ原的日景。"})
    root = _write_corpus(tmp_path, doc)
    violations = lint.lint_corpus(root, whitelist)
    assert [v.path for v in violations] == ["description_i18n"]
    assert violations[0].code in {"hiragana", "particle"}


def test_quoted_japanese_proper_noun_in_long_form_passes(tmp_path, whitelist):
    doc = _doc(description_i18n={
        "zh-TW": "自「細岡展望台」眺望釧路川蛇行帶與蘆原，午後光線由西南方進入。"})
    root = _write_corpus(tmp_path, doc)
    assert lint.lint_corpus(root, whitelist) == []


def test_whitelisted_exact_title_passes(tmp_path, whitelist):
    """`伊根の舟屋` is the official name — short titles pass without quotes."""
    doc = _doc(
        name_i18n={"zh-TW": "伊根の舟屋"},
        navigation_targets=[{"label_i18n": {"zh-TW": "伊根の舟屋"}}],
        description_i18n={"zh-TW": "伊根灣沿岸的舟屋群，面向若峽灣的平靜水面。"},
    )
    root = _write_corpus(tmp_path, doc)
    assert lint.lint_corpus(root, whitelist) == []


def test_substring_of_whitelisted_title_is_not_whitelisted(tmp_path, whitelist):
    """`伊根の舟屋展望台` is a sentence, not the name — whitelist is exact-match."""
    doc = _doc(name_i18n={"zh-TW": "伊根の舟屋展望台"})
    root = _write_corpus(tmp_path, doc)
    violations = lint.lint_corpus(root, whitelist)

    assert len(violations) == 1
    assert violations[0].path == "name_i18n"
    assert violations[0].rule == "short_title"
    assert violations[0].code == "untranslated_title"


def test_short_title_must_not_be_wrapped_in_quotes(tmp_path, whitelist):
    """Owner ruling: quoting a short title makes the card ugly — whitelist instead."""
    doc = _doc(name_i18n={"zh-TW": "「伊根の舟屋」"})
    root = _write_corpus(tmp_path, doc)
    violations = lint.lint_corpus(root, whitelist)
    assert [v.code for v in violations] == ["quote_in_short_title"]
