"""Build and validate bounded candidates from customer-built Jetson payloads."""
import ctypes
import hashlib
import json
import os
import re
import stat
import tempfile
import zipfile
from pathlib import Path

from gmsl_abi import Module, owner


TARGET_FIELDS = {'platform', 'adapter', 'deserializer', 'overlay_variant', 'driver_variant',
                 'kernel', 'l4t', 'compatible'}
SPEC_FIELDS = {'schema_version', 'target', 'camera_models', 'modules', 'overlay'}
TOKEN = r'[A-Za-z0-9][A-Za-z0-9._+-]{0,126}'
MAX_FILE = 64 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
ARCHIVE_ROOT = 'candidate'


def _object(value, keys, label):
    if not isinstance(value, dict) or value.keys() != keys:
        raise ValueError(f'invalid {label} fields')


def _version_one(value):
    if type(value) is not int or value != 1:
        raise ValueError('unsupported schema version')


def _text(value, pattern, label):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError(f'invalid {label}')


def _destination(value, prefix, suffix, label):
    if not isinstance(value, str) or not value.startswith(prefix) or len(value) > 1024:
        raise ValueError(f'invalid {label} destination')
    for component in value[len(prefix):].split('/'):
        _text(component, TOKEN, label + ' destination')
    if not value.endswith(suffix):
        raise ValueError(f'invalid {label} destination')
    return value.rsplit('/', 1)[-1]


def _boot_destination(value, suffix, label):
    _destination(value, '/boot/', suffix, label)
    if value.startswith('/boot/efi/'):
        raise ValueError(f'{label} destination cannot be inside /boot/efi')


def _spec(value):
    if not isinstance(value, dict) or value.keys() - {'base_dtb'} != SPEC_FIELDS:
        raise ValueError('invalid local candidate spec fields')
    _version_one(value['schema_version'])
    target = value['target']
    _object(target, TARGET_FIELDS, 'target')
    for field in TARGET_FIELDS - {'l4t', 'compatible'}:
        _text(target[field], TOKEN, field)
    _text(target['l4t'], r'[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}', 'L4T release')
    _text(target['compatible'], r'[A-Za-z0-9][A-Za-z0-9,._+-]{0,126}', 'compatible token')
    models = value['camera_models']
    if not isinstance(models, list) or not 1 <= len(models) <= 100:
        raise ValueError('camera_models must be a nonempty list of at most 100 names')
    for name in models:
        if (not isinstance(name, str) or not 1 <= len(name) <= 127
                or name != name.strip() or not name.isprintable()):
            raise ValueError('invalid camera model')
    if len(set(models)) != len(models):
        raise ValueError('duplicate camera model')
    modules = value['modules']
    if not isinstance(modules, dict) or not 1 <= len(modules) <= 100:
        raise ValueError('modules must contain 1 to 100 entries')
    for name, destination in modules.items():
        _text(name, TOKEN + r'\.ko', 'module filename')
        prefix = f"/lib/modules/{target['kernel']}/"
        if isinstance(destination, str) and destination.startswith('/usr/'):
            prefix = '/usr' + prefix
        if _destination(destination, prefix, '.ko', 'module') != name:
            raise ValueError('module destination basename mismatch')
    if len({owner(name) for name in modules}) != len(modules):
        raise ValueError('duplicate normalized module name')
    overlay = value['overlay']
    _object(overlay, {'file', 'destination'}, 'overlay')
    _text(overlay['file'], TOKEN + r'\.dtbo', 'overlay filename')
    _boot_destination(overlay['destination'], '.dtbo', 'overlay')
    if 'base_dtb' in value:
        _boot_destination(value['base_dtb'], '.dtb', 'base DTB')
    return {**value, 'target': dict(target), 'camera_models': sorted(models), 'modules': dict(modules),
            'overlay': dict(overlay)}


def _note(value, limit, label):
    if type(value['bytes']) is not int or not 1 <= value['bytes'] <= limit:
        raise ValueError(f'invalid {label} size')
    _text(value['sha256'], r'[a-f0-9]{64}', label + ' SHA256')


