"""Task X real-source consistency + fail-closed regressions, no network/research.

Use CHASELIGHTS_W1_SPEC_ROOT=<pinned #489 checkout>/specs/v2. Missing dependency
is an ERROR, never SKIP or validation against the old main schema by accident.
"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[3]
MODULE=ROOT/'data/v2/tools/research_index.py'
spec=importlib.util.spec_from_file_location('task_x_index',MODULE)
x=importlib.util.module_from_spec(spec)
spec.loader.exec_module(x)


class ResearchIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        value=os.environ.get('CHASELIGHTS_W1_SPEC_ROOT')
        if not value:
            raise RuntimeError('Required pinned W1 #489: set CHASELIGHTS_W1_SPEC_ROOT; no SKIP/fallback')
        cls.w1_root=Path(value)
        cls.lock=x.read(x.INDEX/'source-lock.json')
        cls.w1=x.load_w1(cls.w1_root,cls.lock)
        cls.sources=x.verify_sources(cls.lock)
        cls.index=x.read(x.INDEX/'place-index.json')
        cls.topics=x.read(x.INDEX/'topic-index.json')
        cls.provenance=x.read(x.INDEX/'field-provenance.json')
        cls.status=x.read(x.INDEX/'index-status.json')
        cls.docs={p['opportunity_id']:x.read(ROOT/p['path']) for p in cls.lock['canonical_records']}
        # CL-DATA-62: 6 Places retired (owner 2026-11-10) — their canonical
        # records remain byte-pinned archives in source-lock, but the generated
        # index/provenance projection excludes them (lifecycle_status retired).
        cls.docs={k:v for k,v in cls.docs.items() if k in cls.provenance['opportunities']}

    def test_pinned_w1_six_schemas_and_semantic_bundle(self):
        self.assertEqual([],x.validate(self.w1_root))
        for kind in x.KINDS:
            doc=(self.index if kind=='place-index' else self.topics if kind=='topic-index'
                 else x.read(x.DATA/f'tests/fixtures/task-x/{kind}.json'))
            with self.subTest(kind=kind):self.assertEqual([],self.w1.structural(kind,doc))

    def test_exact_unique_complete_place_and_opportunity_sets(self):
        expected_places={d['place_id'] for d in self.docs.values()}
        actual=[p['place_id'] for p in self.index['places']]
        ids=[b['opportunity_id'] for b in self.index['opportunities']]
        self.assertEqual(expected_places,set(actual));self.assertEqual(len(actual),len(set(actual)))
        self.assertEqual(set(self.docs),set(ids));self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual((456, 870), (len(actual), len(ids)))  # CL-OVERCAST 2026-12  # CL-PLAYABLE-160 re-anchor: 724 -> 884; owner 2026-12 waterfall dedupe retires 3 duplicated ids -> 881 (places unchanged at 459)
        self.assertEqual(4,sum(b['place_id']=='tw-026' for b in self.index['opportunities']))  # CL-PLAYABLE-160 added tw-026-P04 (tile-pan salt-field grid, daytime); 3 -> 4

    def test_real_canonical_blob_sha256_identity_and_revision(self):
        self.assertEqual([],self.w1.validate_index(self.index,self.sources))
        for pin in self.lock['canonical_records']:
            raw=(ROOT/pin['path']).read_bytes();d=json.loads(raw)
            self.assertEqual(pin['blob_sha'],x.blob(raw))
            self.assertEqual(pin['sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual((pin['opportunity_id'],d['place_id'],d['revision']),
                             (d['opportunity_id'],d['place_id'],d['revision']))
        self.assertEqual({
            # owner 2026-12 waterfall re-pin wave: this branch re-pinned the 694 records whose bytes had drifted from their pins (including the 10 waterfall contracts re-authored by this ticket). blob+sha256 identity per record verified above.
            '2b20ca9d77006a2dfdde966a2af3fd2704a078a3',
            # Same wave, second pass: the six golden-only waterfall windows were
            # aligned to the daylight floor and re-pinned to that commit.
            '08c922aa0002d40080ae12eda0d491d0e53cb601',
            # CL-OVERCAST 2026-12: tw-082-P05 was re-authored as a general
            # PLAYABLE contract and re-pinned to this commit.
            '5481adcf0105e038c285988deb42605083f3d479',
            # CL-WATERFALL-RESIDUAL-4: the four converted waterfalls (re-pinned a
            # second time by this merge) live in this commit.
            'e96d6005e013cdc63c8e2bc732fddc3db97a3f75',
            # CL-MISTY 2026-12: the 12 misty_forest contracts were re-authored to
            # the two-tier spec and re-pinned to this commit.
            'a1761bc1f0ee395c31e2d79338d0606896ca4c5b',
            # Owner 2026-12 ceiling lift: the seven flow-based waterfall records
            # changed copy (the PLAYABLE cap sentence is gone) and were re-pinned
            # to the commit that carries those bytes.
            '2011d2e96af8d2156bb881716bf1320af3ebf4fb',
            # CL-PLAYABLE-160 merged-tree commit (117 records unchanged since).
            'e0a3c9533630e0b0644ed03989ac9f3b4b270b08',
            # pre-wave holder still carrying 36 records.
            '2b9d0ff955db927015fd536efa4fc93595814630',
            # CL-DATA-85 conditions_v2 required resync (26 records).
            '280b12cbd0ae1d911c314c9e5dc186235bf61a76',
            # CL-INT-217 name_i18n restore (10 records).
            '20596766f5db7e5160e40d5e6557748a71cd6d67',
            # CL-INT-215 v2.2.0 migration holder (5 records).
            'd69686982be4ff2f65f033a5df0b106b3f8e6d68',
            # CL-DATA-126 batch-3 camera correction (3 records).
            '7a1cb3ece2c52da883bcc88ce09a732a0464e5da',
            # CL-DATA-134 city_night access-evidence commit (3 records).
            'b5e2b2380640f3d929ad3ae79af4bf5cfa9b4826',
            # CL-DATA-128 batch-5 camera correction (2 records).
            'a6929017864e5101e135a59e592006e49507cd56',
            # CL-DATA-130 Japan batch-1 camera correction (1 record).
            '4518fd5ea028979bafa1ddc08f7cfb06a59892ce',
            # CL-DATA-134 altitude backfill (1 record).
            '090e732996033be8f6b18420a7184465a6cde4dc',
}, {p['commit_sha'] for p in self.lock['canonical_records']})
        p01=next(p for p in self.lock['canonical_records'] if p['opportunity_id']=='tw-026-P01')
        # CL-DATA-72: tw-026-P01 canonical evolved past the 2026-11-02 owner
        # ruling (sunset T3 QUALITY wave); re-anchored to the merged-tree
        # commit carrying the verified bytes (fixture+manifest re-anchored in
        # lockstep; the 2af08fb9 provenance commit remains the fixture
        # manifest's historical pointer).
        # CL-DATA-72: bytes = the evolved sunset-template state (e085b2a0)
        # CL-INT-215 re-anchor: CL-DATA-80 contract v2.2.0 migration byte-
        # changed tw-026-P01 and re-pinned it to the stage-5 commit 24b3a4e2a
        # (blob aed94df4 = migrated windows/conditions_v2 bytes).
        # Owner 2026-12 waterfall re-pin wave: tw-026-P01's bytes had drifted
        # from its old pin (blob aed94df4 -> 81fff9af), so the wave re-pinned
        # it to the branch commit that carries the bytes. blob+sha256 identity
        # is verified for every record above.
        self.assertEqual('2b20ca9d77006a2dfdde966a2af3fd2704a078a3',p01['commit_sha'])
        self.assertEqual('81fff9af4b386538acac6d81d97e06076d5b25ae',p01['blob_sha'])

    def test_all_place_names_exact_source_spans_without_new_translation(self):
        count=0
        for p in self.index['places']:
            for lang in x.LANGS:
                source=self.provenance['names'][p['place_id']][lang]
                self.assertEqual('/name_i18n/'+lang,source['pointer'])
                self.assertTrue(p['name_i18n'][lang].strip());count+=1
                if source.get('direct_source'):
                    data=json.loads((ROOT/source['source_path']).read_text(encoding='utf-8'))
                    spot=next(s for s in data['spots'] if s['spot_id']==source['spot_id'])
                    self.assertEqual(p['name_i18n'][lang],spot['name_i18n'][lang])
                    self.assertEqual(source['value'],p['name_i18n'][lang])
                else:
                    doc=self.docs[source['opportunity_id']]
                    self.assertEqual(doc['place_id'],p['place_id'])
                    original=x.pointer(doc,source['pointer'])
                    self.assertEqual(p['name_i18n'][lang],original[source['start']:source['end']])
                    self.assertEqual(source['value'],p['name_i18n'][lang])
            self.assertEqual('PENDING',p['semantic_review'])
        self.assertEqual(1377,count)  # 459 places x 3 (CL-DATA-76 re-anchor: 459 places x 3 = 1377 name spans after us-111 retirement)

    def test_missing_name_locale_and_foreign_place_source_fail(self):
        bad=copy.deepcopy(self.index);bad['places'][0]['name_i18n'].pop('ja')
        self.assertTrue(self.w1.validate_index(bad,self.sources))
        curation=x.read(x.INDEX/'curation.json')
        curation['names']['jp-010']['en']['opportunity_id']='us-071-P01'
        with self.assertRaisesRegex(ValueError,'same canonical Place'):
            x.assemble(self.w1_root,curation=curation)
        curation=x.read(x.INDEX/'curation.json')
        curation['names']['jp-010']['en']['end']=10000
        with self.assertRaisesRegex(ValueError,'range'):
            x.assemble(self.w1_root,curation=curation)

    def test_no_country_from_prefix_and_no_guessed_admin_registry(self):
        self.assertEqual([],self.index['regions'])
        self.assertFalse(self.status['complete_region_picker_eligible'])
        self.assertEqual({'TW':22,'JP':47,'US_STATES_AND_DC':51},self.status['required_region_registry_counts'])
        for p in self.index['places']:
            self.assertEqual([],p['country_codes']);self.assertEqual([],p['region_ids'])
            self.assertEqual('UNKNOWN',p['admin_status'])
            self.assertIn('VERIFIED_COUNTRY_ADMIN_CODES_ABSENT',self.status['per_place_missing_fields'][p['place_id']])

    def test_multivalue_admin_schema_semantics_test_only_not_real_data(self):
        # Synthetic registry exercises representation only, not claimed geography.
        sample=copy.deepcopy(self.index)
        def region(code,level):
            country=code[:2]
            return dict(region_id=('country:' if level=='COUNTRY' else 'admin1:')+code,
                        country_code=country,level=level,code_standard='ISO_3166_1' if level=='COUNTRY' else 'ISO_3166_2',
                        code=code,name_i18n={lang:'SYNTHETIC '+code for lang in x.LANGS})
        sample['regions']=[region('TW','COUNTRY'),region('US','COUNTRY'),region('TW-TNN','ADMIN1'),region('TW-HUA','ADMIN1'),region('US-WA','ADMIN1')]
        p=sample['places'][0]
        p.update(admin_status='COMPLETE',metadata_status='COMPLETE',evidence_refs=['synthetic-ref'],
                 country_codes=['TW','US'],region_ids=[r['region_id'] for r in sample['regions']])
        self.assertEqual([],self.w1.validate_index(sample,self.sources))
        p['region_ids'].append('admin1:NOT-DECLARED')
        self.assertTrue(self.w1.validate_index(sample,self.sources))
        self.assertEqual([],self.index['regions'])  # no synthetic row reaches shipped data

    def test_unknown_timezones_make_all_place_dates_not_evaluable(self):
        q=x.read(x.DATA/'tests/fixtures/task-x/date-query.json')
        for p in self.index['places']:
            self.assertEqual(dict(status='UNKNOWN',iana_id=None,evidence_ref=None),p['time_zone'])
            query=copy.deepcopy(q);query['place_id']=p['place_id']
            self.assertEqual([],self.w1.validate_date_query(query,index=self.index))
            self.assertEqual('NOT_EVALUABLE',query['state'])
            self.assertIsNone(query['local_day']);self.assertIsNone(query['artifact'])
            query['time_zone']=dict(status='VERIFIED',iana_id='Asia/Taipei',evidence_ref='invented-country-default')
            self.assertTrue(self.w1.validate_date_query(query,index=self.index))
        bad=copy.deepcopy(q);bad['state']='READY';bad['device_time_zone']='Asia/Taipei'
        self.assertTrue(self.w1.validate_date_query(bad,index=self.index))

    def test_topic_vocabulary_exact_w1_labels_and_scopes(self):
        vocabulary=x.taxonomy_from_contract(self.w1_root)
        self.assertEqual(set(vocabulary),{t['topic_id'] for t in self.topics['topics']})
        for t in self.topics['topics']:
            self.assertEqual(vocabulary[t['topic_id']]['name_i18n'],t['name_i18n'])
            self.assertEqual(vocabulary[t['topic_id']]['scope_en'],t['definition_i18n']['en'])
            self.assertEqual(set(x.LANGS),set(t['definition_i18n']))
            self.assertTrue(all(v.strip() for v in t['definition_i18n'].values()))
            self.assertEqual('PENDING',self.provenance['topic_definitions'][t['topic_id']]['human_semantic_review'])

    def test_topic_associations_only_existing_existence_evidence(self):
        self.assertEqual([],self.w1.validate_topics(self.topics,self.index))
        classified={b['opportunity_id'] for b in self.topics['opportunity_topics']}
        self.assertTrue(classified <= set(self.docs))
        # Unevidenced opportunities stay honestly unclassified (recorded), never force-fitted.
        self.assertEqual(sorted(set(self.docs)-classified),self.status['unclassified_opportunity_ids'])
        self.assertEqual(188,sum(len(b['topic_ids']) for b in self.topics['opportunity_topics']))  # CL-DATA-134 re-anchor: 185 -> 188 (+3 cityscape links from tw-020-P05 / tw-022-P05 / tw-023-P04); 45 (CL-INT-135) + 37 wave1 + 22 wave2 + 15 wave3 + 16 wave4 + 22 wave5 + 16 wave6 + 11 wave7 classified contracts
        self.assertEqual(len(self.docs)-len(classified),len(self.status['unclassified_opportunity_ids']))
        by_id={b['opportunity_id']:set(b['topic_ids']) for b in self.topics['opportunity_topics']}
        self.assertEqual({'topic:mountain-landscape','topic:flowers'},by_id['jp-010-P01'])
        self.assertEqual({'topic:sunrise','topic:coastal-landscape'},by_id['tw-036-P01'])
        self.assertEqual({'topic:sunset'},by_id['tw-026-P01'])
        self.assertEqual({'topic:colorful-clouds'},by_id['tw-026-P02'])
        for b in self.topics['opportunity_topics']:
            existence=next(c for c in self.docs[b['opportunity_id']]['evidence_claims'] if c['claim_type']=='existence')
            self.assertTrue(set(b['evidence_refs'])<=set(existence['evidence_refs']))
            entry=self.provenance['opportunities'][b['opportunity_id']]
            for ptr,value in entry['classification_excerpts'].items():
                self.assertEqual(x.pointer(self.docs[b['opportunity_id']],ptr),value)

    def test_missing_classification_fails_instead_of_silently_dropping(self):
        curation=x.read(x.INDEX/'curation.json');del curation['classifications']['tw-026-P02']
        with self.assertRaisesRegex(ValueError,'exactly cover'):
            x.assemble(self.w1_root,curation=curation)
        topics=copy.deepcopy(self.topics);topics['opportunity_topics'][0]['topic_ids']=[]
        self.assertTrue(self.w1.validate_topics(topics,self.index))

    def test_duplicate_ids_dangling_topics_and_wrong_canonical_revision(self):
        bad=copy.deepcopy(self.index);bad['places'].append(bad['places'][0])
        self.assertTrue(self.w1.validate_index(bad,self.sources))
        bad=copy.deepcopy(self.index);bad['opportunities'][0]['revision']=999
        self.assertTrue(self.w1.validate_index(bad,self.sources))
        topics=copy.deepcopy(self.topics);topics['opportunity_topics'][0]['topic_ids']=['topic:unsupported']
        self.assertTrue(self.w1.validate_topics(topics,self.index))
        topics=copy.deepcopy(self.topics);topics['opportunity_topics'][0]['opportunity_id']='missing-opportunity'
        self.assertTrue(self.w1.validate_topics(topics,self.index))

    def test_research_only_cannot_forge_publication_or_coordinates(self):
        for b in self.index['opportunities']:
            self.assertEqual('RESEARCH_ONLY',b['publication']);self.assertIsNone(b['publication_approval_ref'])
        bad=copy.deepcopy(self.index);bad['opportunities'][0].update(publication='GUIDE_ELIGIBLE',publication_approval_ref='made-up-human-approval')
        self.assertTrue(self.w1.validate_index(bad,self.sources))
        bad=copy.deepcopy(self.index);bad['places'][0]['lat']=0
        self.assertTrue(self.w1.validate_index(bad,self.sources))
        self.assertFalse(self.status['forecast_available'])
        self.assertFalse(self.status['selected_date_recommendation_eligible'])
        self.assertEqual([],self.status['evaluations'])

    def test_all_original_descriptions_access_and_safety_preserved_by_reference(self):
        for oid,doc in self.docs.items():
            entry=self.provenance['opportunities'][oid]
            for ref in [entry['description_ref'],*entry['access_advisory_refs'],*entry['safety_refs']]:
                path,ptr=ref.split('#')
                value=x.pointer(x.read(ROOT/path),ptr)
                self.assertEqual(set(x.LANGS),set(value))
                self.assertTrue(all(v.strip() for v in value.values()))
            self.assertFalse(any(c['domain']=='ACCESS_SAFETY' for c in doc['condition_contract']['conditions']))
            self.assertNotEqual('verified',doc['navigation_targets'][0]['status'])
        salt=self.docs['tw-026-P01']['camera_contexts'][0]['access_notes_i18n']
        self.assertIn('2026-11-30',salt['zh-TW']);self.assertIn('2026-11-30',salt['en'])

    def test_deterministic_regeneration_and_manifest_checksums(self):
        assets=x.assemble(self.w1_root)
        self.assertEqual(assets,x.assemble(self.w1_root))
        for name,value in assets.items():self.assertEqual((x.INDEX/name).read_bytes(),x.encoded(value))
        for name,digest in assets['manifest.json']['files'].items():
            self.assertEqual(digest,x.sha256((x.INDEX/name).read_bytes()))
        tampered=copy.deepcopy(self.index);tampered['places'][0]['name_i18n']['en']='invented'
        self.assertNotEqual(assets['manifest.json']['files']['place-index.json'],x.sha256(x.encoded(tampered)))

    def test_source_whitespace_tamper_is_not_trusted_json_equivalence(self):
        pin=self.lock['canonical_records'][0]
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/pin['path'];dest.parent.mkdir(parents=True)
            dest.write_bytes((ROOT/pin['path']).read_bytes()+b'\n')
            with patch.object(x,'ROOT',Path(tmp)):
                with self.assertRaisesRegex(ValueError,'source bytes differ'):x.verify_sources(self.lock)

    def test_old_main_contract_dependency_cannot_silently_replace_w1_pin(self):
        # Independent of whether a later integration checkout already has W1.
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'W1 dependency missing or bytes differ'):
                x.load_w1(Path(tmp),self.lock)
        bad=copy.deepcopy(self.lock);bad['w1']['commit_sha']='0'*40
        with self.assertRaisesRegex(ValueError,'Unreviewed W1'):x.load_w1(self.w1_root,bad)

    def test_empty_supporting_source_raises_named_error(self):
        # A pinned supporting source whose bytes are empty must fail with a
        # NAMED reason carrying commit:path — never a bare JSONDecodeError at
        # char 0 escaping the chain step (see CL-PLAYABLE-160 merge blocker).
        lock=copy.deepcopy(self.lock)
        pin=lock['supporting_sources'][0]
        commit,path=pin['commit_sha'],pin['path']
        pin.update(sha256=x.sha256(b''),blob_sha=x.blob(b''))  # pin agrees with the hole
        with patch.object(x.subprocess,'check_output',return_value=b''):
            with self.assertRaises(ValueError) as caught:
                x.verify_sources(lock)
        self.assertNotIsInstance(caught.exception,json.JSONDecodeError)
        self.assertEqual(f'Supporting source empty or unparsable: {commit}:{path}',str(caught.exception))

    def test_conflict_markers_in_generated_artifact_are_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad=Path(tmp)/'date-query.json'
            bad.write_text('<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> origin/main\n',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Unresolved conflict markers in generated file'):
                x.read(bad)

    def test_query_preferences_capabilities_are_test_only_and_no_favorable(self):
        manifest=x.read(x.INDEX/'manifest.json')
        self.assertEqual({'place-index.json','topic-index.json','field-provenance.json','index-status.json'},set(manifest['files']))
        q=x.read(x.DATA/'tests/fixtures/task-x/date-query.json')
        self.assertFalse(q['recommendation_eligible'])
        caps=x.read(x.DATA/'tests/fixtures/task-x/sort-capabilities.json')
        self.assertFalse(caps['SCORE']['enabled']);self.assertFalse(caps['DISTANCE']['enabled'])
        browse=x.read(x.DATA/'tests/fixtures/task-x/browse-query.json')
        browse['sort']='SCORE'
        self.assertTrue(self.w1.validate_browse(browse,self.index,self.topics,caps))
        browse.update(sort='REGION',region_ids=['country:TW'])
        self.assertTrue(self.w1.validate_browse(browse,self.index,self.topics,caps))


if __name__=='__main__':unittest.main()
