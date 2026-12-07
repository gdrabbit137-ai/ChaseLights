// CL-FIX-CARD-FORECAST: the >1 h-old "now" chip is a FORECAST row, not a NOW
// pill. Two owner-visible defects this pins shut:
//   1. `border-style:dashed` without a width is a 3 px medium border in
//      currentColor — the chip read as a broken/heavy dashed box;
//   2. the shared `.metric-chip` pill is `height:22px; white-space:nowrap`, so
//      hour + weather + temp + visibility + 預報 + data stamp were crushed into
//      one clipped line at card widths.
// A fresh NOW chip and the stale (observation) chip must keep the original pill.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const css = readFileSync(new URL('../../../assets/app.css', import.meta.url), 'utf8');

const rule = (selector) => {
  const i = css.indexOf(selector);
  assert.ok(i >= 0, `rule not found: ${selector}`);
  const open = css.indexOf('{', i);
  const close = css.indexOf('}', open);
  return css.slice(i, close + 1);
};

test('CL-FIX-CARD-FORECAST: the forecast frame is a hairline dashed box', () => {
  const r = rule('.now-wx.now-forecast');
  assert.match(r, /border:\s*1px\s+dashed\s+var\(--cl-border-strong\)/,
    'an explicit 1px width/colour, never border-style alone (that is 3px currentColor)');
  assert.doesNotMatch(r, /border-style:\s*dashed\s*}/);
});

test('CL-FIX-CARD-FORECAST: the forecast chip may wrap instead of clipping', () => {
  const r = rule('.now-wx.now-forecast');
  assert.match(r, /height:\s*auto/);
  assert.match(r, /white-space:\s*normal/);
  assert.match(r, /flex-wrap:\s*wrap/);
  assert.match(r, /max-width:\s*100%/);
});

test('CL-FIX-CARD-FORECAST: fresh NOW and stale observation chips keep the pill', () => {
  assert.doesNotMatch(rule('.now-wx.now-stale'), /height:\s*auto/);
  assert.doesNotMatch(rule('.metric-chip'), /white-space:\s*normal/);
  assert.doesNotMatch(rule('.metric-chip'), /flex-wrap:\s*wrap/);
});
