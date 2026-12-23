"""Offline regression of D.1, six search policies and four diagnostic arms."""
import io
import json
import math
from contextlib import redirect_stdout
import unittest

import numpy as np

from typhoon_lab.benchmark_cli import controlled, dispatch
from typhoon_lab.cli import main
from typhoon_lab.diagnostic_tools import ObservationTools, UNITS
from typhoon_lab.pmsm_diagnosis_trial import diagnose
from typhoon_lab.pmsm_scoring import score_recovery, search_rank
from typhoon_lab.pmsm_search_trial import ARMS, Search
from typhoon_lab.research_benchmark import ExecutionLedger
from typhoon_lab.utils import PROJECT


def waveform(recovery=45, end=300, error=100):
    ms = np.arange(end + 1)
    return dict(t_simulation_s=ms / 1000, MechanicalSpeed_rad_s=np.where(ms < recovery, error*math.pi/30, 0.),
                Reference_rad_s=np.zeros(len(ms)))


def commands(at=0):
    return {'events': [{'status': 'passed', 'observed_at_s': at}]}


class ScoringTests(unittest.TestCase):
    def test_recovery_and_stable_tail(self):
        data = waveform()
        result = score_recovery(data, commands())
        self.assertEqual((result['classification'], result['recovery_ms'], result['recovery_margin_ms']),
                         ('recovered', 45, 55))
        self.assertAlmostEqual(result['excess_integral_rpm_s'], 2.225)
        data['MechanicalSpeed_rad_s'][279] = 100
        late = score_recovery(data, commands())
        self.assertEqual(late['recovery_ms'], 280)
        self.assertTrue(late['violated'])
        data['MechanicalSpeed_rad_s'][280] = 100
        self.assertTrue(score_recovery(data, commands())['recovery_censored'])

    def test_independent_zero_boundary(self):
        exact = score_recovery(waveform(100), commands(), window_ms=120)
        censored = score_recovery(waveform(101), commands(), window_ms=120)
        for result in (exact, censored):
            self.assertEqual(result['search_value_ms'], 0)
        self.assertFalse(exact['violated'])
        self.assertEqual(exact['recovery_margin_ms'], 0)
        self.assertTrue(censored['violated'])
        self.assertIsNone(censored['recovery_margin_ms'])

    def test_band_and_truncation(self):
        data = waveform(300, error=50)
        data['MechanicalSpeed_rad_s'][201] = 100
        score = score_recovery(data, commands(), window_ms=200)
        self.assertEqual(score['recovery_ms'], 0)
        self.assertEqual(score['excess_integral_rpm_s'], 0)

    def test_censored_rank_uses_fixed_excess_integral(self):
        a, b = [score_recovery(waveform(400, error=e), commands(), window_ms=200) for e in (100, 200)]
        self.assertEqual(a['classification'], 'censored_unrecovered')
        self.assertIsNone(a['recovery_ms'])
        self.assertEqual(a['search_value_ms'], -80)
        self.assertTrue(a['violated'] and a['recovery_censored'])
        self.assertLess(search_rank(b), search_rank(a))

    def test_insufficient_horizon(self):
        for end, window in ((119, 119), (119, 120), (299, 300)):
            result = score_recovery(waveform(400, end), commands(), window_ms=window)
            self.assertEqual(result['classification'], 'insufficient_horizon')
            self.assertIsNone(result['violated'])
            self.assertIsNone(result['search_value_ms'])

    def test_missing_command_or_injection(self):
        for metrics, config in [(commands(None), {}), ({'events': []}, {'events': [{}]}),
                                (commands(), {'fault': {'bias_rpm': 42}}),
                                (dict(commands(), fault_observation=dict(injection_verified=False,
                                                                        observed_at_s=.1)), {})]:
            result = score_recovery(waveform(), metrics, config)
            self.assertEqual(result['classification'], 'event_not_applied')
            self.assertIsNone(result['violated'])

    def test_last_injection_and_zero_control(self):
        m = commands(.02)
        m['fault_observation'] = dict(injection_verified=True, observed_at_s=.1, requested={'bias_a': -2})
        result = score_recovery(waveform(150, 400), m)
        self.assertEqual(result['recovery_ms'], 50)
        self.assertEqual(len(result['events']), 2)
        m['fault_observation'].update(observed_at_s=None, requested={'bias_a': 0})
        self.assertEqual(score_recovery(waveform(150, 400), m)['recovery_ms'], 130)

    def test_invalid_samples(self):
        for key, val in (('t_simulation_s', 0), ('MechanicalSpeed_rad_s', np.inf), ('Reference_rad_s', np.nan)):
            data = waveform()
            data[key][1] = val
            self.assertEqual(score_recovery(data, commands())['classification'], 'invalid_record')
        self.assertEqual(score_recovery(waveform(), commands(float('nan')))['classification'], 'invalid_record')
        data = waveform()
        data['t_simulation_s'][3] += .0001
        self.assertEqual(score_recovery(data, commands())['classification'], 'invalid_record')

    def test_shared_ledger(self):
        ledger = ExecutionLedger({'development': 1, 'retest': 1})
        args = ('development', 'failed', 'passed')
        self.assertTrue(ledger.charge('A', 'coverage', *args))
        self.assertFalse(ledger.charge('A', 'search', *args))
        with self.assertRaises(ValueError):
            ledger.charge('B', 'search', *args)
        with self.assertRaises(ValueError):
            ledger.charge('A', 'search', 'retest', 'passed', 'passed')
        ledger.charge('B', 'reproduction', 'retest', 'error', None)
        summary = ledger.summary()
        self.assertEqual(summary['executions'], 2)
        for key in ('execution_errors', 'performance_failures', 'consistent_records', 'unchecked_records',
                    'development', 'retest'):
            self.assertEqual(summary[key], 1)


