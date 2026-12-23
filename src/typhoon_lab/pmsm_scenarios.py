"""P1-B software scenarios. Freeze the complete draw schedule before acquisition."""
import random

from .config import validate_config
from .pmsm_preview import PERIOD
from .pmsm_research import read
from .research_benchmark import freeze, local_path
from .utils import PROJECT

WINDOW_MS = 300
SPEED = 'reference_speed_rpm'
LOAD = 'load_torque_nm'
SOURCES = ('pmsm_scenarios', 'pmsm_scenario_calibration', 'pmsm_scoring', 'pmsm_trial', 'research_benchmark',
           'research_registry', 'pmsm_preview', 'pmsm_fault', 'pmsm_current_fault',
           'pmsm_feedback_comparison', 'config', 'runtime', 'records', 'analysis',
           'pmsm_research', 'adapters/__init__', 'versions', 'utils', 'benchmark_cli', 'cli')


def validate_window(raw):
    c = validate_config(raw)
    a = c['acceptance']
    if (a.get('window_policy') != 'event_group' or a['settle_after_change_s'] != .1
            or a['max_speed_error_rpm'] != 50):
        raise ValueError('P1-B requires grouped events, 100 ms and 50 rpm')
    times = [e['at_s'] for e in c['events']]
    f = c.get('fault')
    if f and (f.get('bias_a') or f.get('bias_rpm')):
        times.append(f['at_s'])
    cap = c['capture']
    # Reserve the event detector tolerance and one more sample for the capture end.
    guard = 4 * PERIOD + 2 / cap['sample_rate_hz']
    if not times or cap['duration_s'] - max(times) + 1e-12 < WINDOW_MS / 1000 + guard:
        raise ValueError('need a complete 300 ms after the last observed event')
    return c


def axes(spec, family):
    if family == 'S1':
        section = spec[family]
        values = section['axes']
    elif family in ('S2', 'S3'):
        section = spec['feedback']
        values = [*section['axes'], spec[family]['bias_axis']]
    else:
        raise ValueError('unknown scenario family')
    return dict(zip(section['fields'], values, strict=True))


def _event(at_ms, target, value):
    return dict(at_s=at_ms / 1000, target=target, value=value)


def configuration(spec, family, values):
    space = axes(spec, family)
    point = dict(zip(space, values, strict=True))
    if any(type(x) not in (float, int) or x not in space[k] for k, x in point.items()):
        raise ValueError('point outside scenario axes')
    c = read(local_path(spec['template']))
    p = c['parameters']
    if family == 'S1':
        s = spec['S1']
        c['model'] = 'pmsm_software_preview'
        del c['fault']
        p[SPEED] = s['initial_rpm']
        start = s['accelerate_ms']
        load = start + point['to_load_ms']
        brake = load + point['to_brake_ms']
        if not (start < load < brake and point['peak_rpm'] > max(p[SPEED], point['final_rpm'])
                and point['load_mNm'] / 1000 > p[LOAD]):
            raise ValueError('expected acceleration, loading and deceleration')
        c['events'] = [_event(start, SPEED, point['peak_rpm']),
                       _event(load, LOAD, point['load_mNm'] / 1000),
                       _event(brake, SPEED, point['final_rpm'])]
    else:
        s = spec['feedback']
        p[SPEED] = s['initial_rpm']
        c['events'] = [_event(s['speed_ms'], SPEED, point['target_rpm'])]
        load = point['load_mNm'] / 1000
        if load != p[LOAD]:
            c['events'].append(_event(s['load_ms'], LOAD, load))
        key = spec[family]['bias_field']
        if key != ('bias_rpm' if family == 'S2' else 'bias_a'):
            raise ValueError('wrong feedback mechanism')
        c['fault'] = dict(kind='feedback_comparison', at_s=point['inject_ms'] / 1000,
                          bias_rpm=0, bias_a=0)
        c['fault'][key] = point['bias']
    return validate_window(c)


def draw(spec, family, rng):
    """Independent discrete uniform choices, with replacement."""
    return [rng.choice(axis) for axis in axes(spec, family).values()]


def schedule(spec):
    if spec['schema_version'] != 1 or type(spec['random_samples']) is not int or spec['random_samples'] < 1:
        raise ValueError('invalid scenario version or sample count')
    cases = []

    def add(family, role, name, values, parent=None):
        cases.append(dict(id=f'{family}-{name}', family=family, role=role, repeat_of=parent,
                          point=dict(zip(axes(spec, family), values, strict=True)),
                          config=configuration(spec, family, values)))

    controls = spec['S2']['controls']
    for name, values in controls.items():
        add('S2', 'control', name, values)
    for name in spec['S2']['retest']:
        add('S2', 'retest', name + '-repeat', controls[name], 'S2-' + name)
    rng = random.Random(spec['seed'])
    for i in range(spec['random_samples']):
        add('S2', 'random', f'draw{i+1:02d}', draw(spec, 'S2', rng))
    for family in ('S1', 'S3'):
        for name, values in spec[family].get('controls', {}).items():
            add(family, 'control', name, values)
        for name, values in spec[family]['probes'].items():
            add(family, 'probe', name, values)
    if len({row['id'] for row in cases}) != len(cases):
        raise ValueError('duplicate point ID')
    return cases


def prepare(path):
    path = local_path(path)
    spec = read(path)
    cases = schedule(spec)
    repeats = sum(c['role'] == 'retest' for c in cases)
    plan = dict(hypothesis='H2', scenario='P1-B S1/S2/S3 development, 300 ms',
                versions=dict(criteria='software-100ms-50rpm-20ms-v1', metrics='3.8-D.1-v1',
                              knowledge='none', model='pmsm_software_preview-v2'),
                algorithms=['fixed_probes', 'independent_uniform_grid'],
                budget=dict(development=len(cases) - repeats, retest=repeats), seeds=[spec['seed']],
                observations=['MechanicalSpeed_rad_s', 'Reference_rad_s', 'events', 'fault_observation'],
                permissions=['execute', 'retest'],
                code=[f'src/typhoon_lab/{name}.py' for name in SOURCES],
                configs=[path.relative_to(PROJECT).as_posix(), spec['template'],
                         'configs/research-registry.schema.json', 'models/origin.json'])
    return dict(freeze=freeze(plan), cases=cases)
