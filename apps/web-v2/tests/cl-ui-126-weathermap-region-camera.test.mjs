// CL-UI-126 (owner report): weather-map?region=tw opened zoomed out over all of
// East Asia. A region entry now lands on that region's own opening camera —
// applied ONLY while the URL carries no explicit camera (?focus= lat,lon,zoom
// or ?spot=), so deep links keep owning the camera exactly as before.
//
// CL-UI-123 (owner report, supersedes the CL-UI-126 tw camera): the tw entry
// used 23.7N/120.96E zoom 7.5, which clipped 富貴角/鵝鑾鼻 and left 澎湖/金門/
// 馬祖 off-screen. tw is now a BOUNDS camera — fitBounds([[118.1,21.8],
// [122.1,26.4]]) with layout-aware padding — while jp/us/ak/hi keep their
// documented centre+zoom cameras unchanged.
//
// Run: node --test apps/web-v2/tests/cl-ui-126-weathermap-region-camera.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const WEB = join(HERE, '..', '..', '..');
const MAP_JS = readFileSync(join(WEB, 'assets', 'weather-map.js'), 'utf8');

const grab = (start, end) => {
  const a = MAP_JS.indexOf(start);
  assert.ok(a !== -1, `slice start not found: ${start}`);
  const b = MAP_JS.indexOf(end, a);
  assert.ok(b !== -1, `slice end not found: ${end}`);
  return MAP_JS.slice(a, b);
};

const src = [
  grab('const TW_COVERAGE_POINTS = [', 'function applyRegionDefaultCamera('),
  grab('function applyRegionDefaultCamera(', 'const state = {')
].join('\n');
// eslint-disable-next-line no-new-func
const make = new Function('window', 'state', `${src}\nreturn {REGION_CAMERA_DEFAULTS,regionCameraDefault,urlHasExplicitCamera,applyRegionDefaultCamera};`);

function harness(search, region, { mapReady = true } = {}) {
  const calls = [];
  const fakeWindow = {
    location: { search },
    matchMedia: () => ({ matches: false }),
    WeatherMapDeepLink: {
      focusBboxFromCamera(lat, lon, zoom) {
        const dLat = 180 / Math.pow(2, zoom);
        const dLon = 360 / Math.pow(2, zoom);
        return { leftlon: lon - dLon, rightlon: lon + dLon, bottomlat: lat - dLat, toplat: lat + dLat, zoom };
      }
    },
    WeatherMapRegions: { normalizeBbox: (b) => (b ? { ...b } : null) }
  };
  const state = {
    region, mapReady, view: null, regionHomeCamera: null,
    map: {
      jumpTo(o) { calls.push({ kind: 'jumpTo', ...o }); },
      fitBounds(bounds, options) { calls.push({ kind: 'fitBounds', bounds, options }); },
      getCenter() { return { lng: 120.96, lat: 23.7 }; },
      getZoom() { return 7; }
    }
  };
  const api = make(fakeWindow, state);
  return { api, state, calls };
}

const EXPECTED = {
  jp: { center: [36.2, 138.2], zoom: 6 },
  us: { center: [39, -98], zoom: 3.5 },
  ak: { center: [64, -152], zoom: 3.5 },
  hi: { center: [20.7, -156.3], zoom: 6.5 }
};

// CL-UI-123 (owner refinement): the tw box is derived from the six coverage
// points and expanded 8% per side on each axis, so every island sits clear of
// the frame edge. Recomputed here independently of the runtime.
const TW_POINTS = [
  [21.90, 120.85], // 鵝鑾鼻
  [25.30, 121.53], // 富貴角
  [23.57, 119.58], // 澎湖
  [24.44, 118.37], // 金門
  [26.16, 119.95], // 馬祖
  [22.05, 121.55]  // 蘭嶼
];
const TW_WANT = (() => {
  const lats = TW_POINTS.map((p) => p[0]);
  const lons = TW_POINTS.map((p) => p[1]);
  const south = Math.min(...lats), north = Math.max(...lats);
  const west = Math.min(...lons), east = Math.max(...lons);
  const padLat = (north - south) * 0.08, padLon = (east - west) * 0.08;
  const r = (v) => Math.round(v * 1e4) / 1e4;
  return [[r(west - padLon), r(south - padLat)], [r(east + padLon), r(north + padLat)]];
})();