class TrialTests(unittest.TestCase):
    def test_all_search_policies(self):
        def respond(packet):
            if packet['choose'] == 'point':
                return dict(target_rpm=800+len(packet['history']), signed_gap_ms=0, reason='test')
            return dict(mode='simultaneous', rpm_bounds=[700, 900], reason='test')

        for arm in ARMS:
            with self.subTest(arm=arm):
                configs = []

                def evaluate(config):
                    configs.append(config)
                    return dict(run_id=str(len(configs)), experiment_status='passed', record_status='passed',
                                score=score_recovery(waveform(400), commands()))

                trial = Search(arm, evaluate, respond, budget=4)
                output = trial.run()
                self.assertEqual(len(configs), 4)
                self.assertEqual(output['summary']['minimum_search_value_ms'], -180)
                self.assertIsNone(output['summary']['minimum_margin_ms'])
                self.assertEqual(output['summary']['violations'], 4)
                self.assertEqual(output['budget']['executions'], 4)
                self.assertTrue(all(len(r['consumers']) == 2 for r in trial.ledger.entries.values()))

    def test_bounded_bad_proposals_and_repeated_point(self):
        job = dict(arm='llm', budget=2, seed=3, answers=[{}]*4)
        output = controlled('search', job)
        self.assertEqual(output['workflow_status'], 'incomplete')
        self.assertEqual(output['budget']['executions'], 0)
        self.assertEqual(len(output['proposals']), 4)
        job.update(arm='random')
        self.assertIn('configuration', controlled('search', job))
        trial = Search('random', lambda c: dict(run_id='X', experiment_status='error', record_status=None))
        trial.measure([700, 1])
        trial.measure([700.1, 1])
        self.assertEqual(trial.ledger.summary()['execution_errors'], 1)
        self.assertEqual(trial.report()['summary']['valid_scores'], 0)

    def test_diagnosis(self):
        units = {**UNITS, 'iq_used_a': 'A', 'iq_raw_a': 'A'}
        data = {k: np.zeros(700) for k in units}
        data.update(time_s=np.arange(700)/1000, controller_speed_rpm=np.full(700, 42.))
        tool = ObservationTools(data, units, units=units)
        for arm in ('fixed', 'adaptive', 'direct', 'hypothesis'):
            def respond(packet):
                self.assertNotIn('expected', packet)
                if not packet['history']:
                    extra = {} if arm == 'direct' else dict(hypotheses=['speed', 'baseline'],
                                    predictions=dict(speed='outside_band', baseline='inside_band'))
                    return dict(action='query', query='S', reason='check', **extra)
                extra = {} if arm == 'direct' else dict(hypotheses=['speed'])
                return dict(action='finish', decision='speed', evidence_ids=['S'], reason='observed', **extra)

            result = diagnose('T01', tool, arm, respond)
            self.assertEqual(result['decision'], 'speed')
            self.assertEqual(result['queries'], 1)
            self.assertEqual(result['steps'][0]['state_after'], ['speed'])
        hidden = ObservationTools(data, set(units)-{'controller_speed_rpm'}, units=units)
        self.assertEqual(diagnose('T01', hidden, 'adaptive')['decision'], 'U')
        self.assertIsNotNone(diagnose('T01', hidden, 'direct', respond)['error'])
        invalid = lambda packet: dict(action='finish', decision='speed', evidence_ids=[], reason='guess')
        self.assertIsNotNone(diagnose('T01', tool, 'direct', invalid)['error'])


