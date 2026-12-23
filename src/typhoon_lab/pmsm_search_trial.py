"""Six bounded policies over an integer grid, with injected proposal and execution ports."""
from copy import deepcopy
import random
from pathlib import Path

from scipy.optimize import dual_annealing
from scipy.stats import qmc

from .pmsm_metrics import derive, independent_check
from .pmsm_research import load_problem, proposal_config, read, source_hashes
from .pmsm_scoring import search_rank
from .pmsm_trial import archived_answer, samples, score_run
from .research_benchmark import ExecutionLedger, local_path
from .utils import PROJECT, sha256

ARMS = ('random', 'sobol', 'annealing', 'llm', 'rule_annealing', 'llm_annealing')
SPACE = ((600, 1200), (-40, 40))
MODES = {'load_then_speed': (-40, -1), 'simultaneous': (0, 0), 'speed_then_load': (1, 40)}
PROBLEM = PROJECT / 'configs/pmsm_search_pilot.json'


def candidate(point):
    rpm, gap = point
    if not all(type(n) is int and lo <= n <= hi for n, (lo, hi) in zip(point, SPACE, strict=True)):
        raise ValueError('point outside integer grid')
    order = next(name for name, (lo, hi) in MODES.items() if lo <= gap <= hi)
    return dict(target_speed_rpm=rpm, load_nm=.06, order=order, gap_ms=abs(gap))


