// PLAN-API-1: the plan-aware data endpoints must trim honestly.
// These tests are pure functions — no Cloudflare binding, no network.
import test from "node:test";
import assert from "node:assert/strict";
import { effectiveDays, trimEvaluations, trimSubjectCards } from "../src/data.js";

const TODAY = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Taipei" }).format(new Date());
const future = (n) => {
  const d = new Date(`${TODAY}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};
const D0 = future(0);
const D1 = future(1);
const D2 = future(2);


const evaluates = {
  generated_at: "2026-12-20T00:00:00Z",
  places: [
    {
      place_id: "tw-001",
      opportunities: [
        { opportunity_id: "tw-001-P01", days: [
          { local_date: D0, state: "GUIDANCE_SATISFIED" },
          { local_date: D1, state: "UNFAVORABLE" },
          { local_date: D2, state: "UNFAVORABLE" },
        ] },
      ],
    },
  ],
};

const cards = {
  places: {
    "tw-001": { [D0]: { tier: "recommend" }, [D1]: { tier: "shootable" }, [D2]: { tier: "not_recommended" } },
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
  assert.deepEqual(dates, [D0, D1]);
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
  assert.deepEqual(Object.keys(two.places["tw-001"]).sort(), [D0, D1]);
  assert.equal(two.places["tw-001"][D0].tier, "recommend");
  assert.ok(two.places.spot_names, "the fixture-only sidecar is not a date map");
  assert.equal(two.window_days, 2);
});

test("trimSubjectCards keeps the later days when asked for seven", () => {
  const all = trimSubjectCards(cards, 7);
  assert.equal(Object.keys(all.places["tw-001"]).length, 3);
});