def _vermagic(value):
    _text(value, TOKEN + r' [A-Za-z0-9 ._+()-]{1,240}', 'module vermagic')
    if not value.split(' ', 1)[1].strip():
        raise ValueError('missing vermagic flags')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def selection(candidate: dict) -> tuple[dict, dict]:
    """Validate the candidate manifest and bind its identity to its full contents."""
    _object(candidate, {'schema_version', 'kind', 'spec', 'archive', 'members', 'modules'}, 'candidate')
    _version_one(candidate['schema_version'])
    if candidate['kind'] != 'local_gmsl_candidate':
        raise ValueError('unexpected candidate kind')
    spec = _spec(candidate['spec'])
    if spec != candidate['spec']:
        raise ValueError('candidate spec is not normalized')
    archive = candidate['archive']
    _object(archive, {'bytes', 'sha256'}, 'archive')
    _note(archive, MAX_TOTAL + 1024 * 1024, 'archive')
    members = candidate['members']
    expected = sorted(f'{ARCHIVE_ROOT}/{name}' for name in [*spec['modules'], spec['overlay']['file']])
    if not isinstance(members, list) or len(members) != len(expected):
        raise ValueError('unexpected candidate members')
    for row, path in zip(members, expected):
        _object(row, {'path', 'bytes', 'sha256'}, 'member')
        if row['path'] != path:
            raise ValueError('missing, duplicate or unsorted candidate member')
        _note(row, MAX_FILE, 'member')
    if sum(row['bytes'] for row in members) > MAX_TOTAL:
        raise ValueError('candidate payload exceeds size limit')
    modules = candidate['modules']
    if not isinstance(modules, list) or len(modules) != len(spec['modules']):
        raise ValueError('unexpected candidate modules')
    for row, name in zip(modules, sorted(spec['modules'])):
        _object(row, {'name', 'vermagic'}, 'module')
        if row['name'] != name:
            raise ValueError('missing, duplicate or unsorted candidate module')
        _vermagic(row['vermagic'])
    identity = 'local:' + _hash(_json(candidate))
    combo = {'id': identity, 'package_id': identity, **spec['target'],
             'camera_models': spec['camera_models'], 'required_members': expected, 'blockers': [],
             'script_member': None, 'reference_script': None, 'local_spec': spec}
    package_meta = {'id': identity, 'architecture': 'aarch64', 'l4t': spec['target']['l4t'],
                    'expected_kernel': spec['target']['kernel'], 'archive_root': ARCHIVE_ROOT,
                    **archive, 'members': [dict(row) for row in members],
                    'modules': [dict(row) for row in modules]}
    return combo, package_meta


def _open_directory(path):
    path = Path(path)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor or '.', flags)
    try:
        for part in path.parts[int(bool(path.anchor)):]:
            if part == '..':
                raise ValueError('source directory cannot contain parent traversal')
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except BaseException:
        os.close(fd)
        raise


def _state(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _read_member(directory, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= MAX_FILE:
            raise ValueError(f'invalid input file or size: {name}')
        data = stream.read(before.st_size + 1)
        after = os.fstat(stream.fileno())
    if len(data) != before.st_size or _state(before) != _state(after):
        raise ValueError(f'input changed during read: {name}')
    return data


def _publish(source, destination):
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, 'renameat2', None)
    if rename is None:
        raise OSError('local candidate publication requires Linux renameat2')
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    at_fdcwd = -100
    rename_noreplace = 1
    if rename(at_fdcwd, os.fsencode(source), at_fdcwd, os.fsencode(destination), rename_noreplace):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def package(spec: dict, directory: Path, output: Path) -> dict:
    """Publish a manifest and deterministic archive together at a new output path."""
    spec = _spec(spec)
    output = Path(output)
    members, modules, total = [], [], 0
    names = sorted([*spec['modules'], spec['overlay']['file']])
    source = _open_directory(directory)
    try:
        with tempfile.TemporaryDirectory(prefix='.gmsl-candidate-', dir=output.parent) as staging:
            folder = Path(staging) / 'output'
            folder.mkdir()
            archive = folder / 'candidate.zip'
            with zipfile.ZipFile(archive, 'w') as zipped:
                for name in names:
                    payload = _read_member(source, name)
                    total += len(payload)
                    if total > MAX_TOTAL:
                        raise ValueError('candidate payload exceeds size limit')
                    if name in spec['modules']:
                        try:
                            parsed = Module(payload)
                            vermagic = f'{parsed.release} {parsed.flags}'
                            _vermagic(vermagic)
                        except (ValueError, KeyError) as exc:
                            raise ValueError(f'{name}: {exc}') from exc
                        modules.append({'name': name, 'vermagic': vermagic})
                    elif not payload.startswith(b'\xd0\x0d\xfe\xed'):
                        raise ValueError('overlay is missing FDT magic')
                    member = f'{ARCHIVE_ROOT}/{name}'
                    zipped.writestr(zipfile.ZipInfo(member), payload, compress_type=zipfile.ZIP_DEFLATED)
                    members.append({'path': member, 'bytes': len(payload), 'sha256': _hash(payload)})
            with archive.open('rb') as stream:
                digest = hashlib.sha256()
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            candidate = {'schema_version': 1, 'kind': 'local_gmsl_candidate', 'spec': spec,
                         'archive': {'bytes': archive.stat().st_size, 'sha256': digest.hexdigest()},
                         'members': members, 'modules': modules}
            selection(candidate)
            (folder / 'candidate.json').write_bytes(_json(candidate) + b'\n')
            _publish(folder, output)
            return candidate
    finally:
        os.close(source)
