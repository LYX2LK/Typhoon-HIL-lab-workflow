"""Bounded causal paths. Observation availability is never a measured outcome."""
from collections import Counter, defaultdict, deque
from itertools import combinations

from .knowledge import _names, _sources, select


def _walk(rows, start, hops, *, reverse=False, inputs=False):
    """BFS, expand each node once, retaining alternative incoming edges."""
    if type(hops) != int or hops < 1:
        raise ValueError('positive integer hops required')
    head, tail = ('target', 'source') if reverse else ('source', 'target')
    links = defaultdict(list)
    for edge in rows.values():
        if edge['kind'] == 'mechanism':
            links[edge[head]].append(edge)
    queue = deque([(start, [])])
    visited = {start}
    while queue:
        node, path = queue.popleft()
        for edge in links[node]:
            if inputs and not path and not edge.get('allowed_input'):
                continue
            dest = edge[tail]
            if dest == start or any(step[head] == dest for step in path):
                continue
            steps = [edge, *path] if reverse else [*path, edge]
            yield dest, steps
            if dest not in visited and len(steps) < hops:
                visited.add(dest)
                queue.append((dest, steps))


def _unique_edges(paths):
    return {step['id']: step for path in paths for step in path}


def _collect(edges, field):
    return sorted({value for edge in edges for value in edge.get(field, [])})


def trace_test(document, events, target='recovery_ms', hops=8, **scope):
    rows, _ = select(document, task='test', **scope)
    events = _names(events)
    if not events:
        raise ValueError('expected at least one input')
    paths = {}
    groups = set()
    arrivals = defaultdict(dict)
    for event in events:
        path = next((path for node, path in _walk(rows, event, hops, inputs=True)
                     if node == target), None)
        if not path:
            raise ValueError(f'no applicable path from {event} to {target} within {hops} hops')
        group = path[0].get('exclusive_group')
        if group:
            if group in groups:
                raise ValueError(f'mutually exclusive inputs: {group}')
            groups.add(group)
        paths[event] = path
        for step in path:
            arrivals[step['target']][event] = step['source']
    merges = {node: sorted(origins) for node, origins in arrivals.items()
              if len(set(origins.values())) > 1}
    edges = _unique_edges(paths.values())
    specs = [r for r in rows.values() if r['kind'] == 'spec' and r['target'] == target]
    checks = dict(paired_controls=[dict(omit=e, retain=[v for v in events if v != e]) for e in events],
                  hold_fixed='初态、参数、保留事件的幅值和时序、评价窗',
                  observations=_collect(edges.values(), 'independent_observations'),
                  falsifiers=_collect(edges.values(), 'falsifiers'), specs=specs)
    context = dict(scope, conditions=_names(scope.get('conditions', ())))
    return dict(target=target, merges=merges,
                H=dict(c=context, a=events, pi={e: [r['id'] for r in p] for e, p in paths.items()},
                       P=list(edges.values()), Q=checks),
                sources=_sources(document, [*edges.values(), *specs]))


def _contrast(rows, candidates, available):
    """Only opposite calibrated bands can separate a pair, never a common symptom."""
    pairs, priority = [], Counter()
    for left, right in combinations(candidates, 2):
        discriminators = {}
        for feature, band in left['signature'].items():
            if {band, right['signature'].get(feature)} == {'inside', 'outside'}:
                missing = sorted(set(rows[feature]['signals']) - available)
                discriminators[feature] = missing
        usable = [key for key, missing in discriminators.items() if not missing]
        ids = [left['id'], right['id']]
        pairs.append(dict(candidates=ids, usable=usable, missing_by_feature=discriminators))
        if not usable:
            for item in (left, right):
                item['status'] = 'unresolved'
            priority.update({m for values in discriminators.values() for m in values})
    return pairs, priority


def trace_diagnosis(document, symptom, available_observations=(), hops=8, **scope):
    rows, _ = select(document, task='diagnosis', **scope)
    available = set(_names(available_observations))
    cases = [row for row in rows.values() if row['kind'] == 'case']
    reverse_paths = list(_walk(rows, symptom, hops, reverse=True))
    candidates, evidence, required = [], {}, set()
    for node, path in reverse_paths:
        first = path[0]
        if not first.get('candidate'):
            continue
        key = first['id']
        # Include forward side branches (e.g. status reporting) up to the symptom.
        branches = [steps for _, steps in _walk(rows, node, hops)
                    if steps[0]['id'] == key and all(s['target'] != symptom for s in steps[:-1])]
        upstream = [steps for _, steps in reverse_paths if steps[-len(path):] == path]
        edges = _unique_edges([path, *upstream, *branches])
        evidence.update(edges)
        matches = [c for c in cases if c.get('anchor_id') == key and c['conclusion'] == 'verified']
        signature = matches[0]['signature'] if len(matches) == 1 else {}
        needed = set(_collect(matches, 'required_observations'))
        required.update(needed - available)
        observations = set(_collect(edges.values(), 'independent_observations'))
        observations.update(needed)
        for feature in signature:
            observations.update(rows[feature]['signals'])
            evidence[feature] = rows[feature]
        candidates.append(dict(id=key, mechanism=first['summary'], evidence_level=first['evidence_level'],
                               path=[step['id'] for step in path], predictions=list(edges),
                               signature=signature, independent_observations=sorted(observations),
                               missing_observations=sorted(observations - available),
                               falsifiers=_collect(edges.values(), 'falsifiers'),
                               unknowns=_collect(edges.values(), 'unknowns'),
                               status='distinguishable' if signature and needed <= available else 'unresolved'))
    linked = [c for c in cases if any(item['id'] in c['knowledge_ids'] for item in candidates)]
    evidence.update({c['id']: c for c in linked})
    for key in _collect(evidence.values(), 'knowledge_ids'):
        if rows[key]['kind'] == 'fact':
            evidence[key] = rows[key]
    pairs, priority = _contrast(rows, candidates, available)
    missing = Counter(name for item in candidates for name in item['missing_observations'])
    requested = required | (set(_collect(linked, 'missing_observations')) - available)
    recommendations = sorted(set(missing) | requested,
                             key=lambda m: (-priority[m], m not in requested, -missing[m], m))
    if len(candidates) < 2:
        for item in candidates:
            item['status'] = 'unresolved'
    return dict(symptom=symptom, conclusion='unresolved', candidates=candidates, pairs=pairs,
                recommendations=recommendations, requests=_collect(linked, 'requests'),
                evidence=evidence, sources=_sources(document, evidence.values()))
