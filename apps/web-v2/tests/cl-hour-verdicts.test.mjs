// CL-UI-HOUR-VERDICTS: one verdict source for the card subject rows and the
// modal hourly table, plus the "empty bundle gate is not a veto" fix that made
// every hour read 「本日建議時段外」.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const app = readFileSync(new URL('../../../assets/app.js', import.meta.url), 'utf8');
const css = readFileSync(new URL('../../../assets/app.css', import.meta.url), 'utf8');

const grab = (start, end) => {
  const i = app.indexOf(start);
  assert.ok(i >= 0, `slice start missing: ${start}`);
  return app.slice(i, app.indexOf(end, i));
};

const api = new Function([
  'const currentLang="zh-TW";',
  "const clui115LocalParts=(tz, nowMs)=>({date:'2026-12-07', minutes:Number(nowMs)});",
  'const v2EffectiveHours=()=>[];',
  grab('function clWindowHours', 'function clGenreVerdictAt'),
  grab('function clGenreVerdictAt', 'function clRowVerdict'),
  grab('function clRowVerdict', 'const CL_REASON_PRIORITY'),
  grab('const CL_REASON_PRIORITY', 'function clCommonReason'),
  grab('function clCommonReason', 'function v2HourSubjectCell'),
  'return {clWindowHours, clGenreVerdictAt, clRowVerdict, clCommonReason};',
].join('\n'))();

const ROW = {
  hours: {
    fit: { '18:00': ['city_night'], '19:00': ['city_night'] },
    ok: ['06:00', '07:00'],
    na: ['00:00', '01:00'],
    no: { '08:00': 'visibility' },
  },
};

test('CL-UI-HOUR-VERDICTS (1): window strings expand to hourly buckets', () => {
  assert.deepEqual(api.clWindowHours(['18:00–21:00']), ['18:00', '19:00', '20:00', '21:00']);
  assert.deepEqual(api.clWindowHours(['16:00']), ['16:00']);
  assert.deepEqual(api.clWindowHours(['17:20']), ['17:20']);
});

test('CL-UI-HOUR-VERDICTS (2): per-genre state comes from the same buckets', () => {
  assert.equal(api.clGenreVerdictAt(ROW, 'city_night', '18:00'), 'recommend');
  assert.equal(api.clGenreVerdictAt(ROW, 'mountain_view', '07:00'), 'shootable');
  assert.equal(api.clGenreVerdictAt(ROW, 'sunset', '08:00'), 'not_recommended');
  assert.equal(api.clGenreVerdictAt(ROW, 'sunset', '00:00'), 'outside');
  assert.equal(api.clGenreVerdictAt(null, 'sunset', '00:00'), 'unknown');
});

test('CL-UI-HOUR-VERDICTS (3): a row takes its best window state, past wins at the end of the day', () => {
  const entry = { genre: 'city_night', window: ['18:00', '19:00'] };
  assert.equal(api.clRowVerdict(ROW, entry, 'Asia/Taipei', 30), 'recommend');
  assert.equal(api.clRowVerdict(ROW, { genre: 'mountain_view', window: ['07:00'] }, 'Asia/Taipei', 30), 'shootable');
  // 23:30 local (1410 min) — every window hour has ended.
  assert.equal(api.clRowVerdict(ROW, entry, 'Asia/Taipei', 1410), 'past');
});

test('CL-UI-HOUR-VERDICTS (4): shared cause = intersection, else priority pick, else nothing', () => {
  assert.equal(api.clCommonReason(['visibility', 'visibility']), 'visibility');
  assert.equal(api.clCommonReason(['cloud_cover_low', 'visibility']), 'visibility');
  assert.equal(api.clCommonReason([]), '');
});

test('CL-UI-HOUR-VERDICTS (5): the row dot is stateful and the pill is desktop-only', () => {
  assert.match(css, /\.cl-subject-row::before\{[^}]*background:var\(--cl-text-3\)/);
  for (const [cls, token] of [['is-rec', '--cl-green'], ['is-ok', '--cl-blue'], ['is-no', '--cl-red']]) {
    assert.match(css, new RegExp(`\\.cl-subject-row\\.${cls}::before\\{background:var\\(${token}\\)\\}`));
  }
  assert.match(css, /@media \(max-width:768px\)\{\.cl-subject-verdict\{display:none\}\}/);
  assert.match(app, /const stateCls=' is-'/);
  assert.match(app, /clv-\$\{stateCls\.trim\(\)\.slice\(3\)\}/);
});

test('CL-UI-HOUR-VERDICTS (6): one helper feeds BOTH surfaces (no second judgement path)', () => {
  const cardCall = grab('const clSubjectRowHtml=', 'const scEntries');
  assert.match(cardCall, /state:clRowVerdict\(scRow,entry,/, 'card rows use clRowVerdict');
  const modalFn = grab('function v2HourSubjectCell', '// CL-UI-26');
  assert.match(modalFn, /clGenreVerdictAt|hours\.fit|hours\.ok/, 'modal cells use the same buckets');
  // The card and the modal must never render a positive state from different sources.
  assert.ok(!/clRowVerdict[\s\S]{0,400}theme_scores/.test(cardCall));
});

test('CL-UI-HOUR-VERDICTS (7): an empty bundle gate no longer vetoes every hour', () => {
  const gate = grab('function v2GateForSpot', '// CL-UI-13');
  assert.match(gate, /return set&&set\.size\?set:null;/, 'empty set -> null (no opinion)');
  assert.match(gate, /opps\.find\(hasHours\)/, 'prefer an opportunity that has qualifying hours');
});
