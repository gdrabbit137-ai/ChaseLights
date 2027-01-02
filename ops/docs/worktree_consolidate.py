#!/usr/bin/env python3
"""Finish the worktree consolidation with a size-capped rescue policy.

Lesson from the first two passes: archiving full `git diff` output of
*generated* JSON (evaluations, shards, catalogs) produced 4 GB of patches that
nobody will ever apply. The only thing worth rescuing is human-authored edits.
So:

  always      write `<base>.summary.txt` = diff --stat + name-status + status
  <2 MB       also write the full `<base>.diff`
  untracked   tar only when <200 files and <50 MB total

Branch refs live in the shared .git and survive worktree removal, so commits
are never at risk; only uncommitted edits are.

  python consolidate_worktrees_pass2.py --apply
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tarfile
import time

MAIN = "F:/ChaseLights/worktrees/cl-pipeline-fix"
ARCHIVE = "F:/ChaseLights/archive/patches"
INV = os.path.join(MAIN, "docs", "worktree-inventory.json")
KEEP = {"D:/Dick/Project/ChaseLights", "F:/ChaseLights/worktrees/cl-pipeline-fix"}

DIFF_FULL_MAX = 2 * 1024 * 1024
TAR_MAX_FILES = 200
TAR_MAX_BYTES = 50 * 1024 * 1024


def run(cmd, cwd=None, timeout=180):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def slug(path):
    return path.replace(":", "").replace("/", "__").strip("_")


def rescue(path):
    made = []
    os.makedirs(ARCHIVE, exist_ok=True)
    base = slug(path)

    rc, stat = run(["git", "diff", "--stat", "HEAD"], cwd=path, timeout=120)
    rc2, names = run(["git", "diff", "--name-status", "HEAD"], cwd=path, timeout=120)
    rc3, st = run(["git", "status", "--porcelain"], cwd=path, timeout=120)
    if rc3 != 0:
        raise RuntimeError(st[:160])
    summary = f"# {path}\n## diff --stat\n{stat}\n## name-status\n{names}\n## status\n{st}\n"
    sf = os.path.join(ARCHIVE, f"{base}.summary.txt")
    open(sf, "w", encoding="utf-8", errors="replace").write(summary)
    made.append("summary")

    rc, size = run(["git", "diff", "HEAD"], cwd=path, timeout=180)
    if rc == 0 and size.strip():
        try:
            bytes_len = len(size.encode("utf-8", errors="replace"))
        except Exception:
            bytes_len = DIFF_FULL_MAX + 1
        if bytes_len <= DIFF_FULL_MAX:
            open(os.path.join(ARCHIVE, f"{base}.diff"), "w", encoding="utf-8",
                 errors="replace").write(size)
            made.append(f"diff({bytes_len // 1024}KB)")
        else:
            made.append(f"diff-skipped({bytes_len // (1024 * 1024)}MB)")

    rc, others = run(["git", "ls-files", "--others", "--exclude-standard"], cwd=path, timeout=120)
    untracked = [x for x in others.splitlines() if x.strip()]
    if untracked:
        total = 0
        for rel in untracked[:TAR_MAX_FILES]:
            try:
                total += os.path.getsize(os.path.join(path, rel))
            except Exception:
                pass
        if len(untracked) <= TAR_MAX_FILES and total <= TAR_MAX_BYTES:
            tf = os.path.join(ARCHIVE, f"{base}.untracked.tar")
            try:
                with tarfile.open(tf, "w") as t:
                    for rel in untracked:
                        try:
                            t.add(os.path.join(path, rel), arcname=rel[:180])
                        except Exception:
                            pass
                made.append(f"untracked({len(untracked)})")
            except Exception as e:  # noqa: BLE001
                made.append(f"untracked-skipped({str(e)[:60]})")
        else:
            open(os.path.join(ARCHIVE, f"{base}.untracked.list.txt"), "w",
                 encoding="utf-8").write("\n".join(untracked))
            made.append(f"untracked-list({len(untracked)} files, {total // 1024 // 1024}MB)")
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    inv = json.load(open(INV, encoding="utf-8"))
    rows = inv["worktrees"]
    plan = [r for r in rows if r["path"] not in KEEP]
    print(f"total={len(rows)} candidates={len(plan)} apply={args.apply}", flush=True)

    removed = pruned = kept = failed = 0
    manifest = []
    for i, r in enumerate(plan, 1):
        path = r["path"]
        if not os.path.isdir(path):
            pruned += 1
            continue
        try:
            made = rescue(path)
        except Exception as e:  # noqa: BLE001
            kept += 1
            print(f"[{i}] RESCUE-FAILED keep {path}: {str(e)[:100]}", flush=True)
            manifest.append({"path": path, "removed": False, "note": f"rescue failed: {e}"})
            continue
        if not args.apply:
            print(f"[{i}] would-remove {path} {made}", flush=True)
            continue
        if r.get("locked"):
            run(["git", "worktree", "unlock", path], cwd=MAIN, timeout=60)
        rc, out = run(["git", "worktree", "remove", "--force", path], cwd=MAIN, timeout=600)
        ok = rc == 0
        if ok:
            removed += 1
        else:
            failed += 1
        manifest.append({"path": path, "branch": r.get("branch"), "removed": ok,
                         "rescued": made, "note": "" if ok else out[:160]})
        print(f"[{i}] {'remove OK ' if ok else 'remove FAIL'} {path} {made}", flush=True)

    if args.apply:
        run(["git", "worktree", "prune"], cwd=MAIN, timeout=180)
        path = os.path.join("F:/ChaseLights/archive", "worktree-removal-pass2.json")
        json.dump({"when": time.strftime("%Y-%m-%d %H:%M"), "removed": removed, "pruned": pruned,
                   "kept_on_failure": kept, "failed": failed, "entries": manifest},
                  open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\nremoved={removed} pruned={pruned} kept={kept} failed={failed}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