TASK = PROJECT / 'results/agent-tasks/20261122-101054-pmsm-method-comparison-de89'
BIAS42 = PROJECT / 'results/20261122-104719-pmsm_feedback_comparison-509eae'
BIAS55 = PROJECT / 'results/20261122-104427-pmsm_feedback_comparison-e1faab'


class HistoricalTests(unittest.TestCase):
    @unittest.skipUnless((TASK / 'search').is_dir(), 'local six-arm archive absent')
    def test_all_36_legacy_scores_and_summaries(self):
        result = dispatch('replay-search', TASK / 'search')
        self.assertEqual(result['matched'], 36)
        self.assertEqual(result['budget']['executions'], 36)
        self.assertEqual([result['summary'][k]['coverage_cells_of_9'] for k in ARMS], [5, 6, 4, 4, 2, 3])
        self.assertAlmostEqual(min(x['minimum_margin_ms'] for x in result['summary'].values()), 60)

    @unittest.skipUnless((TASK / 'diagnosis-fresh-r3').is_dir(), 'local diagnosis archive absent')
    def test_diagnosis_replay(self):
        result = dispatch('replay-diagnosis', TASK / 'diagnosis-fresh-r3')
        self.assertEqual(result['matched'], 32)
        self.assertEqual(result['summary']['hypothesis']['errors'], 6)

    def check_bias(self, path):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(['--json', 'pmsm-benchmark', '--action', 'score', '--input', str(path)])
        self.assertEqual(code, 0)
        response = json.loads(output.getvalue())
        self.assertEqual(response['record_status'], 'passed')
        self.assertIsNone(response['experiment_status'])
        self.assertEqual(response['result']['source_experiment_status'], 'failed')
        score = response['result']['score']
        self.assertAlmostEqual(score['last_event_observed_s'], .400051)
        self.assertEqual(len(score['events']), 2)
        return score

    @unittest.skipUnless(BIAS42.is_dir(), 'local +42 archive absent')
    def test_42(self):
        score = self.check_bias(BIAS42)
        self.assertAlmostEqual(score['recovery_ms'], 35.05)
        self.assertAlmostEqual(score['recovery_margin_ms'], 64.95)
        self.assertFalse(score['violated'])
        result = controlled('diagnose', dict(arm='adaptive', run=str(BIAS42)))
        self.assertEqual(result['outcome']['decision'], 'speed')

    @unittest.skipUnless(BIAS55.is_dir(), 'local +55 archive absent')
    def test_55(self):
        score = self.check_bias(BIAS55)
        self.assertEqual(score['classification'], 'censored_unrecovered')
        self.assertEqual(score['search_value_ms'], -180)
        self.assertTrue(score['violated'])
