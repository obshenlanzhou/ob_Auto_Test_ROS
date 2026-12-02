#!/usr/bin/env python3
"""Read-only LeRobot camera API identity check. Never imports a camera or SDK."""
import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(backend, package_root, installed_version):
    root = Path(package_root).resolve()
    results = []
    for row in backend['checks']:
        rel = Path(row['distribution_path'])
        if not rel.parts or rel.parts[0] != 'lerobot' or '..' in rel.parts:
            raise ValueError('invalid framework reference path')
        path = (root / Path(*rel.parts[1:])).resolve()
        if not path.is_relative_to(root):
            raise ValueError('framework path escapes package root')
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        results.append({'path': str(rel), 'expected_sha256': row['sha256'],
                        'actual_sha256': actual, 'matched': actual == row['sha256']})
    matched = installed_version == backend['framework_version'] and all(r['matched'] for r in results)
    return {'backend': backend['id'], 'status': 'matched_camera_api' if matched else 'mismatch',
            'installed_version': installed_version, 'expected_version': backend['framework_version'],
            'reference_commit': backend['commit'], 'version_kind': backend['version_kind'],
            'files': results, 'scope': 'selected Camera/config/factory/backend sources only',
            'plugin_checked': False, 'dependencies_checked': False,
            'sdk_imported': False, 'hardware_tested': False}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalogue', type=Path, default=ROOT / 'manifests/lerobot-backends.json')
    sub = ap.add_subparsers(dest='command', required=True)
    sub.add_parser('list')
    p = sub.add_parser('inspect')
    p.add_argument('--backend', required=True)
    p.add_argument('--package-root', type=Path, help='explicit lerobot package directory for an offline snapshot')
    p.add_argument('--version', help='required with --package-root; otherwise read installed distribution metadata')
    args = ap.parse_args(argv)
    try:
        data = json.loads(args.catalogue.read_text())
        if args.command == 'list':
            print(json.dumps({'backends': [{k: b[k] for k in ('id', 'repository', 'commit', 'framework_version', 'version_kind', 'implementation', 'depth_protocol', 'depth_output')} for b in data['backends']], 'hardware_tested': False}, indent=2))
            return 0
        backend = next((b for b in data['backends'] if b['id'] == args.backend), None)
        if backend is None:
            raise ValueError('unknown backend ID')
        if (args.package_root is None) != (args.version is None):
            raise ValueError('--package-root and --version must be supplied together')
        if args.package_root is None:
            # Query top-level spec only: does not execute lerobot.__init__ or import SDKs.
            version = importlib.metadata.version('lerobot')
            spec = importlib.util.find_spec('lerobot')
            if spec is None or not spec.submodule_search_locations:
                raise ValueError('installed lerobot package location unavailable')
            root = Path(next(iter(spec.submodule_search_locations)))
        else:
            root, version = args.package_root, args.version
        result = check(backend, root, version)
        print(json.dumps(result, indent=2))
        return 0 if result['status'] == 'matched_camera_api' else 1
    except (OSError, ValueError, importlib.metadata.PackageNotFoundError) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
