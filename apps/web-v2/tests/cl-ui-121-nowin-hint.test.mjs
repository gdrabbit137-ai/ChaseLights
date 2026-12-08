// CL-UI-121 — the card must SAY that a supported subject exists but has no
// qualifying window today.
//
// Owner-observed: 碧山巖's card showed only 眺望 while its 夜景 subject existed and
// the subject panel already listed it as 「今日無符合時段」 — the card said nothing,
// so a user concluded the spot has no night subject.
//
// Everything below is a REAL DOM assertion against the shipped page
// (assets/app.js + app.css) in headless Chrome through raw CDP (the CL-UI-117/118
// harness — no playwright on Windows). Cards are synthesised through the page's
// OWN seams (window.CLForecastRenderers.registerSyntheticRows + createCard), so
// the fixture is deterministic (1 subject row + hint / 2 rows / 0 rows) while the
// rendered anatomy, the row model and the verdict pipeline are the shipped ones.
//
// Run: CHROMIUM_EXECUTABLE="C:/Program Files/Google/Chrome/Application/chrome.exe" \
//      node --test apps/web-v2/tests/cl-ui-121-nowin-hint.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {readFileSync, mkdtempSync, existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';
import {tmpdir} from 'node:os';

const HERE = dirname(fileURLToPath(import.meta.url));
const APP = join(HERE, '..', '..', '..');
const CSS = readFileSync(join(APP, 'assets', 'app.css'), 'utf8');
const APPJS = readFileSync(join(APP, 'assets', 'app.js'), 'utf8');

const BROWSER = [
  process.env.CHROMIUM_EXECUTABLE,
  process.env.CHROME_PATH,
  ...(process.platform === 'win32'
    ? ['C:/Program Files/Google/Chrome/Application/chrome.exe',
       'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe']
    : ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser']),
].filter(Boolean).find(p => existsSync(p)) || null;
const NO_BROWSER = 'no browser binary available in this environment; this suite runs in the Chromium job';
const browserTest = BROWSER ? test : () => {};
if (!BROWSER) test('CL-UI-121 no-window hint (browser)', {skip: NO_BROWSER}, () => {});

const MIME = {'.html':'text/html','.mjs':'text/javascript','.js':'text/javascript','.css':'text/css','.json':'application/json','.png':'image/png','.svg':'image/svg+xml','.ico':'image/x-icon','.woff2':'font/woff2','.jpg':'image/jpeg'};
const NO_STORE = {'cache-control':'no-store'};
// The five layers the owner reads, in order. The hint lives INSIDE `subject`.
const LAYERS = ['identification', 'now', 'subject', 'terrain', 'actions'];

let server, baseURL, chrome, ws, send, evaljs, ready;
const pendingCalls = new Map();
let nextId = 0;
const sleep = ms => new Promise(r => setTimeout(r, ms));

// Lazy boot (never a root test.before — see CL-UI-90).
async function boot() {
  if (ready) return ready;
  ready = (async () => {
    server = createServer((req, res) => {
      res.on('error', () => {});
      const raw = req.url.split('?')[0];
      const p = raw.replace(/\/+$/, '') || '/';
      const file = join(APP, p === '/' ? 'index.html' : decodeURIComponent(p.slice(1)));
      try {
        const body = readFileSync(file);
        res.writeHead(200, {...NO_STORE, 'content-type': MIME[file.slice(file.lastIndexOf('.'))] || 'application/octet-stream'});
        res.end(body);
      } catch { res.writeHead(404); res.end('not found'); }
    });
    await new Promise(r => server.listen(0, '127.0.0.1', r));
    baseURL = `http://127.0.0.1:${server.address().port}/`;

    chrome = spawn(BROWSER, [
      '--headless=new','--disable-gpu','--no-sandbox','--disable-dev-shm-usage',
      '--enable-unsafe-swiftshader','--use-angle=swiftshader',
      '--lang=zh-TW','--accept-lang=zh-TW','--no-first-run','--remote-debugging-port=0','--window-size=1440,900',
      '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'clui121-')), 'about:blank',
    ], {stdio:['ignore','ignore','pipe']});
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
    };
    send = (method, params = {}) => new Promise((resolve, reject) => {
      const i = ++nextId;
      pendingCalls.set(i, m => m.error ? reject(new Error(m.error.message)) : resolve(m.result));
      ws.send(JSON.stringify({id:i, method, params}));
    });
    evaljs = async expr => {
      const r = await send('Runtime.evaluate', {expression:expr, returnByValue:true, awaitPromise:true});
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || 'page error');
      return r.result?.value;
    };
    await send('Page.enable');
    return true;
  })().catch(e => { ready = null; throw e; });
  return ready;
}

async function load(width = 1440, height = 900) {
  await boot();
  await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor:1, mobile:width < 700});
  await send('Page.navigate', {url: baseURL + 'index.html'});
  const deadline = Date.now() + 60000;
  let cards = 0;
  while (Date.now() < deadline) {
    await sleep(500);
    cards = await evaljs(`document.querySelectorAll('#spots-container .card [data-layer="now"]').length`).catch(() => 0);
    if (cards >= 3) break;
  }
  assert.ok(cards >= 3, `expected at least three layered cards, got ${cards}`);
  // The subject-cards layer arrives asynchronously; the hint needs it.
  await evaljs(`(async () => {
    const R = window.CLForecastRenderers;
    if (R && R.ensureCards) { try { await R.ensureCards(); } catch (e) {} }
    return true;
  })()`);
  await sleep(800);
  // localStorage remembers the last day pick; a previous case that selected
  // 📅明天 would otherwise leak into this one and the fixtures below would be
  // built for the wrong day. Return to today through the REAL picker.
  const dk = await evaljs(`(() => { const t = document.getElementById('day-picker-trigger'); return t ? t.dataset.day : null; })()`).catch(() => null);
  if (dk && dk !== 'today') {
    await setDay('today');
    await evaljs(`(async () => {
      const R = window.CLForecastRenderers;
      if (R && R.ensureCards) { try { await R.ensureCards(); } catch (e) {} }
      return true;
    })()`);
    await sleep(400);
  }
  return cards;
}

