// CL-UX-04: subject rows never inherit a place-level rule, and the bell popover
// is single-active with click-outside + ESC.
//
// Owner-reported (real device, 八里左岸公園): tapping ONE subject still lit
// several rows (眺望 + 夕陽 + 全部題材), and the bell popover never closed — a
// second card's bell left the first open, a background click did nothing, and
// 4–5 popovers stacked up.
//
// Two contracts, both proven against the REAL V1 shell (index.html +
// assets/app.js + assets/reminders-client.js) in real Chromium with the
// notify_rules API mocked in the page:
//
//   ROW BINDING — an existing place-level rule (opportunity_id null) may light
//   ONLY the spot-level bell; a subject row matches its own place|opp key and
//   nothing else. 「全部題材」 reads on when every subject has its own rule (a
//   place-level rule counts as all-subjects), and bulk toggling writes/deletes
//   PER-SUBJECT rules.
//
//   POPOVER — one open menu site-wide, a click anywhere outside closes it, a
//   click INSIDE it (a subject toggle) leaves it open, ESC closes it and returns
//   focus to that card's trigger, aria-expanded tracks the state, and the whole
//   thing is driven by document-level listeners installed once (never one per
//   card).
import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {resolve, extname, sep} from 'node:path';

const require = createRequire(import.meta.url);
// Resolve playwright from the caller's env, then the repo's .ci/tooling
// install, then whatever node can find — the old /opt/codex absolute path only
// existed on one machine and silently failed in CI and on Windows.
const {chromium} = (() => {
  const candidates = [process.env.PLAYWRIGHT_MODULE,
    require('node:url').fileURLToPath(new URL('../../../.ci/tooling/node_modules/playwright', import.meta.url)),
    'playwright'];
  for (const c of candidates) { if (!c) continue; try { return require(c); } catch (e) { /* next */ } }
  throw new Error('playwright module not found (set PLAYWRIGHT_MODULE)');
})();
const root = resolve(fileURLToPath(new URL('../../../', import.meta.url)));

let BALI = 'tw-086';   // 八里左岸公園 — 眺望 + 夕陽 (multiple subject rows)
const SECOND = 'tw-004'; // 不厭亭 — a second spot with its own bell
const BULK = '全部題材';

let server, baseURL;
let browserPromise = null;
// Lazy boot: a top-level test.before() poisons the whole suite under
// --test-isolation=none (CL-UI-90 lesson) — the browser is memoized instead.
function bootBrowser() {
  if (!browserPromise) {
    browserPromise = chromium.launch({
      executablePath: process.env.CHROMIUM_EXECUTABLE || '/usr/bin/chromium',
      headless: true, args:['--lang=zh-TW','--accept-lang=zh-TW', '--no-sandbox'],
    });
  }
  return browserPromise;
}
test.after(async () => {
  const b = await browserPromise?.catch(() => null);
  if (b) await b.close();
  if (server) await new Promise(r => server.close(r));
});

