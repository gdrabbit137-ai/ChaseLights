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
      '--no-first-run','--remote-debugging-port=0','--window-size=1440,900',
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
  const aSpot = {spot_id:'cluify-hint', name:'hint fixture', timezone:'Asia/Taipei', scenes:[],
    opportunities:[{opportunity_id:'cp:cluify-hint', genre_template:'overlook'},
                   {opportunity_id:'cp:cluify-hint-n', genre_template:'city_night'},
                   {opportunity_id:'cp:cluify-hint-c', genre_template:'cloud_sea'},
                   {opportunity_id:'cp:cluify-hint-t', genre_template:'star_trail'}]};

  // (B) two-row card — every supported subject has a window today → NO hint.
  const bTree = {[today]: {tier:'recommend', suitable:[subj('overlook','眺望',['16:00']), subj('cloud_sea','雲海',['11:00'])]}};
  R.registerSyntheticRows('cluify-two', bTree, GENRES, [day(today,['11:00','16:00'])]);
  const bSpot = {spot_id:'cluify-two', name:'two-row fixture', timezone:'Asia/Taipei', scenes:[],
    opportunities:[{opportunity_id:'cp:cluify-two', genre_template:'overlook'},
                   {opportunity_id:'cp:cluify-two-c', genre_template:'cloud_sea'}]};

  // (C) no-subject card — an honest 資料不足 day.
  R.registerSyntheticRows('cluify-none', {}, GENRES, [{local_date:today, state:'NOT_EVALUABLE', good_hours:[], hour_counts:{}}]);
  const cSpot = {spot_id:'cluify-none', name:'none fixture', timezone:'Asia/Taipei', scenes:[],
    opportunities:[{opportunity_id:'cp:cluify-none', genre_template:'overlook'}]};

  const made = [
    {id:'hint', spot:aSpot},
    {id:'two',  spot:bSpot},
    {id:'none', spot:cSpot},
  ].map(x => {
    const card = R.createCard(x.spot, {opportunity_id:x.spot.opportunities[0].opportunity_id, theme:'mountain_view'});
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
  // ONE line is a CAP: three windowless subjects show the first two + 「+N」.
  assert.equal(hint.hintText.includes('星軌'), false, 'the third windowless subject is folded behind the cap');
  assert.ok(hint.hintText.trim().endsWith('+1'), `the cap says how many more (got 「${hint.hintText}」)`);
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
browserTest('CL-UI-121 (3): the hint NEVER repeats a subject that is already listed with a window', {timeout:240000}, async () => {
  await load(1440, 900);
  const built = await buildFixtures();
  const [hint] = built.report;
  assert.ok(hint.hintText, 'the hint card renders a hint');
  for (const name of hint.rowNames) {
    assert.equal(hint.hintText.includes(name), false,
      `the hint must not repeat 「${name}」 — it is already listed as a row (hint: 「${hint.hintText}」)`);
  }
  // …and the same invariant over the REAL artifact-driven list: for every card
  // that paints a hint, no listed subject name may appear in it.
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
        `${r.id}: the real card's hint repeats the listed subject 「${name}」（${r.text}）`);
    }
  }
  console.log('CL-UI-121 real hints: ' + JSON.stringify(real.map(r => ({id:r.id, text:r.text}))).slice(0, 400));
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
  const css = CSS.slice(CSS.indexOf('CL-UI-121: 「supported, but no window today」'), CSS.length);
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
