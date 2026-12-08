// CL-UX-05 — one vocabulary + the third 我的景點 tab + cross-module wiring.
//
//   PART 1: 私人景點/自訂景點 → 我的景點 (My Places / マイスポット);
//           自訂題材/私人題材 → 我的題材 (My Subjects / マイテーマ).
//           USER-FACING COPY ONLY — identifiers/CSS/API/routes keep their names.
//   PART 2: /reminders gains a third tab (我的提醒 ／ 我的題材 ／ 我的景點),
//           route #my-places with the legacy #custom-places aliasing to it and
//           the deep link surviving a reload. The tab hosts the EXISTING
//           custom-places module (mountList) — nothing is forked.
//   PART 3: a place created in that tab shows up on the index page's 我的景點
//           filter/cards and in the 新增提醒 place picker (grouped under 我的景點).
//
// Run: node --test apps/web-v2/tests/cl-ux-05-my-places.test.mjs
// (raw-CDP harness, cl-app-06 / cl-app-09p6 precedent — needs only Chromium)
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { readFileSync, mkdtempSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { tmpdir } from 'node:os';

const HERE = dirname(fileURLToPath(import.meta.url));
const WEB = join(HERE, '..', '..', '..');
const read = (p) => readFileSync(join(WEB, p), 'utf8');

const CP_JS = read('assets/custom-places.js');
const CP_CSS = read('assets/custom-places.css');
const SETS_JS = read('assets/subject-sets.js');
const LIB_JS = read('assets/subject-sets-library.js');
const REM_JS = read('assets/reminders-page.js');
const REM_HTML = read('reminders.html');
const INDEX_HTML = read('index.html');

// strip // and /* */ comments so the sweep judges COPY, not prose in comments
const codeOnly = (src) => src
  .replace(/\/\*[\s\S]*?\*\//g, '')
  .split('\n').map((l) => l.replace(/(^|[^:'"\\])\/\/.*$/, '$1')).join('\n');

// ---------------------------------------------------------------- PART 1
test('CL-UX-05 (1a): the three tab labels exist in all three languages', () => {
  const dict = codeOnly(REM_JS);
  const row = dict.slice(dict.indexOf("my_rem_tab:"), dict.indexOf("my_rem_tab:") + 220);
  assert.match(row, /my_rem_tab: '我的提醒'[\s\S]*my_subj_tab: '我的題材'[\s\S]*my_places_tab: '我的景點'/, 'zh-TW labels');
  assert.match(dict, /my_places_tab: 'My Places'/);
  assert.match(dict, /my_places_tab: 'マイスポット'/);
  assert.match(dict, /my_subj_tab: 'My Subjects'/);
  assert.match(dict, /my_subj_tab: 'マイテーマ'/);
  // the picker heading reuses the same vocabulary (one name per concept)
  assert.match(dict, /pick_my_places: '我的景點'/);
  assert.match(dict, /pick_my_places: 'My Places'/);
  assert.match(dict, /pick_my_places: 'マイスポット'/);
});

test('CL-UX-05 (1b): no user-facing 私人景點/自訂景點/自訂題材/私人題材 anywhere', () => {
  for (const [name, src] of [['custom-places.js', CP_JS], ['subject-sets.js', SETS_JS],
    ['subject-sets-library.js', LIB_JS], ['reminders-page.js', REM_JS]]) {
    const code = codeOnly(src);
    for (const banned of ['私人景點', '自訂景點', '自訂題材', '私人題材']) {
      assert.ok(!code.includes(banned), `${name} still shows 「${banned}」`);
    }
    // the Japanese vocabulary is the same one name (no 自作/プライベート labels)
    assert.ok(!/sec_title: '自作題材'|priv_badge: '自作'|pick_private: 'プライベート'/.test(code),
      `${name} keeps a second Japanese vocabulary`);
  }
  for (const [name, src] of [['reminders.html', REM_HTML], ['index.html', INDEX_HTML]]) {
    for (const banned of ['私人景點', '自訂景點', '自訂題材', '私人題材']) {
      assert.ok(!src.includes(banned), `${name} still shows 「${banned}」`);
    }
  }
});

test('CL-UX-05 (1c): identifiers, CSS, API fields and routes are untouched', () => {
  // the rename is copy-only: the asset file, the API path, the classes and the
  // legacy hash all keep their original identifiers
  assert.match(CP_JS, /var API = '\/api\/v1\/custom_places'/);
  assert.match(CP_JS, /cl-cp-list-row/);
  assert.match(CP_CSS, /\.cl-cp-list-row/);
  assert.match(REM_HTML, /assets\/custom-places\.js\?v=clapp09q/, 'the page loads the SAME asset');
  assert.match(REM_HTML, /#cp-list-root/);
  // no second implementation, no renamed asset
  assert.ok(!REM_HTML.includes('custom-places-2'), 'no forked implementation');
  assert.ok(!/add_title|cl-cp-overlay/.test(REM_HTML), 'the modal markup stays in the asset, not the page');
});

// ---------------------------------------------------------------- PART 2
test('CL-UX-05 (2a): reminders.html carries the third tab in the same tablist', () => {
  const tabs = REM_HTML.slice(REM_HTML.indexOf('class="rem-tabs"'), REM_HTML.indexOf('</header>'));
  assert.equal((tabs.match(/role="tab"/g) || []).length, 3, 'three tabs, one tablist');
  assert.match(tabs, /id="tab-reminders"[\s\S]*id="tab-subjects"[\s\S]*id="tab-places"/, 'order: 提醒 ／ 題材 ／ 景點');
  assert.match(tabs, /id="tab-places"[\s\S]*data-i18n="my_places_tab"/);
  assert.match(tabs, /aria-selected="false"/);
  assert.match(REM_HTML, /<div id="sec-places" hidden>/, 'third section host exists');
});

test('CL-UX-05 (2b): #my-places routing + the #custom-places alias', () => {
  assert.match(LIB_JS, /var HASH_TO_TAB = \{ '#reminders': 'reminders', '#subjects': 'subjects', '#my-places': 'places', '#custom-places': 'places' \}/);
  assert.match(LIB_JS, /var TAB_TO_HASH = \{ reminders: '#reminders', subjects: '#subjects', places: '#my-places' \}/);
  assert.match(LIB_JS, /function normalizeLegacyHash\(\)[\s\S]{0,400}u\.hash = '#my-places'/,
    'the legacy hash is rewritten to the canonical one');
  assert.match(LIB_JS, /window\.addEventListener\('hashchange'/, 'back/forward re-selects the tab');
  // the tabs follow the ARIA tablist pattern: ←/→/Home/End
  assert.match(LIB_JS, /e\.key === 'ArrowRight'/);
  assert.match(LIB_JS, /tab\.setAttribute\('tabindex'/);
});

test('CL-UX-05 (2c): the tab mounts the EXISTING module (one behaviour source)', () => {
  assert.match(LIB_JS, /function mountMyPlaces\(\)[\s\S]{0,260}window\.ChaseLightsCustomPlaces[\s\S]{0,120}api\.mountList\(host\)/);
  assert.match(CP_JS, /mountList: mountList/, 'the index page module exports the list host entry point');
  assert.match(CP_JS, /function mountList\(host\)[\s\S]{0,1200}startAdd\(\)/);
  // the list rows reuse the module's own CRUD paths, never new endpoints
  assert.match(CP_JS, /data-cp-list-add'\)\) \{ startAdd\(\); return; \}/);
  assert.match(CP_JS, /b\.hasAttribute\('data-cp-list-edit'\)\) addModal\(place\)/);
  assert.match(CP_JS, /b\.hasAttribute\('data-cp-list-cc'\)\) ccModal\(place\)/);
  assert.match(CP_JS, /else delModal\(place\)/);
});

// ------------------------------------------------- (3) browser behaviour
const BROWSER = process.env.CHROMIUM_EXECUTABLE
  || process.env.CHROME_PATH
  || (process.platform === 'win32' ? 'C:/Program Files/Google/Chrome/Application/chrome.exe' : '/usr/bin/chromium');
const MIME = {
  '.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.png': 'image/png', '.svg': 'image/svg+xml', '.ico': 'image/x-icon',
};

let server, baseURL, chrome, ws, send, evaljs, ready;
let loadEvents = 0;
const nextId = (() => { let id = 0; return () => ++id; })();
const pending = new Map();

// The fixture layer: a localStorage-backed custom_places store (survives the
// navigations this ticket's cross-module flow needs) + the auth/notify stubs
// the 我的 page boots on. Injected before ANY page script (test seam:
// window.__clcpFetch, exactly the one cl-app-06 already documents).
const FIXTURE = `
  var STORE_KEY = '__clux05Store';
  function loadStore() { try { return JSON.parse(localStorage.getItem(STORE_KEY) || '') || { places: [], seq: 0 }; } catch (e) { return { places: [], seq: 0 }; } }
  window.__cpStore = loadStore();
  function saveStore() { try { localStorage.setItem(STORE_KEY, JSON.stringify(window.__cpStore)); } catch (e) {} }
  window.__log = [];
  function j(body, status) { return Promise.resolve({ ok: (status || 200) < 400, status: status || 200,
    json: function () { return Promise.resolve(body); } }); }
  function cpHandle(path, opts) {
    opts = opts || {};
    var method = (opts.method || 'GET').toUpperCase();
    var m;
    window.__log.push(method + ' ' + path);
    if (path.indexOf('/pin_info') >= 0) return j({ ok: true, elevation: 350, timezone: 'Asia/Taipei', utcOffsetSeconds: 28800 });
    if (path === '/api/v1/custom_places' && method === 'GET') {
      return j({ ok: true, userId: 'u1', level: 'paid', quota: { used: window.__cpStore.places.length, cap: null },
        degraded: false, degradedMessage: null, places: window.__cpStore.places });
    }
    if (path === '/api/v1/custom_places' && method === 'POST') {
      var b = JSON.parse(opts.body || '{}');
      var win = new Date(Date.now() + 30 * 3600e3).toISOString().slice(0, 10) + ' 05:00';
      var p = { id: 'cp' + (++window.__cpStore.seq), name: b.name, lat: b.lat, lng: b.lng,
        elevation: b.elevation != null ? b.elevation : null, timezone: b.timezone || null,
        status: 'active', createdAt: '', updatedAt: '', themeGroups: [],
        evaluation: { tier: 'rec', reason: null, window: win, evaluatedAt: new Date().toISOString(), private: true },
        fetchDeferred: false };
      window.__cpStore.places.push(p); saveStore();
      return j({ ok: true, id: p.id, place: p });
    }
    if ((m = path.match(/^\\/api\\/v1\\/custom_places\\/([^/]+)\\/themes$/)) && method === 'POST') {
      var pl = window.__cpStore.places.filter(function (x) { return x.id === m[1]; })[0];
      var tb = JSON.parse(opts.body || '{}');
      var tg = { id: 'tg' + (++window.__cpStore.seq), placeId: m[1], name: tb.name, nameI18n: tb.nameI18n,
        conditions: tb.conditions,
        evaluation: { tier: 'rec', reason: null, window: new Date(Date.now() + 30 * 3600e3).toISOString().slice(0, 10) + ' 05:00' } };
      if (pl) pl.themeGroups.push(tg);
      saveStore();
      return j({ ok: true, theme: tg });
    }
    if ((m = path.match(/^\\/api\\/v1\\/custom_places\\/([^/]+)\\/themes\\/([^/]+)$/)) && method === 'DELETE') {
      var pl2 = window.__cpStore.places.filter(function (x) { return x.id === m[1]; })[0];
      if (pl2) pl2.themeGroups = pl2.themeGroups.filter(function (g) { return g.id !== m[2]; });
      saveStore();
      return j({ ok: true });
    }
    if ((m = path.match(/^\\/api\\/v1\\/custom_places\\/([^/]+)$/)) && method === 'PATCH') {
      var pl3 = window.__cpStore.places.filter(function (x) { return x.id === m[1]; })[0];
      if (pl3) Object.assign(pl3, JSON.parse(opts.body || '{}'));
      saveStore();
      return j({ ok: true, id: m[1], place: pl3 });
    }
    if ((m = path.match(/^\\/api\\/v1\\/custom_places\\/([^/]+)$/)) && method === 'DELETE') {
      window.__cpStore.places = window.__cpStore.places.filter(function (x) { return x.id !== m[1]; });
      saveStore();
      return j({ ok: true });
    }
    if (/\\/eval$/.test(path)) return j({ ok: false, status: 404 });
    return j({ ok: false, error: 'stub 404' }, 404);
  }
  window.__clcpFetch = function (path, opts) { return cpHandle(path, opts); };
  var realFetch = window.fetch.bind(window);
  window.fetch = function (url, opts) {
    var u = String(url);
    if (u.indexOf('/api/v1/custom_places') === 0) return cpHandle(u, opts);
    if (u.indexOf('/api/v1/auth/me') === 0) return j({ user: { displayName: '晨曦旅人', provider: 'line' } });
    if (u.indexOf('/api/v1/auth/refresh') === 0) return j({ ok: true });
    if (u.indexOf('/api/v1/notify/rules') === 0) return j({ rules: [] });
    if (u.indexOf('/api/v1/notify/defaults') === 0) return j({});
    if (u.indexOf('/api/') === 0) return j({ ok: false, error: 'stub 404' }, 404);
    return realFetch(url, opts);
  };
`;

async function bootBrowser() {
  if (ready) return ready;
  ready = (async () => {
    server = createServer((req, res) => {
      res.on('error', () => { /* aborted client */ });
      try {
        const p = req.url.split('?')[0].replace(/\/+$/, '') || '/';
        const file = join(WEB, p === '/' ? 'index.html' : p.slice(1));
        const body = readFileSync(file);
        res.writeHead(200, { 'content-type': MIME[file.slice(file.lastIndexOf('.'))] || 'application/octet-stream' });
        res.end(body);
      } catch { res.writeHead(404); res.end('not found'); }
    });
    await new Promise((r) => server.listen(0, '127.0.0.1', r));
    baseURL = `http://127.0.0.1:${server.address().port}/`;
    chrome = spawn(BROWSER, [
      '--headless=new', '--disable-gpu', '--no-sandbox', '--disable-dev-shm-usage',
      '--lang=zh-TW','--accept-lang=zh-TW','--no-first-run', '--remote-debugging-port=0', '--window-size=1280,900',
      '--user-data-dir=' + mkdtempSync(join(tmpdir(), 'clux05-')), 'about:blank',
    ], { stdio: ['ignore', 'ignore', 'pipe'] });
    const wsUrl = await new Promise((resolve, reject) => {
      let buf = '';
      const timer = setTimeout(() => reject(new Error('no devtools endpoint')), 30000);
      chrome.stderr.on('data', (d) => {
        buf += d;
        const m = buf.match(/DevTools listening on (ws:\/\/\S+)/);
        if (m) { clearTimeout(timer); resolve(m[1]); }
      });
      chrome.on('error', (e) => reject(new Error('spawn: ' + e.message)));
    });
    const dbgHost = wsUrl.match(/ws:\/\/([^/]+)/)[1];
    let targets = [];
    for (let i = 0; i < 40; ++i) {
      targets = await (await fetch(`http://${dbgHost}/json/list`)).json();
      if (targets.some((t) => t.type === 'page')) break;
      await new Promise((r) => setTimeout(r, 250));
    }
    ws = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.method === 'Page.loadEventFired') loadEvents++;
      if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    };
    send = (method, params = {}) => new Promise((resolve, reject) => {
      const i = nextId();
      pending.set(i, (m) => (m.error ? reject(new Error(m.error.message)) : resolve(m.result)));
      ws.send(JSON.stringify({ id: i, method, params }));
    });
    evaljs = async (expr) => {
      const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || 'page error');
      return r.result?.value;
    };
    await send('Page.enable');
    await send('Runtime.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: FIXTURE });
  })().catch((e) => { ready = null; throw e; });
  return ready;
}

function teardownBrowser() {
  return Promise.all([
    (async () => { try { ws?.close(); } catch {} })(),
    (async () => { try { chrome?.kill(); } catch {} })(),
    (async () => { try { await new Promise((r) => server?.close(r)); } catch {} })(),
  ]);
}

let gotoSeq = 0;
async function goto(path, waitExpr) {
  const before = loadEvents;
  // a hash-only change would not reload — stamp the QUERY (before the hash, so
  // the route stays intact) so every call is a real navigation
  const hashAt = path.indexOf('#');
  const head = hashAt < 0 ? path : path.slice(0, hashAt);
  const tail = hashAt < 0 ? '' : path.slice(hashAt);
  const stamped = head + (head.includes('?') ? '&' : '?') + 'e2e=' + (++gotoSeq) + tail;
  await send('Page.navigate', { url: baseURL + stamped });
  await new Promise((resolve, reject) => {
    const t0 = Date.now();
    const iv = setInterval(() => {
      if (loadEvents > before) { clearInterval(iv); resolve(); }
      else if (Date.now() - t0 > 20000) { clearInterval(iv); reject(new Error('navigation never fired load')); }
    }, 100);
  });
  // the shell broadcasts the member; re-dispatch until the page answers (a
  // broadcast can be lost to the navigation commit — chaselights:auth is
  // replace-semantics/idempotent, cl-app-09p6 precedent)
  await evaljs(`new Promise((resolve, reject) => {
    const t0 = Date.now();
    const iv = setInterval(() => {
      document.dispatchEvent(new CustomEvent('chaselights:auth', { detail: { member: { id: 'u1', displayName: '晨曦旅人', level: 'paid' } } }));
      let ok = false;
      try { ok = !!(${waitExpr}); } catch (e) { ok = false; }
      if (ok) { clearInterval(iv); resolve(true); }
      else if (Date.now() - t0 > 25000) {
        clearInterval(iv);
        reject(new Error('wait failed: ' + ${JSON.stringify(waitExpr)} + ' | hash=' + location.hash +
          ' | api=' + JSON.stringify((window.__log || []).slice(0, 6))));
      }
    }, 250);
  })`);
}

test('CL-UX-05 (3a): /reminders#my-places — third tab active, honest empty state', async () => {
  await bootBrowser();
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await goto('reminders.html', `document.getElementById('sec-places')`);
  await evaljs(`localStorage.removeItem('__clux05Store'), true`);
  await goto('reminders.html#my-places',
    `document.querySelector('#cp-list-root .cl-cp-list-empty')`);
  const probe = await evaljs(`(() => {
    const tabs = [...document.querySelectorAll('[data-my-tab]')];
    const sec = document.getElementById('sec-places');
    return {
      labels: tabs.map(t => t.textContent.trim()),
      selected: tabs.map(t => t.getAttribute('aria-selected')),
      on: document.getElementById('tab-places').classList.contains('on'),
      secVisible: !sec.hidden && getComputedStyle(document.getElementById('sec-reminders')).display === 'none',
      empty: document.querySelector('#cp-list-root .cl-cp-list-empty .t').textContent.trim(),
      hash: location.hash,
      role: document.querySelector('.rem-tabs').getAttribute('role'),
      tabsRole: tabs.every(t => t.getAttribute('role') === 'tab'),
    };
  })()`);
  assert.deepEqual(probe.labels, ['我的提醒', '我的題材', '我的景點'], 'the three tab labels');
  assert.deepEqual(probe.selected, ['false', 'false', 'true'], 'ARIA follows the deep link');
  assert.equal(probe.on, true);
  assert.equal(probe.role, 'tablist');
  assert.equal(probe.tabsRole, true);
  assert.equal(probe.secVisible, true, 'the 我的提醒 section is hidden, 我的景點 shown');
  assert.match(probe.empty, /尚未建立我的景點/);
  assert.equal(probe.hash, '#my-places');
});

test('CL-UX-05 (3b): create a place in the tab — name, coords, auto elevation, one subject', async () => {
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await goto('reminders.html#my-places', `document.querySelector('#cp-list-root [data-cp-list-add]')`);
  await evaljs(`(() => { document.querySelector('#cp-list-root [data-cp-list-add]').click(); return true; })()`);
  await new Promise((r) => setTimeout(r, 300));
  const modal = await evaljs(`(() => ({
    open: document.querySelector('.cl-cp-overlay').classList.contains('open'),
    name: !!document.getElementById('cl-cp-name'),
    subjects: [...document.querySelectorAll('#cl-cp-subj input')].map(i => i.value),
  }))()`);
  assert.equal(modal.open, true, 'the SAME module opens its add modal on this page');
  assert.ok(modal.subjects.includes('sunrise'), 'subject checkboxes are offered');

  await evaljs(`(() => {
    const n = document.getElementById('cl-cp-name');
    n.value = '礁溪陽台測試點'; n.dispatchEvent(new Event('input', { bubbles: true }));
    const lat = document.getElementById('cl-cp-lat');
    lat.value = '24.8225'; lat.dispatchEvent(new Event('input', { bubbles: true }));
    const lng = document.getElementById('cl-cp-lng');
    lng.value = '121.7675'; lng.dispatchEvent(new Event('input', { bubbles: true }));
    lng.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  })()`);
  await new Promise((r) => setTimeout(r, 700));
  const pin = await evaljs(`(() => ({
    elev: (document.getElementById('cl-cp-elev') || {}).textContent,
    disabled: document.getElementById('cl-cp-submit').disabled,
  }))()`);
  assert.match(String(pin.elev), /350 m/, 'elevation auto-fills from the pin');
  assert.equal(pin.disabled, false, 'submit is ready');

  await evaljs(`(() => { document.querySelector('#cl-cp-subj input[value="sunrise"]').checked = true; document.getElementById('cl-cp-submit').click(); return true; })()`);
  await new Promise((r) => setTimeout(r, 1500));
  const after = await evaljs(`(() => {
    const rows = [...document.querySelectorAll('.cl-cp-list-row')];
    const st = window.__cpStore.places;
    return {
      names: rows.map(r => r.querySelector('.cl-cp-list-name').textContent.trim()),
      meta: rows.map(r => r.querySelector('.cl-cp-list-meta').textContent.trim()),
      count: (document.querySelector('.cl-cp-list-count') || {}).textContent,
      store: st.map(p => ({ name: p.name, elev: p.elevation, themes: (p.themeGroups || []).map(g => g.name) })),
    };
  })()`);
  assert.ok(after.names.some((n) => /礁溪陽台測試點/.test(n)), 'the new place is listed');
  assert.ok(after.meta.some((m) => /24\.8225, 121\.7675 · 350 m · 日出/.test(m)), 'coords + auto elevation + the ticked 題材');
  assert.match(String(after.count), /1 個我的景點/);
  assert.equal(after.store.length, 1);
  assert.deepEqual(after.store[0].themes, ['日出'], 'the ticked subject became the place\'s own 題材 group');
});

test('CL-UX-05 (3c): the same place is a card on the index page and lists under 我的景點', async () => {
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  // CL-UX-XX: the default ✓推薦 tab renders only the recommended slice (21
  // cards on the 2026-12-08 snapshot), so the old >50 condition never settled.
  // Load the card list, widen to 全部, then wait for the private card.
  await goto('index.html', `document.querySelectorAll('#spots-container .card').length > 0`);
  await evaljs(`(() => { const b = document.querySelector('#tier-tabs button[data-tier="all"]'); if (b && b.getAttribute('aria-selected') !== 'true') b.click(); return true; })()`);
  for (let i = 0; i < 40; i++) {
    const ok = await evaljs(`document.querySelectorAll('#spots-container .card').length > 50 && !!document.querySelector('#spots-container .cl-cp-card')`);
    if (ok) break;
    await new Promise(r => setTimeout(r, 250));
  }
  const probe = await evaljs(`(() => {
    const cards = [...document.querySelectorAll('#spots-container .cl-cp-card')];
    return {
      names: cards.map(c => (c.querySelector('.cl-cp-card-name, .spot-name') || {}).textContent || ''),
      officials: document.querySelectorAll('#spots-container .card:not(.cl-cp-card)').length,
      views: [...document.querySelectorAll('.cl-cp-view-tab')].map(b => b.textContent.trim()),
    };
  })()`);
  // the index catalog must have really loaded — otherwise "filtered.officials 0"
  // below would pass on an empty shell
  assert.ok(probe.officials > 50, 'the index page rendered its official cards');
  assert.ok(probe.names.some((n) => /礁溪陽台測試點/.test(n)), 'index page renders the card');
  assert.ok(probe.views.some((v) => /我的景點/.test(v)), 'the filter reads 我的景點');
  await evaljs(`(() => { document.querySelector('.cl-cp-view-tab[data-cp-view="private"]').click(); return true; })()`);
  await new Promise((r) => setTimeout(r, 700));
  const filtered = await evaljs(`(() => {
    const vis = [...document.querySelectorAll('#spots-container .card')]
      .filter(c => c.offsetParent !== null && getComputedStyle(c).display !== 'none');
    return {
      names: vis.map(c => (c.querySelector('.cl-cp-card-name, .spot-name') || {}).textContent || ''),
      officials: vis.filter(c => !c.classList.contains('cl-cp-card')).length,
    };
  })()`);
  assert.ok(filtered.names.some((n) => /礁溪陽台測試點/.test(n)), 'the 我的景點 filter lists it');
  assert.equal(filtered.officials, 0, 'and lists nothing else');
});

test('CL-UX-05 (3d): 我的提醒 → 新增提醒 offers the place under a 我的景點 heading', async () => {
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await goto('reminders.html#reminders', `document.getElementById('rem-place') && document.getElementById('rem-place').options.length > 0`);
  const probe = await evaljs(`(() => {
    const sel = document.getElementById('rem-place');
    const groups = [...sel.querySelectorAll('optgroup')].map(g => ({ label: g.label, opts: [...g.querySelectorAll('option')].map(o => o.textContent.trim()) }));
    const opts = [...sel.options].map(o => ({ v: o.value, t: o.textContent.trim() }));
    return { groups, opts, tabSel: document.getElementById('tab-reminders').getAttribute('aria-selected') };
  })()`);
  assert.equal(probe.tabSel, 'true', 'default tab is 我的提醒');
  const grp = probe.groups.find((g) => /我的景點/.test(g.label));
  assert.ok(grp, 'a 我的景點 optgroup exists: ' + JSON.stringify(probe.groups.map((g) => g.label)));
  assert.ok(grp.opts.some((t) => /礁溪陽台測試點/.test(t)), 'the place created in the tab is selectable');
  assert.ok(probe.groups.some((g) => /官方景點/.test(g.label)), 'official places keep their own heading');
});

test('CL-UX-05 (3e): the legacy #custom-places lands on the same tab (and is normalised)', async () => {
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await goto('reminders.html#custom-places', `document.querySelector('#cp-list-root .cl-cp-list-row')`);
  const probe = await evaljs(`(() => ({
    selected: document.getElementById('tab-places').getAttribute('aria-selected'),
    hash: location.hash,
    rows: document.querySelectorAll('.cl-cp-list-row').length,
  }))()`);
  assert.equal(probe.selected, 'true');
  assert.equal(probe.hash, '#my-places', 'the legacy alias is rewritten to the canonical route');
  assert.equal(probe.rows, 1, 'and the list is the same list');
  // reload keeps landing here
  await goto('reminders.html#my-places', `document.querySelector('#cp-list-root .cl-cp-list-row')`);
  assert.equal(await evaljs(`document.getElementById('tab-places').getAttribute('aria-selected')`), 'true');
});

test('CL-UX-05 (3f): no old vocabulary on the rendered pages', async () => {
  const sweep = async (path, waitExpr) => {
    await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
    await goto(path, waitExpr);
    return evaljs(`document.body.innerText`);
  };
  const rem = await sweep('reminders.html#my-places', `document.querySelector('#cp-list-root .cl-cp-list-row')`);
  const idx = await sweep('index.html', `document.querySelector('#spots-container .cl-cp-card')`);
  for (const [name, txt] of [['/reminders', rem], ['/', idx]]) {
    for (const banned of ['私人景點', '自訂景點', '自訂題材', '私人題材']) {
      assert.ok(!txt.includes(banned), `${name} still shows 「${banned}」`);
    }
  }
  assert.match(rem, /我的景點/, 'the new vocabulary is on screen');
});

test('CL-UX-05 (3g): browser teardown', async () => { await teardownBrowser(); });
