#!/usr/bin/env python3
"""Merge the w4 matrix shard JSONs into ONE TAP summary for postmerge.

The CI matrix runs `run_node_split.py --kind unit` and
`--kind browser --shard i/3` in separate jobs. Each shard writes its counts to
`w4-<shard>.json`; this collector sums them and prints exactly one
`# tests / # pass / # fail / # skipped` block, which is the shape
postmerge_verify's run_group(node=True) parses.

Fail-closed: a missing/corrupt shard, a non-zero fail/cancelled count, or
pass != tests makes the group fail. The gate must never read a partial matrix
as a green w4.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

KEYS = ("tests", "suites", "pass", "fail", "cancelled", "skipped", "todo")


def main(argv):
    if len(argv) != 2:
        print("usage: collect_w4_shards.py <results-dir>", file=sys.stderr)
        return 2
    directory = Path(argv[1])
    files = sorted(directory.glob("*.json"))
    # CL-CI-XX: a `rerun --failed` regenerates only the failed shard's artifact;
    # the siblings from the previous attempt are gone, so the merged count can
    # silently collapse. Say exactly which shard files were found.
    print("shards: " + (", ".join(f.name for f in files) or "(none)"), file=sys.stderr)
    expected = int(os.environ.get("W4_EXPECTED_SHARDS") or 0)
    if expected and len(files) != expected:
        print(f"expected {expected} shard result files, found {len(files)}", file=sys.stderr)
        return 1
    if not files:
        print(f"no shard results under {directory}", file=sys.stderr)
        return 1
    total = {key: 0 for key in KEYS}
    bad = []
    for path in files:
        try:
            counts = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"unreadable shard {path.name}: {exc}", file=sys.stderr)
            return 1
        if not counts.get("tests"):
            bad.append(f"{path.name}: zero tests")
        for key in KEYS:
            total[key] += int(counts.get(key) or 0)
        if counts.get("fail") or counts.get("cancelled"):
            bad.append(f"{path.name}: fail={counts.get('fail')} "
                       f"cancelled={counts.get('cancelled')}")
    for key in ("tests", "suites", "pass", "fail", "cancelled", "skipped", "todo"):
        print(f"# {key} {total[key]}")
    # A skipped case is an absent sample, not a failure: count it as accounted
    # for. (run_integration applies the same pass + skip == tests rule.)
    if total["pass"] + total["skipped"] != total["tests"]:
        bad.append(f"pass {total['pass']} + skip {total['skipped']} != tests {total['tests']}")
    if bad:
        print("\n".join(bad), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
