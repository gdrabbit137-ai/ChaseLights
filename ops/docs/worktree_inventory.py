#!/usr/bin/env python3
"""Survey every registered ChaseLights worktree: size, dirt, divergence.

Read-only. Writes docs/worktree-inventory.json + a markdown summary so the
"files scattered over C/D/F" question can be answered with numbers instead of
memory. Removal is a separate, explicit step.
"""
import json
import os
import subprocess
import sys
import time

MAIN = "F:/ChaseLights/worktrees/cl-pipeline-fix"
OUT = os.path.join(MAIN, "docs", "worktree-inventory.json")
MD = os.path.join(MAIN, "docs", "worktree-inventory.md")


def run(cmd, cwd=None, timeout=60):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def du_mb(path, timeout=45):
    if not os.path.isdir(path):
        return None
    rc, out = run(["du", "-sm", path], timeout=timeout)
    if rc != 0 or not out.strip():
        return None
    try:
        return int(out.split()[0])
    except Exception:
        return None


def main():
    rc, out = run(["git", "worktree", "list", "--porcelain"], cwd=MAIN)
    paths, locked = [], set()
    cur = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            cur = line[len("worktree "):].strip()
            paths.append(cur)
        elif line.startswith("locked") and cur:
            locked.add(cur)

    rc, main_head = run(["git", "rev-parse", "origin/main"], cwd=MAIN)
    main_head = main_head.strip()

    rows = []
    for i, p in enumerate(paths, 1):
        exists = os.path.isdir(p)
        row = {"path": p, "exists": exists, "locked": p in locked}
        if not exists:
            rows.append(row)
            print(f"[{i}/{len(paths)}] MISSING {p}", flush=True)
            continue
        rc, br = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=p, timeout=30)
        row["branch"] = br.strip() if rc == 0 else "?"
        rc, dirty = run(["git", "status", "--porcelain"], cwd=p, timeout=60)
        files = [l for l in dirty.splitlines() if l.strip()]
        row["dirty_files"] = len(files)
        row["dirty_sample"] = files[:5]
        ahead = behind = None
        if row["branch"] not in ("?", "HEAD"):
            rc, a = run(["git", "rev-list", "--count", f"origin/main..HEAD"], cwd=p, timeout=60)
            ahead = int(a.strip()) if rc == 0 and a.strip().isdigit() else None
            rc, b = run(["git", "rev-list", "--count", f"HEAD..origin/main"], cwd=p, timeout=60)
            behind = int(b.strip()) if rc == 0 and b.strip().isdigit() else None
        row["ahead"], row["behind"] = ahead, behind
        rc, last = run(["git", "log", "-1", "--format=%cs %h %s"], cwd=p, timeout=30)
        row["last_commit"] = last.strip()[:110]
        rc, ts = run(["git", "log", "-1", "--format=%ct"], cwd=p, timeout=30)
        row["last_ts"] = int(ts.strip()) if rc == 0 and ts.strip().isdigit() else 0
        row["mb"] = du_mb(p)
        row["drive"] = p[:2].upper()
        rows.append(row)
        print(f"[{i}/{len(paths)}] {p} dirty={row['dirty_files']} ahead={ahead} behind={behind} {row['mb']}MB", flush=True)

    # 分類
    def bucket(r):
        if not r["exists"]:
            return "missing"
        if r["dirty_files"]:
            return "dirty-需要救援"
        if r.get("ahead"):
            return "ahead-未合併"
        if r.get("ahead") == 0:
            return "clean-可移除"
        return "detached-需確認"

    for r in rows:
        r["bucket"] = bucket(r)
    hist = {}
    for r in rows:
        hist[r["bucket"]] = hist.get(r["bucket"], 0) + 1
    total_mb = sum(r.get("mb") or 0 for r in rows)

    json.dump({"generated": time.strftime("%Y-%m-%d %H:%M"), "main_head": main_head,
               "worktrees": rows, "buckets": hist, "total_mb": total_mb},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    lines = ["# Worktree 盤點（自動產生）", "",
             f"產生：{time.strftime('%Y-%m-%d %H:%M')}　基準：`origin/main` {main_head[:9]}　"
             f"總計 **{len(rows)}** 個 worktree、約 **{total_mb/1024:.1f} GB**", "",
             "| 分類 | 數量 |", "|---|---|"]
    for k, v in sorted(hist.items(), key=lambda x: -x[1]):
        lines.append(f"| {k} | {v} |")
    lines.append("")
    for b in ["dirty-需要救援", "ahead-未合併", "detached-需確認", "clean-可移除", "missing"]:
        group = [r for r in rows if r["bucket"] == b]
        if not group:
            continue
        lines.append(f"## {b}（{len(group)}）")
        lines.append("")
        lines.append("| 路徑 | 分支 | dirty | ahead | MB | 最後 commit |")
        lines.append("|---|---|---|---|---|---|")
        for r in sorted(group, key=lambda x: -(x.get("last_ts") or 0)):
            lines.append(f"| `{r['path']}` | `{r.get('branch','?')}` | {r.get('dirty_files','')} | "
                         f"{r.get('ahead','')} | {r.get('mb','')} | {r.get('last_commit','')[:60]} |")
        lines.append("")
    open(MD, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\nBUCKETS:", hist, "TOTAL_MB:", total_mb)


if __name__ == "__main__":
    sys.exit(main())
