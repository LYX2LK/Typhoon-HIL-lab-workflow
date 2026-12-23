"""Bounded, single-mechanism diagnostic trial with injected answer providers."""
from copy import deepcopy
import math

import numpy as np

from .diagnostic_tools import CONTROL_KNOWLEDGE, ObservationTools, UNITS, number
from .pmsm_research import read
from .pmsm_trial import archived_answer, samples
from .research_benchmark import local_path
from .utils import sha256


LABELS = ("baseline", "speed", "current", "load")
ACTIONS = {
    "S": {"tool": "difference", "args": {"left": "controller_speed_rpm", "right": "model_speed_rpm", "window_s": [.5, .6]},
          "metric": "mean_difference", "unit": "rpm", "active_when": ["absolute_gt", 2], "mechanism": "speed"},
    "I": {"tool": "difference", "args": {"left": "iq_used_a", "right": "iq_raw_a", "window_s": [.5, .6]},
          "metric": "mean_difference", "unit": "A", "active_when": ["absolute_gt", .1], "mechanism": "current"},
    "L": {"tool": "events", "args": {"channel": "load_nm", "window_s": [.3, .6]},
          "metric": "count", "unit": "events", "active_when": ["absolute_gt", 0], "mechanism": "load"},
}
ARMS = ("fixed", "adaptive", "direct", "hypothesis")
BUDGET = 3


def observations(run, hidden=()):
    data = samples(run)
    units = {**UNITS, 'iq_raw_a': 'A', 'iq_used_a': 'A'}
    if not set(hidden) <= units.keys():
        raise ValueError('unknown hidden channels')
    mapping = {"model_speed_rpm": "MechanicalSpeed_rad_s", "reference_speed_rpm": "Reference_rad_s",
               "controller_speed_rpm": "SpeedFeedback_rad_s", "iq_raw_a": "IqRaw_A", "iq_used_a": "IqFeedback_A",
               "load_nm": "Load_Nm", "ia_a": "Ia_A", "ib_a": "Ib_A", "ic_a": "Ic_A",
               "torque_nm": "ElectromagneticTorque_Nm"}
    arrays = {'time_s': np.asarray(data['t_simulation_s'])}
    for name, channel in mapping.items():
        arrays[name] = np.asarray(data[channel]) * (30 / math.pi if units[name] == 'rpm' else 1)
    return ObservationTools(arrays, set(units) - set(hidden), units=units)


def required(action):
    return set(action["args"].get("channels", [action["args"][k] for k in ("left", "right", "channel")
                                               if k in action["args"]]))


def infer(state, key, value):
    action = ACTIONS[key]
    active = abs(value) > action["active_when"][1]
    return [label for label in state if (label == action["mechanism"]) == active]


def packet_for(case_id, tool, mode, history):
    available = [key for key, action in ACTIONS.items() if required(action) <= tool.available]
    initial = tool.execute("difference", {"left": "model_speed_rpm", "right": "reference_speed_rpm", "window_s": [.4, .5]})
    return {"case_id": case_id, "scope": "exactly one of the four mechanisms may be present",
            "mechanisms": list(LABELS), "engineering_knowledge": CONTROL_KNOWLEDGE,
            "rule": "If the listed metric exceeds the absolute threshold the named mechanism is active. "
                    "Below the threshold excludes that mechanism in this task. Missing queries convey no measured zero.",
            "initial": {**initial, "left": "model_speed_rpm", "right": "reference_speed_rpm"},
            "legal_queries": {key: ACTIONS[key] for key in available
                              if key not in {h["query"] for h in history}},
            "history": history, "remaining_queries": BUDGET - len(history), "policy": mode}


def validate_answer(answer, packet, state, arm):
    if not isinstance(answer, dict):
        raise ValueError("expected an answer object")
    keys = set(answer)
    if not isinstance(answer.get("reason"), str) or not answer["reason"].strip():
        raise ValueError("reason missing")
    extended = {"hypotheses"} if arm == "hypothesis" else set()
    if arm == "hypothesis":
        hypotheses = answer.get("hypotheses")
        if (not isinstance(hypotheses, list) or not hypotheses or any(not isinstance(x, str) or x not in LABELS for x in hypotheses)
                or len(hypotheses) != len(set(hypotheses))):
            raise ValueError("invalid hypotheses list")
    if answer.get("action") == "finish":
        if keys != {"action", "decision", "evidence_ids", "reason"} | extended:
            raise ValueError("wrong finish fields")
        decision, cited = answer["decision"], answer["evidence_ids"]
        observed = {row["query"]: row["value"] for row in packet["history"]}
        if (decision not in ("U", *LABELS) or not isinstance(cited, list)
                or any(not isinstance(key, str) or key not in observed for key in cited)):
            raise ValueError("unknown diagnosis or evidence")
        if decision != "U":
            support = list(LABELS)
            for key in cited:
                support = infer(support, key, observed[key])
            if support != [decision] or state != [decision]:
                raise ValueError("cited observations do not uniquely support the proposed action")
            if arm == "hypothesis" and answer["hypotheses"] != [decision]:
                raise ValueError("diagnostic action contradicts structured hypotheses")
        return
    prediction_fields = {"predictions"} if arm == "hypothesis" else set()
    if (answer.get("action") != "query" or keys != {"action", "query", "reason"} | extended | prediction_fields
            or not isinstance(answer["query"], str) or answer["query"] not in packet["legal_queries"]
            or packet["remaining_queries"] < 1):
        raise ValueError("query outside authorized channels, window, history or budget")
    if arm != "hypothesis":
        return
    intervals = answer["predictions"]
    if (not isinstance(intervals, dict) or len(intervals) != 2
            or any(label not in answer["hypotheses"] or label not in state for label in intervals)):
        raise ValueError("predict two distinct compatible mechanisms")
    query = ACTIONS[answer["query"]]
    if query["mechanism"] not in intervals:
        raise ValueError("none of the predicted mechanisms is directly tested by this query")
    if any(band != ("outside_band" if label == query["mechanism"] else "inside_band")
           for label, band in intervals.items()):
        raise ValueError("predictions do not distinguish both mechanisms")


