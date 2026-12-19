// CL-APNS: Apple Push Notification service delivery for iOS reminders.
//
// Credentials are Worker secrets and never enter the repo:
//   APNS_KEY_P8    the .p8 private key (PEM, or base64url of the PEM)
//   APNS_KEY_ID    the 10-character Key ID from App Store Connect
//   APNS_TEAM_ID   the Apple Developer Team ID
//   APNS_TOPIC     the app bundle id (com.chaselights.app)
//   APNS_ENV       "sandbox" (default) or "production"
//
// Token strategy: ES256 JWT (Apple "token-based" auth), cached per isolate for
// 50 minutes. WebCrypto's ECDSA output is already r||s (JOSE form), so the
// signature needs no re-encoding.
//
// Fail-closed: missing/malformed credentials return { ok:false, skipped } and
// the cron records an undelivered row — reminders never throw because of push.

let cache = { jwt: null, exp: 0 };

export function _resetApnsTokenCache() {
  cache = { jwt: null, exp: 0 };
}

function b64url(bytes) {
  return btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function oomApnsPem(env) {
  const raw = env && env.APNS_KEY_P8;
  if (!raw) return null;
  let pem = String(raw).trim();
  // Accept either the PEM itself or a base64 body without the armour.
  if (!pem.includes("BEGIN PRIVATE KEY")) {
    try {
      pem = atob(pem.replace(/\s+/g, ""));
      if (!pem.includes("BEGIN PRIVATE KEY")) return null;
    } catch {
      return null;
    }
  }
  return pem;
}

export async function getApnsJwt(env, nowMs = Date.now()) {
  if (cache.jwt && nowMs < cache.exp - 60_000) return cache.jwt;
  const keyId = env && env.APNS_KEY_ID;
  const teamId = env && env.APNS_TEAM_ID;
  if (!keyId || !teamId) return null;
  const pem = oomApnsPem(env);
  if (!pem) return null;

  const body = pem.replace(/-----BEGIN PRIVATE KEY-----/, "")
    .replace(/-----END PRIVATE KEY-----/, "")
    .replace(/\s+/g, "");
  let der;
  try {
    der = Uint8Array.from(atob(body), (c) => c.charCodeAt(0));
  } catch {
    return null;
  }
  let key;
  try {
    key = await crypto.subtle.importKey(
      "pkcs8", der.buffer, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]
    );
  } catch {
    return null;
  }
  const enc = new TextEncoder();
  const iat = Math.floor(nowMs / 1000);
  const header = b64url(enc.encode(JSON.stringify({ alg: "ES256", kid: keyId })));
  const claims = b64url(enc.encode(JSON.stringify({ iss: teamId, iat })));
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, enc.encode(`${header}.${claims}`));
  const jwt = `${header}.${claims}.${b64url(sig)}`;
  cache = { jwt, exp: nowMs + 50 * 60 * 1000 };
  return jwt;
}

function apnsHost(env) {
  const mode = String((env && env.APNS_ENV) || "sandbox").toLowerCase();
  return mode === "production" ? "https://api.push.apple.com" : "https://api.sandbox.push.apple.com";
}

/**
 * Send one alert to one iOS device token.
 * Returns { ok:true } | { ok:false, skipped } | { ok:false, error, unregistered }
 */
export async function sendApns(env, deviceToken, { title, body, badge = null, deepLink = null } = {}) {
  if (!deviceToken) return { ok: false, skipped: "no-token" };
  const jwt = await getApnsJwt(env);
  if (!jwt) return { ok: false, skipped: "no-credentials", error: "APNS_KEY_P8/APNS_KEY_ID/APNS_TEAM_ID not set" };
  const topic = (env && env.APNS_TOPIC) || "com.chaselights.app";

  const payload = {
    aps: {
      alert: { title: title || "ChaseLights", body: body || "" },
      sound: "default",
      ...(badge != null ? { badge } : {}),
    },
    ...(deepLink ? { url: deepLink } : {}),
  };

  const res = await fetch(`${apnsHost(env)}/3/device/${encodeURIComponent(deviceToken)}`, {
    method: "POST",
    headers: {
      authorization: `bearer ${jwt}`,
      "apns-topic": topic,
      "apns-push-type": "alert",
      "apns-priority": "10",
      "content-type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (res.ok) return { ok: true };
  let reason = null;
  try { reason = (await res.json()).reason || null; } catch { /* empty body */ }
  const unregistered = res.status === 410 || reason === "BadDeviceToken" || reason === "Unregistered";
  return { ok: false, status: res.status, error: reason || `APNs HTTP ${res.status}`, unregistered };
}

/** True when the stored platform marks an iOS token (APNs, not FCM). */
export function isIosPlatform(platform) {
  const p = String(platform || "").toLowerCase();
  return p === "ios" || p.startsWith("ios/") || p === "apns" || p.startsWith("apns/");
}
