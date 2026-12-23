"""Read-only inputs shared by the PMSM policy trials. No service or simulator calls."""
import json

from .analysis import load_waveforms
from .pmsm_research import read
from .pmsm_scoring import score_recovery
from .records import verify_run
from .research_benchmark import local_path
from .utils import sha256
from .versions import record_version_problems


def samples(run):
    from .pmsm_preview import PMSMPreviewAdapter
    from .pmsm_fault import PMSMFeedbackAdapter
    from .pmsm_current_fault import PMSMCurrentFeedbackAdapter
    from .pmsm_feedback_comparison import PMSMComparisonAdapter
    manifest = read(run / 'manifest.json')
    problems = record_version_problems(manifest)
    adapters = {a.model_id: a for a in (PMSMPreviewAdapter, PMSMFeedbackAdapter,
                                        PMSMCurrentFeedbackAdapter, PMSMComparisonAdapter)}
    if problems or manifest['kind'] != 'run' or manifest['model'] not in adapters:
        raise ValueError(f'unsupported PMSM source: {problems}')
    columns = adapters[manifest['model']].columns
    return load_waveforms(run / 'waveforms.csv', ('t_relative_s', 't_simulation_s', *columns))


def score_run(path, window_ms=300):
    run = local_path(path)
    if read(run / 'manifest.json')['kind'] != 'run':
        raise ValueError('expected a single run')
    check = verify_run(run, write=False)
    if check['record_status'] != 'passed' or check['experiment_status'] not in ('passed', 'failed'):
        score = dict(classification='invalid_record', violated=None, recovery_censored=False,
                     recovery_ms=None, recovery_margin_ms=None, search_value_ms=None,
                     reason=check['problems'])
    else:
        score = score_recovery(samples(run), read(run / 'metrics.json'), read(run / 'config.json'),
                               window_ms=window_ms)
    return {'record_status': check['record_status'], 'source_experiment_status': check['experiment_status'],
            'score': score}


def archived_answer(folder, packet):
    """Check the public packet and replay the actual assistant message, never a saved script."""
    meta = read(folder / 'model_call.json')
    request = read(folder / 'http_request.json')
    response = read(folder / 'http_response.json')
    answer = json.loads(response['choices'][0]['message']['content'])
    if (meta['status'] != 'completed' or meta['input_sha256'] != sha256(folder / 'input.json')
            or packet != read(folder / 'input.json') or packet != json.loads(request['messages'][-1]['content'])
            or answer != read(folder / 'answer.json') or meta['usage'] != response.get('usage')):
        raise ValueError(f'model trace mismatch: {folder}')
    return answer
