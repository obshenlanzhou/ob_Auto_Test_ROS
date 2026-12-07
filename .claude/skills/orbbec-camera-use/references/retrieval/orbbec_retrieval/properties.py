"""Versioned property lookup. Documentation facts only; never accesses devices."""
import hashlib
import json
from pathlib import Path
from .core import RetrievalError


def _load(root):
    root = Path(root).resolve()
    try:
        data = json.loads((root / 'manifests/properties.json').read_text(encoding='utf-8'))
        for rel, expected in data['inputs'].items():
            path = (root / rel).resolve()
            if not path.is_relative_to(root): raise RetrievalError('invalid_source', 'input outside package root')
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise RetrievalError('source_changed', 'property catalogue inputs changed; rebuild required')
        return data
    except (OSError, ValueError, KeyError) as exc:
        raise RetrievalError('catalogue_unavailable', str(exc)) from exc


def list_properties(root, query=None, kind=None, commit=None, offset=0, limit=20):
    if type(offset) is not int or offset<0 or type(limit) is not int or limit<1:
        raise RetrievalError('invalid_argument','offset>=0 and positive limit required')
    for value in (query, kind, commit):
        if value is not None and not isinstance(value, str):
            raise RetrievalError('invalid_argument','filters must be strings')
    rows=[r for r in _load(root)['properties'] if (kind is None or r['name_type_hint']==kind)
          and (commit is None or r['sdk_source']['commit']==commit)
          and (query is None or query.casefold() in ' '.join([r['name'],*r['aliases'],r['description']]).casefold())]
    selected=rows[offset:offset+limit]
    return {'total':len(rows),'offset':offset,'next_offset':offset+len(selected) if offset+len(selected)<len(rows) else None,
            'properties':[{k:r[k] for k in ('id','name','numeric_id','name_type_hint','aliases','python_exported_names')} for r in selected],
            'device_reading':False,'runtime_support':'must_query_target_device'}


def get_property(root, name_or_id, model=None, commit=None):
    if not isinstance(name_or_id,str) or not name_or_id.strip():
        raise RetrievalError('invalid_argument','property identifier must be a non-empty string')
    for value in (name_or_id, model, commit):
        if value is not None and (not isinstance(value,str) or not value.strip()):
            raise RetrievalError('invalid_argument','identifiers must be non-empty strings')
    rows=_load(root)['properties']
    item=next((r for r in rows if name_or_id in [r['id'],r['name'],str(r['numeric_id']),*r['aliases']]
               and (commit is None or r['sdk_source']['commit']==commit)),None)
    if item is None:raise RetrievalError('unknown_property','no exact property matches this identifier and SDK commit')
    # Do not attach a different model's permission/range row to the requested model.
    docrows=[r for r in item['documented_rows'] if model is None or model in r['permission_models']]
    return {**item,'documented_rows':docrows,'requested_model':model,
            'model_support':'unknown_until_runtime_query','current_value':None,
            'documentation_note':'Model-scoped table cells are document values, not current device readings. Empty cells mean unspecified.'}
