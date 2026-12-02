"""Exact structured lookup over the pinned public API catalogue."""
import hashlib,json,re
from pathlib import Path
from .core import RetrievalError, _resolve_repository
from .document_navigation import _github_citation_url

_RAW_STRING = re.compile(r'(?:u8|u|U|L)?R"([^ ()\\\t\r\n]{0,16})\(')


def _entries(root):
    p=Path(root)/'manifests/api-catalogue.json'
    try:
        data=json.loads(p.read_text(encoding='utf-8'));return data,data['entries']
    except (OSError,ValueError,KeyError) as e:raise RetrievalError('catalogue_unavailable',str(e))


def _blank_non_code(code):
    """Blank C/C++ comments and string/char literals, keeping length and newlines.

    Identifier navigation only, not parsing: preprocessor branches, macros,
    namespace qualification and template semantics are not evaluated.
    """
    n=len(code);i=0;chars=list(code)
    while i<n:
        two=code[i:i+2];j=None
        raw_string=_RAW_STRING.match(code,i)
        if raw_string:
            closing=')'+raw_string.group(1)+'"'
            end=code.find(closing,raw_string.end())
            j=n if end<0 else end+len(closing)
        elif two=='//':
            j=code.find('\n',i)
            while j>=0 and code[i:j].rstrip('\r').endswith('\\'):
                j=code.find('\n',j+1)
            j=n if j<0 else j
        elif two=='/*':
            j=code.find('*/',i+2);j=n if j<0 else j+2
        elif code[i] in '"\'':
            # An apostrophe inside a numeric token is a C++ digit separator.
            start=i-1
            while start>=0 and (code[start].isalnum() or code[start] in "_.'"):
                start-=1
            if code[i]=="'" and start+1<i and code[start+1].isdigit() and i+1<n and code[i+1].isalnum():
                i+=1;continue
            quote=code[i];j=i+1
            while j<n and code[j]!=quote:
                j+=2 if code[j]=='\\' else 1
            j=min(n,j+1)
        if j is None:
            i+=1;continue
        for k in range(i,j):
            if chars[k]!='\n':chars[k]=' '
        i=j
    return ''.join(chars)


def _qualified_request(value):
    """Split an exact-miss request into (group prefix, separator, owner, member).

    Hints are declaration navigation only; this does not resolve namespaces,
    modules, overloads, inheritance or template arguments.
    """
    for prefix, separator in (('cpp_', '::'), ('python_', '.')):
        if separator not in value:
            continue
        owner, member = value.rsplit(separator, 1)
        if owner and member.isidentifier() and all(part.isidentifier() for part in owner.split(separator)):
            return prefix, separator, owner, member
    return None


def _same_declared_owner(requested_owner, candidate_owner, separator):
    """True only when the request owner ends at a declared owner segment boundary."""
    return candidate_owner == requested_owner or requested_owner.endswith(separator + candidate_owner)


_HINT_FIELDS = ('id', 'parent', 'name', 'group', 'repository', 'commit',
                'source_path', 'line_start', 'line_end')


def _declaration_hint(entry, matched):
    row = {key: entry[key] for key in _HINT_FIELDS if key in entry}
    if isinstance(entry.get('source_url'), str):
        row['source_url'] = entry['source_url']
        if (isinstance(entry.get('commit'), str) and type(entry.get('line_start')) is int
                and type(entry.get('line_end')) is int):
            citation = _github_citation_url(entry)
            if citation:
                row['citation_url'] = citation
    if matched != entry.get('name'):
        row['matched_alias'] = matched
    return row


def _workflow_routes(root):
    """An optional, hash-bound navigation layer, never runtime support evidence."""
    root=Path(root).resolve();path=root/'manifests/api-task-map.json'
    if not path.is_file():return {}
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
        for rel,expected in data['inputs'].items():
            source=(root/rel).resolve()
            if not source.is_relative_to(root/'manifests'):
                raise RetrievalError('invalid_source','workflow input outside manifests')
            if hashlib.sha256(source.read_bytes()).hexdigest()!=expected:
                raise RetrievalError('source_changed','API workflow mapping input changed')
        return {x['entry_id']:x for x in data['entries']}
    except (OSError,ValueError,KeyError) as e:
        raise RetrievalError('catalogue_unavailable','invalid workflow mapping: '+str(e))