def summarize(history):
    valid = [r for r in history if r['status'] == 'scored']
    points = {tuple(r['point']) for r in valid}
    cells = {(min(2, (rpm - 600) // 200), (gap > 0) - (gap < 0)) for rpm, gap in points}
    return dict(evaluations=len(history), valid_scores=len(valid), unique_points=len(points),
                coverage_cells_of_9=len(cells), violations=sum(r['violated'] for r in valid),
                minimum_margin_ms=min((r['recovery_margin_ms'] for r in valid
                                       if r['recovery_margin_ms'] is not None), default=None),
                minimum_search_value_ms=min((r['search_value_ms'] for r in valid), default=None))


def _rank(row):
    # The 2026 pilot ordered exact margins alone, resolving ties in evaluation order.
    if 'metric_check' in row:
        return (row['recovery_margin_ms'],)
    return search_rank(row)


class Search:
    def __init__(self, arm, evaluate, respond=None, *, budget=6, seed=20261122, ledger=None):
        if arm not in ARMS or (arm.startswith('llm') and respond is None):
            raise ValueError('unknown strategy or missing proposal provider')
        if type(budget) is not int or not 1 <= budget <= 600 or (arm.endswith('_annealing') and budget < 2):
            raise ValueError('invalid evaluation budget')
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError('invalid seed')
        self.arm, self.budget, self.seed = arm, budget, seed
        self.evaluate, self.respond = evaluate, respond
        self.history, self.proposals, self.regions = [], [], []
        self.visited = {}
        self.ledger = ledger or ExecutionLedger({'development': budget, 'retest': 0})
        problem, self.template = load_problem(PROBLEM)
        self.problem = dict(problem, target_speed_rpm=list(SPACE[0]), load_nm=[.06, .06], gap_ms=[0, 40])

    def measure(self, values):
        point = [round(float(x)) for x in values]
        key = tuple(point)
        if key in self.visited:
            return self.visited[key]
        if len(self.history) >= self.budget or not self.ledger.remaining['development']:
            raise ValueError('budget exhausted')
        proposal = dict(candidate=candidate(point), hypothesis=self.arm, feedback_used='logged by policy',
                        expected_response='score by executed run', feedback_rounds=[])
        config = proposal_config(proposal, self.problem, self.template, [])
        result = self.evaluate(config)
        run = result['run_id']
        facts = ('development', result['experiment_status'], result['record_status'])
        if not self.ledger.charge(run, 'search', *facts):
            raise ValueError('run reused for a different evaluation')
        row = dict(evaluation=len(self.history)+1, point=point, candidate=proposal['candidate'],
                   run_id=run, experiment_status=facts[1], record_status=facts[2], status='unscored')
        self.history.append(row)
        score = result.get('score')
        # An unscorable attempt cannot improve on even immediate recovery.
        objective = 101.
        if facts[1] != 'error' and facts[2] == 'passed' and score:
            row.update(score)
            if score['search_value_ms'] is not None:
                self.ledger.charge(run, 'coverage', *facts)
                row['status'] = 'scored'
                objective = score['search_value_ms']
        self.visited[key] = objective
        return objective

    def propose(self, region=False, count=None):
        fields = ('evaluation', 'point', 'status', 'recovery_margin_ms', 'iae_rpm_s',
                  'classification', 'search_value_ms', 'excess_integral_rpm_s')
        packet = dict(target_rpm=list(SPACE[0]), signed_gap_ms=list(SPACE[1]), load_step_nm=.06,
                      initial_speed_rpm=1800, settling_band_rpm=50, deadline_ms=100,
                      history=[{k: r[k] for k in fields if k in r} for r in self.history])
        if region:
            packet.update(choose='region', allowed_modes=list(MODES), inner_evaluations=count)
        else:
            packet.update(choose='point', evaluations_left=self.budget-len(self.history))
        trace = {'packet': packet}
        self.proposals.append(trace)
        try:
            answer = trace['answer'] = self.respond(deepcopy(packet))
            if not isinstance(answer, dict) or not isinstance(answer.get('reason'), str) or not answer['reason'].strip():
                raise ValueError('missing proposal reason')
            if region:
                rpm = answer['rpm_bounds']
                if (set(answer) != {'mode', 'rpm_bounds', 'reason'} or not isinstance(rpm, list)
                        or len(rpm) != 2 or not all(type(n) is int for n in rpm)
                        or not 600 <= rpm[0] <= rpm[1] <= 1200 or rpm[1] - rpm[0] < 100):
                    raise ValueError('invalid RPM region')
                return rpm, MODES[answer['mode']]
            point = [answer['target_rpm'], answer['signed_gap_ms']]
            candidate(point)
            if set(answer) != {'target_rpm', 'signed_gap_ms', 'reason'} or tuple(point) in self.visited:
                raise ValueError('invalid or repeated point')
            return point
        except (KeyError, ValueError, TypeError, RuntimeError) as exc:
            trace['error'] = str(exc)
            return None

    def anneal(self, space, count, seed):
        active = [i for i, (lo, hi) in enumerate(space) if lo < hi]

        def objective(x):
            point = [lo for lo, _ in space]
            for i, value in zip(active, x, strict=True):
                point[i] = value
            return self.measure(point)

        dual_annealing(objective, [space[i] for i in active], no_local_search=True,
                       maxfun=count, maxiter=count, seed=seed)

    def hybrid(self):
        for block, count in enumerate((self.budget // 2, self.budget - self.budget // 2)):
            if self.arm == 'llm_annealing':
                region = self.propose(True, count) or self.propose(True, count)
                if not region:
                    return
            else:
                best = min((r for r in self.history if r['status'] == 'scored'), key=_rank, default=None)
                if best:
                    rpm = best['point'][0]
                    region = (max(600, rpm-120), min(1200, rpm+120)), MODES[best['candidate']['order']]
                else:
                    region = (600, 950), MODES['load_then_speed']
            self.regions.append([list(bounds) for bounds in region])
            self.anneal(region, count, (self.seed + block) % 2**32)

    def run(self):
        if self.arm == 'random':
            rng = random.Random(self.seed)
            for _ in range(self.budget):
                self.measure([rng.randint(lo, hi) for lo, hi in SPACE])
        elif self.arm == 'sobol':
            points = qmc.Sobol(2, scramble=True, seed=self.seed).random_base2((self.budget-1).bit_length())
            for point in qmc.scale(points, [600, -40], [1200, 40])[:self.budget]:
                self.measure(point)
        elif self.arm == 'annealing':
            self.anneal(SPACE, self.budget, self.seed)
        elif self.arm == 'llm':
            for _ in range(2*self.budget):
                point = self.propose()
                if point is not None:
                    self.measure(point)
                if len(self.history) == self.budget:
                    break
        else:
            self.hybrid()
        return self.report()

    def report(self):
        return dict(history=self.history, proposals=self.proposals, regions=self.regions,
                    summary=summarize(self.history), budget=self.ledger.summary())


def evaluate_saved(path, config):
    run = local_path(path)
    if read(run / 'config.json') != config:
        raise ValueError('supplied run does not match generated configuration')
    checked = score_run(run)
    return dict(run_id=str(run), score=checked['score'], experiment_status=checked['source_experiment_status'],
                record_status=checked['record_status'])


def _legacy_result(folder, saved, config):
    # The archived trial used the full remaining horizon and ordinary commands only.
    run = local_path(PROJECT / 'results' / Path(saved['run_dir']).name)
    if (read(folder / f"config-{saved['evaluation']:02}.json") != config or read(run / 'config.json') != config
            or source_hashes(run) != saved['sources'] or saved['record_status'] != 'passed'
            or read(run / 'manifest.json')['status'] != saved['experiment_status']):
        raise ValueError(f'archived source mismatch: {run}')
    score = derive(samples(run), read(run / 'metrics.json'), config)
    margin = score['recovery_margin_ms']
    values = dict(recovery_margin_ms=margin, iae_rpm_s=score['iae_rpm_s'],
                  recovery_censored=score['recovery_censored'], horizon_s=score['observed_horizon_s'],
                  metric_check=independent_check(run / 'waveforms.csv', score))
    if any(saved[k] != v for k, v in values.items()) or margin is None:
        raise ValueError(f'legacy metric mismatch or unsupported censored pilot: {run}')
    values.update(search_value_ms=margin, violated=margin < 0)
    return dict(run_id=str(run), experiment_status=saved['experiment_status'], record_status='passed', score=values)


def replay(folder):
    frozen = read(folder / 'freeze.json')
    if (frozen['strategies'] != list(ARMS) or frozen['template_problem_sha256'] != sha256(PROBLEM)
            or frozen['target_rpm_and_signed_gap_ms'] != [list(b) for b in SPACE]
            or frozen['criteria'] != dict(limit_ms=100, band_rpm=50, minimum_tail_ms=20)
            or frozen['load_step_nm'] != .06 or frozen['virtual_hil_budget_per_arm'] != 6):
        raise ValueError('unsupported pilot protocol')
    expected = read(folder / 'summary.json')
    ledger = ExecutionLedger({'development': 36, 'retest': 0})
    results = {}
    for arm in ARMS:
        output = folder / arm
        history = read(output / 'history.json')
        if len(history) != 6:
            raise ValueError(f'incomplete arm: {arm}')
        rows = iter(history)
        calls = sorted(output.glob('model-*/model_call.json'))
        trace = iter(calls)

        def evaluate(config):
            return _legacy_result(output, next(rows), config)

        def propose(packet):
            for row in packet['history']:
                del row['search_value_ms']
            return archived_answer(next(trace).parent, packet)

        trial = Search(arm, evaluate, propose, seed=frozen['seed'], ledger=ledger)
        result = trial.run()
        if len(result['proposals']) != len(calls) or any('error' in p for p in result['proposals']):
            raise ValueError(f'pilot proposal mismatch: {arm}')
        for row, old in zip(result['history'], history, strict=True):
            if any(row[k] != old[k] for k in ('evaluation', 'point', 'candidate', 'status')):
                raise ValueError(f'pilot history mismatch: {arm}')
        for i, region in enumerate(result['regions'], 1):
            if region != read(output / f'region-{i}.json'):
                raise ValueError(f'pilot region mismatch: {arm}')
        summary = result['summary']
        del summary['minimum_search_value_ms']
        usage = [read(p)['usage'] for p in calls]
        summary.update(calls=len(result['proposals']), tokens=sum(u['total_tokens'] for u in usage if u),
                       calls_with_usage=sum(bool(u) for u in usage), elapsed_s=expected[arm]['elapsed_s'],
                       simulation_and_verification_s=sum(r['elapsed_s'] for r in history))
        results[arm] = summary
    if results != expected or len(ledger.entries) != 36:
        raise ValueError('pilot summary mismatch')
    return dict(matched=len(ledger.entries), summary=results, budget=ledger.summary())
