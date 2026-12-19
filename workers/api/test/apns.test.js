// CL-APNS: token auth, transport selection and the fail-closed contract.
import test from "node:test";
import assert from "node:assert/strict";
import { getApnsJwt, sendApns, isIosPlatform, _resetApnsTokenCache } from "../src/apns.js";

const enc = new TextEncoder();

async function makeKeyEnv(overrides = {}) {
  const pair = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
  const pkcs8 = await crypto.subtle.exportKey("pkcs8", pair.privateKey);
  const pem = `-----BEGIN PRIVATE KEY-----\n${Buffer.from(new Uint8Array(pkcs8)).toString("base64")}\n-----END PRIVATE KEY-----`;
  return { APNS_KEY_P8: pem, APNS_KEY_ID: "ABC1234567", APNS_TEAM_ID: "TEAM123456", APNS_TOPIC: "com.chaselights.app", APNS_ENV: "sandbox", ...overrides };
}

test("isIosPlatform separates APNs tokens from FCM ones", () => {
  assert.equal(isIosPlatform("ios"), true);
  assert.equal(isIosPlatform("ios/apns"), true);
  assert.equal(isIosPlatform("apns"), true);
  assert.equal(isIosPlatform("android/fcm"), false);
  assert.equal(isIosPlatform(undefined), false);
});

test("getApnsJwt returns null and never throws without credentials", async () => {
  _resetApnsTokenCache();
  assert.equal(await getApnsJwt({}), null);
  assert.equal(await getApnsJwt({ APNS_KEY_ID: "x" }), null, "team id missing");
  assert.equal(await getApnsJwt({ APNS_KEY_ID: "x", APNS_TEAM_ID: "y", APNS_KEY_P8: "not-a-key" }), null);
});

test("getApnsJwt signs an ES256 token with kid and iss, and caches it", async () => {
  _resetApnsTokenCache();
  const env = await makeKeyEnv();
  const jwt = await getApnsJwt(env);
  assert.ok(jwt, "token produced");
  const [header, claims, sig] = jwt.split(".");
  const decodedHeader = JSON.parse(Buffer.from(header, "base64url").toString());
  const decodedClaims = JSON.parse(Buffer.from(claims, "base64url").toString());
  assert.equal(decodedHeader.alg, "ES256");
  assert.equal(decodedHeader.kid, "ABC1234567");
  assert.equal(decodedClaims.iss, "TEAM123456");
  assert.ok(Math.abs(decodedClaims.iat - Math.floor(Date.now() / 1000)) < 5);
  assert.equal(sig.length > 60, true, "r||s signature is 64 bytes base64url");
  assert.equal(await getApnsJwt(env), jwt, "second call is served from cache");
});

test("sendApns posts to the sandbox host with the alert headers", async () => {
  _resetApnsTokenCache();
  const env = await makeKeyEnv();
  const seen = {};
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    seen.url = String(url);
    seen.headers = init.headers;
    seen.body = JSON.parse(init.body);
    return new Response("", { status: 200 });
  };
  try {
    const r = await sendApns(env, "DEADBEEF", { title: "銀河", body: "今晚 21:00 合歡主峰符合" });
    assert.equal(r.ok, true);
    assert.match(seen.url, /^https:\/\/api\.sandbox\.push\.apple\.com\/3\/device\/DEADBEEF$/);
    assert.equal(seen.headers["apns-topic"], "com.chaselights.app");
    assert.equal(seen.headers["apns-push-type"], "alert");
    assert.equal(seen.body.aps.alert.title, "銀河");
    assert.equal(seen.body.aps.alert.body, "今晚 21:00 合歡主峰符合");
  } finally {
    globalThis.fetch = realFetch;
  }
});

test("sendApns marks 410 / BadDeviceToken as unregistered so the caller can drop the token", async () => {
  _resetApnsTokenCache();
  const env = await makeKeyEnv();
  const realFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ reason: "Unregistered" }), { status: 410 });
  try {
    const r = await sendApns(env, "STALE", { title: "t", body: "b" });
    assert.equal(r.ok, false);
    assert.equal(r.unregistered, true);
    assert.equal(r.status, 410);
  } finally {
    globalThis.fetch = realFetch;
  }
});

test("sendApns is fail-closed (skipped) with no credentials and no token", async () => {
  _resetApnsTokenCache();
  assert.deepEqual(await sendApns({}, "T", { title: "t", body: "b" }), {
    ok: false, skipped: "no-credentials", error: "APNS_KEY_P8/APNS_KEY_ID/APNS_TEAM_ID not set",
  });
  assert.equal((await sendApns({}, "", { title: "t", body: "b" })).skipped, "no-token");
});