async function ensureServer() {
  if (server) return;
  server = createServer(async (request, response) => {
    try {
      const pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
      const path = resolve(root, '.' + (pathname === '/' ? '/index.html' : pathname));
      if (!path.startsWith(root + sep)) { response.writeHead(403).end(); return; }
      const body = await readFile(path);
      const type = {'.html':'text/html','.mjs':'text/javascript','.js':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.png':'image/png'}[extname(path)] || 'application/octet-stream';
      response.writeHead(200, {'Content-Type': type}); response.end(body);
    } catch { response.writeHead(404).end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  baseURL = `http://127.0.0.1:${server.address().port}`;
}

// the mocked notify_rules API — a real in-memory rule table, so the client's
// POST/DELETE/GET behave like workers/api's handleNotifyRules.
function makeApi(seed = []) {
  const api = {
    rules: seed.slice(),
    posts: [],
    deletes: [],
    seq: 0,
    async attach(page) {
      await page.route('**/*', route => {
        const u = new URL(route.request().url());
        if (u.hostname === '127.0.0.1') return route.continue();
        return route.abort(); // no live network: weathergrid/sidecars/analytics
      });
      await page.route('**/api/v1/**', async route => {
        const req = route.request();
        const path = new URL(req.url()).pathname;
        const json = (status, body) => route.fulfill({status, contentType: 'application/json', body: JSON.stringify(body)});
        if (path.endsWith('/auth/me')) return json(200, {user: {id: 'u_fixture', provider: 'google', displayName: 'fixture', level: 'owner'}});
        if (path.endsWith('/notify/rules')) {
          if (req.method() === 'POST') {
            const body = JSON.parse(req.postData() || '{}');
            api.posts.push(body);
            if (!body.placeId) return json(400, {error: 'placeId required'});
            const rule = {
              id: 'r' + (++api.seq), place_id: body.placeId,
              opportunity_id: body.opportunityId ?? null,
              custom_conditions: body.customConditions ?? null,
              channel: 'push', enabled: 1,
            };
            api.rules.push(rule);
            return json(200, {ok: true, rule, count: api.rules.length, limit: null});
          }
          return json(200, {userId: 'u_fixture', level: 'owner', rules: api.rules});
        }
        const del = /\/notify\/rules\/(.+)$/.exec(path);
        if (del && req.method() === 'DELETE') {
          const id = decodeURIComponent(del[1]);
          const before = api.rules.length;
          api.rules = api.rules.filter(r => r.id !== id);
          api.deletes.push(id);
          return api.rules.length === before ? json(404, {error: 'rule not found'}) : json(200, {ok: true, deleted: id});
        }
        return json(200, {});
      });
    },
  };
  return api;
}

async function openPage(seed) {
  await ensureServer();
  const browser = await bootBrowser();
  const page = await browser.newPage({viewport: {width: 1280, height: 900}});
  const api = makeApi(seed);
  await api.attach(page);
  const warnings = [];
  page.on('console', msg => { if (msg.type() === 'warning' || msg.type() === 'error') warnings.push(msg.text()); });
  await page.goto(baseURL + '/index.html', {waitUntil: 'domcontentloaded'});
  await page.waitForSelector('.card[data-place-id] .cl-bell-btn', {timeout: 120000});
  // CL-UX-XX: the default ✓推薦 tab hides every card that is not recommended
  // today; the contracts below pick cards by shape, so widen to 全部 first.
  await page.evaluate(() => { const b = document.querySelector('#tier-tabs button[data-tier="all"]'); if (b && b.getAttribute('aria-selected') !== 'true') b.click(); });
  await page.waitForTimeout(500);
  // CL-UX-04: 八里左岸 carries ONE subject row on the 2026-12-08 snapshot; the
  // contracts need a place with several, so resolve one by shape after the tab
  // widening instead of trusting the old fixture id.
  const picked = await page.evaluate(() => {
    for (const c of document.querySelectorAll('.card[data-place-id]')) {
      if (c.querySelectorAll('.cl-subject-row').length >= 2) return c.dataset.placeId;
    }
    return null;
  });
  if (picked) BALI = picked;

  await page.waitForFunction(() => window.ChaseLightsReminders && window.ChaseLightsReminders.state.loaded === true, {timeout: 60000});
  await page.waitForTimeout(400);
  return {page, api, warnings};
}

const cardInfo = (page, placeId) => page.evaluate(pid => {
  const card = document.querySelector(`.card[data-place-id="${pid}"]`);
  if (!card) return null;
  const rows = [...card.querySelectorAll('[data-rem-menu] .cl-rem-btn')].map(b => {
    const opt = b.closest('.cl-bell-opt');
    return {
      name: opt ? (opt.querySelector('.cl-bell-opt-name') || {}).textContent.trim() : '',
      opp: b.getAttribute('data-rem-opp'),
      bulk: b.getAttribute('data-rem-bulk') === '1',
      lit: b.classList.contains('cl-rem-on'),
      pressed: b.getAttribute('aria-pressed'),
      bulkState: b.getAttribute('data-rem-bulk-state'),
    };
  });
  const trig = card.querySelector('[data-rem-menu-trigger]');
  const menu = card.querySelector('[data-rem-menu]');
  return {
    rows,
    triggerOn: trig ? trig.classList.contains('cl-bell-on') : null,
    expanded: trig ? trig.getAttribute('aria-expanded') : null,
    menuHidden: menu ? menu.hidden : null,
    focused: document.activeElement === trig,
  };
}, placeId);

const subjectRows = info => info.rows.filter(r => !r.bulk);
const litSubjects = info => info.rows.filter(r => !r.bulk && r.lit).map(r => r.name);
const openMenus = page => page.evaluate(() =>
  document.querySelectorAll('[data-rem-menu]:not([hidden])').length);

async function openMenu(page, placeId) {
  const expanded = await page.evaluate(pid => {
    const c = document.querySelector(`.card[data-place-id="${pid}"]`);
    const t = c && c.querySelector('[data-rem-menu-trigger]');
    return !!t && t.getAttribute('aria-expanded') === 'true';
  }, placeId);
  if (!expanded) await page.locator(`.card[data-place-id="${placeId}"] [data-rem-menu-trigger]`).first().click();
  await page.waitForFunction(pid => {
    const c = document.querySelector(`.card[data-place-id="${pid}"]`);
    const m = c && c.querySelector('[data-rem-menu]');
    return !!m && !m.hidden && getComputedStyle(m).display !== 'none';
  }, placeId, {timeout: 20000});
}

// The toast/bar are fixed overlays at the viewport bottom; they must not eat the
// next real click.
const hideToasts = page => page.evaluate(() => {
  document.querySelectorAll('.rem-notice,.rem-bar').forEach(n => { n.style.display = 'none'; n.hidden = true; });
});

async function clickRow(page, placeId, name) {
  await openMenu(page, placeId);
  const idx = (await cardInfo(page, placeId)).rows.findIndex(r => r.name === name);
  assert.ok(idx >= 0, `row 「${name}」 exists in ${placeId}`);
  await page.locator(`.card[data-place-id="${placeId}"] [data-rem-menu] .cl-rem-btn`).nth(idx).click();
  await page.waitForFunction(() => window.ChaseLightsReminders.state.busy &&
    Object.keys(window.ChaseLightsReminders.state.busy).length === 0, {timeout: 20000}).catch(() => {});
  await page.waitForTimeout(500);
  await hideToasts(page);
}

// ---- 1. one subject tap lights exactly one row ---------------------------
test('CL-UX-04 E2E-1: one subject tap lights only its own row', async () => {
  const {page, api} = await openPage();
  const before = await cardInfo(page, BALI);
  assert.ok(before, '八里左岸公園 card rendered');
  const subs = subjectRows(before);
  assert.ok(subs.length >= 2, `八里左岸 has multiple subject rows (got ${subs.length})`);
  assert.deepEqual(litSubjects(before), [], 'nothing is subscribed yet');
  // Whichever two subjects the served artifact gives this day: the contract is
  // per-ROW isolation, not the specific subject vocabulary (tw-086's day moved
  // from 眺望+夕陽 to 山景+夕陽 with the refreshed snapshot).
  const [first, second] = before.rows.filter(r => !r.bulk).slice(0, 2).map(r => r.name);
  assert.ok(first && second, `two distinct subject rows available (${first}, ${second})`);

  await clickRow(page, BALI, first);
  const after = await cardInfo(page, BALI);
  assert.deepEqual(litSubjects(after), [first], `only ${first} lights`);
  const other = after.rows.find(r => r.name === second);
  assert.ok(other, `${second} row exists`);
  assert.equal(other.lit, false, `${second} stays dark`);
  assert.equal(after.rows.find(r => r.bulk).lit, false, `${BULK} stays dark`);
  assert.equal(after.rows.find(r => r.bulk).bulkState, 'partial');
  // the write is a SUBJECT rule for THAT row only
  assert.equal(api.rules.length, 1);
  assert.equal(api.rules[0].opportunity_id, after.rows.find(r => r.name === first).opp);
  assert.equal(api.posts.at(-1).placeId, BALI);
  assert.ok(api.posts.at(-1).opportunityId, 'the POST carries opportunityId');
  await page.close();
});

// ---- 2. multi-select stays open ------------------------------------------
test('CL-UX-04 E2E-5: tapping two subjects keeps the menu open, both lit', async () => {
  const {page} = await openPage();
  const info0 = await cardInfo(page, BALI);
  const [first, second] = info0.rows.filter(r => !r.bulk).slice(0, 2).map(r => r.name);
  assert.ok(first && second, `two distinct subject rows available (${first}, ${second})`);
  await clickRow(page, BALI, first);
  let info = await cardInfo(page, BALI);
  assert.equal(info.menuHidden, false, 'the menu is still open after the first toggle');
  assert.equal(info.expanded, 'true', 'aria-expanded still true');

  await clickRow(page, BALI, second);
  info = await cardInfo(page, BALI);
  assert.equal(info.menuHidden, false, 'the menu survives the second toggle too');
  assert.equal(info.expanded, 'true');
  assert.deepEqual(litSubjects(info).sort(), [first, second].sort(), 'both rows lit');
  assert.equal(await openMenus(page), 1, 'still exactly one open menu');
  await page.close();
});

// ---- 3. a legacy place-level rule lights no subject row ------------------
test('CL-UX-04 E2E-2: an existing place-level rule lights no subject row', async () => {
  const {page, api, warnings} = await openPage([
    {id: 'r_legacy', place_id: BALI, opportunity_id: null, custom_conditions: null, channel: 'push', enabled: 1},
  ]);
  const info = await cardInfo(page, BALI);
  assert.deepEqual(litSubjects(info), [], 'no subject row inherits the place-level rule');
  // the spot-level bell and the bulk aggregate carry it — nowhere else
  assert.equal(info.triggerOn, true, 'the spot bell reflects its own spot rule');
  assert.equal(info.rows.find(r => r.bulk).lit, true, 'a place-level rule counts as all-subjects for 全部題材');
  // surfaced once, with the ops purge path, never deleted client-side
  const notice = await page.evaluate(() => {
    const n = document.querySelector('.rem-notice');
    return n && !n.hidden ? n.textContent : '';
  });
  assert.match(notice, /ops\/notify_rules_repair\.py --legacy-place-level --apply/, 'the notice offers the purge command');
  assert.ok(warnings.some(w => w.indexOf('legacy place-level notify rule') >= 0), 'console.warn names the pollution');
  // other spots stay dark
  const other = await cardInfo(page, SECOND);
  assert.equal(other.rows.filter(r => r.lit).length, 0, 'no other spot lights');
  assert.equal(other.triggerOn, false);
  // …and the bulk toggle is the user's own way out: it removes the legacy rule
  // (never silently, never by the load path) and writes no new place-level rule.
  await clickRow(page, BALI, BULK);
  const off = await cardInfo(page, BALI);
  assert.deepEqual(litSubjects(off), [], 'bulk off leaves every subject dark');
  assert.equal(off.rows.find(r => r.bulk).lit, false, `${BULK} is off`);
  assert.equal(off.triggerOn, false, 'the spot bell goes dark with its rule gone');
  assert.deepEqual(api.deletes, ['r_legacy'], 'the legacy rule was removed through DELETE');
  assert.equal(api.rules.length, 0, 'no rule is left behind');
  assert.equal(api.posts.length, 0, 'turning bulk OFF never creates a rule');
  await page.close();
});

// ---- 4. single active menu ----------------------------------------------
test('CL-UX-04 E2E-3: opening a second card bell closes the first', async () => {
  const {page} = await openPage();
  // CL-UX-04: 不厭亭 is not necessarily rendered (or visible) on the current
  // snapshot; take the first OTHER card that actually carries a bell.
  const SECOND_ID = await page.evaluate((bali) => {
    for (const c of document.querySelectorAll('.card[data-place-id]')) {
      if (c.dataset.placeId !== bali && c.querySelector('.cl-bell-btn')) return c.dataset.placeId;
    }
    return null;
  }, BALI);
  assert.ok(SECOND_ID, 'a second card with a bell is rendered');
  await openMenu(page, BALI);
  assert.equal(await openMenus(page), 1);
  await openMenu(page, SECOND_ID);
  assert.equal(await openMenus(page), 1, 'exactly one open menu site-wide');
  const bali = await cardInfo(page, BALI);
  assert.equal(bali.menuHidden, true, "八里左岸's menu closed");
  assert.equal(bali.expanded, 'false', 'its aria-expanded went back to false');
  const second = await cardInfo(page, SECOND_ID);
  assert.equal(second.menuHidden, false, "不厭亭's menu is the open one");
  assert.equal(second.expanded, 'true');
  await page.close();
});

// ---- 5. click outside + ESC ---------------------------------------------
test('CL-UX-04 E2E-4: background click and ESC both close the menu (ESC refocuses)', async () => {
  const {page} = await openPage();
  await openMenu(page, BALI);
  // a real click on the page background (top-left of the header strip)
  const point = await page.evaluate(() => {
    for (let y = 6; y < 400; y += 12) {
      for (let x = 6; x < 300; x += 12) {
        const el = document.elementFromPoint(x, y);
        if (el && !el.closest('.cl-bell-wrap') && !el.closest('a,button,input,select')) return {x, y};
      }
    }
    return {x: 5, y: 5};
  });
  await page.mouse.click(point.x, point.y);
  await page.waitForTimeout(200);
  assert.equal(await openMenus(page), 0, 'a background click closes the menu');
  assert.equal((await cardInfo(page, BALI)).expanded, 'false');

  // ESC closes and returns focus to that card's trigger
  await openMenu(page, BALI);
  assert.equal(await openMenus(page), 1);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(200);
  assert.equal(await openMenus(page), 0, 'ESC closes the menu');
  const after = await cardInfo(page, BALI);
  assert.equal(after.expanded, 'false', 'aria-expanded tracks the close');
  assert.equal(after.focused, true, 'focus is back on that card bell trigger');
  await page.close();
});

// ---- 6. one controller, not one listener per card ------------------------
test('CL-UX-04 source: the popover is ONE document-level controller', async () => {
  const appJs = await readFile(resolve(root, 'assets/app.js'), 'utf8');
  assert.match(appJs, /CL-UX-04 BELL POPOVER/, 'the controller block exists');
  const block = appJs.slice(appJs.indexOf('// CL-UX-04 BELL POPOVER'),
                            appJs.indexOf('// CL-UX-04 BELL POPOVER END'));
  assert.ok(block.length > 200, 'the controller block is bounded');
  // no per-card menu handler survived (it closed the menu on every row tap)
  assert.doesNotMatch(appJs, /clBellMenu\.addEventListener\('click'/, 'the per-card "close on any menu click" handler is gone');
  assert.doesNotMatch(appJs, /clBellTrigger\.onclick=/, 'the per-card trigger handler is gone');
  // exactly one document listener for clicks and one for ESC — inside the block,
  // so any number of cards can exist without another listener
  assert.equal((block.match(/document\.addEventListener\('click',e=>\{/g) || []).length, 1,
    'one delegated click listener');
  assert.equal((block.match(/document\.addEventListener\('keydown'/g) || []).length, 1,
    'one delegated keydown listener');
  assert.match(block, /if\(e\.key!=='Escape'/, 'ESC is handled');
  assert.match(block, /trig\.setAttribute\('aria-expanded',open\?'true':'false'\)/, 'aria-expanded is driven by the single setter');
  assert.match(block, /if\(inside&&clBellOpenWrap\.contains\(inside\)\)return; \/\/ multi-select stays open/,
    'a click inside the open menu does not close it');
  assert.match(block, /clBellWrapSet\(clBellOpenWrap,false\)/, 'opening one menu closes the other');
  assert.match(block, /trig\.focus\(/, 'ESC returns focus to the trigger');
  // the client never deletes a legacy rule on its own
  const client = await readFile(resolve(root, 'assets/reminders-client.js'), 'utf8');
  assert.doesNotMatch(client, /deleteRule\([^)]*legacy/i, 'legacy rules are surfaced, never silently deleted');
  assert.match(client, /--legacy-place-level --apply/, 'the notice names the opt-in purge command');
  assert.match(client, /legacyPlaceRules: legacyPlaceRules/, 'the detection is testable');
});
