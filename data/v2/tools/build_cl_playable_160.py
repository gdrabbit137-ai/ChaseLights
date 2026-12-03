#!/usr/bin/env python3
"""CL-PLAYABLE-160: build the owner-approved daylight PLAYABLE contracts.

Source of truth: D:/tmp/cl-playable-approved/all_rows.json (321 owner-sheet rows).
160 rows were approved (147 核准 + 13 核准（附條件：…）); tw-016 / tw-110 were
退回待補 and every 待審核 row is excluded.

Each new contract:
  * keeps the row's genre_template (對應 genre_template) and place_id;
  * carries the row's 建議門檻 parsed into REAL evaluator metrics only
    (visibility / aod_550nm / cloud_cover_low / precipitation /
     wind_speed_10m / relative_humidity_925hpa / light_window);
  * carries the survey's measured subject distance + camera altitude in
    observation_relations / camera_contexts and cites them in rationale;
  * is capped with top-level max_tier = "PLAYABLE".

Conditions with no evaluator metric are never invented:
  * PM2.5 <= 35 is enforced by the injected CL-PHYS-08/09 air-quality gate
    (class A/B/C2 degrade boundary); the contract's rationale says so.
  * 時段 hh:mm–hh:mm is carried as the survey's suggested daylight window in
    copy/rationale; the executable gate is light_window (civil light).
  * tide for tw-073 has no live source -> explicit copy note + season gate.

Thirteen owner conditions land as real gates or explicit copy notes; see
OWNER_CONDITIONS below.  Idempotent: existing target files are never rewritten.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ROWS = Path("D:/tmp/cl-playable-approved/all_rows.json")
CANON = ROOT / "data/v2/opportunities"
CAL = ROOT / "data/v2/seasonal-calendar.json"
SEASON_POLICY = ROOT / "data/v2/policy/subject-seasonal-windows.json"
VENUE_POLICY = ROOT / "data/v2/policy/venue-hours.json"
MAX_TIER_POLICY = ROOT / "data/v2/policy/max-tier-caps.json"
IMPORTED_AT = "2026-12-03T00:00:00Z"
LANG = ("zh-TW", "en", "ja")
CONDITIONAL = {
    "tw-010", "tw-034", "tw-035", "tw-038", "tw-073", "jp-018", "jp-037",
    "jp-039", "jp-042", "jp-043", "jp-070", "jp-081", "jp-083",
}

# owner condition -> where it lands in the built data.
OWNER_CONDITIONS = {
    "tw-010": ("copy_note", "阿拉寶灣 sub-area is 5–9 only and reservation-only; "
               "the ring trail / wave-cut platform stays open year-round."),
    "tw-034": ("copy_note", "Taroko HQ Chongde trail is closed; shoot only from "
               "the safe roadside pull-off on the Suhua highway."),
    "tw-035": ("season_gate", "daylily bloom window 08-01..09-30 (seasonal_state "
               "+ seasonal-calendar entry)."),
    "tw-038": ("copy_note", "Babadgong bridge closed for construction through "
               "end-2027; shoot the bridge from the main-island trail only."),
    "tw-073": ("season_gate+copy_note", "green-algae window 02-01..05-31 gate; "
               "low-tide exposure is a copy note (no live tide source)."),
    "jp-018": ("copy_note+venue_gate", "castle keep interior closed for "
               "restoration; exterior/stone walls only, 09:00–16:30 venue gate."),
    "jp-037": ("season_gate", "ropeway open 05-15..10-15 (season-window policy)."),
    "jp-039": ("season_gate", "winter road closure; open 05-21..10-31 "
               "(season-window policy)."),
    "jp-042": ("copy_note", "snow-free-season gondola runs on annual notice; "
               "no fixed window is invented."),
    "jp-043": ("season_gate", "lavender season 07-01..07-31 (seasonal_state + "
               "seasonal-calendar entry)."),
    "jp-070": ("season_gate", "winter trail closure; open 04-16..11-20 "
               "(season-window policy)."),
    "jp-081": ("venue_gate+copy_note", "web reservation required; park hours "
               "09:00–17:00 (last entry 16:30) via venue-hours + copy note."),
    "jp-083": ("season_gate+copy_note", "winter closure; open 03-21..12-15 "
               "(season-window policy); mountain-side trail repair closure noted."),
}
ACCESS_ZH = {
    "tw-010": "阿拉寶灣秘境僅 5–9 月開放且須事先預約；環島步道與海蝕平台其餘區段全年可達。出發前請確認當日開放與預約名額。",
    "tw-034": "太魯閣國家公園管理處公告崇德步道封閉中；僅限蘇花公路旁安全處取景，勿進入封閉步道或跨越護欄。",
    "tw-038": "八拱橋施工封閉至 116 年底；僅限三仙台本島步道遠眺取景，勿進入施工圍籬。",
    "tw-073": "綠藻景觀僅限春季 2–5 月；石槽須配合乾潮退潮露出（潮位站尚未接源，出發前請查中央氣象署潮汐預報）。",
    "jp-018": "天守閣內部復原工程關閉，僅限本丸外圍拍攝外觀與石垣；開園 09:00–16:30（16:00 停止入場）。",
    "jp-037": "纜車營運受季節限制，僅 5 月中旬至 10 月中旬開放（2026 季官方 5/13–10/13）；停駛期間無法抵達雲海テラス。",
    "jp-039": "冬季道路閉鎖，僅約 5 月下旬至 10 月底開放通行；實際日期依年度公告。",
    "jp-042": "無雪期纜車運行受季節與公告班次限制；實際運行日依阿仁スキー場年度公告。",
    "jp-043": "薰衣草花季僅於 7 月開放，具體日程依富田農場年度公告。",
    "jp-070": "冬季 11 月下旬至 4 月中旬部分步道區段封閉管制；出發前查現地公告。",
    "jp-081": "入園須配合營業時間（09:00–17:00，最後入園 16:30）並事先網路預約；年末年始休園。",
    "jp-083": "冬季 12 月中旬至 3 月下旬步道封閉；山側步道自 11/6 起復舊工事通行止，僅開放見下ろし路線。",
}
ACCESS_EN = {
    "tw-010": "Alabao Bay is open May–Sep only and needs an advance reservation; the rest of the ring trail and the wave-cut platform are open year-round. Confirm opening and reservation slots before leaving.",
    "tw-034": "Taroko National Park HQ lists the Chongde trail as closed; shoot only from the safe Suhua Highway pull-off, never inside the closed trail or over the barrier.",
    "tw-038": "The eight-arch bridge is closed for construction through end-2027; shoot it from the Sanxiantai main-island trail only and stay outside the works fence.",
    "tw-073": "Green algae appear in spring only (Feb–May); the slots must be exposed at low tide (no live tide feed — check the CWA tide forecast before leaving).",
    "jp-018": "The castle keep interior is closed for restoration; shoot the exterior and stone walls from the Honmaru grounds only. Open 09:00–16:30 (last admission 16:00).",
    "jp-037": "The ropeway runs seasonally, mid-May to mid-October only (2026 official season 5/13–10/13); the terrace is unreachable when it stops.",
    "jp-039": "The pass road is closed in winter and open only from late May to the end of October; exact dates follow the annual notice.",
    "jp-042": "The snow-free-season gondola runs on seasonal, announced schedules; actual operating days follow the Ani ski area's annual notice.",
    "jp-043": "The lavender season is July only; exact dates follow Farm Tomita's annual notice.",
    "jp-070": "Parts of the trail are closed from late November to mid-April; check on-site notices before leaving.",
    "jp-081": "Entry requires the park's opening hours (09:00–17:00, last entry 16:30) and an advance web reservation; closed over New Year.",
    "jp-083": "The trail is closed mid-December to late March; the mountain-side trail has been closed for repairs since 11/6 — only the look-down route is open.",
}
ACCESS_JA = {
    "tw-010": "阿拉宝湾は5〜9月のみ開放で事前予約制。環島遊歩道と海蝕平台のその他の区間は通年利用可。出発前に当日の開放と予約枠を確認。",
    "tw-034": "太魯閣国家公園管理処は崇徳歩道を閉鎖中と公告。蘇花公路沿いの安全な退避所からのみ撮影し、閉鎖歩道やガードレールを越えない。",
    "tw-038": "八拱橋は2027年末まで工事閉鎖。三仙台本島の遊歩道から遠望するのみで、工事フェンスに入らない。",
    "tw-073": "緑藻の景観は春季2〜5月のみ。石槽は干潮で露出する必要がある（潮位のライブ接続なし。出発前に中央気象署の潮汐予報を確認）。",
    "jp-018": "天守閣内部は復原工事のため閉鎖。本丸外周から外観と石垣のみ撮影可。開園09:00〜16:30（最終入場16:00）。",
    "jp-037": "ロープウェイは季節運行で5月中旬〜10月中旬のみ（2026季公式5/13〜10/13）。運休期間は雲海テラスへ到達できない。",
    "jp-039": "冬季は道路閉鎖。5月下旬〜10月末のみ通行可。実際の日付は年度公告による。",
    "jp-042": "無雪期のゴンドラは季節・公告ダイヤによる運行。実際の運行日は阿仁スキー場の年度公告による。",
    "jp-043": "ラベンダー花季は7月のみ。具体的な日程は富田農場の年度公告による。",
    "jp-070": "冬季11月下旬〜4月中旬は一部遊歩道区間が閉鎖規制。出発前に現地公告を確認。",
    "jp-081": "入園は開園時間（09:00〜17:00、最終入園16:30）に従い、事前のウェブ予約が必要。年末年始は休園。",
    "jp-083": "冬季12月中旬〜3月下旬は遊歩道閉鎖。山側遊歩道は11/6から復旧工事で通行止め、見下ろしルートのみ開放。",
}


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def encoded(v):
    return (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode()


def write(p, v):
    Path(p).write_bytes(encoded(v))


def parse_thresholds(t):
    out = {}
    m = re.search(r"能見度\s*≥\s*([\d.]+)\s*km", t); out["vis"] = float(m.group(1)) if m else None
    m = re.search(r"AOD\s*(?:550)?\s*≤\s*([\d.]+)", t); out["aod"] = float(m.group(1)) if m else None
    m = re.search(r"低雲\s*≤\s*([\d.]+)\s*%", t); out["low"] = float(m.group(1)) if m else None
    m = re.search(r"降水\s*<\s*([\d.]+)\s*mm/h", t); out["precip"] = float(m.group(1)) if m else None
    m = re.search(r"風\s*≤\s*([\d.]+)\s*m/s", t); out["wind"] = float(m.group(1)) if m else None
    m = re.search(r"RH925\s*≤\s*([\d.]+)\s*%", t); out["rh"] = float(m.group(1)) if m else None
    m = re.search(r"主體\s*([\d.]+)\s*km", t); out["dist"] = float(m.group(1)) if m else None
    m = re.search(r"時段\s*(\d{2}:\d{2})[–—\-](\d{2}:\d{2})", t)
    out["window"] = list(m.groups()) if m else None
    m = re.search(r"政策\s*class\s*([A-Z])", t); out["class"] = m.group(1) if m else None
    return out


def parse_alt(row, base_alt):
    ds = row["data_status"]
    for pat in (r"海拔\s*([\d.,]+)\s*m", r"altitude_m[^0-9]{0,14}([\d.,]+)\s*m",
                r"高度\s*([\d.,]+)\s*m", r"谷底\s*([\d.,]+)\s*m",
                r"約\s*([\d.,]+)\s*m"):
        m = re.search(pat, ds)
        if m:
            try:
                return float(m.group(1).replace(",", ""))
            except ValueError:
                pass
    m = re.search(r"（([\d.,]+)\s*m", row["camera_subject"])
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass
    return base_alt


def parse_angles(text):
    az = re.search(r"方位\s*([\d.]+)\s*°", text)
    el = re.search(r"仰角\s*([\d.]+)\s*°", text)
    return (float(az.group(1)) if az else None,
            float(el.group(1)) if el else None)


class Translator:
    def __init__(self, cache_path):
        self.path = Path(cache_path)
        self.cache = read(self.path) if self.path.exists() else {}

    def _call(self, text, lang):
        q = urllib.parse.quote(text)
        url = ("https://translate.googleapis.com/translate_a/single"
               f"?client=gtx&sl=zh-TW&tl={lang}&dt=t&q={q}")
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=20) as r:
                    data = json.loads(r.read().decode("utf-8"))
                return "".join(seg[0] for seg in data[0] if seg and seg[0])
            except Exception:
                time.sleep(1.0 * (attempt + 1))
        raise RuntimeError("translation failed")

    def _batch(self, texts, lang):
        url = ("https://translate.googleapis.com/translate_a/t?client=gtx"
               f"&sl=zh-TW&tl={lang}&" + "&".join(
                   "q=" + urllib.parse.quote(t) for t in texts))
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.loads(r.read().decode("utf-8"))
                if isinstance(data, dict):
                    data = data.get("sentences") or data.get("trans") or []
                    data = [d.get("trans", d.get("text", "")) if isinstance(d, dict) else d
                            for d in data]
                if len(data) != len(texts):
                    raise ValueError(f"batch length {len(data)} != {len(texts)}")
                return data
            except Exception:
                time.sleep(1.0 * (attempt + 1))
        raise RuntimeError("batch translation failed")

    def prefetch(self, texts, chunk=15):
        for lang in ("en", "ja"):
            missing = [t for t in dict.fromkeys(texts)
                       if f"{lang}\x00{t}" not in self.cache]
            for i in range(0, len(missing), chunk):
                part = missing[i:i + chunk]
                for text, out in zip(part, self._batch(part, lang)):
                    self.cache[f"{lang}\x00{text}"] = out
                self.save()
                time.sleep(0.2)

    def tr(self, text, lang):
        key = f"{lang}\x00{text}"
        if key not in self.cache:
            self.cache[key] = self._call(text, lang)
            self.save()
        return self.cache[key]

    def save(self):
        self.path.write_bytes(encoded(self.cache))


def trilingual(tr, zh):
    return {"zh-TW": zh, "en": tr.tr(zh, "en"), "ja": tr.tr(zh, "ja")}


def cond(cid, metric, op, threshold, unit, claim, binding, tier, rationale, domain="WEATHER"):
    return {
        "id": cid, "role": "REQUIRED", "domain": domain,
        "evaluation_mode": "GUIDANCE", "capability": "CONDITIONS",
        "metric": metric, "operator": op, "threshold": threshold,
        "unit": unit, "unknown_policy": "propagate_unknown",
        "claim_refs": [claim], "model_binding": binding,
        "validation_status": "provisional", "condition_tier": tier,
        "threshold_source": "evidence_review" if threshold is not None else "computed",
        "calibration_status": "provisional", "rationale_i18n": rationale,
    }


def compose_desc(row, p, d_km, win_txt):
    subj = row["subject"].strip()
    return (
        f"{subj}。機位與主體：{row['camera_subject'].strip()} "
        f"本題材為 owner 2026-12 核准的白晝可拍題材（max_tier=PLAYABLE）："
        f"以能見度 ≥{p['vis']:g} km（主體實測 {d_km:g} km）"
        + (f"、低雲 ≤{p['low']:g}%" if p["low"] is not None else "、雲量不設門檻")
        + (f"、AOD550 ≤{p['aod']:g}" if p["aod"] is not None else "、AOD 不設門檻（近景）")
        + (f"、降水 <{p['precip']:g} mm/h" if p["precip"] is not None else "")
        + (f"、風 ≤{p['wind']:g} m/s" if p["wind"] is not None else "")
        + (f"、RH925 ≤{p['rh']:g}%" if p["rh"] is not None else "")
        + f" 為判據；建議取景時段 {win_txt}（太陽角度窗）。"
        "最高只會顯示「○ 可拍」，不會列為「✓ 推薦」。"
    )


def build_doc(row, oid, base, tr, n):
    place = row["name"]
    subj = row["subject"].strip()
    p = parse_thresholds(row["thresholds"])
    d_km = p["dist"] or 0.0
    base_cam = (base.get("camera_contexts") or [{}])[0]
    base_alt = base_cam.get("altitude_m")
    alt = parse_alt(row, base_alt)
    az, el = parse_angles(row["camera_subject"] + " " + row["evidence"])
    name = trilingual(tr, subj)
    win = p["window"]
    win_txt = f"{win[0]}–{win[1]}" if win else ""
    approx = "約 1 km" if p["vis"] == 1 else f"{p['vis']:g} km"
    zh_desc = compose_desc(row, p, d_km, win_txt)
    desc = trilingual(tr, zh_desc)

    access = dict(base_cam.get("access_notes_i18n") or {})
    if row["place_id"] in ACCESS_ZH:
        access = {"zh-TW": ACCESS_ZH[row["place_id"]],
                  "en": ACCESS_EN[row["place_id"]], "ja": ACCESS_JA[row["place_id"]]}

    geom = json.loads(json.dumps(base_cam.get("geometry") or {}))
    geom["derivation_method"] = (
        f"CL-PLAYABLE-160 2026-12-03: camera geometry inherited from the place's "
        f"canonical opportunity; owner survey measured the subject sightline "
        f"{d_km:g} km and camera altitude {alt if alt is not None else 'unknown'} m.")
    cam = {
        "id": f"CZ-{oid}-01", "kind": base_cam.get("kind", "area"),
        "geometry": geom, "verification_status": "provisional",
        "evidence_refs": [],
        "access_notes_i18n": access,
        "safety_notes_i18n": dict(base_cam.get("safety_notes_i18n") or {
            "zh-TW": "請依現場安全指示行動。",
            "en": "Follow on-site safety guidance.",
            "ja": "現地の安全指示に従ってください。"}),
        "altitude_m": alt,
    }
    target = {
        "id": f"SG-{oid}-01", "kind": "multi_component", "name_i18n": dict(name),
        "geometry": json.loads(json.dumps(geom)), "phenomenon_model_id": None,
        "evidence_refs": [], "components": [],
    }
    rel = {
        "id": f"VR-{oid}-01", "camera_context_id": f"CZ-{oid}-01",
        "target_id": f"SG-{oid}-01", "type": "foreground_background",
        "geometry_mode": "unknown" if az is None else "static_verified",
        "azimuth_deg": az, "elevation_deg": el,
        "distance_m": round(d_km * 1000, 1) if d_km else None,
        "evidence_refs": [],
        "derivation_method": (
            f"Owner survey 2026-11-29/12-01: subject sightline measured {d_km:g} km"
            + (f", azimuth {az:g} deg" if az is not None else "")
            + (f", elevation {el:g} deg" if el is not None else "")
            + f"; camera altitude {alt if alt is not None else 'unknown'} m."),
        "uncertainty_note": "Distance/altitude are survey-measured; horizontal angle is "
                            "carried only where the row states it.",
    }
    nav0 = (base.get("navigation_targets") or [{}])[0]
    nav = dict(nav0)
    nav["id"] = f"NAV-{oid}-01"
    nav["label_i18n"] = dict(name)

    claim_id = f"{oid}-claim-01"
    cls = p["class"] or "A"
    conds = []
    idx = 1
    # visibility
    if p["vis"] is not None:
        if d_km < 1:
            vnote_zh = (f"主體僅 {d_km:g} km，能見度 {p['vis']:g} km 是濃霧篩；"
                        "氣膠不改變近景對比，故不設 AOD 門檻。")
            vnote_en = (f"The subject sits {d_km:g} km away; visibility {p['vis']:g} km "
                        "is a fog screen. Aerosol does not change near-field contrast, "
                        "so no AOD term is set.")
            vnote_ja = (f"主体は{d_km:g} km。視程{p['vis']:g} kmは濃霧スクリーン。"
                        "エアロゾルは近景コントラストを変えないためAOD項は設けない。")
        else:
            vnote_zh = (f"主體實測 {d_km:g} km，能見度 {p['vis']:g} km 才保得住主體輪廓；"
                        f"AOD 另以 air-quality-rules class {cls} 把關。")
            vnote_en = (f"The surveyed subject distance is {d_km:g} km; visibility "
                        f"{p['vis']:g} km is needed to hold its outline. AOD is judged "
                        f"by the injected air-quality class {cls} gate.")
            vnote_ja = (f"主体までの実測距離{d_km:g} km。視程{p['vis']:g} kmで輪郭が保たれる。"
                        f"AODはair-quality-rules class {cls}の注入ゲートで判定。")
        conds.append(cond(
            f"C-{oid}-{idx:02d}", "visibility", "gte", p["vis"], "km", claim_id,
            "dataset:gfs_0p25|field:visibility_km|role:MID", "MAIN",
            {"zh-TW": f"能見度 ≥{p['vis']:g} km：{vnote_zh}",
             "en": f"Visibility >= {p['vis']:g} km: {vnote_en}",
             "ja": f"視程 ≥{p['vis']:g} km：{vnote_ja}"}))
        idx += 1
    if p["aod"] is not None:
        conds.append(cond(
            f"C-{oid}-{idx:02d}", "aod_550nm", "lte", p["aod"], None, claim_id,
            "dataset:cams_global|field:aerosol_optical_depth_550nm|role:AEROSOL", "MAIN",
            {"zh-TW": f"AOD550 ≤{p['aod']:g}：對齊 air-quality-rules class {cls}；"
                      f"主體在 {d_km:g} km，氣膠厚度直接吃掉遠距對比。",
             "en": f"AOD550 <= {p['aod']:g}: aligned with air-quality-rules class {cls}; "
                   f"at {d_km:g} km the aerosol load directly eats long-range contrast.",
             "ja": f"AOD550 ≤{p['aod']:g}：air-quality-rules class {cls}に整合。"
                   f"主体まで{d_km:g} kmでエアロゾルが遠景コントラストを直接落とす。"}))
        idx += 1
    if p["low"] is not None:
        conds.append(cond(
            f"C-{oid}-{idx:02d}", "cloud_cover_low", "lte", p["low"], "%", claim_id,
            "dataset:gfs_0p25|field:cloud_cover_low_percent|role:MID", "MAIN",
            {"zh-TW": f"低雲 ≤{p['low']:g}%：低雲壓到主體高度就抹掉輪廓；"
                      "超過此值即否決該小時。",
             "en": f"Low cloud <= {p['low']:g}%: a low deck at subject height erases the "
                   "outline; above this the hour is vetoed.",
             "ja": f"下層雲 ≤{p['low']:g}%：主体高度まで下層雲が下りると輪郭が消える。"
                   "これを超える時間は否決。"}))
        idx += 1
    if p["precip"] is not None:
        conds.append(cond(
            f"C-{oid}-{idx:02d}", "precipitation", "lt", p["precip"], "mm/h", claim_id,
            "dataset:gfs_0p25|field:precipitation_rate_mm_h|role:MID", "MAIN",
            {"zh-TW": f"降水 <{p['precip']:g} mm/h：雨幕與雨滴破壞白晝細節。",
             "en": f"Precipitation < {p['precip']:g} mm/h: rain veils and drops destroy "
                   "daylight detail.",
             "ja": f"降水 <{p['precip']:g} mm/h：雨幕と雨粒が昼景の細部を壊す。"}))
        idx += 1
    if p["wind"] is not None:
        conds.append(cond(
            f"C-{oid}-{idx:02d}", "wind_speed_10m", "lte", p["wind"], "m/s", claim_id,
            "dataset:gfs_0p25|field:wind_speed_10m_m_s|role:MID", "MAIN",
            {"zh-TW": f"風 ≤{p['wind']:g} m/s：強風起浪／搖樹，破壞水面與枝葉的靜態細節。",
             "en": f"Wind <= {p['wind']:g} m/s: strong wind roughens water and shakes "
                   "foliage, destroying static detail.",
             "ja": f"風 ≤{p['wind']:g} m/s：強風は水面を荒らし樹葉を揺らし静的な細部を壊す。"}))
        idx += 1
    if p["rh"] is not None:
        conds.append(cond(
            f"C-{oid}-{idx:02d}", "relative_humidity_925hpa", "lte", p["rh"], "%",
            claim_id, "dataset:cwa_wrf3|field:relative_humidity_925hpa_percent|level:925hpa|role:SHORT_HQ",
            "MAIN",
            {"zh-TW": f"RH925 ≤{p['rh']:g}%：低層濕度過高代表雲霧罩谷，白晝細節被洗掉。",
             "en": f"RH925 <= {p['rh']:g}%: excessive low-level humidity means cloud/fog "
                   "filling the valley and washing out daylight detail.",
             "ja": f"RH925 ≤{p['rh']:g}%：下層湿度が高いと雲霧が谷を覆い昼景の細部が流れる。"}))
        idx += 1
    # required light window (executable daylight gate; the row's hh:mm is copy)
    conds.append(cond(
        f"C-{oid}-{idx:02d}", "light_window", "none", None, None, claim_id, None,
        "MAIN",
        {"zh-TW": f"必要光線窗：全日可見光題材只在民用光（太陽仰角 > −6°）內成立；"
                  f"本列建議取景 {win_txt}（owner 實算日光角度窗），實際請依季節核對。",
         "en": f"Required light window: an all-day visible-light subject only qualifies "
               f"in civil light (sun > -6 deg); the survey's suggested window is {win_txt} "
               "(recompute for the season).",
         "ja": f"必要な光の窓：全日可視光題材は市民光（太陽高度 > −6°）でのみ成立。"
               f"本列の推奨時間帯は{win_txt}（季節に応じて再確認）。"},
        domain="ASTRONOMY"))
    idx += 1
    if row["place_id"] in ("tw-035", "tw-073", "jp-043"):
        conds.append(cond(
            f"C-{oid}-{idx:02d}", "seasonal_state", "eq", "window_open", None,
            f"{oid}-claim-season", None, "MAIN",
            {"zh-TW": "季節窗：本題材只在 owner 核准的花季／藻季窗口內成立；"
                      "窗外一律不推薦（seasonal-calendar.json）。",
             "en": "Season window: this subject exists only inside the owner-approved "
                   "bloom/algae window; outside it is never recommended "
                   "(seasonal-calendar.json).",
             "ja": "季節窓：本題材はオーナー承認の花季／藻季の窓内のみ成立。"
                   "窓外は推薦しない（seasonal-calendar.json）。"},
            domain="SEASON_TIME"))
        idx += 1

    contract = {
        "contract_id": f"CC-{oid}-v1", "status": "draft",
        "genre_template": row["genre"],
        "template_version": None,
        "recommendation_policy_version": None,
        "conditions": conds,
    }
    claims = [{
        "claim_id": claim_id, "claim_type": "existence",
        "evidence_refs": [], "audit_status": "UNKNOWN",
        "scope_note": (f"Owner sheet 2026-12-03 核准（{'附條件' if row['place_id'] in CONDITIONAL else '無條件'}）。"
                       f"依據：{row['evidence']}  DATA_STATUS：{row['data_status']}")[:4000],
    }]
    if row["place_id"] in ("tw-035", "tw-073", "jp-043"):
        claims.append({
            "claim_id": f"{oid}-claim-season", "claim_type": "seasonality",
            "evidence_refs": [], "audit_status": "UNKNOWN",
            "scope_note": f"Owner condition: {row['verdict']}",
        })
    doc = {
        "schema_version": "2.2.0", "opportunity_id": oid, "place_id": row["place_id"],
        "revision": 1, "lifecycle_status": "draft",
        "name_i18n": name, "description_i18n": desc,
        "camera_contexts": [cam], "targets": [target],
        "observation_relations": [rel], "navigation_targets": [nav],
        "condition_contract": contract, "evidence_claims": claims,
        "readiness": {"research_level": "R1", "gaps": ["RESEARCH_GAP"]},
        "provenance": {
            "source_catalog": "owner_approved_playable_20261203",
            "source_revision": f"cl-playable-160/{row['place_id']}",
            "imported_at": IMPORTED_AT, "review_status": "pending",
            "reviewed_by": None,
        },
    }
    return doc, p


def update_policies(tr, built):
    cal = read(CAL)
    have = {e.get("plant_id") for e in cal["entries"]}
    seasonal = [
        ("daylily_playable", "tw-035", "08-01", "09-30",
         {"zh-TW": "金針花（白晝花坡）", "en": "Daylily (daylight slope)", "ja": "カンゾウ（昼の花坡）"},
         [{"url": "https://hualien.travel/zh-tw/attraction/395/", "kind": "official",
           "note_i18n": {"zh-TW": "花蓮觀光資訊網（花季）", "en": "Hualien tourism (season)",
                          "ja": "花蓮観光情報（花季）"}}]),
        ("green_algae", "tw-073", "02-01", "05-31",
         {"zh-TW": "老梅綠石槽綠藻", "en": "Laomei green-algae slots", "ja": "老梅の緑藻石槽"},
         [{"url": "https://www.northguan-nsa.gov.tw/user/Article.aspx?Lang=1&SNo=04002497",
           "kind": "official",
           "note_i18n": {"zh-TW": "北觀處（綠石槽季節）", "en": "North Guan NSA (green reef season)",
                          "ja": "北観処（緑石槽の季節）"}}]),
        ("lavender_playable", "jp-043", "07-01", "07-31",
         {"zh-TW": "薰衣草", "en": "Lavender", "ja": "ラベンダー"}, []),
    ]
    for plant, pid, start, end, nm, sources in seasonal:
        oid = built[pid]
        if plant in have:
            continue
        cal["entries"].append({
            "plant_id": plant, "spots": [oid], "name_i18n": nm,
            "typical_window": {"start": start, "end": end},
            "sources": sources,
        })
    write(CAL, cal)

    sp = read(SEASON_POLICY)
    seasons = {
        "jp-037": ("05-15", "10-15", "雲海テラス纜車季節", "Cloud Sea Terrace ropeway season",
                   "雲海テラスロープウェイ季節",
                   "Owner condition 核准（附條件：纜車營運受季節限制，僅 5 月中旬至 10 月中旬開放）; 2026 official season 5/13–10/13."),
        "jp-039": ("05-21", "10-31", "津別峠道路開放期", "Tsubetsu Pass road-open season",
                   "津別峠の道路開通期",
                   "Owner condition 核准（附條件：冬季道路閉鎖，僅約 5 月下旬至 10 月底開放通行）."),
        "jp-070": ("04-16", "11-20", "奧入瀨溪流步道開放期", "Oirase trail open season",
                   "奥入瀬渓流遊歩道の開通期",
                   "Owner condition 核准（附條件：冬季 11 月下旬至 4 月中旬部分步道區段封閉管制）."),
        "jp-083": ("03-21", "12-15", "吹割瀑布步道開放期", "Fukiwari Falls trail open season",
                   "吹割の滝遊歩道の開通期",
                   "Owner condition 核准（附條件：冬季 12 月中旬至 3 月下旬步道封閉，山側步道施工通行受限）."),
    }
    for pid, (start, end, zh, en, ja, src) in seasons.items():
        oid = built[pid]
        sp["windows"][oid] = {
            "name_i18n": {"zh-TW": zh, "en": en, "ja": ja},
            "place_id": pid, "start": start, "end": end,
            "source_kind": "opportunity_description",
            "source": src, "asserted_at": "2026-12-03",
            "confirmed_by": "CL-PLAYABLE-160",
            "timezone_unused": True,
            "notes_i18n": {
                "zh-TW": f"窗外（{start} 之前、{end} 之後）不得推薦，即使天氣全過；此窗為 owner 條件與公告的保守讀法。",
                "en": f"Outside {start}..{end} the subject is never recommended even when every weather condition passes; this is the conservative reading of the owner condition and the published notice.",
                "ja": f"{start}〜{end}の窓外では天気が全て成立しても推薦しない。オーナー条件と公告の保守的な読み。",
            },
        }
    write(SEASON_POLICY, sp)

    vp = read(VENUE_POLICY)
    for pid in ("jp-018", "jp-081"):
        oid = built[pid]
        if pid == "jp-018":
            vp["venues"][oid] = {
                "venue": "名古屋城本丸", "place_id": pid, "open": "09:00", "close": "16:30",
                "source_kind": "sourced_venue_page",
                "source": "Nagoya Castle official / nagoya-info.jp (https://www.nagoya-info.jp/spot/detail/1/), 09:00–16:30 (last admission 16:00); retrieved 2026-12-03.",
                "retrieved_at": "2026-12-03", "confirmed_by": "CL-PLAYABLE-160",
                "timezone_unused": True,
                "notes_i18n": {"zh-TW": "天守閣內部工事關閉；本丸外圍 09:00–16:30 開放。",
                               "en": "Keep interior closed for works; Honmaru grounds open 09:00–16:30.",
                               "ja": "天守内部は工事閉鎖。本丸外周は09:00〜16:30開放。"},
            }
        else:
            vp["venues"][oid] = {
                "venue": "鍋ヶ滝公園", "place_id": pid, "open": "09:00", "close": "17:00",
                "source_kind": "sourced_venue_page",
                "source": "Oguni town / ASO Oguni tourism (https://ogunitown.info/tourism/533/): 9:00–17:00, last entry 16:30; web reservation required; retrieved 2026-12-03.",
                "retrieved_at": "2026-12-03", "confirmed_by": "CL-PLAYABLE-160",
                "timezone_unused": True,
                "notes_i18n": {"zh-TW": "09:00–17:00（最後入園 16:30），須網路事前預約。",
                               "en": "09:00–17:00 (last entry 16:30); advance web reservation required.",
                               "ja": "09:00〜17:00（最終入園16:30）。ウェブ事前予約が必要。"},
            }
    write(VENUE_POLICY, vp)

    caps = {"_meta": {
        "schema": "chase-lights/max-tier-caps@1",
        "purpose": ("Per-opportunity verdict ceiling. PLAYABLE = the engine may at most "
                    "emit ○ 可拍 for this subject and never ✓ 推薦. The caps live ONLY in "
                    "this owner policy table (never in the W1-pinned bundle/contract "
                    "schemas); the single consumer data/v2/tools/build_subject_cards.py "
                    "resolves them by opportunity_id through one cached loader and "
                    "enforces the ceiling in apply_max_tier_cap."),
        "owner_ticket": "CL-PLAYABLE-160",
        "asserted_at": "2026-12-03",
        "policy": [
            "Every key must name a canonical opportunity; an unknown id is a table error.",
            "Only PLAYABLE is defined today; removing a key lifts the cap.",
            "A capped subject is still a real, named subject: it appears in the day's "
            "suitable list and its own name labels the ○ 可拍 verdict.",
            "Visibility gates follow max(1, ceil(1.25 x subject distance)) but that "
            "margin is capped by data reach: a gate never exceeds the distance the "
            "source can actually report (the shipped visibility series tops out at "
            "96.9 km). At 80 km the 1.25x gate would be 100 km, past anything the "
            "forecast returns, so tw-089-P03 is pinned at its true 80 km distance "
            "with zero headroom.",
        ],
    }, "caps": {oid: "PLAYABLE" for oid in sorted(built.values())}}
    write(MAX_TIER_POLICY, caps)
    return seasonal, seasons


def load_caps():
    p = MAX_TIER_POLICY
    return read(p)["caps"] if p.exists() else {}


def admit(commit_sha):
    """Extend source-lock pins + curation classifications for the built files."""
    lock_p = ROOT / "data/v2/indexes/research/source-lock.json"
    cur_p = ROOT / "data/v2/indexes/research/curation.json"
    lock, cur = read(lock_p), read(cur_p)
    CAPS = load_caps()
    pinned = {p["opportunity_id"] for p in lock["canonical_records"]}
    added = []
    for f in sorted(CANON.glob("*.json")):
        d = read(f)
        oid = d["opportunity_id"]
        if oid not in CAPS or oid in pinned:
            continue
        rel = f"data/v2/opportunities/{f.name}"
        raw = f.read_bytes()
        lock["canonical_records"].append({
            "opportunity_id": oid, "path": rel,
            "blob_sha": hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest(),
            "sha256": hashlib.sha256(raw).hexdigest(), "commit_sha": commit_sha,
        })
        claim = next(c for c in d["evidence_claims"] if c["claim_type"] == "existence")
        cur["classifications"][oid] = {
            "topic_ids": [],
            "canonical_pointers": ["/targets/0/name_i18n", "/description_i18n"],
            "evidence_claim_id": claim["claim_id"], "evidence_refs": [],
            "classification_basis": "owner_approved_playable_160_v1",
        }
        added.append(oid)
    lock["canonical_records"].sort(key=lambda p: p["opportunity_id"])
    write(lock_p, lock)
    write(cur_p, cur)
    return added


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--translations", default="D:/tmp/cl-playable-approved/cl160_translations.json")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--admit", action="store_true")
    ap.add_argument("--commit-sha", default=None)
    args = ap.parse_args()

    rows = read(ROWS)
    approved = [r for r in rows if r["verdict"].strip().startswith("核准")]
    if len(rows) != 321 or len(approved) != 160:
        raise SystemExit(f"FAIL source mismatch: rows={len(rows)} approved={len(approved)}")
    conds = {r["place_id"] for r in approved if "附條件" in r["verdict"]}
    if conds != CONDITIONAL:
        raise SystemExit(f"FAIL conditional set mismatch: {sorted(conds ^ CONDITIONAL)}")
    if any(r["verdict"].strip().startswith("退回待補") and r["place_id"] in
           {x["place_id"] for x in approved} for r in rows):
        raise SystemExit("FAIL a returned row slipped into the approved set")

    docs = {}
    for f in CANON.glob("*.json"):
        d = read(f)
        docs.setdefault(d["place_id"], []).append(d)
    tr = Translator(args.translations)
    prefetch = []
    for r in approved:
        p = parse_thresholds(r["thresholds"])
        win = p["window"]
        prefetch.append(r["subject"].strip())
        prefetch.append(compose_desc(r, p, p["dist"] or 0.0,
                                     f"{win[0]}–{win[1]}" if win else ""))
    tr.prefetch(prefetch)
    built, parsed = {}, {}
    for r in sorted(approved, key=lambda x: x["place_id"]):
        pid = r["place_id"]
        live = [d for d in docs[pid] if d.get("lifecycle_status") != "retired"]
        if not live:
            raise SystemExit(f"FAIL no live base for {pid}")
        nums = [int(re.search(r"-P(\d+)$", d["opportunity_id"]).group(1)) for d in live]
        oid = f"{pid}-P{max(nums) + 1:02d}"
        same = [d for d in live if (d.get("condition_contract") or {}).get("genre_template")
                == r["genre"]]
        base = (same or live)[0]
        built[pid] = oid
        doc, p = build_doc(r, oid, base, tr, len(built))
        parsed[pid] = p
        if args.check_only:
            need = [k for k in ("vis", "low", "dist", "window") if p.get(k) is None]
            if need:
                raise SystemExit(f"FAIL {pid} unexpressible thresholds: {need}")
            continue
        out = CANON / f"{oid}.json"
        if out.exists():
            raise SystemExit(f"FAIL refusing to overwrite {out}")
        if args.write:
            out.write_bytes(encoded(doc))
    tr.save()
    if args.admit:
        if not args.commit_sha:
            raise SystemExit("FAIL --admit needs --commit-sha")
        added = admit(args.commit_sha)
        print(json.dumps({"admitted": len(added)}, ensure_ascii=False))
        return 0
    if not args.write:
        print(json.dumps({"dry_run": True, "approved": len(approved), "conditional": len(conds),
                          "sample": {k: built[k] for k in sorted(built)[:5]}}, ensure_ascii=False))
        return 0
    seasonal, seasons = update_policies(tr, built)
    print(json.dumps({"written": len(built), "conditional": len(conds),
                      "seasonal_entries": len(seasonal), "season_windows": len(seasons),
                      "first": sorted(built.items())[:5]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