def lookup(root, name=None, group=None, repository=None, commit=None, offset=0, limit=20, parent=None, *,
           names=None):
    if type(offset) is not int or offset<0 or type(limit) is not int or limit<1:
        raise RetrievalError('invalid_argument','offset>=0 and positive limit required')
    for value in (name,group,repository,commit,parent):
        if value is not None and not isinstance(value, str):
            raise RetrievalError('invalid_argument', 'filters must be strings')
    if names is not None:
        if name is not None or not isinstance(names, list) or not names or not all(
                isinstance(value, str) and value.strip() for value in names):
            raise RetrievalError('invalid_argument', 'pass either name or a non-empty names list')
    requested_order = list(dict.fromkeys(names)) if names is not None else ([name] if name is not None else [])
    requested = set(requested_order)
    qualified = {value: parsed for value in requested_order
                 if (parsed := _qualified_request(value)) is not None}
    wanted = {(prefix, member) for prefix, _, _, member in qualified.values()}
    candidates = {}
    data,entries=_entries(root);routes=_workflow_routes(root)
    repository = _resolve_repository(repository, (entry.get('repository') for entry in entries))
    # Discovery aid: groups are fixed declaration categories of the whole pinned catalogue,
    # counted before any request filter or pagination, not device support.
    groups={}
    for x in entries:
        if isinstance(x.get('group'),str):groups[x['group']]=groups.get(x['group'],0)+1
    catalogue_groups=dict(sorted(groups.items()))
    filters = {'group': group, 'repository': repository, 'commit': commit, 'parent': parent}
    rows = []
    found = set()
    for entry in entries:
        if any(value is not None and entry.get(key) != value for key, value in filters.items()):
            continue
        aliases = entry.get('lookup_aliases')
        declared_names = [entry.get('name'), *(aliases if isinstance(aliases, list) else [])]
        exact_names = declared_names
        owner = entry.get('parent')
        entry_group = entry.get('group') or ''
        if owner and entry_group.startswith(('cpp_', 'python_')):
            prefix = 'cpp_' if entry_group.startswith('cpp_') else 'python_'
            separator = '::' if prefix == 'cpp_' else '.'
            members = [value for value in declared_names if isinstance(value, str) and value.isidentifier()]
            exact_names = declared_names + [f'{owner}{separator}{member}' for member in members]
            if wanted and isinstance(owner, str):
                for key in wanted.intersection((prefix, member) for member in members):
                    candidates.setdefault(key, []).append(entry)
        matches = requested.intersection(exact_names)
        if requested and not matches:
            continue
        rows.append(entry)
        found.update(matches)
    selected=rows[offset:offset+limit]
    fields=('id','group','name','parent','declared_kind','numeric_id','default_expression','source_path','line_start','line_end','repository','commit','status',
            'name_kind','interface_type','service_type','service_definition_id','action_type','action_definition_id')
    if names is not None:
        fields += ('signature', 'source_url')
    result = {'total':len(rows),'offset':offset,'next_offset':offset+len(selected) if offset+len(selected)<len(rows) else None,
            'entries':[{**{k:x[k] for k in fields if k in x},
                        **({'workflow_route':{k:routes[x['id']][k] for k in ('state','task_ids','basis')}} if x['id'] in routes else {})} for x in selected],
            'inventory_complete':data.get('inventory_complete',False),
            'catalogue_groups':catalogue_groups,
            'catalogue_groups_scope':'Declared entry counts per group across the entire fixed catalogue '
                                     'before any request filters or pagination; use a key as the exact group value. '
                                     'This does not indicate device support or measured capability.',
            'support_note':'Exact source declarations only; model support and current device values are NOT inferred.'}
    if names is not None:
        result['missing_names'] = [value for value in requested_order if value not in found]
    hints = []
    hint_total = 0
    for value, (prefix, separator, owner, member) in qualified.items():
        if value in found:
            continue
        scoped = candidates.get((prefix, member), [])
        same_owner = [entry for entry in scoped if _same_declared_owner(owner, entry['parent'], separator)]
        eligible = same_owner or scoped
        hint_total += len(eligible)
        remaining = limit - len(hints)
        hints.extend({'requested_name': value, **_declaration_hint(entry, member)}
                     for entry in eligible[:remaining])
    if hints:
        result['declaration_hints'] = {
            'note': 'Same-member declarations from the scoped catalogue; declaration navigation only. '
                    'Same spelling does not imply inheritance, applicability to the requested owner, or runtime support.',
            'total': hint_total,
            'truncated': hint_total > limit,
            'hints': hints}
    hinted = {row['requested_name'] for row in hints}
    unresolved = [value for value in requested_order if value not in found and value not in hinted]
    if unresolved:
        from .api_discovery import discover, source_mentions, unresolved_context

        pinned = [entry for entry in entries
                  if (repository is None or entry.get('repository') == repository)
                  and (commit is None or entry.get('commit') == commit)]
        candidates, without_candidate = discover(root, unresolved, pinned, filters, limit)
        uses = source_mentions(root, without_candidate, repository, commit, limit - len(candidates))
        located = {row['requested_name'] for row in uses}
        remaining = [value for value in without_candidate if value not in located]
        if candidates or uses:
            result['api_discovery'] = {
                'note': 'Candidates lead to source declarations. Check owner, overload, units and version. '
                        'Candidate scope records an explicit group or owner difference. Sources are code occurrences.',
                'candidates': candidates,
                'without_candidate': remaining,
                **({'sources': uses} if uses else {}),
            }
        scoped = [value for value in remaining if group or repository or commit or parent
                  or _qualified_request(value.partition('(')[0].strip())]
        if scoped:
            result['unresolved_api'] = unresolved_context(root, scoped, pinned, filters, limit)
    return result


