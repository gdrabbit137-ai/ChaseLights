# 01 — misty_forest（森林霧）定案規格

狀態：**定案（owner 2026-12-03 裁決）**。本檔為此題材的唯一設計決策紀錄；後續 26 類依序編號存放於 `docs/genre-specs/`。

## 1. 適用範圍

- 13 筆現行 `misty_forest`：`tw-024-P07`、`tw-032-P04`、`tw-053-P03`、`tw-088-P03`、`tw-089-P02`、`tw-091-P03`、`tw-091-P04`、`tw-104-P02`、`tw-120-P03`、`tw-140-P04`、`tw-151-P03`、`tw-173-P03`、`tw-177-P02`
- 3 筆自 `cloud_sea` 改掛：`tw-144-P01`、`tw-146-P01`、`us-020-P02`
- 合計 **16 筆**。其餘 868 筆契約本輪**零異動**。

## 2. 引擎通用修改（`packages/core-v2/tools/evaluate_batch.py`）

### 2.1 `fog_states()` 判斷順序＋逐筆飽和參數

參數掛在條件物件上（`params`，若 schema 不允許則掛 `binding`），未指定時沿用預設：

| 參數 | 預設 | 意義 |
|---|---|---|
| `max_vis_km` | 2.5 | 起霧候選上限視程 |
| `min_rh_pct` | 95.0 | 飽和所需相對濕度 |
| `max_dew_spread_c` | 1.0 | 飽和所需 T−Td 上限 |

判定順序（**先判濃霧，再判候選，最後才判無霧**）：

1. `0.05 <= vis <= 0.5` → `fog`
2. 否則若 `vis <= max_vis_km` 且 `relative_humidity_2m >= min_rh_pct` 且 `(temperature_2m - dew_point_2m) <= max_dew_spread_c` → `forming`（在 `fog_state` 評估中與 `fog` 同樣視為通過）
3. 否則若 `vis > max_vis_km` 或未達飽和 → `no_fog` / `not_forming`

**舊版缺陷**：舊順序在 `vis > 1.0` 時直接判 `no_fog`，導致 0.6–2.5 km 的高濕時段永遠無法成為 forming。這是「順序問題」，不是門檻問題。

缺值一律 fail-closed：`visibility` 不可用 → `UNKNOWN`，不得捏造 verdict。

### 2.2 `soft_light_window` 逐筆太陽高度上限

小時桶內所有取樣點太陽高度角 `> -6°`（民用光）不變；**斜射光上限改讀條件參數 `max_sun_elevation_deg`**（未指定時維持 `10.0°`，不影響其他既有契約）。

## 3. 六維度純物理門檻（16 筆）

| # | 契約 | 景點 | altitude_m | fog_state 參數 (vis/rh/dew) | 光窗 | 降水 | 風速 | 溫度 |
|---|---|---|---|---|---|---|---|---|
| 1 | tw-024-P07 | 阿里山祝山晨霧森林 | 2451.0 | 2.5 / 95.0 / 1.0 | soft_light 15° | < 0.2 mm/h | ≤ 2.5 m/s | > 0.0 °C |
| 2 | tw-032-P04 | 見晴懷古步道迷霧 | 1930.0 | 2.5 / 95.0 / 1.0 | light_window | < 0.2 | ≤ 3.5 | > 0.0 |
| 3 | tw-053-P03 | 杉林溪晨霧森林 | 1693.0 | 3.0 / 94.0 / 1.2 | light_window | < 0.2 | ≤ 3.0 | > 0.0 |
| 4 | tw-088-P03 | 翠峰湖環山步道晨霧 | 1840.0 | 3.0 / 93.0 / 1.2 | soft_light 20° | < 0.2 | ≤ 2.5 | > 0.0 |
| 5 | tw-089-P02 | 觀霧榛山步道迷霧 | 2294.0 | 2.5 / 95.0 / 1.0 | soft_light 20° | < 0.2 | ≤ 2.5 | > 0.0 |
| 6 | tw-091-P03 | 司馬庫斯霧林部落 | 1591.0 | 2.5 / 95.0 / 1.0 | soft_light 25° | < 0.2 | ≤ 3.0 | > 0.0 |
| 7 | tw-091-P04 | 部落谷地與霧林白晝 | 1591.0 | 3.0 / 93.0 / 1.2 | soft_light 25° | < 0.2 | ≤ 2.0 | > 0.0 |
| 8 | tw-120-P03 | 武陵農場晨霧林 | 1900.0 | 2.5 / 94.0 / 1.0 | soft_light 18° | < 0.2 | ≤ 2.5 | > 0.0 |
| 9 | tw-140-P04 | 太平山迷霧森林 | 1950.0 | 2.5 / 95.0 / 1.0 | soft_light 25° | < 0.2 | ≤ 3.0 | > 0.0 |
| 10 | tw-151-P03 | 內洞溪谷迷霧森林 | 290.0 | 3.0 / 95.0 / 1.0 | light_window | < 0.2 | ≤ 4.0 | > 0.0 |
| 11 | tw-173-P03 | 明池晨霧森林 | 1150.0 | 3.0 / 93.0 / 1.2 | soft_light 25° | < 0.2 | ≤ 2.5 | > 0.0 |
| 12 | tw-177-P02 | 特富野古道霧林 | 2275.0 | 2.5 / 95.0 / 1.0 | soft_light 20° | < 0.2 | ≤ 3.0 | > 0.0 |
| 13 | tw-144-P01 | 東眼山雲霧柳杉林 | 1212.0 | 2.5 / 95.0 / 1.0 | light_window | < 0.2 | ≤ 3.5 | > 0.0 |
| 14 | tw-146-P01 | 藤枝森濤雲霧 | 1564.0 | 2.5 / 95.0 / 1.0 | soft_light 25° | < 0.2 | ≤ 3.0 | > 0.0 |
| 15 | us-020-P02 | Lady Bird Johnson Grove（霧中紅木） | 360.0 | 3.0 / 92.0 / 1.5 | soft_light 20° | < 0.5 | ≤ 6.5 | **不設** |
| 16 | tw-091-P04 | 部落谷地與霧林白晝 | 1591.0 | — | — | — | — | — |

