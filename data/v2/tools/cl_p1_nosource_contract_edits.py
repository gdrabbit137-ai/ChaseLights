"""CL-P1-NOSOURCE: redesign the eight contracts whose REQUIRED gate named a
data source that does not exist (audit D:/tmp/cl-audit-3/dead_gates.json).

Owner ruling 2026-12-02: redesign, never blanket-retire. Every replacement is a
metric the batch evaluator actually resolves (data/v2/templates/
metric-vocabulary.json + the derivation branches in
packages/core-v2/tools/evaluate_batch.py). Thresholds are derived per site from
the real camera->subject distance and the researched access/climate notes; no
two contracts share a threshold block.

  us-161-P01 volcanic_glow  volcanic_activity -> distance-derived sky gates
                            (lcl / visibility / precipitation / wind, night).
                            PRINCIPLE 3: no PM2.5/AOD gate on a volcanic plume.
  tw-060-P01 tidal          water_surface_state -> wind/precip/visibility on a
                            97 m clifftop sightline; tide table = caveat.
  tw-059-P01 tidal          water_surface_state -> wind/precip/visibility on a
                            0.43 km causeway vista.
  tw-078-P01 tidal          water_surface_state -> wind/precip/visibility in the
                            golden-hour window (0.46 km slab path).
  tw-026-P03 reflection     water_surface_state -> (salt pan, NOT tidal) wind /
                            precip / light; pan water is operator-managed.
  tw-015-P02 reflection     water_surface_state -> wind/precip in the dusk
                            golden-hour window (2-3 cm water film).
  jp-051-P01 reflection     water_surface_state -> wind/precip/visibility on a
                            215.1 m sightline (O-torii way 555763409).
  jp-078-P01 reflection     legacy_tide + water_surface_state -> wind <= 2.0
                            (the evidence breakpoint) + 1.5 quality bonus.

Idempotent: running it twice rewrites the same bytes.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPP = ROOT / "data" / "v2" / "opportunities"

WEATHER_BINDING = {
    "visibility": "dataset:gfs_0p25|field:visibility_km|role:MID",
    "precipitation": "dataset:gfs_0p25|field:precipitation_rate_mm_h|role:MID",
    "wind_speed_10m": "dataset:gfs_0p25|field:wind_speed_10m_m_s|role:MID",
    "lcl_height_m_agl": "dataset:cwa_wrf3|field:lcl_height_m_agl|role:SHORT_HQ",
    "cloud_cover_total": "dataset:gfs_0p25|field:cloud_cover_total_percent|role:MID",
    "water_reflection_state": None,
}

DOMAIN = {
    "visibility": "WEATHER",
    "precipitation": "WEATHER",
    "wind_speed_10m": "WEATHER",
    "lcl_height_m_agl": "WEATHER",
    "cloud_cover_total": "WEATHER",
    "water_reflection_state": "HYDROLOGY",
    "light_window": "ASTRONOMY",
    "golden_hour_window": "ASTRONOMY",
    "city_night_window": "ASTRONOMY",
}

UNIT = {
    "visibility": "km",
    "precipitation": "mm/h",
    "wind_speed_10m": "m/s",
    "lcl_height_m_agl": "m",
    "cloud_cover_total": "%",
}


def load(oid):
    p = OPP / f"{oid}.json"
    return json.loads(p.read_text(encoding="utf-8")), p


def dump(doc, path):
    """Rewrite preserving the file's own line endings and indent width."""
    raw = path.read_bytes() if path.exists() else b""
    nl = "\r\n" if b"\r\n" in raw[:200] else "\n"
    indent = 1
    lines = raw.split(nl.encode())[:3]
    if len(lines) > 1:
        lead = len(lines[1]) - len(lines[1].lstrip(b" "))
        indent = lead if lead in (1, 2, 4) else 1
    text = json.dumps(doc, ensure_ascii=False, indent=indent)
    if raw.endswith(nl.encode()):
        text += "\n"
    path.write_bytes(text.replace("\n", nl).encode("utf-8"))


def window_cond(cid, metric, claim, rationale, notes=None, phase=None):
    c = {
        "id": cid,
        "role": "REQUIRED",
        "domain": "ASTRONOMY",
        "evaluation_mode": "GUIDANCE",
        "capability": "CONDITIONS",
        "metric": metric,
        "operator": "none",
        "threshold": None,
        "unit": None,
        "unknown_policy": "propagate_unknown",
        "claim_refs": [claim],
        "model_binding": None,
        "validation_status": "provisional",
        "condition_tier": "MAIN",
        "threshold_source": "computed",
        "calibration_status": "provisional",
        "rationale_i18n": rationale,
    }
    if phase:
        c["phase"] = phase
    if notes:
        c["notes_i18n"] = notes
    return c


def num_cond(cid, metric, operator, threshold, role, tier, claim, rationale,
             threshold_source="formula_derived", notes=None):
    c = {
        "id": cid,
        "role": role,
        "domain": DOMAIN[metric],
        "evaluation_mode": "GUIDANCE",
        "capability": "CONDITIONS",
        "metric": metric,
        "operator": operator,
        "threshold": threshold,
        "unit": UNIT.get(metric),
        "unknown_policy": "propagate_unknown",
        "claim_refs": [claim],
        "model_binding": WEATHER_BINDING.get(metric),
        "validation_status": "provisional",
        "condition_tier": tier,
        "threshold_source": threshold_source,
        "calibration_status": "provisional",
        "rationale_i18n": rationale,
    }
    if notes:
        c["notes_i18n"] = notes
    return c


def v2_of(doc):
    return doc["condition_contract"].setdefault(
        "conditions_v2", {"required": [], "quality": []})


def v2_entry(condition):
    """Mirror one legacy condition into the QUALITY-engine view.

    Window metrics live only in `windows` (the v2 gatekeeper reads them
    there), so they are skipped exactly like the existing records do.
    """
    metric = condition["metric"]
    if metric in ("light_window", "golden_hour_window", "city_night_window"):
        return None, None
    op = "derived_state" if condition["operator"] in ("none", None) else condition["operator"]
    if condition["role"] == "QUALITY":
        # The QUALITY band is owned by the CL-DATA-80 migration (§5 rows +
        # lower-is-better trapezoid); conditions_v2 is regenerated from the
        # legacy conditions right after this script, so it is not duplicated
        # here. Cloud cover keeps its [20,60]/[0,75] band there.
        ideal = [20, 60]
        acceptable = [0, 75]
        return None, {"id": condition["id"], "metric": metric, "weight": 1.5,
                      "ideal": ideal, "acceptable": acceptable,
                      "provisional": False}
    return {"id": condition["id"], "metric": metric, "op": op,
            "value": condition["threshold"]}, None


def set_conditions(doc, conditions, windows):
    cc = doc["condition_contract"]
    cc["conditions"] = conditions
    cc["windows"] = windows
    required, quality = [], []
    for c in conditions:
        r, q = v2_entry(c)
        if r:
            required.append(r)
        if q:
            quality.append(q)
    cc["conditions_v2"] = {"required": required, "quality": quality}
    doc["revision"] = int(doc.get("revision") or 1)


