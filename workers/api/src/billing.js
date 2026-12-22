// Billing — App Store subscription verification (owner 2026-12-23: ASC key ready).
//
// Design: the App sends the StoreKit 2 `transaction_jws`. We do NOT try to
// validate Apple's x5c chain in the worker (no X.509 parsing, no root-cert
// pinning to keep fresh). Instead the JWS is used only as a *pointer*: we read
// its transactionId, then ask Apple's App Store Server API for that transaction
// over TLS with our own ES256 token. Apple's answer is authoritative — a forged
// JWS simply points at a transaction that does not exist (or belongs to another
// bundle), and we reject it.
//
// Two rules that protect the member:
//   * one Apple purchase can only be bound to one ChaseLights account (409);
//   * entitlement is always re-read from `/billing/status`, never trusted from
//     the client.

import { productOf } from "./billing-products.js";

const API_PROD = "https://api.storekit.itunes.apple.com";
const API_SANDBOX = "https://api.storekit-sandbox.itunes.apple.com";

function b64urlToJson(seg) {
  const b64 = seg.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((seg.length + 3) % 4);
  return JSON.parse(atob(b64));
}

/** Payload of a JWS, unverified — only used to find the transaction id. */
export function jwsPayload(jws) {
  if (typeof jws !== "string") return null;
  const parts = jws.split(".");
  if (parts.length !== 3) return null;
  try {
    return b64urlToJson(parts[1]);
  } catch {
    return null;
  }
}

/** Pro is active while `expires_at` is in the future and nothing revoked it. */
export function isActive(row, now = Date.now()) {
  if (!row) return false;
  if (row.revoked_at) return false;
  if (row.plan !== "pro") return false;
  if (!row.expires_at) return true; // lifetime / unknown horizon: keep it on
  const t = Date.parse(row.expires_at);
  return Number.isFinite(t) ? t > now : true;
}

// Apple requires ES256 with the ASC key; cache the token per isolate.
let cachedAsc = { token: null, exp: 0 };

export async function ascToken(env, now = Math.floor(Date.now() / 1000)) {
  if (cachedAsc.token && cachedAsc.exp - 60 > now) return cachedAsc.token;
  const { ASC_KEY_P8, ASC_KEY_ID, ASC_ISSUER_ID } = env;
  if (!ASC_KEY_P8 || !ASC_KEY_ID || !ASC_ISSUER_ID) throw new Error("asc key not configured");

  const pem = String(ASC_KEY_P8).replace(/-----(BEGIN|END) PRIVATE KEY-----/g, "").replace(/\s+/g, "");
  const der = Uint8Array.from(atob(pem), (c) => c.charCodeAt(0));
  const key = await crypto.subtle.importKey("pkcs8", der, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);

  const enc = new TextEncoder();
  const b64u = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const b64uJson = (obj) => b64u(enc.encode(JSON.stringify(obj)));

  const exp = now + 15 * 60;
  const head = b64uJson({ alg: "ES256", kid: ASC_KEY_ID, typ: "JWT" });
  const body = b64uJson({
    iss: ASC_ISSUER_ID, iat: now, exp,
    aud: "appstoreconnect-v1", bid: env.ASC_BUNDLE_ID || "com.chaselights.app",
  });
  const signingInput = `${head}.${body}`;
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, enc.encode(signingInput));
  const token = `${signingInput}.${b64u(sig)}`;
  cachedAsc = { token, exp };
  return token;
}

