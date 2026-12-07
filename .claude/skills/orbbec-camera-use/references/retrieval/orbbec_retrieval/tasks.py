"""Task contracts are plans with evidence requirements, never execution results."""
import json
from pathlib import Path
from .core import RetrievalError

def localized_titles(root):
    path = Path(root) / 'manifests/task-titles.json'
    if not path.is_file():
        return {}
    try:
        labels = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return labels if isinstance(labels, dict) else {}


def localized_title(task, titles):
    labels = titles.get(task.get('id'))
    if isinstance(labels, dict) and labels.get('source_name') == task.get('name'):
        return labels.get('en') if isinstance(labels.get('en'), str) else None
    return None


def _load(root):
    try:
        tasks = json.loads((Path(root) / 'manifests/task-contracts.json').read_text(encoding='utf-8'))['tasks']
    except (OSError, ValueError, KeyError) as exc:
        raise RetrievalError('contracts_unavailable', str(exc))
    titles = localized_titles(root)
    for task in tasks:
        title = localized_title(task, titles)
        if title:
            task['name_en'] = title
    return tasks

def list_tasks(root,capability_id=None,offset=0,limit=20):
 if type(offset) is not int or offset<0 or type(limit) is not int or limit<1:raise RetrievalError('invalid_argument','invalid pagination')
 if capability_id is not None and not isinstance(capability_id, str):raise RetrievalError('invalid_argument','invalid capability ID')
 rows=[t for t in _load(root) if capability_id is None or t['capability']==capability_id];page=rows[offset:offset+limit]
 return {'total':len(rows),'tasks':[{k:t.get(k) for k in ('id','name','name_en','capability','documentation_status','hardware_status') if k != 'name_en' or k in t} for t in page],
         'next_offset':offset+len(page) if offset+len(page)<len(rows) else None,'execution_performed':False}

def get_task(root,task_id,offset=0,max_chars=4000):
 if type(offset) is not int or offset<0 or type(max_chars) is not int or max_chars<1:raise RetrievalError('invalid_argument','invalid bounds')
 item=next((x for x in _load(root) if x['id']==task_id),None)
 if item is None:raise RetrievalError('unknown_task','task ID not found')
 content=json.dumps(item,ensure_ascii=False,indent=2)
 # JSON has one canonical top-level key per line. Expose exact offsets rather
 # than repeat large source/version blocks before the requested task section.
 keys=('conditions','source_refs','api_refs','prerequisites','steps','expected_output','acceptance','failure_handling','guides','gaps')
 section_offsets={key:content.index('\n  '+json.dumps(key,ensure_ascii=False)+': ')+1 for key in keys if key in item}
 if offset>len(content):raise RetrievalError('invalid_argument','offset beyond contract')
 part=content[offset:offset+max_chars];end=offset+len(part)
 return {'task_id':task_id,'text':part,'offset':offset,'total_chars':len(content),'next_offset':end if end<len(content) else None,
         'section_offsets':section_offsets,'execution_performed':False}
