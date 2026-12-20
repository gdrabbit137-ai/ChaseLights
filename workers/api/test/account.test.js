// T6: PKCE helpers and the one-time native code.
import test from "node:test";
import assert from "node:assert/strict";
import {
  pkceMatches, validPkceChallenge, validState,
  storeNativeCode, takeNativeCode, nativeCode, NATIVE_CODE_TTL_S,
} from "../src/account.js";

function b64url(bytes) {
  return btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function challengeFor(verifier) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return b64url(digest);
}

test("pkceMatches accepts the matching verifier and rejects the rest", async () => {
  const verifier = "a".repeat(43) + "bcdef";
  const challenge = await challengeFor(verifier);
  assert.equal(await pkceMatches(verifier, challenge), true);
  assert.equal(await pkceMatches(verifier + "x", challenge), false, "different verifier");
  assert.equal(await pkceMatches(verifier, challenge + "A"), false, "different challenge");
  assert.equal(await pkceMatches("short", challenge), false, "verifier too short");
  assert.equal(await pkceMatches(undefined, challenge), false, "missing verifier");
});

test("validPkceChallenge enforces the RFC 7636 shape", () => {
  assert.equal(validPkceChallenge("A".repeat(43)), true);
  assert.equal(validPkceChallenge("A".repeat(128)), true);
  assert.equal(validPkceChallenge("A".repeat(42)), false, "too short");
  assert.equal(validPkceChallenge("A".repeat(129)), false, "too long");
  assert.equal(validPkceChallenge("has space".padEnd(43, "a")), false, "not url-safe");
  assert.equal(validPkceChallenge(null), false);
});

test("validState rejects empty/short/unsafe states", () => {
  assert.equal(validState("abcDEF123-_.xyz"), true);
  assert.equal(validState("short"), false);
  assert.equal(validState("bad state with spaces"), false);
  assert.equal(validState(""), false);
});

function kvStub() {
  const map = new Map();
  return {
    put: async (key, value, opts) => { map.set(key, { value, opts }); },
    get: async (key) => (map.has(key) ? map.get(key).value : null),
    delete: async (key) => { map.delete(key); },
    _map: map,
  };
}

test("the native code is single use and carries the PKCE challenge", async () => {
  const env = { EVALS: kvStub() };
  const code = nativeCode();
  await storeNativeCode(env, code, { uid: "u1", challenge: "CH", access: "a", refresh: "r" });
  assert.equal(env.EVALS._map.get(`t6:native:${code}`).opts.expirationTtl, NATIVE_CODE_TTL_S);

  const first = await takeNativeCode(env, code);
  assert.equal(first.uid, "u1");
  assert.equal(first.challenge, "CH");

  const second = await takeNativeCode(env, code);
  assert.equal(second, null, "a replayed code finds nothing");
});
