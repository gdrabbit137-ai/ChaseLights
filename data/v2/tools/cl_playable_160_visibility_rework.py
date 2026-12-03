#!/usr/bin/env python3
"""CL-PLAYABLE-160 visibility-gate rework (owner ruling 2026-12-03).

Blocker it fixes: the first publish gated visibility at ``min(subject distance,
24 km)`` — the Open-Meteo grid ceiling — so 12 contracts asked for 24 km on
subjects 30-80 km out (copy claimed 24 km "holds the outline") and ~60 more sat
below any margin at all.  Contracts must never be bent to fit a data ceiling.

Rule now enforced for every one of the 160 cohort contracts:

    visibility_gate_km = max(1, ceil(1.25 * subject_distance_km))

i.e. the gate is always at least the real camera-to-subject distance of that
contract's own ``observation_relations[0].distance_m``, with a stated 1.25x
margin.  The evaluator reads an unclamped best_match visibility series, so a
30-80 km gate is reachable; a gate is never capped to a data-field limit.

Rewritten per contract:
  * condition_contract.conditions[visibility].threshold + rationale_i18n (3 langs)
  * condition_contract.conditions_v2.required[visibility].value
  * description_i18n (3 langs) — no 24 km outline claim
  * evidence_claims[0].scope_note — the ``min(..., 24 km ...)`` derivation line

Idempotent: a contract already carrying the rule is left byte-identical.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CANON = ROOT / "data/v2/opportunities"
CAPS = ROOT / "data/v2/policy/max-tier-caps.json"
MARGIN = 1.25


def read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def encoded(v) -> bytes:
    return (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode()


def gate_km(distance_m: float) -> float:
    """Gate = ceil(1.25 * distance), never below 1 km (fog screen floor)."""
    return float(max(1, math.ceil(MARGIN * (distance_m / 1000.0) - 1e-9)))


def fmt(x: float) -> str:
    return f"{x:g}"


def air_class(text: str) -> str:
    m = re.search(r"air-quality-rules class ([A-Z0-9]+)", text)
    return m.group(1) if m else "A"


def rationale(threshold: float, d_km: float, cls: str) -> dict:
    g, raw = fmt(threshold), fmt(MARGIN * d_km)
    exact = raw == g
    zh_margin = (f"門檻取 1.25× 距離 = {g} km 為安全邊際" if exact
                 else f"門檻取 1.25× 距離（{raw} km 進位至 {g} km）為安全邊際")
    en_margin = (f"the gate is 1.25x that distance = {g} km, so the outline survives"
                 if exact else
                 f"the gate is 1.25x that distance ({raw} km) rounded up to {g} km, so the outline survives")
    ja_margin = (f"門檻は距離の1.25倍 = {g} km を安全マージンとして確保し"
                 if exact else
                 f"門檻は距離の1.25倍（{raw} km、切り上げ {g} km）を安全マージンとして確保し")
    if d_km < 1:
        return {
            "zh-TW": (f"能見度 ≥{g} km：主體僅 {fmt(d_km)} km，1.25× 距離為 {raw} km，"
                      f"取 {g} km 作濃霧篩；氣膠不改變近景對比，故不設 AOD 門檻。"),
            "en": (f"Visibility >= {g} km: the subject sits {fmt(d_km)} km away; 1.25x that "
                   f"distance is {raw} km, rounded up to {g} km as the fog screen. Aerosol "
                   f"does not change near-field contrast, so no AOD term is set."),
            "ja": (f"視程 ≥{g} km：主体は{fmt(d_km)} km。距離の1.25倍は{raw} km、"
                   f"切り上げて{g} kmを濃霧スクリーンとする。エアロゾルは近景コントラストを"
                   f"変えないためAOD項は設けない。"),
        }
    return {
        "zh-TW": (f"能見度 ≥{g} km：主體實測 {fmt(d_km)} km，{zh_margin}——低於此值主體輪廓即不可靠，"
                  f"不以資料欄位上限壓低。AOD 另以 air-quality-rules class {cls} 把關。"),
        "en": (f"Visibility >= {g} km: the surveyed subject distance is {fmt(d_km)} km; {en_margin}"
               f" — it is not lowered to a data-field ceiling. AOD is judged by the injected "
               f"air-quality class {cls} gate."),
        "ja": (f"視程 ≥{g} km：主体までの実測距離{fmt(d_km)} km。{ja_margin}、データ欄の上限に"
               f"合わせて下げない。AODはair-quality-rules class {cls}の注入ゲートで判定。"),
    }


DESC = {
    "zh-TW": (re.compile(r"以能見度\s*≥?\s*[\d.]+\s*km（[^）]*）"),
              "以能見度 ≥{g} km（主體實測 {d} km；安全邊際取 1.25× 距離）"),
    "en": (re.compile(r"visibility\s*≥?\s*[\d.]+\s*km\s*\([^)]*\)"),
           "visibility ≥{g} km (subject actual measurement {d} km; 1.25× distance margin)"),
    "ja": (re.compile(r"視程\s*≥?\s*[\d.]+\s*km\s*\([^)]*\)"),
           "視程 ≥{g} km (被写体の実測距離 {d} km、距離の1.25倍の安全マージン)"),
}

SCOPE = re.compile(r"能見度門檻取 min\(主體距離, 24 km Open-Meteo 格點上限\) = [\d.]+")


def rework(doc: dict) -> tuple[dict, dict]:
    rel = doc["observation_relations"][0]
    d_km = rel["distance_m"] / 1000.0
    threshold = gate_km(rel["distance_m"])
    cc = doc["condition_contract"]
    vis = next(c for c in cc["conditions"] if c["metric"] == "visibility")
    old = vis["threshold"]
    cls = air_class(vis["rationale_i18n"]["zh-TW"])
    vis["threshold"] = threshold
    vis["rationale_i18n"] = rationale(threshold, d_km, cls)
    for req in (cc.get("conditions_v2") or {}).get("required", []):
        if req.get("metric") == "visibility":
            req["value"] = threshold
    unmatched = []
    for lang, (pat, tpl) in DESC.items():
        txt = doc["description_i18n"][lang]
        new, n = pat.subn(tpl.format(g=fmt(threshold), d=fmt(d_km)), txt)
        if n != 1:
            unmatched.append(lang)
        doc["description_i18n"][lang] = new
    for claim in doc.get("evidence_claims", []):
        note = claim.get("scope_note") or ""
        if "能見度門檻取 min(" in note:
            claim["scope_note"], n = SCOPE.subn(
                f"能見度門檻重寫：≥1.25× 主體視線 {fmt(d_km)} km = {fmt(threshold)} km"
                f"（距離乘 1.25 的實際安全邊際，不以資料欄位上限壓低）", note)
            if n != 1:
                unmatched.append("scope_note")
    return doc, {"opportunity_id": doc["opportunity_id"], "distance_km": d_km,
                 "old": old, "new": threshold, "unmatched": unmatched}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    cohort = sorted(read(CAPS)["caps"])
    changed, moved, problems = [], [], []
    for oid in cohort:
        p = CANON / f"{oid}.json"
        raw = p.read_bytes()
        doc, info = rework(read(p))
        out = encoded(doc)
        if out != raw:
            changed.append(info)
        if info["new"] != info["old"]:
            moved.append(info)
        if "min(" in doc["evidence_claims"][0]["scope_note"] or "24 km" in json.dumps(
                doc["description_i18n"], ensure_ascii=False):
            problems.append(oid)
        if info["new"] < info["distance_km"]:
            problems.append(f"{oid}: gate<distance")
        for lang in info["unmatched"]:
            problems.append(f"{oid}: unmatched {lang}")
        if args.write and out != raw:
            p.write_bytes(out)
    summary = {
        "cohort": len(cohort), "rewritten": len(changed), "gate_moved": len(moved),
        "problems": problems,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if moved:
        import collections
        dist = collections.Counter(f"{m['new']:g}" for m in moved)
        print("moved gate distribution:", dict(sorted(dist.items(), key=lambda kv: float(kv[0]))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
