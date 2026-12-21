-- 0018_sync.sql — cross-device sync (08-SYNC.md)
--
-- The revision counter is per member and monotonic; every successful PUT bumps
-- it by one inside the same D1 batch, so a device that sends a stale
-- base_revision is rejected instead of silently overwriting another device.
ALTER TABLE favorites    ADD COLUMN updated_at TEXT;
ALTER TABLE notify_rules ADD COLUMN updated_at TEXT;

CREATE TABLE IF NOT EXISTS sync_revisions (
  user_id    TEXT PRIMARY KEY,
  revision   INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
