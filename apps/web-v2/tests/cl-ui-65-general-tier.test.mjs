// CL-UI-65: dominant-reason gap fix + general-v0.1 baseline full catalog +
// three-tier display semantics (owner ruling).
//  (1) derived artifact rows carry tier + general_baseline (and the tw-005
//      regression: a failed day never renders a bare ✗ 未符 without a reason)
//  (2) card second line is three-tier: ✓推薦 chips / ○可拍 / ✗不宜 · short reason
//  (3) the modal quick view shares the semantics (modalDayRow carries the row)
//  (4) chips never include the general subject (separate field only)
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = join(here, '..', '..', '..');
const appSource = readFileSync(join(ROOT, 'assets', 'app.js'), 'utf8');
const indexSource = readFileSync(join(ROOT, 'index.html'), 'utf8');
// CL-CI-36: the artifact is read through the SAME stable pointer app.js uses
// (V2_SUBJECT_CARDS_FILE) — never a filename copied into the test.
const cardsFile = (appSource.match(/V2_SUBJECT_CARDS_FILE='([^']+)'/) || [])[1];
assert.ok(cardsFile, 'subject-cards filename pinned in app.js');
const artifact = JSON.parse(readFileSync(
  join(ROOT, 'data', 'v2', 'evaluations', cardsFile), 'utf8'));
// CL-PLAYABLE-160: the per-subject ○ 可拍 ceiling lives in the owner policy
// table (it must never ride on the W1-pinned evaluation bundle). A suitable
// entry names its capped subject through `opportunity_id`; the test resolves
// the cap from the SAME table the builder reads instead of trusting a flag.
const capsPolicy = JSON.parse(readFileSync(
  join(ROOT, 'data', 'v2', 'policy', 'max-tier-caps.json'), 'utf8'));
const caps = capsPolicy.caps || {};
const isCapped = (s) => s && caps[s.opportunity_id] === 'PLAYABLE';

const grab = (start, end) => {
  const i = appSource.indexOf(start);
  assert.ok(i >= 0, 'source slice not found: ' + start);
  return appSource.slice(i, appSource.indexOf(end, i));
};
const createSpotCardBlock = grab('function createSpotCard', 'function distanceToSpotKm');

const helperCode = grab('const V2_SUBJECT_CARDS_FILE', '// CL-UI-26: every 不符 verdict');
const tierDict = {
  'v2_general_shooting': '可拍',
  'v2_tier_shootable': '○ 可拍',
  'v2_tier_not_recommended': '✗ 不宜',
};
const makeHelpers = (tree) => new Function(
  `const i18nStub=${JSON.stringify(tierDict)};\nconst d=()=>i18nStub;\n` +
  `${helperCode}\nv2SubjectCards=${JSON.stringify(tree)};\n` +
  'return {v2SubjectCardRow,v2GeneralBaseline,v2GeneralLineText,v2SubjectCardShorts,v2SubjectCardShortReason};')();

// CL-CI-142 (requirement 3): this is a corpus assertion. It stays STRICT over
// every row the generation carries — a row missing tier/general_baseline still
// fails — but an empty corpus is a named skip, not a fail, and the "all three
// tiers occur" / "a real not_recommended corpus" counts are data coincidences
// that moved to their own derived cases below (a generation with no shootable
// day is weather, not code).
const corpusRows = [];
for (const [pid, days] of Object.entries(artifact.places)) {
  for (const [dt, row] of Object.entries(days || {})) corpusRows.push({pid, dt, row});
}
const tierCount = corpusRows.reduce((a, r) => {
  const k = r.row && r.row.tier != null ? r.row.tier : 'null_tier';
  a[k] = (a[k] || 0) + 1; return a;
}, {});
const absentTiers = ['recommend', 'shootable', 'not_recommended'].filter(t => !tierCount[t]);
const badRowsInCorpus = corpusRows.filter(({row}) => row && !(row.suitable || []).length && row.tier === 'not_recommended');

