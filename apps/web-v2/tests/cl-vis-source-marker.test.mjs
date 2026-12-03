// CL-VIS-SRC — the cap label requires a KNOWN, non-best_match leg.
//
// The lie this pins: `visibilityText` printed 「≥ 24 km（資料上限）」 whenever
// `src !== 'best_match'`, and the published `evaluations-details` hours carried
// no `visibility_source` at all — so `src` was `undefined`, and a real 60.12 km
// (tw-023) or 62.92 km (tw-022) hour rendered as a 24 km model ceiling.
//
// Rules asserted here:
//   1. a best_match value prints its real number, however large;
//   2. an ABSENT marker prints the real number — we would rather print a
//      truthful value than assert a cap nobody can prove;
//   3. a genuine gfs_seamless value keeps the cap label (reverse direction);
//   4. nothing on a 60 km hour's rendered reading contains the cap string.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = join(HERE, '..', '..', '..');
const appSource = readFileSync(join(APP, 'assets', 'app.js'), 'utf8');

const dictBlock = appSource.slice(appSource.indexOf('const i18nDict = {'), appSource.indexOf('const categoryKeys'));
const helperBlock = appSource.slice(appSource.indexOf('const VIS_GFS_CEILING_KM=24.1;'), appSource.indexOf('function clui82VisWord'));
assert.ok(helperBlock.includes('function visibilityText'), 'visibilityText block found');

const factory = (lang) => new Function('LANG', [
  dictBlock,
  helperBlock,
  `let currentLang=LANG;`,
  `const d=()=>i18nDict[currentLang]||i18nDict['zh-TW'];`,
  `const esc=v=>String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');`,
  `return {visibilityText,visCellHtml,clui124AirGroupHtml,clui124MobileVis};`,
].join('\n'))(lang);

const zh = factory('zh-TW');
const en = factory('en');
const CAP = '≥ 24 km';
const spot = {spot_id: 'tw-023', opportunities: [{opportunity_id: 'cp:tw-023', genre_template: 'mountain_view'}]};

// A row shaped exactly like a details hour flattened for the card
// (air_quality.visibility + its marker), which is what the evaluator publishes.
const detailsRow = (visibility, visibility_source) => ({
  visibility, visibility_source, air_quality_class: 'GOOD',
  pm_2_5: 12.1, aod_550nm: 0.11, dust: 0,
});

test('CL-VIS-SRC 1: a best_match value prints its real number', () => {
  assert.equal(zh.visibilityText(62.9, 'best_match'), '62.9 km');
  assert.equal(zh.visibilityText(60.12, 'best_match'), '60.12 km');
  assert.equal(zh.visibilityText(24.1, 'best_match'), '24.1 km');
});

test('CL-VIS-SRC 2: an ABSENT marker prints the real number, never the cap', () => {
  assert.equal(zh.visibilityText(62.9, undefined), '62.9 km');
  assert.equal(zh.visibilityText(24.1, undefined), '24.1 km');
  assert.equal(zh.visibilityText(24.1, null), '24.1 km');
  assert.equal(zh.visibilityText(24.1, ''), '24.1 km');
  // and it is the cap label specifically that is withheld, in every locale
  for (const f of [zh, en]) assert.doesNotMatch(String(f.visibilityText(62.9, undefined)), /≥ 24 km/);
});

test('CL-VIS-SRC 3: a genuine gfs_seamless value keeps the cap label', () => {
  assert.match(zh.visibilityText(24.1, 'gfs_seamless'), /≥ 24 km/);
  assert.match(zh.visibilityText(24.14, 'gfs_seamless'), /資料上限/);
  assert.match(en.visibilityText(24.1, 'gfs_seamless'), /data cap/);
  // ... and that label reaches the rendered cell, not only the helper
  assert.match(zh.visCellHtml(24.1, 'gfs_seamless'), /≥ 24 km/);
  assert.doesNotMatch(zh.visCellHtml(60.12, 'best_match'), /≥ 24 km/);
});

test('CL-VIS-SRC 4: a rendered 60 km hour never shows the cap string', () => {
  const row = detailsRow(60.12, 'best_match');
  const group = zh.clui124AirGroupHtml(row, spot, null);
  const mobile = zh.clui124MobileVis(row);
  const cell = zh.visCellHtml(row.visibility, row.visibility_source);
  for (const [name, html] of [['card group', group], ['mobile details', mobile], ['vis cell', cell]]) {
    assert.ok(html.includes('60.12 km'), `${name} prints the real reading`);
    assert.ok(!html.includes(CAP), `${name} must not contain the cap string`);
    assert.ok(!html.includes('資料上限'), `${name} must not contain the cap wording`);
  }
  // The same row with the leg actually clamped still prints the cap — the fix
  // tightened the rule, it did not disable the label.
  const clamped = zh.clui124AirGroupHtml(detailsRow(24.1, 'gfs_seamless'), spot, null);
  assert.ok(clamped.includes(CAP), 'a proven capped hour keeps its label');
});

test('CL-VIS-SRC 5: an unmarked 60 km hour (legacy details hour) prints 60.12 km', () => {
  const legacy = {visibility: 60.12, air_quality_class: 'GOOD', pm_2_5: 12.1, aod_550nm: 0.11, dust: 0};
  const group = zh.clui124AirGroupHtml(legacy, spot, null);
  assert.ok(group.includes('60.12 km'), 'real number rendered');
  assert.ok(!group.includes(CAP), 'no unprovable cap label');
});