/** Ask Apple about one transaction. `sandbox` first, then production. */
export async function fetchTransaction(env, transactionId, environment) {
  const token = await ascToken(env);
  const order = environment === "Sandbox" ? [API_SANDBOX, API_PROD] : [API_PROD, API_SANDBOX];
  let lastStatus = 0;
  // A sandbox transaction does not exist in production (and Apple answers 401
  // with an empty body there), so both 404 and 401 mean "try the other host".
  for (const base of order) {
    const res = await fetch(`${base}/inApps/v1/transactions/${encodeURIComponent(transactionId)}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) {
      const body = await res.json();
      const payload = jwsPayload(body.signedTransactionInfo || "");
      if (payload) return { payload, env: base === API_SANDBOX ? "Sandbox" : "Production" };
      return { payload: null, env: base === API_SANDBOX ? "Sandbox" : "Production" };
    }
    lastStatus = res.status;
    if (res.status !== 404 && res.status !== 401) break; // 5xx: stop
  }
  const err = new Error(`apple transaction lookup failed (${lastStatus})`);
  err.status = lastStatus;
  throw err;
}

/**
 * Verify one StoreKit transaction for a member.
 * Returns {status, body} shaped for the App (see 01-BILLING-TICKETS §).
 */
export async function verifyTransaction(env, uid, body) {
  const jws = body && (body.transaction_jws || body.transactionJws || body.signedTransactionInfo);
  const claimed = jwsPayload(jws);
  if (!claimed || !claimed.transactionId) return { status: 400, body: { error: "invalid_jws" } };

  let looked;
  try {
    looked = await fetchTransaction(env, claimed.transactionId, claimed.environment);
  } catch (err) {
    // 404 from both hosts means the transaction does not exist → forged/stale.
    if (err.status === 404) return { status: 400, body: { error: "unknown_transaction" } };
    return { status: 502, body: { error: "apple_unavailable" } };
  }
  const t = looked.payload;
  if (!t) return { status: 400, body: { error: "unknown_transaction" } };

  const product = productOf(t.productId);
  if (!product) return { status: 400, body: { error: "unknown_product", product_id: t.productId } };
  if (t.bundleId && t.bundleId !== (env.ASC_BUNDLE_ID || "com.chaselights.app")) {
    return { status: 400, body: { error: "wrong_bundle" } };
  }
  if (t.revocationDate) return { status: 400, body: { error: "revoked" } };

  const otid = String(t.originalTransactionId || t.transactionId);
  const owner = await env.DB.prepare(
    "SELECT user_id FROM entitlements WHERE original_transaction_id = ?1"
  ).bind(otid).first();
  if (owner && owner.user_id !== uid) {
    return { status: 409, body: { error: "already_linked" } };
  }

  const expiresAt = t.expiresDate ? new Date(Number(t.expiresDate)).toISOString().replace(/\.\d{3}Z$/, "Z") : null;
  await env.DB.prepare(
    `INSERT INTO entitlements (user_id, plan, product_id, original_transaction_id, expires_at, auto_renew, environment, revoked_at, updated_at)
     VALUES (?1, 'pro', ?2, ?3, ?4, 1, ?5, NULL, datetime('now'))
     ON CONFLICT(user_id) DO UPDATE SET
       plan = 'pro', product_id = excluded.product_id,
       original_transaction_id = excluded.original_transaction_id,
       expires_at = excluded.expires_at, auto_renew = 1,
       environment = excluded.environment, revoked_at = NULL, updated_at = datetime('now')`
  ).bind(uid, t.productId, otid, expiresAt, looked.env).run();

  await env.DB.prepare("UPDATE users SET level = 'paid' WHERE device_id = ?1").bind(uid).run();

  return {
    status: 200,
    body: {
      plan: "pro", product_id: t.productId, expires_at: expiresAt,
      auto_renew: true, environment: looked.env,
    },
  };
}

/**
 * The plan every endpoint should report for a member.
 *
 * Order matters: `owner` is a hand-set level and must never be downgraded by a
 * missing or expired entitlement; an entitlement row (even an expired one) is
 * authoritative for everyone else; with no row we fall back to users.level so
 * the legacy shells and test tokens keep working.
 */
export async function effectivePlan(env, uid, level) {
  if (level === "owner") return "pro";
  let row = null;
  try {
    row = await env.DB.prepare(
      "SELECT plan, expires_at, revoked_at FROM entitlements WHERE user_id = ?1"
    ).bind(uid).first();
  } catch {
    return level === "paid" || level === "pro" ? "pro" : "free"; // table not migrated yet
  }
  if (row) {
    if (isActive(row)) return "pro";
    // Expired or refunded: keep the shells honest on the way out.
    try { await env.DB.prepare("UPDATE users SET level = 'free' WHERE device_id = ?1 AND level = 'paid'").bind(uid).run(); } catch { /* best effort */ }
    return "free";
  }
  return level === "paid" || level === "pro" ? "pro" : "free";
}

/** GET /billing/status — what the member actually has, straight from D1. */
export async function billingStatus(env, uid) {
  const row = await env.DB.prepare(
    "SELECT plan, product_id, expires_at, auto_renew, environment, revoked_at FROM entitlements WHERE user_id = ?1"
  ).bind(uid).first();
  if (!isActive(row)) {
    // Expired or revoked: drop the legacy level so the shells agree.
    if (row) await env.DB.prepare("UPDATE users SET level = 'free' WHERE device_id = ?1").bind(uid).run();
    return { plan: "free", product_id: null, expires_at: null, auto_renew: false };
  }
  return {
    plan: row.plan, product_id: row.product_id, expires_at: row.expires_at,
    auto_renew: row.auto_renew === 1, environment: row.environment,
  };
}

/**
 * ASSN v2 webhook. Apple retries non-2xx five times, so we always answer 200
 * unless the payload is structurally broken (then 400 so Apple stops).
 */
export async function handleAssn(env, body) {
  const signed = body && (body.signedPayload || body.signed_payload);
  const payload = jwsPayload(signed);
  if (!payload || !payload.notificationType) return { status: 400, body: { error: "invalid_payload" } };

  const type = payload.notificationType;
  const data = payload.data || {};
  const tx = jwsPayload(data.signedTransactionInfo || "") || {};
  const otid = tx.originalTransactionId ? String(tx.originalTransactionId) : null;

  if (!otid) return { status: 200, body: { ok: true, ignored: type } };

  const row = await env.DB.prepare(
    "SELECT user_id FROM entitlements WHERE original_transaction_id = ?1"
  ).bind(otid).first();

  if (!row) {
    // A purchase that never reached /billing/verify: nothing to update here; the
    // App's restore-on-launch will call verify and bind it then.
    return { status: 200, body: { ok: true, unbound: true, type } };
  }

  const expiresAt = tx.expiresDate
    ? new Date(Number(tx.expiresDate)).toISOString().replace(/\.\d{3}Z$/, "Z")
    : null;

  if (["EXPIRED", "REFUND", "REVOKE", "GRACE_PERIOD_EXPIRED"].includes(type)) {
    await env.DB.prepare(
      "UPDATE entitlements SET plan = 'free', revoked_at = datetime('now'), updated_at = datetime('now') WHERE user_id = ?1"
    ).bind(row.user_id).run();
    await env.DB.prepare("UPDATE users SET level = 'free' WHERE device_id = ?1").bind(row.user_id).run();
  } else if (["SUBSCRIBED", "DID_RENEW", "OFFER_REDEEMED", "DID_CHANGE_RENEWAL_STATUS"].includes(type)) {
    await env.DB.prepare(
      "UPDATE entitlements SET plan = 'pro', expires_at = COALESCE(?2, expires_at), revoked_at = NULL, updated_at = datetime('now') WHERE user_id = ?1"
    ).bind(row.user_id, expiresAt).run();
    await env.DB.prepare("UPDATE users SET level = 'paid' WHERE device_id = ?1").bind(row.user_id).run();
  }
  return { status: 200, body: { ok: true, type } };
}
