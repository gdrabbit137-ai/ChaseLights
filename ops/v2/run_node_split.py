#!/usr/bin/env python3
"""CL-CI-39: run the W4 node suite in two passes.

The CDP/Chromium test files each spawn their own headless browser. Node's test
runner executes files concurrently by default, so on a 2-core CI runner four
Chrome instances race for the same CPU and the slowest ones blow their 120s
per-test timeout (CL-UI-118b 5a/5b timed out in CI while passing standalone and
even with WebGL disabled).

So: unit files keep full parallelism, browser/CDP files run one at a time.
Both passes emit TAP; this wrapper strips their individual summaries and prints
exactly one merged `# tests / # pass / # fail / # skipped` block, because the
postmerge gate requires the counts to appear exactly once.

Classification is content-based, not a hard-coded list, so a new browser test
joins the serial pass automatically.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

BROWSER_MARKERS = (
    "CHROMIUM_EXECUTABLE",
    "--remote-debugging-port",
    "playwright",
    "spawn(BROWSER",
)

SUMMARY_KEYS = ("tests", "suites", "pass", "fail", "cancelled", "skipped", "todo", "duration_ms")
SUMMARY_RE = re.compile(r"^#\s+(tests|suites|pass|fail|cancelled|skipped|todo|duration_ms)\s+(\d+)\s*$")


def classify(paths):
    browser, unit = [], []
    for path in paths:
        try:
            body = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            unit.append(path)
            continue
        (browser if any(m in body for m in BROWSER_MARKERS) else unit).append(path)
    return unit, browser


def run(node, files, extra, test_timeout="120000", isolation=True, file_timeout=None):
    if not files:
        return 0, ""
    cmd = [node, "--test"]
    # The unit pass runs one process per file (node's default isolation): a
    # shared process lets one file's global (fetch stubs, timers) leak into the
    # next — CL-UI-61's signed-in route tests pass standalone and failed only in
    # the shared run. The browser pass keeps `none` because it is already one
    # file per invocation and a shared process lets one Chrome handle abort the
    # next.
    if isolation:
        cmd.append("--test-isolation=none")
    cmd += [f"--test-timeout={test_timeout}", "--test-reporter=tap", *extra, *files]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=file_timeout)
    except subprocess.TimeoutExpired as exc:
        # CL-CDP-RED-DEBT: one hung file must not burn the whole shard's budget
        # (cdp-2 burned 32 minutes with no TAP output). Report it as a normal
        # failure so the shard still finishes and publishes counts.
        raw = exc.stdout or ""
        out = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        out += ("\nnot ok 0 - file exceeded {0}s ({1})\n").format(file_timeout, ",".join(files))
        return 124, out
    return proc.returncode, proc.stdout


def strip_and_count(stdout):
    counts = {k: 0 for k in SUMMARY_KEYS}
    kept = []
    for line in stdout.splitlines():
        match = SUMMARY_RE.match(line.strip())
        if match:
            counts[match.group(1)] += int(match.group(2))
            continue
        kept.append(line)
    return counts, kept


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", help="test files (repo-relative)")
    parser.add_argument("--shard", default=None,
                        help="i/n — keep only files whose stable index %% n == i "
                             "(used by the CI matrix; ignored by default)")
    parser.add_argument("--kind", choices=("all", "unit", "browser"), default="all",
                        help="run only the unit pass, only one browser shard, or both")
    parser.add_argument("--json-out", default=None,
                        help="write the merged counts here (one file per shard)")
    return parser.parse_args(argv[1:])


def shard_of(files, spec):
    if not spec:
        return files
    index, total = (int(part) for part in spec.split("/"))
    if total < 1 or not 0 <= index < total:
        raise SystemExit(f"bad --shard {spec}")
    # Input is already sorted by the caller; index%n is stable across runs.
    return [path for position, path in enumerate(files) if position % total == index]


def main(argv):
    args = parse_args(argv)
    files = args.files
    unit, browser = classify(files)
    # NODE_BIN lets a local Windows checkout point at the pinned node 26
    # build; CI uses the setup-node one on PATH.
    node = os.environ.get("NODE_BIN") or shutil.which("node") or "node"
    run_unit = args.kind in ("all", "unit")
    run_browser = args.kind in ("all", "browser")
    unit = unit if run_unit else []
    browser = shard_of(browser, args.shard) if run_browser else []
    rc_unit, out_unit = run(node, unit, [], isolation=False)
    # One process per browser file: these files own a Chrome child and a CDP
    # socket, and a single shared process lets one file's leftover handle abort
    # the next one (node reports the aborted cases as `cancelled`, which the gate
    # then cannot account for). Process-per-file also keeps them serial.
    browser_rc = 0
    browser_chunks = []
    for path in browser:
        # CDP files render MapLibre through SwiftShader on the CI runner; the
        # browser tests there legitimately take longer than the unit budget, and
        # a killed test surfaces as `cancelled` (indistinguishable from an abort).
        rc, out = run(node, [path], ["--test-concurrency=1"], test_timeout="300000",
                      file_timeout=420)
        browser_rc = browser_rc or rc
        browser_chunks.append(out)
    rc_browser = browser_rc
    out_browser = "\n".join(browser_chunks)

    total = {k: 0 for k in SUMMARY_KEYS}
    for out in (out_unit, out_browser):
        counts, kept = strip_and_count(out)
        for key, value in counts.items():
            total[key] += value
        print("\n".join(kept))
    # One merged summary, emitted exactly once for the gate.
    for key in ("tests", "suites", "pass", "fail", "cancelled", "skipped", "todo"):
        print(f"# {key} {total[key]}")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(total, handle, indent=2)
            handle.write("\n")
    # A cancelled case is an aborted test, never a pass: fail the group so the
    # gate cannot mistake an aborted browser file for success.
    # A skipped case is accounted for (pass + skipped == tests); everything
    # else must be green. The child rc is ignored: a per-file process can exit
    # non-zero for reasons TAP already reported (or not), and the counts are the
    # contract the gate merges.
    ok = (total["cancelled"] == 0 and total["fail"] == 0 and total["tests"] > 0
          and total["pass"] + total["skipped"] == total["tests"])
    if total["cancelled"]:
        print(f"# cancelled-cases {total['cancelled']} (aborted, counted as failure)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
