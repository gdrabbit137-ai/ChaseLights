// CL-UI-129 (owner 2026-12-05): the subject-chip strip is a UNION over every
// day the subject-cards artifact carries, not just the selected tab — a genre
// whose window starts days out (misty_forest: 12/09–12) used to vanish from the
// filter entirely. Zero spots today keeps the chip visible but greyed/disabled
// with 「今日無符合時段」, and the chip's title/aria-label carries the FULL genre
// title (迷霧森林) while the visible label stays the short name (迷霧).
// CL-UI-91 semantics are untouched: a chip still only narrows the ✓推薦 tab.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const appSource = readFileSync(new URL('../../../assets/app.js', import.meta.url), 'utf8');
const cssSource = readFileSync(new URL('../../../assets/app.css', import.meta.url), 'utf8');
const builderSource = readFileSync(new URL('../../../data/v2/tools/build_subject_cards.py', import.meta.url), 'utf8');
// CL-CI-36: never copy the refreshable artifact filename — resolve it from the
// one pointer that ships with the page.
const artifactName = /const V2_SUBJECT_CARDS_FILE='([^']+)'/.exec(appSource)[1];
const artifact = JSON.parse(readFileSync(new URL(`../../../data/v2/evaluations/${artifactName}`, import.meta.url), 'utf8'));

const grab = (start, end) => {
  const i = appSource.indexOf(start);
  assert.ok(i >= 0, `slice start not found: ${start}`);
  const j = appSource.indexOf(end, i + start.length);
  assert.ok(j > i, `slice end not found: ${end}`);
  return appSource.slice(i, j);
};

const harness = (cards, spots, selected, lang = 'zh-TW') => {
  const fn = new Function([
    `const v2SubjectCards=${JSON.stringify(cards)};`,
    `const currentSpots=${JSON.stringify(spots)};`,
    `const currentLang=${JSON.stringify(lang)};`,
    'let currentSubject="all";',
    `const selected=${JSON.stringify(selected)};`,
    'const clui66SpotLocalDate=()=>selected;',
    'function v2SubjectCardRow(id,date){const t=(v2SubjectCards.places||{})[id];return (t&&t[date])||null;}',
    'let clui66SubjectCatalogKeys=[];let clui66SubjectCatalogNames={};let clui66SubjectCatalogGenres={};let clui66SubjectCatalogTodayCounts=null;',
    grab('function clui66SpotArtifactDates', 'function clui66TierCounts'),
    'return {clui66BuildSubjectCatalog,clui66SpotArtifactDates,clui66SubjectDisplayTitle,' +
      'get keys(){return clui66SubjectCatalogKeys},get genres(){return clui66SubjectCatalogGenres},' +
      'get counts(){return clui66SubjectCatalogTodayCounts},get names(){return clui66SubjectCatalogNames},' +
      'get subject(){return currentSubject}};',
  ].join('\n'));
  const api = fn();
  api.clui66BuildSubjectCatalog();
  return api;
};

const MISTY = { genre: 'misty_forest', subject_short: { 'zh-TW': '迷霧', en: 'Misty Forest', ja: '霧の森' } };
const MISTY_FULL = { 'zh-TW': '迷霧森林', en: 'Misty Forest', ja: '霧の森' };
const SUNSET = { genre: 'sunset', subject_short: { 'zh-TW': '夕陽', en: 'Sunset', ja: '夕日' } };

const cards = {
  places: {
    'tw-024-P07': {
      '2026-12-05': { suitable: [SUNSET] },
      '2026-12-09': { suitable: [SUNSET, MISTY] },
    },
    'tw-053-P03': { '2026-12-05': { suitable: [] }, '2026-12-10': { suitable: [MISTY] } },
  },
  dictionaries: { genre_full_names: { misty_forest: MISTY_FULL } },
};
const spots = [{ spot_id: 'tw-024-P07' }, { spot_id: 'tw-053-P03' }];

test('CL-UI-129 (1): a genre whose window starts later stays in the strip', () => {
  const api = harness(cards, spots, '2026-12-05');
  assert.deepEqual(api.keys.sort(), ['夕陽', '迷霧'].sort());
  assert.equal(api.counts['迷霧'] ?? 0, 0, 'misty has no window on the selected day');
  assert.equal(api.counts['夕陽'], 1);
  assert.equal(api.genres['迷霧'], 'misty_forest');
});

test('CL-UI-129 (2): today counts drive the greyed state, per spot and deduped', () => {
  const soon = {
    places: {
      a: { '2026-12-05': { suitable: [MISTY, MISTY] } },
      b: { '2026-12-05': { suitable: [MISTY] } },
      c: { '2026-12-05': { suitable: [] } },
    },
    dictionaries: {},
  };
  const api = harness(soon, [{ spot_id: 'a' }, { spot_id: 'b' }, { spot_id: 'c' }], '2026-12-05');
  assert.equal(api.counts['迷霧'], 2, 'two spots, one Misty each even if a row lists it twice');
});

test('CL-UI-129 (3): chip title uses the FULL name, short label is the fallback', () => {
  const api = harness(cards, spots, '2026-12-05');
  assert.equal(api.clui66SubjectDisplayTitle('迷霧', '迷霧'), '迷霧森林');
  const noFull = { places: cards.places, dictionaries: {} };
  const bare = harness(noFull, spots, '2026-12-05');
  assert.equal(bare.clui66SubjectDisplayTitle('迷霧', '迷霧'), '迷霧', 'no dictionary => short name');
});

test('CL-UI-129 (4): rendering greys and disables a zero-today chip', () => {
  const render = grab('function renderSubjectChips', 'function switchTier');
  assert.match(render, /subject-chip--empty/);
  assert.match(render, /b\.disabled=true/);
  assert.match(render, /aria-disabled/);
  assert.match(render, /clui129_no_window_today/);
  assert.match(render, /clui66SubjectDisplayTitle/);
  assert.match(cssSource, /\.subject-chip--empty\s*\{[^}]*opacity: 0\.45/);
  assert.match(cssSource, /\.subject-chip--empty\s*\{[^}]*cursor: not-allowed/);
  // the hint exists in all three dictionaries
  for (const [lang, text] of [['zh-TW', '今日無符合時段'], ['en', 'No qualifying window today'], ['ja', '本日は条件を満たす時間帯なし']]) {
    assert.ok(appSource.includes(`clui129_no_window_today:'${text}'`), `missing ${lang} hint`);
  }
});

test('CL-UI-129 (5): CL-UI-91 filtering semantics are untouched', () => {
  const pass = grab('function clui91ChipFilterPass', 'function clui91ChipBoost');
  assert.match(pass, /recommend/);
  // the catalog change must not touch setSubjectFilter's validation contract
  const setter = grab('function setSubjectFilter', 'function clui66NextWindowValue');
  assert.match(setter, /clui66SubjectCatalogKeys\.includes\(key\)/);
});

test('CL-UI-129 (6): the artifact dictionary chain now ships full genre titles', () => {
  assert.match(builderSource, /def load_genre_full_names\(\)/);
  assert.match(builderSource, /"genre_full_names": load_genre_full_names\(\)/);
  assert.equal(artifact.dictionaries.genre_full_names.misty_forest['zh-TW'], '迷霧森林');
  assert.equal(artifact.dictionaries.genre_short_names.misty_forest['zh-TW'], '迷霧');
  const shorts = Object.keys(artifact.dictionaries.genre_short_names);
  for (const g of Object.keys(artifact.dictionaries.genre_full_names)) {
    assert.ok(shorts.includes(g), `${g} has a full title but no short name`);
  }
});
