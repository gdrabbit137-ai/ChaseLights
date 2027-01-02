# ChaseLights 架構總圖（唯一入口）

> 這份文件是**手寫的敘述性地圖**，回答「什麼東西在哪、誰產生誰、判定怎麼算」。
> 可計數的部分（條件清單、題材分佈、gate 列表、文件索引）由
> `python ops/docs/build_project_map.py` 產生到
> [`ARCHITECTURE-GENERATED.md`](ARCHITECTURE-GENERATED.md) 與 [`DOC-INDEX.md`](DOC-INDEX.md)。
> **改動契約、gate、或新增引擎後，重跑這支腳本。**
>
> 最後人工更新：2027-01-02

---

## 0. 三句話講完

1. **線上站（chaselights.app）的「推薦／可拍／不宜」是 Legacy 引擎算的**，不是 V2。
2. **V2 契約引擎是另一條路**，輸出 GUIDANCE（永遠不會說「推薦」），目前主要給 web-v2 與 iOS 的資料層。
3. 兩套引擎**同時存在、各算各的**，這就是為什麼同一景點會有兩種說法，也是本文件要固定的最大不確定性。

---

## 1. 五層結構

```
氣象來源                抓取／計算                  判定                    產物                        顯示
─────────              ───────────               ─────                 ─────                       ─────
Open-Meteo 預報  ┐
Open-Meteo 空氣  ├→  fetch_data.py      ─┐
Open-Meteo 海象  │   （單位轉換、快取、   │
潮汐 API         │     能見度、雲底）     │
天文（自算）     ┘                      │
                                        ├→ evaluate_tag_condition()  → tw_weather.json          → index.html
                                        │   （Legacy 逐時評分）        weather_details/*.json   → assets/app.js
                                        │                                    │
                                        │                                    └→ app/v1/*.json → iOS / R2
                                        │
data/v2/opportunities/*.json  ┐
（890 條契約，27 題材）        ├→ evaluate_batch.py  → evaluations-latest.json  → apps/web-v2
adapters/open_meteo_batch.py ─┘   （V2 契約引擎）      evaluations-details/      → app/v1 builder
```

---

## 2. 引擎清單（誰是真相）

| # | 引擎 | 入口 | 狀態 | 產物 | 語意 |
|---|---|---|---|---|---|
| A | **Legacy 評分** | `analyze_weather.py` → `fetch_data.py` | **線上生效** | `tw_weather.json`、`weather_details/*.json` | 推薦／可拍／不宜（分數制） |
| B | **V2 契約引擎** | `packages/core-v2/tools/evaluate_batch.py` | 線上（GUIDANCE） | `apps/web-v2/evaluations-latest.json` | GUIDANCE_SATISFIED／UNFAVORABLE／NOT_EVALUABLE |
| C | fog_state_v2 | `evaluate_batch.py` 內，`FOG_STATE_V2_ENABLED=False` | **關閉** | 影子 log | 四型霧判定（平流／地形／輻射／海岸） |
| D | 白牆機率 | `packages/core-v2/tools/fog_probability.py` | 關閉 | 回測 JSON | L1 集合 + L4 層內飽和 → p_white_wall |
| E | 雲海診斷 | `cloudsea-workshop/tools/cloudsea_diag.py`（**repo 外**） | 研究用 | 診斷報告 | G1–G7 序列關卡 |

**只有 A 會影響使用者看到的「推薦」按鈕。** B/C/D/E 都不會。

排程：

- A：`.github/workflows/update_weather.yml`，每 3 小時（`cancel-in-progress: true`，手動 dispatch 會被下一輪砍掉）
- B：`.github/workflows/update_evaluations.yml`，cron `40 */3`，另有 watchdog 由 A 的 workflow 觸發

---

## 3. 判定流程（逐步）

### 3.1 Legacy（引擎 A）—— 每小時 × 每題材

