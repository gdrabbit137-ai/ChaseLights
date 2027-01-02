# 文件索引（自動產生，勿手改）

產生時間：2027-01-02 23:01　｜　指令：`python ops/docs/build_project_map.py`

## 規則

1. **架構只認 `docs/ARCHITECTURE.md`**（手寫）與 `docs/ARCHITECTURE-GENERATED.md`（本腳本產生）。
2. 新的分析／報告一律放 `docs/`（分析）或 `docs/backlog/`（待辦診斷），**不要新增根目錄 `.md`**；根目錄既有檔案視為凍結的歷史證據。
3. 任何文件被新文件取代時，在舊檔第一行加 `> SUPERSEDED by <path> (YYYY-MM-DD)`，不要刪除。
4. 這份索引由腳本重新產生，不要手動編輯。

## 統計

- 根目錄報告（凍結歷史）：175
- 資料層文件：114
- 規範（source of truth）：31
- 部署／維運記錄：19
- 待辦／診斷：10
- 前端文件：9
- 其他：6
- 引擎文件：5
- 架構（入口）：2
- 題材規格：1
- **合計：372**

## 根目錄報告（凍結歷史）

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `B70_US_RESEARCH_BATCH07.md` | ChaseLights R4.2 B70 — US Research Batch 07 (us-031 through us-035) | 2026-12-30 | 9 |
| `B71_US_RESEARCH_BATCH08.md` | ChaseLights R4.2 B71 — US Research Batch 08 (us-036 through us-040) | 2026-12-30 | 8 |
| `B72_US_RESEARCH_BATCH09.md` | ChaseLights R4.2 B72 — US Research Batch 09 (us-041 through us-045) | 2026-12-30 | 10 |
| `B73_US_RESEARCH_BATCH10.md` | ChaseLights R4.2 B73 — Alaska Research Batch 10 (us-046 through us-050) | 2026-12-30 | 8 |
| `B74_US_RESEARCH_BATCH11.md` | ChaseLights R4.2 B74 — Alaska Research Batch 11 (us-051 through us-055) | 2026-12-30 | 8 |
| `B75_US_RESEARCH_BATCH12.md` | ChaseLights R4.2 B75 — Alaska Research Batch 12 (us-056 through us-060) | 2026-12-30 | 7 |
| `B76_US_RESEARCH_BATCH13.md` | ChaseLights R4.2 B76 — Alaska Research Batch 13 (us-061 through us-065) | 2026-12-30 | 8 |
| `B77_US_RESEARCH_BATCH14.md` | ChaseLights R4.2 B77 — Alaska Research Batch 14 (us-066 through us-070) | 2026-12-30 | 9 |
| `B78_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B78 Production / Maintenance Handoff | 2026-12-30 | 12 |
| `B79_AURORA_RUNTIME.md` | ChaseLights R4.2 B79 — Location-aware Aurora Runtime Preview | 2026-12-30 | 5 |
| `B80_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B80 Production / Maintenance Handoff | 2026-12-30 | 11 |
| `B83_QIXINGTAN_DIRECTIONAL_CLOUD.md` | B83 — 七星潭北望清水山／清水斷崖貼山雲帶 | 2026-12-30 | 3 |
| `B84_QIXINGTAN_NORTHWARD_VIEWS.md` | B84 — 七星潭北望山海與貼山雲分流 | 2026-12-30 | 3 |
| `B85_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B85 Production / Maintenance Handoff | 2026-12-30 | 10 |
| `B85_QIXINGTAN_OROGRAPHIC_PROXY.md` | B85 — 七星潭地形雲低信心 Proxy | 2026-12-30 | 2 |
| `B86_FIELD_VALIDATION_REGISTRY.md` | B86 — Field Validation Registry | 2026-12-30 | 4 |
| `B86_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B86 Production / Maintenance Handoff | 2026-12-30 | 11 |
| `B87_QINGSHUI_MIST_READABILITY.md` | B87 — 清水斷崖晨霧構圖可讀性 Guard + 狀態文案 | 2026-12-30 | 2 |
| `B88_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B88 Production / Maintenance Handoff | 2026-12-30 | 9 |
| `B88_QINGSHUI_MIST_CAP_HARDENING.md` | B88 — 清水斷崖晨霧 68 分硬上限 Hardening | 2026-12-30 | 1 |
| `B89_FIELD_VALIDATION_REPLAY.md` | B89 — Field Validation Replay Fixture | 2026-12-30 | 3 |
| `B89_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B89 Production / Maintenance Handoff | 2026-12-30 | 6 |
| `B91_DENALI_MOUNTAIN_VISTA_ACCESS.md` | B91 — Denali Mountain Vista Dynamic Access Provider | 2026-12-30 | 3 |
| `B91_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B91 Production / Maintenance Handoff | 2026-12-30 | 9 |
| `B92_QINGSHUI_B81_B82_REGRESSION.md` | B92 — Qingshui Cliff B81/B82 Mainline Verification and Regression Contract | 2026-12-30 | 7 |
| `B93_QINGSHUI_DIRECTIONAL_CONTRAST_HARDENING.md` | B93 — Qingshui Directional Mist Contrast Hardening | 2026-12-30 | 2 |
| `B94_HEHUAN_CLOUD_SEA_COMMENTARY.md` | B94 — 合歡山雲海評語與空間證據一致性修正 | 2026-12-30 | 2 |
| `B95_OPPORTUNITY_CARD_CLARITY.md` | B95 — Opportunity 卡片顯示當日最佳窗口與信心 | 2026-12-30 | 1 |
| `B95_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B95 Production / Maintenance Handoff | 2026-12-30 | 9 |
| `B96_HEHUAN_ELEVATION_LCL_WORDING.md` | B96 — 合歡山空間雲況高度基準與 LCL 文案修正 | 2026-12-30 | 2 |
| `B97_SELECTED_DATE_LABELS.md` | B97 — 所選日期分數／窗口文案一致化 | 2026-12-30 | 1 |
| `B98_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B98 Production / Maintenance Handoff | 2026-12-30 | 9 |
| `B99_QINGSHUI_FIELD_VALIDATION_INTAKE.md` | B99 — Qingshui Field-Validation Intake Contract | 2026-12-30 | 3 |
| `CHANGES.md` | ChaseLights schema 11 — uncapped visibility (2026-12-03) | 2026-12-30 | 8 |
| `CORRECTION.md` | CORRECTION — CL-CLONE+SIGHTLINE figures | 2026-12-30 | 2 |
| `DEPLOY.md` | ChaseLights R4 Place-first Beta deployment | 2026-12-30 | 2 |
| `GFS_RAW_DATA_POC.md` | GFS Raw Data POC | 2026-12-30 | 5 |
| `LOCATION_AUDIT.md` | ChaseLights V5.2 Location Audit | 2026-12-30 | 2 |
| `PHOTOGRAPHY_ENVIRONMENT_LAYERS_ROADMAP.md` | Photography Environment Layers Roadmap | 2026-12-30 | 2 |
| `PLACE_DISCOVERY_SORTING_SPEC_R1.md` | ChaseLights — Place Discovery Sorting & Area Filtering R1 | 2026-12-30 | 4 |
| `PRODUCT_BLUEPRINT.md` | ChaseLights 產品藍圖（PRODUCT_BLUEPRINT） | 2026-12-30 | 19 |
| `R4_BETA_RELEASE.md` | R4 Place-first Beta Release | 2026-12-30 | 0 |
| `SPOT_EXPANSION_PROGRESS.md` | Sequential photography spot expansion | 2026-12-30 | 4 |
| `WEATHERGRID_COVERAGE_SPEC_R4_2.md` | ChaseLights R4.2 — Topic-aware WeatherGrid Coverage Specification | 2026-12-30 | 18 |
| `B138_ZHAORI_HOT_SPRING_WEATHERGRID_COVERAGE.md` | B138 — Zhaori Hot Spring Subject-aware WeatherGrid Coverage | 2026-12-30 | 4 |
| `B139_DONGQING_BAY_WEATHERGRID_COVERAGE.md` | B139 — Dongqing Bay Subject-aware WeatherGrid Coverage | 2026-12-30 | 4 |
| `B140_QINBI_VILLAGE_WEATHERGRID_COVERAGE.md` | B140 — Qinbi Village Subject-aware WeatherGrid Coverage | 2026-12-30 | 3 |
| `B141_JINSHA_VILLAGE_WEATHERGRID_COVERAGE.md` | B141 — Jinsha Village Subject-aware WeatherGrid Coverage | 2026-12-30 | 2 |
| `B142_DEYUE_TOWER_WEATHERGRID_COVERAGE.md` | B142 — Deyue Tower Subject-aware WeatherGrid Coverage | 2026-12-30 | 3 |
| `B143_MOBILE_ADMIN_AREA_PICKER.md` | B143 — Mobile Administrative Area Picker | 2026-12-30 | 3 |
| `B144_WEATHERGRID_CARTOGRAPHIC_BASEMAP.md` | B144 WeatherGrid Cartographic Basemap | 2026-12-30 | 3 |
| `B145_WEATHERGRID_PRODUCTION_SMOKE.md` | B145 WeatherGrid Production Smoke | 2026-12-30 | 3 |
| `B146_WEATHERGRID_OVERLAY_READABILITY.md` | B146 WeatherGrid Overlay Readability | 2026-12-30 | 2 |
| `B147_WEATHERGRID_PRODUCTION_FRESHNESS.md` | B147 WeatherGrid Production Freshness Gate | 2026-12-30 | 1 |
| `B148_WEATHERGRID_WIND_VECTORS.md` | B148 WeatherGrid Wind Vectors | 2026-12-30 | 2 |
| `B149_MOBILE_ADMIN_PRODUCTION_SMOKE.md` | B149 — Mobile Administrative-Area Production Smoke | 2026-12-30 | 1 |
| `B149_WEATHERGRID_WIND_VECTOR_PROOF.md` | B149 WeatherGrid Wind Vector Render Proof | 2026-12-30 | 1 |
| `B150_ICON_GLOBAL_CLOUD_PRIMARY.md` | B150 ICON Global Cloud Primary + GFS Fallback | 2026-12-30 | 5 |
| `B151_CWA_WRF3_WEATHERGRID.md` | B151 CWA WRF 3 km WeatherGrid | 2026-12-30 | 6 |
| `B152_CWA_CLOUD_VERTICAL_DEFINITIONS.md` | B152 — CWA cloud-field verification and model-specific vertical definitions | 2026-12-30 | 4 |
| `B153_JMA_MSM_CLOUD_WEATHERGRID.md` | B153 — JMA MSM 5 km cloud WeatherGrid | 2026-12-30 | 5 |
| `B154_JMA_MSM_AWS_OM_TRANSPORT.md` | B154 — JMA MSM AWS Open Data OM transport | 2026-12-30 | 3 |
| `B155_HIMAWARI9_CLOUD_OBSERVATION_POC.md` | B155 — Himawari-9 observed-cloud POC | 2026-12-30 | 3 |
| `B156_HIMAWARI9_TAIWAN_BROWSER_BUNDLE.md` | B156 — Himawari-9 Taiwan browser bundle | 2026-12-30 | 2 |
| `B156_WEATHERGRID_UI_POLISH.md` | B156 WeatherGrid UI Polish | 2026-12-30 | 3 |
| `B157_HIMAWARI9_SCHEDULED_PUBLISH.md` | B157 — Himawari-9 scheduled WeatherGrid publish | 2026-12-30 | 1 |
| `B157_WEATHERGRID_PROGRESSIVE_INSPECTOR.md` | B157 WeatherGrid Progressive Inspector | 2026-12-30 | 2 |
| `B158_HIMAWARI9_OBSERVED_UI.md` | B158 — Himawari-9 observed mode in WeatherGrid | 2026-12-30 | 2 |
| `B160_WEATHERGRID_MOBILE_UI.md` | B160 — WeatherGrid mobile UI optimization | 2026-12-30 | 2 |
| `B161_WEATHERGRID_CLOUD_READABILITY.md` | B161 — WeatherGrid cloud-percentage readability on mobile-ready UI | 2026-12-30 | 2 |
| `B162_WEATHERGRID_MOBILE_MAP_DECLUTTER.md` | B162 — WeatherGrid mobile map declutter | 2026-12-30 | 1 |
| `B163_WEATHERGRID_MOBILE_INSPECTOR_SUMMARY.md` | B163 — WeatherGrid mobile inspector summary | 2026-12-30 | 1 |
| `B164_WEATHERGRID_MOBILE_SOURCE_HEADER.md` | B164 — WeatherGrid mobile source header | 2026-12-30 | 2 |
| `B165_WEATHERGRID_MOBILE_DENSITY_CACHE.md` | B165 — WeatherGrid mobile density and cache freshness | 2026-12-30 | 2 |
| `B166_CAMS_AOD_WEATHERGRID.md` | B166 — CAMS Global AOD 550 nm WeatherGrid | 2026-12-30 | 2 |
| `B167_CAMS_PM25_WEATHERGRID.md` | B167 CAMS PM2.5 WeatherGrid | 2026-12-30 | 0 |
| `B168R_WEATHERGRID_FOG_HAZE_INSPECTOR.md` | B168R WeatherGrid Fog / Haze Inspector + Replay | 2026-12-30 | 1 |
| `B168_FOG_HAZE_CLASSIFIER.md` | B168 Fog vs Haze Diagnostic Classifier | 2026-12-30 | 1 |
| `B169H_WEATHERGRID_VIEWPORT_CULLING.md` | B169h WeatherGrid viewport culling | 2026-12-30 | 0 |
| `B169I_VIIRS_QUALITY_DISPLAY.md` | B169i VIIRS quality-aware display semantics | 2026-12-30 | 0 |
| `B169J_DARK_SKY_EVIDENCE.md` | B169j Dark-sky environment evidence contract | 2026-12-30 | 1 |
| `B169_VIIRS_NIGHTTIME_LIGHTS.md` | B169 NASA Black Marble / VIIRS Nighttime Lights | 2026-12-30 | 7 |
| `B170A_PHOTOGRAPHY_TRANSPARENCY.md` | B170a Photography Transparency Diagnostic | 2026-12-30 | 2 |
| `B171A_ASTROPHOTOGRAPHY_ENVIRONMENT.md` | B171a Astrophotography environment diagnostic | 2026-12-30 | 1 |
| `B171B_LUNAR_EPHEMERIS.md` | B171b Lunar ephemeris contract | 2026-12-30 | 0 |
| `B171C_LUNAR_DIAGNOSTIC_INTEGRATION.md` | B171c Lunar evidence integration | 2026-12-30 | 0 |
| `B171D_FORECAST_REPLAY_ASTRO.md` | B171d Forecast/replay astrophotography diagnostic wiring | 2026-12-30 | 0 |
| `B171E_VIIRS_SPATIAL_SAMPLING.md` | B171e VIIRS spatial evidence sampling | 2026-12-30 | 1 |
| `B171F_VIIRS_PRODUCTION_PUBLICATION.md` | B171f — VIIRS production publication | 2026-12-30 | 1 |
| `B172_PHOTOGRAPHER_FIRST_AUTO.md` | B172 Photographer-first WeatherGrid AUTO selection | 2026-12-30 | 5 |
| `B173_CWA_DERIVED_PHOTOGRAPHY_FIELDS.md` | B173 — CWA WRF Derived Photography Diagnostics for WeatherGrid V2 | 2026-12-30 | 3 |
| `B174_SCENIC_CANDIDATES_20261002.md` | Scenic candidate research — 2026-10-02 | 2026-12-30 | 5 |
| `B175_CWA_LOW_CLOUD_CALIBRATION.md` | B175 — CWA low-cloud calibration against Himawari-9 | 2026-12-30 | 6 |
| `B28_COMPLETION_HANDOFF.md` | ChaseLights R4.2 B28 Completion Handoff | 2026-12-30 | 7 |
| `B29_RESEARCH_GUIDE_SCORING_HANDOFF.md` | ChaseLights R4.2 B29/B30 Production Handoff | 2026-12-30 | 11 |
| `B32_JP_RESEARCH_BATCH01.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 01 | 2026-12-30 | 16 |
| `B32_JP_RESEARCH_BATCH02.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 02 (research-only start) | 2026-12-30 | 17 |
| `B32_JP_RESEARCH_BATCH03.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 03 | 2026-12-30 | 6 |
| `B32_JP_RESEARCH_BATCH04.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 04 | 2026-12-30 | 3 |
| `B32_JP_RESEARCH_BATCH05.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 05 | 2026-12-30 | 4 |
| `B32_JP_RESEARCH_BATCH06.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 06 | 2026-12-30 | 8 |
| `B32_JP_RESEARCH_BATCH07.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 07 | 2026-12-30 | 4 |
| `B32_JP_RESEARCH_BATCH08.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 08 | 2026-12-30 | 4 |
| `B32_JP_RESEARCH_BATCH09.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 09 | 2026-12-30 | 8 |
| `B32_JP_RESEARCH_BATCH10.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 10 | 2026-12-30 | 11 |
| `B32_JP_RESEARCH_BATCH12.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 12 | 2026-12-30 | 3 |
| `B32_JP_RESEARCH_BATCH13.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 13 | 2026-12-30 | 4 |
| `B32_JP_RESEARCH_BATCH14.md` | ChaseLights R4.2 B32 — Japan Research Migration Batch 14 | 2026-12-30 | 3 |
| `B33_HUALIEN_RESEARCH.md` | B33 花蓮景點插入批次 | 2026-12-30 | 2 |
| `B33_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B33 Production Handoff | 2026-12-30 | 9 |
| `B34_LIUSHISHISHAN_RESEARCH.md` | B34 六十石山攝影點研究 | 2026-12-30 | 1 |
| `B35_LIYU_SUBJECT_MODEL.md` | B35 鯉魚潭題材與能見度模型修正 | 2026-12-30 | 4 |
| `B36_EVIDENCE_AUDIT.md` | B36 Opportunity Evidence Audit — Initial Queue | 2026-12-30 | 4 |
| `B36_EVIDENCE_REVIEW_BATCH01A.md` | B36 Evidence Review Batch 01A — Mist / Cloud Sea | 2026-12-30 | 1 |
| `B36_EVIDENCE_REVIEW_BATCH01B.md` | B36 Evidence Review Batch 01B — Mist / Cloud Sea | 2026-12-30 | 2 |
| `B36_EVIDENCE_REVIEW_BATCH01C.md` | B36 Evidence Review Batch 01C — Remaining Cloud-Sea Scope | 2026-12-30 | 1 |
| `B36_EVIDENCE_REVIEW_BATCH01D.md` | B36 Evidence Review Batch 01D — Mist Semantics | 2026-12-30 | 1 |
| `B37_REFLECTION_EVIDENCE_BATCH01.md` | B37 Reflection Evidence Review — Batch 01 | 2026-12-30 | 1 |
| `B37_REFLECTION_EVIDENCE_BATCH02.md` | B37 Reflection Evidence Review — Batch 02 | 2026-12-30 | 1 |
| `B37_REFLECTION_EVIDENCE_BATCH03.md` | B37 Reflection Evidence Review — Batch 03 / Completion | 2026-12-30 | 2 |
| `B38_ASTRO_EVIDENCE_REVIEW.md` | B38 Astro Evidence Review | 2026-12-30 | 1 |
| `B39_FINAL_EVIDENCE_AUDIT.md` | B39 Final High-Risk Evidence Audit | 2026-12-30 | 3 |
| `B39_SNOW_WATERFALL_EVIDENCE_REVIEW.md` | B39 Snow / Ice / Waterfall Evidence Review | 2026-12-30 | 1 |
| `B40_FINAL_HIGH_RISK_EVIDENCE_REVIEW.md` | B40 Final High-Risk Opportunity Evidence Review | 2026-12-30 | 2 |
| `B42_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B42 Production / Maintenance Handoff | 2026-12-30 | 6 |
| `B49_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B49 Production / Maintenance Handoff | 2026-12-30 | 10 |
| `B50_JP_RESEARCH_BATCH15.md` | B50 Japan Research Batch 15 — jp-027 through jp-031 | 2026-12-30 | 4 |
| `B51_JP_RESEARCH_BATCH16.md` | ChaseLights R4.2 B51 — Japan Research Batch 16 (jp-032 through jp-035) | 2026-12-30 | 6 |
| `B57_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B57 Production / Maintenance Handoff | 2026-12-30 | 9 |
| `B60_SCHEMA11_PAYLOAD_MIGRATION.md` | ChaseLights B60 — Schema 11 Reader-First Payload Migration Plan | 2026-12-30 | 2 |
| `B60_SUMMARY_PAYLOAD_AUDIT.md` | ChaseLights R4.2 B60 — Summary Payload Compatibility Audit | 2026-12-30 | 3 |
| `B61_US_RESEARCH_BATCH01.md` | ChaseLights R4.2 B61 — US Research Batch 01 (us-001 through us-005) | 2026-12-30 | 6 |
| `B62_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B62 Production / Maintenance Handoff | 2026-12-30 | 6 |
| `B63_US_RESEARCH_BATCH02.md` | ChaseLights R4.2 B63 — US Research Batch 02 (us-006 through us-010) | 2026-12-30 | 6 |
| `B64_US_RESEARCH_BATCH03.md` | ChaseLights R4.2 B64 — US Research Batch 03 (us-011 through us-015) | 2026-12-30 | 8 |
| `B65_US_RESEARCH_BATCH04.md` | ChaseLights R4.2 B65 — US Research Batch 04 (us-016 through us-020) | 2026-12-30 | 8 |
| `B66_US_RESEARCH_BATCH05.md` | ChaseLights R4.2 B66 — US Research Batch 05 (us-021 through us-025) | 2026-12-30 | 7 |
| `B68_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B68 Production / Maintenance Handoff | 2026-12-30 | 11 |
| `B69_US_RESEARCH_BATCH06.md` | ChaseLights R4.2 B69 — US Research Batch 06 (us-026 through us-030) | 2026-12-30 | 9 |
| `.hermes.md` | ChaseLights — Hermes Agent 專案規則 | 2026-12-30 | 4 |
| `AUDIT_V5_4.md` | ChaseLights V5.4 audit | 2026-12-30 | 2 |
| `B100_PRODUCTION_HANDOFF.md` | ChaseLights R4.2 B100 Production / Maintenance Handoff | 2026-12-30 | 8 |
| `B101_FIELD_SNAPSHOT_CORE.md` | B101 — Field Snapshot Core | 2026-12-30 | 6 |
| `B103_QINGSHUI_FIRST_LIVE_SNAPSHOT_BASELINE.md` | B103 — First Permanent Qingshui Live Snapshot Baseline | 2026-12-30 | 4 |
| `B104_FIELD_SNAPSHOT_MATRIX_REPLAY.md` | B104 — Cross-Version Field Snapshot Matrix Replay | 2026-12-30 | 2 |
| `B105_QINGSHUI_MORNING_WINDOW_BASELINE.md` | B105 — Qingshui 06:00 Morning-Window Forecast Baseline | 2026-12-30 | 5 |
| `B106_FORECAST_REVISION_COMPARISON.md` | B106 — Forecast Revision Comparison | 2026-12-30 | 8 |
| `B107_SUBJECT_AWARE_VERDICTS.md` | B107 — Subject-aware conversational shooting verdicts | 2026-12-30 | 5 |
| `B109_QINGSHUI_0600_REVISION_STABILITY_SERIES.md` | B109 — Qingshui 06:00 Forecast Revision Stability Series | 2026-12-30 | 5 |
| `B110_QINGSHUI_0600_REVISION_4.md` | B110 — Qingshui 06:00 Forecast Revision #4 | 2026-12-30 | 3 |
| `B111_QINGSHUI_0600_REVISION_5_STABILITY_SEGMENT.md` | B111 — Qingshui 06:00 Forecast Revision #5 and Current Stability Segment | 2026-12-30 | 5 |
| `B112_QINGSHUI_0600_REVISION_6.md` | B112 — Qingshui 06:00 Forecast Revision #6 | 2026-12-30 | 4 |
| `B116_REQUEST_DRIVEN_FIELD_SNAPSHOT_CAPTURE.md` | B116 — Request-Driven Field Snapshot Capture | 2026-12-30 | 6 |
| `B117_GFS_MULTILAYER_WEATHERGRID.md` | B117 GFS Multi-layer WeatherGrid POC | 2026-12-30 | 3 |
| `B118_WEATHERGRID_BROWSER_BUNDLE.md` | B118 WeatherGrid Browser Bundle | 2026-12-30 | 3 |
| `B119_WEATHERGRID_PREVIEW.md` | B119 WeatherGrid Preview UI | 2026-12-30 | 2 |
| `B120_FIELD_OBSERVATION_INTAKE.md` | B120 — Field Observation Intake MVP | 2026-12-30 | 4 |
| `B121_WEATHERGRID_COVERAGE_MIGRATION.md` | B121 WeatherGrid Coverage Migration — Batch 01 | 2026-12-30 | 4 |
| `B122_OPPORTUNITY_AWARE_WEATHERGRID_UI.md` | B122 Opportunity-aware WeatherGrid UI | 2026-12-30 | 5 |
| `B123_PROVIDER_AWARE_WEATHERGRID_FETCH.md` | B123 Provider-aware WeatherGrid Fetch Planning | 2026-12-30 | 4 |
| `B124_WEATHERGRID_CLOUDSEA_COVERAGE.md` | B124 WeatherGrid Coverage Expansion — Spatial Cloud-sea Batch | 2026-12-30 | 3 |
| `B125_FIRST_COMPLETE_PLACE_COVERAGE.md` | B125 First All-topic Place WeatherGrid Coverage | 2026-12-30 | 4 |
| `B126_LIYU_ALL_TOPIC_COVERAGE.md` | B126 Liyu Lake All-topic WeatherGrid Coverage | 2026-12-30 | 5 |
| `B127_QIXINGTAN_ALL_TOPIC_COVERAGE.md` | B127 Qixingtan All-topic WeatherGrid Coverage | 2026-12-30 | 4 |
| `B128_QINGSHUI_ALL_TOPIC_COVERAGE.md` | B128 Qingshui / Chongde All-topic WeatherGrid Coverage | 2026-12-30 | 4 |
| `B129_LOCAL_SUBJECT_COVERAGE.md` | B129 Local-subject WeatherGrid Coverage Batch | 2026-12-30 | 4 |
| `B130_WAIAO_GUEISHAN_COVERAGE.md` | B130 Waiao Gueishan Subject-aware WeatherGrid Coverage | 2026-12-30 | 5 |
| `B131_LAOMEI_GREEN_REEF_COVERAGE.md` | B131 Laomei Green Reef Subject-aware WeatherGrid Coverage | 2026-12-30 | 4 |
| `B132_WEATHERGRID_SCHEDULED_REFRESH.md` | B132 Scheduled Live WeatherGrid Refresh | 2026-12-30 | 4 |
| `B133_DONGYIN_LIGHTHOUSE_COVERAGE.md` | B133 Dongyin Lighthouse Subject-aware WeatherGrid Coverage | 2026-12-30 | 4 |
| `B134_DUOLIANG_WEATHERGRID_COVERAGE.md` | B134 Duoliang Station Subject-aware WeatherGrid Coverage | 2026-12-30 | 4 |
| `B134_RECONCILE_FIELD_OBSERVATION_INTAKE.md` | B134 — Reconcile Field Observation Intake on Current Main | 2026-12-30 | 2 |
| `B135_KUIBISHAN_WEATHERGRID_COVERAGE.md` | B135 Kuibishan Moses-Sea Subject-aware WeatherGrid Coverage | 2026-12-30 | 3 |
| `B136_RECONCILE_SUBJECT_AWARE_VERDICTS.md` | B136 — Reconcile Subject-aware Verdicts on Current Main | 2026-12-30 | 1 |
| `B137_ADMIN_LEVEL1_FILTERS.md` | B137 — Country-aware first-level administrative-area filters | 2026-12-30 | 3 |

## 資料層文件

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `data/v2/audits/discovery/catalog-scoring.md` | CL-DATA-24 全庫景點機械評分（catalog scoring） | 2027-01-02 | 15 |
| `data/v2/weather-pilots/README.md` | W2 hourly-weather pilot binding | 2026-12-30 | 1 |
| `data/v2/staging/template_layering/TIME_SPECIALIZATION_PROPOSAL.md` | 題材條件分層化提案：基底 × 時段特化（v0.1 草案，待 owner 裁定） | 2026-12-30 | 6 |
| `data/v2/templates/quality-configs/README.md` | QUALITY 引擎 v2 規則 schema（CL-DATA-79 Phase 2） | 2026-12-30 | 2 |
| `data/v2/tests/fixtures/task-x/README.md` | Task X contract test fixtures | 2026-12-30 | 0 |
| `data/v2/tests/logs/task-x/RESULTS.md` | Task X actual W2 validation | 2026-12-30 | 3 |
| `data/v2/reviews/TASK_X_HANDOFF.md` | Task X — W2 Research-only index handoff | 2026-12-30 | 9 |
| `data/v2/reviews/W2_TASK_L_RELEASE_REVIEW_2026-10-12.md` | W2 Batch03 發布前研究審查（Task L） | 2026-12-30 | 12 |
| `data/v2/reviews/worker2_batch03_human_zh-TW.md` | ChaseLights V2 Worker 2 Batch 03 — 可審核繁中版 | 2026-12-30 | 8 |
| `data/v2/reviews/worker2_batch04_human_zh-TW.md` | W2 Batch04 — Five researched Places (human readable zh-TW) | 2026-12-30 | 13 |
| `data/v2/staging/gemini_photo_harvest_prompt.md` | 任務：攝影景點代表性照片蒐集（ChaseLights V2） | 2026-12-30 | 2 |
| `data/v2/staging/mountain_view_owner_checklist.md` | mountain_view legacy 重新歸類 — 未決清單（勾選後整檔傳回） | 2026-12-30 | 16 |
| `data/v2/staging/genre_review/FINAL_ALL_408_verdicts.md` | Round2 總審閱（408 機會） | 2026-12-30 | 5 |
| `data/v2/staging/genre_review/README.md` | Genre Review Registry — 單一入口 | 2026-12-30 | 2 |
| `data/v2/indexes/research/README.md` | W2 Task X research index | 2026-12-30 | 6 |
| `data/v2/migration/GOVERNANCE_DECISION_NO_REVIEW_GATE_20261022.md` | Governance decision — cancellation of the human re-review gate (owner decision,  | 2026-12-30 | 2 |
| `data/v2/audits/cl-data-58-fix-notes.md` | CL-DATA-58 fix notes (2026-11-10) | 2026-12-30 | 2 |
| `data/v2/audits/cl-data-71_cloud_base_height_audit.md` | CL-DATA-71 高度敏感題材契約審計（雲底高度窗 / cloud_base_height） | 2026-12-30 | 4 |
| `data/v2/audits/cl-data-75-unit-audit.md` | CL-DATA-75 §2 單位稽核 — 現行管線 visibility / snow_depth 實存單位 vs 規格標準 | 2026-12-30 | 3 |
| `data/v2/audits/cl-data-77-audit.md` | CL-DATA-77 — 低天氣光影依賴 13 筆處置審計 ＋ 方位幾何補齊 | 2026-12-30 | 7 |
| `data/v2/audits/cl-data-78-phase1-notes.md` | CL-DATA-78 Phase 1 施工紀錄 — spec-quality-engine.md §2＋§1.2 尾巴 | 2026-12-30 | 3 |
| `data/v2/audits/cl-data-81-audit.md` | CL-DATA-81 audit — 海景日出補能見度 / 星空契約月光去重 / 弱點清單同步 / jp-002–022 題材名翻譯 | 2026-12-30 | 4 |
| `data/v2/audits/cl_wg30_pilot_wedges.md` | CL-WG-30 批次 1（資料修正）— 試點 10 景點處置紀錄 | 2026-12-30 | 4 |
| `data/v2/audits/design-review-1.md` | ChaseLights 設計審計 design-review-1 | 2026-12-30 | 13 |
| `data/v2/audits/design-review-2.md` | ChaseLights 設計審計 design-review-2 — 手機逐小時預報卡重設計 | 2026-12-30 | 9 |
| `data/v2/audits/factcheck_ak.md` | 事實查證掃描 batch 6/6 — ak 景點複查（us-041/044/052/057/063/065）＋ hi 空狀態確認 | 2026-12-30 | 4 |
| `data/v2/audits/factcheck_jp.md` | JP 區事實查核掃描（batch 3/6）— factcheck_jp | 2026-12-30 | 7 |
| `data/v2/audits/factcheck_tw_a.md` | 事實查證掃描報告 — batch 1/6（tw-001–tw-030） | 2026-12-30 | 16 |
| `data/v2/audits/factcheck_tw_b.md` | 事實查證掃描 batch 2/6 — tw-031–tw-086 | 2026-12-30 | 4 |
| `data/v2/audits/factcheck_us_b.md` | Fact-check scan — batch 5/6: us 區後半（us-049–us-096） | 2026-12-30 | 5 |
| `data/v2/audits/factcheck_us_conflict_recheck.md` | CL-DATA-22 — us-025–048 四筆 CONFLICT web 複驗（修正第二波） | 2026-12-30 | 5 |
| `data/v2/audits/gemini-audit-verification.md` | Gemini 異常稽核清單事實查證（tw-/us- 景點題材條件） | 2026-12-30 | 14 |
| `data/v2/audits/photo_brief_pilot_20261106.md` | 攝影師委託書試點稽查（photo_brief_pilot_20261106） | 2026-12-30 | 97 |
| `data/v2/audits/round11-recovery-20261110.md` | Round 11 挑戰者質疑清單重建（2026-11-10） | 2026-12-30 | 11 |
| `data/v2/audits/round8-live-audit-20261109.md` | Round 8 Live Audit — chaselights.app (2026-11-09) | 2026-12-30 | 9 |
| `data/v2/audits/spec-quality-engine.md` | ChaseLights 攝影題材規則重構與 QUALITY 計分引擎規格書 | 2026-12-30 | 6 |
| `data/v2/audits/design-gaps/round16.md` | Design gaps — round 16（九州批次，CL-DATA-68） | 2026-12-30 | 3 |
| `data/v2/audits/discovery/CL-DATA-26-v2-reeval.md` | CL-DATA-26 — rubric v2 候選重評報告（2026-11-07） | 2026-12-30 | 5 |
| `data/v2/audits/discovery/_photoexp_glazelight.md` | 夢幻季節限定 全台 雲海琉璃光 攝影攻略地圖41處（Google地圖、定位點、觀測建議） | 2026-12-30 | 22 |
| `data/v2/audits/discovery/cl-data-31-rubric-v3-redraw.md` | CL-DATA-31 — rubric v3 納入線重劃與 218 景點健康度 | 2026-12-30 | 7 |
| `data/v2/audits/discovery/cl-data-32-southern-japan-report.md` | CL-DATA-32 景點發現報告 — 日本南部（關西以西／九州／四國／中國地方） | 2026-12-30 | 4 |
| `data/v2/audits/discovery/cl-data-42-acadia-np-cadillac-mountain.md` | CL-DATA-42 dossier — Acadia NP – Cadillac Mountain (us-098) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-artists-bluff-franconia-notch.md` | CL-DATA-42 dossier — Artists Bluff, Franconia Notch (us-104) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-badlands-np-big-badlands-overlook.md` | CL-DATA-42 dossier — Badlands NP – Big Badlands Overlook (us-097) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-big-bend-np-santa-elena-canyon.md` | CL-DATA-42 dossier — Big Bend NP – Santa Elena Canyon (us-106) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-haystack-rock-cannon-beach.md` | CL-DATA-42 dossier — Haystack Rock, Cannon Beach (us-103) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-mono-lake-south-tufa.md` | CL-DATA-42 dossier — Mono Lake – South Tufa (us-100) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-multnomah-falls.md` | CL-DATA-42 dossier — Multnomah Falls (us-102) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-pictured-rocks-nl-miners-castle.md` | CL-DATA-42 dossier — Pictured Rocks NL – Miners Castle (us-105) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-shenandoah-np-hawksbill.md` | CL-DATA-42 dossier — Shenandoah NP – Hawksbill (us-099) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-42-thor-s-well.md` | CL-DATA-42 dossier — Thor's Well (us-101) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-banzai-pipeline-sunset.md` | CL-DATA-43 dossier — 邦載管道夕照 (us-118) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-beluga-point-turnagain.md` | CL-DATA-43 dossier — 白鯨角・特納甘灣夕照 (us-109) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-brooks-falls-katmai.md` | CL-DATA-43 dossier — 布魯克斯瀑布・鮭魚道水景 (us-111) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-exit-glacier-kenai-fjords.md` | CL-DATA-43 dossier — 出口冰河・冰河舌谷景 (us-107) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-haleakala-summit-sunrise.md` | CL-DATA-43 dossier — 哈雷阿卡拉山頂雲海日出 (us-113) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-halemaumau-crater-kilauea.md` | CL-DATA-43 dossier — 哈雷茂茂火山口夜空 (us-112) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-kalalau-lookout-na-pali.md` | CL-DATA-43 dossier — 卡拉勞山谷雲霧眺望 (us-114) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-makapuu-lighthouse-sunrise.md` | CL-DATA-43 dossier — 馬卡普燈塔日出 (us-117) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-maunakea-vis-milky-way.md` | CL-DATA-43 dossier — 冒納凱亞遊客站銀河 (us-115) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-murphy-dome-aurora.md` | CL-DATA-43 dossier — 墨菲穹丘極光 (us-108) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-thompson-pass-snow-corridor.md` | CL-DATA-43 dossier — 湯普森山口雪牆 (us-110) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/cl-data-43-waipio-valley-lookout.md` | CL-DATA-43 dossier — 威皮歐山谷晨光 (us-116) | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-bihoro-pass.md` | CL-DATA-23 dossier — 美幌峠（屈斜路湖雲海・朝焼け） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-ginzan-onsen.md` | CL-DATA-23 dossier — 銀山温泉（雪灯り・ガス灯） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-hakkoda-juhyo.md` | CL-DATA-23 dossier — 八甲田山樹氷 | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-hokkaido.md` | CL-DATA-23 景點發現試跑 — 日本北區 dossier：北海道 | 2026-12-30 | 3 |
| `data/v2/audits/discovery/jp-north-juniko-aoike.md` | CL-DATA-23 dossier — 十二湖 青池（白神山地） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-moriyoshi-juhyo.md` | CL-DATA-23 dossier — 森吉山樹氷（阿仁スキー場・樹氷平） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-oirase-stream.md` | CL-DATA-23 dossier — 奥入瀬渓流（紅葉・渓流） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-patchwork-road.md` | CL-DATA-23 dossier — パッチワークの路（ケンとメリーの木） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-shiretoko-ryuhyo.md` | CL-DATA-23 dossier — 知床・ウトロ 流氷（オロンコ岩・流氷原） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-shortlist.md` | CL-DATA-23 — jp-north discovery shortlist（首輪試跑：日本北區） | 2026-12-30 | 6 |
| `data/v2/audits/discovery/jp-north-tazawako-morning-mist.md` | CL-DATA-23 dossier — 田沢湖（朝霧・辰子像・朝焼け） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-tohoku.md` | CL-DATA-23 景點發現試跑 — 日本北區 dossier：東北 | 2026-12-30 | 3 |
| `data/v2/audits/discovery/jp-north-tokachi-bogakudai.md` | CL-DATA-23 dossier — 十勝岳望岳台（雲海・朝陽） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-tsutanuma-morning-glow.md` | CL-DATA-23 dossier — 蔦沼 朝焼け | 2026-12-30 | 1 |
| `data/v2/audits/discovery/jp-north-zao-juhyo.md` | CL-DATA-23 dossier — 蔵王樹氷（スノーモンスター・蔵王連峰） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/scenic-v3-full.md` | CL-DATA-30 景色優美評分 v3 全庫報告（218 景點） | 2026-12-30 | 214 |
| `data/v2/audits/discovery/tw-beiguan-tide-park.md` | 候選景點 dossier：北關海潮公園（Beiguan Tide Park） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/tw-cuifeng-lake.md` | 候選景點 dossier：翠峰湖環山步道觀景點（Cuifeng Lake Viewpoints） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-dashan-43k-cloudsea.md` | 候選景點 dossier：大雪山森林遊樂區43K觀景台（Daxueshan 43K Cloud-sea Viewpoint） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-dongju-lighthouse.md` | 候選景點 dossier：東莒燈塔（東犬燈塔）（Dongju (Dongquan) Lighthouse） | 2026-12-30 | 3 |
| `data/v2/audits/discovery/tw-fushoushan-farm.md` | 候選景點 dossier：福壽山農場觀景點（Fushoushan Farm） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-guanwu-zhenshan.md` | 候選景點 dossier：觀霧榛山步道觀景點（Guanwu Zhenshan Trail Viewpoint） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-haowanjiao.md` | 候選景點 dossier：半天寮好望角（Haowanjiao Cape, Houlong） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/tw-jialulan-coast.md` | 候選景點 dossier：加路蘭海岸遊憩區（Jialulan Recreation Area） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/tw-qingjing-farm.md` | 候選景點 dossier：清境農場霧上觀景帶（Qingjing Farm Mist Ridge） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-qingtiangang.md` | 候選景點 dossier：擎天崗草原（Qingtiangang Grassland） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-shortlist.md` | TW 候選景點短名單（rubric v3：景色優美單維度） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-smangus.md` | 候選景點 dossier：司馬庫斯部落觀景點（Smangus, Jianshi） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/tw-tatajia-couple-trees.md` | 候選景點 dossier：塔塔加夫妻樹／鹿林山觀景點（Tataka Couple Trees & Lulinshan） | 2026-12-30 | 2 |
| `data/v2/audits/discovery/tw-wangyou-forest.md` | 候選景點 dossier：忘憂森林（Wangyou Forest, Zhushan） | 2026-12-30 | 1 |
| `data/v2/audits/discovery/tw-weishui-hill.md` | 候選景點 dossier：渭水之丘／櫻花陵園（Weishui Hill, Jiaoxi） | 2026-12-30 | 2 |
| `data/v2/audits/CL-DATA-21_data_chain_audit.md` | CL-DATA-21 資料鏈稽查 — 首頁卡片 ↔ V2 evaluations 同源（藍圖 §1.3） | 2026-12-30 | 4 |
| `data/v2/audits/batch04_independent_review_2026-10-15.md` | W2 Batch04 — independent R1 review (Task Q) | 2026-12-30 | 6 |
| `data/v2/audits/batch04_proportionate_review_handoff.md` | W2 Batch04 — R1 proportionate review handoff | 2026-12-30 | 4 |
| `data/v2/audits/challenger-15-conditions-audit.md` | CHALLENGER-15 — 全題材條件正確性總審計（data/v2/templates/ + 契約抽樣） | 2026-12-30 | 20 |
| `data/v2/audits/challenger_round12.md` | ChaseLights 挑戰者審查 — 第 12 輪（jp 區 jp-065..jp-074） | 2026-12-30 | 13 |
| `data/v2/audits/challenger_round12_us.md` | Challenger Round12 — us-147..158（CL-DATA-53 剩餘批次，知識隔離） | 2026-12-30 | 20 |
| `data/v2/audits/challenger_round13.md` | Challenger Round13 — jp-001..008（北海道—東北 8 景點，知識隔離） | 2026-12-30 | 19 |
| `data/v2/audits/challenger_round14.md` | ChaseLights 挑戰者審查 第 14 輪（jp-009–jp-016） | 2026-12-30 | 16 |
| `data/v2/audits/challenger_round15.md` | ChaseLights Challenger Round 15 — jp-017 ~ jp-024（知識隔離協定） | 2026-12-30 | 8 |
| `data/v2/audits/challenger_round5_findings.md` | Challenger Round 5 (2026-11-08) — adjudication ledger | 2026-12-30 | 1 |
| `data/v2/audits/challenger_round6.md` | ChaseLights Challenger Round 6 — 離島（澎湖／馬祖／綠島／蘭嶼）卡片輪審 | 2026-12-30 | 12 |
| `data/v2/audits/cl-data-16-fix-notes.md` | CL-DATA-16 事實查證修正第一波 — 執行記錄（2026-11-06） | 2026-12-30 | 3 |
| `data/v2/audits/cl-data-18-fix-notes.md` | CL-DATA-18 人審閘門改制：AI 查證取代 — 執行記錄（2026-11-06） | 2026-12-30 | 3 |
| `data/v2/audits/agli/agli-final.md` | AGLI v2 雙榜最終報告 — CL-DATA-50（2026-11-09） | 2026-12-30 | 1 |
| `data/v2/audits/agli/agli-jp-full.md` | AGLI 日本全量評分 — CL-DATA-48 | 2026-12-30 | 4 |
| `data/v2/audits/agli/agli-method-v1.md` | AGLI 制度檔（台灣試評版）— CL-DATA-44 | 2026-12-30 | 5 |
| `data/v2/audits/agli/agli-method.md` | AGLI 制度檔 v2（雙榜制）— CL-DATA-50 定案實施 | 2026-12-30 | 4 |
| `data/v2/audits/agli/agli-tw-full.md` | AGLI 台灣全量對帳（93 景點）最終版 — CL-DATA-47 | 2026-12-30 | 9 |
| `data/v2/audits/agli/agli-us-full.md` | AGLI 美國＋阿拉斯加＋夏威夷全量評分 — CL-DATA-49（2026-11-09） | 2026-12-30 | 3 |
| `data/v2/audits/agli/agli-version-compare.md` | AGLI 版本對照（v1 單榜 → v2 雙榜，全庫 261） | 2026-12-30 | 2 |

## 規範（source of truth）

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `AGENTS.md` | AGENTS.md — ChaseLights contributor and coding-agent rules | 2027-01-02 | 4 |
| `specs/v2/tests/logs/task-w-task-u-followup/RESULTS.md` | Task U attachment follow-up — actual W1 results | 2026-12-30 | 2 |
| `specs/v2/tests/logs/task-w/RESULTS.md` | Task W actual W1 validation | 2026-12-30 | 2 |
| `specs/v2/ACCESS_ADVISORY_SPEC.md` | ChaseLights V2 — Non-scoring Access Advisory Policy | 2026-12-30 | 2 |
| `specs/v2/ADR_0001_READINESS.md` | ADR-0001: Separate canonical readiness from runtime availability | 2026-12-30 | 1 |
| `specs/v2/ARCHITECTURE_SPEC.md` | ChaseLights V2 — Architecture and Product Specification | 2026-12-30 | 5 |
| `specs/v2/ASTRONOMY_WINDOW_SPEC_V0_1.md` | ChaseLights V2 — M6a Solar Window Contract v0.1 | 2026-12-30 | 7 |
| `specs/v2/CAMERA_AREA_COMPOSITION_POLICY.md` | V2 photography composition and optional viewpoint policy | 2026-12-30 | 5 |
| `specs/v2/CODEX_CLOUD_RUNBOOK.md` | ChaseLights V2 — Codex Cloud mobile onboarding and first batch | 2026-12-30 | 5 |
| `specs/v2/DATA_SOURCE_TIERING_SPEC.md` | Data Source Tiering Spec（跨地區資料源分級架構） | 2026-12-30 | 5 |
| `specs/v2/DATE_QUERY_CONTRACT_V0_1.md` | U-W4-02B — Date, local-day and query contract v0.1 | 2026-12-30 | 8 |
| `specs/v2/FREE_COMPOSITION_SPEC.md` | ChaseLights V2 — Free composition and optional viewpoint policy | 2026-12-30 | 7 |
| `specs/v2/GENRE_CONDITION_TEMPLATES.md` | 通用題材條件設計規範（Genre Condition Templates）v0.1 | 2026-12-30 | 18 |
| `specs/v2/GOVERNANCE_SPEC.md` | V2 Readiness and Release Governance | 2026-12-30 | 2 |
| `specs/v2/HOURLY_WEATHER_PILOT_GATE_V0_1.md` | First hourly weather-information pilot gate v0.1 | 2026-12-30 | 15 |
| `specs/v2/PLACE_INDEX_CONTRACT_V0_1.md` | U-W4-02A — Place index v0.1 | 2026-12-30 | 8 |
| `specs/v2/R4_2_TO_V2_MATRIX.md` | ChaseLights R4.2 to V2 migration matrix | 2026-12-30 | 2 |
| `specs/v2/README.md` | ChaseLights V2 specification index | 2026-12-30 | 5 |
| `specs/v2/SPOT_CONDITION_BINDINGS.md` | 景點題材條件綁定（Spot Condition Bindings）v0.1 | 2026-12-30 | 6 |
| `specs/v2/TASK_U_REFERENCE_RECONCILIATION.md` | Task U attachment — bounded Task W reconciliation | 2026-12-30 | 4 |
| `specs/v2/TASK_W_HANDOFF.md` | Task W — W1 shared-contract handoff | 2026-12-30 | 11 |
| `specs/v2/TOPICS_FAVORITES_SORT_CONTRACT_V0_1.md` | U-W4-02C — Topics, favorites and sorting v0.1 | 2026-12-30 | 10 |
| `specs/v2/W2_PROPORTIONATE_REVIEW_PROPOSAL.md` | V2 W2 proportionate research review policy (proposal) | 2026-12-30 | 5 |
| `specs/v2/W2_V1_PARITY_PROGRESSION_PROPOSAL.md` | W1 proposal — V1 information parity as W2 migration progression gate | 2026-12-30 | 5 |
| `specs/v2/WEATHER_SOURCE_NWS_SPEC_V0_1.md` | ChaseLights V2 M6b: NWS Raw Gridpoint Provenance Contract v0.1 | 2026-12-30 | 4 |
| `specs/v2/WORKER_CONTRACTS.md` | ChaseLights V2 Worker Ownership | 2026-12-30 | 1 |
| `specs/v2/tests/fixtures/hourly/README.md` |  | 2026-12-30 | 0 |
| `specs/v2/tests/fixtures/task-w/README.md` | Task W contract fixtures | 2026-12-30 | 0 |
| `specs/v2/tests/logs/hourly-pilot-gate-20261019/RESULTS.md` | W1/W2 hourly pilot gate validation — 2026-10-19 | 2026-12-30 | 2 |
| `NAVIGATION_SPEC_R4_2.md` | ChaseLights R4.2 — Navigation Target Specification | 2026-12-30 | 10 |
| `RESEARCH_EVIDENCE_SPEC_R4_2.md` | ChaseLights Research Evidence Specification R4.2 | 2026-12-30 | 54 |

## 部署／維運記錄

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `workers/api/DEPLOYMENT-API02.md` | CL-API-02 deployment evidence (2026-11-10 UTC) | 2026-12-30 | 3 |
| `workers/api/DEPLOYMENT-API03.md` | CL-API-03 deployment evidence (2026-11-10 UTC) | 2026-12-30 | 3 |
| `workers/api/DEPLOYMENT.md` | CL-API-01 deployment evidence (2026-11-09 UTC) | 2026-12-30 | 1 |
| `ops/v2/logs/20261010-local/summary.md` | V2 integration: PASS | 2026-12-30 | 0 |
| `ops/v2/reviews/BATCH03_EVIDENCE_RECHECK_2026-10-12.md` | ChaseLights V2 — Batch03 official-source recheck (independent W5 post-release au | 2026-12-30 | 9 |
| `ops/v2/reviews/BETA_FIRST_RELEASE_503.md` | Beta first release · Issue #503 | 2026-12-30 | 2 |
| `ops/v2/reviews/PHOTOGRAPHY_TOPICS_FIRST_20261019.md` | W5 Photography Topics First integration | 2026-12-30 | 7 |
| `ops/v2/reviews/TASK_R_CHECKLIST.md` | V2 Release Readiness Checklist | 2026-12-30 | 4 |
| `ops/v2/reviews/TASK_R_RELEASE_READINESS.md` | ChaseLights V2 — Task R Release Readiness | 2026-12-30 | 15 |
| `ops/v2/reviews/TASK_V_INTEGRATION.md` | Task V — W5 integration of U-W4-01 and release tools | 2026-12-30 | 6 |
| `ops/pages/README.md` | ops/pages — Cloudflare Pages whitelist publisher | 2026-12-30 | 3 |
| `ops/pages/r2-plan.md` | Step ② — move the heavy data plane to R2 | 2026-12-30 | 5 |
| `ops/pages/self-hosted-runner.md` | Self-hosted Windows runner (Plan A) | 2026-12-30 | 3 |
| `ops/pages/step3-split-plan.md` | Step ③ — A+B dual-track split (inventory + order) | 2026-12-30 | 4 |
| `ops/v2/GOVERNANCE_DECISION_HOURLY_GATE_SUBTREE_20261022.md` | Governance decision — hourly gate integrity checks realign to subtree level (own | 2026-12-30 | 3 |
| `ops/v2/INTEGRATION_CI.md` | W5 Access Advisory Integration — 2026-10-12 | 2026-12-30 | 4 |
| `ops/v2/RELEASE_GATE.md` | ChaseLights V2 — Release state, residual review and next gates | 2026-12-30 | 7 |
| `ops/v2/evidence/open-meteo-one-shot-20261019/REPORT.md` | Open-Meteo × 七星潭 one-shot provider acceptance | 2026-12-30 | 6 |
| `ops/v2/logs/20261010-local/README.md` | Local execution evidence | 2026-12-30 | 0 |

## 待辦／診斷

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `docs/backlog/README.md` | Backlog — third wave (deferred, not blocking the current release) | 2026-12-30 | 2 |
| `docs/backlog/cl-data-132-jp2b-root-cause.md` | CL-DATA-132 — Japan batch-2b: why 21 of 27 camera points were 1–89 km off | 2026-12-30 | 7 |
| `docs/backlog/cl-data-85-valley-cloud-sea.md` | CL-DATA-85 — 山頂＋谷地雙格點雲海模型 | 2026-12-30 | 2 |
| `docs/backlog/cl-phys-11-koschmieder-visibility.md` | CL-PHYS-11 — derive true meteorological visibility from CAMS AOD (backlog) | 2026-12-30 | 1 |
| `docs/backlog/cl-ui-115-experience-and-visual-unification.md` | CL-UI-115 — Experience and visual unification (owner spec, 2026-11-27) | 2026-12-30 | 9 |
| `docs/backlog/cl-ui-118-card-hierarchy.md` | CL-UI-118 — Homepage card hierarchy and alignment (owner spec, 2026-11-27) | 2026-12-30 | 4 |
| `docs/backlog/cl-ui-119-cloud-base-icon.md` | CL-UI-119 — a distinct icon for the cloud-base chip (owner spec, 2026-11-28) | 2026-12-30 | 2 |
| `docs/backlog/cross-region-shortlist.md` | 跨區比較清單（shortlist / compare） | 2026-12-30 | 1 |
| `docs/backlog/hourly-plane-bundle-sync.md` | hourly 平面 ↔ bundle 時差對齊 | 2026-12-30 | 1 |
| `docs/backlog/photographer-decision-inputs.md` | 攝影師決策輸入：月相／銀心方位／拍攝方位角／車程停車 | 2026-12-30 | 2 |

## 前端文件

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `apps/web-v2/tests/logs/photography-topics-first-20261019/REPORT.md` | W4 Photography Topics First — independent review handoff | 2026-12-30 | 6 |
| `apps/web-v2/tests/logs/task-a-20261011/REPORT.md` | Task A — W4 真實資料、多語系回歸驗證 | 2026-12-30 | 5 |
| `apps/web-v2/tests/logs/task-f-20261011/REPORT.md` | W4 Task F — actual local acceptance (2026-10-11) | 2026-12-30 | 4 |
| `apps/web-v2/tests/logs/u-w4-01/REPORT.md` | U-W4-01 — real implementation evidence | 2026-12-30 | 6 |
| `apps/web-v2/tests/logs/cl-ui-86/REPORT.md` | CL-UI-86 — mockup-cards.html 對照報告（Stage 2a） | 2026-12-30 | 4 |
| `apps/web-v2/tests/logs/cl-ui-87/REPORT.md` | CL-UI-87 — mockup-forecast.html 對照報告（Stage 2b） | 2026-12-30 | 6 |
| `apps/web-v2/README.md` | ChaseLights V2 — photography home and research browser | 2026-12-30 | 15 |
| `apps/web-v2/audits/design-mockups/clui114-basemap-ab-notes.md` | CL-UI-114 — 深色底圖地形改善 A/B 截圖與雲層可讀性評註 | 2026-12-30 | 6 |
| `apps/mobile/README.md` | ChaseLights Mobile — Capacitor APP shell (CL-APP-01) | 2026-12-30 | 2 |

## 其他

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `docs/WORKSPACE.md` | 工作區與磁碟政策（2027-01-02 重整後） | 2027-01-02 | 2 |
| `docs/worktree-inventory.md` | Worktree 盤點（自動產生） | 2027-01-02 | 22 |
| `docs/DOC-INDEX.md` | 文件索引（自動產生，勿手改） | 2027-01-02 | 44 |
| `docs/UGC_BLUEPRINT-critique-r1.md` | 攝影氣象站 UGC 長期藍圖批判報告（第一版） | 2026-12-30 | 1 |
| `docs/UGC_BLUEPRINT.md` | UGC 長期藍圖：使用者共建的攝影氣象資料庫 | 2026-12-30 | 8 |
| `assets/brand/README.md` | ChaseLights brand assets (task CL-APP-05) | 2026-12-30 | 1 |

## 引擎文件

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `packages/core-v2/README.md` | Worker 3 V2 deterministic evaluator | 2026-12-30 | 5 |
| `packages/core-v2/tests/evidence/open-meteo-hourly-20261019/REPORT.md` | W3 Open-Meteo hourly RAW_ONLY pilot — execution evidence | 2026-12-30 | 10 |
| `packages/core-v2/tests/evidence/open-meteo-hourly-20261023/REPORT.md` | W3 Open-Meteo hourly RAW_ONLY pilot — independent live capture (second one-shot) | 2026-12-30 | 3 |
| `packages/core-v2/tests/fixtures/open-meteo/README.md` | Synthetic Open-Meteo-shaped input | 2026-12-30 | 0 |
| `packages/models-v2/README.md` | W3 M6a: First deterministic solar WINDOW model | 2026-12-30 | 4 |

## 架構（入口）

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `docs/ARCHITECTURE-GENERATED.md` | 架構索引（自動產生，勿手改） | 2027-01-02 | 6 |
| `docs/ARCHITECTURE.md` | ChaseLights 架構總圖（唯一入口） | 2027-01-02 | 8 |

## 題材規格

| 檔案 | 標題 | 更新 | KB |
|---|---|---|---|
| `docs/genre-specs/01-misty_forest.md` | 01 — misty_forest（森林霧）定案規格 | 2026-12-30 | 6 |