def diagnose(case_id, tool, arm, respond=None):
    if arm not in ARMS or (arm in ('direct', 'hypothesis') and respond is None):
        raise ValueError('unknown policy or missing answer provider')
    calls = 0
    state, history, steps = list(LABELS), [], []
    decision, raw_decision, error = "U", None, None
    for index in range(BUDGET + 1):
        packet = packet_for(case_id, tool, arm, history)
        legal = list(packet["legal_queries"])
        informative = [key for key in legal if ACTIONS[key]["mechanism"] in state and len(state) > 1]
        step = {"round": index, "remaining": packet["remaining_queries"], "state_before": state,
                "legal": legal}
        steps.append(step)
        try:
            if arm in ("fixed", "adaptive"):
                selection = legal if arm == "fixed" else informative
                done = len(state) == 1 or not selection or len(history) == BUDGET
                answer = {"action": "finish", "decision": state[0] if len(state) == 1 else "U",
                          "evidence_ids": [x["query"] for x in history], "reason": "closed-world elimination"}
                if not done:
                    answer = {"action": "query", "query": selection[0], "reason": "rule query order"}
            else:
                calls += 1
                answer = respond(deepcopy(packet))
            step["answer"] = answer
            raw_decision = answer.get("decision") if isinstance(answer, dict) else None
            validate_answer(answer, packet, state, arm)
            if answer["action"] == "finish":
                decision = raw_decision
                step["state_after"] = state
                break
            key = answer["query"]
            action = ACTIONS[key]
            result = tool.execute(action["tool"], action["args"])
            if result["status"] != "ok":
                raise ValueError("a declared legal tool failed")
            value = number(result[action["metric"]])
            threshold = action["active_when"][1]
            actual_band = "outside_band" if abs(value) > threshold else "inside_band"
            checks = {label: {"expected": band, "observed": actual_band,
                              "status": "within" if band == actual_band else "outside"}
                      for label, band in answer.get("predictions", {}).items()}
            state = infer(state, key, value)
            evidence = {"query": key, "value": value, "unit": action["unit"], "result": result,
                        "prediction_checks": checks, "remaining_compatible": state}
            step.update(query=key, informative=key in informative, result=evidence, state_after=state)
            history.append(evidence)
        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            error = str(exc)
            step["error"] = error
            break
    return {"arm": arm, "decision": decision, "raw_decision": raw_decision, "queries": len(history),
            "informative_queries": sum(bool(s.get("informative")) for s in steps),
            "model_calls": calls, "error": error, "steps": steps}


def summarize(rows):
    summary = {}
    for arm in ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        if not subset:
            continue
        summary[arm] = {"total": len(subset), "scoped_correct": sum(r["correct"] for r in subset),
                        "correct_resolved": sum(r["correct"] and r["expected"] != "U" for r in subset),
                        "correct_unresolved": sum(r["correct"] and r["expected"] == "U" for r in subset),
                        "wrong_definite": sum(r["wrong_definite"] for r in subset),
                        "raw_wrong_definite": sum(r["raw_wrong_definite"] for r in subset),
                        "unresolved": sum(r["decision"] == "U" for r in subset),
                        "errors": sum(r["error"] is not None for r in subset),
                        **{key: sum(r[key] for r in subset) for key in ("queries", "informative_queries",
                            "model_calls", "calls_with_usage", "total_tokens", "elapsed_s")}}
    return summary


def replay(folder):
    frozen = read(folder / 'freeze.json')
    if (frozen['arms'] != list(ARMS) or frozen['queries'] != ACTIONS or
            frozen['labels'] != list(LABELS) or frozen['budget'] != BUDGET):
        raise ValueError('unsupported diagnosis protocol')
    rows = []
    for case_id, case in read(folder / 'evaluation-inputs.json').items():
        raw = local_path(case['source_waveform'])
        if raw.name != 'waveforms.csv' or sha256(raw) != case['source_sha256']:
            raise ValueError('software waveform differs from archived hash')
        tool = observations(raw.parent, case['hidden'])
        expected = case['expected']
        if expected not in (*LABELS, 'U') or expected != ('U' if case['hidden'] else case['true_mechanism']):
            raise ValueError('unexpected evaluation label')
        for arm in ARMS:
            output = folder / case_id / arm
            saved = read(output / 'outcome.json')
            calls = sorted(output.glob('call-*/model_call.json'))
            trace = iter(calls)

            def respond(packet):
                return archived_answer(next(trace).parent, packet)

            row = diagnose(case_id, tool, arm, respond)
            usage = [u for u in (read(p)['usage'] for p in calls) if u]
            row.update(calls_with_usage=len(usage), total_tokens=sum(u['total_tokens'] for u in usage),
                       elapsed_s=saved['elapsed_s'])
            if row != saved or len(calls) != row['model_calls']:
                raise ValueError(f'diagnosis outcome mismatch: {case_id}/{arm}')
            row.update(expected=expected, correct=row['error'] is None and row['decision'] == expected,
                       wrong_definite=row['decision'] not in ('U', expected),
                       raw_wrong_definite=row['raw_decision'] not in (None, 'U', expected))
            rows.append(row)
    summary = summarize(rows)
    if not rows or summary != read(folder / 'summary.json'):
        raise ValueError('diagnosis summary mismatch')
    return {'matched': len(rows), 'summary': summary}
