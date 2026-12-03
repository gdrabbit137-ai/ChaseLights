import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {importV21Catalog} from '../catalog-loader.mjs';
import {browse,validateBrowseIndex} from '../browse-index.mjs';
import {readPinned} from './pinned-worker2.mjs';

const rawIndex=readFileSync(new URL('../browse-index.v2.json',import.meta.url));
const rawCatalog=readFileSync(new URL('../catalog.v2.json',import.meta.url));
const index=JSON.parse(rawIndex),source=JSON.parse(rawCatalog),catalog=importV21Catalog(source);
const contracts=JSON.parse(readFileSync(new URL('../opportunity-contracts.json',import.meta.url),'utf8'));
const sha256=bytes=>createHash('sha256').update(bytes).digest('hex');
const blob=bytes=>createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex');
// Library-size checks are cross-artifact agreements, not frozen counts: the
// library is expected to grow, but catalog.v2.json, the browse index and
// opportunity-contracts.json must always agree on how big it is.
const contractedOpportunities=Object.keys(contracts.opportunities).length;
const contractsSource='opportunity-contracts.json';
const crossCheck=(label,actual,expected,aFile,bFile)=>{
  assert.equal(actual,expected,
    `${label} mismatch: ${aFile} says ${actual} but ${bFile} says ${expected}`);
};
test('W2 index and canonical sources remain source pinned',()=>{
<<<<<<< HEAD
  assert.equal(sha256(rawIndex),'483f0e7dc13e0c46e3a2c94ac730164394ce23751c4dcde1d9f8651594b09d8c',`browse-index.v2.json bytes changed; if the regeneration was intended, update this pin: ${sha256(rawIndex)}`);
  assert.equal(sha256(rawCatalog),'47c1f0a8e2318a637cde9780191d78af7d54f43733cc9f3d27bee56f13e4ec7f',`catalog.v2.json catalog bytes changed; if the regeneration was intended, update this pin: ${sha256(rawCatalog)}`);
=======
  assert.equal(sha256(rawIndex),'26bba9a3c477736444ce4ecc871b5f1e0bcd8e0afc07ff0f4c90e2a192fff887',`browse-index.v2.json bytes changed; if the regeneration was intended, update this pin: ${sha256(rawIndex)}`);
  assert.equal(sha256(rawCatalog),'88daaf2b9de6ebadcdbbaa0508e68a6026de093030b18c8f0bdaca8b4ccd4e1b',`catalog.v2.json catalog bytes changed; if the regeneration was intended, update this pin: ${sha256(rawCatalog)}`);
>>>>>>> origin/main
  assert.equal(validateBrowseIndex(index,catalog),index);
  crossCheck('opportunity count',source.opportunities.length,index.place_index.opportunities.length,
    'catalog.v2.json','browse-index.v2.json');
  crossCheck('opportunity count',source.opportunities.length,contractedOpportunities,
    'catalog.v2.json',contractsSource);
  crossCheck('place count',source.places.length,index.place_index.places.length,
    'catalog.v2.json','browse-index.v2.json');
  const pinnedOriginal=['tw-016-P01','tw-026-P01','tw-026-P02'];
  const reviewedTaskS=['tw-034-P02','tw-036-P01','tw-082-P01','jp-010-P01','us-071-P01'];
  // CL-DATA-72: owner-ruled contract evolution (sunset T3 QUALITY c9e65a2c1 +
  // reflection contract a0ad3da55) moved these canonicals past their W2
  // review-freeze bytes; per the CL-DATA-57 pattern the index row (built from
  // the source-lock canonical pins) must match the LIVE canonical bytes.
  // CL-CLONE+SIGHTLINE: tw-034-P02 is a task-s reviewed record whose live
  // canonical now carries a place-specific cloud_cover_low rationale (the
  // template's copied 2026-10-26 prose was replaced; see
  // data/v2/tools/cl_clone_overlook_rationales.json). Same CL-DATA-57/72/83
  // pattern: the index row must match the LIVE canonical bytes, not the frozen
  // review fixture.
  const evolvedCanonical=['tw-034-P02','tw-016-P01','tw-026-P01','tw-026-P02','tw-082-P01','jp-010-P01'];
  // CL-DATA-83: jp-010-P01 evolved past its task-s review bytes via the owner-
  // ruled semantic correction (REQUIRED civil light_window, CL-DATA-19 missed
  // follow-up); its index row must match the LIVE canonical bytes, per the
  // same CL-DATA-57/CL-DATA-72 pattern as the other evolved canonicals.
  for(const row of index.place_index.opportunities){
    const basename=row.opportunity_id+'.json';
    let bytes;
    // CL-DATA-57: tw-016-P01 is a repinned canonical record — the W2 fixture
    // keeps freezing the ORIGINAL review bytes (2af08fb9 provenance), while
    // the canonical record evolved via the owner-rule semantic correction
    // (sunset_window promoted REQUIRED/MAIN). Its index row must match the
    // live canonical bytes, not the frozen fixture.
    if(evolvedCanonical.includes(row.opportunity_id)){
      if(pinnedOriginal.includes(row.opportunity_id)) readPinned(basename);
      bytes=readFileSync(new URL(`../../../data/v2/opportunities/${basename}`,import.meta.url));
    }else if(pinnedOriginal.includes(row.opportunity_id)){
      readPinned(basename);
      bytes=readFileSync(new URL(`./fixtures/worker2/${basename}`,import.meta.url));
    }else if(reviewedTaskS.includes(row.opportunity_id)){
      bytes=readFileSync(new URL(`./fixtures/task-s/${basename}`,import.meta.url));
    }else{
      // Admitted no-review-gate records: byte-identity against the staged skeleton source.
      bytes=readFileSync(new URL(`../../../data/v2/opportunities/${basename}`,import.meta.url));
    }
    assert.equal(blob(bytes),row.source_blob_sha,basename);
    assert.deepEqual(source.opportunities.find(x=>x.opportunity_id===row.opportunity_id),JSON.parse(bytes));
  }
  assert.equal(catalog.evaluations.length,0);
  assert.equal(index.index_status.forecast_available,false);
  assert.equal(index.index_status.counts.verified_timezones,0);
});
test('partial multilingual name search and topic OR filter only matching opportunities',()=>{
  assert.equal(browse(index,catalog,{search:' OiShI '}).length,1);
  assert.equal(browse(index,catalog,{search:'井仔脚'}).length,1);
  assert.equal(browse(index,catalog,{search:'[.*]'}).length,0);
  const allPlaces=browse(index,catalog,{search:'  '});
  crossCheck('browse all-places count',allPlaces.length,catalog.places.length,
    'browse-index.mjs result','catalog-loader.mjs catalog');
  const both=browse(index,catalog,{topicIds:['topic:sunset','topic:colorful-clouds']});
  assert.deepEqual(both.map(x=>x.place.place_id),['tw-148','tw-161','tw-150','us-155','tw-026','tw-162','tw-166','us-156','tw-137','tw-168','tw-138','tw-139','tw-169','tw-142','tw-143','tw-171','tw-153','us-121','tw-216','tw-178','tw-156','tw-186','tw-188','tw-191','tw-147','tw-006','tw-157','tw-194','tw-195','tw-159']); // re-anchored CL-DATA-66 wave7 (460 places; sunset OR colorful-clouds; wave7 adds no sunset/colorful-clouds contracts)
  assert.deepEqual(both[0].opportunities.map(x=>x.opportunity_id),['tw-148-P02']); // re-anchored CL-DATA-66 wave3 (tw-148 leads the sunset OR colorful-clouds list)
  assert.deepEqual(browse(index,catalog,{topicIds:['topic:sunset']})[0].opportunities.map(x=>x.opportunity_id),['tw-148-P02']); // re-anchored CL-DATA-66 wave2
  assert.equal(browse(index,catalog,{search:'Oishi',topicIds:['topic:sunset']}).length,0);
  assert.throws(()=>browse(index,catalog,{topicIds:['topic:invented']}),/INVALID_FILTER/);
});
test('unknown joins, revisions, approval and metadata guesses fail closed',()=>{
  for(const mutate of [
    x=>x.topic_index.opportunity_topics[0].topic_ids=['topic:invented'],
    x=>x.topic_index.taxonomy_revision='stale',
    x=>x.place_index.opportunities[0].publication='GUIDE_ELIGIBLE',
    x=>x.place_index.places[0].time_zone.iana_id='Asia/Tokyo',
    x=>x.place_index.opportunities[0].source_blob_sha='forged',
  ]){const changed=structuredClone(index);mutate(changed);assert.throws(()=>validateBrowseIndex(changed,catalog),/INVALID_RESEARCH_INDEX/);}
});
test('duplicate display names retain two distinct stable Place identities',()=>{
  const x=structuredClone(index),c=structuredClone(catalog);
  const first=x.place_index.places.find(p=>p.place_id==='jp-010');
  const second=x.place_index.places.find(p=>p.place_id==='tw-016');
  second.name_i18n=structuredClone(first.name_i18n);
  c.places.find(p=>p.place_id===second.place_id).name_i18n=structuredClone(first.name_i18n);
  validateBrowseIndex(x,c);
  const rows=browse(x,c,{search:'Oishi',locale:'en'});
  assert.deepEqual(rows.map(r=>r.place.place_id),['jp-010','tw-016']);
});
