#!/usr/bin/env python3
"""Install a pinned GMSL package with file backup, readback and failure receipts.

Default is inspection only. --apply requires root on the target Jetson, an
exclusive maintenance window, a matching plan and a supported boot layout.
No reboot, module loading or camera SDK call is performed. Offline tests inject
a filesystem-only system adapter; the CLI always uses the real target adapter.
"""
import argparse
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmsl
import gmsl_actions
import gmsl_transaction as tx
import gmsl_boot

ROOT = Path(__file__).resolve().parents[1]
EXTLINUX = '/boot/extlinux/extlinux.conf'
DEPMOD_FILES = {'modules.alias', 'modules.alias.bin', 'modules.builtin.alias.bin',
                'modules.builtin.bin', 'modules.dep', 'modules.dep.bin', 'modules.devname',
                'modules.softdep', 'modules.symbols', 'modules.symbols.bin', 'modules.weakdep'}


class Error(ValueError):
    pass


def save(path, value):
    path = Path(path); temp = path.with_name(path.name + '.' + uuid.uuid4().hex)
    tx.write_new(temp, tx.canonical(value) + b'\n')
    os.replace(temp, path); tx.sync_dir(path.parent)


def extlinux(text, require_initrd=True):
    entries, default, current = {}, None, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        fields = line.split(None, 1)
        key, value = fields[0].upper(), fields[1].strip() if len(fields) == 2 else ''
        if key == 'DEFAULT':
            if default is not None or not value:
                raise Error('ambiguous extlinux DEFAULT')
            default = value
        elif key == 'LABEL':
            if not value or value in entries:
                raise Error('duplicate or empty extlinux LABEL')
            current = {}; entries[value] = current
        elif current is not None and key in ('LINUX', 'INITRD', 'APPEND', 'FDT', 'OVERLAYS'):
            if key in current:
                raise Error('duplicate extlinux entry field')
            current[key] = value
    required = ('LINUX', 'INITRD', 'APPEND') if require_initrd else ('LINUX', 'APPEND')
    if default not in entries or not all(k in entries[default] for k in required):
        raise Error('default extlinux entry must explicitly specify ' + ', '.join(required))
    return {'default': default, 'entries': entries}


class Tree:
    def __init__(self, bound):
        self.bound = bound
        self.handles = tx.ScopeHandles(bound)
        self.fd = self.handles.fd
        self.scopes = {s['name']: s for s in bound['scopes']}

    def close(self):
        self.handles.close()

    def key(self, logical):
        logical = logical.rstrip('/')
        if not logical.startswith('/') or not tx.relative(logical[1:]):
            raise Error('unsafe target path')
        folder, name = logical.rsplit('/', 1)
        physical = tx.resolve_base(self.fd, folder)['physical'] + '/' + name
        for scope in self.scopes.values():
            if physical.startswith(scope['physical'] + '/'):
                relative = physical[len(scope['physical'])+1:]
                self.handles.check_path(scope['name'], relative)
                return scope['name'], relative
            if physical == scope['physical']:
                return scope['name'], ''
        raise Error('target path is outside backup scopes: ' + logical)

    def parent(self, key):
        scope, rel = key
        if not rel:
            raise Error('cannot replace a scope root')
        return self.handles.parent(scope, rel)

    def data(self, key):
        fd, name = self.parent(key)
        try:
            return tx.read_at(fd, name)
        finally:
            os.close(fd)

    def replace(self, key, data, mode, uid, gid):
        fd, name = self.parent(key); temp = '.gmsl-install-' + uuid.uuid4().hex
        try:
            tfd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            try:
                with os.fdopen(tfd, 'wb', closefd=False) as file:
                    file.write(data); file.flush()
                if (os.fstat(tfd).st_uid, os.fstat(tfd).st_gid) != (uid, gid):
                    os.fchown(tfd, uid, gid)
                os.fchmod(tfd, mode); os.fsync(tfd)
            finally:
                os.close(tfd)
            os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd); os.fsync(fd)
        finally:
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass
            os.close(fd)

    def remove(self, key):
        fd, name = self.parent(key)
        try:
            os.unlink(name, dir_fd=fd); os.fsync(fd)
        finally:
            os.close(fd)


def creation_mask():
    for line in Path('/proc/self/status').read_text().splitlines():
        if line.startswith('Umask:'):
            return int(line.split()[1], 8)
    raise Error('cannot determine process umask without changing it')


