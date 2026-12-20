-- T6-1 (owner 2026-12-21): Apple's refresh token must be kept so account
-- deletion can call https://appleid.apple.com/auth/revoke, which Apple requires.
ALTER TABLE users ADD COLUMN apple_refresh_token TEXT;
