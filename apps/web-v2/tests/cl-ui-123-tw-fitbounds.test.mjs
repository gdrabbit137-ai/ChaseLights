// CL-UI-123 — region=tw default camera is a fitBounds over the derived island
// box (six coverage points + 8% margin per side), with layout-aware padding.
//
// These are GEOMETRY assertions on the live MapLibre map object — no
// screenshots. For each viewport the test:
//   1. loads /weather-map?region=tw, waits for the map to reach 'idle';
//   2. asserts map.getBounds() CONTAINS 鵝鑾鼻 / 富貴角 / 澎湖 / 金門 / 馬祖 /
//      蘭嶼 (small epsilon) and prints the measured bounds;
//   3. asserts every point projects to >=2.5% and <=97.5% of the canvas on both
//      axes (a point exactly on the boundary is a FAIL) and prints the margins;
//   4. pans far away, presses 「重設視角」 (#reset-view) and asserts the SAME
//      covering set + margins come back, and that the bounds match the
//      first-paint bounds.
//
// Run:
//   PLAYWRIGHT_MODULE=<repo>/.ci/tooling/node_modules/playwright/index.js \
//   CHROMIUM_EXECUTABLE=<chrome> \
//   node --test apps/web-v2/tests/cl-ui-123-tw-fitbounds.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const WEB = resolve(HERE, '..', '..', '..');

// A directory path is valid for require() but NOT for ESM import; accept either
// spelling from PLAYWRIGHT_MODULE (CI exports the package root).
const resolvePwPath=(v)=>!v?v:(/\.(c)?js$/.test(v)?v:join(v,'index.js'));
const PLAYWRIGHT = resolvePwPath(process.env.PLAYWRIGHT_MODULE)
  || join(WEB, '.ci', 'tooling', 'node_modules', 'playwright', 'index.js');
const CHROMIUM = process.env.CHROMIUM_EXECUTABLE
  || process.env.CHROME_PATH
  || (process.platform === 'win32' ? 'C:/Program Files/Google/Chrome/Application/chrome.exe' : '/usr/bin/chromium');

// Coverage set (owner refinement): all six points must be visible with margin.
const POINTS = [
  { name: '鵝鑾鼻', lat: 21.90, lon: 120.85 },
  { name: '富貴角', lat: 25.30, lon: 121.53 },
  { name: '澎湖', lat: 23.57, lon: 119.58 },
  { name: '金門', lat: 24.44, lon: 118.37 },
  { name: '馬祖', lat: 26.16, lon: 119.95 },
  { name: '蘭嶼', lat: 22.05, lon: 121.55 }
];
const EPS = 1e-6;            // degrees — "contains" tolerance
const MIN_MARGIN = 0.025;    // 2.5% of the canvas on every side

const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.png': 'image/png',
  '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.ico': 'image/x-icon'
};

// A tiny self-contained basemap style: the camera geometry must not depend on
// a third-party tile CDN being reachable/current during the test run.
const TINY_STYLE = {
  version: 8,
  sources: {},
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#0b1220' } }]
};

let server, baseURL, browser, ready;

