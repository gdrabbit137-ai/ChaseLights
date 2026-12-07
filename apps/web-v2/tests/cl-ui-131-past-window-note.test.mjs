// CL-E2E-131 (4): a subject row whose daily windows have ALL ENDED must state
// 「今日時段已過」 on that row instead of silently advertising a past window.
// The row tail is computed only when TODAY is the selected day; a future day's
// window never gets the "passed" mark.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const app = readFileSync(new URL('../../../assets/app.js', import.meta.url), 'utf8');
const css = readFileSync(new URL('../../../assets/app.css', import.meta.url), 'utf8');

test('CL-E2E-131 (4): the row renders the past tail in its own span', () => {
  const row = app.slice(app.indexOf('function clSubjectRowLine'), app.indexOf('function clTierRowLine'));
  assert.match(row, /opts\.pastNote/, 'the row reads a pastNote option');
  assert.match(row, /cl-subject-past/, 'the tail has its own span class');
  assert.match(row, /<span class="cl-subject-past">/);
  assert.match(css, /\.cl-subject-row \.cl-subject-past\{/, 'the tail is styled inline, dim, same row');
});

test('CL-E2E-131 (4): only a TODAY card computes the past note', () => {
  // The today-gate must live INSIDE the row arrow: clui121SelectedDate is a
  // `const` declared further down the same scope, so touching it at set-up time
  // is a TDZ throw that aborts the whole card render (c3fda944b3 did exactly
  // that on CI). Evaluated at template time, the reference is safe.
  assert.match(app, /pastNote:clui121SelectedDate\?''\:clui121PastNoteFor\(entry,spot\.timezone,Date\.now\(\)\)/);
  assert.ok(app.lastIndexOf('const clui121SelectedDate') > app.indexOf('pastNote:clui121SelectedDate'), 'arrow runs after the declaration');
  assert.match(app, /pastNote:clui121SelectedDate\?''\:clui121PastNoteFor\(entry,spot\.timezone,Date\.now\(\)\)/);
});

test('CL-E2E-131 (4): the helper compares the LATEST end against the place-local now', () => {
  const fn = app.slice(app.indexOf('function clui121PastNoteFor'), app.indexOf('const CLUI45_ASTRO_NAME_RE'));
  assert.match(fn, /clui115LocalParts\(tz,nowMs\)/, 'place-local clock, never the device clock');
  assert.match(fn, /Math\.max\(\.\.\.ends\)>now\.minutes/, 'only when every window already ended');
  assert.match(fn, /d\(\)\.clui121_past_today/, 'uses the shipped 「今日時段已過」 copy');
});

test('CL-E2E-131 (6): visibility is only required when the chip publishes one', () => {
  const sweep = readFileSync(new URL('./cl-e2e-131-semantic-sweep.test.mjs', import.meta.url), 'utf8');
  assert.match(sweep, /if \(chip\.icons\.includes\('visibility'\) \|\| \/能見度\/\.test\(txt\)\)/, 'now/day chips');
  assert.match(sweep, /if \(chip\.icons\.includes\('visibility'\) \|\| \/能見度\/\.test\(chip\.text\)\)/, 'card chip sample');
  assert.match(sweep, /a published visibility reading carries its km value/);
});
