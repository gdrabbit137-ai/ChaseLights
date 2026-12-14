// CL-UI-SKEW: the detail shard may be a generation AHEAD of the summary.
//
// The summary (`*_weather.json`) ships with the Pages build; the shards come
// from R2. On 2026-12-14 the Pages deployment went empty twice, so the summary
// sat at 2026-12-13T21:11Z while R2 moved to 2026-12-14T13:29Z — a 16 h skew that
// the old strict stamp equality turned into 「天氣資料正在同步更新」 on EVERY
// modal. The modal is built from the shard alone, so the rule is now:
//   equal, or newer shard            -> render
//   shard up to 6 h OLDER            -> render (a lagging shard, not a wrong one)
//   shard clearly older              -> re-sync, then fail honestly
// These cases pin that rule as pure logic (no DOM, no network).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const APP = readFileSync(new URL('../../../assets/app.js', import.meta.url), 'utf8');

function detailIsFresh() {
  const constAt = APP.indexOf('const DETAIL_SKEW_TOLERANCE_MS');
  assert.ok(constAt > 0, 'DETAIL_SKEW_TOLERANCE_MS must exist in app.js');
  const start = APP.indexOf('function detailIsFresh(');
  assert.ok(start > constAt, 'detailIsFresh must follow its tolerance constant');
  const end = APP.indexOf('\n    }', start);
  const body = APP.slice(constAt, end + '\n    }'.length);
  // eslint-disable-next-line no-new-func
  const factory = new Function(`${body}\nreturn detailIsFresh;`);
  return factory();
}

const TOL = 6 * 60 * 60 * 1000;

test('CL-UI-SKEW (1): identical stamps still render', () => {
  const f = detailIsFresh();
  assert.equal(f({ updated_at: '2026-12-14T13:29:13.846450Z' }, '2026-12-14T13:29:13.846450Z'), true);
});

test('CL-UI-SKEW (2): a NEWER shard renders — the 2026-12-14 outage must never repeat', () => {
  const f = detailIsFresh();
  // real incident: summary stuck one day behind, shard current
  assert.equal(f({ updated_at: '2026-12-14T13:29:13.846450Z' }, '2026-12-13T21:11:41.420351Z'), true);
});

test('CL-UI-SKEW (3): a shard up to the tolerance behind the summary still renders', () => {
  const f = detailIsFresh();
  const summary = '2026-12-14T13:00:00.000Z';
  assert.equal(f({ updated_at: new Date(Date.parse(summary) - 60 * 60 * 1000).toISOString() }, summary), true);
  assert.equal(f({ updated_at: new Date(Date.parse(summary) - TOL).toISOString() }, summary), true);
});

test('CL-UI-SKEW (4): a shard older than the tolerance is refused (re-sync, then honest error)', () => {
  const f = detailIsFresh();
  const summary = '2026-12-14T13:00:00.000Z';
  assert.equal(f({ updated_at: new Date(Date.parse(summary) - TOL - 1000).toISOString() }, summary), false);
  assert.equal(f({ updated_at: new Date(Date.parse(summary) - 24 * 3600 * 1000).toISOString() }, summary), false);
});

test('CL-UI-SKEW (5): no summary version accepts the shard; a stamp-less shard never does', () => {
  const f = detailIsFresh();
  assert.equal(f({ updated_at: '2026-12-14T13:29:13Z' }, null), true);
  assert.equal(f({}, '2026-12-14T13:29:13Z'), false);
  assert.equal(f(null, '2026-12-14T13:29:13Z'), false);
});

test('CL-UI-SKEW (6): unparsable stamps are refused instead of silently accepted', () => {
  const f = detailIsFresh();
  assert.equal(f({ updated_at: 'not-a-date' }, '2026-12-14T13:29:13Z'), false);
  assert.equal(f({ updated_at: '2026-12-14T13:29:13Z' }, 'not-a-date'), false);
});