def _native_declaration_code(raw,item,span):
    """Use checked type byte spans or source-matched C/C++ signatures.

    A function's body and adjacent declarations are deliberately not used to
    infer parameter/return-type navigation. Existing entries without a signature
    remain readable without this optional navigation field.
    """
    if item.get('group')=='c_type' and span is not None:
        return _blank_non_code(raw[span[0]:span[1]].decode('utf-8'))
    if item.get('group') not in ('c_function','cpp_member') or not isinstance(item.get('signature'),str):
        return None
    lines=raw.decode('utf-8').splitlines(keepends=True)
    first=item['line_start'];last=item['line_end']
    if type(first) is not int or type(last) is not int or not 1<=first<=last<=len(lines):
        raise RetrievalError('invalid_source','invalid native declaration line bounds')
    signature=re.sub(r'\s+',' ',_blank_non_code(item['signature'])).strip()
    code=re.sub(r'\s+',' ',_blank_non_code(''.join(lines[first-1:last]))).strip()
    # The catalogue omits a leading template parameter list from signatures.
    prefix=r'(?:template\s*<[^{};]*>\s*)*'
    if not signature or not re.match(prefix+re.escape(signature)+r'(?=\s|$|[;{])',code):
        raise RetrievalError('invalid_source','catalogue signature does not match source declaration range')
    return signature