# --------------------------------------------------------------------------
# 1. us-161-P01 Kilauea Overlook -> Halemaʻumaʻu (1972.2 m WGS84, camera 1230.5 m)
# --------------------------------------------------------------------------
def us_161(doc):
    """Volcanic glow at night.

    PRINCIPLE 3 (owner): an erupting volcano RAISES local PM2.5 and AOD, so a
    generic air-quality gate would veto the very hours the plume is brightest.
    The old contract carried `aod_550nm <= 0.5` REQUIRED *and* the dead
    `volcanic_activity` enum; both leave. What remains is the short-path test
    for a 1.97 km sightline plus the cloud-base-above-camera test that rules
    out an orographic white-out (rim at 1230.5 m, crater floor ~1100 m).
    """
    claim = "us-161-P01-claim-01"
    va_note = {
        "zh-TW": "熔岩紅光的有無取決於 USGS HVO 的即時活動狀態，本系統不接該資料源、也不以預報"
                 "捏造火山活動；出發前請自行查看 https://www.usgs.gov/volcanoes/Kilauea/volcano-updates"
                 " 與 NPS 現場公告（口緣區域噴發期可能管制）。本契約只判讀天空與空氣的物理條件。",
        "en": "Whether lava is glowing is decided by the live USGS HVO activity status; this system "
              "does not ingest that feed and never fabricates volcanic activity from a forecast. "
              "Check https://www.usgs.gov/volcanoes/Kilauea/volcano-updates and on-site NPS notices "
              "before travelling (rim areas can close during eruptive episodes). This contract "
              "judges sky and air physics only.",
        "ja": "溶岩の紅光の有無は USGS HVO のリアルタイム活動状態で決まる。本システムは同フィードを"
              "取り込まず、予報から火山活動を捏造しない。出発前に "
              "https://www.usgs.gov/volcanoes/Kilauea/volcano-updates と NPS 現地告知（噴火期は口縁"
              "区域が規制されうる）を確認。本契約は空と大気の物理条件のみを判定する。",
    }
    conditions = [
        window_cond(
            "C-us-161-P01-LW1", "city_night_window", claim,
            {"zh-TW": "時間窗＝整小時太陽仰角 ≤ −6°（民用暮光後）。紅光要在暗空下才有對比；"
                      "白天時段即使天氣全過也不成立。",
             "en": "Time window = the whole hour bucket with sun elevation <= -6 deg (after civil "
                   "dusk). The glow needs a dark sky for contrast; a daytime hour cannot qualify.",
             "ja": "時間窓＝1時間全体で太陽高度 ≤ −6°（市民薄明後）。紅光のコントラストには暗い空が"
                   "必要で、昼間は気象条件が全て通過しても成立しない。"}),
        num_cond(
            "C-us-161-P01-01", "lcl_height_m_agl", "gte", 1350, "REQUIRED", "MAIN", claim,
            {"zh-TW": "雲底高 ≥1350 m（ASL；相機 1230.5 m）＝雲底高於口緣。2 km 的短視線只要雲底"
                      "不壓到相機高度就不會有地形白牆（orographic white-out）。以 LCL 對格點地面的"
                      "高度換算為 ASL 後比較；缺值 propagate unknown。",
             "en": "Cloud base >= 1350 m ASL (camera 1230.5 m): the base sits above the rim. On a "
                   "2 km path the only cloud failure that matters is a deck pressed onto the camera "
                   "(orographic white-out). The LCL is converted from AGL to ASL before comparison; "
                   "a missing cell propagates UNKNOWN.",
             "ja": "雲底 ≥1350 m（ASL、カメラ 1230.5 m）＝雲底が口縁より上。2 km の短い視線では、"
                   "雲底がカメラ高度まで降りる地形性ホワイトアウトだけが問題。LCL は AGL から ASL に"
                   "換算して比較し、欠測は UNKNOWN。"},
            notes=va_note),
        num_cond(
            "C-us-161-P01-02", "visibility", "gte", 3, "REQUIRED", "MAIN", claim,
            {"zh-TW": "能見度 ≥3 km：相機→口緣 1972.2 m（WGS84 Vincenty，Kilauea Overlook OSM "
                      "node 4357413492 → Halemaʻumaʻu node 9488840277）×1.5 餘裕。短視線只需"
                      "「沒有霧擋住」；火山霧（vog）本身會壓低能見度，這正是上限 3 km 而非嚴格"
                      "空品門檻的原因（原則 2＋原則 3）。",
             "en": "Visibility >= 3 km: camera->rim 1972.2 m (WGS84 Vincenty, Kilauea Overlook OSM "
                   "node 4357413492 -> Halemaʻumaʻu node 9488840277) x 1.5 headroom. A short path "
                   "only needs 'no fog in the way'; volcanic vog genuinely lowers visibility, which "
                   "is why the gate is 3 km and not an air-quality limit (P2 + P3).",
             "ja": "視程 ≥3 km：カメラ→口縁 1972.2 m（WGS84 Vincenty、OSM node 4357413492 → "
                   "node 9488840277）×1.5。短い光路は「霧がない」だけで足りる。火山ガス（vog）は"
                   "視程を実際に下げるため、厳しい空気質基準ではなく 3 km を採る（原則2＋原則3）。"}),
        num_cond(
            "C-us-161-P01-03", "precipitation", "lt", 0.5, "REQUIRED", "MAIN", claim,
            {"zh-TW": "降水 <0.5 mm/h：鏡頭上的雨滴與降水柱會糊掉長曝的紅光；此門檻只擋風雨級"
                      "降水，不是一般飄雨。強風另由風速條件處理。",
             "en": "Precipitation < 0.5 mm/h: raindrops on the lens and a rain column smear a long "
                   "exposure of the glow. The gate blocks storm-grade rain only, not drizzle; "
                   "wind is handled separately.",
             "ja": "降水 <0.5 mm/h：レンズの雨滴と降水柱は長時間露光の紅光を潰す。风雨級の降水だけを"
                   "止め、霧雨は通す。強風は別条件で扱う。"}),
        num_cond(
            "C-us-161-P01-04", "wind_speed_10m", "lte", 13.4, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤13.4 m/s（約 30 mph，Beaufort 6/7 界）：陣風把蒸氣柱與火山氣體吹散、"
                      "也讓長曝腳架不穩。原則是「非風暴級風」，不是無風——有風的夜晚紅光往往更立體。",
             "en": "Wind <= 13.4 m/s (~30 mph, the Beaufort 6/7 line): gusts shear the steam-and-gas "
                   "plume apart and shake a long-exposure tripod. The test is 'not storm-force', not "
                   "'calm' - a breezy night often renders the glow more three-dimensional.",
             "ja": "風速 ≤13.4 m/s（約30 mph、Beaufort 6/7 の境界）：突風は蒸気・ガスの柱を吹き流し、"
                   "長秒露光の三脚を揺らす。判定は「风暴级でない」ことで、無風ではない。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["city_night"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "口緣展望台（Kilauea Overlook，OSM node 4357413492，海拔 1230.5 m）望向 1972.2 m 外"
                 "的哈雷茂茂火口，長曝熔岩紅光與蒸氣柱。契約只判讀物理條件：暗空窗、雲底高於相機"
                 "（無地形白牆）、能見度 ≥3 km、非風暴級風雨；刻意不以 PM2.5/AOD 把關——噴發本身"
                 "就會拉高氣膠。噴發狀態與口緣管制請查 USGS HVO 與 NPS 公告（安全 note：SO2/vog "
                 "下風向）。與 us-112 的銀河題材互補而非重複。",
        "en": "From Kilauea Overlook (OSM node 4357413492, 1230.5 m) the 1972.2 m sightline crosses "
              "the caldera to Halemaʻumaʻu; long exposures catch the lava glow and the steam plume. "
              "The contract judges physics only: dark-sky window, cloud base above the camera (no "
              "orographic white-out), visibility >= 3 km, and no storm-force wind or rain. It "
              "deliberately carries NO PM2.5/AOD gate - an eruption raises aerosol on its own. "
              "Eruption status and rim closures: USGS HVO + NPS notices (safety: SO2/vog downwind). "
              "Complements us-112's Milky-Way subject rather than duplicating it.",
        "ja": "口縁展望台（Kilauea Overlook、OSM node 4357413492、標高1230.5 m）から 1972.2 m 先の"
              "ハレマウマウ火口を望み、長時間露光で溶岩の紅光と蒸気柱を捉える。契約は物理条件のみ："
              "暗空の時間窓、カメラより上の雲底（地形性ホワイトアウトなし）、視程 ≥3 km、风暴级でない"
              "風雨。PM2.5/AOD のゲートは意図的に持たない（噴火自体がエアロゾルを上げる）。噴火状況と"
              "口縁規制は USGS HVO と NPS の告知を確認（安全：SO2・vog の風下）。",
    }


# --------------------------------------------------------------------------
# 2. tw-060-P01 雙心石滬 (Qimei) - 97 m from the 頂隙 platform, ~30 m above
# --------------------------------------------------------------------------
def tw_060(doc):
    claim = "tw-060-P01-claim-01"
    tide_note = {
        "zh-TW": "潮汐自理：心形石滬在漲潮時幾乎沒頂（澎湖旅遊網、penghu.info 均載「漲潮時海水沒頂、"
                 "退潮時心形輪廓才完整」）。本系統沒有潮汐模型，契約只判讀天氣與光線；請出發前查"
                 "七美／澎湖潮汐表，選乾潮前後 1–2 小時到場。",
        "en": "Tide is the visitor's responsibility: the heart-shaped weir is almost submerged at high "
              "water (澎湖旅遊網 and penghu.info both note the outline appears only on the ebb). This "
              "system has no tide model; the contract judges weather and light only. Check the Qimei/"
              "Penghu tide table and arrive within 1-2 h of low water.",
        "ja": "潮汐は利用者側の確認事項：双心石滬は満潮時ほぼ水没し、干潮時にのみハート形が現れる"
              "（澎湖旅遊網・penghu.info）。本システムに潮汐モデルはなく、契約は気象と光のみを判定。"
              "七美／澎湖の潮汐表を確認し、干潮前後1〜2時間に合わせてください。",
    }
    conditions = [
        window_cond(
            "C-tw-060-P01-02", "light_window", claim,
            {"zh-TW": "時間窗＝太陽仰角 > −6°（民用日光）。礁盤的玄武岩與海水顏色要在有光時才讀得出來。",
             "en": "Time window = sun elevation > -6 deg (civil daylight). The basalt and the water "
                   "colour on the reef flat are only readable with light.",
             "ja": "時間窓＝太陽高度 > −6°（市民日光）。礁盤の玄武岩と海の色は光がある時だけ読める。"}),
        num_cond(
            "C-tw-060-P01-01", "wind_speed_10m", "lte", 6.0, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤6.0 m/s（Beaufort 4 界）：從 30 m 高的頂隙平台俯瞰 97 m 下方的礁盤，"
                      "4 級以上風速的白沫與碎浪會把石滬的雙心線條吃掉；石滬不是鏡面題材，所以門檻"
                      "比倒影類寬。此條件取代原本無資料源的 water_surface_state。",
             "en": "Wind <= 6.0 m/s (the Beaufort 4 line): from the 頂隙 platform ~30 m above a reef "
                   "flat 97 m away, force-4 whitecaps and broken wash erase the weir's double-heart "
                   "lines. A stone weir is not a mirror subject, so the gate is looser than the "
                   "reflection family's. Replaces the source-less water_surface_state.",
             "ja": "風速 ≤6.0 m/s（Beaufort 4 の境界）：標高30 m の頂隙平台から 97 m 下の礁盤を見下ろす"
                   "と、風力4以上の白波が石滬の双心ラインを消す。石滬は鏡面題材ではないため、倒影系より"
                   "緩い。データ源のない water_surface_state を置き換える。"},
            notes=tide_note),
        num_cond(
            "C-tw-060-P01-03", "precipitation", "lt", 0.5, "REQUIRED", "SHOOT", claim,
            {"zh-TW": "降水 <0.5 mm/h：降雨讓礁盤反光與海水顏色混濁，也妨礙在崖邊的拍攝安全；"
                      "澎湖冬季東北季風的短暫陣雨不影響構圖，故只擋持續性降水。",
             "en": "Precipitation < 0.5 mm/h: rain flattens the reef-flat sheen, muddies the water "
                   "colour and makes the clifftop footing unsafe. The Penghu winter monsoon's brief "
                   "showers do not ruin the composition, so only sustained rain is blocked.",
             "ja": "降水 <0.5 mm/h：雨は礁盤の照り返しと海色を濁し、崖上の足場も危険にする。澎湖の冬の"
                   "東北季節風による短い通り雨は構図を壊さないため、持続性のある降水のみ止める。"}),
        num_cond(
            "C-tw-060-P01-04", "visibility", "gte", 2, "REQUIRED", "MAIN", claim,
            {"zh-TW": "能見度 ≥2 km：被攝體僅 97 m（觀景台 23.2194319,119.4465494 → 石滬 "
                      "23.2202075,119.4469833），2 km 遠大於此距離，只作為「沒有霧／海面霾」的"
                      "最低保證，不對 97 m 的近景施加空品壓力（原則 2）。",
             "en": "Visibility >= 2 km: the subject is only 97 m away (platform 23.2194319,119.4465494 "
                   "-> weir 23.2202075,119.4469833). 2 km is far beyond that and only certifies "
                   "'no fog or sea haze', never an air-quality demand on a 97 m foreground (P2).",
             "ja": "視程 ≥2 km：被写体はわずか 97 m（展望台 23.2194319,119.4465494 → 石滬 "
                   "23.2202075,119.4469833）。2 km はそれを大きく上回り、「霧・海上の霾がない」こと"
                   "だけを保証する（原則2）。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["civil_daylight"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "七美東湖村頂隙海崖上的雙心石滬：兩座心形石滬相連臥於礁盤，是澎湖保存最完整的石滬之一。"
                 "最佳視角在崖上觀景台俯瞰（距石滬約 97 m、落差約 30 m）。契約判讀光線與海況"
                 "（風速 ≤6 m/s、降水、能見度）；石滬完整與否由潮汐決定，請自行查潮汐表。",
        "en": "The double-heart stone weir below the 頂隙 cliff in Qimei's Donghu village: two "
              "heart-shaped weirs joined on the reef flat, one of Penghu's best-preserved. The "
              "classic view looks down from the clifftop platform (~97 m out, ~30 m above). The "
              "contract judges light and sea state (wind <= 6 m/s, rain, visibility); whether the "
              "full shape is exposed is decided by the tide - check the tide table.",
        "ja": "七美・東湖村の頂隙海崖下にある双心石滬。ハート形の石滬が二つ連なって礁盤に横たわり、"
              "澎湖で最も保存状態の良い石滬の一つ。定番は崖上の展望台からの俯瞰（約97 m、比高約30 m）。"
              "契約は光と海況（風速 ≤6 m/s、降水、視程）を判定し、完全な形が出るかは潮汐次第"
              "（潮汐表を確認）。",
    }


# --------------------------------------------------------------------------
# 3. tw-059-P01 奎壁山摩西分海 (Husi) - 500 m causeway, 0.43 km to 赤嶼
# --------------------------------------------------------------------------
def tw_059(doc):
    claim = "tw-059-P01-claim-01"
    tide_note = {
        "zh-TW": "潮汐安全自理：奎壁山→赤嶼的玄武岩礫石步道長約 500 m，只在退潮時露出；漲潮時海水"
                 "會從赤嶼兩側夾擊形成激流，曾發生溺斃事故。本系統沒有潮汐模型，契約只判讀天氣"
                 "與光線；請查澎湖潮汐表並遵守現場公告，勿憑目測通行。",
        "en": "Tide and safety are the visitor's responsibility: the ~500 m basalt-gravel causeway to "
              "赤嶼 is exposed only at low water, and the rising tide converges from both sides of the "
              "islet into a rip that has killed people. This system has no tide model; the contract "
              "judges weather and light only. Read the Penghu tide table, obey on-site notices, and "
              "never judge by eye.",
        "ja": "潮汐と安全は利用者側の確認事項：奎壁山→赤嶼の玄武岩礫道は約500 m で干潮時のみ露出し、"
              "満潮時は赤嶼の両側から潮が押し寄せて激流となり、死亡事故も起きている。本システムに"
              "潮汐モデルはなく、契約は気象と光のみを判定。澎湖の潮汐表と現地告知に従い、目測で"
              "判断しないこと。",
    }
    conditions = [
        window_cond(
            "C-tw-059-P01-02", "light_window", claim,
            {"zh-TW": "時間窗＝太陽仰角 > −6°（民用日光）。分海步道與潮間帶的層次需要低角度日照才"
                      "讀得出來。",
             "en": "Time window = sun elevation > -6 deg (civil daylight). The parting causeway and the "
                   "intertidal shelves need low-angle light to read.",
             "ja": "時間窓＝太陽高度 > −6°（市民日光）。分海の歩道と潮間帯の階調は低角の光でこそ"
                   "読める。"}),
        num_cond(
            "C-tw-059-P01-01", "wind_speed_10m", "lte", 10.0, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤10.0 m/s（Beaufort 5–6 界）：步道全長約 500 m、相機到赤嶼約 0.43 km，"
                      "S 形礫石脊要在沒有大片碎浪覆蓋時才成形；10 m/s 以上浪花跨過步道，畫面上只剩"
                      "白沫且通行危險。此條件取代原本無資料源的 water_surface_state。",
             "en": "Wind <= 10.0 m/s (Beaufort 5-6 line): the causeway runs ~500 m and the camera sits "
                   "~0.43 km from 赤嶼; the S-shaped gravel ridge only reads when broken swell is not "
                   "washing across it. Above 10 m/s spray crosses the path (white mush in frame, "
                   "unsafe to walk). Replaces the source-less water_surface_state.",
             "ja": "風速 ≤10.0 m/s（Beaufort 5–6 の境界）：歩道は約500 m、カメラから赤嶼まで約0.43 km。"
                   "S字の礫の尾根は砕波が覆わない時にだけ形になる。10 m/s 以上では波しぶきが歩道を"
                   "越え、画面は白い泡だけになり通行も危険。データ源のない water_surface_state を"
                   "置き換える。"},
            notes=tide_note),
        num_cond(
            "C-tw-059-P01-03", "precipitation", "lt", 1.0, "REQUIRED", "SHOOT", claim,
            {"zh-TW": "降水 <1.0 mm/h：此題材是「陸連島與潮間帶」的廣角地景，短暫陣雨不破壞構圖，"
                      "但持續降雨會讓礫石步道濕滑難行且海色全灰；門檻刻意比近景題材寬。",
             "en": "Precipitation < 1.0 mm/h: this is a wide landform-and-intertidal subject; a passing "
                   "shower does not break the composition, but sustained rain greys the sea and makes "
                   "the gravel path slippery. Deliberately looser than the close-range subjects.",
             "ja": "降水 <1.0 mm/h：陸連島と潮間帯の広角景観題材で、通り雨は構図を壊さないが、"
                   "持続的な雨は海を灰色にし礫道を滑らかにする。近景題材より意図的に緩い。"}),
        num_cond(
            "C-tw-059-P01-04", "visibility", "gte", 5, "REQUIRED", "MAIN", claim,
            {"zh-TW": "能見度 ≥5 km：雖然赤嶼僅在 0.43 km 外，但這個構圖的價值在「步道＋赤嶼＋澎湖"
                      "海岸線／水平線」的層次；5 km 是讓遠景島嶼仍可辨識的下限，同時只宣稱"
                      "「沒有霧」，不對空品加嚴（原則 2）。",
             "en": "Visibility >= 5 km: 赤嶼 is only 0.43 km away, but the composition's value is the "
                   "layering of path + islet + Penghu coastline/horizon; 5 km is the floor at which "
                   "the far islets stay legible. It certifies 'no fog' only, with no air-quality "
                   "tightening (P2).",
             "ja": "視程 ≥5 km：赤嶼はわずか 0.43 km だが、この構図の価値は「歩道＋赤嶼＋澎湖の海岸線"
                   "／水平線」の重なりにある。5 km は遠方の島が識別できる下限で、「霧がない」ことだけ"
                   "を主張する（原則2）。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["civil_daylight"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "奎壁山與東側赤嶼之間約 500 m 的玄武岩礫石步道，退潮時浮現如摩西分海，是澎湖舊八景"
                 "「奎壁聯輝」所在。契約判讀風速（≤10 m/s）、降水、能見度與光窗；步道是否露出由潮汐"
                 "決定，漲潮激流危險，請查潮汐表並遵守現場公告。",
        "en": "A ~500 m basalt-gravel causeway links 奎壁山 to the islet 赤嶼 and appears at low water "
              "like the parting of the sea - the old Penghu八景 '奎壁聯輝' site. The contract judges "
              "wind (<= 10 m/s), rain, visibility and light; whether the path is exposed is decided by "
              "the tide, and the rising-tide rip is lethal - read the tide table and the on-site notices.",
        "ja": "奎壁山と東側の赤嶼を結ぶ約500 m の玄武岩礫道は、干潮時にモーゼの分海のように現れる。"
              "澎湖旧八景「奎壁聯輝」の地。契約は風速（≤10 m/s）、降水、視程、光の窓を判定し、歩道の"
              "露出は潮汐次第。満潮の激流は危険なので潮汐表と現地告知に従うこと。",
    }


# --------------------------------------------------------------------------
# 4. tw-078-P01 建功嶼 (Kinmen) - 500 m slab path, 0.46 km, golden hour
# --------------------------------------------------------------------------
def tw_078(doc):
    claim = "tw-078-P01-claim-01"
    tide_note = {
        "zh-TW": "潮汐與開放自理：連接本島與建功嶼的石板道約 500 m，只在退潮時浮現，金門縣政府依"
                 "潮汐每日公告建議登島時段（通常僅乾潮前後一小時）。本系統沒有潮汐模型，契約只判讀"
                 "天氣與光線；請查金門觀光旅遊網潮汐表並遵守現場管制。",
        "en": "Tide and access are the visitor's responsibility: the ~500 m slab path to 建功嶼 surfaces "
              "only on the ebb, and the Kinmen county government publishes a daily recommended landing "
              "window (usually about an hour around low water). This system has no tide model; the "
              "contract judges weather and light only. Check the Kinmen tourism tide table and obey "
              "on-site control.",
        "ja": "潮汐と立入は利用者側の確認事項：本島と建功嶼を結ぶ約500 m の石板道は干潮時のみ浮かび"
              "上がり、金門県政府が潮汐に基づく毎日の渡島推奨時間（通常は干潮前後1時間）を公告する。"
              "本システムに潮汐モデルはなく、契約は気象と光のみを判定。金門観光旅遊網の潮汐表と現地"
              "規制に従うこと。",
    }
    conditions = [
        window_cond(
            "C-tw-078-P01-02", "golden_hour_window", claim,
            {"zh-TW": "時間窗＝太陽高度 +6°～−6°（金色時刻）。建功嶼的招牌畫面是夕陽把潮間帶與"
                      "「牡蠣人」裝置染成金紅；正午硬光下濕地反光變成一片死白。",
             "en": "Time window = sun elevation between +6 and -6 deg (golden hour). The signature frame "
                   "is the setting sun turning the tidal flat and the 'oyster-man' sculptures gold-red; "
                   "at midday the wet flat blows out to flat white.",
             "ja": "時間窓＝太陽高度 +6〜−6°（ゴールデンアワー）。定番は夕日が潮間帯と「牡蠣人」"
                   "オブジェを金紅色に染める瞬間。正午の硬い光では湿った干潟が白飛びする。"}),
        num_cond(
            "C-tw-078-P01-01", "wind_speed_10m", "lte", 7.0, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤7.0 m/s（Beaufort 4 界）：相機到建功嶼約 0.46 km，石板道兩側的濕泥與"
                      "淺水是畫面的一半；4 級以上風把這層鏡面打碎，牡蠣人的倒影消失。此條件取代原本"
                      "無資料源的 water_surface_state。",
             "en": "Wind <= 7.0 m/s (the Beaufort 4 line): the islet is ~0.46 km out and the wet mud and "
                   "shallow water flanking the slab path are half the picture; force-4 wind shatters "
                   "that sheen and the sculptures lose their reflections. Replaces the source-less "
                   "water_surface_state.",
             "ja": "風速 ≤7.0 m/s（Beaufort 4 の境界）：建功嶼まで約0.46 km、石板道両側の湿った泥と浅水"
                   "が画面の半分を占める。風力4以上でこの鏡面が砕け、牡蠣人の反射が消える。データ源の"
                   "ない water_surface_state を置き換える。"},
            notes=tide_note),
        num_cond(
            "C-tw-078-P01-03", "precipitation", "lt", 0.2, "REQUIRED", "SHOOT", claim,
            {"zh-TW": "降水 <0.2 mm/h：這個題材靠濕泥的鏡面反射，雨滴會在泥面上打出麻點、也讓石板道"
                      "溼滑；0.2 mm/h 是「雨滴可辨」的界線，比 tw-060/tw-059 的廣角地景嚴格。",
             "en": "Precipitation < 0.2 mm/h: the subject lives on the wet-mud specular, and raindrops "
                   "pit that surface while making the slabs treacherous. 0.2 mm/h is the 'visible "
                   "raindrop' line - stricter than the wide-landform tw-060/tw-059 pair.",
             "ja": "降水 <0.2 mm/h：湿った泥の鏡面反射が主題で、雨粒は泥面に点穴を開け石板道も滑る。"
                   "0.2 mm/h は「雨粒が判別できる」境界で、広角地景の tw-060/tw-059 より厳しい。"}),
        num_cond(
            "C-tw-078-P01-04", "visibility", "gte", 4, "REQUIRED", "MAIN", claim,
            {"zh-TW": "能見度 ≥4 km：被攝體 0.46 km，但構圖含浯江溪口與對岸廈門方向的水平線；"
                      "4 km 讓島影與遠岸仍分離，同時只宣稱「沒有霧／霾」，不對近景加空品門檻。",
             "en": "Visibility >= 4 km: the subject is 0.46 km out, but the frame includes the 浯江溪 "
                   "mouth and the horizon toward Xiamen; 4 km keeps the islet silhouette separate from "
                   "the far shore while claiming only 'no fog/haze'.",
             "ja": "視程 ≥4 km：被写体は 0.46 km だが、構図には浯江溪の河口と対岸・廈門方向の水平線が"
                   "入る。4 km で島影と遠岸が分離し、「霧・霾がない」ことだけを主張する。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["golden_hour"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "金門金城鎮浯江溪口的建功嶼：一條約 500 m 的石板道在退潮時浮現，被稱為金門版摩西分海，"
                 "兩側「牡蠣人」裝置藝術與夕陽是招牌構圖。契約判讀金色時刻、風速（≤7 m/s）、降水與"
                 "能見度；登島時段由潮汐與縣府公告決定，請自行查表。",
        "en": "建功嶼 sits at the mouth of the 浯江溪 in Kinmen's Jincheng township: a ~500 m slab path "
              "surfaces on the ebb (Kinmen's own 'parting of the sea'), with the 'oyster-man' "
              "sculptures and the setting sun as the signature frame. The contract judges golden hour, "
              "wind (<= 7 m/s), rain and visibility; the landing window is set by the tide and the "
              "county's daily notice.",
        "ja": "金門・金城鎮の浯江溪河口にある建功嶼。約500 m の石板道が干潮時に浮かび上がり「金門版"
              "モーゼ分海」と呼ばれる。両側の「牡蠣人」オブジェと夕日が定番構図。契約はゴールデン"
              "アワー、風速（≤7 m/s）、降水、視程を判定し、渡島時間は潮汐と県公告で決まる。",
    }


# --------------------------------------------------------------------------
# 5. tw-026-P03 井仔腳瓦盤鹽田 (Tainan) - NOT tidal: managed brine pans
# --------------------------------------------------------------------------
def tw_026(doc):
    claim = "tw-026-P03-claim-01"
    op_note = {
        "zh-TW": "水面由營運單位管理：井仔腳瓦盤鹽田的鹽池注水、放乾與結晶由營運團隊（台灣守護文創）"
                 "依曬鹽作業決定，不是潮汐也不是降雨。本契約只判讀「池面有沒有被風吹皺」；出發前"
                 "請洽園區確認當日鹽池是否注水（06-7861629）。此點與潮汐無關——原契約把它標成"
                 "「潮汐決定型」是語意錯誤。",
        "en": "The water is operator-managed: the brine pans at 井仔腳 are filled, drained and cropped "
              "by the operating team (台灣守護文創) as part of the salt-making cycle, not by the tide "
              "or by rain. This contract only judges whether the pan surface is wind-ruffled. Confirm "
              "the day's pan water with the site (06-7861629). Nothing here is tidal - labelling this "
              "point 'tide-decided' was a semantic error in the old contract.",
        "ja": "水面は運営者管理：井仔腳瓦盤塩田の塩池の注水・排水・結晶は運営チーム（台湾守護文創）が"
              "製塩工程として決めるもので、潮汐でも降雨でもない。本契約は「池面が風で波立っていない"
              "か」だけを判定する。当日の注水状況は現地（06-7861629）に確認。潮汐とは無関係で、旧契約"
              "の「潮汐決定型」は意味の誤り。",
    }
    conditions = [
        window_cond(
            "C-tw-026-P03-LW1", "light_window", claim,
            {"zh-TW": "時間窗＝太陽仰角 > −6°（民用日光）。瓦盤鹽田的馬賽克紋理與鹽堆要在有光時才"
                      "有層次；夜間只剩反光。此窗沿用 CL-DATA-19 全面稽查加入的 civil light_window，"
                      "本契約只改寫理由、未改動窗的定義。",
             "en": "Time window = sun elevation > -6 deg (civil daylight). The tile mosaic and the salt "
                   "heaps only read with light; at night the pan is just a specular sheet. This is the "
                   "civil light_window the CL-DATA-19 sweep introduced (CL-DATA-19 marker retained); "
                   "only the rationale was rewritten here, not the window definition.",
             "ja": "時間窓＝太陽高度 > −6°（市民日光）。瓦盤塩田のモザイク模様と塩の山は光がある時だけ"
                   "階調が出る。CL-DATA-19 全面監査で追加された civil light_window をそのまま使い、"
                   "本契約では理由のみを書き換えた。"},
            notes={
                "zh-TW": "CL-DATA-19 全面稽查保留：本時間窗即該波次加入的 civil light_window"
                         "（太陽仰角 > −6°），定義未變；2026-12-02 CL-P1-NOSOURCE 只改寫理由。",
                "en": "CL-DATA-19 sweep retained: this window IS the civil light_window that wave "
                      "added (sun elevation > -6 deg), definition unchanged; the 2026-12-02 "
                      "CL-P1-NOSOURCE ruling rewrote the rationale only.",
                "ja": "CL-DATA-19 全面監査を維持：本時間窓はその波次で追加された civil light_window"
                      "（太陽高度 > −6°）そのもので、定義は不変。2026-12-02 CL-P1-NOSOURCE は理由のみ"
                      "書き換えた。",
            }),
        num_cond(
            "C-tw-026-P03-01", "wind_speed_10m", "lte", 2.0, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤2.0 m/s：鹽池水深僅數公分，2 m/s 左右就開始出現毛細波，倒影由「鏡面」"
                      "變成「碎光」。這是唯一會摧毀井仔腳鏡面的氣象變數（池水由營運單位管理，非潮汐）。"
                      "此條件保留，取代原本無資料源的 water_surface_state 成為水面判據。",
             "en": "Wind <= 2.0 m/s: the pans hold only a few centimetres of brine, so capillary waves "
                   "start at about 2 m/s and the reflection goes from mirror to broken glitter. Wind "
                   "is the only weather variable that destroys the 井仔腳 mirror (the water is "
                   "operator-managed, not tidal). This gate replaces the source-less "
                   "water_surface_state as the surface criterion.",
             "ja": "風速 ≤2.0 m/s：塩池の水深は数cm しかなく、2 m/s 前後で毛細波が立ち、反射が鏡面から"
                   "砕けた光になる。井仔腳の鏡面を壊す唯一の気象変数（池水は運営者管理で潮汐ではない）。"
                   "データ源のない water_surface_state に代わる水面判据。"},
            notes=op_note),
        num_cond(
            "C-tw-026-P03-03", "precipitation", "lt", 0.2, "REQUIRED", "SHOOT", claim,
            {"zh-TW": "降水 <0.2 mm/h：雨滴在數公分深的鹽池上會打出環狀漣漪，直接破壞鏡面；同時鹽田"
                      "遇雨會暫停曬鹽作業。0.2 mm/h 為「雨滴可辨」界線。",
             "en": "Precipitation < 0.2 mm/h: a raindrop on a few centimetres of brine makes a ring "
                   "ripple that ruins the mirror, and the salt works stop cropping in rain. 0.2 mm/h "
                   "is the 'visible raindrop' line.",
             "ja": "降水 <0.2 mm/h：数cm の塩水に雨粒が落ちると環状の波紋が鏡面を壊し、製塩作業も"
                   "止まる。0.2 mm/h は「雨粒が判別できる」境界。"}),
        num_cond(
            "C-tw-026-P03-04", "cloud_cover_total", "between", [20, 60], "QUALITY", "BONUS", claim,
            {"zh-TW": "總雲量 20–60%（加分項）：晚霞要在鹽池裡成對稱構圖，全晴只有單色漸層、全陰沒有"
                      "色彩；不否決，只影響推薦分數。",
             "en": "Total cloud 20-60% (bonus): the afterglow needs clouds for a symmetric reflection in "
                   "the pan; clear gives a single gradient, overcast gives no colour. Not a veto - it "
                   "only moves the score.",
             "ja": "全雲量 20–60%（加点）：塩池に対称な残照を映すには雲が要る。快晴では単色の階調、"
                   "全曇では色がない。否決せずスコアのみに影響。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["civil_daylight"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "北門井仔腳瓦盤鹽田：厚約 6 mm 的瓦缸片鋪成的鹽池，夕陽把晚霞倒映在鹽田水面，"
                 "曾獲 2021 亞太旅行協會金獎。契約判讀風速（≤2 m/s，鹽池唯一的鏡面殺手）、降水與"
                 "光線，總雲量為加分項；池面注水由營運單位決定（非潮汐），請出發前確認。",
        "en": "The 井仔腳 tile-pan salt field at Beimen: pans paved with ~6 mm sherds, where the sunset "
              "mirrors in the brine - a 2021 PATA Gold Award image. The contract judges wind (<= 2 m/s, "
              "the one mirror-killer here), rain and light, with cloud as a bonus. Pan water is set by "
              "the operator (not the tide); confirm before travelling.",
        "ja": "北門・井仔腳瓦盤塩田：厚さ約6 mm の瓦片を敷いた塩池に夕焼けが映り込む、2021年アジア"
              "太平洋旅行協会金賞の景。契約は風速（≤2 m/s、鏡面を壊す唯一の要因）、降水、光を判定し"
              "全雲量は加点。池の注水は運営者判断（潮汐ではない）なので事前確認を。",
    }


# --------------------------------------------------------------------------
# 6. tw-015-P02 高美濕地 (Taichung) - water film, dusk golden hour
# --------------------------------------------------------------------------
def tw_015(doc):
    claim = "tw-015-P02-claim-01"
    tide_note = {
        "zh-TW": "潮汐與開放自理：高美濕地木棧道依潮汐推算開放時間——漲潮前 1.5 小時（大潮前 2 小時）"
                 "封閉，退潮後 1.5 小時（大潮後 2 小時）重開，日落後全面禁止進入。官方「天空之鏡」"
                 "預測指木棧道在下午 4 點後仍開放、且正在退潮的傍晚。本系統沒有潮汐模型，契約只判讀"
                 "天氣與光線；請查臺中市海岸資源漁業發展所公告的潮汐時間。",
        "en": "Tide and access are the visitor's responsibility: the Gaomei boardwalk opens and closes "
              "on the tide - it shuts 1.5 h before high water (2 h on spring tides) and reopens 1.5 h "
              "after (2 h on springs), and the reserve is closed entirely after sunset. The official "
              "'sky mirror' prediction means the boardwalk is still open after 16:00 while the tide is "
              "ebbing. This system has no tide model; the contract judges weather and light only - "
              "check the Taichung coastal fisheries office tide times.",
        "ja": "潮汐と立入は利用者側の確認事項：高美湿湿地の木道は満潮1.5時間前（大潮2時間前）に閉鎖、"
              "満潮1.5時間後（大潮2時間後）に再開、日没後は全面立入禁止。公式の「天空の鏡」予測は"
              "16時以降も木道が開いており、かつ潮が引きつつある夕方を指す。本システムに潮汐モデルは"
              "なく、契約は気象と光のみを判定。台中市海岸資源漁業発展所の潮汐時間を確認すること。",
    }
    conditions = [
        window_cond(
            "C-tw-015-P02-LW1", "golden_hour_window", claim,
            {"zh-TW": "時間窗＝太陽高度 +6°～−6°（金色時刻，取黃昏側）。官方天空之鏡是「退潮中的"
                      "傍晚」現象：水面映的是晚霞，不是正午的藍天；且日落後保護區禁止進入，晚於此窗"
                      "的時段本來就拍不到。",
             "en": "Time window = sun elevation between +6 and -6 deg (golden hour, dusk side). The "
                   "official sky mirror is an 'ebbing-tide evening' phenomenon: the film mirrors the "
                   "afterglow, not a noon sky, and the reserve is closed after sunset, so hours past "
                   "this window are unshootable anyway.",
             "ja": "時間窓＝太陽高度 +6〜−6°（ゴールデンアワー、夕方側）。公式の天空の鏡は「引き潮の"
                   "夕方」現象で、水面は残照を映す。日没後は保護区立入禁止のため、それ以降は撮影"
                   "できない。"},
            phase="dusk", notes=tide_note),
        num_cond(
            "C-tw-015-P02-01", "wind_speed_10m", "lte", 2.5, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤2.5 m/s：高美的鏡面是退潮後留在泥灘上 2–3 cm 的水膜，比湖泊淺得多，"
                      "毛細波在約 2.5 m/s 就起；一般倒影契約的 3.0 m/s「可拍」上限對這種薄水膜太鬆。"
                      "此條件取代原本無資料源的 water_surface_state。",
             "en": "Wind <= 2.5 m/s: Gaomei's mirror is a 2-3 cm film left on the mudflat by the ebb, far "
                   "shallower than a lake, so capillary waves start by ~2.5 m/s. The generic 3.0 m/s "
                   "'shootable' bound of the reflection family is too loose for a film this thin. "
                   "Replaces the source-less water_surface_state.",
             "ja": "風速 ≤2.5 m/s：高美の鏡面は引き潮後に泥灘に残る2〜3 cm の水膜で、湖よりずっと浅く、"
                   "約2.5 m/s で毛細波が立つ。汎用の3.0 m/s「可拍」上限では薄い水膜に緩すぎる。"
                   "データ源のない water_surface_state を置き換える。"}),
        num_cond(
            "C-tw-015-P02-03", "precipitation", "lt", 0.2, "REQUIRED", "MAIN", claim,
            {"zh-TW": "降水 <0.2 mm/h：薄水膜上的一滴雨就是一個同心圓，整片鏡面立刻失效；0.2 mm/h "
                      "為「雨滴可辨」界線。",
             "en": "Precipitation < 0.2 mm/h: one raindrop on a thin film draws a concentric ring and the "
                   "whole mirror is gone; 0.2 mm/h is the 'visible raindrop' line.",
             "ja": "降水 <0.2 mm/h：薄い水膜では雨粒一つが同心円を描き、鏡面全体が失われる。0.2 mm/h は"
                   "「雨粒が判別できる」境界。"}),
        num_cond(
            "C-tw-015-P02-04", "cloud_cover_total", "between", [20, 60], "QUALITY", "BONUS", claim,
            {"zh-TW": "總雲量 20–60%（加分項）：天空之鏡的主體是「雲與霞的對稱倒影」；全晴只剩單色"
                      "漸層，全陰沒有顏色。不否決。",
             "en": "Total cloud 20-60% (bonus): the subject is the symmetric reflection of cloud and "
                   "afterglow; clear leaves a single gradient, overcast leaves no colour. Not a veto.",
             "ja": "全雲量 20–60%（加点）：主題は雲と残照の対称な反射。快晴では単色、全曇では色がない。"
                   "否決はしない。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["golden_hour"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "台中清水高美濕地：退潮後泥灘上留下一層 2–3 cm 的水膜，傍晚把晚霞映成「天空之鏡」。"
                 "契約判讀金色時刻（黃昏側）、風速（≤2.5 m/s）、降水，總雲量為加分項；木棧道依潮汐"
                 "開放、日落後禁止進入，請自行查臺中市公告的潮汐時間。",
        "en": "Gaomei Wetlands, Taichung: the ebb leaves a 2-3 cm film on the mudflat that mirrors the "
              "afterglow as a 'sky mirror' at dusk. The contract judges golden hour (dusk side), wind "
              "(<= 2.5 m/s) and rain, with cloud as a bonus. The boardwalk opens and closes on the tide "
              "and the reserve closes after sunset - check Taichung's published tide times.",
        "ja": "台中・清水の高美湿地：引き潮後の泥灘に残る2〜3 cm の水膜が、夕方に残照を映して"
              "「天空の鏡」になる。契約はゴールデンアワー（夕方側）、風速（≤2.5 m/s）、降水を判定し"
              "全雲量は加点。木道は潮汐で開閉し日没後は立入禁止。台中市公告の潮汐時間を確認。",
    }


# --------------------------------------------------------------------------
# 7. jp-051-P01 嚴島神社大鳥居 (Miyajima) - 215.1 m camera->O-torii (WGS84)
# --------------------------------------------------------------------------
def jp_051(doc):
    claim = "jp-051-P01-claim-01"
    tide_note = {
        "zh-TW": "潮位自理：大鳥居立在社殿前的海中，任何潮位都看得見——差別在「浮在海面」"
                 "（潮位 >250 cm）或「可走到柱腳」（<100 cm）。本系統沒有潮汐模型，契約只判讀天氣"
                 "與光線；請查宮島觀光協會潮汐表決定想要的畫面。",
        "en": "Tide level is the visitor's responsibility: the torii stands in the sea in front of the "
              "shrine and is visible at every tide - what changes is whether it floats (above 250 cm) "
              "or can be approached on foot (below 100 cm). This system has no tide model; the "
              "contract judges weather and light only - read the Miyajima tourism tide table for the "
              "frame you want.",
        "ja": "潮位は利用者側の確認事項：大鳥居は社殿前の海に立ち、どの潮位でも見える。変わるのは"
              "「海に浮かぶ」（潮位250 cm 超）か「柱元まで歩ける」（100 cm 未満）か。本システムに潮汐"
              "モデルはなく、契約は気象と光のみを判定。宮島観光協会の潮汐表で狙う画を決めること。",
    }
    conditions = [
        window_cond(
            "C-jp-051-P01-LW1", "light_window", claim,
            {"zh-TW": "時間窗＝太陽仰角 > −6°（民用日光）。朱漆鳥居與海面的對比要在有光時才成立；"
                      "夜間打燈是另一種題材。",
             "en": "Time window = sun elevation > -6 deg (civil daylight). The vermilion torii against "
                   "the sea needs light; the night illumination is a different subject.",
             "ja": "時間窓＝太陽高度 > −6°（市民日光）。朱塗りの鳥居と海面の対比は光がある時だけ成立。"
                   "夜間ライトアップは別題材。"}),
        num_cond(
            "C-jp-051-P01-01", "wind_speed_10m", "lte", 4.0, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤4.0 m/s：相機到鳥居 215 m（WGS84；鳥居立於社殿前的海面上），御笠浜的淺水要成鏡面"
                      "才拍得到鳥居倒影；瀨戶內海午後的 4 m/s 以上風會把淺水打成碎光。此條件取代原本"
                      "無資料源的 water_surface_state。",
             "en": "Wind <= 4.0 m/s: the torii is 215 m from the shrine-area camera point, and the shallows off "
                   "御笠浜 must go glassy for the reflection. Seto Inland Sea afternoon wind above "
                   "4 m/s turns those shallows into broken glitter. Replaces the source-less "
                   "water_surface_state.",
             "ja": "風速 ≤4.0 m/s：鳥居はカメラから 215 m（WGS84）先にあり、御笠浜の浅瀬が鏡にならないと反射が"
                   "撮れない。瀬戸内海の午後の4 m/s 以上の風は浅瀬を砕けた光にする。データ源のない"
                   "water_surface_state を置き換える。"},
            notes=tide_note),
        num_cond(
            "C-jp-051-P01-03", "precipitation", "lt", 0.5, "REQUIRED", "MAIN", claim,
            {"zh-TW": "降水 <0.5 mm/h：雨滴在淺水上打出麻點，遠看整片倒影糊掉；同時海風"
                      "帶雨會直接打在鏡頭。",
             "en": "Precipitation < 0.5 mm/h: raindrops pit the shallows and the whole "
                   "reflection smears; sea wind also drives the rain onto the lens.",
             "ja": "降水 <0.5 mm/h：浅瀬に雨粒が点穴を開け、反射全体がぼやける。海風の雨は"
                   "レンズにも直接当たる。"}),
        num_cond(
            "C-jp-051-P01-05", "visibility", "gte", 4, "REQUIRED", "MAIN", claim,
            {"zh-TW": "能見度 ≥4 km：被攝體 215 m，但構圖含社殿迴廊、御笠浜與背後的弥山；4 km 讓"
                      "山影與水平線仍分離，只宣稱「沒有霧」，不對近景加空品門檻（原則 2）。",
             "en": "Visibility >= 4 km: the subject is 215 m away, but the frame carries the shrine "
                   "corridor, 御笠浜 and 弥山 behind it; 4 km keeps the mountain and horizon separate "
                   "while claiming only 'no fog' (P2).",
             "ja": "視程 ≥4 km：被写体は215 m だが、構図には社殿回廊・御笠浜・背後の弥山が入る。4 km で"
                   "山影と水平線が分離し、「霧がない」ことだけを主張する（原則2）。"}),
        num_cond(
            "C-jp-051-P01-04", "cloud_cover_total", "between", [20, 60], "QUALITY", "BONUS", claim,
            {"zh-TW": "總雲量 20–60%（加分項）：雲與霞映在淺水上形成對稱構圖，是倒影題材的加分主體；"
                      "不否決。",
             "en": "Total cloud 20-60% (bonus): cloud and afterglow mirrored in the shallows are the "
                   "bonus core of the shot. Not a veto.",
             "ja": "全雲量 20–60%（加点）：浅瀬に映る雲と残照の対称構図が加点の中心。否決はしない。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["civil_daylight"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "宮島嚴島神社大鳥居：立在社殿前海面上的朱漆木造鳥居，滿潮時浮於海面、乾潮時可"
                 "走到柱腳。契約判讀光線、風速（≤4 m/s，御笠浜淺水成鏡的界線）、降水與能見度，"
                 "總雲量為加分項；潮位決定的是「浮著」還是「走得過去」，請自行查潮汐表。",
        "en": "The great torii of Itsukushima Shrine on Miyajima stands in the sea in front of the shrine "
              "hall: it floats at high water and can be walked to at low. The contract judges light, "
              "wind (<= 4 m/s, where the 御笠浜 shallows stop being glassy), rain and visibility, with "
              "cloud as a bonus. The tide decides 'floating' vs 'walkable' - read the tide table.",
        "ja": "宮島・厳島神社の大鳥居：社殿前の海に立つ朱塗りの木造鳥居で、満潮時は海に浮かび"
              "干潮時は柱元まで歩ける。契約は光、風速（≤4 m/s、御笠浜の浅瀬が鏡になる境界）、降水、"
              "視程を判定し全雲量は加点。潮位が「浮かぶ／歩ける」を決めるので潮汐表を確認。",
    }


# --------------------------------------------------------------------------
# 8. jp-078-P01 父母ヶ浜 (Kagawa) - tide-pool mirror, tightest wind gate
# --------------------------------------------------------------------------
def jp_078(doc):
    claim = "jp-078-P01-claim-01"
    tide_note = {
        "zh-TW": "潮汐自理：父母ヶ浜的「鏡」是乾潮時留在沙灘上的潮池，滿潮前後約 3 小時乾潟不會出現"
                 "（三豊市觀光交流局）。最理想的畫面是乾潮與日落前後 30 分鐘重疊。本系統沒有潮汐"
                 "模型，契約只判讀天氣與光線；請查三豊市公告的年度可拍時段表。",
        "en": "Tide is the visitor's responsibility: Fumotohama's mirror is the tide pool left on the "
              "sand at low water, and no tidal flat appears within about 3 h either side of high water "
              "(Mitoyo tourism bureau). The ideal frame is low water overlapping the 30 min around "
              "sunset. This system has no tide model; the contract judges weather and light only - "
              "check Mitoyo's published shooting-calendar.",
        "ja": "潮汐は利用者側の確認事項：父母ヶ浜の「鏡」は干潮時に砂浜に残る潮だまりで、満潮前後"
              "約3時間は干潟が現れない（三豊市観光交流局）。理想は干潮と日没前後30分の重なり。"
              "本システムに潮汐モデルはなく、契約は気象と光のみを判定。三豊市の年間撮影カレンダーを"
              "確認すること。",
    }
    conditions = [
        window_cond(
            "C-jp-078-P01-LW1", "light_window", claim,
            {"zh-TW": "時間窗＝太陽仰角 > −6°（民用日光）。潮池要映出天空與人影，需要斜射的日光；"
                      "夜間雖有倒影但主體（沙灘紋理）消失。",
             "en": "Time window = sun elevation > -6 deg (civil daylight). The tide pool mirrors sky and "
                   "people best in raking light; at night the reflection survives but the sand "
                   "texture - half the subject - does not.",
             "ja": "時間窓＝太陽高度 > −6°（市民日光）。潮だまりが空と人影を映すには斜光が要る。夜間は"
                   "反射は残っても砂浜のテクスチャ（主題の半分）が消える。"}),
        num_cond(
            "C-jp-078-P01-01", "wind_speed_10m", "lte", 2.0, "REQUIRED", "MAIN", claim,
            {"zh-TW": "風速 ≤2.0 m/s（REQUIRED）：門檻取證據給的斷點，不是更嚴的整數——現地指南："
                      "風速 1.0 m/s 以下為理想、超過 2 m/s 鏡面反射消失（香川在地攝影指南）。"
                      "1.5 m/s 當 REQUIRED 時，168 小時只有 1 小時通過，等於把產品關掉；"
                      "2.0 m/s 是「鏡子還在」的物理上限，嚴格度改由 1.5 m/s 的 QUALITY 加分項"
                      "表達（見 C-jp-078-P01-05）。此條件取代原本無資料源的 legacy_tide。",
             "en": "Wind <= 2.0 m/s (REQUIRED): the gate sits on the breakpoint the evidence gives, "
                   "not on a stricter round number - local guidance says 1.0 m/s or less is ideal and "
                   "the mirror is GONE above 2 m/s (Kagawa photography guides). At 1.5 m/s REQUIRED "
                   "only 1 hour in 168 passed, i.e. the product was switched off; 2.0 m/s is the "
                   "physical 'mirror still exists' limit, and the stricter intent lives in the "
                   "1.5 m/s QUALITY bonus (C-jp-078-P01-05). Replaces the source-less legacy_tide.",
             "ja": "風速 ≤2.0 m/s（REQUIRED）：閾値は証拠が示すブレークポイントに置く。現地ガイドでは "
                   "1.0 m/s 以下が理想、2 m/s 超で鏡面反射が消える（香川の撮影ガイド）。1.5 m/s を "
                   "REQUIRED にすると 168 時間で 1 時間しか通らず、製品を止めたのと同じ。2.0 m/s が"
                   "「鏡が残る」物理的上限で、厳しさは 1.5 m/s の QUALITY 加点（C-jp-078-P01-05）で"
                   "表現する。データ源のない legacy_tide を置き換える。"},
            threshold_source="evidence_review", notes=tide_note),
        num_cond(
            "C-jp-078-P01-05", "wind_speed_10m", "lte", 1.5, "QUALITY", "BONUS", claim,
            {"zh-TW": "風速 ≤1.5 m/s（加分項，不否決）：1.5 m/s 是「平靜到幾乎無漣漪」的品質線，"
                      "介於理想值 1.0 與鏡面消失的 2.0 之間。達標加分，未達標不影響可拍判定。",
             "en": "Wind <= 1.5 m/s (QUALITY bonus, never a veto): 1.5 m/s is the 'calm enough for "
                   "an unrippled reflection' quality line between the ideal 1.0 and the 2.0 physical "
                   "limit. Earns a bonus; missing it does not remove the hour.",
             "ja": "風速 ≤1.5 m/s（QUALITY 加点、否決しない）：1.5 m/s は「波紋がほぼ無い」品質線で、"
                   "理想 1.0 と鏡面消失 2.0 の間。達成で加点、未達でも可拍判定は変わらない。"},
            threshold_source="evidence_review"),
        num_cond(
            "C-jp-078-P01-03", "precipitation", "lt", 0.2, "REQUIRED", "MAIN", claim,
            {"zh-TW": "降水 <0.2 mm/h：潮池水深僅數公分，一滴雨就是一個同心圓；0.2 mm/h 為「雨滴"
                      "可辨」界線。",
             "en": "Precipitation < 0.2 mm/h: the pool is only centimetres deep and a single drop draws "
                   "a concentric ring; 0.2 mm/h is the 'visible raindrop' line.",
             "ja": "降水 <0.2 mm/h：潮だまりは数cm で、雨粒一つが同心円を描く。0.2 mm/h は「雨粒が"
                   "判別できる」境界。"}),
        num_cond(
            "C-jp-078-P01-04", "cloud_cover_total", "between", [20, 60], "QUALITY", "BONUS", claim,
            {"zh-TW": "總雲量 20–60%（加分項）：鏡面的價值在「雲與霞的對稱倒影」；全晴單調、全陰無色。"
                      "不否決。",
             "en": "Total cloud 20-60% (bonus): the pool's value is the symmetric cloud-and-afterglow "
                   "reflection; clear is monotone, overcast is colourless. Not a veto.",
             "ja": "全雲量 20–60%（加点）：潮だまりの価値は雲と残照の対称な反射。快晴は単調、全曇は"
                   "無色。否決しない。"}),
    ]
    set_conditions(doc, conditions, {"time_of_day": ["civil_daylight"], "seasonal": None})
    doc["description_i18n"] = {
        "zh-TW": "香川三豊市父母ヶ浜：乾潮時沙灘上留下大片潮池，日落前後映出「日本版烏尤尼」的鏡面。"
                 "契約判讀光線、風速（≤2.0 m/s 為必要，≤1.5 m/s 另計加分）、降水，總雲量為加分項；乾潮與日落的"
                 "重疊由潮汐決定，請查三豊市公告的年度可拍時段。",
        "en": "Fumotohama in Mitoyo, Kagawa: low water leaves broad tide pools on the sand that mirror "
              "the sunset - Japan's 'Uyuni'. The contract judges light, wind (<= 2.0 m/s required, "
              "<= 1.5 m/s earns the calm bonus) and rain, with cloud as a bonus. Whether low water meets sunset is decided by "
              "the tide - check Mitoyo's published shooting calendar.",
        "ja": "香川・三豊市の父母ヶ浜：干潮時に砂浜へ広い潮だまりが残り、日没前後に「日本版ウユニ」の"
              "鏡面が現れる。契約は光、風速（≤2.0 m/s が必須、≤1.5 m/s は加点）、降水を判定し全雲量は加点。"
              "干潮と日没の重なりは潮汐次第で、三豊市の年間撮影カレンダーを確認。",
    }


EDITS = {
    "us-161-P01": us_161,
    "tw-060-P01": tw_060,
    "tw-059-P01": tw_059,
    "tw-078-P01": tw_078,
    "tw-026-P03": tw_026,
    "tw-015-P02": tw_015,
    "jp-051-P01": jp_051,
    "jp-078-P01": jp_078,
}


def main():
    for oid, fn in EDITS.items():
        doc, path = load(oid)
        before = path.read_bytes()
        fn(doc)
        dump(doc, path)
        changed = path.read_bytes() != before
        print(f"{oid}: {'rewritten' if changed else 'unchanged'}")


if __name__ == "__main__":
    main()
