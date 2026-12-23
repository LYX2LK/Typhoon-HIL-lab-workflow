"""Read-only benchmark commands. External decisions and executions are supplied as data."""
from .pmsm_research import read
from .research_benchmark import freeze, local_path, verify_freeze


class PendingInput(Exception):
    """A controlled trial stops before requesting a new model or simulator action."""


def controlled(action, job):
    answers = iter(job.get('answers', []))

    def respond(packet):
        try:
            return next(answers)
        except StopIteration:
            raise PendingInput({'answer_for': packet}) from None

    if action == 'diagnose':
        from .pmsm_diagnosis_trial import diagnose, observations
        from .records import verify_run
        run = local_path(job['run'])
        manifest = read(run / 'manifest.json')
        if manifest['kind'] != 'run' or manifest['model'] != 'pmsm_feedback_comparison':
            raise ValueError('diagnosis requires the dual feedback comparison model')
        if verify_run(run, write=False)['record_status'] != 'passed':
            raise ValueError('inconsistent diagnosis source')
        tool = observations(run, job.get('hidden', []))
        try:
            outcome = diagnose('T01', tool, job['arm'], respond)
        except PendingInput as pending:
            return {'workflow_status': 'pending', **pending.args[0]}
        return dict(workflow_status='error' if outcome['error'] else 'completed', outcome=outcome)

    from .pmsm_search_trial import Search, evaluate_saved
    runs = iter(job.get('runs', []))

    def evaluate(config):
        try:
            path = next(runs)
        except StopIteration:
            raise PendingInput({'configuration': config}) from None
        return evaluate_saved(path, config)

    trial = Search(job['arm'], evaluate, respond, budget=job['budget'], seed=job['seed'])
    try:
        report = trial.run()
    except PendingInput as pending:
        return {'workflow_status': 'pending', **trial.report(), **pending.args[0]}
    complete = report['summary']['valid_scores'] == job['budget']
    return dict(workflow_status='completed' if complete else 'incomplete', **report)


def dispatch(action, path, window_ms=None, expected_sha256=None):
    path = local_path(path)
    if window_ms is not None and action != 'score':
        raise ValueError('--window-ms applies only to score')
    if expected_sha256 is not None and action != 'verify-freeze':
        raise ValueError('--expected-sha256 applies only to verify-freeze')
    result = {'status': 'passed'}
    if action == 'score':
        from .pmsm_trial import score_run
        result.update(score_run(path, 300 if window_ms is None else window_ms))
        if result['score']['classification'] == 'invalid_record':
            result['status'] = 'failed'
    elif action == 'replay-search':
        from .pmsm_search_trial import replay
        result.update(replay(path))
    elif action == 'replay-diagnosis':
        from .pmsm_diagnosis_trial import replay
        result.update(replay(path))
    elif action in ('search', 'diagnose'):
        result.update(controlled(action, read(path)))
        if result['workflow_status'] in ('incomplete', 'error'):
            result['status'] = 'failed'
    elif action in ('build-registry', 'validate-registry'):
        from .research_registry import build_registry, validate_registry
        if action == 'build-registry':
            result['registry'] = build_registry(read(path))
        else:
            result['entries'] = validate_registry(read(path))
    elif action == 'scenarios':
        from .pmsm_scenarios import prepare
        result.update(prepare(path))
    elif action == 'calibrate':
        from .pmsm_scenario_calibration import calibrate
        result.update(calibrate(read(path)))
        if result['workflow_status'] == 'incomplete':
            result['status'] = 'failed'
    elif action == 'freeze':
        result['freeze'] = freeze(read(path))
    elif action == 'verify-freeze':
        result['protocol_sha256'] = verify_freeze(read(path), expected_sha256)
    else:
        raise ValueError('unknown benchmark command')
    return result
