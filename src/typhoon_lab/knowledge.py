"""Offline engineering knowledge. Selection precedes both ranking and graph traversal."""
from collections import Counter
from copy import deepcopy
import json
import math
import re

from jsonschema import Draft202012Validator

from .research_benchmark import digest
from .utils import PROJECT


TABLES = ('facts', 'specs', 'mechanisms', 'cases')
DATA = PROJECT / 'data/knowledge.json'
SCHEMA = Draft202012Validator(json.loads(
    (PROJECT / 'configs/knowledge.schema.json').read_text(encoding='utf-8')))


def validate(document):
    error = next(SCHEMA.iter_errors(document), None)
    if error:
        raise ValueError(f'{error.json_path}: {error.message}')
    digest(document)  # Reject NaN and infinities, including JSON exponent overflow.
    entries = [row for table in TABLES for row in document[table]]
    index = {row['id']: row for row in entries}
    if len(index) != len(entries):
        raise ValueError('duplicate knowledge ID')
    for key, row in index.items():
        obj = document['objects'][row['object_id']]
        if row['object_version'] not in obj['versions']:
            raise ValueError(f'{key}: undeclared object version')
        if not set(row['applicable_conditions']) <= set(obj['conditions']):
            raise ValueError(f'{key}: undeclared condition')
        for name in ('source', 'target'):
            if name in row and row[name] not in obj['nodes']:
                raise ValueError(f'{key}: foreign node {row[name]}')
        for ref in row['source_refs']:
            if ref.split('#')[0] not in document['sources']:
                raise ValueError(f'{key}: missing source {ref}')
        links = row.get('knowledge_ids', [])
        for link in links:
            other = index.get(link)
            if not other or link == key:
                raise ValueError(f'{key}: invalid reference {link}')
            if any(row[k] != other[k] for k in ('object_id', 'object_version')):
                raise ValueError(f'{key}: cross-object or version reference {link}')
            if (not set(other['applicable_conditions']) <= set(row['applicable_conditions'])
                    or not set(row['tasks']) <= set(other['tasks'])
                    or row['review_status'] == 'approved' and other['review_status'] != 'approved'):
                raise ValueError(f'{key}: unavailable dependency {link}')
        level = row['evidence_level']
        if row['kind'] == 'fact' and level in ('engineering_hypothesis', 'unknown'):
            raise ValueError(f'{key}: unsupported fact')
        if level == 'unknown' and row['review_status'] == 'approved':
            raise ValueError(f'{key}: unknown evidence cannot be approved')
        if row['kind'] == 'case':
            if row['conclusion'] == 'verified' and level != 'verified_experiment':
                raise ValueError(f'{key}: unsupported verification')
            if 'signature' in row or 'anchor_id' in row:
                anchor = row.get('anchor_id')
                if anchor not in links or not index[anchor].get('candidate') or not row.get('signature'):
                    raise ValueError(f'{key}: invalid signature anchor')
                for feature in row['signature']:
                    if feature not in links or index[feature]['kind'] != 'fact':
                        raise ValueError(f'{key}: invalid feature {feature}')
    return {table: len(document[table]) for table in TABLES}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON field')
    return result


def load(path=DATA):
    document = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_unique)
    validate(document)
    return document


def _names(values):
    if not isinstance(values, (list, tuple, set)) or any(
            not isinstance(v, str) or not v.strip() for v in values):
        raise ValueError('expected a collection of names')
    return sorted(set(values))


def select(document, object_id, object_version, conditions=(), task=None):
    """Only approved rows enter the working set. Audit contains IDs and reasons only."""
    if object_id not in document['objects'] or not isinstance(object_version, str) or not object_version.strip():
        raise ValueError('object and version required')
    if task not in (None, 'test', 'diagnosis'):
        raise ValueError('invalid task')
    conditions = _names(conditions)
    if not set(conditions) <= set(document['objects'][object_id]['conditions']):
        raise ValueError('undeclared query condition')
    accepted, blocked = {}, {}
    for table in TABLES:
        for row in document[table]:
            reasons = [k for k, value in (('object_id', object_id), ('object_version', object_version),
                                         ('review_status', 'approved')) if row[k] != value]
            if not set(row['applicable_conditions']) <= set(conditions):
                reasons.append('applicable_conditions')
            if task and task not in row['tasks']:
                reasons.append('task')
            if reasons:
                blocked[row['id']] = reasons
            else:
                accepted[row['id']] = row
    return dict(sorted(accepted.items())), blocked