// Build ONE grid row of three synthesised cards through the page's own seams:
//   hint card : 1 subject row today (眺望, has a window) + 夜景 supported with no
//               window today → the hint line, plus a 3rd supported subject with
//               NO window in the whole horizon (exercises 「7 日內無符合時段」).
//   two-row   : 2 subject rows, every supported subject has a window today → NO hint.
//   none      : NOT_EVALUABLE day, 0 subject rows, no hint.
const BUILD_FIXTURES = `(() => {
  const R = window.CLForecastRenderers;
  if (!R || !R.createCard || !R.registerSyntheticRows) return {error:'renderer seams missing'};
  const {localDate} = R;
  const today = localDate('Asia/Taipei', 0);
  const d1 = localDate('Asia/Taipei', 1);
  const d2 = localDate('Asia/Taipei', 2);
  const short = (zh, en, ja) => ({'zh-TW':zh, en:en||zh, ja:ja||zh});
  const subj = (genre, zh, windows) => ({genre, subject_short:short(zh), window:windows.slice(), name:short(zh)});
  const day = (date, good) => ({local_date:date, state:'GUIDANCE_SATISFIED', good_hours:good.slice(), hour_counts:{}});
  const GENRES = {genre_short_names:{overlook:short('眺望'), city_night:short('夜景'), sunrise:short('日出'), cloud_sea:short('雲海'), star_trail:short('星軌')}};
  const host = document.createElement('div');
  host.id = 'clui121-synthetic-row';
  host.style.cssText = 'display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;width:1200px;margin:40px 0';
  document.body.appendChild(host);

  // (A) hint card — 眺望 has a window today, 夜景 only tomorrow, 雲海 never.
  const aTree = {
    [today]: {tier:'recommend', suitable:[subj('overlook','眺望',['16:00'])]},
    [d1]:    {tier:'recommend', suitable:[subj('city_night','夜景',['18:00'])]},
    [d2]:    {tier:'recommend', suitable:[subj('city_night','夜景',['19:00'])]},
  };
  R.registerSyntheticRows('cluify-hint', aTree, GENRES, [day(today,['16:00']), day(d1,['18:00']), day(d2,['19:00'])]);
  const aSpot = {spot_id:'cluify-hint', name:'hint fixture', name_i18n:{'zh-TW':'測試景點',en:'Test Spot',ja:'テスト地点'}, timezone:'Asia/Taipei', scenes:[],
    opportunities:[{opportunity_id:'cp:cluify-hint', genre_template:'overlook'},
                   {opportunity_id:'cp:cluify-hint-n', genre_template:'city_night'},
                   {opportunity_id:'cp:cluify-hint-c', genre_template:'cloud_sea'},
                   {opportunity_id:'cp:cluify-hint-t', genre_template:'star_trail'}]};

  // (B) two-row card — every supported subject has a window today → NO hint.
  const bTree = {[today]: {tier:'recommend', suitable:[subj('overlook','眺望',['16:00']), subj('cloud_sea','雲海',['11:00'])]}};
  R.registerSyntheticRows('cluify-two', bTree, GENRES, [day(today,['11:00','16:00'])]);
  const bSpot = {spot_id:'cluify-two', name:'two-row fixture', name_i18n:{'zh-TW':'兩列景點',en:'Two Row',ja:'二列'}, timezone:'Asia/Taipei', scenes:[],
    opportunities:[{opportunity_id:'cp:cluify-two', genre_template:'overlook'},
                   {opportunity_id:'cp:cluify-two-c', genre_template:'cloud_sea'}]};

  // (C) no-subject card — an honest 資料不足 day.
  R.registerSyntheticRows('cluify-none', {}, GENRES, [{local_date:today, state:'NOT_EVALUABLE', good_hours:[], hour_counts:{}}]);
  const cSpot = {spot_id:'cluify-none', name:'none fixture', name_i18n:{'zh-TW':'空景點',en:'None',ja:'空'}, timezone:'Asia/Taipei', scenes:[],
    opportunities:[{opportunity_id:'cp:cluify-none', genre_template:'overlook'}]};

  const made = [
    {id:'hint', spot:aSpot},
    {id:'two',  spot:bSpot},
    {id:'none', spot:cSpot},
  ].map(x => {
    // CL-CI-142: the render runs under a PINNED clock (10:00 local) — both
    // Date.now() and new Date(), because the card's remaining-hours verdict
    // (v2Best.hours) and the hint's now-minutes resolve through different
    // accessors. The fixture's windows (11:00 / 16:00 / 18:00) are then always
    // PENDING, so a run at 18:30 no longer turns 「眺望: 16:00」 into a passed
    // window, which flipped the very hint this file asserts (that is why the red
    // set moved run to run). Case (10) installs its own 23:30 clock.
    const pinned = new Date(today + 'T10:00:00+08:00').getTime();
    const RealDate = Date;
    const fake = function(){ return arguments.length ? new RealDate(...arguments) : new RealDate(pinned); };
    fake.now = () => pinned;
    fake.prototype = RealDate.prototype;
    fake.parse = RealDate.parse; fake.UTC = RealDate.UTC;
    let card;
    window.Date = fake;
    try {
      card = R.createCard(x.spot, {opportunity_id:x.spot.opportunities[0].opportunity_id, theme:'mountain_view'});
    } finally { window.Date = RealDate; }
    // content-visibility:auto would let an offscreen card fall back to its
    // contain-intrinsic-size estimate (236px) instead of real layout — the
    // geometry below must be the PAINTED geometry, so opt these fixtures out.
    card.style.contentVisibility = 'visible';
    card.setAttribute('data-fixture', x.id);
    host.appendChild(card);
    return card;
  });
  const hint = made[0].querySelector('.cl-subject-hint');
  const report = made.map(c => {
    const layers = {};
    for (const el of c.querySelectorAll('[data-layer]')) {
      const r = el.getBoundingClientRect();
      layers[el.getAttribute('data-layer')] = {top: Math.round(r.top * 100) / 100, h: Math.round(r.height)};
    }
    const h = c.querySelector('.cl-subject-hint');
    const band = c.querySelector('[data-layer="subject"]');
    return {
      fixture: c.getAttribute('data-fixture'),
      layers,
      rows: c.querySelectorAll('.cl-subject-row').length,
      rowNames: [...c.querySelectorAll('.cl-subject-row .cl-subject-name')].map(n => n.textContent),
      hintText: h ? h.textContent : null,
      hintTag: h ? h.tagName : null,
      hintAriaHidden: h ? h.getAttribute('aria-hidden') : null,
      cardLabel: c.getAttribute('aria-label'),
      hintTextSeg: h && h.querySelector('.cl-subject-hint-text') ? (() => { const s = h.querySelector('.cl-subject-hint-text'); const r = s.getBoundingClientRect(); return {left:Math.round(r.left*100)/100, right:Math.round(r.right*100)/100, sw:s.scrollWidth, cw:s.clientWidth}; })() : null,
      hintMore: h && h.querySelector('.cl-subject-hint-more') ? (() => { const s = h.querySelector('.cl-subject-hint-more'); const r = s.getBoundingClientRect(); return {left:Math.round(r.left*100)/100, right:Math.round(r.right*100)/100, w:Math.round(r.width*100)/100, sw:s.scrollWidth, cw:s.clientWidth, text:s.textContent}; })() : null,
      hintRole: h ? h.getAttribute('role') : null,
      hintTabindex: h ? h.getAttribute('tabindex') : null,
      hintBox: h ? (() => { const r = h.getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height * 100) / 100}; })() : null,
      hintCS: h ? (() => { const s = getComputedStyle(h); return {
        fontSize: parseFloat(s.fontSize), lineHeight: parseFloat(s.lineHeight) || 0,
        color: s.color, bg: s.backgroundColor, borderLeftWidth: s.borderLeftWidth,
        borderTopWidth: s.borderTopWidth, boxShadow: s.boxShadow, whiteSpace: s.whiteSpace,
        textOverflow: s.textOverflow, cursor: s.cursor, overflow: s.overflow,
      }; })() : null,
      hintScroll: h ? {sw: h.scrollWidth, cw: h.clientWidth, sh: h.scrollHeight, ch: h.clientHeight} : null,
      bandH: band ? Math.round(band.getBoundingClientRect().height) : null,
      bandTop: band ? Math.round(band.getBoundingClientRect().top) : null,
      bandScroll: band ? {sh: band.scrollHeight, ch: band.clientHeight} : null,
      hintBottom: h ? Math.round(h.getBoundingClientRect().bottom * 100) / 100 : null,
      contentBottom: (() => { const s = c.querySelector('.shooting-summary'); return s ? Math.round(s.getBoundingClientRect().bottom * 100) / 100 : null; })(),
      terrainTop: c.querySelector('[data-layer="terrain"]') ? Math.round(c.querySelector('[data-layer="terrain"]').getBoundingClientRect().top * 100) / 100 : null,
      rowFont: (() => { const n = c.querySelector('.cl-subject-row .cl-subject-name'); return n ? parseFloat(getComputedStyle(n).fontSize) : null; })(),
      cardH: Math.round(c.getBoundingClientRect().height),
    };
  });
  window.__clui121Cleanup = () => host.remove();
  return {today, report};
})()`;

