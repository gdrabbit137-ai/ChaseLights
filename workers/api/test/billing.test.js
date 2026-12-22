// Billing: JWS decoding, product mapping and entitlement freshness.
import test from "node:test";
import assert from "node:assert/strict";
import { jwsPayload, isActive } from "../src/billing.js";
import { productOf, PRODUCT_ORDER, PRODUCTS } from "../src/billing-products.js";

const b64u = (obj) => Buffer.from(JSON.stringify(obj)).toString("base64url");

test("the two ASC product ids are the only ones accepted", () => {
  assert.deepEqual(Object.keys(PRODUCTS).sort(), [
    "com.chaselights.app.pro.monthly.v2",
    "com.chaselights.app.pro.yearly",
  ]);
  assert.equal(productOf("com.chaselights.app.pro.monthly.v2").period, "month");
  assert.equal(productOf("com.chaselights.app.pro.yearly").period, "year");
  assert.equal(productOf("com.chaselights.app.pro.monthly"), null, "the unsuffixed id is not ours");
  assert.equal(PRODUCT_ORDER[0], "com.chaselights.app.pro.yearly", "yearly is listed first");
});

test("jwsPayload reads the middle segment and rejects junk", () => {
  const payload = { transactionId: "2000000123", productId: "com.chaselights.app.pro.yearly" };
  const jws = `${b64u({ alg: "ES256" })}.${b64u(payload)}.sig`;
  assert.equal(jwsPayload(jws).transactionId, "2000000123");
  assert.equal(jwsPayload("not-a-jws"), null);
  assert.equal(jwsPayload(null), null);
  assert.equal(jwsPayload("a.b"), null, "two segments is not a JWS");
});

test("isActive: expiry, revocation and non-pro all read as inactive", () => {
  const future = new Date(Date.now() + 86400e3).toISOString();
  const past = new Date(Date.now() - 86400e3).toISOString();
  assert.equal(isActive({ plan: "pro", expires_at: future }), true);
  assert.equal(isActive({ plan: "pro", expires_at: past }), false, "expired");
  assert.equal(isActive({ plan: "pro", expires_at: future, revoked_at: "2026-12-23" }), false, "refunded");
  assert.equal(isActive({ plan: "free", expires_at: future }), false, "not pro");
  assert.equal(isActive(null), false);
  assert.equal(isActive({ plan: "pro", expires_at: null }), true, "no horizon → keep on");
});
