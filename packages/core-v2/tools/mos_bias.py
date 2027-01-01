#!/usr/bin/env python3
"""L2 第一步：用實測（METAR／CWA）算模式的區域偏差，產生 MOS 修正表。

現在做的是「偏差表」而不是「完整 MOS」：先把每個測站、每個模式、每個變數的
系統性偏差量出來，之後才談回歸。沒有這一步，任何「校正」都是猜。

配對方式：觀測時間捨去到整點 → 抓同一整點的模式值（同一測站座標與海拔）。
變數：temperature_2m、relative_humidity_2m（dew point 由 RH+T 反推比較）。

用法：
    python mos_bias.py --hours 24
    python mos_bias.py --hours 48 --out F:/ChaseLights/cloudsea-workshop/mos-bias.json
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import urllib.parse
import urllib.request
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from observations import fetch_cwa, fetch_metar  # noqa: E402

MODELS = ("gfs_seamless", "ecmwf_ifs025")
UA = "chaselights-mos/1.0"


def _hour_key(iso_z: str) -> str:
    """'2027-01-01T04:30Z' -> '2027-01-01T04:00'（Open-Meteo 的 time 格式）。"""
    return iso_z[:13] + ":00"


def model_hourly(lat: float, lon: float, elev: float | None,
                 past_days: int = 3, forecast_days: int = 1) -> dict:
    hourly = "temperature_2m,relative_humidity_2m,dew_point_2m"
    params = {
        "latitude": lat, "longitude": lon, "hourly": hourly,
        "models": ",".join(MODELS), "timezone": "UTC",
        "past_days": past_days, "forecast_days": forecast_days,
    }
    if elev is not None:
        params["elevation"] = f"{float(elev):.1f}"
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as fh:
        return json.load(fh)["hourly"]


def build_table(observations: list[dict], past_days: int = 3) -> dict:
    by_station = defaultdict(list)
    for obs in observations:
        if obs.get("lat") is None or obs.get("rh_pct") is None or not obs.get("obs_time_utc"):
            continue
        by_station[(obs["station_id"], obs["lat"], obs["lon"], obs.get("elev_m"))].append(obs)

    table: dict[str, dict] = {}
    for (sid, lat, lon, elev), rows in by_station.items():
        try:
            hourly = model_hourly(lat, lon, elev, past_days=past_days)
        except Exception as exc:  # noqa: BLE001
            print(f"WARN {sid}: 模式取樣失敗 {exc}", file=sys.stderr)
            continue
        index = {t: i for i, t in enumerate(hourly["time"])}
        per_model: dict[str, dict] = {}
        for model in MODELS:
            temp = hourly.get(f"temperature_2m_{model}")
            rh = hourly.get(f"relative_humidity_2m_{model}")
            if temp is None or rh is None:
                continue
            d_temp, d_rh, n = [], [], 0
            for obs in rows:
                i = index.get(_hour_key(obs["obs_time_utc"]))
                if i is None or temp[i] is None or rh[i] is None:
                    continue
                d_temp.append(obs["temp_c"] - temp[i])
                d_rh.append(obs["rh_pct"] - rh[i])
                n += 1
            if not n:
                continue
            per_model[model] = {
                "n": n,
                "temp_bias": round(sum(d_temp) / n, 2),
                "temp_rmse": round(math.sqrt(sum(d * d for d in d_temp) / n), 2),
                "rh_bias": round(sum(d_rh) / n, 1),
                "rh_rmse": round(math.sqrt(sum(d * d for d in d_rh) / n), 1),
            }
        if per_model:
            table[sid] = {"lat": lat, "lon": lon, "elev_m": elev, "models": per_model}
    return table


def apply_bias(value: float, station: str, model: str, var: str, table: dict) -> float | None:
    """把模式值加上該站的實測偏差（obs − model）。沒有對應資料就誠實回 None。"""
    entry = table.get(station, {}).get("models", {}).get(model)
    if not entry:
        return None
    key = f"{var}_bias"
    if key not in entry:
        return None
    return value + entry[key]


def summarise(table: dict) -> dict:
    """把所有測站的平均偏差彙總成一個地區級（台灣）修正建議。"""
    out = {}
    for model in MODELS:
        temps = [s["models"][model]["temp_bias"] for s in table.values() if model in s["models"]]
        rhs = [s["models"][model]["rh_bias"] for s in table.values() if model in s["models"]]
        if temps and rhs:
            out[model] = {
                "stations": len(temps),
                "temp_bias_mean": round(sum(temps) / len(temps), 2),
                "rh_bias_mean": round(sum(rhs) / len(rhs), 1),
            }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=int, default=24, help="METAR 回溯小時數")
    ap.add_argument("--past-days", type=int, default=3, help="模式回溯天數")
    ap.add_argument("--cwa", action="store_true", help="一併納入 CWA（需 CWA_API_KEY）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    obs = fetch_metar(hours=args.hours)
    if args.cwa:
        obs += fetch_cwa()
    if not obs:
        print("沒有可用的觀測資料", file=sys.stderr)
        return 1

    table = build_table(obs, past_days=args.past_days)
    print(f"配對測站 {len(table)} 個、觀測 {len(obs)} 筆\n")
    print(f"{'站':6}{'模式':16}{'n':>4}{'溫度偏差':>9}{'溫度RMSE':>10}{'RH偏差':>8}{'RH RMSE':>9}")
    for sid, entry in sorted(table.items()):
        for model, m in entry["models"].items():
            print(f"{sid:6}{model:16}{m['n']:>4}{m['temp_bias']:>9.2f}{m['temp_rmse']:>10.2f}"
                  f"{m['rh_bias']:>8.1f}{m['rh_rmse']:>9.1f}")
    summary = summarise(table)
    print("\n全台平均：")
    for model, s in summary.items():
        print(f"  {model}: {s['stations']} 站  溫度偏差 {s['temp_bias_mean']:+.2f}°C  RH 偏差 {s['rh_bias_mean']:+.1f}%")

    if args.out:
        pathlib.Path(args.out).write_text(
            json.dumps({"table": table, "summary": summary}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"\n已寫出 {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
