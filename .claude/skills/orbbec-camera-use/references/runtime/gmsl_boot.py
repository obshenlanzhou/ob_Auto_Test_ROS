#!/usr/bin/env python3
"""Resolve captured boot-partition observations without mounting anything.

The collector is only called by the target deployment adapter. Analysis is pure
and tests supply captured lsblk/mountinfo data; no native Jetson helper is loaded.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess


class Error(ValueError):
    pass


COLUMNS = 'MAJ:MIN,PATH,TYPE,PARTLABEL,PARTUUID,UUID,FSTYPE,MOUNTPOINT,MOUNTPOINTS'


def device_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'(0|[1-9][0-9]*):(0|[1-9][0-9]*)', value):
        raise Error('invalid major:minor device identity')
    return value


def absolute_path(value, safe_for_helper=False):
    if (not isinstance(value, str) or not value.startswith('/') or '\x00' in value
            or any(part in ('.', '..') for part in value.split('/'))):
        raise Error('expected an absolute normalized path')
    value = value.rstrip('/') or '/'
    if str(PurePosixPath(value)) != value or value.startswith('//'):
        raise Error('non-normalized absolute path')
    if safe_for_helper and not re.fullmatch(r'/[A-Za-z0-9_./+-]*', value):
        raise Error('active boot path must not contain shell metacharacters or whitespace')
    return value


def unescape(value):
    return re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), value)


def parse_mountinfo(text):
    if not isinstance(text, str):
        raise Error('mountinfo must be text')
    records = []
    seen = set()
    for line in text.splitlines():
        if not line:
            continue
        halves = line.split(' - ')
        if len(halves) != 2:
            raise Error('malformed mountinfo separator')
        left, right = halves[0].split(), halves[1].split()
        if len(left) < 6 or len(right) < 3:
            raise Error('incomplete mountinfo record')
        try:
            identifier, parent = int(left[0]), int(left[1])
        except ValueError as exc:
            raise Error('invalid mount identifier') from exc
        if identifier <= 0 or parent < 0 or identifier in seen:
            raise Error('invalid or duplicate mount identifier')
        seen.add(identifier)
        records.append({'mount_id': identifier, 'parent_id': parent,
                        'device': device_id(left[2]),
                        'filesystem_root': absolute_path(unescape(left[3])),
                        'target': absolute_path(unescape(left[4])),
                        'options': sorted(left[5].split(',')),
                        'filesystem_type': right[0], 'source': unescape(right[1]),
                        'super_options': sorted(right[2].split(','))})
    return records


def flatten(rows):
    if not isinstance(rows, list):
        raise Error('lsblk blockdevices/children must be lists')
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise Error('lsblk record must be an object')
        result.append(row)
        if row.get('children') is not None:
            result.extend(flatten(row['children']))
    return result


def identifier(value, name):
    if not isinstance(value, str) or not re.fullmatch(
            r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', value):
        raise Error(name + ' is missing or invalid')
    return value.lower()


def writable(record):
    if 'rw' not in record['options'] or 'rw' not in record['super_options']:
        raise Error('boot filesystem must be writable at both mount and superblock levels')


def boot_view(mounts, mount, prefix):
    if mount['filesystem_root'] != '/':
        raise Error('filesystem subtree mounts require a separate boot-layout plan')
    writable(mount)
    boot = prefix.rstrip('/') + '/boot'
    esp_target = boot + '/efi'
    esp_mounts = [item for item in mounts if item['target'] == esp_target]
    esp = None
    if len(esp_mounts) == 1:
        candidate = esp_mounts[0]
        if (candidate['filesystem_type'] == 'vfat' and candidate['filesystem_root'] == '/'
                and candidate['device'] != mount['device']):
            esp = candidate
    for item in mounts:
        if item is esp:
            continue
        if esp is not None and item['target'].startswith(esp_target + '/'):
            raise Error('nested mounts under the EFI system partition require a separate boot-layout plan')
        if item['target'] == boot or item['target'].startswith(boot + '/'):
            relative = item['target'][len(prefix.rstrip('/')):] or '/'
            if item['device'] != mount['device'] or item['filesystem_root'] != relative:
                raise Error('boot tree is shadowed by a different filesystem or subtree')
            writable(item)
    return [esp] if esp is not None else []


def partition_identity(rows, active):
    number = device_id(active.get('maj:min'))
    path = absolute_path(active.get('path'), safe_for_helper=True)
    if not path.startswith('/dev/') or active.get('type') != 'part':
        raise Error('active boot device must be an explicit partition path')
    partuuid = identifier(active.get('partuuid'), 'active PARTUUID')
    uuid = identifier(active.get('uuid'), 'active filesystem UUID')
    if active.get('fstype') != 'ext4':
        raise Error('active boot filesystem requires the reviewed ext4 layout')
    for key, value in (('maj:min', number), ('partuuid', partuuid), ('uuid', uuid)):
        if sum(str(row.get(key, '')).lower() == value for row in rows) != 1:
            raise Error('duplicate active partition identity: ' + key)
    return {'path': path, 'device': number, 'partuuid': partuuid,
            'uuid': uuid, 'filesystem_type': active['fstype']}


def current_root(mounts, root_device):
    roots = [item for item in mounts if item['target'] == '/' and item['device'] == root_device]
    if len(roots) != 1:
        raise Error('root mount does not have one matching filesystem identity')
    return roots[0]


def analyze(slot, root_device, root_block_exists, blocks, mountinfo, active_root=None):
    if slot not in ('0', '1') or type(root_block_exists) is not bool:
        raise Error('invalid rootfs slot or root block-device observation')
    root_device = device_id(root_device)
    label = 'APP' if slot == '0' else 'APP_b'
    rows = flatten(blocks.get('blockdevices') if isinstance(blocks, dict) else None)
    candidates = [row for row in rows if row.get('partlabel') == label]
    if len(candidates) != 1:
        raise Error('active PARTLABEL must identify exactly one block-device record')
    active = partition_identity(rows, candidates[0])
    number = active['device']
    mounts = parse_mountinfo(mountinfo)
    root_mount = current_root(mounts, root_device)
    root_rows = [row for row in rows if row.get('mountpoint') == '/']
    if root_block_exists and (len(root_rows) != 1 or root_rows[0].get('maj:min') != root_device):
        raise Error('helper root mountpoint view differs from the observed root device')
    helper_root = root_block_exists and root_rows[0].get('partlabel') == label
    result = {'schema_version': 1, 'active_slot': slot, 'partlabel': label,
              'rootfs_ab_enabled': True, 'active_partition': active,
              'root_mount': root_mount, 'helper_root_is_active': helper_root,
              'native_helper_mountpoint': '/mnt/' + label, 'writes_performed': False}
    if root_device == number:
        if not helper_root:
            raise Error('helper root mountpoint decision is inconsistent with the active partition')
        if active_root is not None and absolute_path(active_root, True) != '/':
            raise Error('active partition is already the current root')
        return {**result, 'mode': 'root_active', 'active_root': '/', 'active_mount': root_mount,
                'esp_mounts': boot_view(mounts, root_mount, '/')}
    if helper_root:
        raise Error('helper selects root despite a different active partition identity')
    result['esp_mounts'] = boot_view(mounts, root_mount, '/')
    available = [item for item in mounts if item['device'] == number and item['filesystem_root'] == '/']
    if active_root is None:
        return {**result, 'mode': 'separate_active_requires_binding', 'active_root': None,
                'active_mount': None, 'existing_mount_targets': sorted(x['target'] for x in available)}
    active_root = absolute_path(active_root, True)
    selected = [item for item in mounts if item['target'] == active_root]
    if len(selected) != 1 or selected[0] not in available:
        raise Error('explicit active boot root is not the unique whole-partition mount')
    if selected[0]['filesystem_type'] != active['filesystem_type']:
        raise Error('active filesystem type differs between block and mount observations')
    result['esp_mounts'] += boot_view(mounts, selected[0], active_root)
    return {**result, 'mode': 'separate_active_mounted', 'active_root': active_root,
            'active_mount': selected[0], 'mount_ownership': 'preexisting; never unmounted by the adapter'}


def root_spec(text):
    # The kernel recognizes double quotes and does not interpret shell escapes.
    if text.count('"') % 2:
        raise Error('cannot parse root= boot arguments')
    roots = []
    for word in re.findall(r'(?:[^"\s]|"[^"]*")+', text):
        if word.startswith('"') and word.endswith('"'):
            word = word[1:-1]
        if word == '--':
            break
        if word.startswith('root='):
            value = word[5:]
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            roots.append(value)
    if len(roots) != 1 or not roots[0]:
        raise Error('expected one explicit root= boot argument')
    return roots[0]


def default_append(text):
    defaults, entries = [], {}
    label = None
    for raw in text.splitlines():
        fields = raw.strip().split(None, 1)
        if not fields or fields[0].startswith('#'):
            continue
        name = fields[0].upper()
        value = fields[1].strip() if len(fields) == 2 else ''
        if name in ('INCLUDE', 'CONFIG', 'ONTIMEOUT', 'ONERROR') or (name == 'MENU' and value.upper() == 'DEFAULT'):
            raise Error('indirect extlinux configuration requires a separate boot-layout plan')
        if name == 'DEFAULT':
            defaults.append(value)
        elif name == 'LABEL':
            label = value
            if not label or label in entries:
                raise Error('duplicate or empty extlinux LABEL')
            entries[label] = []
        elif name == 'APPEND' and label is not None:
            entries[label].append(value)
    if (len(defaults) != 1 or defaults[0] not in entries
            or len(entries[defaults[0]]) != 1):
        raise Error('expected one extlinux DEFAULT entry with one APPEND')
    return entries[defaults[0]][0]


def block_identity(path):
    block = os.stat(path)
    if not stat.S_ISBLK(block.st_mode):
        raise Error('device path is not a block device')
    return f'{os.major(block.st_rdev)}:{os.minor(block.st_rdev)}'


def root_spec_device(spec, rows, observe_block):
    key, _, value = spec.partition('=')
    if key in ('PARTUUID', 'UUID'):
        column = key.lower()
        expected = identifier(value, key)
        matches = [row for row in rows if str(row.get(column)).lower() == expected]
        if len(matches) != 1:
            raise Error('root= boot argument does not resolve to one ' + key)
        return device_id(matches[0].get('maj:min'))
    if spec.startswith('/dev/'):
        return observe_block(absolute_path(spec, True))
    raise Error('unsupported root= boot argument')


def read_root_extlinux(root_mount):
    flags = os.O_RDONLY | os.O_NOFOLLOW
    with ExitStack() as resources:
        fd = os.open('/', flags | os.O_DIRECTORY)
        resources.callback(os.close, fd)
        for component in ('boot', 'extlinux', 'extlinux.conf'):
            is_file = component == 'extlinux.conf'
            if is_file and not stat.S_ISREG(os.stat(component, dir_fd=fd, follow_symlinks=False).st_mode):
                raise Error('extlinux.conf is not a regular file')
            fd = os.open(component, flags | (os.O_NONBLOCK if is_file else os.O_DIRECTORY), dir_fd=fd)
            resources.callback(os.close, fd)
            info = os.fstat(fd)
            identity_from_fd(fd, root_mount, info)
        if not stat.S_ISREG(info.st_mode):
            raise Error('extlinux.conf is not a regular file')
        source = resources.enter_context(os.fdopen(fd, 'r', encoding='utf-8', closefd=False))
        return source.read()


def rootfs_slot(query):
    try:
        query('nvbootctrl', '-t', 'rootfs', 'is-rootfs-ab-enabled')
    except subprocess.CalledProcessError as exc:
        if exc.returncode not in (1, 2):
            raise Error('unknown rootfs A/B status from nvbootctrl') from exc
        reported = str(exc.returncode - 1)
        selected = query('nvbootctrl', '-t', 'rootfs', 'get-current-slot')
        if reported != selected:
            raise Error('nvbootctrl rootfs slot observations disagree')
        return selected
    return None


def analyze_single(root_device, root_block_exists, blocks, mountinfo, active_root):
    if active_root is None or absolute_path(active_root, True) != '/':
        raise Error('single-rootfs boot requires explicit confirmation of current-root extlinux (--active-boot-root /)')
    if root_block_exists is not True:
        raise Error('single-rootfs extlinux requires a local block-device root')
    rows = flatten(blocks.get('blockdevices') if isinstance(blocks, dict) else None)
    candidates = [row for row in rows if row.get('maj:min') == root_device]
    if len(candidates) != 1:
        raise Error('root device must identify exactly one partition')
    active = partition_identity(rows, candidates[0])
    mounts = parse_mountinfo(mountinfo)
    root_mount = current_root(mounts, root_device)
    if root_mount['filesystem_type'] != active['filesystem_type']:
        raise Error('root filesystem type differs between block and mount observations')
    return {'schema_version': 1, 'active_slot': None, 'partlabel': candidates[0].get('partlabel'),
            'rootfs_ab_enabled': False, 'active_partition': active,
            'root_mount': root_mount, 'helper_root_is_active': False, 'native_helper_mountpoint': None,
            'writes_performed': False, 'mode': 'root_active', 'active_root': '/', 'active_mount': root_mount,
            'esp_mounts': boot_view(mounts, root_mount, '/')}


def verify_single_root(layout, blocks, extlinux, cmdline, observe_block):
    rows = flatten(blocks['blockdevices'])
    for source, args in (('extlinux DEFAULT', default_append(extlinux)), ('running kernel command line', cmdline)):
        if root_spec_device(root_spec(args), rows, observe_block) != layout['root_mount']['device']:
            raise Error(source + ' root= differs from the mounted root device')


def identity_from_fd(fd, mount, info):
    number = f'{os.major(info.st_dev)}:{os.minor(info.st_dev)}'
    records = Path(f'/proc/self/fdinfo/{fd}').read_text().splitlines()
    ids = [line.split(':', 1)[1].strip() for line in records if line.startswith('mnt_id:')]
    if number != mount['device'] or ids != [str(mount['mount_id'])]:
        raise Error('path resolves to a different or hidden mount')
    return {'device': info.st_dev, 'inode': info.st_ino, 'mount_id': mount['mount_id']}


def directory_identity(path, mount):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        return identity_from_fd(fd, mount, os.fstat(fd))
    finally:
        os.close(fd)


def collect(query, active_root=None):
    """Target-only readonly queries; never called by the offline fixture tests."""
    slot = rootfs_slot(query)
    root = os.stat('/')
    root_device = f'{os.major(root.st_dev)}:{os.minor(root.st_dev)}'
    root_block_exists = Path('/dev/block/' + root_device).exists()
    blocks = json.loads(query('lsblk', '--json', '--list', '--output', COLUMNS))
    mountinfo = Path('/proc/self/mountinfo').read_text()
    if slot is None:
        layout = analyze_single(root_device, root_block_exists, blocks, mountinfo, active_root)
        verify_single_root(layout, blocks, read_root_extlinux(layout['root_mount']),
                           Path('/proc/cmdline').read_text(), block_identity)
    else:
        layout = analyze(slot, root_device, root_block_exists, blocks, mountinfo, active_root)
    if block_identity(layout['active_partition']['path']) != layout['active_partition']['device']:
        raise Error('active device node does not match the captured block identity')
    layout['root_directory_identity'] = directory_identity('/', layout['root_mount'])
    if layout['active_root'] is not None:
        layout['directory_identity'] = directory_identity(layout['active_root'], layout['active_mount'])
    return layout
