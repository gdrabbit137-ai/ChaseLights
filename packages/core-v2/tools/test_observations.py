"""observations / mos_bias 的離線測試。

重點案例全部來自實測踩到的坑：
1. METAR 能見度是「法定英里」，濃霧時是分數（1/2、1 1/4、M1/4）——用 float() 會直接
   丟掉霧最嚴重的那幾筆，而那正是我們最需要判斷的資料。
2. 雲底只認 BKN/OVC（天花板），FEW/SCT 不是 ceiling。
3. MOS 偏差方向是 obs − model，正號代表模式偏低。
"""
import importlib.util
import pathlib

import pytest


def _load(name):
    spec = importlib.util.spec_from_file_location(name, pathlib.Path(__file__).with_name(name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


obs_mod = _load("observations")
mos = _load("mos_bias")


@pytest.mark.parametrize("raw,km,lower", [
    ("6+", 9.7, True),
    ("10", 16.1, False),
    ("0.5", 0.8, False),
    ("1/2", 0.8, False),
    ("1 1/2", 2.4, False),
    ("M1/4", 0.4, True),
    (None, None, False),
    ("XX", None, False),
])
def test_visibility_parses_fractions_and_bounds(raw, km, lower):
    got_km, got_lower = obs_mod._vis_km(raw)
    if km is None:
        assert got_km is None
    else:
        assert got_km == pytest.approx(km, abs=0.05)
    assert got_lower is lower


def test_ceiling_ignores_few_and_sct():
    base, oktas = obs_mod._clouds([
        {"cover": "FEW", "base": 200}, {"cover": "SCT", "base": 1000},
        {"cover": "BKN", "base": 1500}])
    assert base == pytest.approx(457, abs=2)
    assert oktas == 6


def test_ceiling_is_the_lowest_broken_or_overcast_layer():
    base, _ = obs_mod._clouds([{"cover": "BKN", "base": 3000}, {"cover": "OVC", "base": 500}])
    assert base == pytest.approx(152, abs=2)


def test_clear_sky_has_no_ceiling():
    assert obs_mod._clouds([{"cover": "SKC"}]) == (None, 0)


def test_rh_from_temp_and_dewpoint():
    assert obs_mod._rh(20, 20) == pytest.approx(100, abs=0.5)
    assert obs_mod._rh(20, 10) == pytest.approx(52.5, abs=1.5)
    assert obs_mod._rh(None, 10) is None


def test_parse_one_normalises_metar_payload():
    rec = obs_mod._parse_one({
        "icaoId": "RCSS", "name": "Sungshan", "obsTime": 1767225600,
        "lat": 25.069, "lon": 121.552, "elev": 6,
        "visib": "1/2", "clouds": [{"cover": "OVC", "base": 100}],
        "temp": 12.0, "dewp": 12.0, "wspd": 10, "wdir": 40, "wxString": "FG",
    })
    assert rec["vis_km"] == pytest.approx(0.8, abs=0.05)
    assert rec["cloud_base_m"] == pytest.approx(30, abs=1)
    assert rec["rh_pct"] == pytest.approx(100, abs=0.5)
    assert rec["wind_ms"] == pytest.approx(5.1, abs=0.1)
    assert rec["wx"] == "FG"


def test_parse_one_skips_entries_without_time_or_position():
    assert obs_mod._parse_one({"icaoId": "XXXX"}) is None


def test_bias_direction_and_aggregation(monkeypatch):
    observations = []
    for hour, obs_rh in (("2027-01-01T00:00Z", 95.0), ("2027-01-01T01:00Z", 91.0)):
        observations.append({
            "station_id": "TEST", "lat": 25.0, "lon": 121.0, "elev_m": 10,
            "obs_time_utc": hour, "temp_c": 12.0, "rh_pct": obs_rh,
        })
    monkeypatch.setattr(mos, "model_hourly", lambda *a, **k: {
        "time": ["2027-01-01T00:00", "2027-01-01T01:00"],
        "temperature_2m_gfs_seamless": [13.0, 13.0],
        "relative_humidity_2m_gfs_seamless": [85.0, 85.0],
        "temperature_2m_ecmwf_ifs025": [12.5, 12.5],
        "relative_humidity_2m_ecmwf_ifs025": [90.0, 90.0],
    })
    table = mos.build_table(observations)
    entry = table["TEST"]["models"]["gfs_seamless"]
    assert entry["n"] == 2
    assert entry["temp_bias"] == pytest.approx(-1.0)     # obs 12 - model 13
    assert entry["rh_bias"] == pytest.approx(8.0)        # (10 + 6) / 2


def test_apply_bias_is_transparent_when_unknown():
    assert mos.apply_bias(90.0, "NOPE", "gfs_seamless", "rh", {}) is None
    table = {"TEST": {"models": {"gfs_seamless": {"rh_bias": 8.0}}}}
    assert mos.apply_bias(90.0, "TEST", "gfs_seamless", "rh", table) == pytest.approx(98.0)
