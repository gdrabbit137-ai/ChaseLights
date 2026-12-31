#!/usr/bin/env python3
"""L1 + L4: 霧／白牆的集合機率與「層內飽和」判定。

為什麼要有這支
--------------
原本的霧判定用地面 2 m 的 T−Td 推凝結高度（LCL）。2026-12-31 觀音山硬漢嶺
（616 m）就是這樣判錯的：GFS 地面 RH 86% → LCL 904 m →「山頂在雲底下方」→
判「不是白牆」；而實況 18:00–19:00 全程白牆。同一時刻同一份 GFS 的**氣壓層**
資料其實是飽和的（950 hPa／586 m RH 100%、CC 76%；925 hPa／812 m RH 99%、
CC 99%）——錯的不是模式，是我們拿錯了高度上的一層來判斷。

這支模組做兩件事：

  L4 層內飽和：把 RH / CC 在「觀景點海拔」上由氣壓層線性內插，直接看觀景點
     所在那一層飽和了沒有，不用地面 T−Td 外推。

  L1 集合機率：同一次請求取多個模式（GFS / ICON / ECMWF / JMA），各模式各自
     判一次，輸出「通過比例」而不是單一模式的二元答案；模式間的 RH 散佈本身
     就是不確定性訊號（2026-12-31 19:00 四個模式 RH 85/86/94/90，實際≈100）。

判定門檻（可調，尚未用實況校準）
    白牆：RH_layer ≥ 90% 或 CC_layer ≥ 60%
    霧可能：RH_layer ≥ 85%
    p = 通過模式數 / 有效模式數；≥0.75 白牆可能、0.4–0.75 霧可能、<0.4 不易

用法（CLI 見 fog_probability_backtest.py）：
    from fog_probability import fetch_layers, fog_probability
    layers = fetch_layers(23.424306, 120.652694, 1324)
    print(fog_probability(1324, layers, "2026-12-31T19:00"))
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Sequence

MODELS = ("gfs_seamless", "icon_seamless", "ecmwf_ifs025", "jma_seamless")
LEVELS = ("1000", "975", "950", "925", "900", "850", "800", "700")

# 白牆 / 霧 的層內門檻（未校準；backtest 會輸出靈敏度）
WHITE_WALL_RH = 90.0
WHITE_WALL_CC = 60.0
FOG_RH = 85.0
# 強風（≥8 m/s）代表迎風坡抬升，實測上會把凝結高度壓低；當作小幅加成，
# 係數待以影像標籤校準，先寫成常數以免藏在算式裡。
UPSLOPE_WIND_MS = 8.0
UPSLOPE_BOOST = 1.15

USER_AGENT = "chaselights-fog-probability/1.0"


def build_url(lat: float, lon: float, elevation: float | None,
              past_days: int = 2, forecast_days: int = 1) -> str:
    hourly = ["temperature_2m", "relative_humidity_2m", "dew_point_2m",
              "cloud_cover_low", "wind_speed_10m", "wind_direction_10m"]
    for lvl in LEVELS:
        hourly += [f"relative_humidity_{lvl}hPa",
                   f"geopotential_height_{lvl}hPa",
                   f"cloud_cover_{lvl}hPa"]
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(hourly),
        "models": ",".join(MODELS),
        "timezone": "Asia/Taipei",
        "past_days": past_days,
        "forecast_days": forecast_days,
        "wind_speed_unit": "ms",
    }
    if elevation is not None:
        params["elevation"] = f"{float(elevation):.1f}"
    return "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)


def fetch_layers(lat: float, lon: float, elevation: float | None,
                 past_days: int = 2, forecast_days: int = 1, timeout: int = 90) -> dict:
    """取多模式、多氣壓層的原始欄位。回傳 Open-Meteo 的 hourly dict（欄位已帶模式後綴）。"""
    url = build_url(lat, lon, elevation, past_days, forecast_days)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            return json.load(fh)
    except urllib.error.HTTPError as exc:  # 429 / 5xx
        raise RuntimeError(f"Open-Meteo {exc.code}: {exc.reason}") from exc


def model_series(h: dict, model: str) -> dict:
    """把某個模式的逐層序列抽出來，方便內插。"""
    def col(base: str, lvl: str):
        return h.get(f"{base}_{lvl}hPa_{model}")
    out = {"levels": {}, "time": h.get("time", [])}
    for lvl in LEVELS:
        rh, hh, cc = col("relative_humidity", lvl), col("geopotential_height", lvl), col("cloud_cover", lvl)
        if rh is None or hh is None:
            continue
        out["levels"][lvl] = {"rh": rh, "h": hh, "cc": cc if cc is not None else [None] * len(rh)}
    for key in ("temperature_2m", "relative_humidity_2m", "dew_point_2m",
                "cloud_cover_low", "wind_speed_10m", "wind_direction_10m"):
        out[key] = h.get(f"{key}_{model}")
    return out


def _interp(dem: float, stack: list[tuple[Sequence, Sequence, Sequence]], i: int):
    """stack: [(height, rh, cc)] 依高度遞增。回傳 (rh, cc, method)。"""
    pts = [(s[0][i], s[1][i], s[2][i]) for s in stack
           if s[0][i] is not None and s[1][i] is not None]
    if not pts:
        return None, None, "no-data"
    pts.sort(key=lambda p: p[0])
    if len(pts) == 1:
        return pts[0][1], pts[0][2], "single-level"
    if dem <= pts[0][0]:
        return pts[0][1], pts[0][2], "below-lowest-level"
    if dem >= pts[-1][0]:
        return pts[-1][1], pts[-1][2], "above-highest-level"
    for lo, hi in zip(pts, pts[1:]):
        if lo[0] <= dem <= hi[0]:
            w = 0.0 if hi[0] == lo[0] else (dem - lo[0]) / (hi[0] - lo[0])
            rh = lo[1] + w * (hi[1] - lo[1])
            cc = lo[2] if lo[2] is None or hi[2] is None else lo[2] + w * (hi[2] - lo[2])
            return rh, cc, f"interp[{lo[0]:.0f},{hi[0]:.0f}]m"
    return pts[-1][1], pts[-1][2], "fallback"


def fog_probability(dem: float, data: dict, stamp: str) -> dict:
    """對「觀景點海拔」算多模式的層內飽和機率。stamp 例：'2026-12-31T19:00'（當地時間）。"""
    h = data.get("hourly", {})
    times = h.get("time", [])
    if stamp not in times:
        raise KeyError(f"{stamp} 不在回傳範圍（{times[0]}–{times[-1]}）")
    i = times.index(stamp)

    per_model: dict[str, dict] = {}
    for model in MODELS:
        series = model_series(h, model)
        if not series["levels"]:
            continue
        stack = [(series["levels"][lvl]["h"], series["levels"][lvl]["rh"], series["levels"][lvl]["cc"])
                 for lvl in series["levels"]]
        rh, cc, method = _interp(dem, stack, i)
        if rh is None:
            continue
        ws = (series.get("wind_speed_10m") or [None] * (i + 1))[i]
        wd = (series.get("wind_direction_10m") or [None] * (i + 1))[i]
        white = (rh >= WHITE_WALL_RH) or (cc is not None and cc >= WHITE_WALL_CC)
        fog = rh >= FOG_RH
        per_model[model] = {"rh": round(rh, 1), "cc": None if cc is None else round(cc, 1),
                            "method": method, "white_wall": white, "fog": fog,
                            "wind_ms": ws, "wind_dir": wd}

    if not per_model:
        return {"stamp": stamp, "error": "no model data", "per_model": {}}

    n = len(per_model)
    p_white = sum(1 for m in per_model.values() if m["white_wall"]) / n
    p_fog = sum(1 for m in per_model.values() if m["fog"]) / n
    rhs = [m["rh"] for m in per_model.values()]
    winds = [m["wind_ms"] for m in per_model.values() if m["wind_ms"] is not None]
    wind_mean = sum(winds) / len(winds) if winds else None

    if wind_mean is not None and wind_mean >= UPSLOPE_WIND_MS:
        p_white = min(1.0, p_white * UPSLOPE_BOOST)
        p_fog = min(1.0, p_fog * UPSLOPE_BOOST)

    if p_white >= 0.75:
        verdict = "白牆可能"
    elif p_fog >= 0.4 or p_white >= 0.4:
        verdict = "霧可能"
    else:
        verdict = "不易成霧"

    return {
        "stamp": stamp,
        "dem": dem,
        "models": n,
        "p_white_wall": round(p_white, 2),
        "p_fog": round(p_fog, 2),
        "rh_min": min(rhs), "rh_max": max(rhs), "rh_spread": round(max(rhs) - min(rhs), 1),
        "wind_mean_ms": None if wind_mean is None else round(wind_mean, 1),
        "verdict": verdict,
        "per_model": per_model,
    }


def compare_with_surface_lcl(dem: float, data: dict, stamp: str) -> dict:
    """把舊做法（地面 T−Td 推 LCL）算出來，僅供對照，證明差異來源。"""
    h = data.get("hourly", {})
    times = h.get("time", [])
    i = times.index(stamp)
    out = {}
    for model in MODELS:
        t = h.get(f"temperature_2m_{model}")
        td = h.get(f"dew_point_2m_{model}")
        if not t or not td or t[i] is None or td[i] is None:
            continue
        lcl = 125.0 * (t[i] - td[i])
        out[model] = {"t": t[i], "td": td[i], "lcl_agl": round(lcl),
                      "condensation_asl": round(dem + lcl),
                      "says_in_cloud": bool(lcl <= 0)}
    return out