```
對每個 spot（regions.py 的 REGIONS）：
  for 每個題材 tag in spot.themes:
      1. 資料完整性  _missing_required_weather_inputs(theme, item)
         → 缺料：35 分 WEATHER_DATA_LIMITED（不假裝有判定）
         → access 關閉：15 分 ACCESS_TIME_LIMITED
      2. 題材專屬規則  evaluate_tag_condition() 內的分支
         （藍調窗、夜景窗、銀河高度、雲海逆溫、霧、倒影、銀合歡…）
      3. raw 分數 → _calibrate_score() → _eligibility_cap() → _apply_light_pollution()
      4. 產生 status_key / indicator_key / factors（factors 就是卡片上那幾行理由）
  取最高分題材 → best_theme / best_tag
```

重點：**卡片上的「低雲太厚，山頭沒入雲中」這類文字來自 `factors`，由 `_build_factors()` 產生**，不是前端硬寫。前端只在 `assets/app.js:5404` 有字典把 metric 名翻成句子。

### 3.2 V2（引擎 B）—— 每小時 × 每契約

```
1. 光線／時間窗 gate（light_window、city_night_window、golden_hour_window…）
2. 條件解析：契約的 condition_contract.conditions[] → _cell_value(adapter cells)
3. 分層判定：
     REQUIRED FAIL → 該小時 UNFAVORABLE
     REQUIRED UNKNOWN → NOT_EVALUABLE
     其餘 → GUIDANCE_SATISFIED；QUALITY 只加減分
4. 全域 gate（13 個 EVALGATE-*）：in_cloud_fog、fog_visibility、data_floor、
   data_contradiction、air_quality、season、venue-hours、daylight-only、
   low-cloud advisory、mid-cloud advisory、cloud-sea-inversion…
5. 日彙總：good_hours + hour_counts
```

---

## 4. 門檻住在哪裡（三個地方，不是一個）

| 位置 | 內容 | 改動影響 |
|---|---|---|
| `fetch_data.py` | Legacy 常數（`THEME_REQUIRED_WEATHER_INPUTS`、`FACTOR_TEMPLATES`、各分支行內數字） | 直接改變線上推薦 |
| `data/v2/opportunities/*.json` | 890 條契約各自的 `conditions[].threshold`（**分散，沒有中央表**） | 改變 V2 GUIDANCE |
| `evaluate_batch.py` | 全域 gate 的常數（`IN_CLOUD_FOG_METRIC`、`FOG_*_KM`…） | 改變所有 V2 契約 |

**沒有單一「門檻表」檔案**——這是故意的歷史結果，也是今天很多困惑的來源。
`ARCHITECTURE-GENERATED.md` §3 會列出每個 metric 出現過的門檻值，是目前最接近中央視圖的東西。

---

## 5. 地圖：要找什麼去哪

| 我想… | 去哪裡 |
|---|---|
| 加一個景點 | `regions.py`（REGIONS）＋ `data/v2/public-tier.json`（顯示範圍）＋ 契約（若要 V2 判定） |
| 改顯示哪些景點 | `data/v2/public-tier.json`（core／hidden） |
| 改某題材的門檻（V2） | `data/v2/opportunities/<id>.json` 的 `condition_contract.conditions` |
| 改某題材的門檻（線上） | `fetch_data.py` 對應分支 |
| 改卡片文字 | 先看 `fetch_data.py:_build_factors()`；前端字典在 `assets/app.js:5404` |
| 改前端資產 | bump `index.html` 的 `app.js?v=`／`app.css?v=`，且所有 `.html` 要同步（404／sources 曾漏掉） |
| 看部署 | `DEPLOY.md`、`.github/workflows/`、`ops/pages/build_dist.sh` |
| 看 V2 規格 | `specs/v2/README.md`、`specs/v2/schema/` |
| 看歷史工單證據 | 根目錄 `B1xx_*.md`（175 份，凍結不再新增） |

---