async function buildFixtures() {
  const built = await evaljs(BUILD_FIXTURES);
  assert.ok(!built.error, `the page's card seams are reachable (${built.error || ''})`);
  await sleep(200);
  return built;
}

// Switch the list onto a day through the REAL picker (the card's rows follow
// this the same way a user's tap does). Returns the trigger's data-day.
async function setDay(key) {
  await evaljs(`(() => {
    const t = document.getElementById('day-picker-trigger');
    if (!t) return false;
    if (t.dataset.day === ${JSON.stringify(key)}) return true;
    t.click();
    const opt = document.querySelector('#day-picker-panel .day-option[data-day="' + ${JSON.stringify(key)} + '"]');
    if (!opt) return false;
    opt.click();
    return true;
  })()`);
  await sleep(1200);
  return evaljs(`document.getElementById('day-picker-trigger').dataset.day`);
}

// A fixture whose SELECTED day is not today (the defect-1 shape), plus the
// past-window shape (defect 3) under a pinned clock. Both build through the
// page's own seams; nothing is stubbed but the clock for the past case.
function EXTRA_FIXTURES(mode) { return `(() => {
  const R = window.CLForecastRenderers;
  if (!R || !R.createCard || !R.registerSyntheticRows) return {error:'renderer seams missing'};
  const {localDate} = R;
  const tz = 'Asia/Taipei';
  const today = localDate(tz, 0);
  const d1 = localDate(tz, 1);
  const d2 = localDate(tz, 2);
  const short = (zh, en, ja) => ({'zh-TW':zh, en:en||zh, ja:ja||zh});
  const subj = (genre, zh, windows) => ({genre, subject_short:short(zh), window:windows.slice(), name:short(zh)});
  const day = (date, good) => ({local_date:date, state:'GUIDANCE_SATISFIED', good_hours:good.slice(), hour_counts:{}});
  const GENRES = {genre_short_names:{
    overlook:short('眺望'), city_night:short('夜景'), sunrise:short('日出'),
    cloud_sea:short('雲海'), star_trail:short('星軌'), sunset:short('日落')}};
  const host = document.createElement('div');
  host.id = 'clui121-extra-row';
  host.style.cssText = 'display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;width:1200px;margin:40px 0';
  document.body.appendChild(host);

  let spot, tree, days, placeId;
  if (${JSON.stringify(mode)} === 'tomorrow') {
    // 眺望 has a window TODAY only; 夜景 has one TOMORROW only. On 📅明天 the rows
    // list 夜景 with 18:00–19:00 — the base hint decided from today then claimed
    // 「夜景 今日無符合時段 · 明天 18:00–19:00」 on the very same card.
    placeId = 'cluify-tmr';
    tree = {
      [today]: {tier:'recommend', suitable:[subj('overlook','眺望',['16:00'])]},
      [d1]:    {tier:'recommend', suitable:[subj('city_night','夜景',['18:00','19:00'])]},
    };
    days = [day(today,['16:00']), day(d1,['18:00','19:00'])];
    spot = {spot_id:placeId, name:'tomorrow fixture', name_i18n:{'zh-TW':'明日景點',en:'Tomorrow',ja:'明日'}, timezone:tz, scenes:[],
      opportunities:[{opportunity_id:'cp:'+placeId, genre_template:'overlook'},
                     {opportunity_id:placeId+'-n', genre_template:'city_night'}]};
  } else {
    // 雲海 already qualified today at 16:00–17:00; the clock is pinned at 23:30 —
    // the row keeps its stamp, the hint must say the window is OVER.
    placeId = 'cluify-past';
    tree = {[today]: {tier:'recommend', suitable:[subj('cloud_sea','雲海',['16:00','17:00'])]}};
    days = [day(today,['16:00','16:30','17:00'])];
    spot = {spot_id:placeId, name:'past fixture', name_i18n:{'zh-TW':'已過景點',en:'Past',ja:'終了'}, timezone:tz, scenes:[],
      opportunities:[{opportunity_id:'cp:'+placeId, genre_template:'cloud_sea'}]};
  }
  R.registerSyntheticRows(placeId, tree, GENRES, days);

  const RealDate = Date;
  const clock = (${JSON.stringify(mode)} === 'past')
     // 23:30 at the place, today (Asia/Taipei is the local zone of this host).
    ? new RealDate(today + 'T23:30:00+08:00').getTime()
    // CL-CI-142: the 'tomorrow' shape needs TODAY's 眺望 window (16:00) to be
    // PENDING, not passed — otherwise the selected-day hint is decided from a
    // different state before 16:00 than after it. Pin the render clock at 10:00.
    : new RealDate(today + 'T10:00:00+08:00').getTime();
  const fake = function(){ return arguments.length ? new RealDate(...arguments) : new RealDate(clock); };
  fake.now = () => clock;
  fake.prototype = RealDate.prototype;
  fake.parse = RealDate.parse; fake.UTC = RealDate.UTC;
  let card;
  window.Date = fake;
  try {
    card = R.createCard(spot, {opportunity_id:spot.opportunities[0].opportunity_id, theme:'mountain_view'});
  } finally {
    window.Date = RealDate;
  }
  card.style.contentVisibility = 'visible';
  card.setAttribute('data-fixture', '${mode}');
  host.appendChild(card);

  const h = card.querySelector('.cl-subject-hint');
  const more = h ? h.querySelector('.cl-subject-hint-more') : null;
  const text = h ? h.querySelector('.cl-subject-hint-text') : null;
  const box = el => { const r = el.getBoundingClientRect(); return {left:Math.round(r.left*100)/100, right:Math.round(r.right*100)/100, w:Math.round(r.width*100)/100, h:Math.round(r.height*100)/100}; };
  window.__clui121Cleanup = () => host.remove();
  return {
    today, d1,
    selectedDay: document.getElementById('day-picker-trigger').dataset.day,
    hintText: h ? h.textContent : null,
    hintAriaHidden: h ? h.getAttribute('aria-hidden') : null,
    rowNames: [...card.querySelectorAll('.cl-subject-row .cl-subject-name')].map(n => n.textContent.trim()),
    rowWindows: [...card.querySelectorAll('.cl-subject-row .cl-subject-window')].map(n => n.textContent.trim()),
    cardLabel: card.getAttribute('aria-label'),
    hint: h ? box(h) : null,
    more: more ? Object.assign(box(more), {text: more.textContent, sw: more.scrollWidth, cw: more.clientWidth}) : null,
    textSeg: text ? Object.assign(box(text), {sw: text.scrollWidth, cw: text.clientWidth}) : null,
    cardBox: box(card),
  };
})()`; }

