import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

// CL-DATA-18: the W2 canonical content commit now carries the AI-verified
// geometry/light-window records (owner ruling 2026-11-06: AI fact-check with
// source URL+date replaces human review). Original human-review bytes:
// 3682e14ec5ed7eb4b78d2b7a47d0b43c1b836c98 (git history).
// CL-INT-188: canonical evolved past the 2026-11-02 owner ruling (CL-DATA-72
// sunset T3 QUALITY / reflection wave, source-lock re-pin 19e936548);
// fixture+manifest re-anchored to the live canonical bytes per the
// CL-DATA-57/4becb13b2 pattern; the pre-wave bytes (2af08fb9/87d380a1)
// remain reachable through git history.
// 2026-12: manifest+pin follow the canonical commit that already carries the
// LF-normalized bytes (2b20ca9d77); the pre-normalization bytes remain
// reachable through git history.
export const W2_SHA = "2b20ca9d77006a2dfdde966a2af3fd2704a078a3";
export const fixtureDirectory = fileURLToPath(new URL('./fixtures/worker2/', import.meta.url));
export const manifest = JSON.parse(readFileSync(resolve(fixtureDirectory, 'manifest.json'), 'utf8'));
export function gitBlob(buffer) {
  return createHash('sha1').update(`blob ${buffer.length}\0`).update(buffer).digest('hex');
}
export function readPinned(name, directory=fixtureDirectory) {
  assert.equal(manifest.commit_sha, W2_SHA);
  const entry = manifest.files.find(file => file.fixture === name);
  assert.ok(entry, `Unregistered W2 source: ${name}`);
  const bytes = readFileSync(resolve(directory, name));
  assert.equal(gitBlob(bytes), entry.blob_sha, `${name}: not the pinned Git blob`);
  assert.equal(createHash('sha256').update(bytes).digest('hex'), entry.sha256, `${name}: SHA-256 mismatch`);
  return JSON.parse(bytes.toString('utf8'));
}
export function readOriginals(directory=fixtureDirectory) {
  return ['tw-016-P01','tw-026-P01','tw-026-P02'].map(id => readPinned(`${id}.json`, directory));
}
