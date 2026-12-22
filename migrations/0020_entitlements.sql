-- 0020_entitlements.sql — Pro entitlement, server-side source of truth
--
-- One row per member. Apple's originalTransactionId is the dedupe key so the
-- same purchase cannot be bound to two ChaseLights accounts (409 already_linked).
CREATE TABLE IF NOT EXISTS entitlements (
  user_id                 TEXT PRIMARY KEY,
  plan                    TEXT NOT NULL DEFAULT 'pro',
  product_id              TEXT,
  original_transaction_id TEXT,
  expires_at              TEXT,
  auto_renew              INTEGER NOT NULL DEFAULT 1,
  environment             TEXT,                             -- Production | Sandbox
  revoked_at              TEXT,
  updated_at              TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_entitlements_otid ON entitlements(original_transaction_id);
