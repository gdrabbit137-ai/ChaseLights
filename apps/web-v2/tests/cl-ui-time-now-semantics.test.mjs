// CL-UI-TIME — the card and the page header must date themselves from the
// artifact they are actually painting, never from the device clock alone.
//
// Owner report (2026-12-05, tw-005 大稻埕碼頭): the page header read 「最後更新
// 10:50」 while the card showed 16:00 values and the live camera a 17:5x sunset.
// Root cause: the header was stamped from tw_weather.json's updated_at (3-hour
// legacy summary) while the now row came from the 6-hourly sidecar, and the
// day-over line applied the DEVICE's "today" to a >1 h old artifact.
//
// This suite pins the three rules:
//   1) clui117LatestArtifactStamp() returns the NEWEST stamp the page paints
//      (legacy summary / now sidecar / evaluation bundle), invalid stamps
//      ignored;
//   2) updateHeader() and the snapshot restore path both format that helper's
//      value (not currentData.updated_at directly);
//   3) a >1 h old row is labelled 「HH:MM 預報」 + 「資料 HH:MM」 (already
//      asserted in the CL-UI-115 harness) and v2NoWindowLine refuses the
//      device-clock day verdict (asserted in CL-UI-126). Here we pin the
//      helper itself plus the CSS/i18n surface.
//
// Run: node --test apps/web-v2/tests/cl-ui-time-now-semantics.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const APP = readFileSync(new URL('../../../assets/app.js', import.meta.url), 'utf8');
const CSS = readFileSync(new URL('../../../assets/app.css', import.meta.url), 'utf8');

function grab(start, end) {
  const a = APP.indexOf(start);
  assert.ok(a >= 0, `slice start missing: ${start}`);
  const b = APP.indexOf(end, a);
  assert.ok(b > a, `slice end missing: ${end}`);
  return APP.slice(a, b);
}

const helperBody = grab('function clui117LatestArtifactStamp()', 'function clui117BundleStamp(');
const stampFactory = new Function(
  'currentData', 'clui117Sidecar', 'v2EvalBundle',
  `${helperBody}\nreturn clui117LatestArtifactStamp;`
);

test('CL-UI-TIME (1): the header stamp is the NEWEST artifact the page paints', () => {
  const fn = stampFactory(
    {updated_at: '2026-12-05T02:50:18Z'},
    {generated_at: '2026-12-05T08:23:10Z'},
    {generated_at: '2026-12-05T08:28:49Z'}
  );
  assert.equal(fn(), '2026-12-05T08:28:49Z', 'the bundle stamp wins when newest');
  const sidecarWins = stampFactory(
    {updated_at: '2026-12-05T02:50:18Z'},
    {generated_at: '2026-12-05T09:10:00Z'},
    {generated_at: '2026-12-05T08:28:49Z'}
  );
  assert.equal(sidecarWins(), '2026-12-05T09:10:00Z');
  const legacyOnly = stampFactory({updated_at: '2026-12-05T02:50:18Z'}, null, null);
  assert.equal(legacyOnly(), '2026-12-05T02:50:18Z', 'falls back to the legacy summary');
  const invalidIgnored = stampFactory({updated_at: 'not-a-date'}, {generated_at: '2026-12-05T08:23:10Z'}, {});
  assert.equal(invalidIgnored(), '2026-12-05T08:23:10Z', 'unparseable stamps are not evidence');
});

test('CL-UI-TIME (2): both header writers format the helper, not currentData.updated_at', () => {
  const header = grab('function updateHeader()', 'function renderSubNav()');
  assert.match(header, /clui117LatestArtifactStamp\(\)\|\|currentData\.updated_at/,
    'the header prefers the newest artifact stamp');
  assert.match(APP, /formatUpdated\(clui117LatestArtifactStamp\(\)\|\|snapshot\.updated_at\)/,
    'the snapshot restore path uses the same helper');
});

test('CL-UI-TIME (3): CSS + i18n expose the forecast tense', () => {
  assert.match(CSS, /\.now-wx\.now-forecast/);
  assert.match(CSS, /\.now-gen\{/);
  for (const key of ['clui117_forecast', 'clui117_data_at', 'clui117_forecast_note']) {
    const hits = APP.split(`${key}:`).length - 1;
    assert.equal(hits, 3, `${key} exists in all three dictionaries (got ${hits})`);
  }
  const chip = grab('function clui115NowChipHtml(', 'function clui115NowSkewTier');
  assert.match(chip, /ageMs>3600000/, 'the one-hour forecast boundary lives in the renderer');
  assert.match(chip, /clui117_forecast/, 'the hour span carries the forecast word');
});
