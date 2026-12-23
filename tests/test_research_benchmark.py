"""Offline evidence and protocol integrity checks, with disposable local fixtures."""
from copy import deepcopy
import io
import json
from pathlib import Path
from contextlib import redirect_stdout
import tempfile
import unittest

from typhoon_lab.cli import main
from typhoon_lab.pmsm_research import read
from typhoon_lab.research_benchmark import freeze, verify_freeze
from typhoon_lab.research_registry import build_registry, validate_registry
from typhoon_lab.utils import PROJECT, sha256, write_json


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=PROJECT / 'tests')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.raw = self.root / 'signal.csv'
        self.raw.write_bytes(b't,v\n0,1\n')
        self.other = self.root / 'other.csv'
        self.other.write_bytes(b't,v\n0,2\n')
        self.public = dict(id='a', kind='public_measurement', source=str(self.raw), config_family='normal',
                           acquisition_id='session-1', deterministic_rerun=False, split='dev')
        self.plan = read(PROJECT / 'configs/pmsm-benchmark.example.json')

    def cli(self, action, document):
        source = self.root / 'input.json'
        write_json(source, document)
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(['pmsm-benchmark', '--action', action, '--input', str(source), '--json'])
        self.assertEqual(code, 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result['command'], 'pmsm-benchmark')
        self.assertIsNone(result['experiment_status'])
        return result['result']

    def test_registry_build_and_validate(self):
        child = dict(self.public, id='case', kind='diagnosis', source=str(self.other), parent_id='a')
        doc = self.cli('build-registry', [self.public, child])['registry']
        self.assertEqual(self.cli('validate-registry', doc)['entries'], 2)
        self.assertEqual(doc['entries'][0]['source_sha256'], sha256(self.raw))
        self.raw.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            validate_registry(doc)
        with self.assertRaisesRegex(ValueError, 'inherit'):
            build_registry([self.public, dict(child, split='replay_only', acquisition_id='another')])

    def test_leakage(self):
        independent = dict(self.public, id='b', source=str(self.other), acquisition_id='other', split='holdout')
        for change in [dict(source=str(self.raw)), dict(acquisition_id='session-1'), dict(deterministic_rerun=True)]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'cross-split'):
                build_registry([self.public, {**independent, **change}])
        self.assertEqual(validate_registry(build_registry([self.public, independent])), 2)
        for change in [dict(split='test'), dict(deterministic_rerun=1), dict(id='a'), dict(acquisition_id='')]:
            with self.assertRaises(ValueError):
                build_registry([self.public, {**independent, **change}])

    def test_software_directory(self):
        entries = []
        for i, split in enumerate(('calibration', 'holdout')):
            path = self.root / str(i)
            write_json(path / 'manifest.json', {'kind': 'run'})
            write_json(path / 'config.json', {'model': 'pilot'})
            (path / 'waveforms.csv').write_bytes(bytes([i]))
            entries.append(dict(self.public, kind='software_run', source=str(path), id=str(i),
                                acquisition_id=str(i), split=split, config_family=str(i)))
        with self.assertRaisesRegex(ValueError, 'config_sha256'):
            build_registry(entries)
        doc = build_registry(entries[:1])
        write_json(self.root / '0/manifest.json', {'kind': 'run', 'changed': True})
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            validate_registry(doc)

    def test_protocol_roundtrip_and_tamper(self):
        for hypothesis in ('H1', 'H2', 'H3', 'H4'):
            plan = dict(self.plan, hypothesis=hypothesis, configs=[str(self.raw)])
            document = self.cli('freeze', plan)['freeze']
            expected = document['protocol_sha256']
            self.assertEqual(self.cli('verify-freeze', document)['protocol_sha256'], expected)
            with self.assertRaises(ValueError):
                verify_freeze(document, '0'*64)
            changed = deepcopy(document)
            changed['plan']['seeds'].append(999)
            with self.assertRaises(ValueError):
                verify_freeze(changed)
        self.raw.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            verify_freeze(document)

    def test_invalid_protocol(self):
        for key, bad in [('scenario', ''), ('versions', {}), ('budget', {'development': 1}),
                         ('budget', {'development': True, 'retest': 2}), ('seeds', [4, 4]),
                         ('permissions', ['read_truth']), ('observations', ['expected']), ('code', [])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                freeze({**self.plan, key: bad})

    def test_controlled_cli(self):
        job = dict(arm='llm', budget=2, seed=123)
        result = self.cli('search', job)
        self.assertEqual(result['answer_for']['choose'], 'point')
        job['answers'] = [dict(target_rpm=900, signed_gap_ms=-5, reason='first')]
        config = self.cli('search', job)['configuration']
        self.assertEqual(config['events'][0]['target'], 'load_torque_nm')