## 6. 已知技術債（今天驗出來的，別再重蹈）

1. **能見度高估**：模式給 24–30 km，但同日 AOD=0.49、PM2.5=21.8，實際約 10–15 km。能見度欄位沒跟 AOD 交叉約束。
2. **低雲被當否決條件**：162 條 overlook 契約全部 `cloud_cover_low` REQUIRED（98 條 ≤30%）。陰天時模式給 100%，即使能見度 30 km、遠景清楚也被判不宜。→ 應降 QUALITY，並用 `in_cloud_fog` 當真正的否決。
3. **eval bundle 會落後**：`update_evaluations.yml` 的 `artifact-coupled tests` 一紅，判定就停在舊時間（曾落後 22 小時）。
4. **`weathergrid/png/**` 生產者不在 repo**：12-29 有人（Worker 或 Mac 腳本）以 immutable 上傳，repo 內找不到。
5. **兩套引擎沒有交叉檢查**：同一景點 A 說「可拍」、B 說「UNFAVORABLE」時，沒有機制標記不一致。
6. **文件爆炸**：根目錄 175 份報告、全 repo 369 份 `.md`，沒有索引（本文件＋`DOC-INDEX.md` 是第一次收斂）。

---

## 7. 文件治理規則（從現在起）

1. **架構只認本檔**與 `ARCHITECTURE-GENERATED.md`；其他文件若與本檔衝突，以本檔為準。
2. **不再新增根目錄 `.md`**。分析放 `docs/`，待辦與診斷放 `docs/backlog/`，題材規格放 `docs/genre-specs/`。
3. 舊文件被取代時，在第一行加 `> SUPERSEDED by <path> (YYYY-MM-DD)`，不刪除。
4. 新增引擎／產物／gate → 更新本檔 §2 並重跑 `python ops/docs/build_project_map.py`。
5. 每次任務的驗收報告寫在 `docs/backlog/` 或對應 ticket 目錄，不散落根目錄。

---

## 8. 這份文件怎麼驗證沒過期

```bash
python ops/docs/build_project_map.py     # 重生成索引；契約數／metric 數／gate 數會變
git log -1 --format=%cd docs/ARCHITECTURE.md
```

若 `ARCHITECTURE-GENERATED.md` 的契約數與本檔描述的「890 條」差距超過 5%，代表有人加了契約卻沒更新本檔。

---

## 9. 新增或修改契約的檢查清單（踩過的坑）

依序做完，任何一項沒做都會讓 `update_evaluations` 在某一步 fail-closed：

1. **schema 驗證**：`jsonschema.validate(contract, specs/v2/schema/opportunity-v2.2.0.schema.json)`
2. **文案字典**：契約用到的每個 `metric` 必須同時存在於
   - `data/v2/copy/fail_reason_short.json` 的 `words`（zh-TW／en／ja）
   - 同檔的 `metric_priority`
   缺一個 → `build_subject_cards.py` 以 exit 2 結束：
   `FAIL: metrics/genres missing from the copy dictionaries: ['<metric>']`
   （2027-01-02 的 tw-229-P01 用了 `relative_humidity` 就是這樣炸的）
3. **題材名**：新 genre 要進 `data/v2/copy/genre_short_names.json`
4. **重生 subject-cards**：`build_subject_cards.py --bundle <最新的 bundle> --out data/v2/evaluations/subject-cards-20261112T202312Z.json`
   否則 `test_cl_ui_62_subject_cards` 的 determinism 測試會紅（它拿 committed artifact 對比重新推導）
5. **跑測試**：`test_cl_ui_62_subject_cards`、`test_metric_copy_coverage`、`test_cl_ui_65_subject_card_baseline`、`data/v2/tests/test_public_tier.py`
6. 改前端 HTML 的 `?v=` 時，**所有** `.html` 都要同步（404.html、sources.html 曾漏掉，導致拿一年 immutable 的舊 CSS）
