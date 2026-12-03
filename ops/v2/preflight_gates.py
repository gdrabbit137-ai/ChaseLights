"""CL-COORD-01 §D — CI pre-flight: conflict markers and unparseable JSON.

Why this exists: the eval workflow never ran `research_index validate`, so a
generated bundle that still carried `<<<<<<<` markers went to main and CI stayed
green (28 conflicts, only 18 resolved — 10 conflicted artifacts were `git add
-A`'d). By the time the markers are read into the evaluator the damage is
already published; this gate runs FIRST, before any fetch or evaluation.

Two checks, one entrypoint, so local and CI cannot diverge:

  (a) conflict markers — `^<<<<<<<`, `^>>>>>>>` and `^=======$` in every tracked
      *.json / *.js / *.mjs / *.py / *.md. A `=======` line only counts when the
      same file also carries `<<<<<<<` or `>>>>>>>` (a Markdown setext heading
      underline is a bare `=======`, and a gate that cries wolf on prose would
      be disabled within a week). `--strict` makes bare `=======` fatal too.
  (b) JSON parse — every apps/web-v2/*.json and data/v2/indexes/research/*.json
      must parse; JSONDecodeError names the file, line and column.

Every failure NAMES its file and line. Exit 1 if anything fails.

    python ops/v2/preflight_gates.py            # what CI runs
    python ops/v2/preflight_gates.py --strict   # also flag bare '======='

Not in scope here: `research_index.py validate` (20 stale canonical pins keep it
red on main; that needs its own decision, and a permanently red step is
decoration — see the ticket §D note).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCAN_SUFFIXES = (".json", ".js", ".mjs", ".py", ".md")
JSON_DIRS = ("apps/web-v2", "data/v2/indexes/research")

OPEN_MARKERS = ("<<<<<<<", ">>>>>>>")
SEPARATOR = "======="


def tracked_files(root: Path = ROOT, patterns=SCAN_SUFFIXES) -> list[Path]:
    """Tracked files only: an untracked scratch file is not published."""
    pathspecs = [f"*{suffix}" for suffix in patterns]
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--", *pathspecs],
            cwd=str(root), capture_output=True, check=True,
        ).stdout
        names = [p for p in out.decode("utf-8", "replace").split("\0") if p]
        if names:
            return [root / name for name in names]
    except (OSError, subprocess.CalledProcessError):
        pass
    # no git (a downloaded tarball): walk, skipping the usual noise
    skip = {".git", "node_modules", "__pycache__", ".venv", "weather_details"}
    found = []
    for path in root.rglob("*"):
        if any(part in skip for part in path.parts) or path.suffix not in patterns:
            continue
        if path.is_file():
            found.append(path)
    return found


def scan_conflict_markers(paths, strict: bool = False):
    """Return (hits, skipped): (path, line_no, marker) and files not on disk.

    A tracked file that is absent is not a conflict — it is a sparse checkout.
    CI checks out everything; a local sparse worktree legitimately lacks paths.
    Skipping is reported, never silent.
    """
    hits = []
    skipped = []
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            skipped.append(path)
            continue
        except OSError as exc:  # unreadable tracked file is a real problem
            hits.append((path, 0, f"UNREADABLE: {exc}"))
            continue
        opens = []
        seps = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            if line.startswith(OPEN_MARKERS):  # both `<<<<<<<` and `>>>>>>>`
                opens.append((lineno, line[:7]))
            elif line.rstrip() == SEPARATOR:
                seps.append(lineno)
        for lineno, marker in opens:
            hits.append((path, lineno, marker))
        if strict or opens:
            for lineno in seps:
                hits.append((path, lineno, SEPARATOR))
    return hits, skipped


def scan_json(dirs=JSON_DIRS, root: Path = ROOT):
    """Yield (path, line, column, message) for every unparseable JSON file."""
    failures = []
    for rel in dirs:
        directory = root / rel
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                failures.append((path, exc.lineno, exc.colno, exc.msg))
            except OSError as exc:
                failures.append((path, 0, 0, f"UNREADABLE: {exc}"))
    return failures


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true",
                        help="treat a bare '=======' line as a conflict marker")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()

    paths = tracked_files(root)
    markers, skipped = scan_conflict_markers(paths, strict=args.strict)
    json_failures = scan_json(root=root)

    for path in skipped:
        print(f"NOTE not-on-disk file={path.relative_to(root)} (sparse checkout; "
              f"CI checks out everything)")
    for path, lineno, marker in markers:
        print(f"CONFLICT_MARKER file={path.relative_to(root)} line={lineno} "
              f"marker={marker}")
    for path, lineno, colno, message in json_failures:
        print(f"JSON_PARSE_ERROR file={path.relative_to(root)} line={lineno} "
              f"column={colno} error={message}")

    if markers or json_failures:
        if markers:
            files = sorted({str(p.relative_to(root)) for p, *_ in markers})
            print(f"\nFAIL: conflict markers in {len(files)} file(s): {', '.join(files)}")
        if json_failures:
            files = sorted({str(p.relative_to(root)) for p, *_ in json_failures})
            print(f"FAIL: unparseable JSON in {len(files)} file(s): {', '.join(files)}")
        return 1

    json_total = sum(1 for rel in JSON_DIRS
                     for _ in (root / rel).glob("*.json") if (root / rel).is_dir())
    print(f"PASS: {len(paths)} tracked source files carry no conflict markers; "
          f"{json_total} generated JSON files parse.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
