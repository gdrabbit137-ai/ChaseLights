// 訂閱商品代號 — 唯一來源（owner 2026-12-23 定案）
//
// Apple 只允許「刪除後重建」，而 `com.chaselights.app.pro.monthly` 已被 Apple
// 判定為使用中（owner 實際建不起來），因此月訂閱的正式 ID 帶 `.v2`。
// 這個檔案是 App、伺服器、文件三者唯一的對照表：改這裡就要通知 Opus。
//
// 驗證 `/billing/verify` 時務必只認這裡的 ID；任何其他 product_id 一律 400。

export const PRODUCTS = {
  "com.chaselights.app.pro.monthly.v2": { plan: "pro", period: "month" },
  "com.chaselights.app.pro.yearly": { plan: "pro", period: "year" },
};

export function productOf(productId) {
  return PRODUCTS[productId] || null;
}

/** 給 App 的顯示順序（年訂閱在前，使用者看到的第一個是較划算的選項）。 */
export const PRODUCT_ORDER = [
  "com.chaselights.app.pro.yearly",
  "com.chaselights.app.pro.monthly.v2",
];
