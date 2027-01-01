#!/usr/bin/env python3
"""實測觀測：航空 METAR（免 key）＋ CWA 局屬氣象站（需 CWA_API_KEY）。

為什麼需要它
------------
模式在霧這種邊界層現象上有系統性偏差（2026-12-31 觀音山：GFS 地面 RH 86%，
實際接近飽和）。要修正就得有「實測錨點」。免費可得的實測有兩層：

  METAR     10 個台灣機場站，每 30 分鐘，無需註冊。有能見度、雲層底高、
            溫度、露點、風。解析度粗（能見度單位英里、雲底百英尺），但它是實測。
  CWA       局屬氣象站（含鞍部、阿里山、玉山、日月潭等山區站），每小時。
            需要 `CWA_API_KEY`；未設定時 fetch_cwa() 回空清單，呼叫端要能接受。

共同輸出格式（normalized record）：
    station_id, name, source, lat, lon, elev_m, obs_time_utc (ISO8601 Z),
    vis_km (float|None), vis_is_lower_bound (bool), cloud_base_m (float|None),
    cloud_cover_oktas (int|None), temp_c, dew_c, rh_pct, wind_ms, wind_dir_deg, wx

用法：
    python observations.py                 # 印出目前 METAR 正規化結果
    python observations.py --cwa           # 有 key 才會有資料
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = "chaselights-observations/1.0"
METAR_URL = "https://aviationweather.gov/api/data/metar"
CWA_URL = "https://opdata.cwa.gov.tw/api/v1/rest/datastore/O-A0003-001"

# 台灣本島與離島的民航站（METAR 覆蓋範圍）
TW_AIRPORTS = ("RCTP", "RCSS", "RCKH", "RCYU", "RCBS", "RCFN", "RCQC", "RCMQ", "RCNN", "RCKU", "RCKW")
COVER_RANK = {"SKC": 0, "CLR": 0, "NSC": 0, "NCD": 0, "FEW": 2, "SCT": 4, "BKN": 6, "OVC": 8}

SM_TO_KM = 1.609344


def _rh(temp_c: float | None, dew_c: float | None) -> float | None:
    if temp_c is None or dew_c is None:
        return None
    e = 6.112 * math.exp(17.67 * dew_c / (dew_c + 243.5))
    es = 6.112 * math.exp(17.67 * temp_c / (temp_c + 243.5))
    return round(100.0 * e / es, 1) if es else None


def _vis_km(raw) -> tuple[float | None, bool]:
    """METAR visib 以「法定英里」為單位。

    實際會出現的形式：'6+'（≥6 SM，下界）、'10'、'0.5'、'1/2'、'1 1/2'、'M1/4'
    （M = 小於）。濃霧時正是後面這幾種，所以分數一定要解析，不能用 float() 放棄。
    """
    if raw is None:
        return None, False
    text = str(raw).strip().upper()
    lower_bound = text.endswith("+")
    text = text.rstrip("+").strip()
    if text.startswith("M"):          # 小於某值：當作該值處理但仍標記非精確
        text = text[1:].strip()
        lower_bound = True
    try:
        if "/" in text:
            parts = text.split()
            whole = 0.0
            frac = parts[-1]
            if len(parts) == 2:
                whole = float(parts[0])
            num, den = frac.split("/")
            value = whole + float(num) / float(den)
        else:
            value = float(text)
    except (ValueError, ZeroDivisionError):
        return None, False
    return round(value * SM_TO_KM, 1), lower_bound


def _clouds(clouds: list[dict] | None) -> tuple[float | None, int | None]:
    """回傳 (最低 BKN/OVC 雲底 m AGL, 最大雲量 oktas)。FEW/SCT 不算「天花板」。"""
    if not clouds:
        return None, 0
    ceiling = None
    max_oktas = 0
    for layer in clouds:
        cover = (layer.get("cover") or "").upper()
        base_ft = layer.get("base")
        max_oktas = max(max_oktas, COVER_RANK.get(cover, 0))
        if cover in ("BKN", "OVC") and base_ft is not None:
            metres = float(base_ft) * 0.3048
            ceiling = metres if ceiling is None else min(ceiling, metres)
    return ceiling, max_oktas


def _parse_one(metar: dict) -> dict | None:
    if metar.get("obsTime") is None or metar.get("lat") is None:
        return None
    vis_km, lower = _vis_km(metar.get("visib"))
    base_m, oktas = _clouds(metar.get("clouds"))
    temp, dewp = metar.get("temp"), metar.get("dewp")
    wspd = metar.get("wspd")  # knots
    return {
        "station_id": metar.get("icaoId"),
        "name": metar.get("name") or metar.get("icaoId"),
        "source": "metar",
        "lat": metar.get("lat"),
        "lon": metar.get("lon"),
        "elev_m": metar.get("elev"),
        "obs_time_utc": datetime.fromtimestamp(int(metar["obsTime"]), tz=timezone.utc)
                              .strftime("%Y-%m-%dT%H:%MZ"),
        "vis_km": vis_km,
        "vis_is_lower_bound": lower,
        "cloud_base_m": None if base_m is None else round(base_m),
        "cloud_cover_oktas": oktas,
        "temp_c": temp,
        "dew_c": dewp,
        "rh_pct": _rh(temp, dewp),
        "wind_ms": None if wspd is None else round(float(wspd) * 0.514444, 1),
        "wind_dir_deg": metar.get("wdir"),
        "wx": metar.get("wxString"),
    }


def fetch_metar(stations: tuple[str, ...] = TW_AIRPORTS, hours: int = 2,
                timeout: int = 60) -> list[dict]:
    """取最近 `hours` 小時的 METAR，回傳正規化紀錄（同一站多筆時全部保留）。"""
    query = urllib.parse.urlencode({"ids": ",".join(stations), "format": "json", "hours": hours})
    req = urllib.request.Request(f"{METAR_URL}?{query}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as fh:
        raw = json.load(fh)
    out = []
    for metar in raw:
        rec = _parse_one(metar)
        if rec:
            out.append(rec)
    return sorted(out, key=lambda r: (r["station_id"], r["obs_time_utc"]))


def fetch_cwa(hours: int = 1, timeout: int = 60) -> list[dict]:
    """CWA 局屬氣象站。沒有 CWA_API_KEY 就回空清單（呼叫端不該因此失敗）。"""
    key = os.environ.get("CWA_API_KEY", "").strip()
    if not key:
        return []
    query = urllib.parse.urlencode({"Authorization": key, "format": "JSON"})
    req = urllib.request.Request(f"{CWA_URL}?{query}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as fh:
        payload = json.load(fh)
    records = (payload.get("records") or {}).get("Station") or []
    out = []
    for st in records:
        wx = st.get("WeatherElement") or {}
        geo = st.get("GeoInfo") or {}
        coords = (geo.get("Coordinates") or [{}])[0]
        temp = wx.get("AirTemperature")
        rh = wx.get("RelativeHumidity")
        dew = wx.get("DewPointTemperature")
        obs = st.get("ObsTime") or {}
        try:
            rh_v = float(rh) if rh not in (None, "", "-99") else None
            temp_v = float(temp) if temp not in (None, "", "-99") else None
            dew_v = float(dew) if dew not in (None, "", "-99") else None
        except (TypeError, ValueError):
            rh_v = temp_v = dew_v = None
        out.append({
            "station_id": st.get("StationId"),
            "name": (st.get("StationName") or "").strip(),
            "source": "cwa",
            "lat": _f(coords.get("StationLatitude")),
            "lon": _f(coords.get("StationLongitude")),
            "elev_m": _f((geo.get("StationAltitude") or "").replace("公尺", "").strip()),
            "obs_time_utc": obs.get("DateTime"),
            "vis_km": None,
            "vis_is_lower_bound": False,
            "cloud_base_m": None,
            "cloud_cover_oktas": None,
            "temp_c": temp_v,
            "dew_c": dew_v,
            "rh_pct": rh_v if rh_v is not None else _rh(temp_v, dew_v),
            "wind_ms": _f(wx.get("WindSpeed")),
            "wind_dir_deg": _f(wx.get("WindDirection")),
            "wx": (wx.get("Weather") or "").strip() or None,
        })
    return out


def _f(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cwa", action="store_true", help="同時嘗試 CWA（需 CWA_API_KEY）")
    ap.add_argument("--json", action="store_true", help="輸出 JSON")
    args = ap.parse_args()

    metar = fetch_metar()
    cwa = fetch_cwa() if args.cwa else []
    if args.cwa and not cwa:
        print("（CWA_API_KEY 未設定或無資料，已跳過）", file=sys.stderr)

    if args.json:
        print(json.dumps({"metar": metar, "cwa": cwa}, ensure_ascii=False, indent=2))
        return 0

    print(f"{'站':6}{'時間(UTC)':18}{'能見km':>8}{'雲底m':>7}{'雲量':>5}{'T':>5}{'Td':>5}{'RH':>6}{'風m/s':>7}  現象")
    for r in metar + cwa:
        vis = "—" if r["vis_km"] is None else f"{r['vis_km']:.1f}{'≥' if r['vis_is_lower_bound'] else ''}"
        print(f"{r['station_id']:6}{r['obs_time_utc'] or '—':18}{vis:>8}"
              f"{('—' if r['cloud_base_m'] is None else round(r['cloud_base_m'])):>7}"
              f"{('—' if r['cloud_cover_oktas'] is None else r['cloud_cover_oktas']):>5}"
              f"{('—' if r['temp_c'] is None else r['temp_c']):>5}"
              f"{('—' if r['dew_c'] is None else r['dew_c']):>5}"
              f"{('—' if r['rh_pct'] is None else r['rh_pct']):>6}"
              f"{('—' if r['wind_ms'] is None else r['wind_ms']):>7}  {r['wx'] or ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
