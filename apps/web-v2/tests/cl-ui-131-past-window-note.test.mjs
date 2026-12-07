// CL-E2E-131 (4): a subject row whose daily windows have ALL ENDED must state
// 「今日時段已過」 on that row instead of silently advertising a past window.
//
// Two failure modes this pins against (both were shipped once and aborted the
// whole card list on CI):
//   * the today-gate read a `const` declared LATER in the same scope (TDZ throw);
//   * the helper judged only entry.window while the row prints entry.stamp.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const app = readFileSync(new URL('../../../assets/app.js', import.meta.url), 'utf8');
const css = readFileSync(new URL('../../../assets/app.css', import.meta.url), 'utf8');

test('CL-E2E-131 (4): the row paints the past tail in its own span', () => {
  const row = app.slice(app.indexOf('function clSubjectRowLine'), app.indexOf('function clTierRowLine'));
  assert.match(row, /opts\.pastNote/, 'the row reads a pastNote option');
  assert.match(row, /<span class="cl-subject-past">/, 'the tail has its own span');
  assert.match(css, /\.cl-subject-row \.cl-subject-past\{/, 'styled inline, same row');
});

test('CL-E2E-131 (4): the gate is bound before the row list is built', () => {
  const gate = app.indexOf('const clRowsAreToday=(()=>{');
  const rows = app.indexOf('const scEntries=(()=>{');
  assert.ok(gate > 0 && rows > gate, 'gate precedes the scEntries slice');
  // ... and only reaches identifiers that are already initialised: v2Best is
  // declared above, clui115LocalParts is a hoisted function declaration.
  assert.ok(app.indexOf('const v2Best=') < gate, 'v2Best bound before the gate');
  assert.ok(!/clRowsAreToday=\(\(\)=>\{[^}]*clui121SelectedDate/.test(app.slice(gate, rows)),
    'gate never touches the later-selected-date const');
});

test('CL-E2E-131 (4): the helper falls back to the stamp the row actually prints', () => {
  const fn = app.slice(app.indexOf('function clui121PastNoteFor'), app.indexOf('const CLUI45_ASTRO_NAME_RE'));
  assert.match(fn, /Array\.isArray\(entry\.window\)&&entry\.window\.length\)\?entry\.window:\[entry\.stamp\]/);
  assert.match(fn, /clui115LocalParts\(tz,nowMs\)/);
  assert.match(fn, /Math\.max\(\.\.\.ends\)>now\.minutes/);
  assert.match(fn, /d\(\)\.clui121_past_today/);
});

test('CL-E2E-131 (4): a future day never gets the tail', () => {
  assert.match(app, /pastNote:clRowsAreToday\?clui121PastNoteFor\(entry,spot\.timezone,Date\.now\(\)\):''/);
});

test('CL-E2E-131 (4): the hint line never repeats a subject the rows already show', () => {
  // The row tail says 「今日時段已過」; the CL-UI-121 hint used to list the same
  // subject again (藍調 今日時段已過 · 山景 今日時段已過) → duplicate copy.
  const hint = app.slice(app.indexOf('function clui121NoWindowRows'), app.indexOf('function clui121NoWindowHintHtml'));
  const pastBlock = hint.slice(hint.indexOf("kind:'past'") - 400, hint.indexOf("kind:'past'"));
  assert.match(pastBlock, /if\(listedGenres\.has\(r\.genre\)\|\|listedNames\.has\(r\.name\)\)continue;/,
    'a listed subject is skipped: its own row carries the state');
});