def _native_type_references(root,entries,item,raw,span,limit):
    """Types declared in this pinned snapshot that appear as identifiers in the entry's
    checked declaration span. Navigation only: no AST semantics or ABI inference."""
    code=_native_declaration_code(raw,item,span)
    if code is None:return None
    tokens=set(re.findall(r'(?<!\w)[A-Za-z_]\w*',code))
    found=[];verified={}
    for other in entries:
        if other.get('group')!='c_type' or other['id']==item['id']:continue
        if other.get('repository')!=item.get('repository') or other.get('commit')!=item.get('commit'):continue
        aliases=[a for a in [other.get('name'),*(other.get('lookup_aliases') or [])] if isinstance(a,str)]
        matched=sorted(set(t for t in tokens if t in aliases))
        if not matched:continue
        path=(root/other.get('local_path','')).resolve()
        if not path.is_relative_to(root/'upstream'):
            raise RetrievalError('invalid_source','native type source outside upstream')
        try:
            if path not in verified:verified[path]=hashlib.sha256(path.read_bytes()).hexdigest()
            digest=verified[path]
        except OSError as exc:
            raise RetrievalError('source_changed','native type source unavailable') from exc
        if digest!=other.get('source_sha256'):
            raise RetrievalError('source_changed','native type source changed')
        found.append({'id':other['id'],'name':other['name'],'matched_aliases':matched,
                      'declared_kind':other.get('declared_kind'),'source_path':other.get('source_path'),
                      'line_start':other.get('line_start'),'line_end':other.get('line_end')})
    found.sort(key=lambda r:(r['name'],r['source_path'] or '',r['line_start'] or 0,r['id']))
    return {'total':len(found),'truncated':len(found)>limit,'limit':limit,
            'scope':'Same repository and commit; identifiers in type definitions or function signatures, excluding comments/literals. '
                    'Navigation only, not semantic type resolution, ABI or runtime support.',
            'references':found[:limit]}


