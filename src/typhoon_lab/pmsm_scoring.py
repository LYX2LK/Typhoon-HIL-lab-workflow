"""Versioned, fixed-window PMSM scoring (3.8 D.1), independent of legacy derive()."""
import math

import numpy as np


class EventNotApplied(ValueError):
    """A planned change has no verified transition."""


def _finite(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError('finite number required')
    return value


def actual_events(metrics, config=None):
    """Use observed simulation time. A dual-path probe has one aggregate onset."""
    events = metrics['events']
    if not isinstance(events, list):
        raise ValueError('invalid event list')
    config = {} if config is None else config
    planned = config.get('events', events)
    if len(events) < len(planned):
        raise EventNotApplied('missing planned event')
    if len(events) != len(planned):
        raise ValueError('unexpected event')
    result = []
    def order(event):
        return (event.get('at_s', 0), event.get('target', ''))

    for event, plan in zip(sorted(events, key=order), sorted(planned, key=order), strict=True):
        if event['status'] not in ('passed', 'failed'):
            raise ValueError('unknown event status')
        if event['status'] != 'passed' or event['observed_at_s'] is None:
            raise EventNotApplied('command not observed')
        for field in ('at_s', 'value'):
            if field in event:
                _finite(event[field])
        if any(plan[k] != event[k] for k in ('at_s', 'target', 'value') if k in plan):
            raise ValueError('event plan mismatch')
        result.append(dict(event))

    probe = metrics.get('fault_observation')
    if probe is None and 'fault' in config:
        raise EventNotApplied('missing injection evidence')
    if probe is not None:
        paths = [probe[k] for k in ('speed', 'current') if k in probe]
        request = config.get('fault', (paths or [probe])[0].get('requested', {}))
        biases = [_finite(request[k]) for k in ('bias_rpm', 'bias_a') if k in request]
        onset = probe['observed_at_s']
        if probe['injection_verified'] is not True or any(
                p['injection_verified'] is not True for p in paths):
            raise EventNotApplied('unverified feedback path')
        if any(p.get('requested', request) != request for p in [probe, *paths]):
            raise ValueError('injection request mismatch')
        if any(biases) and onset is None:
            raise EventNotApplied('missing nonzero injection')
        if paths and [p['observed_at_s'] for p in paths if p['observed_at_s'] is not None] != (
                [] if onset is None else [onset]):
            raise ValueError('ambiguous injection time')
        if onset is not None:
            if biases and not any(biases):
                raise ValueError('unexpected zero-bias transition')
            result.append({'target': 'feedback_injection', 'observed_at_s': onset,
                           'requested': request, 'status': 'passed'})
    if not result:
        raise EventNotApplied('no actual event')
    return sorted(result, key=lambda event: _finite(event['observed_at_s']))


def score_recovery(data, metrics, config=None, *, window_ms=300):
    """Return exact and censored quantities separately. Use only a complete fixed window."""
    score = dict(classification='invalid_record', window_ms=None, events=[], recovery_ms=None,
                 recovery_margin_ms=None, search_value_ms=None, recovery_censored=False,
                 violated=None, excess_integral_rpm_s=None)
    try:
        if _finite(window_ms) <= 0:
            raise ValueError('positive window required')
        score['window_ms'] = window_ms
        t, speed, ref = (np.asarray(data[k]) for k in
                         ('t_simulation_s', 'MechanicalSpeed_rad_s', 'Reference_rad_s'))
        if (t.ndim != 1 or len(t) < 2 or any(
                a.shape != t.shape or a.dtype.kind not in 'ifu' or not np.isfinite(a).all()
                for a in (t, speed, ref))):
            raise ValueError('invalid samples')
        t = t.astype(float)
        steps = np.diff(t)
        if t[0] < 0 or np.any(steps <= 0) or not np.allclose(steps, np.median(steps), rtol=1e-4, atol=1e-10):
            raise ValueError('invalid or incomplete time grid')
        events = actual_events(metrics, config)
        last = events[-1]['observed_at_s']
        if events[0]['observed_at_s'] < t[0] or last > t[-1]:
            raise ValueError('event outside capture')
        score.update(events=events, last_event_observed_s=last, observed_horizon_ms=float(t[-1]-last)*1000)
        if window_ms < 120 or score['observed_horizon_ms'] + 1e-9 < window_ms:
            return {**score, 'classification': 'insufficient_horizon'}
        # Suppress binary timestamp noise at the inclusive 100/120 ms boundaries.
        ms = np.round((t - last) * 1000, 9)
        mask = (ms >= 0) & (ms <= window_ms)
        ms = ms[mask]
        if len(ms) < 2 or ms[0] != 0 or ms[-1] != window_ms:
            raise ValueError('window endpoints must align with captured samples')
        with np.errstate(over='raise', invalid='raise'):
            err = np.abs(speed[mask].astype(float) - ref[mask].astype(float)) * (30 / math.pi)
            # Conversion back from rad/s may move an on-band sample by a few ulps.
            excess = np.where(err > 50. + 1e-10, err - 50., 0.)
            integral = float(np.sum(np.diff(ms) * (excess[1:] + excess[:-1])) / 2000)
        score['excess_integral_rpm_s'] = integral
        outside = np.flatnonzero(excess > 0)
        index = int(outside[-1]) + 1 if len(outside) else 0
        latest = window_ms - 20
        if index == len(ms) or ms[index] > latest:
            return {**score, 'classification': 'censored_unrecovered', 'recovery_censored': True,
                    'search_value_ms': 100 - latest, 'violated': True}
        recovery = float(ms[index])
        return {**score, 'classification': 'recovered', 'recovery_ms': recovery,
                'recovery_margin_ms': 100 - recovery, 'search_value_ms': 100 - recovery,
                'violated': recovery > 100}
    except EventNotApplied as exc:
        return {**score, 'classification': 'event_not_applied', 'reason': str(exc)}
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError) as exc:
        return {**score, 'reason': str(exc)}


def search_rank(score):
    """Minimize search value, then prefer greater excess error."""
    if score['search_value_ms'] is None:
        raise ValueError('unscorable record')
    return score['search_value_ms'], -score['excess_integral_rpm_s']
