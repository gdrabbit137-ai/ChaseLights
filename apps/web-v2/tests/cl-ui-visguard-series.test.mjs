// CL-VIS-SERIES UI contract: an hour whose visibility jumps against its
// neighbours (mixed best_match / gfs_seamless stitching) must be presented as
// an INDICATIVE value — 「~27.3 km」 with a tooltip — and must not support the
// strong 「目前起霧」 or ✦大氣極澄澈 claims.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const appSource = readFileSync(new URL('../../../assets/app.js', import.meta.url), 'utf8');

const grab = (start, end) => {
  const i = appSource.indexOf(start);
  assert.ok(i >= 0, `slice start not found: ${start}`);
  const j = appSource.indexOf(end, i + start.length);
  assert.ok(j > i, `slice end not found: ${end}`);
  return appSource.slice(i, j);
};

const api = new Function([
  "const VIS_GFS_CEILING_KM=24;",
  "const d=()=>({vis_cap:'（資料上限）',tip_vis:'tip',clui_vis_unstable_tip:'鄰時能見度落差大，可能為資料拼接；此數值僅供參考'});",
  "const esc=s=>String(s==null?'':s).replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]));",
  grab('function visibilityText', 'function visCellHtml'),
  grab('function visCellHtml', '// ===== CL-UI-124'),
  grab('function clui115NowFog', 'function clui115NowHourLabel'),
  'return {visibilityText,visCellHtml,clui115NowFog};',
].join('\n'))();

test('CL-VIS-SERIES UI (1): unstable hours carry the ~ mark and the tooltip', () => {
  assert.match(api.visibilityText(27.3, 'best_match', true), /^~27\.3 km$/);
  assert.equal(api.visibilityText(27.3, 'best_match', false), '27.3 km');
  const html = api.visCellHtml(27.3, 'best_match', true);
  assert.match(html, /~27\.3 km/);
  assert.match(html, /data-vis-unstable="1"/);
  assert.match(html, /title="鄰時能見度落差大/);
  assert.doesNotMatch(api.visCellHtml(27.3, 'best_match', false), /data-vis-unstable/);
});

test('CL-VIS-SERIES UI (2): the cap label still wins for a capped leg', () => {
  const capped = api.visCellHtml(30, 'gfs_seamless', false);
  assert.match(capped, /≥ 24 km/);
});

test('CL-VIS-SERIES UI (3): an unstable hour can never claim 「目前起霧」', () => {
  const foggy = { weather_code: 45, visibility: 0.6, relative_humidity_2m: 97 };
  assert.equal(api.clui115NowFog(foggy), 'fog');
  assert.equal(api.clui115NowFog({ ...foggy, visibility_unstable: true }), 'marginal',
    'the sawtooth degrades the strong fog claim to the forecast wording');
  // Today a code 45 hour still reads 'fog' regardless of vis/RH; tightening
  // that is ticket 1 (fog-verbatim), not this series guard.
  assert.equal(api.clui115NowFog({ weather_code: 45, visibility: 5, relative_humidity_2m: 70 }), 'fog');
});

test('CL-VIS-SERIES UI (4): the ✦ exceptionally-clear badge is withheld', () => {
  const badge = grab('function clui124BadgeHtml', 'function ');
  assert.match(badge, /row\.visibility_unstable/);
});
