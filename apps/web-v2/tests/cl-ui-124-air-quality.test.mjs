// CL-UI-124 — visibility + air quality are ONE reading.
//
// Owner spec (2026-11-30): the card's visibility chip and the air-quality chip
// merge into one grouped reading («能見度 28 km · 空氣良») that must stay on ONE
// line at 393 px (measured, not eyeballed); the detail dialog expands the group
// into PM2.5 / AOD with the four-level wording; the ✦ 「大氣極澄澈」 badge appears
// ONLY for the transparency-bonus genres at EXTREME_CLEAR. Presentation only:
// no threshold, no packages/core-v2, no class the evaluator does not emit.
//
// The interfaces are CL-PHYS-08's (per hour): air_quality_class ∈
// {EXTREME_CLEAR, GOOD, HAZY, HEAVY_HAZE} plus pm2_5 / dust / aod_550nm /
// visibility. An hour WITHOUT air_quality_class must render today's UI exactly
// (visibility chip only, no badge, no error).
//
// Run: node --test apps/web-v2/tests/cl-ui-124-air-quality.test.mjs
//      (Chromium at 1440×900 and 393×852; skipped when no binary is present)
import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn, spawnSync} from 'node:child_process';
import {readFileSync, mkdtempSync, existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';
import {tmpdir} from 'node:os';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = join(HERE, '..', '..', '..');
const appSource = readFileSync(join(APP, 'assets', 'app.js'), 'utf8');
const cssSource = readFileSync(join(APP, 'assets', 'app.css'), 'utf8');
const htmlSource = readFileSync(join(APP, 'index.html'), 'utf8');
const SUMMARY = JSON.parse(readFileSync(join(APP, 'tw_weather.json'), 'utf8'));

// ---------------------------------------------------------------- A. helpers
// The CL-UI-124 helper block runs for real in a sandbox: one i18n dictionary,
// one stub `esc`, no DOM. This is the same extracted-function harness the rest
// of the suite uses, so a wording/format change is caught without a browser.
const dictBlock = appSource.slice(appSource.indexOf('const i18nDict = {'), appSource.indexOf('const categoryKeys'));
const helperBlock = appSource.slice(appSource.indexOf('const VIS_GFS_CEILING_KM=24.1;'), appSource.indexOf('function clui82VisWord'));
assert.ok(dictBlock.includes('const i18nDict'), 'i18nDict block found');
assert.ok(helperBlock.includes('function clui124AirGroupHtml'), 'CL-UI-124 helper block found');

const factory = (lang) => new Function('LANG', [
  dictBlock,
  helperBlock,
  `let currentLang=LANG;`,
  `const d=()=>i18nDict[currentLang]||i18nDict['zh-TW'];`,
  `const esc=v=>String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');`,
  `return {clui124AqClass,clui124AqWord,clui124PmText,clui124AodText,clui124AirGroupHtml,clui124BadgeHtml,clui124GenreEnablesBonus,clui124KvAir,clui124MobileVis,visibilityText,visCellHtml};`,
].join('\n'))(lang);

const zh = factory('zh-TW');
const en = factory('en');
const ja = factory('ja');

const spotOf = (genre, id = 'fx-1') => ({spot_id: id, opportunities: [{opportunity_id: 'cp:' + id, genre_template: genre}]});
const hour = (cls, extra = {}) => Object.assign({visibility: 20, air_quality_class: cls, pm2_5: 12, aod_550nm: 0.11, dust: 8}, extra);

// ------------------------------------------------------------- B. unit tests
test('CL-UI-124 A1: the card reading is ONE group — 「能見度 28 km · 空氣良」', () => {
  const html = zh.clui124AirGroupHtml(hour('GOOD'), spotOf('waterfall'), null);
  assert.match(html, /^<span class="clui124-aq" data-aq="GOOD"/, 'one wrapper span carries the class');
  assert.match(html, /clui124-aq-vis/, 'visibility rides INSIDE the group');
  assert.match(html, /能見度<\/span> 20 km/, 'the word 能見度 prefixes the number');
  assert.match(html, / · <span class="clui124-aq-word">空氣良<\/span>/, 'the air word is the second half of the SAME group');
  assert.equal(html.match(/clui124-aq"/g).length, 1, 'never two group spans');
  for (const lang of [en, ja]) {
    const h = lang.clui124AirGroupHtml(hour('GOOD'), spotOf('waterfall'), null);
    assert.ok(h.includes(' · '), 'group separator in every locale');
  }
  assert.equal(en.clui124AirGroupHtml(hour('GOOD'), spotOf('waterfall'), null).includes('Visibility'), true, 'en label');
  assert.equal(ja.clui124AirGroupHtml(hour('GOOD'), spotOf('waterfall'), null).includes('視程'), true, 'ja label');
});

test('CL-UI-124 A2: four-level wording — exactly the evaluator\'s classes, in three languages', () => {
  const cases = [['EXTREME_CLEAR', '極澄澈', 'Exceptionally clear', '極めて澄明'],
                 ['GOOD', '空氣良', 'Good air', '空気良好'],
                 ['HAZY', '空氣略霾', 'Slightly hazy', 'やや霞む'],
                 ['HEAVY_HAZE', '霧霾濃重', 'Heavy haze', '濃い霧霾']];
  for (const [cls, z, e, j] of cases) {
    assert.equal(zh.clui124AqWord({air_quality_class: cls}), z, `${cls} zh-TW`);
    assert.equal(en.clui124AqWord({air_quality_class: cls}), e, `${cls} en`);
    assert.equal(ja.clui124AqWord({air_quality_class: cls}), j, `${cls} ja`);
  }
  assert.equal(zh.clui124AqWord({air_quality_class: 'PERFECT'}), null, 'a class the evaluator does not emit is never invented');
  assert.equal(zh.clui124AqWord({}), null);
});

test('CL-UI-124 A3: the ✦ badge is exactly the bonus genres at EXTREME_CLEAR', () => {
  const bonus = ['city_night', 'blue_hour_city', 'overlook', 'mountain_view', 'cloud_sea', 'night_sky', 'star_trails'];
  for (const g of bonus) {
    const b = zh.clui124BadgeHtml(spotOf(g), hour('EXTREME_CLEAR'), 'cp:fx-1');
    assert.match(b, /✦ 大氣極澄澈/, `${g} earns the badge`);
    assert.match(b, /clui124-badge/);
  }
  const near = ['waterfall', 'misty_forest', 'reflection', 'general', 'sunset', 'geological_landform'];
  for (const g of near) {
    assert.equal(zh.clui124BadgeHtml(spotOf(g), hour('EXTREME_CLEAR'), 'cp:fx-1'), '', `${g} never earns the badge`);
    // …but the plain numbers still show
    const html = zh.clui124AirGroupHtml(hour('EXTREME_CLEAR'), spotOf(g), 'cp:fx-1');
    assert.ok(html.includes('極澄澈') && !html.includes('✦'), `${g} keeps the plain wording`);
  }
  for (const cls of ['GOOD', 'HAZY', 'HEAVY_HAZE']) {
    assert.equal(zh.clui124BadgeHtml(spotOf('mountain_view'), hour(cls), 'cp:fx-1'), '', `${cls} is not the badge level`);
  }
  // the genre is resolved from the CABINET opportunity the card headlines, and
  // falls back to the place's own set when the id is unknown
  assert.equal(zh.clui124GenreEnablesBonus({opportunities: [{opportunity_id: 'a', genre_template: 'waterfall'}]}, 'a'), false);
  assert.equal(zh.clui124GenreEnablesBonus({opportunities: [{opportunity_id: 'a', genre_template: 'overlook'}]}, 'a'), true);
});

test('CL-UI-124 A4: no air_quality_class → today\'s UI exactly (no group, no badge)', () => {
  const old = {visibility: 20};
  assert.equal(zh.clui124AirGroupHtml(old, spotOf('mountain_view'), null), null, 'no group');
  assert.equal(zh.clui124BadgeHtml(spotOf('mountain_view'), old, null), '', 'no badge');
  const cells = zh.clui124KvAir(old);
  assert.equal(cells, '', 'no air cells when the hour carries no class');
  assert.ok(appSource.includes(`<span><span class="cap">\${esc(d().th_vis)}</span> <b class="key-metric td-vis">\${visCellHtml(item.visibility,item.visibility_source)}</b></span>\${clui124KvAir(item)}`),
    'the shipped visibility cell stays in the kv row, with the air cells appended after it');
  assert.equal(zh.clui124MobileVis(old), '20 km');
});

test('CL-UI-124 A5: the dialog expands the group into PM2.5 / AOD; missing numbers are 「—」 + 資料不足, never 0', () => {
  const cells = zh.clui124KvAir(hour('GOOD'));
  assert.match(cells, /<span class="cap">空氣<\/span> <b class="clui124-aq-word">空氣良<\/b>/, 'the four-level word in its own cell');
  assert.ok(!cells.includes('td-vis'), 'the visibility cell is NOT duplicated here — it stays in the kv row');
  assert.match(cells, /<span class="cap">PM2\.5<\/span> <b>12 µg\/m³<\/b>/, 'PM2.5 with its unit');
  assert.match(cells, /<span class="cap">AOD<\/span> <b>0\.11<\/b>/, 'AOD to two decimals');
  assert.ok(!cells.includes('clui124-aq-missing'), 'complete numbers carry no 資料不足 note');

  const partial = zh.clui124KvAir(hour('HAZY', {pm2_5: null, aod_550nm: undefined}));
  assert.match(partial, /<span class="cap">PM2\.5<\/span> <b>—<\/b><\/span>/, 'missing PM2.5 is an honest dash');
  assert.match(partial, /<span class="cap">AOD<\/span> <b>—<\/b>/, 'missing AOD is an honest dash');
  assert.match(partial, /clui124-aq-missing">空氣資料不足</, 'the honest 資料不足 wording rides the missing numbers');
  assert.ok(!/<b>0(?:\.0+)?<\/b>/.test(partial), 'a missing number is NEVER printed as 0');

  const zero = zh.clui124KvAir(hour('GOOD', {pm2_5: 0, aod_550nm: 0}));
  assert.match(zero, /<b>0 µg\/m³<\/b>/, 'a MEASURED 0 is printed as measured (it is not missing)');
  assert.ok(!zero.includes('空氣資料不足'), 'measured zero is not "no data"');

  assert.equal(en.clui124KvAir(hour('HAZY', {pm2_5: null, aod_550nm: null})).includes('Air data unavailable'), true);
  assert.equal(ja.clui124KvAir(hour('HAZY', {pm2_5: null, aod_550nm: null})).includes('大気データ不足'), true);
});

test('CL-UI-124 A6: i18n — every new key in all three dictionaries + the extracted locale sidecar', () => {
  const keys = ['clui124_vis_label', 'clui124_aq_extreme_clear', 'clui124_aq_good', 'clui124_aq_hazy', 'clui124_aq_heavy_haze',
    'clui124_aq_unknown', 'clui124_badge', 'clui124_badge_tip', 'clui124_aq_tip', 'clui124_pm25', 'clui124_aod', 'clui124_aq_numbers_tip'];
  for (const key of keys) {
    const hits = (appSource.match(new RegExp(`\\b${key}:'`, 'g')) || []).length;
    assert.ok(hits >= 3, `${key} present in all three i18nDict blocks (${hits})`);
  }
  // the extraction pipeline (scripts/i18n_extract.py) now publishes the homepage
  // dictionary as locales/<lang>/home.json — the three locales must agree.
  const dicts = ['zh-TW', 'en', 'ja'].map(l => JSON.parse(readFileSync(join(APP, 'locales', l, 'home.json'), 'utf8')));
  const WORD_KEYS = new Set(['clui124_vis_label', 'clui124_aq_extreme_clear', 'clui124_aq_good', 'clui124_aq_hazy',
    'clui124_aq_heavy_haze', 'clui124_aq_unknown', 'clui124_badge', 'clui124_badge_tip', 'clui124_aq_tip', 'clui124_aq_numbers_tip']);
  for (const key of keys) {
    const values = dicts.map(d => d[key]);
    for (const v of values) assert.ok(typeof v === 'string' && v.trim(), `${key} non-empty in every locale (${values.join(' / ')})`);
    // PM2.5 / AOD are metric symbols, identical in every language by design
    if (WORD_KEYS.has(key)) assert.equal(new Set(values).size, 3, `${key} is genuinely translated, not copied (${values.join(' / ')})`);
  }
  assert.deepEqual(Object.keys(dicts[0]).sort(), Object.keys(dicts[1]).sort(), 'zh-TW/en key sets identical');
  assert.deepEqual(Object.keys(dicts[0]).sort(), Object.keys(dicts[2]).sort(), 'zh-TW/ja key sets identical');

  // the extractor itself still runs and still agrees on parity
  const run = spawnSync('python', [join(APP, 'scripts', 'i18n_extract.py'), APP], {encoding: 'utf8'});
  if (run.error && run.error.code === 'ENOENT') {
    assert.ok(true, 'python unavailable in this environment; parity asserted above');
  } else {
    assert.equal(run.status, 0, `i18n_extract.py must exit clean (${run.stderr || run.stdout})`);
    const out = JSON.parse(run.stdout.trim().split('\n').pop());
    assert.deepEqual(Object.values(out.home_keys), [out.home_keys['zh-TW'], out.home_keys['zh-TW'], out.home_keys['zh-TW']], 'home key counts equal across locales');
  }
});

test('CL-UI-124 A7: wiring + no hard-coded Chinese in the render paths', () => {
  const fn = (start, end) => {
    const a = appSource.indexOf(start);
    assert.ok(a >= 0, `${start} found`);
    return appSource.slice(a, appSource.indexOf(end, a));
  };
  const groupFn = fn('function clui124AirGroupHtml', 'function clui124GenreEnablesBonus');
  const kvFn = fn('function clui124KvAir', 'function clui124MobileVis');
  for (const body of [groupFn, kvFn]) {
    assert.ok(!/[\u4e00-\u9fff]/.test(body.replace(/\/\/[^\n]*/g, '')), 'user-visible copy comes from d(), never a Chinese literal');
    assert.ok(body.includes('d().'), 'reads the i18n dictionary');
  }
  // the card chip, the dialog kv row and the mobile tile all call the helpers
  // The call is guarded: the CL-UI-118 harnesses slice clui115NowChipHtml on
  // its own, so a missing helper must degrade to the shipped visibility bit
  // instead of throwing.
  assert.ok(appSource.includes('clui124AirGroupHtml(r,spot,oppId)'), 'the now chip renders the group');
  assert.ok(appSource.includes("(typeof clui124AirGroupHtml==='function')"), 'and guards the helper before calling it');
  assert.ok(appSource.includes('${clui124KvAir(item)}'), 'the dialog kv row appends the air cells');
  assert.ok(appSource.includes('${clui124MobileAir(item)}'), 'the mobile hour tile appends the same group');
  // the sidecar row passes the evaluator fields through verbatim
  assert.ok(appSource.includes('air_quality_class:e.air_quality_class,pm2_5:e.pm2_5,dust:e.dust,aod_550nm:e.aod_550nm'), 'sidecar → row mapping');
  // CL-VIS-UNCAPPED: the ceiling constant only drives the fallback label now;
  // a best_match hour is never capped.
  assert.ok(appSource.includes('const VIS_GFS_CEILING_KM=24.1;'), 'gfs ceiling constant');
  assert.ok(appSource.includes("src!=='best_match'"), 'cap label requires a fallback source');
  // CSS: one group, one line
  assert.match(cssSource, /\.clui124-aq\{display:inline-flex;align-items:center;gap:2px;white-space:nowrap\}/, 'the group cannot wrap internally');
  assert.match(cssSource, /\.clui124-aq\.clui124-aq-badge \.clui124-aq-lbl\{display:none\}/, 'the measured degrade drops the word 能見度 first');
  assert.match(cssSource, /@media \(max-width:430px\) \{\s*\/\* phone widths[\s\S]{0,400}\.clui124-badge\{padding:0 2px\}/, 'the phone rule tightens the badge pill to fit 393 px');
  // cache-bust bump on the page this ticket edits
  assert.match(htmlSource, /assets\/app\.js\?v=clui155/);
  assert.match(htmlSource, /assets\/app\.css\?v=clui155/);
});

// ------------------------------------------------------------- C. Chromium
const BROWSER = [
  process.env.CHROMIUM_EXECUTABLE,
  process.env.CHROME_PATH,
  ...(process.platform === 'win32'
    ? ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe']
    : ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser']),
].filter(Boolean).find(p => existsSync(p)) || null;
const NO_BROWSER = 'no browser binary available in this environment; this suite runs in the Chromium job';
const browserTest = BROWSER ? test : () => {};
if (!BROWSER) test('CL-UI-124 (browser)', {skip: NO_BROWSER}, () => {});

const MIME = {'.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png', '.svg': 'image/svg+xml', '.ico': 'image/x-icon'};
const NO_STORE = {'cache-control': 'no-store'};
const TPE = 'Asia/Taipei';
const tpeDate = (off = 0) => new Intl.DateTimeFormat('en-CA', {timeZone: TPE, year: 'numeric', month: '2-digit', day: '2-digit'}).format(new Date(Date.now() + off * 864e5));
const tpeHour = () => String(Number(new Intl.DateTimeFormat('en-GB', {timeZone: TPE, hour: '2-digit', hour12: false}).format(new Date())) % 24).padStart(2, '0') + ':00';

let server, baseURL, chrome, ws, send, evaljs, ready, sidecarAq = true, sidecarMode = 'ok';
const pendingCalls = new Map();
let nextId = 0;
const pageErrors = [];
const sleep = ms => new Promise(r => setTimeout(r, ms));

const FIXTURE = [
  {id: 'fx124-look', genre: 'mountain_view', cls: 'EXTREME_CLEAR', pm: 12, aod: 0.11, vis: 28},
  {id: 'fx124-fall', genre: 'waterfall', cls: 'EXTREME_CLEAR', pm: 12, aod: 0.11, vis: 28},
  {id: 'fx124-good', genre: 'overlook', cls: 'GOOD', pm: 12, aod: 0.11, vis: 28},
];
const DIALOG_PLACE = 'tw-001';

function sidecarBody() {
  const today = tpeDate(), hour = tpeHour(), places = {};
  for (const f of FIXTURE) {
    const e = {local_date: today, hour, wmo: 3, temp_c: 21.5, vis_km: f.vis,
      // CL-VIS-SRC: a 28 km reading cannot come from the 24.14 km-clamped
      // gfs leg, so the sidecar marks it best_match — and the card must print
      // 28 km, never 「≥ 24 km」.
      visibility_source: 'best_match', is_today: true};
    if (sidecarAq) Object.assign(e, {air_quality_class: f.cls, pm2_5: f.pm, aod_550nm: f.aod, dust: 8});
    places[f.id] = e;
  }
  return JSON.stringify({artifact_version: 'now-sidecar@1', generated_at: new Date().toISOString(),
    source_bundle: 'evaluations-latest.json', hours: 168, places});
}

// The dialog fixture: one real place's hourly shard, with air fields on 10:00
// (complete) and 11:00 (class present, numbers missing) and none on 09:00 — the
// three dialog states the owner asked for in one fixture.
const THEMES = ['mountain_view', 'overlook', 'city_night', 'blue_hour_city', 'cloud_sea', 'night_sky', 'star_trails', 'waterfall', 'sunset', 'sunrise', 'golden_hour', 'general'];
function shardRows() {
  const rows = [];
  for (let day = 0; day < 3; ++day) {
    const date = tpeDate(day);
    for (let h = 0; h < 24; ++h) {
      const hh = String(h).padStart(2, '0') + ':00';
      const r = {time: `${date} ${hh}`, local_date: date, weather_code: 3, temp: 20 + h * 0.1, visibility: 20,
        wind: 2.1, rh: 70, c_low: 20, c_mid: 30, c_high: 10, cloud_base_asl: 900, precipitation: 0,
        theme_scores: {}, opportunity_scores: {}};
      for (const t of THEMES) r.theme_scores[t] = {score: 1};
      if (h === 10) Object.assign(r, {air_quality_class: 'GOOD', pm2_5: 12, aod_550nm: 0.11, dust: 8});
      if (h === 11) Object.assign(r, {air_quality_class: 'HAZY', pm2_5: null, aod_550nm: null});
      rows.push(r);
    }
  }
  return rows;
}

async function boot() {
  if (ready) return ready;
  ready = (async () => {
    server = createServer((req, res) => {
      res.on('error', () => {});
      const raw = decodeURI(req.url).split('?')[0];
      const shard = /^\/weather_details\/tw\/(.+)\.json$/.exec(raw);
      if (shard) {
        const id = shard[1];
        if (id !== DIALOG_PLACE) { res.writeHead(404); res.end('not found'); return; }
        const body = JSON.stringify({schema_version: SUMMARY.schema_version, updated_at: SUMMARY.updated_at,
          spot: {spot_id: id, updated_at: SUMMARY.updated_at, hourly_forecast: shardRows()}});
        res.writeHead(200, {...NO_STORE, 'content-type': 'application/json', 'content-length': Buffer.byteLength(body)});
        res.end(body); return;
      }
      if (raw === '/apps/web-v2/now-latest.json') {
        // The PUBLISH step withdraws this artifact whenever the weather shards
        // are stale (NOW_SIDECAR_STALE_SHARDS), so "the live sidecar exists in
        // this checkout" is the repo's publish state — never a test
        // precondition. The harness serves its OWN sidecar from `sidecarBody()`
        // and `sidecarMode:'missing'` reproduces the withdrawn state on purpose.
        if (sidecarMode === 'missing') { res.writeHead(404, NO_STORE); res.end('withdrawn'); return; }
        const body = sidecarBody();
        res.writeHead(200, {...NO_STORE, 'content-type': 'application/json', 'content-length': Buffer.byteLength(body)});
        res.end(body); return;
      }
      if (raw === '/apps/web-v2/evaluations-latest.json') {
        const bundle = JSON.parse(readFileSync(join(APP, 'apps/web-v2/evaluations-latest.json'), 'utf8'));
        bundle.generated_at = new Date().toISOString();
        const body = JSON.stringify(bundle);
        res.writeHead(200, {...NO_STORE, 'content-type': 'application/json', 'content-length': Buffer.byteLength(body)});
        res.end(body); return;
      }
      const file = join(APP, raw === '/' ? 'index.html' : raw.slice(1));
      try {
        const body = readFileSync(file);
        res.writeHead(200, {...NO_STORE, 'content-type': MIME[file.slice(file.lastIndexOf('.'))] || 'application/octet-stream'});
        res.end(body);
      } catch { res.writeHead(404); res.end('not found'); }
    });
    await new Promise(r => server.listen(0, '127.0.0.1', r));
    baseURL = `http://127.0.0.1:${server.address().port}/`;
    chrome = spawn(BROWSER, ['--headless=new', '--disable-gpu', '--no-sandbox', '--disable-dev-shm-usage',
      '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--no-first-run',
      '--remote-debugging-port=0', '--window-size=1440,900',
      '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'clui124-')), 'about:blank'], {stdio: ['ignore', 'ignore', 'pipe']});
    const wsUrl = await new Promise((resolve, reject) => {
      let buf = '';
      const t = setTimeout(() => reject(new Error('no devtools endpoint')), 60000);
      chrome.stderr.on('data', d => {
        buf += d;
        const m = buf.match(/DevTools listening on (ws:\/\/\S+)/);
        if (m) { clearTimeout(t); resolve(m[1]); }
      });
      chrome.on('error', e => reject(new Error('spawn: ' + e.message)));
    });
    const dbgHost = wsUrl.match(/ws:\/\/([^/]+)/)[1];
    let targets = [];
    for (let i = 0; i < 40; ++i) {
      targets = await (await fetch(`http://${dbgHost}/json/list`)).json();
      if (targets.some(t => t.type === 'page')) break;
      await sleep(250);
    }
    ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
    ws.onmessage = e => {
      const m = JSON.parse(e.data);
      if (m.id && pendingCalls.has(m.id)) { pendingCalls.get(m.id)(m); pendingCalls.delete(m.id); }
      if (m.method === 'Runtime.exceptionThrown') {
        const d = m.params && m.params.exceptionDetails || {};
        pageErrors.push((d.exception && d.exception.description) || d.text || 'exception');
      }
    };
    send = (method, params = {}) => new Promise((resolve, reject) => {
      const i = ++nextId;
      pendingCalls.set(i, m => m.error ? reject(new Error(m.error.message)) : resolve(m.result));
      ws.send(JSON.stringify({id: i, method, params}));
    });
    evaljs = async expr => {
      const r = await send('Runtime.evaluate', {expression: expr, returnByValue: true, awaitPromise: true});
      if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || 'page error');
      return r.result && r.result.value;
    };
    await send('Page.enable');
    await send('Runtime.enable');
    return true;
  })().catch(e => { ready = null; throw e; });
  return ready;
}

// Build the three fixture cards through the page's own seams, inside a real
// `.container` grid, so width/gap/typography are the shipped ones. The hourly
// rows that feed each card's now chip come from the harness's own data
// (`window.__clui115.setNowRows`, the documented shard seam) whenever the page
// has no sidecar entry for the id — so the group is measured even on a checkout
// whose `now-latest.json` was withdrawn and whose list renders no cards at all.
const FX_BUILD = `(specs, aq) => {
  const R = window.CLForecastRenderers;
  if (!R || !R.createCard || !R.registerSyntheticRows) return {error:'renderer seams missing'};
  const tz = 'Asia/Taipei';
  const today = R.localDate(tz, 0);
  const hourNow = Number(new Intl.DateTimeFormat('en-GB',{timeZone:tz,hour:'2-digit',hour12:false}).format(new Date()));
  const hh = h => String(((h % 24) + 24) % 24).padStart(2,'0') + ':00';
  const rowsFor = s => [-1, 0, 1].map(k => {
    const r = {time: today + ' ' + hh(hourNow + k), local_date: today, weather_code: 3, temp: 21.5,
      visibility: s.vis, wind: 2.1, rh: 70, c_low: 20, c_mid: 30, c_high: 10, cloud_base_asl: 900, precipitation: 0,
      theme_scores: {}, opportunity_scores: {}};
    if (aq) Object.assign(r, {air_quality_class: s.cls, pm2_5: s.pm, aod_550nm: s.aod, dust: 8});
    return r;
  });
  const short = (zh,en,ja) => ({'zh-TW':zh, en:en||zh, ja:ja||zh});
  const GENRES = {genre_short_names:{overlook:short('眺望'), waterfall:short('瀑布'), mountain_view:short('山景')}};
  const GOOD = ['11:00','12:00'];
  const host = document.createElement('div');
  host.className = 'container';
  host.id = 'clui124-fixture';
  document.body.appendChild(host);
  const out = [];
  for (const s of specs) {
    const spot = {spot_id:s.id, name:s.id, elevation:500, name_i18n:short(s.id), timezone:tz, scenes:[],
      opportunities:[{opportunity_id:'cp:'+s.id, genre_template:s.genre}]};
    R.registerSyntheticRows(s.id, {[today]:{tier:'recommend', suitable:[{genre:s.genre,
      subject_short:GENRES.genre_short_names[s.genre], name:GENRES.genre_short_names[s.genre], window:GOOD.slice()}]}},
      GENRES, [{local_date:today, state:'GUIDANCE_SATISFIED', good_hours:GOOD.slice(), hour_counts:{}}]);
    // no sidecar entry for this id (withdrawn artifact / pending fetch) ⇒ seed
    // the shard cache with the harness rows BEFORE the card is built, so the
    // card's own attach paints from them exactly as a serving shard would
    const hasSidecarRow = !!(window.__clui117 && window.__clui117.hasPlace && window.__clui117.hasPlace(s.id));
    if (!hasSidecarRow && window.__clui115 && window.__clui115.setNowRows) window.__clui115.setNowRows(s.id, rowsFor(s));
    const card = R.createCard(spot, {opportunity_id:'cp:'+s.id, temp:21.5, cloud_base_asl:800, visibility:24.8}, {theme:'mountain_view'});
    card.style.contentVisibility = 'visible';
    card.setAttribute('data-fixture', s.id);
    host.appendChild(card);
    out.push(card.getAttribute('data-fixture'));
  }
  window.__clui124Cleanup = () => host.remove();
  return {n: out.length};
}`;

// Load the real page, then build the fixture cards through the page's own
// renderer seams (`CLForecastRenderers.registerSyntheticRows` + `createCard`).
//
// PRECONDITION: the page's own script — NOT the checked-in catalog. `apps/web-v2/now-latest.json` is withdrawn by the publish
// step whenever the weather shards are stale and `evaluations-latest.json` is a
// regenerated artifact, so "the live list happens to hold N cards today" is the
// repo's publish state. Waiting on it made these cases red for reasons that had
// nothing to do with the reading they assert (CI: "the card opener exists and
// ran (no card)" after the sidecar was withdrawn).
async function load(width, height, {aq = true, sidecar = 'ok'} = {}) {
  await boot();
  sidecarAq = aq;
  sidecarMode = sidecar;
  pageErrors.length = 0;
  await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 700});
  await send('Page.navigate', {url: baseURL + 'index.html'});
  // Page-internal readiness only: the renderer seams exist. The sidecar fetch is
  // waited on only briefly and never asserted — on a checkout whose catalog
  // renders nothing the page legitimately never requests it, and the fixture
  // supplies its own hourly rows in that case.
  const deadline = Date.now() + 60000;
  let seams = false;
  while (Date.now() < deadline) {
    await sleep(300);
    seams = await evaljs(`!!(window.CLForecastRenderers && window.CLForecastRenderers.createCard && window.CLForecastRenderers.registerSyntheticRows)`).catch(() => false);
    if (seams) break;
  }
  assert.ok(seams, 'the page installed its renderer seams');
  let cards = 0;
  for (let i = 0; i < 50; ++i) {
    const settled = await evaljs(`(window.__clui117 && window.__clui117.state()) || 'missing'`).catch(() => 'missing');
    if (settled === 'ready' || settled === 'unusable') break;
    await sleep(300);
  }
  await sleep(800);
  await evaljs(`(() => { if (window.__clui124Cleanup) window.__clui124Cleanup(); return true; })()`);
  const specs = FIXTURE;
  const built = await evaljs(`(${FX_BUILD})(${JSON.stringify(specs)}, ${aq ? 'true' : 'false'})`);
  assert.ok(built && built.n === specs.length, `fixture cards built (${built && built.error})`);
  await sleep(1200);
  cards = await evaljs(`document.querySelectorAll('#spots-container .card').length`).catch(() => 0);
  return cards;
}

// The dialog fixture. The dialog reads the place's HOURLY SHARD (this harness
// serves one for DIALOG_PLACE), so the card only has to exist and carry its own
// opener: build it through the page's renderer (`createCard`, the seam FX_BUILD
// already uses), never from the shipped list. Looking the card up in
// `#spots-container` made the case depend on whether that real place was still
// recommended in the checked-in bundle at run time — the CI red was "no card"
// while every air assertion was fine.
const DIALOG_BUILD = `(placeId) => {
  const R = window.CLForecastRenderers;
  if (!R || !R.createCard || !R.registerSyntheticRows) return 'renderer seams missing';
  const tz = 'Asia/Taipei';
  const today = R.localDate(tz, 0);
  const short = (zh,en,ja) => ({'zh-TW':zh, en:en||zh, ja:ja||zh});
  const GENRES = {genre_short_names:{city_night:short('夜景')}};
  const GOOD = ['18:00','19:00'];
  const spot = {spot_id:placeId, name:placeId, elevation:500, name_i18n:short(placeId), timezone:tz, scenes:[],
    opportunities:[{opportunity_id:'cp:'+placeId, genre_template:'city_night'}]};
  R.registerSyntheticRows(placeId, {[today]:{tier:'recommend', suitable:[{genre:'city_night',
    subject_short:GENRES.genre_short_names.city_night, name:GENRES.genre_short_names.city_night, window:GOOD.slice()}]}},
    GENRES, [{local_date:today, state:'GUIDANCE_SATISFIED', good_hours:GOOD.slice(), hour_counts:{}}]);
  const host = document.createElement('div');
  host.className = 'container';
  host.id = 'clui124-dialog-host';
  document.body.appendChild(host);
  const card = R.createCard(spot, {opportunity_id:'cp:'+placeId, temp:21.5, cloud_base_asl:800, visibility:24.8}, {theme:'city_night'});
  host.appendChild(card);
  // __clui45Open is the product's OWN opener (set by createSpotCard), so this
  // is the same call the list uses when a click races a repaint.
  if (typeof card.__clui45Open !== 'function') return 'no opener';
  card.__clui45Open();
  return 'ok';
}`;

async function openDialogCard() {
  const opened = await evaljs(`(${DIALOG_BUILD})(${JSON.stringify(DIALOG_PLACE)})`);
  assert.equal(opened, 'ok', `the fixture card opener exists and ran (${opened})`);
}

async function measure() {
  return evaljs(`(() => {
    const host = document.getElementById('clui124-fixture');
    return [...host.querySelectorAll('.card')].map(c => {
      const chips = c.querySelector('.card-metric-chips');
      const now = c.querySelector('.now-wx');
      const g = c.querySelector('.clui124-aq');
      const gr = g && g.getBoundingClientRect();
      const cs = getComputedStyle(c);
      return {
        id: c.getAttribute('data-fixture'),
        chipsH: chips ? Math.round(chips.getBoundingClientRect().height) : 0,
        nowH: now ? Math.round(now.getBoundingClientRect().height) : 0,
        text: now ? now.textContent.replace(/\\s+/g, ' ').trim() : '',
        badge: (c.querySelector('.clui124-badge') || {}).textContent || '',
        groupW: gr ? Math.round(gr.width) : null,
        groupH: gr ? Math.round(gr.height) : null,
        // a wrapped group would report >1 client rect
        groupRects: g ? g.getClientRects().length : 0,
        groupOverflow: g ? Math.round(g.scrollWidth - g.clientWidth) : null,
        nowOverflow: now ? Math.round(now.scrollWidth - now.clientWidth) : null,
        cardW: Math.round(c.getBoundingClientRect().width),
        bodyW: document.documentElement.clientWidth,
        lblShown: !!(g && g.querySelector('.clui124-aq-lbl') && getComputedStyle(g.querySelector('.clui124-aq-lbl')).display !== 'none'),
        fi: cs.fontSize,
      };
    });
  })()`);
}

for (const [w, h] of [[1440, 900], [393, 852]]) {
  browserTest(`CL-UI-124 B (${w}×${h}): the grouped reading is ONE line, and the badge is genre-gated`, {timeout: 240000}, async () => {
    await load(w, h);
    const rows = await measure();
    const by = Object.fromEntries(rows.map(r => [r.id, r]));
    assert.equal(rows.length, 3, 'three fixture cards measured');

    const good = by['fx124-good'];
    assert.match(good.text, /能見度|Visibility/, 'the group carries the visibility label (or the documented 393 px degrade)');
    assert.match(good.text, /28 km/, 'the real 28 km reading survives — never a ≥24 km cap it did not come from');
    assert.match(good.text, /空氣良|Good air/, 'the air word rides the same reading');

    const look = by['fx124-look'];
    const fall = by['fx124-fall'];

    // THE measurement the owner asked for: one line, no clipped number.
    for (const r of [good, look, fall]) {
      assert.equal(r.groupRects, 1, `${r.id}: the group renders as ONE client rect (never two lines)`);
      assert.equal(r.groupOverflow, 0, `${r.id}: the group's content fits its box (scrollWidth == clientWidth)`);
      assert.ok(r.groupH <= 20, `${r.id}: group height is one text line (${r.groupH}px)`);
      assert.equal(r.nowOverflow, 0, `${r.id}: the now chip never clips its content`);
      assert.ok(r.chipsH <= 24, `${r.id}: the chip row stays a single 22 px line (${r.chipsH}px)`);
      assert.ok(r.groupW <= r.cardW, `${r.id}: the group fits inside the card (${r.groupW} <= ${r.cardW})`);
    }
    if (w === 393) {
      assert.equal(look.lblShown, false, 'documented degrade: the ✦ group drops the word 能見度 first at 393 px');
      assert.match(look.text, /28 km · ✦ 大氣極澄澈/, 'the degraded group keeps the real number + the badge');
      assert.equal(good.lblShown, true, 'a non-badge group keeps its 能見度 label at 393 px');
    } else {
      // the 410 px 3-column card is as tight as the phone: the badge group drops
      // the word 能見度 here too (measured 49 px row vs 22 px single line)
      assert.equal(look.lblShown, false, 'at 1440 the badge group also drops the redundant 能見度 label');
      assert.match(look.text, /28 km · ✦ 大氣極澄澈/);
    }

    // the badge: class-A card YES, waterfall at the SAME class NO
    assert.equal(look.badge, '✦ 大氣極澄澈', 'a mountain_view card at EXTREME_CLEAR shows the badge');
    assert.equal(fall.badge, '', 'a waterfall card at the SAME class shows NO badge');
    assert.ok(fall.text.includes('極澄澈'), 'the waterfall card still shows the plain four-level wording');
    assert.ok(!fall.text.includes('✦'), 'no ✦ anywhere on the near-field card');
    assert.equal(good.badge, '', 'GOOD is not the badge level');
    assert.equal(pageErrors.length, 0, `no page exceptions (${pageErrors.join(' | ')})`);
  });
}

browserTest('CL-UI-124 B (dialog): the detail dialog expands the group into PM2.5 / AOD, and dashes + 資料不足 when missing', {timeout: 240000}, async () => {
  await load(1440, 900);
  // Open the dialog through a fixture card's OWN opener (`card.__clui45Open`,
  // the CL-UI-45 seam the product itself uses to open the pressed place after a
  // repaint). Hit-testing is not what this case asserts; the real CDP click path
  // is covered by the CL-UI-47 suite, and going through it here made the case
  // race the list-render transition lock.
  await openDialogCard();
  const deadline = Date.now() + 40000;
  let rows = 0;
  while (Date.now() < deadline) {
    await sleep(400);
    rows = await evaljs(`document.querySelectorAll('#timeline-groups tr[data-v2t]').length`).catch(() => 0);
    if (rows > 5) break;
  }
  assert.ok(rows > 5, `the dialog rendered its hourly rows (${rows})`);

  const expand = (hh) => evaljs(`(() => {
    const row = [...document.querySelectorAll('#timeline-groups tr[data-v2t]')]
      .find(r => (r.querySelector('td.hr') || {}).textContent && r.querySelector('td.hr').textContent.trim().startsWith(${JSON.stringify(hh)}));
    if (!row) return {err: 'no ' + ${JSON.stringify(hh)} + ' row'};
    row.querySelector('.clui87-more').click();
    const det = document.querySelector('#timeline-groups tr.detail[data-h="' + row.getAttribute('data-v2t') + '"]');
    if (!det) return {err: 'no detail row'};
    return {text: det.innerText.replace(/\\s+/g, ' ').trim(),
      group: (det.querySelector('.clui124-aq-kv') || {}).innerText || '',
      nums: [...det.querySelectorAll('.clui124-aq-num')].map(n => n.innerText.replace(/\\s+/g, ' ').trim()),
      missing: (det.querySelector('.clui124-aq-missing') || {}).innerText || ''};
  })()`);

  const ten = await expand('10:00');
  assert.ok(!ten.err, `10:00 row (${ten.err})`);
  // CL-UI-87 (4) pins the kv row to RAW values with the shipped th_vis cell, so
  // the dialog does not repeat the card's sentence: the row carries the raw
  // visibility, then the four-level word, then the two numbers.
  assert.match(ten.text, /能見度 20 km/, 'the shipped raw visibility cell survives');
  assert.match(ten.group, /空氣良/, 'the four-level wording sits beside it');
  assert.deepEqual(ten.nums, ['PM2.5 12 µg/m³', 'AOD 0.11'], 'the numbers sit behind the group');
  assert.equal(ten.missing, '', 'complete numbers carry no 資料不足 note');

  const eleven = await expand('11:00');
  assert.match(eleven.group, /空氣略霾/, 'the four-level wording follows the hour');
  assert.deepEqual(eleven.nums, ['PM2.5 —', 'AOD —'], 'missing numbers are honest dashes, never 0');
  assert.match(eleven.missing, /空氣資料不足/, 'the honest 資料不足 wording');

  const nine = await expand('09:00');
  assert.equal(nine.group, '', 'an hour without a class falls back to the shipped visibility cell');
  assert.equal(nine.missing, '', 'and claims nothing about air quality');
  assert.equal(pageErrors.length, 0, `no page exceptions (${pageErrors.join(' | ')})`);
});

browserTest('CL-UI-124 B (old bundle): no air_quality_class → today\'s UI exactly, no badge, no error', {timeout: 240000}, async () => {
  for (const [w, h] of [[1440, 900], [393, 852]]) {
    await load(w, h, {aq: false});
    {
      const rows = await measure();
      for (const r of rows) {
        assert.equal(r.groupRects, 0, `${w}: ${r.id} has no grouped reading (older bundle)`);
        assert.equal(r.badge, '', `${w}: ${r.id} shows no badge`);
        assert.match(r.text, /28 km/, `${w}: ${r.id} keeps today's visibility chip with its real number`);
        assert.ok(!r.text.includes('✦'), `${w}: no ✦ on the fallback row`);
        assert.equal(r.chipsH, 22, `${w}: ${r.id} row height unchanged`);
      }
      assert.equal(pageErrors.length, 0, `${w}: no page exceptions (${pageErrors.join(' | ')})`);
    }
  }
});

// The publish step withdraws `apps/web-v2/now-latest.json` whenever the weather
// shards are stale (NOW_SIDECAR_STALE_SHARDS) — a real product state, worth
// pinning, and it must never be the case that blocks the pipeline on the
// artifact's presence. Withdrawn ⇒ the page says so, invents no air reading on
// the shipped cards, and the dialog still shows the air numbers (they come from
// the hourly SHARD, not the sidecar).
browserTest('CL-UI-124 C (sidecar withdrawn): the degraded page invents no air reading, and the dialog still reads the shard', {timeout: 240000}, async () => {
  await load(1440, 900, {sidecar: 'missing'});
  const state = await evaljs(`window.__clui117 && window.__clui117.state()`);
  assert.equal(state, 'unusable', 'a withdrawn sidecar is reported as unusable, never as an empty-but-ready artifact');
  assert.equal(await evaljs(`!!document.querySelector('.day-picker-trigger')`), true, 'the page keeps its day chip (the documented fallback surface)');
  // the SHIPPED cards get no air reading (the artifact that carried it is gone,
  // and this harness serves no shard for them) …
  assert.equal(await evaljs(`document.querySelectorAll('#spots-container .clui124-aq').length`), 0, 'no air reading is invented on the shipped cards while the artifact is absent');
  // …while the documented shard fallback still paints the SAME grouped reading:
  // the fixture rows are what a serving shard would hand the card.
  for (const r of await measure()) {
    assert.equal(r.groupRects, 1, `${r.id}: the shard path still renders the group as one line`);
    assert.ok(r.text.includes('28 km'), `${r.id}: visibility rides inside the group (${r.text})`);
    assert.ok(/空氣|澄澈|✦/.test(r.text), `${r.id}: the air word/badge survives the withdrawn artifact (${r.text})`);
  }
  assert.equal(pageErrors.length, 0, `no page exceptions (${pageErrors.join(' | ')})`);

  // …and the dialog is unaffected: its PM2.5 / AOD come from the hourly shard.
  await evaljs(`(() => { if (window.__clui124Cleanup) window.__clui124Cleanup(); return true; })()`);
  await openDialogCard();
  const deadline = Date.now() + 40000;
  let rows = 0;
  while (Date.now() < deadline) {
    await sleep(400);
    rows = await evaljs(`document.querySelectorAll('#timeline-groups tr[data-v2t]').length`).catch(() => 0);
    if (rows > 5) break;
  }
  assert.ok(rows > 5, `the degraded page still renders the dialog rows (${rows})`);
  const ten = await evaljs(`(() => {
    const row = [...document.querySelectorAll('#timeline-groups tr[data-v2t]')]
      .find(r => (r.querySelector('td.hr') || {}).textContent && r.querySelector('td.hr').textContent.trim().startsWith('10:00'));
    if (!row) return {err: 'no 10:00 row'};
    row.querySelector('.clui87-more').click();
    const det = document.querySelector('#timeline-groups tr.detail[data-h="' + row.getAttribute('data-v2t') + '"]');
    if (!det) return {err: 'no detail row'};
    return {group: (det.querySelector('.clui124-aq-kv') || {}).innerText || '',
      nums: [...det.querySelectorAll('.clui124-aq-num')].map(n => n.innerText.replace(/\s+/g, ' ').trim())};
  })()`);
  assert.ok(!ten.err, `10:00 row (${ten.err})`);
  assert.match(ten.group, /空氣良/, 'the dialog reads the air class from the shard, not the sidecar');
  assert.deepEqual(ten.nums, ['PM2.5 12 µg/m³', 'AOD 0.11']);
});

// The browser + static server must be torn down, or the test process never
// exits (every case has already asserted by then). `test.after` is the tail
// hook — never a root `test.before` (CL-UI-90: that poisons the shared suite).
test.after(async () => {
  try { if (ws) ws.close(); } catch {}
  try { if (chrome) chrome.kill(); } catch {}
  try { if (server) server.close(); } catch {}
});
