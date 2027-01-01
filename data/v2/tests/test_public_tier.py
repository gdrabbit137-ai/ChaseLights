"""對外顯示範圍（public-tier）的完整性測試。

owner 2027-01-02 的決策：景點與題材太多，無法逐點核對預報，先只顯示可驗證的點
與台北／新北的點。這份測試釘住三件事，避免設定漂移：

1. 設定檔裡的每個 place_id 都真的存在於 catalog；
2. 每個要顯示的景點都有海拔（沒有海拔，雲海／白霧判定從參數層就是空的）；
3. catalog 的 public_tier 與設定檔一致（其餘一律 hidden）。
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
TIER = ROOT / "data" / "v2" / "public-tier.json"
CATALOG = ROOT / "apps" / "web-v2" / "catalog.places.json"


def _tier():
    return json.loads(TIER.read_text(encoding="utf-8"))


def _places():
    return {p["place_id"]: p for p in json.loads(CATALOG.read_text(encoding="utf-8"))["places"]}


def test_tier_file_is_versioned():
    doc = _tier()
    assert doc["version"] >= 1
    assert doc.get("policy"), "policy 說明不可為空，否則沒人知道 hidden 是什麼意思"
    assert doc["core"], "core 清單為空等於全站隱藏，必須是明確的決定而不是意外"


def test_every_core_place_exists_in_catalog():
    places = _places()
    missing = [e["place_id"] for e in _tier()["core"] if e["place_id"] not in places]
    assert not missing, f"core 指到不存在的景點：{missing}"


def test_every_core_place_has_an_elevation():
    places = _places()
    missing = [p["place_id"] for p in places.values()
               if p.get("public_tier") == "core" and p.get("elevation") is None]
    assert not missing, f"要顯示的景點缺海拔，判定無法成立：{missing}"


def test_catalog_tiers_match_the_config():
    places = _places()
    core_expected = {e["place_id"] for e in _tier()["core"]}
    core_actual = {pid for pid, p in places.items() if p.get("public_tier") == "core"}
    assert core_actual == core_expected, (
        f"core 不一致：設定多 {core_expected - core_actual}、catalog 多 {core_actual - core_expected}"
    )
    hidden = {pid for pid, p in places.items() if p.get("public_tier") == "hidden"}
    assert hidden == set(places) - core_expected, "非 core 的景點必須全部標成 hidden"


def test_elevation_override_records_its_source():
    for pid, entry in (_tier().get("elevation_overrides") or {}).items():
        if pid == "note":
            continue
        assert "source" in entry, f"{pid} 的海拔覆寫沒有記錄來源，無法追溯"


def test_verification_claims_point_at_core_places():
    """有直播可驗證的點必須在 core 裡，否則驗證資源會落在看不到的景點上。"""
    core = {e["place_id"] for e in _tier()["core"]}
    cams = set((_tier().get("verification") or {}).get("live_cam") or [])
    assert cams <= core, f"這些有直播的點不在 core：{cams - core}"
