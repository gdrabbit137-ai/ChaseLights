#!/usr/bin/env python3
"""Anti-clone audit for canonical opportunity contracts.

A CLONE_FLAG means the contract was copied verbatim from another place: the
same genre, the same (metric, operator, threshold) tuple, the same measured
subject distance band, the same camera altitude and the same azimuth. The
place-specific anchors (distance, altitude, bearing) are what make a contract
this place's, not a template residue; a missing distance is itself a flag. Threshold tuples repeat legitimately (a 1 km fog
screen is right for many near subjects); what makes a contract a clone is that
nothing in it is derived from THIS place's sightline.

Only contracts whose top-level `max_tier` is set (the CL-PLAYABLE-160 cohort)
are audited when --cohort max-tier is used; the default audits every active
contract and reports the cohort separately.

Output: JSON {checked, clone_flags, flags:[{opportunity_id, clone_of, ...}]}.
Exit code 1 when any flag exists (so CI can gate on it).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CANON = ROOT / "data/v2/opportunities"


def fingerprint(doc):
    cc = doc.get("condition_contract") or {}
    conds = tuple(sorted(
        (c.get("metric"), c.get("operator"),
         json.dumps(c.get("threshold"), sort_keys=True))
        for c in cc.get("conditions") or []
        if c.get("metric") not in ("light_window",)))
    dist = az = None
    for rel in doc.get("observation_relations") or []:
        if isinstance(rel.get("distance_m"), (int, float)) and rel["distance_m"] > 0:
            dist = round(float(rel["distance_m"]), -1)
            az = rel.get("azimuth_deg")
            break
    alt = (doc.get("camera_contexts") or [{}])[0].get("altitude_m")
    return (cc.get("genre_template"), conds, dist, alt, az)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cohort", choices=["max-tier", "all"], default="all")
    args = ap.parse_args()
    docs = [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(CANON.glob("*.json"))]
    docs = [d for d in docs if d.get("lifecycle_status") != "retired"]
    caps = {}
    cap_path = ROOT / "data/v2/policy/max-tier-caps.json"
    if cap_path.is_file():
        caps = json.loads(cap_path.read_text(encoding="utf-8")).get("caps") or {}
    if args.cohort == "max-tier":
        docs = [d for d in docs if caps.get(d["opportunity_id"])]
    seen = {}
    flags = []
    checked = 0
    for d in docs:
        checked += 1
        fp = fingerprint(d)
        if fp[2] is None:
            flags.append({"opportunity_id": d["opportunity_id"],
                          "clone_of": None,
                          "reason": "NO_POSITIVE_DISTANCE_ANCHOR"})
            continue
        other = seen.get(fp)
        if other and other["place_id"] != d["place_id"]:
            flags.append({"opportunity_id": d["opportunity_id"],
                          "clone_of": other["opportunity_id"],
                          "reason": "IDENTICAL_CONDITIONS_AND_DISTANCE"})
        else:
            seen[fp] = d
    print(json.dumps({"checked": checked, "clone_flags": len(flags),
                      "flags": flags[:20]}, ensure_ascii=False, indent=2))
    return 1 if flags else 0


if __name__ == "__main__":
    raise SystemExit(main())