def materialize(tree, nodes, program, mask):
    """Resolve conditions against an independent virtual file-state map."""
    state = {(n['scope'], n['path']): dict(n) for n in nodes}
    selected = []

    def lookup(path, missing_ok=False):
        try:
            key = tree.key(path)
        except FileNotFoundError:
            if missing_ok:
                return None, None
            raise Error('target parent missing: ' + path)
        return key, state.get(key)

    def visit(actions):
        for action in actions:
            kind = action['op']
            if kind == 'if':
                _, node = lookup(action['path'], True)
                if node and node['kind'] != 'file':
                    raise Error('conditional path must be absent or a regular file')
                condition = node is not None
                if condition != action['negate']:
                    visit(action['actions'])
            elif kind == 'copy':
                source = dict(action['source'])
                if source['kind'] == 'target':
                    skey, original = lookup(source['path'])
                    if not original or original['kind'] != 'file':
                        raise Error('backup source missing or not a regular file: ' + source['path'])
                    source.update(key=list(skey), sha256=original['sha256'], bytes=original['size'])
                    source_mode = original['mode']
                else:
                    # gmsl.stage creates ordinary data files with write_bytes.
                    source_mode = 0o666 & ~mask
                dest = action['destination']; key, previous = lookup(dest)
                if previous and previous['kind'] == 'dir':
                    if dest.endswith(('.orig', '.ko', '.dtb', '.dtbo', '/Image')):
                        raise Error('expected file destination is a directory')
                    dest = dest.rstrip('/') + '/' + Path(source['path']).name
                    key, previous = lookup(dest)
                if previous and previous['kind'] != 'file':
                    raise Error('destination is not a regular file')
                if source_mode & 0o7000 or previous and previous['mode'] & 0o7000:
                    raise Error('special file permission bits require a separate deployment policy')
                mode = previous['mode'] if previous else source_mode & ~mask
                uid = previous['uid'] if previous else os.geteuid()
                parent_fd, _ = tree.parent(key)
                try:
                    parent_stat = os.fstat(parent_fd)
                    gid = previous['gid'] if previous else parent_stat.st_gid if parent_stat.st_mode & stat.S_ISGID else os.getegid()
                finally:
                    os.close(parent_fd)
                selected.append({**action, 'source': source, 'destination': dest, 'key': list(key),
                                 'previous_sha256': previous['sha256'] if previous else None,
                                 'mode': mode, 'uid': uid, 'gid': gid})
                state[key] = {'scope': key[0], 'path': key[1], 'kind': 'file',
                              'mode': mode, 'uid': uid, 'gid': gid,
                              'size': source['bytes'], 'sha256': source['sha256']}
            elif kind == 'remove':
                key, previous = lookup(action['path'])
                if not previous or previous['kind'] != 'file':
                    raise Error('removal target must be a regular file')
                selected.append({**action, 'key': list(key), 'previous_sha256': previous['sha256']})
                del state[key]
            else:
                selected.append(action)
    visit(program['actions'])
    return selected


def mirror_boot_payloads(tree, nodes, actions, active_root, mask):
    """Add explicit archive-payload copies for the boot volume actually selected.

    Vendor .orig copies describe the current root and are not duplicated onto
    another volume. Its distinct original files are protected by our backup.
    """
    requested = []
    for index, action in enumerate(actions):
        path = action.get('destination', action.get('path', ''))
        if action['op'] not in ('copy', 'remove') or not path.startswith('/boot/'):
            continue
        if action['op'] == 'remove':
            raise Error('boot-file removal needs an explicit separate-partition policy')
        if action['source']['kind'] != 'archive':
            if not path.endswith('.orig'):
                raise Error('non-archive boot-file copy needs an explicit separate-partition policy')
            continue
        requested.append({'op': 'copy', 'line': action['line'], 'source': action['source'],
                          'destination': active_root + path, 'active_boot_mirror': True,
                          'mirror_of': path, 'origin_action_index': index})
    extra = materialize(tree, nodes, {'actions': requested}, mask)
    by_index = {item['origin_action_index']: item for item in extra}
    output = []
    for index, action in enumerate(actions):
        output.append(action)
        if index in by_index:
            output.append(by_index[index])
    return output


def configuration_paths(prepared):
    active = prepared.get('active_boot_root')
    primary = (active or '') + EXTLINUX
    result = [primary + suffix for suffix in ('', '.jetson-io-backup', '.sig', '.sig.jetson-io-backup')]
    if active:
        result.append(EXTLINUX)
    return result