第 16 筆為**例外**：改掛 `overlook`，保留 `visibility ≥ 19.0 km`、`aod_550nm ≤ 0.45`、`cloud_cover_low ≤ 45.0 %`、`light_window`，並新增 `precipitation < 0.2 mm/h`。

## 4. 共同規則

1. 第 1–15 筆**全數移除** `morning_window`（QUALITY）與 `seasonal_state`（REQUIRED）；`windows.seasonal` 設為 `null`。
2. 除 `us-020-P02` 外，其餘 14 筆新增 `REQUIRED temperature_2m > 0.0 °C`（`operator: "gt"`, `threshold: 0.0`）。
3. 所有 `operator="none"` 的派生／天文條件維持 `threshold: null`。
4. `conditions_v1`、`conditions_v2`、`windows`、`camera_contexts[0].altitude_m` 四處必須同步。
5. 修改後的 `zh-TW` 文案必須通過 `data/v2/tools/lint_zh_copy.py`（CL-COPY-03）。

## 5. 從計分條件移除的「非計分營運／封山警語」

以下資訊**不再作為計分條件**（不得影響 PASS/FAIL），僅保留為文案或 notes：

- 遊客中心／場館開放時間（venue-hours）
- 封山、步道封閉、道路管制公告
- 季節性營運期間以外的入園限制
- 任何「需依現場公告」的營運變數

理由：這些是**營運事實**，不是大氣物理。把它們放進計分條件會讓「天氣好但剛好封山」被判成「天氣不宜」，混淆兩種完全不同的失敗。文案仍須誠實揭露，但判定不得讀它。

## 6. 不變量（驗收條件）

1. `git diff --name-only` 僅含：`packages/core-v2/tools/evaluate_batch.py`、上述 16 筆契約 JSON、測試檔、衍生索引產物。
2. 其餘 868 筆契約 **0 異動**。
3. `specs/v2` 與 `origin/main` 逐位元相同。
4. `ops/v2/preflight_gates.py`、`ops/v2/coordinate_consistency.py --check`、Python 測試、`lint_zh_copy.py`、衍生鏈、`v2-pin-sync` 全綠。
5. `tw-144-P01`、`tw-146-P01`、`us-020-P02` 的雲海 `abstain` 必須解除（不再是 `CLOUD_SEA_DECK_UNVERIFIABLE`）。
6. 回報 16 筆在現行預報資料下的通過時數變化（修前／修後對照）。

## 7. 2026-12 追加裁決（可拍／推薦分級，取代 §4.1 的 light 條款）

owner 2026-12 定案：12 筆代表景點（本檔第 1–12 列，`tw-091-P04` 與 3 筆
cloud_sea 改掛不在此輪）採兩層判級：

- **可拍底線（REQUIRED）**：`fog_state` 成立、`precipitation < 0.2 mm/h`、
  微風（各點約 2.0–3.0 m/s；深谷遮蔽點依實況放寬，如 `tw-151-P03` 4.0）、
  日光可拍時段（`light_window`，太陽 > −6°）、`temperature_2m > 0.0 °C`；
  場館時段如有登錄照舊把關。**不得**再加 `visibility ≥ X`、
  `cloud_cover_low ≤ X`、`aod_550nm`。
- **推薦加分（QUALITY）**：`soft_light_window`（漫射柔光）與
  `morning_window`（晨窗）為加分項，永不單獨否決。12 筆中 11 筆雙用；
  `tw-151-P03` 為深谷遮蔽，單用柔光窗。
- 太陽幾何沿用既有 `astro_hourly` 計算，不改緯度角度基準。
- §4.1「全數移除 morning_window」由本節取代；`seasonal_state` 仍不進
  這 12 筆契約（現況即無）。