test('CL-UI-65 (1): every derived row carries tier + general_baseline (corpus-wide)', (t) => {
  if (!corpusRows.length) {
    t.skip('no corpus in this generation: 0 derived subject-card rows under data/v2/evaluations/' + cardsFile);
    return;
  }
  for (const {pid, dt, row} of corpusRows) {
    const gb = row.general_baseline;
    assert.ok(gb && typeof gb.ok === 'boolean', `${pid} ${dt}: general_baseline present`);
    if (gb.ok) assert.equal(gb.reason_short, null, `${pid} ${dt}: an ok baseline carries no reason_short`);
    // CL-DATA-68: TODAY rows (tier_basis=remaining) judge the remaining
    // period — the full-day body may disagree with the remaining verdict;
    // cross-day rows keep the CL-UI-65 rule.
    if (row.tier_basis === 'remaining') {
      assert.ok(['recommend', 'shootable', 'not_recommended', null].includes(row.tier),
        `${pid} ${dt}: a remaining-basis row carries a legal tier (${row.tier})`);
    } else if ((row.suitable || []).length) {
      // CL-PHYS-05 §2: a day whose every qualifying subject qualified only
      // through its marginal band (○ 可拍) is deliberately capped to
      // `shootable` by the builder and carries the 邊緣條件·可拍 note. Assert
      // that ceiling explicitly instead of demanding `recommend` for it —
      // this is stricter than the old rule, which only knew one direction.
      const allMarginal = (row.suitable || []).every(s => s && s.marginal);
      // CL-PLAYABLE-160: the SECOND ceiling. When every qualifying subject of
      // the day is capped at ○ 可拍 by the owner policy table, the day must
      // publish `shootable` — never `recommend` — and the reason must name the
      // capped subject (its contract name, carried as `name`), because the
      // card renders 「○ 可拍 · <subject name>」. Repeated here rather than
      // trusting the builder: an unenforced cap is the whole failure mode.
      const allCapped = (row.suitable || []).every(isCapped);
      if (allMarginal) assert.equal(row.tier, 'shootable',
        `${pid} ${dt}: a marginal-only day is shootable, never recommend (${row.tier})`);
      else if (allCapped) {
        assert.equal(row.tier, 'shootable',
          `${pid} ${dt}: an all-capped day is shootable, never recommend (${row.tier})`);
        const names = (row.suitable || []).map(s => s && s.name).filter(Boolean);
        assert.ok(names.length, `${pid} ${dt}: a capped subject carries its name`);
        assert.ok(names.some(n => JSON.stringify(n) === JSON.stringify(row.tier_reason)),
          `${pid} ${dt}: the cap reason names the capped subject (${JSON.stringify(row.tier_reason)})`);
      }
      else assert.equal(row.tier, 'recommend',
        `${pid} ${dt}: a row with suitable subjects is recommend (${row.tier})`);
    }
    else if (gb.ok) assert.equal(row.tier, 'shootable', `${pid} ${dt}: an ok baseline with no subject is shootable (${row.tier})`);
  }
});

test('CL-UI-65 (1b): all three tier verdicts occur in the derived corpus',
  {skip: absentTiers.length
    ? `no exemplar in this generation: ${absentTiers.map(t => `${t}-tier rows`).join(', ')}`
    : false},
  () => {
    const counts = {recommend: tierCount.recommend || 0, shootable: tierCount.shootable || 0,
      not_recommended: tierCount.not_recommended || 0};
    assert.ok(counts.recommend > 0 && counts.shootable > 0 && counts.not_recommended > 0,
      `all three tiers occur: ${JSON.stringify(counts)}`);
  });

// tw-005 (大稻埕碼頭) regression, re-stated refresh-robustly (CL-CI-36): the pinned
// place/day example drifts every scheduled refresh, but the DISPLAY contract it
// guarded does not — a ✗ 不宜 tier line (the suitable-empty not_recommended
// shape) never renders bare: every such row carries a short reason (curated
// votes or the general baseline fallback). Absence of that shape is a skip.
test('CL-UI-65 (1c): a suitable-empty ✗ 不宜 row always carries a short reason',
  {skip: badRowsInCorpus.length ? false : 'no exemplar in this generation: a not_recommended row with no suitable subject'},
  () => {
    for (const {pid, dt, row} of badRowsInCorpus) {
      // CL-DATA-68: a TODAY row's short reason lives in tier_reason (the
      // remaining-period verdict); the day-level words back it up.
      const reason = row.tier_reason || row.dominant_reason ||
        ((row.general_baseline || {}).reason_short || null);
      assert.ok(reason, `${pid} ${dt} ✗ 不宜 row carries a short reason`);
    }
  });

// CL-PLAYABLE-160: prove BOTH directions from the corpus the generation
// actually carries — the capped day publishes ○ 可拍 named by its subject, and
// a day whose suitable subject is NOT in the policy table still reaches
// ✓ 推薦. A one-direction flip (only asserting the capped case) cannot tell a
// working ceiling from a builder that demotes every suitable day.
const cappedRows = corpusRows.filter(({row}) => (row.suitable || []).length
  && row.tier_basis !== 'remaining'
  && !(row.suitable || []).every(s => s && s.marginal)
  && (row.suitable || []).every(isCapped));
const uncappedRows = corpusRows.filter(({row}) => (row.suitable || []).length
  && row.tier_basis !== 'remaining'
  && !(row.suitable || []).every(s => s && s.marginal)
  && !(row.suitable || []).every(isCapped));

