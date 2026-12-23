"""Read-only P1-B difficulty calibration and retest checks on real run records."""
from collections import Counter
from math import sqrt

from .pmsm_research import read, relative, source_hashes
from .pmsm_scenarios import WINDOW_MS, prepare
from .pmsm_trial import score_run
from .research_benchmark import ExecutionLedger, digest, local_path, verify_freeze
from .research_registry import build_registry
from .utils import sha256


def wilson95(hits, n):
    if type(hits) is not int or type(n) is not int or not 0 <= hits <= n:
        raise ValueError('expected integer counts 0 <= hits <= n')
    if not n:
        return None
    z = 1.959963984540054
    mid = hits + z*z/2
    half = z * sqrt(hits*(n-hits)/n + z*z/4)
    return [0. if hits == 0 else (mid-half)/(n+z*z),
            1. if hits == n else (mid+half)/(n+z*z)]


def summarize(rows):
    """Only random draws support a binomial estimate. Keep all execution denominators."""
    valid = [r for r in rows if r['score']['violated'] is not None]
    failures = [r for r in valid if r['score']['violated']]
    hits = len(failures)
    censored = sum(r['score']['recovery_censored'] for r in failures)
    n = len(valid)
    draws = sum(r['role'] == 'random' for r in rows)
    if draws and draws != len(rows):
        raise ValueError('separate random draws from controls, probes and repeats')
    return dict(executions=len(rows), independent_samples=draws, valid_scores=n,
                execution_errors=sum(r['experiment_status'] == 'error' for r in rows),
                classifications=dict(Counter(r['score']['classification'] for r in rows)),
                satisfied=n-hits, violations=hits, exact_over_100_ms=hits-censored,
                censored_unrecovered=censored, hit_rate=hits/n if n else None,
                wilson95=wilson95(hits, n) if draws else None,
                minimum_search_value_ms=min((r['score']['search_value_ms'] for r in valid), default=None),
                satisfied_ids=[r['id'] for r in valid if not r['score']['violated']],
                violation_ids=[r['id'] for r in failures])


def _evaluate(case, run, protocol):
    manifest = read(run / 'manifest.json')
    if read(run / 'config.json') != case['config']:
        raise ValueError('configuration differs from frozen point')
    result = score_run(run, window_ms=WINDOW_MS)
    exp = result['source_experiment_status']
    check = read(run / 'verification.json')
    if (check['record_status'], check['experiment_status']) != (result['record_status'], exp):
        raise ValueError('saved and recomputed verification differ')
    if exp == 'error' or result['record_status'] != 'passed':
        hashes = {p: sha256(run / p) for p in ('manifest.json', 'config.json', 'waveforms.csv',
                  'events.json', 'capture.json', 'metrics.json', 'run.log') if (run / p).is_file()}
        observation = None
    else:
        if any(manifest['code_sha256'].get(k) != v for k, v in protocol['code_sha256'].items()):
            raise ValueError('run implementation differs from freeze')
        origin = read(local_path('models/origin.json'))['pmsm_software_preview']
        if manifest['model_origin']['sha256'] != origin['sha256']:
            raise ValueError('unexpected model origin')
        hashes = source_hashes(run)
        observation = read(run / 'metrics.json').get('fault_observation')
    hashes['verification.json'] = sha256(run / 'verification.json')
    row = {k: v for k, v in case.items() if k != 'config'}
    return dict(**row, run_dir=relative(run), source_sha256=hashes, experiment_status=exp,
                record_status=result['record_status'], score=result['score'], observation=observation)


def retests(rows):
    by_id = {r['id']: r for r in rows}
    pairs = []
    for r in rows:
        if r['role'] != 'retest':
            continue
        first = by_id[r['repeat_of']]
        a, b = first['score'], r['score']
        confirmed = (a['violated'] is not None and a['violated'] == b['violated']
                     and a['classification'] == b['classification'])
        pairs.append(dict(original=first['id'], repeat=r['id'], confirmed=confirmed,
                          violated=a['violated'] if confirmed else None,
                          same_waveform=confirmed and first['source_sha256']['waveforms.csv']
                          == r['source_sha256']['waveforms.csv']))
    return pairs


def calibrate(job):
    protocol = job['freeze']
    fingerprint = verify_freeze(protocol)
    expected = prepare(protocol['plan']['configs'][0])
    if fingerprint != expected['freeze']['protocol_sha256']:
        raise ValueError('unexpected P1-B protocol')
    cases = expected['cases']
    runs = job['runs']
    if not isinstance(runs, list) or len(runs) > len(cases):
        raise ValueError('invalid run schedule')
    ledger = ExecutionLedger(protocol['plan']['budget'])
    rows, entries = [], []
    for case, item in zip(cases, runs):
        if item['id'] != case['id']:
            raise ValueError('runs must follow the frozen schedule')
        row = _evaluate(case, local_path(item['run_dir']), protocol)
        phase = 'retest' if row['role'] == 'retest' else 'development'
        acquisition = row['source_sha256']['manifest.json']
        if not ledger.charge(acquisition, row['id'], phase, row['experiment_status'], row['record_status']):
            raise ValueError('cannot reuse an execution, including a copied run')
        rows.append(row)
        if row['record_status'] == 'passed' and row['experiment_status'] != 'error':
            entries.append(dict(id=row['id'], source=row['run_dir'], kind='software_run',
                                config_family=digest(case['config']), acquisition_id=acquisition,
                                deterministic_rerun=True, split='calibration'))
    groups = {}
    for row in rows:
        groups.setdefault(row['family'] + '-' + row['role'], []).append(row)
    complete = len(runs) == len(cases)
    valid = all(r['score']['violated'] is not None for r in rows)
    return dict(protocol_sha256=fingerprint, workflow_status=(
                    'pending' if not complete else 'completed' if valid else 'incomplete'),
                ledger=ledger.summary(), groups={k: summarize(v) for k, v in groups.items()},
                retests=retests(rows), runs=rows, registry=build_registry(entries) if entries else None)