class LiveSystem:
    kind = 'target_system'
    root = Path('/')
    lock = Path('/run/lock/orbbec-gmsl-deploy.lock')

    def __init__(self, active_boot_root=None, local_candidate=False):
        self.active_boot_root = (gmsl_boot.absolute_path(str(active_boot_root), True)
                                 if active_boot_root is not None else None)
        self.local_candidate = local_candidate

    @staticmethod
    def executable(name):
        path = shutil.which(name, path='/usr/sbin:/usr/bin:/sbin:/bin')
        if not path:
            raise Error('required system command missing: ' + name)
        return path

    def query(self, name, *args):
        return subprocess.run([self.executable(name), *args], check=True, text=True,
                              capture_output=True, timeout=30).stdout.strip()

    def facts(self):
        snapshot = gmsl.collect('/')
        layout = gmsl_boot.collect(self.query, self.active_boot_root)
        snapshot.update(root_is_active_boot=layout['mode'] == 'root_active', boot_layout=layout,
                        active_slot=layout['active_slot'], root_device=layout['root_mount']['device'],
                        expected_partlabel=layout['partlabel'])
        # Resolve dependencies before the first mutation; no invocation here.
        commands = ('depmod', 'fdtoverlay', 'fdtget')
        if not self.local_candidate:
            if layout.get('rootfs_ab_enabled') is False or layout.get('esp_mounts'):
                raise Error('this boot layout requires the local candidate extlinux path')
            snapshot['helper_version'] = self.query('dpkg-query', '-W', '-f=${Version}', 'nvidia-l4t-jetson-io')
            commands += ('python3', 'dtc', 'fdtput')
        for command in commands:
            self.executable(command)
        return snapshot

    def require_apply(self):
        if os.geteuid() != 0:
            raise Error('apply requires root on the selected target; no privilege escalation is attempted')

    @staticmethod
    def live_members(group):
        """Only processes in this child's own session/group; zombies cannot write."""
        members = []
        for entry in Path('/proc').iterdir():
            if not entry.name.isdigit():
                continue
            try:
                fields = (entry/'stat').read_text().rsplit(')', 1)[1].split()
                if int(fields[2]) == group and int(fields[3]) == group and fields[0] != 'Z':
                    members.append(int(entry.name))
            except (FileNotFoundError, ProcessLookupError):
                pass
            except PermissionError:
                # Do not certify a matching but unreadable group as quiescent.
                try:
                    if os.getpgid(int(entry.name)) == group and os.getsid(int(entry.name)) == group:
                        members.append(int(entry.name))
                except ProcessLookupError:
                    pass
        return members

    def stop_group(self, process):
        for signum in (signal.SIGTERM, signal.SIGKILL):
            if not self.live_members(process.pid):
                break
            try:
                os.killpg(process.pid, signum)
            except ProcessLookupError:
                break
            deadline = time.monotonic() + 2
            while self.live_members(process.pid) and time.monotonic() < deadline:
                time.sleep(0.02)
        process.wait(timeout=5)
        return not self.live_members(process.pid)

    def run(self, action, working, logdir, timeout):
        if action['op'] == 'jetson_io':
            if action.get('boot_layout'):
                binding = logdir / 'jetson_io.binding.json'
                save(binding, {'layout': action['boot_layout'], 'helper_files': action['helper_files']})
                argv = [self.executable('python3'), '-s', '-B', str(Path(__file__).with_name('gmsl_jetson_io.py')),
                        '--binding', str(binding), '--', *action['argv']]
            else:
                argv = [self.executable('python3'), '-s', '-B', *action['argv']]
        elif action['op'] == 'depmod':
            argv = [self.executable('depmod'), '-a', action['kernel']]
        else:
            raise Error('unrecognized external action')
        env = {k: os.environ[k] for k in ('HOME', 'USER', 'LOGNAME') if k in os.environ}
        env.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin', LANG='C', LC_ALL='C',
                   PYTHONPYCACHEPREFIX=str(logdir/'unused-pycache'))
        start = time.monotonic(); interrupted = False; timed_out = False; orphaned = False
        with (logdir/(action['op']+'.stdout')).open('xb') as out, (logdir/(action['op']+'.stderr')).open('xb') as err:
            process = subprocess.Popen(argv, cwd=working, env=env, stdin=subprocess.DEVNULL,
                                       stdout=out, stderr=err, start_new_session=True)
            try:
                save(logdir/(action['op']+'.started.json'), {'pid': process.pid, 'argv': argv})
                process.wait(timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                timed_out = isinstance(exc, subprocess.TimeoutExpired); interrupted = not timed_out
            finally:
                orphaned = process.poll() is not None and bool(self.live_members(process.pid))
                quiescent = self.stop_group(process)
        result = {'argv': argv, 'pid': process.pid, 'exit_code': process.returncode,
                'timed_out': timed_out, 'interrupted': interrupted,
                'unexpected_live_descendants': orphaned, 'process_group_quiescent': quiescent,
                'elapsed_s': time.monotonic()-start}
        if action.get('boot_layout'):
            try:
                result['boot_binding_unchanged'] = gmsl_boot.collect(
                    self.query, action['boot_layout']['active_root']) == action['boot_layout']
            except Exception as exc:
                result.update(boot_binding_unchanged=False, boot_binding_error=str(exc))
        return result


def helper_identity(root, version, sources):
    rows = [x for x in sources['sources'] if x.get('repository') == 'nvidia/nvidia-l4t-jetson-io' and x.get('version') == version]
    if not rows or not any(x.get('archive_member') == 'opt/nvidia/jetson-io/config-by-hardware.py' for x in rows):
        raise Error('exact Jetson-IO package version has no pinned source set')
    fd = os.open(root, tx.DIRECTORY)
    try:
        for row in rows:
            rel = row['archive_member']
            if not tx.relative(rel) or not rel.startswith('opt/nvidia/jetson-io/'):
                raise Error('unsafe helper source path')
            parent, name = tx.parent(fd, rel)
            try:
                if gmsl.digest(tx.read_at(parent, name)) != row['sha256']:
                    raise Error('installed helper differs from pinned package: ' + rel)
            finally:
                os.close(parent)
    finally:
        os.close(fd)
    return {'version': version, 'source_files_checked': len(rows),
            'files': {row['archive_member']: row['sha256'] for row in rows}}


def local_program(combo, package, spec, active_root):
    overlay_path = (active_root or '') + spec['overlay']['destination']
    destinations = {**spec['modules'], spec['overlay']['file']: overlay_path}
    actions = [{'op': 'copy', 'line': None, 'destination': destinations[Path(row['path']).name],
                'source': {'kind': 'archive', **row}} for row in package['members']]
    return {'schema_version': 1, 'combination_id': combo['id'], 'package_id': package['id'],
            'kernel': package['expected_kernel'], 'archive_sha256': package['sha256'],
            'actions': actions + [{'op': 'depmod', 'line': None, 'kernel': package['expected_kernel']}]}


def preview_device_tree(system, base, overlays, board):
    with tempfile.TemporaryDirectory(prefix='gmsl-fdt-preview-') as directory:
        root = Path(directory)
        dtb = root / 'base.dtb'
        dtb.write_bytes(base)
        if board not in system.query('fdtget', '-t', 's', str(dtb), '/', 'compatible').split():
            raise Error('base DTB does not declare the confirmed target compatible')
        inputs = []
        for index, data in enumerate(overlays):
            path = root / f'overlay-{index}.dtbo'
            path.write_bytes(data)
            inputs.append(str(path))
        merged = root / 'merged.dtb'
        system.query('fdtoverlay', '-i', str(dtb), '-o', str(merged), *inputs)
        if board not in system.query('fdtget', '-t', 's', str(merged), '/', 'compatible').split():
            raise Error('merged DTB no longer declares the confirmed target compatible')
        return {'base_sha256': gmsl.digest(base), 'merged_sha256': gmsl.digest(merged.read_bytes())}


def local_extlinux(tree, nodes, text, boot, active_root, saved, overlay_data, overlay_path, system, mask):
    spec = saved['local_candidate']['spec']
    prefix = active_root or ''
    old = boot['entries'][boot['default']]
    base = spec.get('base_dtb') or old.get('FDT')
    if not base or not base.startswith('/boot/'):
        raise Error('local candidate needs a target base DTB in the default FDT entry or base_dtb')
    choice = 'OrbbecGMSL-' + saved['combination_id'].split(':', 1)[1][:12]
    original_overlays = re.split(r'[,\s]+', old['OVERLAYS']) if old.get('OVERLAYS') else []
    if any(not path.startswith('/boot/') for path in original_overlays):
        raise Error('existing overlays must use explicit /boot paths')
    overlays = list(dict.fromkeys([*original_overlays, overlay_path]))
    merged = preview_device_tree(
        system, tree.data(tree.key(prefix + base)),
        [overlay_data if path == overlay_path else tree.data(tree.key(prefix + path)) for path in overlays],
        spec['target']['compatible'])
    new = {field: old[field] for field in ('LINUX', 'INITRD', 'APPEND') if field in old}
    new['FDT'] = base
    new['OVERLAYS'] = ','.join(overlays)
    if choice in boot['entries'] and boot['entries'][choice] != new:
        raise Error('existing generated extlinux entry differs from the candidate')
    source_text = re.sub(r'(?im)^[ \t]*DEFAULT[ \t]+[^\r\n]+', 'DEFAULT ' + choice, text, count=1)
    if choice not in boot['entries']:
        source_text = source_text.rstrip() + '\n\nLABEL ' + choice + '\n'
        source_text += '  MENU LABEL Orbbec GMSL local candidate\n'
        source_text += ''.join(f'  {field} {value}\n' for field, value in new.items())
    if extlinux(source_text, require_initrd=False)['default'] != choice:
        raise Error('generated extlinux entry is not the selected default')
    data = source_text.encode()
    source = {'kind': 'generated', 'path': 'extlinux.conf', 'text': source_text,
              'sha256': gmsl.digest(data), 'bytes': len(data)}
    program = {'actions': [{'op': 'copy', 'destination': prefix + EXTLINUX, 'line': None, 'source': source}]}
    return materialize(tree, nodes, program, mask), {'label': choice, 'entry': new, **merged}


def prepare(saved, archive, catalogue, repairs, helper_sources, system):
    checked = gmsl.recheck_plan(saved, catalogue)
    if checked != saved or checked['status'] != 'matched_candidate':
        raise Error('requires an unchanged matched_candidate plan')
    facts = system.facts()
    for field in ('kernel', 'l4t', 'architecture', 'model', 'compatible'):
        if not saved['snapshot'].get(field) or facts.get(field) != saved['snapshot'][field]:
            raise Error('target changed since plan: ' + field)
    active_root = None
    if facts.get('root_is_active_boot') is not True:
        layout = facts.get('boot_layout', {})
        if layout.get('mode') != 'separate_active_mounted':
            raise Error('multi-partition deployment requires --active-boot-root for a verified existing mount; no target writes')
        active_root = gmsl_boot.absolute_path(layout['active_root'], True)
    local = checked.get('local_candidate')
    if not local and facts.get('helper_version', '').split('-')[0] != facts['l4t']:
        raise Error('Jetson-IO package and L4T release differ')
    root = system.root.resolve(strict=True)
    combo, package = gmsl.candidate_inputs(checked, catalogue)
    abi = None
    if 'abi' in checked:
        abi = gmsl.qualify_abi(facts, combo, package, archive, root)
        if abi != checked['abi']:
            raise Error('target module ABI evidence changed since abi-check; rerun qualification')
    archive_data, verification = gmsl.read_verified_archive(archive, package)
    with zipfile.ZipFile(io.BytesIO(archive_data)) as zipped:
        if local:
            program = local_program(combo, package, local['spec'], active_root)
            overlay_data = zipped.read(package['archive_root'] + '/' + local['spec']['overlay']['file'])
        else:
            program = gmsl_actions.compile_actions(zipped.read(combo['script_member']), combo, package, repairs['repairs'])
    transaction_options = {'active_boot_root': active_root} if active_root else {}
    bound = tx.bind(root, tx.canonical(saved), tx.canonical(catalogue), **transaction_options)
    rootfd = os.open(root, tx.DIRECTORY)
    try:
        try:
            usr = tx.resolve_base(rootfd, '/usr/lib/modules/'+program['kernel'])
        except FileNotFoundError:
            usr = None
    finally:
        os.close(rootfd)
    if usr and usr['physical'] != next(s['physical'] for s in bound['scopes'] if s['name'] == 'modules'):
        transaction_options['include_usr_modules'] = True
        bound = tx.bind(root, tx.canonical(saved), tx.canonical(catalogue), **transaction_options)
    nodes = tx.stable_scan(bound); tree = Tree(bound)
    try:
        mask = creation_mask()
        actions = materialize(tree, nodes, program, mask)
        if abi is not None:
            installed = abi['report']['evidence']['installed_candidate_paths']
            module_copies = [a for a in actions if a['op'] == 'copy'
                             and a['source']['kind'] == 'archive'
                             and a['source']['path'].endswith('.ko')]
            names = [Path(a['source']['path']).name for a in module_copies]
            if set(names) != installed.keys() or len(names) != len(installed):
                raise Error('planned module copies differ from the ABI-qualified set')
            for name, action in zip(names, module_copies):
                current = installed[name]
                if Path(action['destination']).name != name or (
                        current is not None and tree.key('/' + current) != tuple(action['key'])):
                    raise Error('planned module destination differs from ABI-qualified path: ' + name)
        overlay = [x for x in actions if x['op'] == 'copy' and x['destination'].endswith('.dtbo')]
        if len(overlay) != 1:
            raise Error('expected exactly one camera overlay destination')
        if active_root and not local:
            actions = mirror_boot_payloads(tree, nodes, actions, active_root, mask)
            if checked['changes_kernel_image'] and not any(
                    x.get('active_boot_mirror') and x['destination'] == active_root + '/boot/Image' for x in actions):
                raise Error('declared kernel replacement has no mirrored active boot Image')
        boot_text = tree.data(tree.key((active_root or '') + EXTLINUX)).decode()
        if local:
            gmsl_boot.default_append(boot_text)
        boot = extlinux(boot_text, require_initrd=not local)
        current = boot['entries'][boot['default']]
        if checked['changes_kernel_image'] and current['LINUX'] != '/boot/Image':
            raise Error('default boot entry would not use the replaced kernel Image')
        existing = current.get('OVERLAYS', '')
        if not local and existing and existing != overlay[0]['destination']:
            raise Error('existing default overlays require an explicit combined configuration')
        # Detect unsafe config/backup leaf types before Jetson-IO can follow them.
        node_map = {(n['scope'], n['path']): n for n in nodes}
        predicted_kinds = {key: node['kind'] for key, node in node_map.items()}
        for action in actions:
            if action['op'] == 'copy':
                predicted_kinds[tuple(action['key'])] = 'file'
            elif action['op'] == 'remove':
                predicted_kinds.pop(tuple(action['key']), None)
        for field in ('LINUX', 'INITRD'):
            if field not in current:
                continue
            value = current[field]
            if not value.startswith('/boot/'):
                raise Error(field + ' requires a reviewed absolute boot path')
            key = tree.key((active_root or '') + value)
            if predicted_kinds.get(key) != 'file':
                raise Error(field + ' must select a regular boot file after planned copies')
        for path in configuration_paths({'active_boot_root': active_root}) if not local else ():
            node = node_map.get(tree.key(path))
            if node and node['kind'] != 'file':
                raise Error('extlinux helper target must be regular or absent')
        helper = None
        boot_review = None
        overlay_target = overlay[0]['destination']
        if local:
            if node_map.get(tree.key((active_root or '') + EXTLINUX + '.sig')):
                raise Error('the selected extlinux configuration requires a separate signing workflow')
            overlay_target = local['spec']['overlay']['destination']
            overlay_hash = overlay[0]['previous_sha256']
            if overlay_hash and overlay_hash != gmsl.digest(overlay_data) and any(
                    overlay_target in re.split(r'[,\s]+', entry.get('OVERLAYS', ''))
                    for entry in boot['entries'].values()):
                raise Error('local candidate would overwrite an overlay referenced by an existing boot entry')
            boot_actions, boot_review = local_extlinux(tree, nodes, boot_text, boot, active_root,
                                                       checked, overlay_data, overlay_target, system, mask)
            actions.extend(boot_actions)
        else:
            helper = helper_identity(root, facts['helper_version'], helper_sources)
        if active_root and helper:
            for action in actions:
                if action['op'] == 'jetson_io':
                    action.update(boot_layout=facts['boot_layout'], helper_files=helper['files'])
        return {'status': 'plan_only', 'system_kind': system.kind, 'facts': facts,
                'bound': bound, 'before_nodes': nodes, 'program': program, 'actions': actions,
                'boot_before': boot, 'overlay': overlay_target, 'helper': helper, 'boot_review': boot_review,
                'transaction_options': transaction_options,
                'active_boot_root': active_root,
                'archive': verification, 'creation_umask': mask, 'hardware_verified': False, 'execution_performed': False}
    finally:
        tree.close()


def verify_installed(tree, prepared):
    expected = {}
    for action in prepared['actions']:
        if action['op'] == 'copy':
            expected[tuple(action['key'])] = {'sha256': action['source']['sha256'],
                                            **{k: action[k] for k in ('mode', 'uid', 'gid')}}
        elif action['op'] == 'remove':
            expected[tuple(action['key'])] = None
    for key, wanted in expected.items():
        try:
            actual = gmsl.digest(tree.data(key))
        except FileNotFoundError:
            actual = None
        if actual != (wanted['sha256'] if wanted else None):
            raise Error('installed payload readback mismatch: ' + str(key))
        if wanted:
            fd, name = tree.parent(key)
            try:
                actual_metadata = tx.metadata(os.stat(name, dir_fd=fd, follow_symlinks=False))
            finally:
                os.close(fd)
            if any(actual_metadata[k] != wanted[k] for k in ('mode', 'uid', 'gid')):
                raise Error('installed file metadata readback mismatch: ' + str(key))
    active_root = prepared.get('active_boot_root')
    boot_bytes = tree.data(tree.key((active_root or '') + EXTLINUX))
    review = prepared.get('boot_review')
    if active_root and not review and tree.data(tree.key(EXTLINUX)) != boot_bytes:
        raise Error('root and active boot configurations differ')
    boot = extlinux(boot_bytes.decode(), require_initrd=not review)
    label = review['label'] if review else 'JetsonIO'
    if boot['default'] != label:
        raise Error('the expected boot entry is not selected')
    new = boot['entries'][label]
    if review:
        if new != review['entry']:
            raise Error('local extlinux boot entry readback mismatch')
    else:
        old = prepared['boot_before']['entries'][prepared['boot_before']['default']]
        if any(new.get(k) != old[k] for k in ('LINUX', 'INITRD', 'APPEND')) or new.get('OVERLAYS') != prepared['overlay']:
            raise Error('extlinux boot fields or overlay readback mismatch')
    for field in ('LINUX', 'INITRD', 'FDT'):
        if field == 'INITRD' and review and field not in new:
            continue
        if not new.get(field, '').startswith('/boot/'):
            raise Error(field + ' is not a declared boot path')
        tree.data(tree.key((active_root or '') + new[field]))
    return {'payload_paths_checked': len(expected), 'boot_fields_checked': True,
            'boot_trees_checked': 2 if active_root and not review else 1,
            'reboot_performed': False, 'hardware_verified': False}


def unexpected_changes(prepared, after_nodes, tree):
    allowed = {tuple(x['key']) for x in prepared['actions'] if 'key' in x}
    if not prepared.get('boot_review'):
        allowed |= {tree.key(path) for path in configuration_paths(prepared)}
    allowed |= {(scope, name) for scope in ('modules', 'usr_modules') if scope in tree.scopes for name in DEPMOD_FILES}
    before, after, keys = tx.changes(prepared['before_nodes'], after_nodes)
    ancestors = {(scope, '/'.join(path.split('/')[:i])) for scope, path in allowed for i in range(len(path.split('/')))}
    unexpected = []
    for key in keys:
        if key in allowed:
            continue
        b, a = before.get(key), after.get(key)
        if key in ancestors and b and a and b['kind'] == a['kind'] == 'dir' and all(b[k] == a[k] for k in ('mode', 'uid', 'gid')):
            continue
        unexpected.append({'scope': key[0], 'path': key[1]})
    return unexpected


def deploy(saved, archive, workspace, catalogue, repairs, sources, system, apply=False, timeout=120,
           candidate=None):
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise Error('timeout must be 1..3600 seconds per external command')
    if saved.get('local_candidate') != candidate:
        raise Error('deployment requires the exact local manifest via --candidate')
    prepared = prepare(saved, archive, catalogue, repairs, sources, system)
    if not apply:
        return prepared
    system.require_apply()
    output = tx.new_output(workspace, prepared['bound'])
    lockpath = system.lock; lockpath.parent.mkdir(parents=True, exist_ok=True)
    lockfd = os.open(lockpath, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        st = os.fstat(lockfd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_nlink != 1:
            raise Error('unsafe deployment lock')
        fcntl.flock(lockfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if prepare(saved, archive, catalogue, repairs, sources, system) != prepared:
            raise Error('target or helper changed while acquiring deployment lock')
        output.mkdir(mode=0o700); (output/'logs').mkdir(mode=0o700)
        receipt = {'status': 'preparing', 'system_kind': system.kind, 'actions_completed': [],
                   'external_commands': [], 'hardware_verified': False, 'execution_performed': False,
                   'mutations_may_have_occurred': False}
        save(output/'receipt.json', receipt)
        try:
            save(output/'plan.json', saved); save(output/'prepared.json', prepared)
            gmsl.stage(saved, archive, output/'payload', catalogue)
            _, package = gmsl.candidate_inputs(saved, catalogue)
            working = output/'payload'/package['archive_root']
            if (working/'jetson-io-overlay.dts').exists():
                raise Error('helper scratch file conflicts with archive payload')
            tx.backup(system.root, output/'plan.json', output/'backup', catalogue, **prepared['transaction_options'])
            receipt['status'] = 'backed_up'; save(output/'receipt.json', receipt)
        except (Exception, KeyboardInterrupt) as exc:
            receipt.update(status='blocked_before_mutation', error=str(exc), workspace=str(output))
            save(output/'receipt.json', receipt)
            return receipt
        try:
            tree = Tree(prepared['bound'])
        except (Exception, KeyboardInterrupt) as exc:
            receipt.update(status='blocked_before_mutation', error=str(exc), workspace=str(output),
                           interrupted=isinstance(exc, KeyboardInterrupt))
            save(output/'receipt.json', receipt)
            return receipt
        interrupted = False
        def begin_action(action):
            receipt.update(status='action_in_progress', mutations_may_have_occurred=True,
                           current_action={'op': action['op'], 'line': action['line']})
            save(output/'receipt.json', receipt)
        try:
            if tx.stable_scan(prepared['bound']) != prepared['before_nodes']:
                raise Error('target changed after backup; no install actions started')
            for action in prepared['actions']:
                kind = action['op']
                if kind in ('copy', 'remove'):
                    key = tuple(action['key'])
                    try:
                        previous = gmsl.digest(tree.data(key))
                    except FileNotFoundError:
                        previous = None
                    if previous != action['previous_sha256']:
                        receipt['concurrent_drift_detected'] = True
                        raise Error('destination drift before action')
                    if kind == 'remove':
                        begin_action(action)
                        tree.remove(key)
                    else:
                        source = action['source']
                        if source['kind'] == 'archive':
                            data = (output/'payload'/source['path']).read_bytes()
                        elif source['kind'] == 'generated':
                            data = source['text'].encode()
                        else:
                            data = tree.data(tuple(source['key']))
                        if len(data) != source['bytes'] or gmsl.digest(data) != source['sha256']:
                            if source['kind'] == 'target':
                                receipt['concurrent_drift_detected'] = True
                            raise Error('copy source changed')
                        begin_action(action)
                        tree.replace(key, data, action['mode'], action['uid'], action['gid'])
                        if gmsl.digest(tree.data(key)) != source['sha256']:
                            raise Error('immediate copy readback mismatch')
                else:
                    if kind == 'jetson_io':
                        helper_identity(system.root, prepared['helper']['version'], sources)
                    begin_action(action)
                    receipt['external_command_state_unknown'] = True
                    result = system.run(action, working, output/'logs', timeout)
                    receipt['external_commands'].append(result)
                    if result.get('boot_binding_unchanged') is False:
                        receipt['concurrent_drift_detected'] = True
                        raise Error('active boot binding changed during helper execution')
                    receipt['external_command_state_unknown'] = not result.get('process_group_quiescent', True)
                    interrupted = result.get('interrupted', False) or not result.get('process_group_quiescent', True)
                    if result['exit_code'] != 0 or result.get('timed_out') or interrupted or result.get('unexpected_live_descendants'):
                        raise Error(kind + ' failed or was interrupted')
                receipt['actions_completed'].append({'op': kind, 'line': action['line']})
                receipt.update(status='action_completed', execution_performed=True, current_action=None)
                save(output/'receipt.json', receipt)
            receipt['readback'] = verify_installed(tree, prepared)
            tx.record_after(system.root, output/'backup', output/'after.json', catalogue, **prepared['transaction_options'])
            after = tx.decode((output/'after.json').read_bytes())
            extras = unexpected_changes(prepared, after['nodes'], tree)
            if extras:
                receipt['unexpected_changes'] = extras
                raise Error('unexpected target changes; automatic restoration withheld')
            receipt.update(status='installed_files_verified_reboot_pending', reboot_required=True)
        except (Exception, KeyboardInterrupt) as exc:
            interrupted = interrupted or isinstance(exc, KeyboardInterrupt) or receipt.get('external_command_state_unknown', False)
            receipt.update(status='failed_recovery_required', error=str(exc), interrupted=interrupted)
            untrusted = bool(receipt.get('unexpected_changes')) or receipt.get('concurrent_drift_detected', False)
            try:
                # Capture an observation, never silently approve unexpected changes.
                afterpath = output/'after-failure.json'
                tx.record_after(system.root, output/'backup', afterpath, catalogue, **prepared['transaction_options'])
                after = tx.decode(afterpath.read_bytes())
                extras = unexpected_changes(prepared, after['nodes'], tree)
                receipt['unexpected_changes'] = extras
                if not receipt['mutations_may_have_occurred']:
                    receipt['status'] = 'blocked_before_mutation'
                elif not extras and not interrupted and not untrusted:
                    receipt['restore'] = tx.restore(system.root, output/'backup', afterpath, catalogue, apply=True, **prepared['transaction_options'])
                    receipt['status'] = 'failed_file_state_restored'
            except Exception as restore_error:
                receipt['recovery_error'] = str(restore_error)
                if isinstance(restore_error, tx.PartialRestore):
                    receipt['restore'] = restore_error.receipt
        finally:
            tree.close(); save(output/'receipt.json', receipt)
        receipt['workspace'] = str(output)
        return receipt
    finally:
        os.close(lockfd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--archive', required=True, type=Path)
    parser.add_argument('--workspace', required=True, type=Path)
    parser.add_argument('--catalogue', type=Path, default=gmsl.CATALOGUE)
    parser.add_argument('--repairs', type=Path, default=ROOT/'manifests/gmsl-script-repairs.json')
    parser.add_argument('--sources', type=Path, default=ROOT/'manifests/sources.json')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--candidate', type=Path, help='reviewed candidate.json used for local qualification')
    parser.add_argument('--active-boot-root', type=Path,
                        help='existing verified active-partition mount; never mounted/unmounted by this tool')
    args = parser.parse_args(argv)
    try:
        read = lambda p: tx.decode(p.read_bytes())
        saved = read(args.plan)
        candidate = read(args.candidate) if args.candidate else None
        result = deploy(saved, args.archive, args.workspace, read(args.catalogue),
                        read(args.repairs), read(args.sources),
                        LiveSystem(args.active_boot_root, local_candidate='local_candidate' in saved),
                        args.apply, args.timeout, candidate)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['status'] in ('plan_only', 'installed_files_verified_reboot_pending') else 1
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(json.dumps({'status': 'blocked', 'error': str(exc), 'hardware_verified': False}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
