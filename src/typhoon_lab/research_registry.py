"""Local source registry. Never mix acquisition roots or deterministic families across splits."""
from collections import defaultdict

from jsonschema import Draft202012Validator

from .pmsm_research import read
from .research_benchmark import local_path
from .utils import PROJECT, sha256

SCHEMA = Draft202012Validator(read(PROJECT / 'configs/research-registry.schema.json'))


def _hashes(row):
    source = local_path(row['source'])
    if row['kind'] != 'software_run':
        return {'source_sha256': sha256(source)}
    if read(source / 'manifest.json')['kind'] != 'run':
        raise ValueError('expected software run directory')
    return dict(source_sha256=sha256(source / 'waveforms.csv'), config_sha256=sha256(source / 'config.json'),
                manifest_sha256=sha256(source / 'manifest.json'))


def validate_registry(document, *, check_sources=True):
    error = next(SCHEMA.iter_errors(document), None)
    if error:
        raise ValueError(f'{error.json_path}: {error.message}')
    rows = document['entries']
    by_id = {row['id']: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError('duplicate evidence ID')
    groups = defaultdict(set)
    deterministic = {row['config_family'] for row in rows if row['deterministic_rerun']}
    for row in rows:
        if check_sources and any(row[k] != v for k, v in _hashes(row).items()):
            raise ValueError(f"source digest mismatch: {row['id']}")
        if row['kind'] == 'diagnosis':
            parent = by_id.get(row['parent_id'])
            if (not parent or parent['kind'] == 'diagnosis' or any(parent[k] != row[k] for k in
                    ('acquisition_id', 'config_family', 'deterministic_rerun', 'split'))):
                raise ValueError('derived case must inherit source root, family, rerun status and split')
        keys = ['acquisition_id', 'source_sha256']
        if row['config_family'] in deterministic:
            keys.append('config_family')
        if row['kind'] == 'software_run':
            keys.append('config_sha256')
        for key in keys:
            groups[key, row[key]].add(row['split'])
    for (field, value), splits in groups.items():
        if len(splits) > 1:
            raise ValueError(f'cross-split leakage: {field}={value} in {sorted(splits)}')
    return len(rows)


def build_registry(entries):
    rows = []
    for entry in entries:
        hashes = _hashes(entry)
        if any(key in entry and entry[key] != value for key, value in hashes.items()):
            raise ValueError('declared source digest mismatch')
        rows.append({**entry, **hashes})
    document = {'schema_version': 1, 'entries': rows}
    validate_registry(document, check_sources=False)
    return document
