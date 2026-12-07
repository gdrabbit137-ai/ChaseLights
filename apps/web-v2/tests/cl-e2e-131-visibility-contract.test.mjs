// CL-E2E-131 (6): a visibility reading, WHEN PUBLISHED, must carry its km value.
// A place whose served shard has no visibility/air fields honestly renders
// 「陰 · 22.7°C」 + WMO only — the sweep no longer demands an eye glyph in that
// case (it did, and went red on the honest render). The tier / WMO / temperature
// agreement between card and modal stays unconditional.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const sweep = readFileSync(new URL('./cl-e2e-131-semantic-sweep.test.mjs', import.meta.url), 'utf8');

test('CL-E2E-131 (6): now/day chips only demand a km value when one is published', () => {
  assert.match(sweep, /if \(chip\.icons\.includes\('visibility'\) \|\| \/能見度\/\.test\(txt\)\)/, 'now + day chips');
  assert.match(sweep, /if \(chip\.icons\.includes\('visibility'\) \|\| \/能見度\/\.test\(chip\.text\)\)/, 'card chip sample');
});

test('CL-E2E-131 (6): every published reading still carries its km value', () => {
  assert.match(sweep, /a published visibility reading carries its km value/);
  assert.ok(sweep.includes('能見度'), 'the labelled reading is still the documented shape');
});

test('CL-E2E-131 (6): the unconditional placeholder guard stays', () => {
  assert.match(sweep, /now chip has no placeholder value/);
  assert.match(sweep, /day chip has no placeholder value/);
});
