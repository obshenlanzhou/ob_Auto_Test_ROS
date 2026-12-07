#!/usr/bin/env python3
"""Read-only inventory on the target Jetson Linux board."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess

import gmsl_boot

MUX_DT = Path('bus@0/i2c@3180000/tca9546@70')
APP_LABELS = {'A': 'APP', 'B': 'APP_b'}


def run(command):
    return subprocess.run(command, capture_output=True, text=True, timeout=10,
                          env={**os.environ, 'LC_ALL': 'C'})


def query(command, runner):
    try:
        result = runner(command)
    except FileNotFoundError as error:
        return 'missing_tool', str(error)
    except PermissionError as error:
        return 'permission_denied', str(error)
    except (OSError, subprocess.TimeoutExpired) as error:
        return 'query_failed', str(error)
    error_text = result.stderr.strip()
    if result.returncode == 0:
        return 'ok', result.stdout.strip()
    lowered = error_text.lower()
    if any(term in lowered for term in ('permission denied', 'operation not permitted', 'must be root')):
        return 'permission_denied', error_text
    if any(term in lowered for term in ('remote i/o error', 'no such device or address')):
        return 'no_response', error_text
    return 'query_failed', error_text or f'exit {result.returncode}'


def os_metadata(root, mounts=()):
    result = {}
    for filename, key in (('nv_tegra_release', 'nv_tegra_release'), ('os-release', 'os_release')):
        try:
            path = (root / 'etc' / filename).resolve(strict=True)
            relative = path.relative_to(root)
            if any(path.is_relative_to(mount) for mount in mounts):
                raise ValueError('file is under another mount')
            # Pin the inode without opening a device, FIFO or other special file.
            descriptor = os.open(root / relative, os.O_PATH | os.O_NOFOLLOW)
            try:
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    raise ValueError('file is not regular')
                with open(f'/proc/self/fd/{descriptor}', encoding='utf-8') as stream:
                    result[key] = {'status': 'available', 'text': stream.read(16384).strip()}
            finally:
                os.close(descriptor)
        except (OSError, ValueError, RuntimeError) as error:
            result[key] = {'status': 'unavailable', 'detail': str(error)}
    return result


def read_slots(alternate_mount=None, runner=run, mountinfo=Path('/proc/self/mountinfo'),
               live_root=Path('/')):
    status, dump = query(['nvbootctrl', '-t', 'rootfs', 'dump-slots-info'], runner)
    output = {'live_kernel': os.uname().release, 'rootfs_boot': {'status': status, 'output': dump},
              'live_root': {'metadata': os_metadata(live_root)},
              'alternate': {'status': 'unavailable'}}
    boot = output['rootfs_boot']
    for field, label in (('current_slot', 'Current'), ('active_boot_target', 'Active')):
        match = re.search(rf'^{label} rootfs slot:\s*([AB01])\s*$', dump, re.MULTILINE)
        boot[field] = {'0': 'A', '1': 'B'}.get(match[1], match[1]) if match else None
    if status == 'ok' and None in (boot['current_slot'], boot['active_boot_target']):
        boot['status'] = 'unrecognized_output'
    try:
        mounts = gmsl_boot.parse_mountinfo(mountinfo.read_text())
        roots = [mount for mount in mounts if mount['target'] == '/']
        if len(roots) != 1:
            raise ValueError('could not identify a unique live root mount')
        root_mount = roots[0]
        output['live_root']['mount'] = root_mount
        block_status, block_output = query(
            ['lsblk', '--json', '--list', '--output', 'MAJ:MIN,PATH,TYPE,PARTLABEL,PARTUUID'],
            runner)
        if block_status != 'ok':
            raise ValueError(f'lsblk {block_status}: {block_output}')
        rows = gmsl_boot.flatten(json.loads(block_output)['blockdevices'])
        root_rows = [row for row in rows if row.get('maj:min') == root_mount['device']]
        if len(root_rows) == 1:
            output['live_root']['partition'] = root_rows[0]
        root_label = root_rows[0].get('partlabel') if len(root_rows) == 1 else None
        current_label = APP_LABELS.get(boot['current_slot'])
        if root_label in APP_LABELS.values() and current_label and root_label != current_label:
            raise ValueError('live root partition label disagrees with current rootfs slot')
        labels = set(APP_LABELS.values()) - {root_label, current_label}
        mounts_by_target = {}
        for mount in mounts:
            mounts_by_target.setdefault(mount['target'], []).append(mount)
        candidates = []
        for row in rows:
            device = row.get('maj:min')
            if row.get('type') != 'part' or row.get('partlabel') not in labels or device == root_mount['device']:
                continue
            for mount in mounts:
                if (mount['device'] == device and mount['filesystem_root'] == '/'
                        and len(mounts_by_target[mount['target']]) == 1):
                    candidates.append((row, mount))
        if alternate_mount is not None:
            alternate_mount = gmsl_boot.absolute_path(alternate_mount)
            candidates = [(row, mount) for row, mount in candidates if mount['target'] == alternate_mount]
        if len(candidates) != 1:
            raise ValueError('alternate APP/APP_b is unmounted, ambiguous, or does not match the explicit mount')
        row, mount = candidates[0]
        root = Path(mount['target'])
        gmsl_boot.directory_identity(root, mount)
        submounts = [Path(item['target']) for item in mounts
                     if Path(item['target']) != root and Path(item['target']).is_relative_to(root)]
        output['alternate'] = {'status': 'mounted', 'mount': mount, 'partition': row,
                               'metadata': os_metadata(root, submounts)}
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        output['alternate']['detail'] = str(error)
    return output


def resolve_link(path):
    if not path.is_symlink():
        return None
    try:
        return path.resolve(strict=True)
    except FileNotFoundError:
        return None


def enabled(node):
    try:
        return (node / 'status').read_bytes().rstrip(b'\0') in (b'okay', b'ok')
    except FileNotFoundError:
        return True


def mux_channels(sys_root, dt_root):
    dt = (dt_root / MUX_DT).resolve(strict=True)
    if not enabled(dt) or not enabled(dt.parent):
        raise ValueError('live FG12 mux or parent controller is disabled')
    if ((dt / 'reg').read_bytes() != b'\x00\x00\x00\x70'
            or b'nxp,pca9546' not in (dt / 'compatible').read_bytes().split(b'\0')):
        raise ValueError('live FG12 mux DT does not match the expected address and compatible')
    devices = sys_root / 'bus/i2c/devices'
    muxes = [path for path in devices.iterdir() if re.fullmatch(r'\d+-0070', path.name)
             and resolve_link(path / 'of_node') == dt]
    if len(muxes) != 1:
        raise ValueError('expected exactly one I2C client matching the live FG12 mux DT')
    mux = muxes[0]
    if resolve_link(mux / 'driver') != (sys_root / 'bus/i2c/drivers/pca954x').resolve():
        raise ValueError('FG12 mux client is not bound to pca954x')
    adapter_paths = [resolve_link(mux / f'channel-{index}') for index in range(4)]
    channels = []
    for index, adapter in enumerate(adapter_paths):
        result = {'channel': index, 'status': 'invalid_topology'}
        channels.append(result)
        if adapter is None or adapter_paths.count(adapter) != 1:
            result['detail'] = 'missing or duplicated mux channel link'
            continue
        match = re.fullmatch(r'i2c-(0|[1-9]\d*)', adapter.name)
        if not match or resolve_link(devices / adapter.name) != adapter:
            result['detail'] = 'mux channel link does not point to a registered I2C adapter'
            continue
        bus = int(match[1])
        result['bus'] = bus
        expected = dt / f'i2c@{index}' / 'max96712@29'
        client = devices / f'{bus}-0029'
        driver = resolve_link(client / 'driver')
        if driver is not None:
            result['driver'] = driver.name
        if (resolve_link(client / 'of_node') != expected or not enabled(expected)
                or not enabled(expected.parent)):
            result['detail'] = 'no enabled MAX96712 client at the expected live DT path'
            continue
        try:
            address = (expected / 'reg').read_bytes()
        except OSError as error:
            result['detail'] = str(error)
            continue
        if address != b'\x00\x00\x00\x29':
            result['detail'] = 'unexpected MAX96712 address in live DT'
        elif driver != (sys_root / 'bus/i2c/drivers/obc_max96712').resolve():
            result['detail'] = 'MAX96712 client is not bound to obc_max96712'
        else:
            result['status'] = 'inventory_only'
    return mux.name, channels


def capture_state(sys_root, dev_root, runner, effective_uid):
    video_class = sys_root / 'class/video4linux'
    nodes = []
    if video_class.is_dir():
        for path in sorted(video_class.iterdir()):
            if not re.fullmatch(r'(video|v4l-subdev)\d+', path.name):
                continue
            name = (path / 'name').read_text().strip().lower()
            if any(marker in name for marker in ('vi-output', 'g300', 'tegra-capture-vi', 'max96712')):
                node = dev_root / path.name
                if not node.is_char_device():
                    return {'status': 'occupancy_unknown', 'detail': f'unavailable device node {node}'}
                nodes.append(str(node))
    if not nodes:
        return {'status': 'idle', 'nodes': nodes}
    if effective_uid != 0:
        return {'status': 'permission_denied', 'nodes': nodes,
                'detail': 'root required to check capture node use across users'}
    try:
        result = runner(['fuser', *nodes])
    except FileNotFoundError:
        return {'status': 'missing_tool', 'nodes': nodes, 'detail': 'fuser not found'}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {'status': 'occupancy_unknown', 'nodes': nodes, 'detail': str(error)}
    if result.returncode == 0:
        return {'status': 'busy', 'nodes': nodes}
    if result.returncode == 1 and not result.stdout.strip() and not result.stderr.strip():
        return {'status': 'idle', 'nodes': nodes}
    return {'status': 'occupancy_unknown', 'nodes': nodes,
            'detail': result.stderr.strip() or f'fuser exit {result.returncode}'}


def identify_fg12(read_id=False, runner=run, sys_root=Path('/sys'),
                  dt_root=Path('/proc/device-tree'), dev_root=Path('/dev'), effective_uid=None):
    result = {'status': 'invalid_topology', 'read_id': read_id, 'expected_id': '0x20',
              'channels': [{'channel': index, 'status': 'invalid_topology'} for index in range(4)]}
    try:
        result['mux'], result['channels'] = mux_channels(sys_root, dt_root)
    except PermissionError as error:
        result.update(status='permission_denied', detail=str(error))
        return result
    except (OSError, RuntimeError, ValueError) as error:
        result['detail'] = str(error)
        return result
    candidates = [row for row in result['channels'] if row['status'] == 'inventory_only']
    if not read_id or not candidates:
        if len(candidates) == 4:
            result['status'] = 'inventory_only'
        return result
    try:
        capture = capture_state(sys_root, dev_root, runner,
                                os.geteuid() if effective_uid is None else effective_uid)
    except (OSError, RuntimeError) as error:
        capture = {'status': 'occupancy_unknown', 'detail': str(error)}
    result['capture'] = capture
    if capture['status'] != 'idle':
        result['status'] = capture['status']
        for row in candidates:
            row['status'] = 'read_skipped'
        return result
    for row in candidates:
        command = ['i2ctransfer', '-f', '-y', str(row['bus']), 'w2@0x29', '0x00', '0x4a', 'r1']
        status, value = query(command, runner)
        row['status'] = status
        if status != 'ok':
            row['detail'] = value
        elif not re.fullmatch(r'0x[0-9a-fA-F]{2}', value):
            row.update(status='invalid_response', detail=value)
        else:
            row.update(status='confirmed' if value.lower() == '0x20' else 'unexpected_id',
                       chip_id=value.lower())
    result['confirmed'] = sum(row['status'] == 'confirmed' for row in candidates)
    result['status'] = 'confirmed' if result['confirmed'] == 4 else 'incomplete'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    slots = commands.add_parser('slots', help='inventory live and already-mounted alternate rootfs')
    slots.add_argument('--alternate-mount', metavar='PATH', help='select an existing alternate mount')
    identify = commands.add_parser('identify-fg12', help='inventory FG12 topology and optional chip IDs')
    identify.add_argument('--read-id', action='store_true', help='read register 0x004a on confirmed idle paths')
    args = parser.parse_args(argv)
    if args.command == 'slots':
        result = read_slots(args.alternate_mount)
        success = result['rootfs_boot']['status'] == 'ok'
        if args.alternate_mount:
            success = success and result['alternate']['status'] == 'mounted'
    else:
        result = identify_fg12(args.read_id)
        success = result['status'] in ('inventory_only', 'confirmed')
    print(json.dumps(result, indent=2))
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
