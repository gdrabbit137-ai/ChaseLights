#!/usr/bin/env python3
"""Generate docs/ARCHITECTURE-GENERATED.md and docs/DOC-INDEX.md.

Why this exists: the project accumulated 300+ markdown files in the repo root,
every session wrote a new one, and nobody could tell which described the code
as it currently is. The narrative map lives in docs/ARCHITECTURE.md and is
hand-written; everything that can be counted is generated here so it cannot
drift.

Run:  python ops/docs/build_project_map.py
CI:   not wired yet (deliberately: run it whenever contracts or gates change)
"""
from __future__ import annotations

import collections
import datetime
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOCS = os.path.join(REPO, "docs")

# Artifact -> producer. Hand-maintained because ownership is a decision, not a
# grep. Keep this in sync with the pipeline map in docs/ARCHITECTURE.md.
ARTIFACTS = [
    ("tw_weather.json / jp_weather.json / us_weather.json", "analyze_weather.py (via fetch_data.py)", "index.html + assets/app.js (legacy shell)"),
    ("weather_details/<region>/<place>.json", "analyze_weather.py", "assets/app.js, ops/pages/r2_sync.py -> R2"),
    ("app/v1/*.json (index, now-latest, evaluations-latest, subject-cards)", "ops/app/build_app_v1_data.py", "iOS app, data.chaselights.app"),
    ("apps/web-v2/evaluations-latest.json + evaluations-details/", "packages/core-v2/tools/evaluate_batch.py", "apps/web-v2 UI, app/v1 builder"),
    ("apps/web-v2/now-latest.json", "data/v2/tools/build_now_sidecar.py", "web-v2 UI, site sidecar"),
    ("apps/web-v2/catalog.places.json", "data/v2/tools/build_catalog_places.py", "web-v2 UI"),
    ("dist/ (Pages build)", "ops/pages/build_dist.sh", "Cloudflare Pages: chaselights.app"),
    ("R2 objects (data.chaselights.app)", "ops/pages/r2_sync.py", "iOS, web, external consumers"),
    ("weathergrid/png/**", "OUTSIDE this repo (see ARCHITECTURE.md debt list)", "web-v2 map layer"),
    ("fog_probability_*.json", "packages/core-v2/tools/fog_probability.py (flag off)", "analysis only"),
]


def load_contracts() -> list[dict]:
    d = os.path.join(REPO, "data", "v2", "opportunities")
    out = []
    if not os.path.isdir(d):
        return out
    for f in sorted(os.listdir(d)):
        if not f.endswith(".json"):
            continue
        try:
            out.append(json.load(open(os.path.join(d, f), encoding="utf-8")))
        except Exception:
            continue
    return out


def contract_stats(contracts: list[dict]):
    genres = collections.Counter()
    metric = collections.Counter()
    metric_role = collections.Counter()
    thresholds = collections.defaultdict(set)
    for c in contracts:
        cc = c.get("condition_contract") or {}
        genres[cc.get("genre_template")] += 1
        for cond in cc.get("conditions") or []:
            m = cond.get("metric")
            metric[m] += 1
            metric_role[(m, cond.get("role"))] += 1
            v = cond.get("threshold", cond.get("value"))
            if v is not None:
                thresholds[m].add(str(v))
    return genres, metric, metric_role, thresholds


def gate_index() -> list[tuple[str, str]]:
    """Every EVALGATE-* id that appears in the V2 engine, with file:line."""
    path = os.path.join(REPO, "packages", "core-v2", "tools", "evaluate_batch.py")
    found = {}
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for i, line in enumerate(fh, 1):
            for gid in re.findall(r"EVALGATE-[a-z0-9{}\-\_]+", line):
                found.setdefault(gid, i)
    return sorted(found.items())


def legacy_themes() -> list[str]:
    path = os.path.join(REPO, "fetch_data.py")
    if not os.path.exists(path):
        return []
    txt = open(path, encoding="utf-8", errors="ignore").read()
    m = re.search(r"THEME_REQUIRED_WEATHER_INPUTS\s*=\s*\{(.+?)\n\}", txt, re.S)
    if not m:
        return []
    return sorted(set(re.findall(r'"([a-z_0-9]+)"\s*:', m.group(1))))