test('CL-UI-126/123 (1): every region carries its documented opening camera', () => {
  const { api } = harness('', 'tw');
  const tw = api.regionCameraDefault('tw');
  assert.deepEqual(tw.bounds, TW_WANT,
    'tw is a bounds camera derived from 鵝鑾鼻/富貴角/澎湖/金門/馬祖/蘭嶼 + 8% margin');
  assert.ok(tw.bounds[0][0] < Math.min(...TW_POINTS.map((p) => p[1])), 'west of 金門 with margin');
  assert.ok(tw.bounds[1][1] > Math.max(...TW_POINTS.map((p) => p[0])), 'north of 馬祖 with margin');
  assert.equal(tw.center, undefined, 'tw no longer carries a centre+zoom camera');
  for (const [region, want] of Object.entries(EXPECTED)) {
    const cam = api.regionCameraDefault(region);
    assert.ok(cam, `${region} has a default camera`);
    assert.deepEqual(cam.center, want.center, `${region} centre`);
    assert.equal(cam.zoom, want.zoom, `${region} zoom`);
  }
  assert.equal(api.regionCameraDefault('zz'), null, 'unknown region → no camera default');
});

test('CL-UI-123 (2): region=tw fits the island box instead of centring at zoom 7.5', () => {
  const { api, calls, state } = harness('?region=tw', 'tw');
  assert.equal(api.applyRegionDefaultCamera(), true);
  assert.equal(calls.length, 1, 'the camera is repositioned once');
  assert.equal(calls[0].kind, 'fitBounds', 'tw lands through fitBounds, not jumpTo');
  assert.deepEqual(calls[0].bounds, TW_WANT, 'the derived tw coverage box, [lng, lat]');
  // Padding is layout-derived: the bottom band always reserves the timeline,
  // the right margin grows by the side-panel width when the panel is visible.
  assert.equal(calls[0].options.padding.bottom, 80, 'the timeline band is always reserved');
  assert.ok(calls[0].options.padding.right >= 28, 'a right margin is always present');
  assert.equal(calls[0].options.maxZoom, 9, 'bounds cameras stay capped (no over-zoom into the Strait)');
  assert.ok(state.view, 'state.view mirrors the camera so the canvas fallback agrees');
  assert.equal(state.view.leftlon, TW_WANT[0][0]);
  assert.equal(state.view.toplat, TW_WANT[1][1]);
});

test('CL-UI-126 (3): each non-tw region applies its own centre+zoom camera', () => {
  for (const [region, want] of Object.entries(EXPECTED)) {
    const { api, calls } = harness(`?region=${region}`, region);
    assert.equal(api.applyRegionDefaultCamera(), true, `${region} applied`);
    assert.equal(calls[0].kind, 'jumpTo', `${region} keeps the jumpTo camera`);
    assert.deepEqual(calls[0].center, [want.center[1], want.center[0]], `${region} centre (lng, lat)`);
    assert.equal(calls[0].zoom, want.zoom, `${region} zoom`);
  }
});

test('CL-UI-126 (4): an explicit ?focus= camera is never overridden', () => {
  const { api, calls } = harness('?region=tw&focus=24.1,121.2,9', 'tw');
  assert.equal(api.urlHasExplicitCamera(), true);
  assert.equal(api.applyRegionDefaultCamera(), false);
  assert.equal(calls.length, 0, 'no jumpTo when the URL names a camera');
});

test('CL-UI-126 (5): a ?spot= deep link keeps its own camera', () => {
  const { api, calls } = harness('?region=tw&spot=tw-036', 'tw');
  assert.equal(api.applyRegionDefaultCamera(), false);
  assert.equal(calls.length, 0);
});

test('CL-UI-126 (6): the canvas fallback gets the same camera through state.view', () => {
  const { api, state, calls } = harness('', 'jp', { mapReady: false });
  assert.equal(api.applyRegionDefaultCamera(), true);
  assert.equal(calls.length, 0, 'no map to jump');
  assert.ok(state.view && Math.abs((state.view.bottomlat + state.view.toplat) / 2 - 36.2) < 0.001,
    'the fallback view is centred on Japan');
});

test('CL-UI-126 (7): the hook runs after the region fit in the basemap load handler', () => {
  const load = grab("map.on('load',()=>{", 'map.on(\'styledata\'');
  const fit = load.indexOf('applyCameraLimits({preserveCamera:true})');
  const apply = load.indexOf('applyRegionDefaultCamera()');
  assert.ok(fit > 0 && apply > fit, 'the default camera lands after the bbox fit');
  const fallback = grab('function showWebglFallback()', 'async function initBasemap()');
  assert.ok(fallback.indexOf('applyRegionDefaultCamera()') > 0,
    'the WebGL fallback path mirrors the same camera');
});
