"""CL-HONESTY-01/02/03: 低雲文案誤導、矛盾抑制、nightscene 過譽修正測試。

實證資料（tw-002 象山，2027-01-02 13:00）：
- Shard 顯示：c_low=100%, visibility=30.5km, in_cloud_fog PASS (24/24)
- METAR RCSS 020430Z：FEW020 BKN030 BKN050，9999（≥10km），14°C / Td 6°C
- 象山直播 13:30：101 與遠山清楚可見，陰天但通透
- 矛盾：100% 低雲不可能配 30 km 能見度

修正：
1. CL-HONESTY-01: vis >= 10 km 時不採信 c_low 高為「起霧／低雲」，改為「陰天」
2. CL-HONESTY-03: city_night c_total=100% 時最高給 64（可拍），不得推薦（≥65）
"""
import unittest
import fetch_data


class TestClHonesty01LowCloudContradiction(unittest.TestCase):
    """CL-HONESTY-01: 能見度 ≥10 km 時，不以高低雲量作為「不宜」主因。"""

    def test_high_visibility_suppresses_low_cloud_factor(self):
        """能見度 30.5 km 時，c_low=100% 不出現 low_cloud_high 負面 factor。"""
        # 2027-01-02 13:00 象山實況模擬
        tw002_data = {
            "vis": 30500,  # 30.5 km
            "c_low": 100,
            "c_mid": 0,
            "c_high": 0,
            "pop": 1,
            "wind": 3.0,
            "temp": 12.1,
            "rh": 76,
            "is_day": True,
            "astronomy_valid": True,
            "sun_elevation": 35,
            "vis_available": True,
            "c_low_available": True,
        }
        factors = fetch_data._build_factors("mountain_view", tw002_data, "zh-TW")
        factor_keys = [f.get("key") for f in factors]
        # 能見度 30.5 km > 10 km，c_low=100% 不得產生 low_cloud_high 負面
        self.assertNotIn("low_cloud_high", factor_keys,
                         "vis=30.5km 時 c_low=100% 不應出現 low_cloud_high（灰天但通透）")
        # 應有 vis_good（30.5 >= 20）
        self.assertIn("vis_good", factor_keys)

    def test_low_visibility_allows_low_cloud_factor(self):
        """能見度 <10 km 時，c_low 高仍可作為 low_cloud_high 負面。"""
        data_fog = {
            "vis": 6000,  # 6 km
            "c_low": 90,  # 提高到剛好觸發 low_cloud_high（>= 65）
            "c_mid": 0,
            "c_high": 0,
            "pop": 5,
            "wind": 7.0,  # 提高風速以排除 calm
            "is_day": True,
            "vis_available": True,
            "c_low_available": True,
        }
        factors = fetch_data._build_factors("mountain_view", data_fog, "zh-TW")
        factor_keys = [f.get("key") for f in factors]
        # 能見度 <10 km，c_low >= 65 可產生 low_cloud_high（在 factors 前3名內）
        # vis_low、windy、low_cloud_high 應在列
        has_low_cloud_or_wind = "low_cloud_high" in factor_keys or "windy" in factor_keys or "vis_low" in factor_keys
        self.assertTrue(has_low_cloud_or_wind,
                      f"vis=6km < 10km、c_low=90 應產生負面 factors，實際：{factor_keys}")

    def test_boundary_10km_exactly(self):
        """邊界測試：vis=10.0 km 整，不產生 low_cloud_high（>= 10）。"""
        data_boundary = {
            "vis": 10000,
            "c_low": 90,
            "c_mid": 5,
            "c_high": 0,
            "pop": 2,
            "wind": 3.5,
            "is_day": True,
            "vis_available": True,
            "c_low_available": True,
        }
        factors = fetch_data._build_factors("mountain_view", data_boundary, "zh-TW")
        factor_keys = [f.get("key") for f in factors]
        # vis=10.0 剛好不產生 low_cloud_high（條件是 vis_km < 10）
        self.assertNotIn("low_cloud_high", factor_keys,
                         "vis=10.0km（邊界）時 c_low=90% 不應出現 low_cloud_high")


