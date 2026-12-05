import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {importV21Catalog} from '../catalog-loader.mjs';
import {navigationAction, runtimeEvaluation} from '../model.mjs';
import {manifest, readPinned, readOriginals, W2_SHA} from './pinned-worker2.mjs';

const preview = readPinned('tw-026-P01.research-only.v21.json');
const catalog = JSON.parse(readFileSync(new URL('../catalog.v2.json', import.meta.url), 'utf8'));
const contracts = JSON.parse(readFileSync(new URL('../opportunity-contracts.json', import.meta.url), 'utf8'));
const browseIndex = JSON.parse(readFileSync(new URL('../browse-index.v2.json', import.meta.url), 'utf8'));
const crossCheck = (label, actual, expected, aFile, bFile) => assert.equal(actual, expected,
  `${label} mismatch: ${aFile} says ${actual} but ${bFile} says ${expected}`);

test('default catalog retains the original pinned P01 source and research-only publication', () => {
  const original = catalog.opportunities.find(o => o.opportunity_id === 'tw-026-P01');
  assert.deepEqual(original, readPinned('tw-026-P01.json'));
  assert.equal(catalog.source_pins['tw-026-P01'].source_commit_sha, '2b20ca9d77006a2dfdde966a2af3fd2704a078a3'); // CL-DATA-80: quality_engine_v2 regen — fixture+manifest re-anchored to live bytes per the CL-DATA-57/4becb13b2 pattern // CL-DATA-72: canonical evolved past the 2026-11-02 owner ruling (sunset T3 QUALITY c9e65a2c1 wave, source-lock re-pin 19e936548) — fixture+manifest re-anchored to live bytes per the CL-DATA-57/4becb13b2 pattern
  assert.equal(catalog.source_pins['tw-026-P01'].source_blob_sha,
    manifest.files.find(file => file.source_path === 'data/v2/opportunities/tw-026-P01.json').blob_sha);
  crossCheck('opportunity count', catalog.opportunities.length,
    Object.keys(contracts.opportunities).length, 'catalog.v2.json', 'opportunity-contracts.json');
  crossCheck('place count', catalog.places.length,
    browseIndex.place_index.places.length, 'catalog.v2.json', 'browse-index.v2.json');
  assert.deepEqual(preview.opportunities, [readPinned('tw-026-P01.json')]);
});

test('all real canonical records retain provisional non-AUTO conditions and unknown geometry', () => {
  for (const original of readOriginals()) {
    assert.equal(original.readiness.research_level, 'R1');
    assert.equal(original.lifecycle_status, 'evidence_review');
    for (const condition of original.condition_contract.conditions) {
      assert.notEqual(condition.domain, 'ACCESS_SAFETY');
      assert.notEqual(condition.evaluation_mode, 'AUTO');
      assert.equal(condition.validation_status, 'provisional');
      assert.ok(condition.threshold === null || typeof condition.threshold === 'number' || Array.isArray(condition.threshold) || typeof condition.threshold === 'string');
      assert.equal(condition.unknown_policy, 'propagate_unknown');
      // 2026-11-02 owner ruling: rebuilt tw-026 contracts may carry declared
      // dataset/field/role binding strings; never a geojson geometry claim.
      assert.ok(typeof condition.model_binding === 'string' || condition.model_binding === null);
    }
    for (const relation of original.observation_relations) {
      assert.equal(relation.geometry_mode, 'unknown');
      assert.equal(relation.distance_m, null);
      assert.equal(relation.elevation_deg, null);
      // CL-DATA-13: azimuth_deg is either null (honest unknown) or a legacy
      // V1 view_azimuth backfill — never a fabricated angle. The backfill is
      // always flagged by derivation_method.
      assert.ok(relation.azimuth_deg === null ||
        (typeof relation.azimuth_deg === 'number' &&
         relation.derivation_method === 'legacy_weather_details_v1_view_azimuth_backfill'),
        `azimuth_deg provenance: ${relation.derivation_method}`);
    }
    assert.ok(original.navigation_targets.every(nav => navigationAction(nav) === null));
  }
});

test('real preview never becomes a live evaluation even with adversarial runtime additions', () => {
  assert.equal(preview.research_only, true);
  assert.equal(preview.forecast_available, false);
  assert.equal(preview.selected_date_recommendation_eligible, false);
  assert.deepEqual(preview.evaluations, []);
  // Deliberately forged metadata is test-only; it is never copied to research sources.
  const forged = {opportunity_id:'tw-026-P01',kind:'runtime',contract_status:'ready',
    source:'test-only-forgery',generated_at:preview.generated_at,verdict:'FAVORABLE',score:100};
  const imported = importV21Catalog({...preview,evaluations:[forged],forecast_available:true});
  assert.deepEqual(imported.evaluations, []);
  assert.equal(runtimeEvaluation(forged), null);
  assert.equal(navigationAction(imported.opportunities[0].navigation_target), null);
  assert.ok(imported.evidence.every(row => row.source === null && !row.url && row.source_status === 'unresolved_reference'));
});


test('latest W2 source preserves lawful-area uncertainty in all three languages', () => {
  const canonical = readPinned('tw-026-P01.json');
  const mirrored = catalog.opportunities.find(o => o.opportunity_id === 'tw-026-P01');
  const phrases = {
    'zh-TW': '可拍攝區域邊界尚未獨立核實',
    en: 'boundaries of permitted shooting areas have not been independently verified',
    ja: '撮影可能区域の境界は独立に確認できていない'
  };
  for (const [locale, phrase] of Object.entries(phrases)) {
    assert.equal(mirrored.description_i18n[locale], canonical.description_i18n[locale]);
    assert.ok(mirrored.description_i18n[locale].includes(phrase), locale + ': camera access uncertainty lost');
    assert.equal(mirrored.camera_contexts[0].access_notes_i18n[locale],
      canonical.camera_contexts[0].access_notes_i18n[locale]);
    assert.equal(mirrored.condition_contract.conditions[0].notes_i18n[locale],
      canonical.condition_contract.conditions[0].notes_i18n[locale]);
  }
  assert.ok(mirrored.navigation_targets.every(target => navigationAction(target) === null));
  assert.equal(catalog.research_only, true);
  assert.equal(catalog.forecast_available, false);
  assert.equal(catalog.selected_date_recommendation_eligible, false);
  assert.deepEqual(catalog.evaluations, []);
});
