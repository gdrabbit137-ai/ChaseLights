#!/usr/bin/env python3
"""CL-PLAYABLE-160 name repair: mistranslated place names in name_i18n.

The first publish ran the owner's zh-TW subject through machine translation.
Proper nouns were mangled: 細岡 became 細賀/Hosoka (Hosooka), 五大堂 became
五大塘, 成龍濕地 became "Jackie Chan Wetland", 藏王連峰 became "Royal Kamagaru",
ラベンダー畑 became "Rana Hatakeshi", 大霸峰體 stayed as pinyin "Da Ba Feng
Body", and so on.

Every entry below was re-derived from the contract's owner-sourced zh-TW name:
place names keep their original characters, and the surrounding Japanese/English
is plain descriptive wording.  Nothing else in the document changes.

Idempotent: names already matching the table are left untouched.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CANON = ROOT / "data/v2/opportunities"
CAPS = ROOT / "data/v2/policy/max-tier-caps.json"

# opportunity_id -> {"ja": ..., "en": ...}
FIXES = {
    # --- 北海道/東北/関東/中部/近畿/中国 ---
    "jp-003-P02": {
        "ja": "細岡展望台から釧路川蛇行帯とヨシ原の昼景",
        "en": "Daytime view of the Kushiro River meander belt and reed beds from Hosooka Observation Deck",
    },
    "jp-008-P02": {"ja": "松島湾の島嶼群と五大堂の昼景"},
    "jp-012-P03": {"ja": "高徳院境内の鎌倉大仏と背後の丘陵"},
    "jp-013-P02": {"ja": "立石公園から諏訪湖盆と北アルプスの昼景"},
    "jp-014-P03": {"ja": "等々力渓谷の谷底と不動の滝（終日日陰の昼景）"},
    "jp-018-P03": {"ja": "名古屋城天守外観と内堀・石垣の昼景"},
    "jp-019-P02": {"ja": "弁天島の湖中大鳥居と浜名湖の昼景"},
    "jp-020-P02": {"ja": "くじらのせなかからみなとみらいのスカイライン昼景"},
    "jp-023-P02": {"ja": "清水の舞台から京都盆地の昼景"},
    "jp-025-P03": {"ja": "菊屋横町の土塀と町並み（終日日陰の昼景）"},
    "jp-026-P02": {"ja": "出雲大社拝殿と大注連縄の昼景"},
    "jp-028-P03": {"ja": "壇上伽藍の根本大塔と杉木立の昼景"},
    "jp-031-P03": {"ja": "倉敷川と白壁土蔵・柳並木の昼景"},
    "jp-033-P04": {"ja": "唐津城天守から虹の松原と唐津湾の昼景"},
    "jp-037-P03": {"ja": "雲海テラスから十勝平野と日高山脈の昼景"},
    "jp-038-P03": {
        "ja": "地蔵山稜線から御釜カルデラと蔵王連峰の無雪期昼景",
        "en": "Snow-free daytime view of the Okama caldera and the Zao range from the Jizoyama ridgeline",
    },
    "jp-039-P02": {"ja": "津別峠から屈斜路湖と外輪山の昼景"},
    "jp-042-P03": {"ja": "樹氷平稜線から森吉山と鳥海山・岩木山の無雪期昼景"},
    "jp-043-P02": {
        "ja": "ラベンダー畑越しの十勝岳連峰の昼景",
        "en": "Daytime view of the Tokachidake range across the lavender field",
    },
    "jp-055-P02": {"ja": "馬の背の砂丘稜線と日本海の昼景"},
    "jp-070-P02": {"ja": "阿修羅の流れと巨岩・ブナ林の谷底昼景"},
    "jp-072-P02": {"ja": "天守閣展望台から荻町合掌集落と山稜の昼景"},
    "jp-073-P02": {"ja": "SORA terraceから善光寺平と後立山連峰の昼景"},
    "jp-074-P02": {"ja": "立雲峡から竹田城跡の石垣群と円山川谷の昼景"},
    "jp-075-P02": {"ja": "美の山公園から秩父盆地と武甲山の昼景"},
    "jp-081-P02": {"ja": "鍋ヶ滝の裏見と滝壺・苔岩の昼景"},
    "jp-083-P02": {"ja": "吹割の滝と柱状節理のV字渓谷（見下ろしの昼景）"},
    "jp-087-P03": {"ja": "みはらしの丘から鹿島灘と太平洋の昼景"},
    # --- 台湾 ---
    "tw-007-P03": {"ja": "碧潭の潭面と対岸の山壁の昼間の反射"},
    "tw-008-P04": {"ja": "淡水河河口と台北港の河海交界（昼間）"},
    "tw-013-P03": {"ja": "火炎山礫岩壁の昼間テクスチャ（大峡谷区間）"},
    "tw-014-P03": {"ja": "西向き稜線の昼間の層巒"},
    "tw-018-P04": {"ja": "水社壩の湖面と対岸の山々の昼間の反射"},
    "tw-019-P08": {"ja": "合歡主峰の稜線と圈谷の昼間地形"},
    "tw-021-P03": {"ja": "濁水溪谷と茶園の稜線（昼間）"},
    "tw-026-P04": {"ja": "瓦盤塩田の格子状景観（昼間）"},
    "tw-028-P05": {"ja": "大港橋の旋回橋体と港湾（昼間）"},
    "tw-030-P03": {"ja": "海湾と珊瑚礁台地の昼間景観"},
    "tw-032-P05": {"ja": "蘭陽平原と聖稜線の昼間遠眺"},
    "tw-033-P03": {"ja": "東澳湾の礫灘と岩礁（昼間）"},
    "tw-035-P11": {"ja": "金針花の斜面と縦谷の層巒（昼間）"},
    "tw-041-P07": {"ja": "一號圈谷と主稜岩壁の昼間地形"},
    "tw-042-P03": {"ja": "聖稜線岩稜の昼間縦走景"},
    "tw-044-P05": {"ja": "南湖圈谷と主峰岩壁の昼間"},
    "tw-045-P06": {"ja": "嘉明湖の湖盆と草坡（昼間）"},
    "tw-046-P04": {
        "ja": "大霸峰体と霸基の昼間",
        "en": "Daytime view of the Dabajian peak body and its base",
    },
    "tw-047-P04": {"ja": "喜多麗稜線と雲海の下縁（昼間）"},
    "tw-048-P02": {"ja": "名樹と岩稜（昼間）"},
    "tw-050-P02": {"ja": "品田の褶曲岩稜（昼間）"},
    "tw-051-P03": {"ja": "海岸線と桃園台地の昼間遠景"},
    "tw-052-P02": {"ja": "崗山之眼の回廊と平原の昼間"},
    "tw-053-P04": {"ja": "松瀧岩瀑布と水濂洞の拡散する水景"},
    "tw-056-P03": {"ja": "松蘿湖の湖盆と草澤の昼間"},
    "tw-061-P03": {"ja": "西瀛虹橋と海湾（昼間）"},
    "tw-062-P02": {"ja": "得月樓と水頭洋樓の立面（昼間）"},
    "tw-065-P02": {"ja": "津沙集落の石屋と海湾の昼間"},
    "tw-067-P02": {"ja": "芹壁の石屋集落と海湾の昼間"},
    "tw-069-P02": {"ja": "東清湾の拼板舟と海湾の昼間"},
    "tw-073-P02": {"ja": "緑石槽の岩紋と潮溝（春季）"},
    "tw-074-P03": {"ja": "蕈状岩と燭台石の昼間テクスチャ"},
    "tw-081-P02": {"ja": "海防礁岩と坑道口の昼間"},
    "tw-086-P04": {"ja": "淡江大橋の澄んだ昼景"},
    "tw-093-P04": {"ja": "梨山の谷地と農場の田疇（昼間）"},
    "tw-095-P03": {"ja": "夫妻樹と玉山群峰（昼間）"},
    "tw-098-P03": {"ja": "陵園平台と蘭陽平原の昼間"},
    "tw-111-P02": {"ja": "龍虎塔の湖面倒影（日中の正午に撮影可能）"},
    "tw-128-P02": {"ja": "墨硯山稜線から苗栗市街と後龍溪平原を俯瞰"},
    "tw-129-P03": {"ja": "姜子寮山の四向稜線展望（昼間）"},
    "tw-132-P03": {"ja": "二格山峰頂から台北盆地を望む（昼間）"},
    "tw-135-P03": {"ja": "五分山稜線から基隆河谷の展望（昼間）"},
    "tw-137-P03": {
        "ja": "報時山の陰陽海と基隆山の展望（昼間）",
        "en": "Outlook of the Yin-Yang Sea and Keelung Mountain from Baoshi Hill (daytime)",
    },
    "tw-139-P02": {"ja": "大武崙の礁岩海岸と基隆嶼の海景（昼間）"},
    "tw-142-P03": {"ja": "安平港の水面と「大魚的祝福」（昼間）"},
    "tw-148-P03": {"ja": "中寮山蓮花亭・月世界惡地と岡山平原（昼間）"},
    "tw-150-P03": {"ja": "大肚山台地の孤樹と台中港海線（昼間）"},
    "tw-156-P02": {"ja": "線西肉粽角の消波塊群と風機海岸（昼間）"},
    "tw-161-P02": {"ja": "中角灣の弧形砂灘と浪線（昼間）"},
    "tw-171-P02": {
        "ja": "成龍濕地の水面と水鳥（昼間）",
        "en": "Chenglong Wetland water surface and water birds (daytime)",
    },
    "tw-186-P02": {"ja": "許厝港の泥灘と渡り鳥（昼間）"},
    "tw-194-P02": {"ja": "頂頭額沙洲と國聖港燈塔（昼間）"},
    "tw-195-P03": {"ja": "飛鳳山頭前溪谷と新竹平原（昼間）"},
    "tw-216-P02": {"ja": "漁翁島燈塔外垵高地から台湾海峡を望む（昼間）"},
    # --- second pass: katakana transliterations of names that have kanji ---
    "tw-010-P04": {"ja": "和平島の海食平台と蕈状岩の昼間テクスチャ"},
    "tw-015-P03": {"ja": "風機列と潮間帯の灘地（昼間のテクスチャ）"},
    "tw-027-P05": {"ja": "月世界惡地の稜線（昼間のテクスチャ）"},
    "tw-036-P05": {"ja": "月牙礫灘と北望の断崖（昼間）"},
    "tw-038-P03": {"ja": "八拱橋と離岸の島礁（昼間）"},
    "tw-072-P03": {"ja": "南雅砂岩の節理（昼間のテクスチャ）"},
    "tw-075-P02": {"ja": "砂灘の弧線と沖の島影（昼間）"},
    "tw-100-P02": {"ja": "茶園と貯水池湾（昼間）"},
    "tw-101-P02": {"ja": "惡地峽谷の壁（昼間のテクスチャ）"},
    "tw-103-P02": {"ja": "谷地と貯水池湾（昼間）"},
    "tw-104-P03": {"ja": "水杉林の沼の倒影（昼間）"},
    "tw-106-P02": {"ja": "峡谷の水蝕岩紋（昼間）"},
    "tw-107-P02": {"ja": "風化石床の昼間のテクスチャ"},
    "tw-157-P02": {"ja": "双春沙灘とモクマオウ防風林（昼間）"},
    "tw-159-P02": {"ja": "黃金海岸の砂灘と浪線（昼間）"},
    "tw-166-P02": {"ja": "台西蚵田の灘地と木棧道（昼間）"},
    "tw-167-P02": {"ja": "塔曼山稜線の雲霧林展望（昼間）"},
}


def read(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def encoded(v) -> bytes:
    return (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode()


def apply(doc: dict, fix: dict) -> bool:
    """Rename in name_i18n, targets[0].name_i18n and navigation label_i18n."""
    touched = False
    for field, lang in [(doc["name_i18n"], None),
                        (doc["targets"][0]["name_i18n"], None),
                        (doc["navigation_targets"][0]["label_i18n"], None)]:
        for key, value in fix.items():
            if field.get(key) != value:
                field[key] = value
                touched = True
    return touched


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    cohort = set(read(CAPS)["caps"])
    missing = sorted(set(FIXES) - cohort)
    if missing:
        raise SystemExit(f"FAIL fixes for contracts outside the cohort: {missing}")
    changed = []
    for oid, fix in sorted(FIXES.items()):
        p = CANON / f"{oid}.json"
        raw = p.read_bytes()
        doc = read(p)
        if args.write:
            if apply(doc, fix):
                p.write_bytes(encoded(doc))
                changed.append(oid)
        elif apply(json.loads(raw.decode("utf-8")), fix):
            changed.append(oid)
    print(json.dumps({"table": len(FIXES), "changed": len(changed),
                      "dry_run": not args.write}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