def get_entry(root,entry_id,offset=0,max_chars=4000,reference_limit=16):
    if type(reference_limit) is not int or reference_limit < 1:
        raise RetrievalError("invalid_argument", "reference_limit must be a positive integer")
    if not isinstance(entry_id,str):raise RetrievalError('invalid_argument','invalid entry id')
    if type(offset) is not int or offset<0 or type(max_chars) is not int or max_chars<1:raise RetrievalError('invalid_argument','invalid page bounds')
    data,entries=_entries(root);item=next((x for x in entries if x['id']==entry_id),None)
    if item is None:raise RetrievalError('unknown_entry','unknown catalogue entry')
    root=Path(root).resolve();path=(root/item['local_path']).resolve()
    if not path.is_relative_to(root/'upstream'):raise RetrievalError('invalid_source','outside upstream')
    try:
        raw=path.read_bytes()
    except OSError as exc:
        raise RetrievalError('source_changed','catalogue source unavailable') from exc
    if hashlib.sha256(raw).hexdigest()!=item['source_sha256']:raise RetrievalError('source_changed','catalogue source hash mismatch')
    for ref in item.get('related_sources',[]):
        related=(root/ref['path']).resolve()
        if not related.is_relative_to(root/'upstream'):
            raise RetrievalError('invalid_source','ROS interface dependency outside upstream')
        try:
            digest=hashlib.sha256(related.read_bytes()).hexdigest()
        except OSError as exc:
            raise RetrievalError('source_changed','ROS interface dependency unavailable') from exc
        if digest!=ref['sha256']:
            raise RetrievalError('source_changed','ROS interface dependency changed')
    lines=raw.decode().splitlines(keepends=True)
    layout={}
    if 'layout_directives' in item:
        directives=item['layout_directives']
        if not isinstance(directives,list):
            raise RetrievalError('invalid_source','invalid layout directives')
        for directive in directives:
            if not isinstance(directive,dict):
                raise RetrievalError('invalid_source','invalid layout directive')
            first=directive.get('line_start');last=directive.get('line_end')
            if (type(first) is not int or type(last) is not int or not 1<=first<=last<=len(lines)
                    or directive.get('text')!=''.join(lines[first-1:last]).rstrip('\r\n')):
                raise RetrievalError('invalid_source','layout directive differs from source')
        layout={'layout_context':{'scope':'File packing directives only; preprocessor conditions and effective ABI are not evaluated.',
                                  'directives':directives}}
    span=None
    if 'declaration_byte_start' in item or 'declaration_byte_end' in item:
        start=item.get('declaration_byte_start');stop=item.get('declaration_byte_end')
        if (type(start) is not int or type(stop) is not int or not 0<=start<stop<=len(raw)
                or raw[start]&0xC0==0x80 or stop<len(raw) and raw[stop]&0xC0==0x80):
            raise RetrievalError('invalid_source','invalid declaration byte bounds')
        if (raw[:start].count(b'\n')+1!=item['line_start']
                or raw[:stop-1].count(b'\n')+1!=item['line_end']):
            raise RetrievalError('invalid_source','declaration byte and line bounds disagree')
        span=(start,stop)
    # Include the adjacent Doxygen contract: declarations alone omit ownership,
    # parameter units, nullability and error semantics.
    declaration_begin=max(0,item['line_start']-1);begin=declaration_begin;end=item['line_end']
    previous=begin-1
    while previous>=0 and not lines[previous].strip() and begin-previous<=3:previous-=1
    # An earlier statement on this line owns any preceding documentation.
    contract_allowed=span is None or not raw[raw.rfind(b'\n',0,span[0])+1:span[0]].strip()
    if contract_allowed and previous>=0 and lines[previous].rstrip().endswith('*/'):
        for index in range(previous,-1,-1):
            if '/**' in lines[index] or '/*!' in lines[index]:
                begin=index;break
            if index<previous and '*/' in lines[index]:break
    source_bytes={}
    if span is not None:
        start,stop=span
        if begin<declaration_begin:
            start=len(''.join(lines[:begin]).encode('utf-8'))
        content=raw[start:stop].decode('utf-8')
        source_bytes={'byte_start':start,'byte_end':stop,
                      'declaration_byte_start':span[0],'declaration_byte_end':span[1]}
    else:
        content=''.join(lines[begin:end])
    if offset>len(content):raise RetrievalError('invalid_argument','offset beyond entry')
    snippet=content[offset:offset+max_chars];next_offset=offset+len(snippet) if offset+len(snippet)<len(content) else None
    workflow=_workflow_routes(root).get(entry_id)
    if workflow:
        for source in workflow.get('wrapper_sources',[]):
            wrapper=(root/source['path']).resolve()
            if not wrapper.is_relative_to(root/'upstream'):
                raise RetrievalError('invalid_source','wrapper source outside upstream')
            try:
                wrapper_digest=hashlib.sha256(wrapper.read_bytes()).hexdigest()
            except OSError as exc:
                raise RetrievalError('source_changed','Python wrapper lineage unavailable') from exc
            if wrapper_digest!=source['sha256']:
                raise RetrievalError('source_changed','Python wrapper lineage changed')
    interface_keys=('interface_type','service_type','service_definition_id','action_type','action_definition_id','type_resolution','name_kind','name_expression',
                    'service_type_expression','action_type_expression','callback_expressions','registration_form','enclosing_function','registration_context','interface_references','unresolved_interfaces')
    interface={k:item[k] for k in interface_keys if k in item}
    if interface:
        interface['availability_note']='Source declaration and registration context only; resolve actual node namespace and query the running ROS graph. This reads source only; no service/action/device execution.'
    natives=_native_type_references(root,entries,item,raw,span,reference_limit)
    source = {**{k:item[k] for k in ('source_url','commit','source_sha256','source_path','line_start','line_end')},
              'line_start':begin+1,'declaration_line_start':declaration_begin+1,**source_bytes}
    if citation_url := _github_citation_url(source):
        source['citation_url'] = citation_url
    return {'id':entry_id,'name':item['name'],'group':item['group'],'text':snippet,'offset':offset,'next_offset':next_offset,
            'total_chars':len(content),'comment':item.get('comment',''),
            'source':source,
            'status':item['status'],'device_reading':False,
            **layout,
            **({'parent':item['parent']} if 'parent' in item else {}),
            **({'interface':interface} if interface else {}),
            **({'native_type_references':natives} if natives is not None else {}),
            'workflow_route':workflow,
            'workflow_note':'Navigation to task instructions only; not evidence of runtime support or completed execution.'}
