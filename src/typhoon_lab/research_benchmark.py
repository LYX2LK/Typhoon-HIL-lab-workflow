"""Shared H1-H4 freeze, file provenance and actual-execution accounting."""
from collections import Counter
from copy import deepcopy
import hashlib
import json

from .utils import PROJECT, sha256


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def local_path(value):
    path = (PROJECT / value).resolve()
    if not path.is_relative_to(PROJECT):
        raise ValueError('source outside project')
    return path


def _name(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError('nonempty, trimmed identifier required')
    return value


def _names(values, *, empty=False):
    if not isinstance(values, list) or (not empty and not values) or len(set(map(_name, values))) != len(values):
        raise ValueError('expected distinct names')


def _budget(budget):
    if (not isinstance(budget, dict) or set(budget) != {'development', 'retest'}
            or any(type(n) is not int or n < 0 for n in budget.values()) or not sum(budget.values())):
        raise ValueError('invalid development or retest allocation')
    return budget.copy()


class ExecutionLedger:
    """Single coordinator. An error spends its original allocation, never a second one."""
    def __init__(self, budget):
        self.remaining = _budget(budget)
        self.entries = {}

    def charge(self, run_id, consumer, phase, experiment_status, record_status):
        _name(run_id)
        _name(consumer)
        if (phase not in self.remaining or experiment_status not in ('passed', 'failed', 'error')
                or record_status not in (None, 'passed', 'failed', 'error')):
            raise ValueError('unknown execution status or allocation')
        facts = dict(phase=phase, experiment_status=experiment_status, record_status=record_status)
        if run_id in self.entries:
            old = self.entries[run_id]
            if any(old[k] != v for k, v in facts.items()):
                raise ValueError('conflicting facts for one execution')
            if consumer not in old['consumers']:
                old['consumers'].append(consumer)
            return False
        if not self.remaining[phase]:
            raise ValueError('execution allocation exhausted')
        self.remaining[phase] -= 1
        self.entries[run_id] = {**facts, 'consumers': [consumer]}
        return True

    def summary(self):
        rows = self.entries.values()
        exp = Counter(r['experiment_status'] for r in rows)
        records = Counter(r['record_status'] for r in rows)
        return dict(executions=len(rows), remaining=self.remaining.copy(),
                    **{p: sum(r['phase'] == p for r in rows) for p in self.remaining},
                    execution_errors=exp['error'], performance_failures=exp['failed'],
                    performance_passes=exp['passed'], consistent_records=records['passed'],
                    record_errors=records['failed'] + records['error'], unchecked_records=records[None])


def freeze(plan):
    """Canonical protocol fingerprint binds metadata and current source bytes."""
    fields = {'hypothesis', 'scenario', 'versions', 'algorithms', 'budget', 'seeds',
              'observations', 'permissions', 'code', 'configs'}
    if not isinstance(plan, dict) or set(plan) != fields or plan['hypothesis'] not in ('H1', 'H2', 'H3', 'H4'):
        raise ValueError('invalid experiment definition')
    _name(plan['scenario'])
    versions = plan['versions']
    if not isinstance(versions, dict) or set(versions) != {'criteria', 'metrics', 'knowledge', 'model'}:
        raise ValueError('missing protocol versions')
    for version in versions.values():
        _name(version)
    _budget(plan['budget'])
    seeds = plan['seeds']
    if (not isinstance(seeds, list) or not seeds or any(type(n) is not int or not 0 <= n < 2**32 for n in seeds)
            or len(set(seeds)) != len(seeds)):
        raise ValueError('distinct unsigned 32-bit seeds required')
    for field in ('algorithms', 'observations', 'permissions', 'code', 'configs'):
        _names(plan[field], empty=field == 'permissions')
    private = {'truth', 'ground_truth', 'true_mechanism', 'label', 'injection_label', 'expected',
               'source_waveform', 'source_id', 'acquisition_id', 'config_family', 'split'}
    if (set(map(str.casefold, plan['observations'])) & private
            or not set(plan['permissions']) <= {'query', 'propose', 'execute', 'retest', 'retrieve'}):
        raise ValueError('forbidden observation or permission')
    body = {'schema_version': 1, 'plan': deepcopy(plan)}
    for key in ('code', 'configs'):
        body[key + '_sha256'] = {p: sha256(local_path(p)) for p in plan[key]}
    return {**body, 'protocol_sha256': digest(body)}


def verify_freeze(document, expected_sha256=None):
    actual = freeze(document['plan'])
    if digest(document) != digest(actual) or (
            expected_sha256 is not None and actual['protocol_sha256'] != expected_sha256):
        raise ValueError('protocol or bound files differ from freeze')
    return actual['protocol_sha256']
