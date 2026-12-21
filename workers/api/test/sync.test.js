// Sync: limits, payload normalisation and set semantics (08-SYNC.md).
import test from "node:test";
import assert from "node:assert/strict";
import {
  PLAN_LIMITS, MAX_CHANGES_PER_CALL, planOf, limitsFor,
  normalizeChanges, mergeFavorites, projectCount, limitError,
} from "../src/sync.js";

test("limits follow the owner ruling: free 20/3/1, pro 500/20/50", () => {
  assert.deepEqual(PLAN_LIMITS.free, { favorites: 20, reminders: 3, custom_places: 1 });
  assert.deepEqual(PLAN_LIMITS.pro, { favorites: 500, reminders: 20, custom_places: 50 });
  assert.deepEqual(limitsFor("paid"), PLAN_LIMITS.pro, "legacy 'paid' is Pro");
  assert.deepEqual(limitsFor("owner"), PLAN_LIMITS.pro);
  assert.deepEqual(limitsFor("free"), PLAN_LIMITS.free);
  assert.equal(planOf(undefined), "free");
});

test("normalizeChanges drops junk and dedupes ids", () => {
  const c = normalizeChanges({
    favorites: { add: ["tw-019", "tw-019", "", null, 42], remove: ["jp-005"] },
    reminders: { upsert: [{ id: "r1", place_id: "tw-019" }, { place_id: "no-id" }, null], remove: ["r2"] },
    custom_places: { upsert: [{ id: "c1", name: "x", lat: 1, lon: 2 }], remove: [] },
  });
  assert.deepEqual(c.favorites.add, ["tw-019"]);
  assert.deepEqual(c.favorites.remove, ["jp-005"]);
  assert.equal(c.reminders.upsert.length, 1);
  assert.equal(c.custom_places.upsert.length, 1);
});

test("normalizeChanges rejects more than 100 changes in one call", () => {
  const add = Array.from({ length: MAX_CHANGES_PER_CALL + 1 }, (_, i) => `tw-${i}`);
  const c = normalizeChanges({ favorites: { add } });
  assert.equal(c.error, "too_many_changes");
  assert.equal(c.max, MAX_CHANGES_PER_CALL);
});

test("mergeFavorites: remove beats add, order is stable", () => {
  const out = mergeFavorites(["a", "b", "c"], ["d", "b"], ["c"]);
  assert.deepEqual(out, ["a", "b", "d"]);
  assert.equal(out.includes("c"), false, "removed stays removed");
});

test("projectCount predicts the post-apply size used for the 402 check", () => {
  assert.equal(projectCount(["a"], ["b"], []), 2);
  assert.equal(projectCount(["a", "b"], [], ["a"]), 1);
  assert.equal(projectCount(["a"], ["a"], []), 1, "re-adding an existing id is free");
});

test("limitError carries the fields the App's paywall reads", () => {
  assert.deepEqual(limitError("favorites", 20), {
    error: "upgrade_required", code: "favorites_cap", limit: 20, upgrade: true,
  });
});
