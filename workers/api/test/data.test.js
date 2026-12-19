// PLAN-API-1: the plan-aware data endpoints must trim honestly.
// These tests are pure functions — no Cloudflare binding, no network.
import test from "node:test";
import assert from "node:assert/strict";
import { effectiveDays, trimEvaluations, trimSubjectCards } from "../src/data.js";

const evaluates = {
  generated_at: "2026-12-20T00:00:00Z",
  places: [
    {
      place_id: "tw-001",
      opportunities: [
        { opportunity_id: "tw-001-P01", days: [
          { local_date: "2026-12-20", state: "GUIDANCE_SATISFIED" },
          { local_date: "2026-12-21", state: "UNFAVORABLE" },
          { local_date: "2026-12-22", state: "UNFAVORABLE" },
        ] },
      ],
    },
  ],
};

const cards = {
  places: {
    "tw-001": { "2026-12-20": { tier: "recommend" }, "2026-12-21": { tier: "shootable" }, "2026-12-25": { tier: "not_recommended" } },
    spot_names: { "tw-001": "大屯山助航站" },
  },
};

test("effectiveDays: free is pinned to two days, Pro gets what it asks for", () => {
  assert.equal(effectiveDays(7, "free"), 2);
  assert.equal(effectiveDays(7, "paid"), 7);
  assert.equal(effectiveDays(7, "owner"), 7);
  assert.equal(effectiveDays(3, "paid"), 3);
  assert.equal(effectiveDays(99, "paid"), 7, "clamped to the published horizon");
  assert.equal(effectiveDays(0, "paid"), 1, "never zero days");
  assert.equal(effectiveDays("abc", "free"), 2, "garbage falls back to the free window");
});

test("trimEvaluations keeps the earliest N dates and nothing else", () => {
  const two = trimEvaluations(evaluates, 2);
  const dates = two.places[0].opportunities[0].days.map((d) => d.local_date);
  assert.deepEqual(dates, ["2026-12-20", "2026-12-21"]);
  assert.equal(two.window_days, 2);
  assert.equal(two.places[0].opportunities[0].opportunity_id, "tw-001-P01", "record identity survives");
});

test("trimEvaluations does not mutate the input bundle", () => {
  const before = JSON.stringify(evaluates);
  trimEvaluations(evaluates, 1);
  assert.equal(JSON.stringify(evaluates), before);
});

test("trimEvaluations with 7 days keeps everything present", () => {
  const all = trimEvaluations(evaluates, 7);
  assert.equal(all.places[0].opportunities[0].days.length, 3);
});

test("trimSubjectCards keeps dates per place and passes spot_names through", () => {
  const two = trimSubjectCards(cards, 2);
  assert.deepEqual(Object.keys(two.places["tw-001"]).sort(), ["2026-12-20", "2026-12-21"]);
  assert.equal(two.places["tw-001"]["2026-12-20"].tier, "recommend");
  assert.ok(two.places.spot_names, "the fixture-only sidecar is not a date map");
  assert.equal(two.window_days, 2);
});

test("trimSubjectCards keeps the later days when asked for seven", () => {
  const all = trimSubjectCards(cards, 7);
  assert.equal(Object.keys(all.places["tw-001"]).length, 3);
});