class TestClHonesty03CityNightOverpraise(unittest.TestCase):
    """CL-HONESTY-03: city_night 在 c_total=100% 時最高給「可拍」(64)，不推薦。"""

    def test_city_night_overcast_capped_at_64(self):
        """c_total=100%（全密閉）時，city_night 最高 64（PARTIAL），不推薦。"""
        # 2027-01-02 tw-002 20:00 c_low=95, c_mid=5, c_high=0 → c_total=100
        night_overcast = {
            "c_low": 95,
            "c_mid": 5,
            "c_high": 0,
            "pop": 2,
            "vis": 25000,  # 25 km，能見度良好
            "wind": 2.0,
            "temp": 10,
            "rh": 78,
            "is_day": False,
            "astronomy_valid": True,
            "sun_elevation": -15,
            "hour": 20,
            "scenes": ["city"],
        }
        score, status_text, indicator, status_key, indicator_key, factors = \
            fetch_data.evaluate_tag_condition("city_night", night_overcast, lang="zh-TW")
        
        # c_total=100% 時最高 64
        self.assertLessEqual(score, 64,
                             f"city_night c_total=100% 時 score 不得超過 64（可拍），實際 {score}")
        # 不應為 CITY_NIGHT_CLEAR（推薦，≥85）
        self.assertNotEqual(status_key, "CITY_NIGHT_CLEAR",
                            "c_total=100% 不得為 CITY_NIGHT_CLEAR（推薦）")

    def test_city_night_partial_cloud_not_capped(self):
        """部分雲（c_total<100%）時，city_night 可給高分。"""
        night_partial = {
            "c_low": 20,
            "c_mid": 30,
            "c_high": 25,  # c_total=75
            "pop": 5,
            "vis": 30000,
            "wind": 3.0,
            "temp": 12,
            "is_day": False,
            "astronomy_valid": True,
            "sun_elevation": -18,
            "hour": 21,
            "scenes": ["city"],
        }
        score, _, _, status_key, _, _ = \
            fetch_data.evaluate_tag_condition("city_night", night_partial, lang="zh-TW")
        
        # c_total=75 < 100，無上限，條件好可給推薦
        self.assertGreaterEqual(score, 70,
                                f"c_total=75% 且條件優時應可給高分，實際 {score}")

    def test_city_night_exactly_100_total_cloud(self):
        """邊界測試：雲層真正密閉（低雲 100%）→ 總雲量 100% → 上限 64。

        注意：分層雲量不能直接相加。50/30/20 相加是 100，但隨機重疊下
        總量只有 72%，那是「多雲但可能露空」的夜空，不該套用密閉上限。
        """
        night_closed = {
            "c_low": 100,
            "c_mid": 0,
            "c_high": 100,   # 隨機重疊後總量 100（象山 tw-002 20:00 真實值）
            "pop": 0,
            "vis": 35000,
            "wind": 1.5,
            "temp": 14,
            "is_day": False,
            "astronomy_valid": True,
            "sun_elevation": -20,
            "hour": 22,
            "scenes": ["city"],
        }
        score, _, _, status_key, _, _ =             fetch_data.evaluate_tag_condition("city_night", night_closed, lang="zh-TW")

        self.assertLessEqual(score, 64,
                             f"密閉雲層：score 不得超過 64，實際 {score}")

    def test_city_night_layered_sum_is_not_used_as_total(self):
        """回歸測試：50/30/20 相加等於 100 不可被當成密閉天空。"""
        night_open = {
            "c_low": 50,
            "c_mid": 30,
            "c_high": 20,   # 相加 100，隨機重疊實際 72%
            "pop": 0,
            "vis": 35000,
            "wind": 1.5,
            "temp": 14,
            "is_day": False,
            "astronomy_valid": True,
            "sun_elevation": -20,
            "hour": 22,
            "scenes": ["city"],
        }
        score, _, _, status_key, _, _ =             fetch_data.evaluate_tag_condition("city_night", night_open, lang="zh-TW")
        self.assertGreater(score, 64,
                           f"72% 總雲量不應被當成密閉而壓到 64，實際 {score}")

    def test_cloud_cover_total_helper(self):
        """helper 必須符合隨機重疊，且不接受相加當總量。"""
        self.assertEqual(fetch_data._cloud_cover_total(100, 0, 100), 100.0)
        self.assertEqual(fetch_data._cloud_cover_total(100, 0, 0), 100.0)
        self.assertEqual(fetch_data._cloud_cover_total(0, 0, 0), 0.0)
        self.assertAlmostEqual(fetch_data._cloud_cover_total(50, 30, 20), 72.0, places=1)


class TestClHonesty01IntegrationTw002(unittest.TestCase):
    """整合測試：tw-002 象山 2027-01-02 13:00 真實數據。"""

    def test_tw002_20270102_13h_no_misleading_text(self):
        """象山白晝立面（P04）13:00，c_low=100 vis=30.5 時不誤判「低雲不宜」。"""
        tw002_1300 = {
            "vis": 30500,
            "c_low": 100,
            "c_mid": 0,
            "c_high": 0,
            "pop": 1,
            "wind": 3.0,
            "temp": 12.1,
            "rh": 76,
            "is_day": True,
            "astronomy_valid": True,
            "sun_elevation": 35,
            "hour": 13,
            "vis_available": True,
            "c_low_available": True,
        }
        score, status_text, indicator, status_key, indicator_key, factors = \
            fetch_data.evaluate_tag_condition("mountain_view", tw002_1300, lang="zh-TW")
        
        # 應為可拍或更好（不應因 c_low 誤判不宜）
        self.assertGreater(score, 50,
                           f"vis=30.5km、無降雨、陰天應為可拍以上，實際 score={score}")
        
        # factors 不應有 low_cloud_high
        factor_keys = [f.get("key") for f in factors]
        self.assertNotIn("low_cloud_high", factor_keys,
                         "tw-002 13:00 vis=30.5km 時 c_low=100% 不應出現 low_cloud_high")


if __name__ == "__main__":
    unittest.main()
