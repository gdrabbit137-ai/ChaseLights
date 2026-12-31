"""fog_probability 的單元測試（離線，不碰網路）。

釘住三件在 2026-12-31 觀音山誤判中學到的事：
1. 判定必須用「觀景點海拔那一層」的飽和度，不是地面 T−Td 外推。
2. 多模式要有散佈，且散佈大時不得給出單邊結論。
3. 海拔落在最低層以下 / 最高層以上時要誠實標記 method，不能靜默外插。
"""
import importlib.util
import pathlib

import pytest

spec = importlib.util.spec_from_file_location(
    "fog_probability", pathlib.Path(__file__).with_name("fog_probability.py"))
fp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fp)


def build_hourly(models, levels, times=("2026-12-31T19:00",)):
    """levels: {level: (height, rh, cc)} 同一組值套用到所有時次。"""
    h = {"time": list(times)}
    for m in models:
        for lvl, (hh, rh, cc) in levels.items():
            h[f"geopotential_height_{lvl}hPa_{m}"] = [hh] * len(times)
            h[f"relative_humidity_{lvl}hPa_{m}"] = [rh] * len(times)
            h[f"cloud_cover_{lvl}hPa_{m}"] = [cc] * len(times)
        h[f"temperature_2m_{m}"] = [16.0] * len(times)
        h[f"dew_point_2m_{m}"] = [13.5] * len(times)
        h[f"relative_humidity_2m_{m}"] = [86.0] * len(times)
        h[f"wind_speed_10m_{m}"] = [3.0] * len(times)
        h[f"wind_direction_10m_{m}"] = [45.0] * len(times)
        h[f"cloud_cover_low_{m}"] = [80.0] * len(times)
    return {"hourly": h}


@pytest.mark.parametrize("_", [0])
def test_saturated_layer_means_white_wall_even_when_surface_is_dry(_):
    # 地面 86% / Td 13.5（舊做法會算 LCL 313 m → 929 m ASL，判「不在雲裡」），
    # 但觀景點 616 m 所在的 950–925 hPa 層是飽和的 → 必須判白牆。
    data = build_hourly(["gfs_seamless", "ecmwf_ifs025", "jma_seamless", "icon_seamless"], {
        "975": (365, 94, 17),
        "950": (586, 100, 76),
        "925": (812, 99, 99),
        "850": (1521, 91, 8),
    })
    r = fp.fog_probability(616, data, "2026-12-31T19:00")
    assert r["p_white_wall"] >= 0.75
    assert r["verdict"] == "白牆可能"
    assert r["per_model"]["gfs_seamless"]["method"].startswith("interp")


@pytest.mark.parametrize("_", [0])
def test_dry_column_says_no_fog(_):
    data = build_hourly(["gfs_seamless", "ecmwf_ifs025", "jma_seamless", "icon_seamless"], {
        "950": (586, 40, 0),
        "925": (812, 35, 0),
        "850": (1521, 30, 0),
    })
    r = fp.fog_probability(616, data, "2026-12-31T19:00")
    assert r["p_white_wall"] == 0.0
    assert r["verdict"] == "不易成霧"


@pytest.mark.parametrize("_", [0])
def test_split_models_produce_a_middling_probability_and_visible_spread(_):
    """兩個模式飽和、兩個乾 → 不得直接給「白牆可能」，且散佈要看得見。"""
    wet = build_hourly(["gfs_seamless", "jma_seamless"], {
        "950": (586, 100, 80), "925": (812, 98, 95), "850": (1521, 90, 10)})
    dry = build_hourly(["ecmwf_ifs025", "icon_seamless"], {
        "950": (586, 60, 5), "925": (812, 55, 0), "850": (1521, 55, 0)})
    for k, v in dry["hourly"].items():
        if k != "time":
            wet["hourly"][k] = v
    r = fog_probability_prob(wet)
    assert 0.3 <= r["p_white_wall"] <= 0.75
    assert r["rh_spread"] >= 20
    assert r["models"] == 4


def fog_probability_prob(data):
    return fp.fog_probability(616, data, "2026-12-31T19:00")


@pytest.mark.parametrize("_", [0])
def test_missing_levels_are_skipped_not_imputed(_):
    data = build_hourly(["gfs_seamless"], {"950": (586, 100, 80)})
    r = fp.fog_probability(616, data, "2026-12-31T19:00")
    m = r["per_model"]["gfs_seamless"]
    assert m["method"] in ("single-level", "below-lowest-level", "above-highest-level")


@pytest.mark.parametrize("_", [0])
def test_unknown_stamp_raises(_):
    data = build_hourly(["gfs_seamless"], {"950": (586, 100, 80)})
    with pytest.raises(KeyError):
        fp.fog_probability(616, data, "2026-12-31T23:00")


@pytest.mark.parametrize("_", [0])
def test_upslope_wind_only_raises_probability(_):
    levels = {"950": (586, 88, 30), "925": (812, 88, 30), "850": (1521, 80, 10)}
    calm = build_hourly(["gfs_seamless"], levels)
    windy = build_hourly(["gfs_seamless"], levels)
    for k in windy["hourly"]:
        if k.startswith("wind_speed_10m_"):
            windy["hourly"][k] = [14.0]
    p_calm = fp.fog_probability(616, calm, "2026-12-31T19:00")["p_fog"]
    p_windy = fp.fog_probability(616, windy, "2026-12-31T19:00")["p_fog"]
    assert p_windy >= p_calm


@pytest.mark.parametrize("_", [0])
def test_surface_lcl_comparison_reproduces_the_old_mistake(_):
    data = build_hourly(["gfs_seamless"], {"950": (586, 100, 80)})
    out = fp.compare_with_surface_lcl(616, data, "2026-12-31T19:00")["gfs_seamless"]
    assert out["lcl_agl"] == pytest.approx(313, abs=1)
    assert out["condensation_asl"] == pytest.approx(929, abs=1)
    assert out["says_in_cloud"] is False   # 舊做法的結論：不在雲裡（錯的）
