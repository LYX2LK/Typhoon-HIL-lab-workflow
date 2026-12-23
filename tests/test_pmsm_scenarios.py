"""Offline P1-B checks. No simulator, archived run or service needed."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import math
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from typhoon_lab.adapters import describe_capabilities, get_adapter
from typhoon_lab.cli import main
from typhoon_lab.config import validate_config
from typhoon_lab.pmsm_fault import PMSMFeedbackAdapter
from typhoon_lab.pmsm_research import read
from typhoon_lab.pmsm_scenario_calibration import calibrate, retests, summarize, wilson95
from typhoon_lab.pmsm_scenarios import axes, configuration, draw, prepare, schedule, validate_window
from typhoon_lab.pmsm_scoring import actual_events, score_recovery
from typhoon_lab.research_registry import validate_registry
from typhoon_lab.utils import PROJECT, sha256, write_json

SPEC = PROJECT / 'configs/pmsm_scenarios.json'


class SignedBiasTests(unittest.TestCase):
    def test_capability_and_validation_match(self):
        for path in ('pmsm_feedback/normal', 'pmsm_comparison/normal'):
            raw = read(PROJECT / f'configs/{path}.json')
            fields = describe_capabilities(get_adapter(raw['model']))['configuration_fields']
            limits = fields['fault']['bias_rpm']
            self.assertEqual((limits['minimum'], limits['maximum']), (-300, 300))
            for bias in (-300, -55, 0, 42, 300):
                raw['fault']['bias_rpm'] = bias
                self.assertEqual(validate_config(raw)['fault']['bias_rpm'], bias)
            for bias in (-301, 301, True, float('nan')):
                raw['fault']['bias_rpm'] = bias
                with self.assertRaises(ValueError):
                    validate_config(raw)

    def test_two_nonzero_paths_rejected(self):
        c = read(PROJECT / 'configs/pmsm_comparison/normal.json')
        c['fault'].update(bias_rpm=-42, bias_a=-5)
        with self.assertRaisesRegex(ValueError, 'one active bias'):
            validate_config(c)

    def observe(self, rpm, sign=1):
        c = configuration(read(SPEC), 'S2', [2110, 10, 400, rpm])
        t = np.arange(80000) / 100000
        ref = np.where(t >= .24005, 2110., 1550.)
        step = np.where(t >= .40005, rpm, 0.)
        true = ref - step
        k = math.pi / 30
        data = dict(t_simulation_s=t, Reference_rad_s=ref*k, MechanicalSpeed_rad_s=true*k,
                    SpeedFeedback_rad_s=(true + sign*step)*k, FeedbackBias_rad_s=step*k)
        obs = PMSMFeedbackAdapter.observe_bias(data, c)
        probe = dict(speed=obs, current=dict(requested=c['fault'], injection_verified=True,
                                             observed_at_s=None),
                     observed_at_s=obs['observed_at_s'], injection_verified=obs['injection_verified'])
        event = dict(c['events'][0], observed_at_s=.24005, status='passed')
        return data, dict(events=[event], fault_observation=probe), c

    def test_negative_bias_direction_and_onset(self):
        for rpm in (-55, -42, 42, 55):
            data, metrics, c = self.observe(rpm)
            speed = metrics['fault_observation']['speed']
            self.assertTrue(speed['injection_verified'])
            self.assertAlmostEqual(speed['true_tracking_mean_error_rpm'], -rpm)
            self.assertAlmostEqual(speed['used_feedback_mean_error_rpm'], 0)
            self.assertAlmostEqual(np.mean((data['SpeedFeedback_rad_s'] -
                                            data['MechanicalSpeed_rad_s'])[-10000:])*30/math.pi, rpm)
            events = actual_events(metrics, c)
            self.assertEqual([e['observed_at_s'] for e in events], [.24005, .40005])
            score = score_recovery(data, metrics, c, window_ms=300)
            self.assertEqual(score['last_event_observed_s'], .40005)
            self.assertEqual(score['violated'], abs(rpm) == 55)
            self.assertEqual(score['recovery_censored'], abs(rpm) == 55)

    def test_wrong_sign_excluded(self):
        data, metrics, c = self.observe(-55, -1)
        self.assertFalse(metrics['fault_observation']['injection_verified'])
        self.assertEqual(score_recovery(data, metrics, c)['classification'], 'event_not_applied')

    def test_zero_is_not_a_transition(self):
        data, metrics, c = self.observe(0)
        self.assertEqual(len(actual_events(metrics, c)), 1)
        self.assertEqual(score_recovery(data, metrics, c)['last_event_observed_s'], .24005)


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.spec = read(SPEC)

    def test_three_event_sequence(self):
        for values in self.spec['S1']['probes'].values():
            c = configuration(self.spec, 'S1', values)
            self.assertNotIn('fault', c)
            a, b, d = c['events']
            self.assertEqual((a['target'], b['target'], d['target']),
                             ('reference_speed_rpm', 'load_torque_nm', 'reference_speed_rpm'))
            self.assertGreater(a['value'], c['parameters']['reference_speed_rpm'])
            self.assertLess(d['value'], a['value'])
            self.assertLess(d['at_s'] - a['at_s'], .1)
            self.assertGreaterEqual(c['capture']['duration_s'] - d['at_s'], .3)

    def test_feedback_grid_and_matched_controls(self):
        for family, key in (('S2', 'bias_rpm'), ('S3', 'bias_a')):
            for bias in axes(self.spec, family)['bias']:
                c = configuration(self.spec, family, [2700, 100, 260, bias])
                self.assertEqual(c['fault'][key], bias)
                self.assertEqual(len(c['events']), 2)
                self.assertGreater(c['events'][-1]['at_s'], c['fault']['at_s'])
                self.assertEqual(c['events'][-1]['value'], .1)
                self.assertEqual(c['fault']['bias_a'] * c['fault']['bias_rpm'], 0)
            with self.assertRaises(ValueError):
                configuration(self.spec, family, [2700, 100, 260, 301])

    def test_complete_observation_guard(self):
        for family in ('S1', 'S2', 'S3'):
            c = configuration(self.spec, family, draw(self.spec, family, random.Random(17)))
            if family == 'S1':
                last = c['events'][-1]
            else:
                last = c['fault']
                last['bias_rpm' if family == 'S2' else 'bias_a'] = -1
            last['at_s'] = .49975
            validate_window(c)
            for at in (.4998, .5, .50005):
                last['at_s'] = at
                with self.assertRaisesRegex(ValueError, '300 ms'):
                    validate_window(c)

    def test_zero_bias_uses_last_actual_command(self):
        c = configuration(self.spec, 'S2', [2110, 100, 400, 0])
        c['fault']['at_s'] = .55
        validate_window(c)
        c['events'][-1]['at_s'] = .501
        with self.assertRaisesRegex(ValueError, '300 ms'):
            validate_window(c)

    def test_preserve_criteria_and_family(self):
        c = configuration(self.spec, 'S2', [2110, 10, 400, -55])
        for key, value in [('settle_after_change_s', .09), ('max_speed_error_rpm', 49)]:
            altered = deepcopy(c)
            altered['acceptance'][key] = value
            with self.assertRaises(ValueError):
                validate_window(altered)
        self.spec['S2']['bias_field'] = 'bias_a'
        with self.assertRaises(ValueError):
            schedule(self.spec)

    def test_fixed_draws_and_repeats(self):
        cases = schedule(self.spec)
        self.assertEqual(cases, schedule(self.spec))
        random_cases = [x for x in cases if x['role'] == 'random']
        self.assertEqual(len(random_cases), 12)
        self.assertEqual(len({tuple(x['point'].values()) for x in random_cases}), 12)
        self.assertEqual({np.sign(x['point']['bias']) for x in random_cases}, {-1, 1})
        by_id = {x['id']: x['config'] for x in cases}
        repeats = [x for x in cases if x['role'] == 'retest']
        self.assertEqual(len(repeats), 2)
        for x in repeats:
            self.assertEqual(x['config'], by_id[x['repeat_of']])
        self.spec['seed'] += 1
        self.assertNotEqual(cases, schedule(self.spec))


def fixture_score(value):
    if value is None:
        return dict(classification='invalid_record', violated=None, search_value_ms=None)
    censored = value == 'censored'
    return dict(classification='censored_unrecovered' if censored else 'recovered',
                violated=censored or value > 100, recovery_censored=censored,
                search_value_ms=-180 if censored else 100-value)


class CalibrationTests(unittest.TestCase):
    def test_wilson_reference_and_limits(self):
        low, high = wilson95(6, 12)
        self.assertAlmostEqual(low, .2537815976)
        self.assertAlmostEqual(high, .7462184024)
        self.assertEqual(wilson95(0, 12)[0], 0)
        self.assertEqual(wilson95(12, 12)[1], 1)
        self.assertIsNone(wilson95(0, 0))
        for pair in [(True, 1), (1, 0), (-1, 1), (1, 2.5)]:
            with self.assertRaises(ValueError):
                wilson95(*pair)

    def test_denominators_errors_and_censoring(self):
        rows = [dict(id=str(i), role='random', score=fixture_score(t),
                     experiment_status='error' if t is None else 'failed')
                for i, t in enumerate([100, 100.01, 'censored', None])]
        result = summarize(rows)
        self.assertEqual((result['independent_samples'], result['valid_scores'],
                          result['execution_errors']), (4, 3, 1))
        self.assertEqual(result['satisfied_ids'], ['0'])
        self.assertEqual(result['violation_ids'], ['1', '2'])
        self.assertEqual(result['exact_over_100_ms'], 1)
        self.assertEqual(result['censored_unrecovered'], 1)
        self.assertEqual(result['minimum_search_value_ms'], -180)
        self.assertEqual(result['hit_rate'], 2/3)
        self.assertEqual(result['wilson95'], wilson95(2, 3))
        self.assertIsNone(summarize(rows[3:])['hit_rate'])
        self.assertIsNone(summarize(rows[3:])['minimum_search_value_ms'])

    def test_probes_and_random_must_be_separate(self):
        r = dict(id='control', role='control', score=fixture_score(32), experiment_status='passed')
        self.assertIsNone(summarize([r])['wilson95'])
        with self.assertRaises(ValueError):
            summarize([r, dict(r, role='random')])

    def test_distinct_retest_outcomes(self):
        first = dict(id='orig', role='control', score=fixture_score(120), source_sha256={'waveforms.csv': 'a'})
        repeat = dict(first, id='again', role='retest', repeat_of='orig')
        self.assertTrue(retests([first, repeat])[0]['same_waveform'])
        repeat['source_sha256'] = {'waveforms.csv': 'b'}
        self.assertTrue(retests([first, repeat])[0]['confirmed'])
        for t in (20, 'censored', None):
            repeat['score'] = fixture_score(t)
            self.assertFalse(retests([first, repeat])[0]['confirmed'])


class CalibrationEntryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=PROJECT / 'tests')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = prepare(SPEC)
        self.job = dict(freeze=self.plan['freeze'], runs=[])

    def cli(self, action, path):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(['pmsm-benchmark', '--action', action, '--input', str(path), '--json'])
        response = json.loads(out.getvalue())
        self.assertEqual(code, 0, response.get('error'))
        self.assertIsNone(response['experiment_status'])
        return response['result']

    def test_frozen_plan_and_empty_prefix(self):
        result = self.cli('scenarios', SPEC)
        self.assertEqual(result['freeze'], self.job['freeze'])
        self.assertEqual(result['cases'], self.plan['cases'])
        write_json(self.root / 'job.json', self.job)
        report = self.cli('calibrate', self.root / 'job.json')
        self.assertEqual(report['workflow_status'], 'pending')
        self.assertEqual(report['ledger']['remaining'], {'development': 25, 'retest': 2})
        self.assertIsNone(report['registry'])

    def test_wrong_order_and_freeze_rejected(self):
        self.job['runs'] = [dict(id='S2-draw01', run_dir=str(self.root))]
        with self.assertRaisesRegex(ValueError, 'schedule'):
            calibrate(self.job)
        self.job['freeze']['plan']['seeds'][0] += 1
        with self.assertRaisesRegex(ValueError, 'freeze'):
            calibrate(self.job)

    def fixture(self, case, state='passed'):
        path = self.root / case['id']
        write_json(path / 'config.json', case['config'])
        write_json(path / 'manifest.json', dict(kind='run', id=case['id'], status=state,
                   code_sha256=self.job['freeze']['code_sha256'],
                   model_origin=read(PROJECT / 'models/origin.json')['pmsm_software_preview']))
        write_json(path / 'verification.json', dict(experiment_status=state,
                   record_status='failed' if state == 'error' else 'passed'))
        if state != 'error':
            for file in ('metrics.json', 'events.json', 'capture.json'):
                write_json(path / file, {})
            (path / 'waveforms.csv').write_bytes(b't,x\n0,1\n')
        self.job['runs'].append(dict(id=case['id'], run_dir=str(path)))
        return path

    def test_execution_error_charges_budget_without_waveform(self):
        self.fixture(self.plan['cases'][0], 'error')
        report = calibrate(self.job)
        self.assertEqual(report['ledger']['execution_errors'], 1)
        self.assertEqual(report['ledger']['remaining']['development'], 24)
        self.assertEqual(report['groups']['S2-control']['valid_scores'], 0)
        self.assertIsNone(report['registry'])

    @patch('typhoon_lab.pmsm_scenario_calibration.score_run')
    def test_complete_schedule_registry_and_reuse_rejection(self, score):
        score.return_value = dict(record_status='passed', source_experiment_status='passed',
                                  score=fixture_score(20))
        for case in self.plan['cases']:
            self.fixture(case)
        path = self.root / 'job.json'
        write_json(path, self.job)
        report = self.cli('calibrate', path)
        self.assertEqual(report['workflow_status'], 'completed')
        self.assertEqual(report['ledger']['executions'], 27)
        self.assertEqual(report['ledger']['retest'], 2)
        self.assertEqual(report['groups']['S2-random']['valid_scores'], 12)
        self.assertEqual(report['groups']['S1-probe']['independent_samples'], 0)
        self.assertEqual(report['groups']['S3-probe']['executions'], 4)
        self.assertEqual(validate_registry(report['registry']), 27)
        self.assertEqual(report['runs'][0]['source_sha256']['metrics.json'],
                         sha256(self.root / 'S2-zero' / 'metrics.json'))
        self.assertEqual(score.call_args.kwargs, {'window_ms': 300})
        self.job['runs'][4]['run_dir'] = self.job['runs'][2]['run_dir']
        with self.assertRaisesRegex(ValueError, 'conflicting facts for one execution'):
            calibrate(self.job)

    @patch('typhoon_lab.pmsm_scenario_calibration.score_run')
    def test_reject_config_or_code_mismatch(self, score):
        path = self.fixture(self.plan['cases'][0])
        score.return_value = dict(record_status='passed', source_experiment_status='passed',
                                  score=fixture_score(20))
        manifest = read(path / 'manifest.json')
        manifest['code_sha256'] = {}
        write_json(path / 'manifest.json', manifest)
        with self.assertRaisesRegex(ValueError, 'implementation'):
            calibrate(self.job)
        write_json(path / 'config.json', self.plan['cases'][1]['config'])
        with self.assertRaisesRegex(ValueError, 'configuration'):
            calibrate(self.job)

