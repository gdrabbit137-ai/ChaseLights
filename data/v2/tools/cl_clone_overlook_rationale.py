"""GAP 2 — rewrite the cloned overlook `cloud_cover_low` rationales per place.

Background: the overlook template's owner-correction prose (2026-10-26, "low
cloud replaces total cloud") was copied verbatim into every contract
instantiated from the template, so 94 of the 96 overlook contracts carrying
`cloud_cover_low <= 30` shipped a byte-identical rationale in all three
languages — a clone that no longer said anything about the place it governed.

This tool replaces that text with a per-place rationale that rests on the
numbers the contract itself carries (recorded altitude_m, measured
camera->subject distance_m, or the honest "camera stands on the subject" 0 m)
and on the landform the contract names (ridge / basin / gorge / coast /
urban / crater rim), and states what a 30 % low-cloud band actually does
there. Where two places share a geography the text says so explicitly (e.g.
us-083-P01/P02 share the same Rainier flank belt; tw-169-style gorge pairs
share the "30 % is already half a valley" reading) rather than inventing a
difference.

Thresholds, operators, genre and every other field are untouched.

Usage: python data/v2/tools/cl_clone_overlook_rationale.py [root]
Idempotent: rewrites only records whose rationale_i18n differs.
"""
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
OPP = ROOT / "data" / "v2" / "opportunities"
TABLE = Path(__file__).resolve().with_name("cl_clone_overlook_rationales.json")
LANGS = ("zh-TW", "en", "ja")

# tw-086-P02's rationale was the only place the 2026-10-26 owner correction was
# recorded; keep that provenance in the note instead of dropping it with the text.
EXTRA_NOTES = {
    "tw-086-P02": {
        "zh-TW": "低雲 ≤30% 為 2026-10-26 owner 修正口徑（總雲改判低雲）；threshold_source=evidence_review。",
        "en": "The low-cloud <=30% gauge is the owner correction of 2026-10-26 (total cloud replaced by low cloud); threshold_source=evidence_review.",
        "ja": "下層雲≤30%は2026-10-26のオーナー修正口径（全雲量から下層雲へ）。threshold_source=evidence_review。",
    },
}


def write(doc_path: Path, doc) -> None:
    # Repo convention for data/v2/opportunities: 1-space indent, CRLF, trailing newline.
    doc_path.write_bytes((json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
                         .replace("\n", "\r\n").encode("utf-8"))


def main() -> None:
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    changed, missing = [], []
    for oid, rationale in sorted(table.items()):
        path = OPP / f"{oid}.json"
        if not path.exists():
            missing.append(oid)
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        touched = False
        for cond in doc["condition_contract"]["conditions"]:
            if cond.get("metric") != "cloud_cover_low" or cond.get("threshold") != 30:
                continue
            if cond.get("rationale_i18n") != rationale:
                cond["rationale_i18n"] = dict(rationale)
                touched = True
            extra = EXTRA_NOTES.get(oid)
            if extra:
                notes = cond.get("notes_i18n") or {}
                if extra["zh-TW"] not in (notes.get("zh-TW") or ""):
                    cond["notes_i18n"] = {**notes, **extra}
                    touched = True
        if touched:
            write(path, doc)
            changed.append(oid)
    print(json.dumps({"table": len(table), "changed": len(changed),
                      "missing": missing}, ensure_ascii=False))


if __name__ == "__main__":
    main()
