#!/usr/bin/env python3
"""L1+L4 的驗收回測：把「層內飽和 × 多模式機率」對上實況標籤。

跟舊做法（地面 T−Td → LCL）並排比較，回答一個問題：
「它能不能分辨『白牆』與『非白牆』？」—— 這正是 2026-12-31 觀音山判錯的那一題。

標籤語義（和判定對齊，不是對齊「有沒有雲海」）：
    白牆     → 期望 p_white_wall 高
    有雲海   → 期望 p_white_wall 低（人在雲上）
    無雲海   → 期望 p_white_wall 低
    不確定   → 不計入

用法：
    python fog_probability_backtest.py --days 7
    python fog_probability_backtest.py --dates 2026-12-27,2026-12-31 --out report.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fog_probability import compare_with_surface_lcl, fetch_layers, fog_probability  # noqa: E402

LABELS = pathlib.Path(r"C:/Users/Dick_/AppData/Local/hermes/profiles/chaselights_manager/cache/cloudsea_labels/labels.jsonl")

SPOTS = {
    "tw-008_guanyin": {"name": "觀音山硬漢嶺", "lat": 25.13595, "lon": 121.426722, "dem": 616},
    "tw-022_eryanping": {"name": "二延平步道", "lat": 23.424306, "lon": 120.652694, "dem": 1324},
    "tw-105_taiping": {"name": "太平雲梯", "lat": 23.5599, "lon": 120.5978, "dem": 916},
}

EXPECT_WHITE = {"白牆": True, "有雲海": False, "無雲海": False}


def load_labels(dates: set[str]) -> list[dict]:
    out = []
    if not LABELS.exists():
        return out
    for line in LABELS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("date") in dates and row.get("cam") in SPOTS and row.get("tag") in EXPECT_WHITE:
            out.append(row)
    return sorted(out, key=lambda r: (r["date"], r["cam"], r.get("time", "")))


def stamp_for(row: dict) -> str:
    hh = str(row.get("time", "00:00")).split(":")[0].zfill(2)
    return f"{row['date']}T{hh}:00"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=7, help="回推天數（含今天）")
    ap.add_argument("--dates", default=None, help="逗號分隔的 YYYY-MM-DD，覆蓋 --days")
    ap.add_argument("--out", default=None, help="把完整結果寫成 JSON")
    args = ap.parse_args()

    if args.dates:
        dates = {d.strip() for d in args.dates.split(",") if d.strip()}
    else:
        today = date.today()
        dates = {(today - timedelta(days=i)).isoformat() for i in range(args.days)}

    rows = load_labels(dates)
    if not rows:
        print("所選日期沒有可比對的標籤", file=sys.stderr)
        return 1

    cache: dict[str, dict] = {}
    results = []
    for row in rows:
        cam = row["cam"]
        spot = SPOTS[cam]
        if cam not in cache:
            cache[cam] = fetch_layers(spot["lat"], spot["lon"], spot["dem"], past_days=8, forecast_days=1)
        stamp = stamp_for(row)
        try:
            prob = fog_probability(spot["dem"], cache[cam], stamp)
        except KeyError as exc:
            results.append({"row": row, "error": str(exc)})
            continue
        lcl = compare_with_surface_lcl(spot["dem"], cache[cam], stamp)
        lcl_says_cloud = any(v["says_in_cloud"] for v in lcl.values())
        expect_white = EXPECT_WHITE[row["tag"]]
        results.append({
            "row": row, "spot": spot["name"], "stamp": stamp,
            "label": row["tag"], "expect_white_wall": expect_white,
            "p_white_wall": prob["p_white_wall"], "verdict": prob["verdict"],
            "rh_spread": prob["rh_spread"], "wind_mean_ms": prob["wind_mean_ms"],
            "per_model": prob["per_model"],
            "lcl_says_in_cloud": lcl_says_cloud,
            "lcl_condensation_asl": {m: v["condensation_asl"] for m, v in lcl.items()},
        })

    ok = [r for r in results if "error" not in r]
    correct_prob = sum(1 for r in ok if (r["p_white_wall"] >= 0.5) == r["expect_white_wall"])
    correct_lcl = sum(1 for r in ok if r["lcl_says_in_cloud"] == r["expect_white_wall"])
    white_cases = [r for r in ok if r["expect_white_wall"]]

    print(f"# 回測 {sorted(dates)[0]} – {sorted(dates)[-1]}  樣本 {len(ok)} 筆"
          f"（白牆 {len(white_cases)}／非白牆 {len(ok) - len(white_cases)}）\n")
    print(f"{'日期':11}{'點':8}{'時':6}{'標籤':7}{'p_white':>8}{'判定':10}{'RH散佈':>7}{'風m/s':>6}  舊LCL")
    for r in ok:
        print(f"{r['row']['date']:11}{r['spot'][:6]:8}{r['stamp'][11:16]:6}{r['label']:7}"
              f"{r['p_white_wall']:>8.2f}{r['verdict']:10}{r['rh_spread']:>7}{str(r['wind_mean_ms']):>6}"
              f"  {'在雲裡' if r['lcl_says_in_cloud'] else '不在雲裡'}")

    print(f"\n層內飽和×集合：正確 {correct_prob}/{len(ok)} = {correct_prob / len(ok):.0%}")
    print(f"舊地面 LCL   ：正確 {correct_lcl}/{len(ok)} = {correct_lcl / len(ok):.0%}")
    if white_cases:
        caught = sum(1 for r in white_cases if r["p_white_wall"] >= 0.75)
        print(f"白牆案例召回（p≥0.75）：{caught}/{len(white_cases)}")

    if args.out:
        pathlib.Path(args.out).write_text(
            json.dumps({"dates": sorted(dates), "results": results,
                        "summary": {"n": len(ok), "correct_prob": correct_prob,
                                    "correct_lcl": correct_lcl}}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"\n完整結果 → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