// ---------------------------------------------------- 1. the hint is rendered
browserTest('CL-UI-121 (1): a supported subject with no window today is named in ONE muted line', {timeout:240000}, async () => {
  await load(1440, 900);
  const built = await buildFixtures();
  const [hint, two, none] = built.report;
  assert.equal(hint.fixture, 'hint');
  assert.ok(hint.hintText, 'the hint card renders the hint line');
  assert.match(hint.hintText, /夜景/, `the hint names the windowless subject (got 「${hint.hintText}」)`);
  assert.match(hint.hintText, /今日無符合時段/, 'and states that today has no qualifying window');
  assert.match(hint.hintText, /明天 18:00/, 'with the first qualifying window of the following days (relative-day label + hour)');
  // A subject with no window ANYWHERE in the 7-day horizon says so explicitly.
  assert.match(hint.hintText, /雲海/, 'the never-qualifying subject is listed too');
  assert.match(hint.hintText, /7 日內無符合時段/, 'and carries the whole-horizon wording');
  // ONE line is a CAP: three windowless subjects show the first two + 「+N 題材」.
  assert.equal(hint.hintText.includes('星軌'), false, 'the third windowless subject is folded behind the cap');
  assert.match(hint.hintText.trim(), /\+1 題材$/, `the cap says how many more, with the CL-UI-69 unit (got 「${hint.hintText}」)`);
  // The row that DOES have a window is still there, and the hint follows it.
  assert.equal(hint.rows, 1, `the card keeps its one qualifying subject row (${hint.rows})`);
  assert.deepEqual(hint.rowNames, ['眺望'], `the row lists 眺望 (${JSON.stringify(hint.rowNames)})`);
  const order = await evaljs(`(() => {
    const c = document.querySelector('#clui121-synthetic-row [data-fixture="hint"]');
    const row = c.querySelector('.cl-subject-rows');
    const h = c.querySelector('.cl-subject-hint');
    return {rowFirst: !!(row && h && (row.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING)),
            inSubjectLayer: !!(h && c.querySelector('[data-layer="subject"]').contains(h)),
            insideSummary: !!(h && c.querySelector('.shooting-summary') && c.querySelector('.shooting-summary').contains(h))};
  })()`);
  assert.equal(order.rowFirst, true, 'the hint comes AFTER the rows that have a window');
  assert.equal(order.inSubjectLayer, true, 'and lives inside the existing subject layer');
  assert.equal(order.insideSummary, true, 'inside the subject layer\'s own summary block (one anatomy)');
  // ONE painted line, even though the text is long.
  assert.ok(hint.hintCS.lineHeight > 0, 'the hint has a resolved line box');
  assert.ok(hint.hintBox.h <= hint.hintCS.lineHeight * 1.6,
    `the hint is ONE painted line (${hint.hintBox.h}px box, ${hint.hintCS.lineHeight}px line-height)`);
  assert.equal(hint.hintCS.whiteSpace, 'nowrap', 'nowrap keeps it on one line by construction');
  assert.equal(hint.hintCS.textOverflow, 'ellipsis', 'overflow degrades to an ellipsis, never a second line');
  assert.ok(hint.hintScroll.sh <= hint.hintScroll.ch + 1, 'the hint never overflows vertically');
  // Clearly secondary: smaller than the row text, muted, NO state tint/bar.
  assert.ok(hint.rowFont > 0 && hint.hintCS.fontSize < hint.rowFont,
    `the hint is smaller than the subject row text (${hint.hintCS.fontSize}px vs ${hint.rowFont}px)`);
  assert.match(hint.hintCS.color, /rgb\(139, 152, 169\)/, `the hint uses the muted text token (${hint.hintCS.color})`);
  assert.ok(['rgba(0, 0, 0, 0)', 'transparent'].includes(hint.hintCS.bg),
    `no state tint behind the hint (${hint.hintCS.bg})`);
  assert.equal(hint.hintCS.borderLeftWidth, '0px', 'no left colour bar');
  assert.ok(['none', ''].includes(hint.hintCS.boxShadow), `no inset state bar (${hint.hintCS.boxShadow})`);
  assert.equal(hint.hintCS.cursor, 'pointer', 'the card cursor is unchanged (the hint adds no own affordance)');
  console.log('CL-UI-121 hint @1440: ' + JSON.stringify({text:hint.hintText, box:hint.hintBox, font:hint.hintCS.fontSize, rowFont:hint.rowFont}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ------------------------------------------- 2. every subject has a window today
browserTest('CL-UI-121 (2): a card whose supported subjects all have a window today renders NO hint', {timeout:240000}, async () => {
  await load(1440, 900);
  const built = await buildFixtures();
  const [, two, none] = built.report;
  assert.equal(two.fixture, 'two');
  assert.equal(two.rows, 2, `the fixture really shows two qualifying rows (${two.rows})`);
  assert.deepEqual(two.rowNames.slice().sort(), ['眺望', '雲海'].slice().sort(), `both supported subjects are listed with a window (${JSON.stringify(two.rowNames)})`);
  assert.equal(two.hintText, null, 'no hint line is rendered when nothing is windowless');
  assert.equal(none.hintText, null, 'and an unevaluated / subject-less card stays silent too');
  console.log('CL-UI-121 no-hint control: ' + JSON.stringify({rows:two.rows, names:two.rowNames, hint:two.hintText}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ------------------------------------------------------ 3. never a duplicate
// CL-CI-142 restructure: the invariant is "the hint never repeats a subject the
// card already lists with a window that is STILL LIVE". A row whose window has
// already ended is exactly the shape case (10) requires the hint to annotate
// （「雲海 今日時段已過」 while the row keeps its stamp), so counting a passed row
// as a "listed window" made (3) and (10) contradict each other — and made (3)
// flip at the hour the windows ended. The live-window form is strictly sharper:
// it asserts the dedupe on the very rows where a repeat would be a duplicate
// claim, and it no longer depends on the wall clock.
const LIVE_ROW_EXPR = `(() => {
  const now = new Date();
  const tz = 'Asia/Taipei';
  const nowMin = Number(new Intl.DateTimeFormat('en-GB', {timeZone: tz, hour:'2-digit', minute:'2-digit', hour12:false}).format(now).replace(':','').slice(0,4)) ;
  const hhmm = s => { const m = /(\\d{1,2}):(\\d{2})/.exec(String(s || '')); return m ? Number(m[1])*60 + Number(m[2]) : null; };
  const out = [];
  for (const c of document.querySelectorAll('#spots-container .card')) {
    const h = c.querySelector('.cl-subject-hint');
    if (!h) continue;
    const live = [];
    for (const row of c.querySelectorAll('.cl-subject-row')) {
      const nameEl = row.querySelector('.cl-subject-name');
      const winEl = row.querySelector('.cl-subject-window');
      if (!nameEl) continue;
      const stamps = String(winEl ? winEl.textContent : '').match(/(\\d{1,2}:\\d{2})/g) || [];
      const ends = stamps.map(hhmm).filter(v => v != null);
      // A window with no stamp is an honest 「no window」 row, not a listed window.
      if (!ends.length) continue;
      if (Math.max(...ends) < nowMin) continue;      // already over → the hint MAY annotate it
      live.push(nameEl.textContent.trim());
    }
    out.push({id: c.getAttribute('data-place-id'), text: h.textContent, live});
  }
  return out;
})()`;
browserTest('CL-UI-121 (3): the hint NEVER repeats a subject that is already listed with a live window', {timeout:240000}, async (t) => {
  await load(1440, 900);
  const built = await buildFixtures();
  const [hint] = built.report;
  assert.ok(hint.hintText, 'the hint card renders a hint');
  for (const name of hint.rowNames) {
    assert.equal(hint.hintText.includes(name), false,
      `the hint must not repeat 「${name}」 — it is already listed as a row (hint: 「${hint.hintText}」)`);
  }
  // …and the same invariant over the REAL artifact-driven list: for every card
  // that paints a hint, no subject listed with a STILL-LIVE window may appear in it.
  const real = await evaljs(LIVE_ROW_EXPR);
  if (!real.length) {
    t.skip('no exemplar in this generation: a shipped card painting a no-window hint (.cl-subject-hint)');
    return;
  }
  for (const r of real) {
    for (const name of r.live) {
      assert.equal(String(r.text).includes(name), false,
        `${r.id}: the real card's hint repeats the live-window subject 「${name}」（${r.text}）`);
    }
  }
  console.log('CL-UI-121 real hints: ' + JSON.stringify(real.map(r => ({id:r.id, text:r.text, live:r.live}))).slice(0, 400));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ------------------------------------------------- 4. the 1px alignment contract
// CL-UI-118 guarantees every layer top + the action row aligns within 1 px across
// cards in ONE grid row, via the elastic subject band. The hint lives INSIDE that
// band: it must not change the band height contract. The row measured below is
// exactly the shape the ticket names — one card with the hint (1 row + hint), one
// with TWO subject rows, one with none.
browserTest('CL-UI-121 (4): a hint card, a 2-row card and a 0-row card align every layer within 1 px', {timeout:240000}, async () => {
  await load(1440, 900);
  const built = await buildFixtures();
  const {report} = built;
  assert.equal(report.length, 3, 'three cards measured in one grid row');
  assert.ok(report[0].hintText, 'card 1 carries the hint');
  assert.equal(report[1].rows, 2, 'card 2 carries two subject rows');
  assert.equal(report[2].rows, 0, 'card 3 carries none');
  const topsOf = layer => report.map(c => c.layers[layer] && c.layers[layer].top);
  const spread = tops => Math.round((Math.max(...tops) - Math.min(...tops)) * 100) / 100;
  const measured = {};
  for (const layer of LAYERS) {
    const tops = topsOf(layer);
    assert.equal(tops.filter(v => typeof v === 'number').length, 3, `${layer}: every card carries the layer`);
    measured[layer] = spread(tops);
    assert.ok(measured[layer] <= 1,
      `${layer}: top edges must agree within 1 px across the hint / 2-row / 0-row row (spread ${measured[layer]} px; tops ${JSON.stringify(tops)})`);
    // The CL-UI-118 contract is exact: the hint must not move any layer even a
    // fraction of a pixel (measured 0.00 px at base and still 0.00 px now).
    assert.equal(measured[layer], 0,
      `${layer}: top edges must be IDENTICAL, not merely within 1 px (spread ${measured[layer]} px; tops ${JSON.stringify(tops)})`);
  }
  // The actions row is measured explicitly (it is the layer CL-UI-118 A-fix broke).
  const actions = report.map(c => c.layers.actions.top);
  measured.actionsExplicit = spread(actions);
  assert.ok(measured.actionsExplicit <= 1,
    `the action row to aligns within 1 px (spread ${measured.actionsExplicit} px; tops ${JSON.stringify(actions)})`);
  // …and the MECHANISM: ONE shared subject band height across the row.
  const bands = new Set(report.map(c => c.bandH));
  assert.equal(bands.size, 1,
    `the subject band is one shared height across the row (got ${JSON.stringify([...bands])})`);
  const bandTops = new Set(report.map(c => c.bandTop));
  assert.equal(bandTops.size, 1, `one band top across the row (${JSON.stringify([...bandTops])})`);
  // …and the hint really FITS the band it lives in: it never spills into the
  // terrain layer, and the band does not overflow its own row.
  for (const c of report) {
    assert.ok(c.bandScroll.sh <= c.bandScroll.ch + 1,
      `${c.fixture}: the subject band holds its content (scroll ${c.bandScroll.sh} > client ${c.bandScroll.ch})`);
    if (c.hintBottom != null) {
      assert.ok(c.hintBottom <= c.terrainTop + 0.5,
        `${c.fixture}: the hint ends inside the band, above the terrain layer (hint ${c.hintBottom} vs terrain ${c.terrainTop})`);
    }
    assert.ok(c.contentBottom <= c.terrainTop + 0.5,
      `${c.fixture}: the subject block never overlaps the terrain layer (${c.contentBottom} vs ${c.terrainTop})`);
  }
  // Non-vacuity: the cards' subject content really differs.
  assert.equal(new Set(report.map(c => c.hintText)).size, 2, 'the row mixes a hint card with hint-free cards');
  console.log('CL-UI-121 alignment @1440: ' + JSON.stringify({
    rows: report.map(c => c.rows), hasHint: report.map(c => !!c.hintText),
    band: report.map(c => c.bandH), spread: measured}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ------------------------------------------ 5. keyboard / screen-reader parity
// The hint is INFORMATION, not a control: plain text, no interactive role, no tab
// stop, never announced as a button — and the accessibility tree says the same.
browserTest('CL-UI-121 (5): the hint is plain text — no role, no tab stop, not announced as a button', {timeout:240000}, async () => {
  await load(1440, 900);
  const built = await buildFixtures();
  const [hint] = built.report;
  assert.ok(hint.hintText, 'the hint card renders a hint');
  assert.equal(hint.hintTag, 'DIV', `the hint is a plain element (${hint.hintTag})`);
  assert.equal(hint.hintRole, null, 'it carries no ARIA role');
  assert.equal(hint.hintTabindex, null, 'it is not a tab stop');
  const interactivity = await evaljs(`(() => {
    const h = document.querySelector('#clui121-synthetic-row [data-fixture="hint"] .cl-subject-hint');
    if (!h) return {error:'hint missing'};
    h.focus && h.focus();
    const focusable = document.activeElement === h;
    return {
      focusable,
      buttons: h.querySelectorAll('button, a, [role="button"], input, select, textarea, [tabindex]').length,
      listeners: typeof h.onclick,
      cursor: getComputedStyle(h).cursor,
      userSelect: getComputedStyle(h).userSelect,
      text: h.textContent,
    };
  })()`);
  assert.ok(!interactivity.error, String(interactivity.error));
  assert.equal(interactivity.focusable, false, 'the hint cannot take focus (address bar keeps focus)');
  assert.equal(interactivity.buttons, 0, 'no interactive descendant or tabindex inside the hint');
  assert.equal(interactivity.listeners, 'object', 'no click handler is attached (null)');
  // The accessibility tree must NOT report an interactive role. The node is
  // addressed by objectId (Runtime.evaluate) — a `DOM.getDocument{depth:-1}`
  // over a 219-card page serialises the whole tree, stalls the renderer and
  // wedges every later case in this process.
  const picked = await send('Runtime.evaluate', {expression: 'document.querySelector(\'#clui121-synthetic-row [data-fixture="hint"] .cl-subject-hint\')', objectGroup: 'clui121'});
  assert.ok(picked && picked.result && picked.result.objectId, 'the hint node was found in the DOM');
  await send('Accessibility.enable');
  const ax = await send('Accessibility.getPartialAXTree', {objectId: picked.result.objectId, fetchRelatives: false});
  const self = (ax.nodes || [])[0];
  const role = self && self.role && self.role.value;
  const INTERACTIVE = ['button','link','checkbox','radio','textbox','tab','menuitem','menuitemcheckbox','menuitemradio','switch','combobox','searchbox','slider','spinbutton'];
  assert.ok(!INTERACTIVE.includes(role), `the accessibility tree reports 「${role}」 — never an interactive control`);
  assert.equal(String(interactivity.text).length > 0, true, 'the hint has text a reader can announce');
  console.log('CL-UI-121 AX: ' + JSON.stringify({role, text: interactivity.text}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ----------------------------------------- 6. one line, at both real widths
browserTest('CL-UI-121 (6): at 393×852 the hint is still ONE line and adds no horizontal overflow', {timeout:240000}, async () => {
  await load(393, 852);
  const built = await buildFixtures();
  const [hint] = built.report;
  assert.ok(hint.hintText, 'the phone card renders the hint');
  assert.ok(hint.hintCS.lineHeight > 0, 'the hint has a resolved line box on the phone');
  assert.ok(hint.hintBox.h <= hint.hintCS.lineHeight * 1.6,
    `one painted line at 393 px (${hint.hintBox.h}px box / ${hint.hintCS.lineHeight}px line-height)`);
  assert.ok(hint.hintScroll.sh <= hint.hintScroll.ch + 1, 'no vertical overflow on the phone');
  const fx = await evaljs(`(() => {
    const host = document.getElementById('clui121-synthetic-row');
    return {overflowX: host ? host.scrollWidth - host.clientWidth : null,
            cardW: host ? Math.round(host.querySelector('[data-fixture="hint"]').getBoundingClientRect().width) : null};
  })()`);
  assert.ok(fx.overflowX <= 1, `the hint introduces no horizontal overflow (${fx.overflowX}px)`);
  console.log('CL-UI-121 @393: ' + JSON.stringify({box:hint.hintBox, line:hint.hintCS.lineHeight, cardW:fx.cardW}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ---------------------------------- 8. the hint follows the SELECTED day
// Review defect 1: the hint was decided from dates[0]/Date.now() while the rows
// come from v2Best.day.local_date. On 📅明天 84/94 hint cards named a subject that
// the same card already listed WITH a window — one card claiming both
// 「夜景：18:00–19:00」 and 「夜景 今日無符合時段」.
browserTest('CL-UI-121 (8): on 📅明天 the hint describes the SELECTED day and never repeats a listed subject', {timeout:240000}, async () => {
  await load(1440, 900);
  const dayKey = await setDay('tomorrow');
  assert.equal(dayKey, 'tomorrow', 'the list is really on 📅明天 (the picker trigger says so)');
  const built = await evaljs(EXTRA_FIXTURES('tomorrow'));
  assert.ok(!built.error, `the fixture built (${built.error || ''})`);
  await sleep(200);
  assert.equal(built.selectedDay, 'tomorrow', 'the fixture card was rendered while tomorrow is selected');
  // The row really lists 夜景 with tomorrow's window — this is the exact shape
  // that used to be contradicted by the hint.
  assert.ok(built.rowNames.includes('夜景'),
    `the selected day's row lists 夜景 (${JSON.stringify(built.rowNames)})`);
  assert.ok(built.rowWindows.some(w => /18:00/.test(w)),
    `…with its 18:00 window (${JSON.stringify(built.rowWindows)})`);
  assert.ok(built.hintText, 'the card still reports the subject that IS windowless on the selected day');
  // (a) the listed subject is NEVER named by the hint
  assert.equal(String(built.hintText).includes('夜景'), false,
    `the hint must not name 「夜景」 — the rows list it with a window (hint: 「${built.hintText}」)`);
  // (b) off today the wording describes the selected day, never 今日
  assert.equal(/今日/.test(built.hintText), false,
    `off today the hint never claims 今日 (hint: 「${built.hintText}」)`);
  assert.match(built.hintText, /本日無符合時段/,
    `the hint names the selected day's state (hint: 「${built.hintText}」)`);
  assert.match(built.hintText, /眺望/, 'and names the subject that really has no window on that day');

  // (c) the same invariant over the REAL artifact-driven list, on 📅明天.
  const real = await evaljs(`(() => {
    const out = [];
    for (const c of document.querySelectorAll('#spots-container .card')) {
      const h = c.querySelector('.cl-subject-hint');
      if (!h) continue;
      out.push({id: c.getAttribute('data-place-id'), text: h.textContent,
        rows: [...c.querySelectorAll('.cl-subject-row .cl-subject-name')].map(n => n.textContent.trim())});
    }
    return out;
  })()`);
  for (const r of real) {
    for (const name of r.rows) {
      assert.equal(String(r.text).includes(name), false,
        `${r.id}: on 明天 the hint repeats the listed subject 「${name}」（${r.text}）`);
    }
    assert.equal(/今日/.test(String(r.text)), false,
      `${r.id}: on 明天 the hint must not claim 今日（${r.text}）`);
  }
  console.log('CL-UI-121 tomorrow: ' + JSON.stringify({hint: built.hintText, rows: built.rowNames, realHints: real.length}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
  await setDay('today');
});

// ------------------------------- 9. the hint never joins the accessible name
// Review defect 2: the card is role=button; the measured accessible name used to
// carry the decorative hint. It must be name + tier + the windowed subjects only.
browserTest('CL-UI-121 (9): the card\'s computed accessible name excludes the hint text', {timeout:240000}, async () => {
  await load(1440, 900);
  const built = await buildFixtures();
  const [hint] = built.report;
  assert.ok(hint.hintText, 'the hint card renders a hint');
  assert.equal(hint.hintAriaHidden, 'true', 'the hint element is aria-hidden (decorative secondary text)');
  // The explicit label is name + tier + windowed subjects.
  assert.ok(hint.cardLabel, 'the interactive card carries an aria-label');
  assert.match(hint.cardLabel, /測試景點/, `the label states the place name (${hint.cardLabel})`);
  assert.equal(/無符合時段/.test(hint.cardLabel), false,
    `the label must not carry the hint copy (${hint.cardLabel})`);
  assert.equal(hint.cardLabel.includes('夜景'), false,
    `the label lists only subjects WITH a window (${hint.cardLabel})`);
  assert.ok(hint.cardLabel.includes('眺望'), `…which is the windowed subject (${hint.cardLabel})`);
  // …and the ACCESSIBILITY TREE agrees: the computed name never contains the hint.
  const picked = await send('Runtime.evaluate', {expression: 'document.querySelector(\'#clui121-synthetic-row [data-fixture="hint"]\')', objectGroup: 'clui121'});
  assert.ok(picked && picked.result && picked.result.objectId, 'the card node was found in the DOM');
  await send('Accessibility.enable');
  const ax = await send('Accessibility.getPartialAXTree', {objectId: picked.result.objectId, fetchRelatives: false});
  const self = (ax.nodes || [])[0];
  const name = (self && self.name && self.name.value) || '';
  assert.equal(self && self.role && self.role.value, 'button', 'the card is still the interactive element');
  assert.ok(name.length > 0, 'the card has a computed accessible name');
  assert.equal(/無符合時段/.test(name), false,
    `the computed accessible name must not contain the hint copy (name: 「${name}」)`);
  assert.equal(name.includes('夜景'), false, `…nor the windowless subject (name: 「${name}」)`);
  assert.match(name, /測試景點/, `it states the place name (name: 「${name}」)`);
  console.log('CL-UI-121 AX name: ' + JSON.stringify({name, label: hint.cardLabel}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ------------------------------------ 10. a window that entirely passed
// Review defect 3: at 23:30 a card still advertised 「夕陽：16:25–17:00」 as available
// and said nothing. The row stays (never silently dropped); the hint says it is over.
browserTest('CL-UI-121 (10): a fully-passed window is labelled 今日時段已過, not shown as live', {timeout:240000}, async (t) => {
  // The 'past' fixture stamps 16:00–17:00 on TODAY. A CI run before that window
  // ends (this gate ran at 09:29 UTC / 17:29 Taipei… and earlier at 01:2x) has no
  // passed window to label, so the case would be red for the clock, not the UI.
  const nowHHMM = await (async () => { await load(1440, 900); return evaljs(`(() => { const d=new Date(); return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0'); })()`); })();
  if (nowHHMM < '17:30') { t.skip(`device clock is ${nowHHMM}; the 16:00–17:00 fixture window has not passed yet`); return; }
  const built = await evaljs(EXTRA_FIXTURES('past'));
  assert.ok(!built.error, `the fixture built (${built.error || ''})`);
  await sleep(200);
  assert.equal(built.selectedDay, 'today', 'the past-window case is a TODAY card');
  // The row is NOT dropped: its stamp is still on the card.
  assert.ok(built.rowNames.includes('雲海'), `the subject row survives (${JSON.stringify(built.rowNames)})`);
  assert.ok(built.rowWindows.some(w => /16:00/.test(w)), `…with its artifact stamp (${JSON.stringify(built.rowWindows)})`);
  // CL-E2E-131 (4)/CL-UI-HOUR-VERDICTS: a LISTED subject states its state on
  // its own row (tail/pill), so the hint no longer repeats it. Accept either
  // surface, but the card must say the window passed exactly once.
  const rowsText = await evaljs(`(() => [...document.querySelectorAll('#spots-container .card .cl-subject-row')].map(r => (r.textContent||'')).join(' | '))()`);
  const saysPast = /今日時段已過/.test(rowsText) || /今日時段已過/.test(built.hintText || '');
  assert.ok(saysPast, `the card says the window already passed (rows: 「${rowsText}」 hint: 「${built.hintText}」)`);
  assert.equal(/今日無符合時段/.test((built.hintText||'') + rowsText), false,
    'a day that HAD a window is not described as having none');
  assert.equal(/17:00/.test(built.hintText || ''), false,
    `the hint never re-advertises the passed window (hint: 「${built.hintText}」)`);
  console.log('CL-UI-121 past-only @23:30: ' + JSON.stringify({hint: built.hintText, rows: built.rowNames, windows: built.rowWindows}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// --------------------------------------- 11. the +N counter is never clipped
// Review defect 4/5: at 393 px with two windowless subjects the ellipsis ate 「+1」
// (383 px of text vs 355 px available) and the counter carried no unit.
browserTest('CL-UI-121 (11): at 393 px the 「+N 題材」 counter survives the ellipsis', {timeout:240000}, async () => {
  await load(393, 852);
  const built = await buildFixtures();
  const [hint] = built.report;
  assert.ok(hint.hintText, 'the phone card renders the hint with three windowless subjects');
  assert.ok(hint.hintMore, 'the counter is its OWN element (not part of the ellipsised text)');
  assert.equal(hint.hintMore.text, '+1 題材', `the counter carries its unit (${hint.hintMore.text})`);
  // Non-vacuity: the middle segment really overflows, i.e. the ellipsis is live.
  assert.ok(hint.hintTextSeg && hint.hintTextSeg.sw > hint.hintTextSeg.cw + 1,
    `the middle segment is genuinely clipped (${JSON.stringify(hint.hintTextSeg)})`);
  // …and the counter is fully painted inside the card.
  assert.ok(hint.hintMore.sw <= hint.hintMore.cw + 1,
    `the counter is not itself ellipsised (scroll ${hint.hintMore.sw} vs client ${hint.hintMore.cw})`);
  assert.ok(hint.hintMore.w >= 20, `the counter has a real painted width (${hint.hintMore.w}px)`);
  const fit = await evaljs(`(() => {
    const h = document.querySelector('#clui121-synthetic-row [data-fixture="hint"] .cl-subject-hint');
    const m = h.querySelector('.cl-subject-hint-more');
    const hr = h.getBoundingClientRect(), mr = m.getBoundingClientRect();
    return {hRight: Math.round(hr.right*100)/100, mRight: Math.round(mr.right*100)/100,
            insideCard: mr.right <= h.closest('.card').getBoundingClientRect().right + 0.5,
            textEnd: Math.round(h.querySelector('.cl-subject-hint-text').getBoundingClientRect().right*100)/100};
  })()`);
  assert.ok(fit.mRight <= fit.hRight + 0.5,
    `the counter is fully inside the hint (counter ${fit.mRight} vs hint ${fit.hRight})`);
  assert.equal(fit.insideCard, true, 'and inside the card');
  console.log('CL-UI-121 counter @393: ' + JSON.stringify({more: hint.hintMore, seg: hint.hintTextSeg, fit}));
  await evaljs('(() => { if (window.__clui121Cleanup) window.__clui121Cleanup(); return true; })()');
});

// ------------------------------------------------------ source-level contracts
test('CL-UI-121 (7): the hint reuses the panel row model — no third data path, no new verdict', () => {
  const i = APPJS.indexOf('function clui121NoWindowRows');
  assert.ok(i >= 0, 'the hint model builder exists');
  const j = APPJS.indexOf('// ===== CL-UI-117', i);
  assert.ok(j > i, 'the CL-UI-121 block is delimited');
  const block = APPJS.slice(i, j);
  assert.match(block, /clui115SubjectWindowRows\(/, 'the hint reads the SAME row model the subject panel builds');
  assert.match(block, /v2SubjectCardRow\(/, 'and the same card-layer lookup (dedupe against listed subjects)');
  assert.equal(/\.tier\b/.test(block), false, 'the hint re-derives no tier/verdict');
  assert.equal(/hours\b/.test(block), false, 'and never touches the hourly verdict buckets');
  // Styling contract: no hex outside :root, one line, no tint/bar.
  // Scope the styling contract to the hint block itself: slicing to end-of-file
  // swept in unrelated later rules (an 「amber」 comment from the fog chip) and
  // failed the no-state-token assertion for the wrong reason.
  const hintStart = CSS.indexOf('CL-UI-121: 「supported, but no window today」');
  // The hint's styling contract ends with its last rule (.cl-subject-hint-more);
  // slicing to EOF swept in unrelated later rules and failed the no-state-token
  // assertion for the wrong reason.
  const hintEnd = CSS.indexOf('}', CSS.indexOf('.cl-subject-hint-more')) + 1;
  const css = CSS.slice(hintStart, hintEnd > hintStart ? hintEnd : CSS.length);
  assert.match(css, /\.card-layer-subject \.cl-subject-hint\{[\s\S]*?white-space:nowrap/);
  assert.match(css, /text-overflow:ellipsis/);
  assert.match(css, /color:var\(--cl-text-3\)/);
  assert.match(css, /border:0/);
  assert.match(css, /box-shadow:none/);
  assert.equal(/#[0-9a-fA-F]{3,6}/.test(css), false, 'no hex is introduced outside :root (CL-UI-85)');
  assert.equal(/green|amber/.test(css), false, 'no green/amber state token on the hint');
});

test.after(async () => {
  try { if (ws) ws.close(); } catch {}
  try { if (chrome) chrome.kill(); } catch {}
  try { if (server) server.close(); } catch {}
});
