# 架構索引（自動產生，勿手改）

產生時間：2027-01-02 17:34　
產生指令：`python ops/docs/build_project_map.py`　
敘述性的架構說明在 [`ARCHITECTURE.md`](ARCHITECTURE.md)。

## 1. 產物 ↔ 生產者 ↔ 消費者

| 產物 | 生產者 | 消費者 |
|---|---|---|
| `tw_weather.json / jp_weather.json / us_weather.json` | `analyze_weather.py (via fetch_data.py)` | index.html + assets/app.js (legacy shell) |
| `weather_details/<region>/<place>.json` | `analyze_weather.py` | assets/app.js, ops/pages/r2_sync.py -> R2 |
| `app/v1/*.json (index, now-latest, evaluations-latest, subject-cards)` | `ops/app/build_app_v1_data.py` | iOS app, data.chaselights.app |
| `apps/web-v2/evaluations-latest.json + evaluations-details/` | `packages/core-v2/tools/evaluate_batch.py` | apps/web-v2 UI, app/v1 builder |
| `apps/web-v2/now-latest.json` | `data/v2/tools/build_now_sidecar.py` | web-v2 UI, site sidecar |
| `apps/web-v2/catalog.places.json` | `data/v2/tools/build_catalog_places.py` | web-v2 UI |
| `dist/ (Pages build)` | `ops/pages/build_dist.sh` | Cloudflare Pages: chaselights.app |
| `R2 objects (data.chaselights.app)` | `ops/pages/r2_sync.py` | iOS, web, external consumers |
| `weathergrid/png/**` | `OUTSIDE this repo (see ARCHITECTURE.md debt list)` | web-v2 map layer |
| `fog_probability_*.json` | `packages/core-v2/tools/fog_probability.py (flag off)` | analysis only |

## 2. 題材（genre_template）分佈

契約總數 **890**，題材 **27** 種。

| 題材 | 契約數 |
|---|---|
| `overlook` | 162 |
| `mountain_view` | 108 |
| `sunset` | 98 |
| `geological_landform` | 92 |
| `reflection` | 59 |
| `sunrise` | 59 |
| `city_night` | 56 |
| `cloud_sea` | 48 |
| `seasonal_plant` | 39 |
| `night_sky` | 35 |
| `blue_hour_city` | 33 |
| `waterfall` | 24 |
| `misty_forest` | 16 |
| `general` | 15 |
| `golden_hour` | 9 |
| `snow_ice` | 6 |
| `alpenglow` | 5 |
| `snow_scene` | 5 |
| `tidal` | 4 |
| `blue_tears` | 4 |
| `overcast_soft` | 3 |
| `moonlit_scene` | 3 |
| `star_trails` | 2 |
| `firefly` | 2 |
| `snow_ice_night` | 1 |
| `drift_ice` | 1 |
| `volcanic_glow` | 1 |

## 3. 條件（condition metric）清單

共 **51** 種。`REQUIRED` = 不通過即該小時不宜；`QUALITY` = 只加減分。

