"""Offline P1-A acceptance, including negative controls and the real Windows launcher."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import os
import shutil
import subprocess
import unittest

from typhoon_lab.cli import main
from typhoon_lab.diagnostic_tools import CONTROL_KNOWLEDGE
from typhoon_lab.knowledge import SCHEMA, TABLES, load, retrieve, select, snapshot, validate
from typhoon_lab.knowledge_paths import trace_diagnosis, trace_test
from typhoon_lab.pmsm_preview import PERIOD
from typhoon_lab.research_benchmark import digest, freeze, verify_freeze
from typhoon_lab.tle9877 import load_profile, pid
from typhoon_lab.utils import PROJECT


PMSM = dict(object_id='pmsm_virtual_hil', object_version='comparison-v1')
DUAL = dict(**PMSM, conditions=['comparison', 'effective_window'])
BOARD = dict(object_id='tle9877_prototype', object_version='sample-20261217')
FIELD = dict(**BOARD, conditions=['field_1217'])
OBSERVED = {'model_speed_rpm', 'controller_speed_rpm', 'iq_raw_a', 'iq_used_a', 'load_nm'}
EVENTS = ['reference_speed_rpm', 'load_nm']


class KnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = load()
        cls.index = {row['id']: row for table in TABLES for row in cls.doc[table]}

    def test_schema_and_tables(self):
        SCHEMA.check_schema(SCHEMA.schema)
        self.assertEqual(validate(self.doc), dict(facts=27, specs=2, mechanisms=24, cases=4))
        for key, path in self.doc['sources'].items():
            if not path.startswith(('../', 'results/')):
                self.assertTrue((PROJECT / path).is_file(), key)

    def test_required_fields_and_domains(self):
        for change in [dict(unit=' '), dict(source_refs=[]), dict(source_refs=['no_file#1']),
                       dict(source_refs=['plan']), dict(evidence_level='guess'), dict(review_status='yes'),
                       dict(evidence_level='engineering_hypothesis'), dict(kind='spec'),
                       dict(object_version='v0'), dict(object_id='other'), dict(value=True),
                       dict(value=float('inf')), dict(signals=[]), dict(extra=42),
                       dict(applicable_conditions=['field_1217'])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                doc = deepcopy(self.doc)
                doc['facts'][0].update(change)
                validate(doc)

    def test_missing_fields(self):
        for table, field in [('facts', 'unit'), ('specs', 'confirmed_prerequisites'),
                             ('mechanisms', 'unknowns'), ('mechanisms', 'falsifiers'),
                             ('cases', 'review_basis'), ('cases', 'knowledge_ids')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                doc = deepcopy(self.doc)
                del doc[table][0][field]
                validate(doc)

    def test_links(self):
        for link in ['missing', 't.control', 'p.case_load']:
            with self.subTest(link=link), self.assertRaises(ValueError):
                doc = deepcopy(self.doc)
                doc['cases'][0]['knowledge_ids'].append(link)
                validate(doc)
        doc = deepcopy(self.doc)
        doc['mechanisms'][0]['id'] = 'p.limit'
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            validate(doc)

    def test_foreign_node_and_conditional_dependency(self):
        doc = deepcopy(self.doc)
        doc['mechanisms'][0]['target'] = 'low_side_pulses'
        with self.assertRaisesRegex(ValueError, 'foreign node'):
            validate(doc)
        doc = deepcopy(self.doc)
        doc['cases'][1]['applicable_conditions'] = []
        with self.assertRaisesRegex(ValueError, 'unavailable dependency'):
            validate(doc)

    def test_unsupported_conclusion(self):
        doc = deepcopy(self.doc)
        doc['cases'][-1]['conclusion'] = 'verified'
        with self.assertRaisesRegex(ValueError, 'unsupported verification'):
            validate(doc)

    def test_pmsm_sources(self):
        self.assertEqual(self.index['p.period']['value'], PERIOD * 1e6)
        self.assertEqual(self.index['p.limit']['value'], CONTROL_KNOWLEDGE['current_command_limit_a'])
        self.assertIn('不能单独', self.index['p.limit']['summary'])
        spec = self.index['p.recovery']
        self.assertEqual(spec['deadline'], dict(value=100, unit='ms'))
        self.assertEqual(spec['parameters']['band'], dict(value=50, unit='rpm'))
        self.assertEqual(spec['parameters']['minimum_tail'], dict(value=20, unit='ms'))

    def test_ldf_alignment(self):
        profile, ldf = load_profile()
        frames = {f['name']: f for f in ldf['frames']}
        for key, frame in [('t.control', 'ControlLIN'), ('t.status', 'StatusLIN')]:
            f = frames[frame]
            self.assertEqual(self.index[key]['value'], f['length'])
            for code in (f['frame_id'], pid(f['frame_id'])):
                self.assertIn(f'0x{code:02X}', self.index[key]['aliases'])
        flags = {s['signal']: s['offset'] for s in frames['StatusLIN']['signals']
                 if s['signal'].startswith('ERR_ST_')}
        self.assertEqual(flags, {r['signals'][0]: r['value'] for k, r in self.index.items()
                                 if k.startswith('t.err_')})
        self.assertEqual(len(profile['interfaces']), self.index['t.pins']['value'])
        self.assertIn('不能充当独立', self.index['t.status']['summary'])

    def test_object_and_version_audit(self):
        doc = deepcopy(self.doc)
        doc['objects'][PMSM['object_id']]['versions'].append('old')
        doc['facts'].append(dict(self.index['p.period'], id='p.old', object_version='old'))
        validate(doc)
        result = retrieve(doc, 'load_nm', audit=True, **PMSM)
        self.assertIn('object_version', result['blocked']['p.old'])
        self.assertIn('object_id', result['blocked']['t.control'])
        hits = retrieve(doc, 'load_nm', limit=100, **FIELD)['hits']
        self.assertTrue(all(h['entry']['object_id'] == BOARD['object_id'] for h in hits))
        self.assertFalse(retrieve(doc, '0x26', **dict(BOARD, object_version='bad'))['hits'])

    def test_conditions_and_review(self):
        for conditions in [[], ['comparison'], ['effective_window']]:
            rows, blocked = select(self.doc, **PMSM, conditions=conditions)
            self.assertNotIn('p.bias_speed', rows)
            self.assertIn('applicable_conditions', blocked['p.bias_q'])
        rows, blocked = select(self.doc, **FIELD)
        self.assertIn('review_status', blocked['t.pending'])
        self.assertEqual(rows['t.short']['evidence_level'], 'engineering_hypothesis')
        self.assertEqual(rows['t.case_1217']['conclusion'], 'unresolved')
        for status in ('draft', 'rejected'):
            doc = deepcopy(self.doc)
            doc['cases'][0]['review_status'] = status
            self.assertNotIn('p.case_load', select(doc, **DUAL)[0])

    def test_exact_matches(self):
        for query, expected in [('StatusLIN', 't.status'), ('0x25', 't.status'),
                                ('ControlLIN', 't.control'), ('0xa6', 't.control'), ('38', 't.control'),
                                ('ERR_ST_OCU', 't.err_ocu'), ('t.bridge', 't.bridge')]:
            hit = retrieve(self.doc, query, limit=1, **FIELD)['hits'][0]
            self.assertTrue(hit['exact'])
            self.assertEqual(hit['entry']['id'], expected)

    def test_reciprocal_rank_fusion(self):
        result = retrieve(self.doc, '速度反馈偏置', **DUAL)
        self.assertEqual(result, retrieve(self.doc, '速度反馈偏置', **DUAL))
        first = result['hits'][0]
        self.assertEqual(first['entry']['id'], 'p.case_speed')
        self.assertEqual(set(first['ranks']), {'bm25', 'cosine'})
        for hit in result['hits']:
            self.assertAlmostEqual(hit['rrf'], sum(1 / (60 + r) for r in hit['ranks'].values()))
        scores = [h['rrf'] for h in result['hits']]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_snapshot_is_stable_scoped_and_freezable(self):
        saved = snapshot(self.doc, task='diagnosis', **DUAL)
        self.assertEqual(saved['sha256'], digest(saved['snapshot']))
        doc = deepcopy(self.doc)
        doc['facts'].reverse()
        self.assertEqual(saved, snapshot(doc, **PMSM, task='diagnosis', conditions=DUAL['conditions'][::-1]))
        self.assertNotEqual(saved['sha256'], snapshot(doc, task='test', **DUAL)['sha256'])
        self.assertNotEqual(saved['sha256'], snapshot(doc, task='diagnosis', **PMSM)['sha256'])
        doc['facts'][-1]['value'] += 1
        self.assertNotEqual(saved['sha256'], snapshot(doc, task='diagnosis', **DUAL)['sha256'])
        plan = json.loads((PROJECT / 'configs/pmsm-benchmark.example.json').read_text(encoding='utf-8'))
        plan['versions']['knowledge'] = saved['sha256']
        plan['configs'].extend(['data/knowledge.json', 'configs/knowledge.schema.json'])
        frozen = freeze(plan)
        self.assertEqual(verify_freeze(frozen), frozen['protocol_sha256'])

    def test_forward_interaction(self):
        result = trace_test(self.doc, EVENTS, **PMSM)
        self.assertEqual(result['merges'], {'net_torque': sorted(EVENTS)})
        h = result['H']
        self.assertEqual(set(h), {'c', 'a', 'pi', 'P', 'Q'})
        self.assertEqual(h['pi']['load_nm'], ['p.loading', 'p.mechanical', 'p.return'])
        self.assertIn('p.torque', h['pi']['reference_speed_rpm'])
        self.assertEqual(len(h['Q']['paired_controls']), 2)
        self.assertTrue(h['Q']['falsifiers'])
        self.assertEqual(h['Q']['specs'][0]['id'], 'p.recovery')
        self.assertTrue(all(edge['window'] and edge['source_refs'] for edge in h['P']))

    def test_path_guards(self):
        with self.assertRaises(ValueError):
            trace_test(self.doc, EVENTS, hops=2, **PMSM)
        for event in ['speed_bias', 'q_bias', 'is_ref', 'not_an_input']:
            with self.assertRaises(ValueError):
                trace_test(self.doc, [event], **PMSM)
        with self.assertRaises(ValueError):
            trace_test(self.doc, ['speed_bias', 'q_bias'], **DUAL)
        result = trace_test(self.doc, ['speed_bias', 'load_nm'], **DUAL)
        self.assertIn('net_torque', result['merges'])

    def diagnose(self, available, hops=8):
        return trace_diagnosis(self.doc, 'model_speed_rpm', available, hops=hops, **DUAL)

    def test_competing_signatures(self):
        result = self.diagnose(OBSERVED)
        self.assertEqual(result['conclusion'], 'unresolved')
        self.assertEqual({c['id'] for c in result['candidates']}, {'p.loading', 'p.bias_speed', 'p.bias_q'})
        self.assertTrue(all(c['status'] == 'distinguishable' for c in result['candidates']))
        self.assertTrue(all(p['usable'] for p in result['pairs']))
        self.assertEqual([c['id'] for c in self.diagnose(OBSERVED, 2)['candidates']], ['p.loading'])

    def test_missing_observations(self):
        for absent, ambiguous in [('controller_speed_rpm', 'p.bias_speed'), ('iq_raw_a', 'p.bias_q')]:
            result = self.diagnose(OBSERVED - {absent})
            self.assertEqual(result['recommendations'][0], absent)
            self.assertEqual({c['id'] for c in result['candidates'] if c['status'] == 'unresolved'},
                             {'p.loading', ambiguous})
        missing_load = self.diagnose(OBSERVED - {'load_nm'})
        self.assertEqual(missing_load['recommendations'][0], 'load_nm')
        self.assertEqual(next(c for c in missing_load['candidates'] if c['id'] == 'p.loading')['status'],
                         'unresolved')

    def test_field_abduction(self):
        result = trace_diagnosis(self.doc, 'low_side_pulses', ['GL1', 'GL2', 'GL3'], **FIELD)
        self.assertEqual(result['conclusion'], 'unresolved')
        self.assertEqual({c['id'] for c in result['candidates']},
                         {'t.overcurrent', 't.short', 't.phase_loss', 't.power', 't.startup'})
        self.assertEqual(set(result['recommendations'][:4]),
                         {'StatusLIN', 'independent_shunt', 'independent_phase_voltage', 'firmware_state'})
        self.assertTrue(result['requests'])
        for item in result['candidates']:
            self.assertEqual(item['status'], 'unresolved')
            self.assertIn('t.report', item['predictions'])
            self.assertTrue(item['unknowns'] and item['falsifiers'])
        self.assertIn('t.vds', result['evidence'])
        self.assertIn('t.sense', result['evidence'])
        self.assertFalse(trace_diagnosis(self.doc, 'low_side_pulses', **BOARD)['candidates'])

    def test_cli_envelopes(self):
        common = ['--object-id', PMSM['object_id'], '--object-version', PMSM['object_version']]
        for action, args, field in [('snapshot', ['--task', 'test'], 'sha256'),
                                    ('retrieve', ['--query', '调速', '--audit'], 'blocked'),
                                    ('trace-test', ['--events', *EVENTS], 'H'),
                                    ('trace-diagnosis', ['--symptom', 'model_speed_rpm'], 'candidates')]:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(['--json', 'knowledge', action, *common, *args]), 0)
            message = json.loads(out.getvalue())
            self.assertEqual(message['command'], 'knowledge')
            self.assertIn(field, message['result'])
            self.assertIsNone(message['experiment_status'])
            self.assertIsNone(message['record_status'])
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(main(['knowledge', 'trace-test', *common, '--events', 'iq_raw_a', '--json']), 2)
        self.assertEqual(json.loads(out.getvalue())['error']['stage'], 'execution')

    def test_lab_launcher(self):
        shell = shutil.which('pwsh') or 'powershell.exe'
        for command, bad_install in [('knowledge', False), ('knowledge', True), ('pmsm-benchmark', True)]:
            env = os.environ.copy()
            if bad_install:
                env['TYPHOON_HOME'] = str(PROJECT / 'tests' / 'absent-install')
            run = subprocess.run([shell, '-NoProfile', '-File', str(PROJECT / 'lab.ps1'),
                                  command, 'validate', '--json'], cwd=PROJECT, capture_output=True,
                                 env=env, timeout=30)
            self.assertEqual(run.returncode, 2 if bad_install else 0, run.stderr)
            message = json.loads(run.stdout)
            self.assertEqual(message['command'], command)
            self.assertEqual(message['schema_version'], 1)
            self.assertIsNone(message['run_dir'])
            if bad_install:
                self.assertEqual(message['error']['code'], 'launcher_error')
            else:
                self.assertEqual(message['result']['counts'], validate(self.doc))
                self.assertEqual(message['status'], 'passed')