test('CL-PLAYABLE-160: a capped suitable subject caps the day; an uncapped one still recommends',
  {skip: (!cappedRows.length || !uncappedRows.length)
    ? `no exemplar in this generation: capped=${cappedRows.length}, uncapped=${uncappedRows.length}`
    : false},
  () => {
    const {pid: cpid, dt: cdt, row: crow} = cappedRows[0];
    assert.equal(crow.tier, 'shootable',
      `${cpid} ${cdt}: a day whose only suitable subjects are PLAYABLE-capped is shootable`);
    const cappedEntry = crow.suitable.find(isCapped);
    assert.ok(caps[cappedEntry.opportunity_id] === 'PLAYABLE',
      `${cappedEntry.opportunity_id}: the cap is declared by the owner policy table`);
    assert.deepEqual(crow.tier_reason, cappedEntry.name,
      `${cpid} ${cdt}: the ○ 可拍 reason names the capped subject`);
    // the chip itself still resolves to a trilingual dictionary entry — the
    // cap renames the tier, never the chip (CL-UI-62/63)
    const genreDict = artifact.dictionaries.genre_short_names;
    const canon = (o) => JSON.stringify([o.en, o.ja, o['zh-TW']]);
    const allowed = new Set(Object.values(genreDict).map(canon));
    assert.ok(allowed.has(canon(cappedEntry.subject_short)),
      `${cpid} ${cdt}: the capped chip is a genre dictionary entry`);

    const {pid: upid, dt: udt, row: urow} = uncappedRows[0];
    assert.equal(urow.tier, 'recommend',
      `${upid} ${udt}: a day with an uncapped suitable subject stays recommend`);
    assert.ok(urow.suitable.some(s => !isCapped(s) && !s.opportunity_id),
      `${upid} ${udt}: the uncapped subject carries no cap key`);
  });


test('CL-UI-65 (2): three-tier second line renders per tier', () => {
  const h = makeHelpers(artifact);
  // shootable tier line: ○可拍 · 可拍
  const shootable = grab('const scSecondLine=', 'const opportunityName=');
  assert.ok(shootable.includes('v2-verdict-mid'), 'shootable tier uses the mid verdict style');
  assert.ok(shootable.includes('v2_tier_shootable') && shootable.includes('v2_general_shooting'));
  // not_recommended line: ✗不宜 · short reason (general reason backs up curated)
  assert.ok(shootable.includes('v2_tier_not_recommended') && shootable.includes('scTierReason'));
  // CL-UI-71: the ✓推薦/✓符合 labeled line retired with the old format —
  // the recommend tier is expressed by the curated per-subject rows themselves.
  assert.ok(!createSpotCardBlock.includes("scTier==='recommend'?d().v2_tier_recommend:d().card_line_ok"),
    'old ok-line retired');
  // helper semantics
  const row = {general_baseline: {ok: false, reason_short: {'zh-TW': '雨', en: 'rain', ja: '雨'}}};
  assert.equal(h.v2GeneralLineText(row, 'zh-TW'), '可拍 · ✗ 不宜 · 雨');
  assert.equal(h.v2GeneralLineText(row, 'en'), '可拍 · ✗ 不宜 · rain');
  assert.equal(h.v2GeneralLineText({general_baseline: {ok: true, reason_short: null}}, 'zh-TW'),
    '可拍 · ○ 可拍');
  assert.equal(h.v2GeneralLineText(null, 'zh-TW'), '');
  assert.equal(h.v2GeneralLineText({}, 'zh-TW'), '');
});

test('CL-UI-65 (3): the modal quick view shares the three-tier semantics', () => {
  const modalRow = grab('function modalDayRow', '// CL-UI-29');
  // CL-CI-44: the row gained the spot + dateKey so it can render the day's
  // WMO/temperature chip; the tier semantics are unchanged.
  assert.match(modalRow, /function modalDayRow\(label,info,scRow,spot,dateKey\)/);
  assert.ok(modalRow.includes('v2GeneralLineText(scRow,currentLang)'),
    'none-branch appends the general tier line');
  // CL-UI-XX: the modal no longer renders the 7-day overview (owner removed the
  // whole summary block); the row helper stays for any remaining surface.
  assert.ok(!appSource.includes('overviewRows'), 'no overview rows are built');
  assert.ok(appSource.includes('function modalDayRow('), 'the helper itself is retained');
});

test('CL-UI-65 (4): chips never include the general subject', () => {
  // suitable carries curated genres only; the general line renders from
  // general_baseline, a separate field
  for (const days of Object.values(artifact.places)) {
    for (const row of Object.values(days)) {
      for (const s of (row.suitable || [])) {
        assert.ok(!['可拍', '一般'].includes(s.subject_short['zh-TW']),
          `general subject leaked into chips: ${s.subject_short['zh-TW']}`);
      }
    }
  }
  // the chip list is built from suitable only — never from general_baseline
  const shortsFn = grab('function v2SubjectCardShorts', '// CL-UI-65');
  assert.ok(!shortsFn.includes('general_baseline'));
});

test('CL-UI-65 (5): mid-verdict style exists and stamps advanced to clui75', () => {
  const css = readFileSync(join(ROOT, 'assets', 'app.css'), 'utf8');
  assert.match(css, /\.v2-verdict-mid\s*{\s*color:/);
  assert.match(indexSource, /assets\/app\.js\?v=clui162/);
  assert.match(indexSource, /assets\/app\.css\?v=clui162/);
});