| 條件 | 契約數 | REQUIRED | QUALITY | 出現過的門檻 |
|---|---|---|---|---|
| `precipitation` | 742 | 742 | 0 | 0.2, 0.3, 0.5, 1.0 |
| `aod_550nm` | 605 | 529 | 76 | 0.3, 0.4, 0.45, 0.5, 0.6 |
| `light_window` | 546 | 546 | 0 | — |
| `cloud_cover_low` | 528 | 528 | 0 | 25.0, 30.0, 30, 35.0, 35, 37.0 |
| `visibility` | 450 | 450 | 0 | 1, 1.0, 2, 2.0, 3, 3.0 |
| `sunset_window` | 193 | 115 | 78 | — |
| `cloud_cover_total` | 178 | 132 | 46 | 20, 30, 50, 70, [20, 60] |
| `cloud_cover_mid_and_high` | 162 | 6 | 156 | 40, [20, 70] |
| `wind_speed_10m` | 146 | 142 | 4 | 1.5, 2, 2.0, 2.5, 3, 3.0 |
| `seasonal_state` | 118 | 113 | 5 | window_open |
| `golden_hour_window` | 96 | 12 | 84 | — |
| `cloud_cover_mid` | 93 | 28 | 65 | 60, [30, 60] |
| `sunrise_time_window` | 70 | 66 | 4 | — |
| `landform_present` | 64 | 64 | 0 | — |
| `relative_humidity_925hpa` | 62 | 62 | 0 | 85, 95.0, 95 |
| `city_night_window` | 59 | 59 | 0 | — |
| `water_reflection_state` | 47 | 44 | 3 | — |
| `moon_illumination_fraction` | 45 | 45 | 0 | 0.15, 0.25, 0.3, 0.5, 0.85 |
| `lcl_height_m_agl` | 45 | 45 | 0 | 154, 230, 300, 325, 331, 416 |
| `astronomical_darkness` | 43 | 43 | 0 | — |
| `relative_humidity_850hpa` | 42 | 42 | 0 | 55 |
| `moon_altitude` | 41 | 41 | 0 | 0, [5, 30] |
| `temperature_delta_850_925_c` | 39 | 0 | 39 | 0.0 |
| `wind_speed_850hpa` | 39 | 0 | 39 | 12.0 |
| `moon_target_separation_deg` | 38 | 38 | 0 | 40, 45 |
| `galactic_core_altitude` | 35 | 1 | 34 | 10, 20 |
| `blue_hour_window` | 34 | 33 | 1 | — |
| `temperature_2m` | 25 | 22 | 3 | 0, 0.0, 1.0, 15, 15.0 |
| `river_flow_state` | 24 | 24 | 0 | — |
| `soft_light_window` | 18 | 4 | 14 | — |
| `fog_state` | 15 | 15 | 0 | — |
| `cloud_base_height` | 13 | 13 | 0 | 53, 105, 201, 218, 744, 888 |
| `snow_cover_state` | 11 | 11 | 0 | — |
| `morning_window` | 11 | 0 | 11 | — |
| `alpenglow_window` | 5 | 5 | 0 | — |
| `moon_illuminance_proxy` | 5 | 5 | 0 | 0.15 |
| `noctiluca_concentration` | 4 | 4 | 0 | — |
| `nearshore_surf_state` | 4 | 0 | 4 | — |
| `venue_open_window` | 3 | 3 | 0 | ['08:00', '18:00'], ['08:30', '17:00'], ['09:00', '21:00'] |
| `light_direction` | 2 | 2 | 0 | — |
| `water_surface_state` | 2 | 2 | 0 | — |
| `relative_humidity_700hpa` | 2 | 2 | 0 | 85 |
| `relative_humidity_600hpa` | 2 | 2 | 0 | 55 |
| `temperature_delta_700_600_c` | 2 | 0 | 2 | 0.0 |
| `wind_speed_600hpa` | 2 | 0 | 2 | 12.0 |
| `clear_streak_hours` | 2 | 2 | 0 | 2.0 |
| `relative_humidity_2m` | 2 | 2 | 0 | 85.0 |
| `spring_tide_state` | 1 | 1 | 0 | — |
| `legacy_mountain_view` | 1 | 1 | 0 | — |
| `relative_humidity` | 1 | 1 | 0 | 85 |
| `daylight_window` | 1 | 1 | 0 | — |

## 4. 全域 gate（V2 引擎內建，套用到所有契約）

| gate id | 定義位置 |
|---|---|
| `EVALGATE-air-quality` | `packages/core-v2/tools/evaluate_batch.py:2328` |
| `EVALGATE-city_night-window` | `packages/core-v2/tools/evaluate_batch.py:112` |
| `EVALGATE-cloud-sea-inversion` | `packages/core-v2/tools/evaluate_batch.py:1988` |
| `EVALGATE-data-contradiction` | `packages/core-v2/tools/evaluate_batch.py:1977` |
| `EVALGATE-data-floor` | `packages/core-v2/tools/evaluate_batch.py:3169` |
| `EVALGATE-daylight-only` | `packages/core-v2/tools/evaluate_batch.py:3364` |
| `EVALGATE-fog-visibility` | `packages/core-v2/tools/evaluate_batch.py:3153` |
| `EVALGATE-in-cloud-fog` | `packages/core-v2/tools/evaluate_batch.py:1951` |
| `EVALGATE-season-window` | `packages/core-v2/tools/evaluate_batch.py:3198` |
| `EVALGATE-venue-hours` | `packages/core-v2/tools/evaluate_batch.py:3211` |
| `EVALGATE-{contract` | `packages/core-v2/tools/evaluate_batch.py:154` |
| `EVALGATE-{genre}-low-cloud` | `packages/core-v2/tools/evaluate_batch.py:3654` |
| `EVALGATE-{genre}-mid-cloud-advisory` | `packages/core-v2/tools/evaluate_batch.py:3668` |

## 5. Legacy 題材（線上真實判定的主題鍵）

`aurora`、`blue_hour`、`city_night`、`cloud_sea`、`fog_mist`、`long_exposure`、`milky_way`、`mountain_view`、`reflection`、`sky_glow`、`snow_scene`、`sunbeam`、`sunrise`、`sunset`

門檻常數與 `_build_factors()`／`evaluate_tag_condition()` 都在 `fetch_data.py`。

