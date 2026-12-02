"""Search the recorded official-resource links without indexing downloaded webpages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import unquote
from . import core

# Synonyms describe link text, not a claim that a target has been downloaded.
_TYPES = {
    'firmware': ('firmware', '固件'),
    'datasheet': ('datasheet', '规格书', '参数表'),
    'manual': ('manual', 'documentation', '文档', '手册'),
    'quick start': ('quick start', 'quick-start', 'quickstart', '快速入门', '快速使用'),
    'certificate': ('certificate', 'certification', '合规', '认证', '证书'),
    'cad': ('cad', '结构图', '图纸'),
    'sdk': ('sdk',),
    'video': ('video', '视频', '教程'),
}

def _norm(value: str) -> str:
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', unquote(value).casefold())

def _model_matches(model: str, value: str) -> bool:
    # Allow spaces and punctuation between model parts, but never accept a longer
    # ASCII alphanumeric suffix (335L must not match 335Le).
    parts = list(_norm(model))
    if not parts:
        return False
    pattern = r"(?<![a-z0-9])" + r"[^a-z0-9\u4e00-\u9fff]*".join(map(re.escape, parts)) + r"(?![a-z0-9])"
    return bool(re.search(pattern, unquote(value).casefold()))


def lookup(root: str, model: str | None = None, resource_type: str | None = None,
           offset: int = 0, limit: int = 20) -> dict:
    if (model is not None and not _norm(model)) or (resource_type is not None and not _norm(resource_type)):
        raise core.RetrievalError('invalid_argument', 'Model and type must contain letters or digits when provided.')
    if (model is None and resource_type is None) or type(offset) is not int or type(limit) is not int or offset < 0 or limit < 1:
        raise core.RetrievalError('invalid_argument', 'Provide model or resource type; offset >= 0 and a positive limit.')
    path = Path(root) / 'manifests/official-resource-index.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        links = data['links']
        if not isinstance(links, list) or any(not isinstance(link, dict) for link in links):
            raise ValueError('links must be an array of records')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise core.RetrievalError('resource_index_unavailable', f'Cannot read resource index: {exc}') from exc
    term = _norm(resource_type) if resource_type is not None else ""
    aliases = next((values for key, values in _TYPES.items()
                    if term in {_norm(key), *(_norm(v) for v in values)}), (resource_type,))
    found = []
    for link in links:
        # Only explicit product text in the record, never its source page or URL.
        model_fields = [k for k in ('product_label', 'label', 'column_label', 'category_label')
                        if model is not None and _model_matches(model, str(link.get(k) or ''))]
        if model is not None and not model_fields:
            continue
        type_fields = [k for k in ('label', 'column_label', 'category_label', 'url', 'resource_hint')
                       if resource_type is not None and any(_norm(alias) in _norm(str(link.get(k) or '')) for alias in aliases)]
        if resource_type is not None and not type_fields:
            continue
        item = {k: link[k] for k in ('id', 'product_label', 'label', 'column_label', 'category_label', 'source_page', 'source_page_sha256',
                'source_kind', 'url', 'resource_hint', 'local_url_matches', 'verified_download_match', 'folder_members', 'product_reference') if k in link}
        item['match_basis'] = {'model_fields': model_fields, 'type_fields': type_fields}
        members = link.get('folder_members') or []
        if not isinstance(members, list) or any(not isinstance(member, dict) for member in members):
            raise core.RetrievalError('resource_index_unavailable', 'Invalid folder members in resource index')
        item['offline_status'] = ('verified_folder_member' if any(m.get('path') for m in members) else
                                  'folder_listing_only' if members else
                                  'verified_download_match' if link.get('verified_download_match') else
                                  'url_association_only' if link.get('local_url_matches') else 'not_recorded')
        found.append(item)
    return {'model': model, 'resource_type': resource_type, 'total': len(found), 'offset': offset,
            'next_offset': offset + limit if offset + limit < len(found) else None,
            'results': found[offset:offset + limit], 'inventory_complete': data.get('inventory_complete', False),
            'scope': data.get('scope'), 'note': 'Snapshot link discovery only; offline status is recorded evidence, not live availability or device compatibility.'}
