#!/usr/bin/env python3
"""Linux file backup/restore for a pinned GMSL plan; no installer, SDK or reboot.

All target paths require an explicit root. Restore is a dry run unless --apply
is given. The target trees require exclusive maintenance throughout each call.
Operations use directory descriptors without following interior links. Supported
metadata is mode/uid/gid/mtime; hard links, xattrs/ACLs and special files are
refused. A multi-file restore is not atomic; partial failures include a receipt.
Relocated-root mode permits a different mount path/device number only when the
stored root/scope inodes and nonempty machine identity match. Restore also
requires the complete recorded after-state to match.

Explicit scope options can additionally protect an already mounted active
partition's boot tree and a distinct /usr module tree. This tool does not
discover, mount or select block devices. Repeat the same options when recording
or restoring; paths from a backup never silently expand the requested scope.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmsl

DIRECTORY=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
FILE=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC
META=('mode','uid','gid','mtime_ns')

class Error(ValueError):pass
class PartialRestore(Error):
    def __init__(self, receipt):
        self.receipt=receipt
        super().__init__(receipt['error'])

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def digest(value):return hashlib.sha256(value).hexdigest()
def sealed(record):return {**record,'digest':digest(canonical(record))}
def decode(raw):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise Error('duplicate JSON key: '+key)
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=unique)
def unseal(record):
    if not isinstance(record,dict):raise Error('record must be an object')
    body={k:v for k,v in record.items() if k!='digest'}
    if record.get('digest')!=digest(canonical(body)):raise Error('record digest mismatch')
    return record
def relative(path):
    return isinstance(path,str) and '\x00' not in path and '\\' not in path and (path=='' or all(x not in ('','.','..') for x in path.split('/')) and not path.startswith('/'))
def stable(st):return (st.st_dev,st.st_ino,st.st_mode,st.st_uid,st.st_gid,st.st_size,st.st_nlink,st.st_mtime_ns,st.st_ctime_ns)
def metadata(st):return dict(mode=stat.S_IMODE(st.st_mode),uid=st.st_uid,gid=st.st_gid,mtime_ns=st.st_mtime_ns)

def open_dir(rootfd,path):
    if not relative(path):raise Error('unsafe directory path')
    fd=os.dup(rootfd)
    try:
        for component in path.split('/') if path else ():
            nxt=os.open(component,DIRECTORY,dir_fd=fd);os.close(fd);fd=nxt
        return fd
    except BaseException:os.close(fd);raise

def parent(rootfd,path):
    if not relative(path) or not path:raise Error('invalid target path')
    parts=path.split('/');return open_dir(rootfd,'/'.join(parts[:-1])),parts[-1]

def read_at(dirfd,name,limit=None):
    fd=os.open(name,FILE,dir_fd=dirfd)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):raise Error('expected a regular file: '+name)
        data=bytearray()
        while chunk:=os.read(fd,1024*1024):
            data.extend(chunk)
            if limit is not None and len(data)>limit:raise Error('file exceeds permitted size')
        if stable(before)!=stable(os.fstat(fd)):raise Error('file changed while reading')
        return bytes(data)
    finally:os.close(fd)

def root_identity(root):
    path=Path(root).resolve(strict=True);fd=os.open(path,DIRECTORY)
    try:
        st=os.fstat(fd);machine=None
        try:etc=os.open('etc',DIRECTORY,dir_fd=fd)
        except FileNotFoundError:etc=None
        if etc is not None:
            try:
                try:
                    value=read_at(etc,'machine-id',4096)
                    if value.strip() and value.strip()!=b'uninitialized':machine=digest(value)
                except FileNotFoundError:pass
            finally:os.close(etc)
        return {'realpath':str(path),'device':st.st_dev,'inode':st.st_ino,'machine_id_sha256':machine}
    finally:os.close(fd)

def resolve_base(rootfd,logical):
    """Resolve absolute links under root and relative links under their parent."""
    pending=logical.lstrip('/').split('/');resolved=[];links=0;fd=os.dup(rootfd)
    try:
        while pending:
            part=pending.pop(0)
            if part in ('','.'):continue
            if part=='..':
                if not resolved:raise Error('scope escapes target root')
                resolved.pop();os.close(fd);fd=open_dir(rootfd,'/'.join(resolved));continue
            if '\x00' in part or '\\' in part:raise Error('unsafe scope component')
            st=os.stat(part,dir_fd=fd,follow_symlinks=False)
            if stat.S_ISLNK(st.st_mode):
                links+=1
                if links>40:raise Error('scope symlink loop')
                target=os.readlink(part,dir_fd=fd)
                if target.startswith('/'):
                    resolved=[];os.close(fd);fd=os.dup(rootfd)
                pending=target.split('/')+pending
            else:
                nxt=os.open(part,DIRECTORY,dir_fd=fd)
                if (os.fstat(nxt).st_dev,os.fstat(nxt).st_ino)!=(st.st_dev,st.st_ino):
                    os.close(nxt);raise Error('scope changed during resolution')
                os.close(fd);fd=nxt;resolved.append(part)
        if not resolved:raise Error('whole target root cannot be a scope')
        st=os.fstat(fd)
        return {'physical':'/'.join(resolved),'device':st.st_dev,'inode':st.st_ino}
    finally:os.close(fd)

def catalogue_bytes(catalogue):
    if isinstance(catalogue,dict):return canonical(catalogue)
    return Path(gmsl.CATALOGUE if catalogue is None else catalogue).read_bytes()

def bind(root,plan_raw,cat_raw,*,active_boot_root=None,include_usr_modules=False):
    if not sys.platform.startswith('linux') or not hasattr(os,'listxattr'):raise Error('Linux xattr-capable filesystem APIs required')
    plan=decode(plan_raw);cat=decode(cat_raw)
    if plan!=gmsl.recheck_plan(plan,cat) or plan.get('status')!='matched_candidate':raise Error('plan is not a current matched_candidate')
    kernel=plan['snapshot']['kernel']
    if not isinstance(kernel,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,127}',kernel) or '..' in kernel:raise Error('unsafe kernel path component')
    options={}
    if active_boot_root is not None:
        if not isinstance(active_boot_root,str) or not active_boot_root.startswith('/'):
            raise Error('active boot root must be an absolute logical path inside the selected root')
        active_boot_root=active_boot_root.rstrip('/')
        if not active_boot_root or not relative(active_boot_root[1:]):raise Error('unsafe active boot root')
        options['active_boot_root']=active_boot_root
    if type(include_usr_modules) is not bool:raise Error('include_usr_modules must be a boolean')
    if include_usr_modules:options['include_usr_modules']=True
    identity=root_identity(root);fd=os.open(identity['realpath'],DIRECTORY)
    try:
        modules_path = '/lib/modules/' + kernel
        try:
            modules = resolve_base(fd, modules_path)
        except FileNotFoundError:
            if 'local_candidate' not in plan:
                raise
            modules_path = '/usr' + modules_path
            modules = resolve_base(fd, modules_path)
        scopes = [{'name': 'boot', 'logical': '/boot', **resolve_base(fd, '/boot')},
                  {'name': 'modules', 'logical': modules_path, **modules}]
        if active_boot_root is not None:
            logical=active_boot_root+'/boot'
            scopes.append({'name':'active_boot','logical':logical,**resolve_base(fd,logical)})
        if include_usr_modules:
            logical='/usr/lib/modules/'+kernel;usr=resolve_base(fd,logical)
            if usr['physical']!=scopes[1]['physical']:
                scopes.append({'name':'usr_modules','logical':logical,**usr})
        if 'local_candidate' in plan:
            for scope in scopes:
                if scope['name'] in ('boot', 'active_boot'):
                    # The local deployer writes extlinux and never manages the EFI System Partition.
                    scope['excluded_children'] = ['efi']
        for index,left in enumerate(scopes):
            for right in scopes[index+1:]:
                a,b=left['physical'],right['physical']
                if a==b or a.startswith(b+'/') or b.startswith(a+'/'):raise Error('overlapping scopes')
                if (left['device'],left['inode'])==(right['device'],right['inode']):raise Error('duplicate scope inodes')
        result={'schema':2 if options else 1,'root_identity':identity,'scopes':scopes,'plan_sha256':digest(plan_raw),'catalogue_sha256':digest(cat_raw)}
        if options:result['scope_options']=options
        return result
    finally:os.close(fd)

class ScopeHandles:
    """Hold approved directory roots; pathname replacement cannot redirect writes."""
    def __init__(self,bound):
        self.bound=bound;self.scopes={s['name']:s for s in bound['scopes']};self.fds={};self.opened=[]
        try:
            self.fd=os.open(bound['root_identity']['realpath'],DIRECTORY);self.opened.append(self.fd)
            self._identity(self.fd,bound['root_identity'],'target root')
            for name,scope in self.scopes.items():
                fd=open_dir(self.fd,scope['physical']);self.opened.append(fd)
                self._identity(fd,scope,name);self.fds[name]=fd
        except BaseException:
            self.close();raise
    @staticmethod
    def _identity(fd,expected,name):
        st=os.fstat(fd)
        if (st.st_dev,st.st_ino)!=(expected['device'],expected['inode']):raise Error('bound directory identity changed: '+name)
    def check_visible(self):
        expected=self.bound['root_identity'];st=os.stat(expected['realpath'],follow_symlinks=False)
        if (st.st_dev,st.st_ino)!=(expected['device'],expected['inode']):raise Error('bound target root path changed')
        for name,scope in self.scopes.items():
            fd=open_dir(self.fd,scope['physical'])
            try:self._identity(fd,scope,name)
            finally:os.close(fd)
    def check_path(self,scope,path):
        if path.split('/', 1)[0] in self.scopes[scope].get('excluded_children', ()):
            raise Error('path outside the protected file scope: ' + path)
    def parent(self,scope,path):
        self.check_path(scope,path)
        self.check_visible()
        return parent(self.fds[scope],path)
    def directory(self,scope,path):
        self.check_path(scope,path)
        self.check_visible()
        return open_dir(self.fds[scope],path)
    def close(self):
        while self.opened:os.close(self.opened.pop())

def scan(bound):
    root=bound['root_identity']['realpath'];rootfd=os.open(root,DIRECTORY);records=[]
    def walk(fd,scope,path):
        before=os.fstat(fd)
        if os.listxattr(fd):raise Error('extended attributes/ACLs unsupported: '+path)
        records.append({'scope':scope['name'],'path':path,'kind':'dir',**metadata(before)})
        for name in sorted(os.listdir(fd)):
            if not path and name in scope.get('excluded_children', ()):
                continue
            rel=(path+'/' if path else '')+name
            if not relative(rel):raise Error('unsupported file name')
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            if st.st_dev != scope['device']:
                raise Error('unexpected filesystem inside scope: '+rel)
            row={'scope':scope['name'],'path':rel,**metadata(st)}
            if stat.S_ISDIR(st.st_mode):
                child=os.open(name,DIRECTORY,dir_fd=fd)
                try:
                    if stable(os.fstat(child))!=stable(st):raise Error('directory changed while opening')
                    walk(child,scope,rel)
                finally:os.close(child)
            elif stat.S_ISREG(st.st_mode):
                child=os.open(name,FILE,dir_fd=fd)
                try:
                    if stable(os.fstat(child))!=stable(st):raise Error('file changed while opening')
                    if st.st_nlink!=1:raise Error('hard-linked files unsupported')
                    if os.listxattr(child):raise Error('extended attributes/ACLs unsupported: '+rel)
                    h=hashlib.sha256();size=0
                    while data:=os.read(child,1024*1024):h.update(data);size+=len(data)
                    if size!=st.st_size or stable(st)!=stable(os.fstat(child)):raise Error('file changed while hashing')
                    records.append({**row,'kind':'file','size':size,'sha256':h.hexdigest()})
                finally:os.close(child)
            elif stat.S_ISLNK(st.st_mode):
                target=os.readlink(name,dir_fd=fd)
                # listxattr lacks dir_fd; never follow the leaf, and require the same
                # inode afterwards. Directory scans also check their identities.
                if os.listxattr(Path(root)/scope['physical']/rel,follow_symlinks=False):raise Error('extended attributes on symlink unsupported')
                if st.st_mode&0o7777!=0o777:raise Error('nonstandard symlink mode unsupported')
                if stable(st)!=stable(os.stat(name,dir_fd=fd,follow_symlinks=False)):raise Error('symlink changed while reading')
                records.append({**row,'kind':'symlink','target':target})
            else:raise Error('special filesystem nodes unsupported: '+rel)
        if stable(before)!=stable(os.fstat(fd)):raise Error('directory changed during scan')
    try:
        for scope in bound['scopes']:
            fd=open_dir(rootfd,scope['physical'])
            try:
                if (os.fstat(fd).st_dev,os.fstat(fd).st_ino)!=(scope['device'],scope['inode']):raise Error('scope inode changed')
                walk(fd,scope,'')
            finally:os.close(fd)
    finally:os.close(rootfd)
    return sorted(records,key=lambda n:(n['scope'],n['path']))

def stable_scan(bound):
    first=scan(bound)
    if first!=scan(bound):raise Error('target changed between scans; exclusive maintenance required')
    return first

def new_output(path,bound):
    path=Path(os.path.abspath(path))
    if path.exists() or path.is_symlink():raise Error('output already exists')
    for ancestor in [path,*path.parents]:
        if ancestor.is_symlink():raise Error('output path contains symlink')
    for scope in bound['scopes']:
        base=Path(bound['root_identity']['realpath'])/scope['physical']
        if path==base or path.is_relative_to(base):raise Error('output overlaps protected scope')
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    return path

def write_new(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb',closefd=False) as f:f.write(data);f.flush();os.fsync(fd)
    finally:os.close(fd)

def sync_dir(path):
    fd=os.open(path,DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def backup(root,plan_path,output,catalogue=None,*,active_boot_root=None,include_usr_modules=False):
    plan_raw=Path(plan_path).read_bytes();cat_raw=catalogue_bytes(catalogue);bound=bind(root,plan_raw,cat_raw,active_boot_root=active_boot_root,include_usr_modules=include_usr_modules)
    output=new_output(output,bound);nodes=stable_scan(bound)
    temp=Path(tempfile.mkdtemp(prefix='.gmsl-backup-',dir=output.parent));rootfd=None
    reserved=False
    try:
        rootfd=os.open(bound['root_identity']['realpath'],DIRECTORY)
        (temp/'blobs').mkdir(mode=0o700)
        scopes={s['name']:s for s in bound['scopes']}
        for node in nodes:
            if node['kind']!='file' or (temp/'blobs'/node['sha256']).exists():continue
            pfd,name=parent(rootfd,scopes[node['scope']]['physical']+'/'+node['path'])
            try:data=read_at(pfd,name)
            finally:os.close(pfd)
            if len(data)!=node['size'] or digest(data)!=node['sha256']:raise Error('file changed during backup')
            write_new(temp/'blobs'/node['sha256'],data)
        if nodes!=stable_scan(bound):raise Error('target changed while copying backup')
        write_new(temp/'plan.json',plan_raw);write_new(temp/'catalogue.json',cat_raw)
        write_new(temp/'manifest.json',canonical(sealed({**bound,'kind':'backup','nodes':nodes}))+b'\n')
        sync_dir(temp/'blobs');sync_dir(temp)
        os.mkdir(output,0o700);reserved=True  # fail without replacing an existing output
        os.replace(temp,output);reserved=False;sync_dir(output.parent)
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True)
        if reserved:os.rmdir(output)
        raise
    finally:
        if rootfd is not None:os.close(rootfd)
    return {'status':'backup_created','output':str(output),'nodes':len(nodes),'hardware_verified':False}

def validate_nodes(nodes,scopes):
    if not isinstance(nodes,list):raise Error('invalid node list')
    scope_by_name={s['name']:s for s in scopes};names=scope_by_name.keys();mapping={}
    for node in nodes:
        if not isinstance(node,dict) or node.get('scope') not in names or not relative(node.get('path')):raise Error('unsafe node path/scope')
        if node['path'].split('/', 1)[0] in scope_by_name[node['scope']].get('excluded_children', ()):
            raise Error('backup includes a path outside its protected scope')
        kind=node.get('kind');fields={'scope','path','kind',*META}
        if kind=='file':fields|={'size','sha256'}
        elif kind=='symlink':fields.add('target')
        elif kind!='dir':raise Error('unsupported node kind')
        if set(node)!=fields:raise Error('invalid node fields')
        if (any(type(node[k]) is not int or node[k]<0 for k in META) or node['mode']>0o7777
                or node['uid']>=2**32-1 or node['gid']>=2**32-1 or node['mtime_ns']>=2**63):raise Error('invalid metadata')
        if kind=='file' and (type(node['size']) is not int or node['size']<0 or not re.fullmatch(r'[0-9a-f]{64}',node['sha256'])):raise Error('invalid file digest/size')
        if kind=='symlink' and (not isinstance(node['target'],str) or not node['target'] or '\x00' in node['target'] or node['mode']!=0o777):raise Error('invalid symlink metadata')
        key=(node['scope'],node['path'])
        if key in mapping:raise Error('duplicate node')
        mapping[key]=node
    for name in names:
        if mapping.get((name,''),{}).get('kind')!='dir':raise Error('scope root missing')
    for (scope,path),node in mapping.items():
        if path and mapping.get((scope,path.rpartition('/')[0]),{}).get('kind')!='dir':raise Error('missing or non-directory parent')
    return mapping

def validate_binding(record,bound,relocated_root=False):
    """Keep persistent identities; only an explicit mode relaxes mount location."""
    expected=bound
    if relocated_root:
        old=record.get('root_identity');scopes=record.get('scopes')
        if not isinstance(old,dict) or not isinstance(scopes,list) or len(scopes)!=len(bound['scopes']):raise Error('invalid relocated root binding')
        if not old.get('machine_id_sha256') or old.get('machine_id_sha256')!=bound['root_identity']['machine_id_sha256']:raise Error('relocated root requires matching nonempty machine identity')
        if not isinstance(old.get('realpath'),str) or not old['realpath'].startswith('/') or '\x00' in old['realpath']:raise Error('invalid original root path')
        if type(old.get('device')) is not int or old['device']<0:raise Error('invalid original root device')
        expected={**bound,'root_identity':{**bound['root_identity'],'realpath':old['realpath'],'device':old['device']},'scopes':[]}
        for old_scope,new_scope in zip(scopes,bound['scopes']):
            if not isinstance(old_scope,dict) or type(old_scope.get('device')) is not int or old_scope['device']<0:raise Error('invalid original scope device')
            expected['scopes'].append({**new_scope,'device':old_scope['device']})
    if record.get('kind')!='backup' or any(record.get(k)!=v for k,v in expected.items()):raise Error('backup root/plan/scope binding mismatch')

def load_backup(root,backup_dir,catalogue=None,relocated_root=False,*,active_boot_root=None,include_usr_modules=False):
    directory=Path(backup_dir);fd=os.open(directory,DIRECTORY)
    try:
        raw=read_at(fd,'manifest.json');record=unseal(decode(raw));plan=read_at(fd,'plan.json');cat=read_at(fd,'catalogue.json')
        if cat!=catalogue_bytes(catalogue):raise Error('catalogue bytes differ from backup; use the pinned catalogue')
        bound=bind(root,plan,cat,active_boot_root=active_boot_root,include_usr_modules=include_usr_modules)
        validate_binding(record,bound,relocated_root)
        validate_nodes(record['nodes'],bound['scopes'])
        blobfd=os.open('blobs',DIRECTORY,dir_fd=fd)
        try:
            for node in record['nodes']:
                if node['kind']!='file':continue
                data=read_at(blobfd,node['sha256'])
                if len(data)!=node['size'] or digest(data)!=node['sha256']:raise Error('backup blob corrupt')
        finally:os.close(blobfd)
        return record,bound,digest(raw)
    finally:os.close(fd)

def record_after(root,backup_dir,output,catalogue=None,relocated_root=False,*,active_boot_root=None,include_usr_modules=False):
    before,bound,manifest_sha=load_backup(root,backup_dir,catalogue,relocated_root,active_boot_root=active_boot_root,include_usr_modules=include_usr_modules)
    output=new_output(output,bound)
    # Reference the immutable original binding even when captured at a new mount.
    # This also permits explicit re-recording after a diagnosed partial restore.
    body={**{k:before[k] for k in bound},'kind':'after','backup_manifest_sha256':manifest_sha,'nodes':stable_scan(bound)}
    if relocated_root:body['capture_binding']=bound
    record=sealed(body)
    write_new(output,canonical(record)+b'\n');sync_dir(output.parent)
    return {'status':'after_recorded','output':str(output),'hardware_verified':False}

def changes(before,after):
    b={(n['scope'],n['path']):n for n in before};a={(n['scope'],n['path']):n for n in after}
    return b,a,[key for key in sorted(set(b)|set(a)) if b.get(key)!=a.get(key)]

def permissions(fd):
    if os.fstatvfs(fd).f_flag & getattr(os,'ST_RDONLY',1):raise Error('read-only target filesystem')
    if not os.access('.',os.W_OK|os.X_OK,dir_fd=fd,effective_ids=True):raise Error('target directory is not writable')

def preflight(bound,before,after,keys):
    rootfd=os.open(bound['root_identity']['realpath'],DIRECTORY);scopes={s['name']:s for s in bound['scopes']};uid=os.geteuid();groups={os.getegid(),*os.getgroups()}
    try:
        for key in keys:
            scope,path=key;node=before.get(key)
            if uid!=0 and node and (node['uid']!=uid or node['gid'] not in groups):raise Error('restoring stored ownership requires privileges')
            # Check the deepest existing directory; missing/retyped parents will
            # be created by this restore, never traversed through a symlink.
            components=path.split('/')[:-1] if path else []
            fd=open_dir(rootfd,scopes[scope]['physical'])
            try:
                permissions(fd)
                for component in components:
                    try:child=os.open(component,DIRECTORY,dir_fd=fd)
                    except (FileNotFoundError,NotADirectoryError):break
                    os.close(fd);fd=child;permissions(fd)
                st=os.fstat(fd);current=after.get(key)
                if uid!=0 and st.st_mode&stat.S_ISVTX and st.st_uid!=uid and current and current['uid']!=uid:raise Error('sticky-directory deletion requires privileges')
            finally:os.close(fd)
        # All ancestor directory metadata must be restorable after temporary-file
        # creation or deletion changes its mtime, even if it was initially equal.
        dirs=ancestor_dirs(before,keys)
        for key in dirs:
            node=before[key];current=after.get(key)
            if uid!=0 and (node['uid']!=uid or node['gid'] not in groups or current and current['uid']!=uid):raise Error('restoring directory metadata requires privileges')
    finally:os.close(rootfd)

def ancestor_dirs(before,keys):
    result=set()
    for scope,path in keys:
        parts=path.split('/') if path else []
        for i in range(len(parts)+1):
            key=(scope,'/'.join(parts[:i]))
            if before.get(key,{}).get('kind')=='dir':result.add(key)
    return result

def set_fd_metadata(fd,node):
    st=os.fstat(fd)
    if (st.st_uid,st.st_gid)!=(node['uid'],node['gid']):os.fchown(fd,node['uid'],node['gid'])
    os.fchmod(fd,node['mode']);os.utime(fd,ns=(node['mtime_ns'],node['mtime_ns']));os.fsync(fd)

def restore(root,backup_dir,after_path,catalogue=None,apply=False,relocated_root=False,*,active_boot_root=None,include_usr_modules=False):
    original,bound,manifest_sha=load_backup(root,backup_dir,catalogue,relocated_root,active_boot_root=active_boot_root,include_usr_modules=include_usr_modules)
    af=os.open(Path(after_path).parent,DIRECTORY)
    try:after=unseal(decode(read_at(af,Path(after_path).name)))
    finally:os.close(af)
    if after.get('kind')!='after' or after.get('backup_manifest_sha256')!=manifest_sha or any(after.get(k)!=original[k] for k in bound):raise Error('after state binding mismatch')
    validate_nodes(after['nodes'],bound['scopes']);current=stable_scan(bound)
    if current!=sorted(after['nodes'],key=lambda n:(n['scope'],n['path'])):raise Error('target differs from recorded after state; zero writes')
    before,aftermap,keys=changes(original['nodes'],current)
    receipt={'status':'plan_only','applied':False,'differences':[{'scope':s,'path':p} for s,p in keys],'actions_completed':[],'hardware_verified':False}
    if relocated_root:receipt['target_binding']={'relocated_root_mode':True,'original_root':original['root_identity'],'current_root':bound['root_identity'],'original_scopes':original['scopes'],'current_scopes':bound['scopes']}
    if not apply:return receipt
    preflight(bound,before,aftermap,keys)
    if stable_scan(bound)!=current:raise Error('target changed during preflight; zero writes')
    opened=[];handles=None
    try:
        handles=ScopeHandles(bound)
        backupfd=os.open(backup_dir,DIRECTORY);opened.append(backupfd)
        blobfd=os.open('blobs',DIRECTORY,dir_fd=backupfd);opened.append(blobfd)
    except BaseException:
        for fd in reversed(opened):os.close(fd)
        if handles is not None:handles.close()
        raise
    current_action=None
    def open_target(key):return handles.parent(*key)
    def done(action,key):receipt['actions_completed'].append({'action':action,'scope':key[0],'path':key[1]})
    try:
        deletes=[k for k in keys if k in aftermap and (k not in before or aftermap[k]['kind']!=before[k]['kind'] and 'dir' in (aftermap[k]['kind'],before[k]['kind']))]
        for key in sorted(deletes,key=lambda k:(k[1].count('/'),k),reverse=True):
            if not key[1]:raise Error('scope root removal forbidden')
            current_action={'action':'delete','scope':key[0],'path':key[1]};fd,name=open_target(key)
            try:
                if aftermap[key]['kind']=='dir':os.rmdir(name,dir_fd=fd)
                else:os.unlink(name,dir_fd=fd)
                os.fsync(fd)
            finally:os.close(fd)
            done('delete',key)
        for key in sorted(keys,key=lambda k:(k[1].count('/'),k)):
            node=before.get(key)
            if not node or node['kind']!='dir' or aftermap.get(key,{}).get('kind')=='dir':continue
            current_action={'action':'mkdir','scope':key[0],'path':key[1]};fd,name=open_target(key)
            try:os.mkdir(name,0o700,dir_fd=fd);os.fsync(fd)
            finally:os.close(fd)
            done('mkdir',key)
        for key in keys:
            node=before.get(key)
            if not node or node['kind']=='dir':continue
            current_action={'action':'replace','scope':key[0],'path':key[1]};fd,name=open_target(key);temporary='.gmsl-restore-'+uuid.uuid4().hex
            try:
                if node['kind']=='file':
                    data=read_at(blobfd,node['sha256'])
                    if digest(data)!=node['sha256'] or len(data)!=node['size']:raise Error('blob changed during restore')
                    tfd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
                    try:
                        with os.fdopen(tfd,'wb',closefd=False) as file:file.write(data);file.flush();set_fd_metadata(tfd,node)
                    finally:os.close(tfd)
                else:
                    os.symlink(node['target'],temporary,dir_fd=fd)
                    os.chown(temporary,node['uid'],node['gid'],dir_fd=fd,follow_symlinks=False)
                    os.utime(temporary,ns=(node['mtime_ns'],node['mtime_ns']),dir_fd=fd,follow_symlinks=False)
                os.replace(temporary,name,src_dir_fd=fd,dst_dir_fd=fd);os.fsync(fd)
            finally:
                try:os.unlink(temporary,dir_fd=fd)
                except FileNotFoundError:pass
                os.close(fd)
            done('replace',key)
        for key in sorted(ancestor_dirs(before,keys),key=lambda k:(k[1].count('/'),len(k[1])),reverse=True):
            current_action={'action':'metadata','scope':key[0],'path':key[1]}
            fd=handles.directory(*key)
            try:set_fd_metadata(fd,before[key])
            finally:os.close(fd)
            done('metadata',key)
        if stable_scan(bound)!=original['nodes']:raise Error('restored file-state verification failed')
        receipt.update(status='file_state_restored',applied=True)
        return receipt
    except Exception as exc:
        receipt.update(status='partial_restore',applied=True,error=str(exc),failed_action=current_action,may_have_partial_changes=True)
        raise PartialRestore(receipt) from exc
    finally:
        for fd in reversed(opened):os.close(fd)
        handles.close()

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--catalogue',type=Path)
    subs=parser.add_subparsers(dest='command',required=True)
    for name in ('backup','record-after','restore'):
        sub=subs.add_parser(name);sub.add_argument('--root',required=True,type=Path)
        sub.add_argument('--active-boot-root',help='absolute path within --root to an already mounted partition; protect its boot directory; no mounting is performed')
        sub.add_argument('--include-usr-modules',action='store_true',help='also protect the selected kernel under /usr/lib/modules when distinct from /lib/modules')
        if name=='backup':sub.add_argument('--plan',required=True,type=Path)
        else:
            sub.add_argument('--backup',required=True,type=Path)
            sub.add_argument('--relocated-root',action='store_true',help='permit changed mount path/device number; require same root/scope inodes and nonempty machine identity')
        if name=='restore':sub.add_argument('--after',required=True,type=Path);sub.add_argument('--apply',action='store_true')
        else:sub.add_argument('--output',required=True,type=Path)
    args=parser.parse_args(argv)
    try:
        options={'active_boot_root':args.active_boot_root,'include_usr_modules':args.include_usr_modules}
        if args.command=='backup':result=backup(args.root,args.plan,args.output,args.catalogue,**options)
        elif args.command=='record-after':result=record_after(args.root,args.backup,args.output,args.catalogue,args.relocated_root,**options)
        else:result=restore(args.root,args.backup,args.after,args.catalogue,args.apply,args.relocated_root,**options)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except PartialRestore as exc:print(json.dumps(exc.receipt,ensure_ascii=False),file=sys.stderr);return 3
    except (OSError,ValueError,KeyError,TypeError) as exc:print(json.dumps({'status':'error','error':str(exc)},ensure_ascii=False),file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