async function boot() {
  if (ready) return ready;
  ready = (async () => {
    server = createServer(async (req, res) => {
      try {
        const url = new URL(req.url, 'http://127.0.0.1');
        let rel = decodeURIComponent(url.pathname);
        if (rel === '/' ) rel = '/index.html';
        if (rel === '/weather-map') rel = '/weather-map.html';
        const file = normalize(join(WEB, rel));
        if (!file.startsWith(WEB + sep) && file !== WEB) { res.writeHead(403); res.end(); return; }
        const info = await stat(file).catch(() => null);
        if (!info || !info.isFile()) { res.writeHead(404); res.end('not found'); return; }
        const body = await readFile(file);
        res.writeHead(200, {
          'content-type': MIME[extname(file).toLowerCase()] || 'application/octet-stream',
          'cache-control': 'no-store',
          'access-control-allow-origin': '*'
        });
        res.end(body);
      } catch (err) {
        res.writeHead(500); res.end(String(err));
      }
    });
    await new Promise((r) => server.listen(0, '127.0.0.1', r));
    baseURL = `http://127.0.0.1:${server.address().port}`;
    const pw = await import(pathToFileURL(PLAYWRIGHT).href);
    const chromium = pw.chromium || (pw.default && pw.default.chromium);
    assert.ok(chromium, `chromium not found in ${PLAYWRIGHT}`);
    browser = await chromium.launch({
      executablePath: CHROMIUM,
      args:['--lang=zh-TW','--accept-lang=zh-TW', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--disable-gpu-sandbox', '--no-sandbox']
    });
  })();
  return ready;
}

const PROBE = () => {
  const map = window.__weatherGridMap;
  if (!map) return { ok: false, reason: 'no __weatherGridMap' };
  const b = map.getBounds();
  const host = document.getElementById('weather-basemap');
  const rect = host.getBoundingClientRect();
  return {
    ok: true,
    zoom: map.getZoom(),
    width: rect.width,
    height: rect.height,
    bounds: { west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() },
    projected: window.__CL123_POINTS.map((p) => {
      const xy = map.project([p.lon, p.lat]);
      return {
        name: p.name, lat: p.lat, lon: p.lon,
        x: xy.x, y: xy.y,
        xFrac: xy.x / rect.width, yFrac: xy.y / rect.height
      };
    })
  };
};

function fmtBounds(b) {
  return `W${b.west.toFixed(4)} S${b.south.toFixed(4)} E${b.east.toFixed(4)} N${b.north.toFixed(4)}`;
}

function assertCovered(probe, label) {
  assert.ok(probe.ok, `${label}: live map object present (${probe.reason || ''})`);
  const b = probe.bounds;
  for (const p of POINTS) {
    assert.ok(p.lon >= b.west - EPS && p.lon <= b.east + EPS
      && p.lat >= b.south - EPS && p.lat <= b.north + EPS,
      `${label}: ${p.name} (${p.lat}, ${p.lon}) must be inside bounds ${fmtBounds(b)}`);
  }
  const margins = probe.projected.map((p) =>
    `${p.name} x=${(p.xFrac * 100).toFixed(1)}% y=${(p.yFrac * 100).toFixed(1)}%`);
  for (const p of probe.projected) {
    assert.ok(p.xFrac >= MIN_MARGIN && p.xFrac <= 1 - MIN_MARGIN,
      `${label}: ${p.name} must clear the left/right edge by >=${MIN_MARGIN * 100}% — ` +
      `bounds ${fmtBounds(b)} gives ${margins.join(' | ')}`);
    assert.ok(p.yFrac >= MIN_MARGIN && p.yFrac <= 1 - MIN_MARGIN,
      `${label}: ${p.name} must clear the top/bottom edge by >=${MIN_MARGIN * 100}% — ` +
      `bounds ${fmtBounds(b)} gives ${margins.join(' | ')}`);
  }
  return margins;
}

async function openTw(width, height) {
  await boot();
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.route('https://tiles.openfreemap.org/**', (route) => {
    if (route.request().url().includes('/styles/')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(TINY_STYLE) });
    }
    return route.fulfill({ status: 204, body: '' });
  });
  await page.addInitScript((points) => { window.__CL123_POINTS = points; }, POINTS);
  await page.goto(`${baseURL}/weather-map?region=tw`, { waitUntil: 'domcontentloaded' });
  // Wait for the live map, then for 'idle' (basemap style + camera settled).
  await page.waitForFunction(() => !!window.__weatherGridMap, null, { timeout: 45000 });
  await page.evaluate(() => new Promise((resolve) => {
    const map = window.__weatherGridMap;
    let done = false;
    const finish = () => { if (!done) { done = true; resolve(true); } };
    if (map.loaded()) return finish();
    map.once('idle', finish);
    setTimeout(finish, 20000);
  }));
  // Let the region camera land (load handler runs right after 'load').
  await page.waitForFunction(() => {
    const map = window.__weatherGridMap;
    return !!(map && map.isStyleLoaded && map.isStyleLoaded());
  }, null, { timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(400);
  return { page, context, errors };
}

for (const [width, height] of [[1440, 900], [393, 852]]) {
  test(`CL-UI-123 ${width}×${height}: region=tw first paint covers all six islands with margin`, async () => {
    const { page, context, errors } = await openTw(width, height);
    try {
      const first = await page.evaluate(PROBE);
      assertCovered(first, `${width}×${height} first paint`);
      const b = first.bounds;
      assert.ok(b.east - b.west > 3.0, `tw view must span the island group, got ${b.east - b.west}`);
      assert.ok(b.north - b.south > 4.0, `tw view must span N-S, got ${b.north - b.south}`);
      assert.equal(errors.length, 0, `no page errors: ${errors.join(' | ')}`);

      // ── reset path: pan far away, then 「重設視角」 ──
      await page.evaluate(() => {
        const map = window.__weatherGridMap;
        map.jumpTo({ center: [96.0, 8.0], zoom: 3.2 });
      });
      await page.waitForTimeout(300);
      const away = await page.evaluate(PROBE);
      assert.ok(away.bounds.west < 110 || away.bounds.north < 15,
        `the camera really left Taiwan (${fmtBounds(away.bounds)})`);

      await page.click('#reset-view');
      await page.evaluate(() => new Promise((resolve) => {
        const map = window.__weatherGridMap;
        let done = false;
        const finish = () => { if (!done) { done = true; resolve(true); } };
        map.once('idle', finish);
        setTimeout(finish, 8000);
      }));
      await page.waitForTimeout(700);
      const after = await page.evaluate(PROBE);
      const margins = assertCovered(after, `${width}×${height} after 重設視角`);
      const near = (a, c) => Math.abs(a - c) < 5e-3;
      assert.ok(near(after.bounds.west, b.west) && near(after.bounds.east, b.east)
        && near(after.bounds.south, b.south) && near(after.bounds.north, b.north),
        `重設視角 must restore the first-paint bounds — first ${fmtBounds(b)}, after ${fmtBounds(after.bounds)}`);
      console.log(`# ${width}×${height} first paint ${fmtBounds(b)} z=${first.zoom.toFixed(2)} ` +
        `(map ${first.width}x${first.height}) | margins ${margins.join(' | ')}`);
      console.log(`# ${width}×${height} after reset ${fmtBounds(after.bounds)} z=${after.zoom.toFixed(2)}`);

      // ── CL-UI-123 (2): a layout change must re-fit, never re-clip ──
      // Rotate the phone (393×852 → 844×390): the padding is measured from the
      // live layout, so the same covering set + margins must survive the turn.
      if (width === 393) {
        await page.setViewportSize({ width: 844, height: 390 });
        await page.waitForTimeout(900);
        const rotated = await page.evaluate(PROBE);
        const rotMargins = assertCovered(rotated, '393×852 rotated to 844×390');
        console.log(`# rotated 844×390 ${fmtBounds(rotated.bounds)} z=${rotated.zoom.toFixed(2)} ` +
          `| margins ${rotMargins.join(' | ')}`);
      }
    } finally {
      await context.close();
    }
  });
}

test('CL-UI-123 browser teardown', async () => {
  if (browser) await browser.close().catch(() => {});
  if (server) await new Promise((r) => server.close(r));
});