def _sources(document, rows):
    keys = {ref.split('#')[0] for row in rows for ref in row['source_refs']}
    return {key: document['sources'][key] for key in sorted(keys)}


def snapshot(document, object_id, object_version, task, conditions=()):
    rows, _ = select(document, object_id, object_version, conditions, task)
    if not task or not rows:
        raise ValueError('snapshot requires a task and matching entries')
    body = dict(schema_version=document['schema_version'], object_id=object_id,
                object_version=object_version, task=task, conditions=_names(conditions),
                entries=deepcopy(list(rows.values())), sources=_sources(document, rows.values()))
    return {'sha256': digest(body), 'snapshot': body}


def _terms(text):
    for token in re.findall(r'[\u3400-\u9fff]+|[a-z0-9_.]+', text.casefold()):
        if '\u3400' <= token[0] <= '\u9fff':
            yield from (token[i:i+2] for i in range(max(1, len(token)-1)))
        else:
            yield token


def _grams(text):
    clean = ''.join(re.findall(r'\w+', text.casefold()))
    return Counter(clean[i:i+n] for n in (1, 2, 3) for i in range(len(clean)-n+1))


def _cosine(left, right):
    def norm(v):
        return math.sqrt(sum(n*n for n in v.values()))
    return sum(n * right[k] for k, n in left.items()) / (norm(left) * norm(right) or 1)


def _bm25(query, docs):
    size = len(docs)
    mean = sum(d.total() for d in docs.values()) / size
    df = Counter(term for d in docs.values() for term in d)
    weights = {w: math.log(1 + (size - df[w] + .5) / (df[w] + .5)) for w in query}
    for key, counts in docs.items():
        length = 1.2 * (.25 + .75 * counts.total() / mean)
        yield key, sum(idf * 2.2 * counts[w] / (counts[w] + length) for w, idf in weights.items())


def _text(value):
    if isinstance(value, list):
        return ' '.join(map(_text, value))
    if isinstance(value, dict):
        return ' '.join(_text(value[k]) for k in sorted(value)
                        if k not in ('source_refs', 'knowledge_ids', 'tasks', 'object_id',
                                     'object_version', 'review_status', 'evidence_level', 'kind'))
    return str(value)


def retrieve(document, query, *, limit=10, audit=False, **scope):
    if not isinstance(query, str) or not query.strip() or type(limit) != int or limit < 1:
        raise ValueError('nonempty query and positive limit required')
    rows, blocked = select(document, **scope)
    result = {'hits': [], 'sources': {}}
    if audit:
        result['blocked'] = blocked
    if not rows:
        return result
    query = query.strip().casefold()
    texts = {k: row['summary'] + ' ' + _text(row) for k, row in rows.items()}
    grams = _grams(query)
    scores = {
        'bm25': dict(_bm25(_terms(query), {k: Counter(_terms(v)) for k, v in texts.items()})),
        'cosine': {k: _cosine(grams, _grams(v)) for k, v in texts.items()},
    }
    ranks = {k: {} for k in rows}
    for method, values in scores.items():
        ordered = sorted((k for k in rows if values[k] > 0), key=lambda k: (-values[k], k))
        for rank, key in enumerate(ordered, 1):
            ranks[key][method] = rank
    hits = []
    for key, row in rows.items():
        fields = {'id': [key], 'alias': row.get('aliases', []), 'signal': row['signals']}
        exact = next((name for name, values in fields.items() if query in map(str.casefold, values)), None)
        if exact or ranks[key]:
            hits.append(dict(entry=row, exact=exact, ranks=ranks[key],
                             rrf=sum(1 / (60 + r) for r in ranks[key].values())))
    priority = {'id': 0, 'alias': 1, 'signal': 2, None: 3}
    hits.sort(key=lambda h: (priority[h['exact']], -h['rrf'], h['entry']['id']))
    result['hits'] = hits[:limit]
    result['sources'] = _sources(document, (hit['entry'] for hit in result['hits']))
    return result