def write_generated(contracts, genres, metric, metric_role, thresholds, gates, themes):
    lines = []
    a = lines.append
    a("# 架構索引（自動產生，勿手改）")
    a("")
    a(f"產生時間：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}　")
    a("產生指令：`python ops/docs/build_project_map.py`　")
    a("敘述性的架構說明在 [`ARCHITECTURE.md`](ARCHITECTURE.md)。")
    a("")
    a("## 1. 產物 ↔ 生產者 ↔ 消費者")
    a("")
    a("| 產物 | 生產者 | 消費者 |")
    a("|---|---|---|")
    for art, prod, cons in ARTIFACTS:
        a(f"| `{art}` | `{prod}` | {cons} |")
    a("")
    a("## 2. 題材（genre_template）分佈")
    a("")
    a(f"契約總數 **{len(contracts)}**，題材 **{len(genres)}** 種。")
    a("")
    a("| 題材 | 契約數 |")
    a("|---|---|")
    for g, n in genres.most_common():
        a(f"| `{g}` | {n} |")
    a("")
    a("## 3. 條件（condition metric）清單")
    a("")
    a(f"共 **{len(metric)}** 種。`REQUIRED` = 不通過即該小時不宜；`QUALITY` = 只加減分。")
    a("")
    a("| 條件 | 契約數 | REQUIRED | QUALITY | 出現過的門檻 |")
    a("|---|---|---|---|---|")
    for m, n in metric.most_common():
        req = metric_role.get((m, "REQUIRED"), 0)
        qua = metric_role.get((m, "QUALITY"), 0)
        try:
            th = ", ".join(sorted(thresholds[m], key=lambda x: float(re.sub(r"[^0-9.\-]", "", x) or 0))[:6]) or "—"
        except Exception:
            th = ", ".join(sorted(thresholds[m])[:6]) or "—"
        a(f"| `{m}` | {n} | {req} | {qua} | {th} |")
    a("")
    a("## 4. 全域 gate（V2 引擎內建，套用到所有契約）")
    a("")
    a("| gate id | 定義位置 |")
    a("|---|---|")
    for gid, line in gates:
        a(f"| `{gid}` | `packages/core-v2/tools/evaluate_batch.py:{line}` |")
    a("")
    a("## 5. Legacy 題材（線上真實判定的主題鍵）")
    a("")
    a("、".join(f"`{t}`" for t in themes) if themes else "（解析失敗）")
    a("")
    a("門檻常數與 `_build_factors()`／`evaluate_tag_condition()` 都在 `fetch_data.py`。")
    a("")
    open(os.path.join(DOCS, "ARCHITECTURE-GENERATED.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return len(lines)


def write_doc_index():
    rows = []
    for base, dirs, files in os.walk(REPO):
        dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "__pycache__", ".pytest_cache", "dist", "cache"}]
        for f in files:
            if not f.endswith(".md"):
                continue
            p = os.path.join(base, f)
            rel = os.path.relpath(p, REPO).replace("\\", "/")
            try:
                head = open(p, encoding="utf-8", errors="ignore").read(4000)
            except Exception:
                head = ""
            m = re.search(r"^#\s+(.+)$", head, re.M)
            rows.append({
                "path": rel,
                "title": (m.group(1).strip() if m else "")[:80],
                "mtime": os.path.getmtime(p),
                "kb": os.path.getsize(p) // 1024,
            })
    rows.sort(key=lambda r: -r["mtime"])

    def bucket(rel: str, title: str) -> str:
        if rel.startswith("docs/ARCHITECTURE"):
            return "架構（入口）"
        if rel.startswith("specs/") or rel in {"AGENTS.md", "RESEARCH_EVIDENCE_SPEC_R4_2.md", "NAVIGATION_SPEC_R4_2.md"}:
            return "規範（source of truth）"
        if rel.startswith("docs/backlog/"):
            return "待辦／診斷"
        if rel.startswith("docs/genre-specs/"):
            return "題材規格"
        if "/" not in rel:
            return "根目錄報告（凍結歷史）"
        if rel.startswith("data/"):
            return "資料層文件"
        if rel.startswith("apps/"):
            return "前端文件"
        if rel.startswith("packages/"):
            return "引擎文件"
        if re.match(r"^B\d{3}_", rel) or re.match(r"^CL-", rel):
            return "工單證據（歷史）"
        if rel.startswith(("ops/", "workers/")):
            return "部署／維運記錄"
        return "其他"

    rows = [{**r, "bucket": bucket(r["path"], r["title"])} for r in rows]
    counts = collections.Counter(r["bucket"] for r in rows)

    lines = ["# 文件索引（自動產生，勿手改）", "",
             f"產生時間：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}　｜　指令：`python ops/docs/build_project_map.py`", "",
             "## 規則", "",
             "1. **架構只認 `docs/ARCHITECTURE.md`**（手寫）與 `docs/ARCHITECTURE-GENERATED.md`（本腳本產生）。",
             "2. 新的分析／報告一律放 `docs/`（分析）或 `docs/backlog/`（待辦診斷），**不要新增根目錄 `.md`**；根目錄既有檔案視為凍結的歷史證據。",
             "3. 任何文件被新文件取代時，在舊檔第一行加 `> SUPERSEDED by <path> (YYYY-MM-DD)`，不要刪除。",
             "4. 這份索引由腳本重新產生，不要手動編輯。", "",
             "## 統計", ""]
    for b, n in counts.most_common():
        lines.append(f"- {b}：{n}")
    lines.append(f"- **合計：{len(rows)}**")
    lines.append("")

    for b in [b for b, _ in counts.most_common()]:
        lines.append(f"## {b}")
        lines.append("")
        lines.append("| 檔案 | 標題 | 更新 | KB |")
        lines.append("|---|---|---|---|")
        for r in [x for x in rows if x["bucket"] == b]:
            d = datetime.datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d")
            lines.append(f"| `{r['path']}` | {r['title']} | {d} | {r['kb']} |")
        lines.append("")
    open(os.path.join(DOCS, "DOC-INDEX.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return len(rows), counts


def main() -> int:
    os.makedirs(DOCS, exist_ok=True)
    contracts = load_contracts()
    genres, metric, metric_role, thresholds = contract_stats(contracts)
    gates = gate_index()
    themes = legacy_themes()
    n1 = write_generated(contracts, genres, metric, metric_role, thresholds, gates, themes)
    n2, counts = write_doc_index()
    print(f"docs/ARCHITECTURE-GENERATED.md: {len(contracts)} contracts, {len(metric)} metrics, {len(gates)} gates ({n1} lines)")
    print(f"docs/DOC-INDEX.md: {n2} markdown files " + ", ".join(f"{k}={v}" for k, v in counts.most_common()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
