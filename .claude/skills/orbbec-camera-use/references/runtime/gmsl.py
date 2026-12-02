#!/usr/bin/env python3
"""GMSL support matching, read-only ABI qualification and dependency staging.

collect reads OS metadata and abi-check reads the target kernel and module tree.
No SDK, hardware I/O, module loading, installation, sudo or reboot occurs.
"""
import argparse
import hashlib
import io
import json
import platform
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / 'manifests/gmsl-support.json'
MODULES = ('g300', 'g2xx', 'obcam', 'obc_max9296', 'obc_max96712', 'obc_cam_sync')
IDENTITY = ('platform', 'adapter', 'overlay_variant', 'driver_variant')
IDENTITY_EVIDENCE = {
    'platform': 'Compare the actual carrier model/revision with the live device-tree model and compatible.',
    'adapter': 'Ask the customer early for the external adapter name, model or a photo of its markings. Check live bindings and public topology in parallel. If the customer cannot identify it, narrow the candidates using live evidence and reversible checks.',
    'deserializer': 'Use the confirmed board revision and its vendor topology; compare chip ID when a matching topology permits it.',
    'overlay_variant': 'Compare actual camera firmware and metadata evidence with the driver documentation. Keep the variant unknown until the relevant facts are confirmed.',
    'driver_variant': 'Check the deployment package and whether this topology uses kernel or userspace SerDes control.',
    'camera_models': 'Check the target units, live enumeration or device information provided by the customer.',
    'identity_confirmed': 'Reconcile the evidence for carrier, adapter, camera firmware, and metadata layout before staging.',
}
ABI_CONFLICT = 'script_kernel_vs_module_vermagic_mismatch'
ABI_COMBINATION = 'jetpack-7.2:agx_orin_fg12'
ABI_TARGET_FIELDS = ('kernel', 'l4t', 'architecture', 'model', 'compatible')

FG12_JP62_TARGET = {
    'platform': 'jetson_agx_orin_devkit', 'adapter': 'fg12_16ch',
    'deserializer': 'MAX96712', 'overlay_variant': 'standard', 'driver_variant': 'full',
    'kernel': '5.15.148-tegra', 'l4t': '36.4.3', 'compatible': 'nvidia,p3737-0000+p3701-0005',
}
FG12_JP62_OVERLAY = 'tegra234-p3737-camera-g300-fg12-overlay.dtbo'
FG12_JP62_OVERLAY_SHA256 = '576399c949acf5eff9bd06dff20ec24f7a042388cad55d378be207c35a9bdc62'
FG12_JP62_MODULE_DIRS = {
    'g300.ko': 'updates/drivers/media/i2c',
    'obc_max96712.ko': 'updates/drivers/media/i2c',
    'obc_max9296.ko': 'updates/drivers/media/i2c',
    'obc_cam_sync.ko': 'updates/drivers/misc',
    'tegra-camera.ko': 'updates/drivers/media/platform/tegra/camera',
    'capture-ivc.ko': 'updates/drivers/platform/tegra/rtcpu',
    'nvhost-nvcsi-t194.ko': 'updates/drivers/video/tegra/host/nvcsi',
    'videodev.ko': 'kernel/drivers/media/v4l2-core',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def collect(root='/'):
    root = Path(root).resolve(strict=True)
    evidence, missing = {}, []

    def read(rel):
        try:
            path = (root / rel).resolve(strict=True)
            if not path.is_relative_to(root):
                raise ValueError('path escapes snapshot root')
            with path.open('rb') as f:
                data = f.read(65537)
            if len(data) > 65536:
                raise ValueError('metadata exceeds 64 KiB')
            evidence[rel] = {'sha256': digest(data), 'bytes': len(data)}
            return data.decode('utf-8').replace('\x00', '\n').strip()
        except (OSError, ValueError) as exc:
            missing.append({'path': rel, 'reason': str(exc).split(':')[0]})
            return None

    os_release = read('etc/os-release')
    release = read('etc/nv_tegra_release')
    kernel = read('proc/sys/kernel/osrelease')
    model = read('proc/device-tree/model')
    compatible = read('proc/device-tree/compatible')
    # Fixtures must never silently acquire the real machine's architecture.
    arch = platform.machine() if root == Path('/') else read('snapshot-machine')
    match = re.search(r'\bR(\d+)\b.*?REVISION:\s*(\d+)\.(\d+)', release or '')
    l4t = '.'.join(match.groups()) if match else None
    versions = {m: read('sys/module/' + m + '/version') for m in MODULES}
    video = []
    base = root / 'sys/class/video4linux'
    if base.exists() and base.resolve().is_relative_to(root):
        for entry in sorted(base.iterdir()):
            if re.fullmatch(r'video\d+', entry.name):
                video.append({'node': entry.name, 'name': read(str(entry.relative_to(root) / 'name'))})
    return {'schema_version': 1, 'kind': 'filesystem_metadata', 'kernel': kernel,
            'l4t': l4t, 'architecture': arch, 'os_release': os_release,
            'model': model, 'compatible': compatible, 'module_versions': versions,
            'video_nodes': video, 'evidence': evidence, 'missing': missing,
            'identity_inferred': False, 'hardware_status': 'not_verified'}


def version(value):
    m = re.match(r'^(\d+)\.(\d+)\.(\d+)', value)
    if not m:
        raise ValueError('unrecognized driver version')
    return tuple(map(int, m.groups()))


def abi_binding(snapshot, combo, package):
    return {'schema_version': 1, 'combination_id': combo['id'],
            'archive_sha256': package['sha256'],
            'target': {field: snapshot.get(field) for field in ABI_TARGET_FIELDS}}


def fg12_jp62_reference_matches(candidate, catalogue):
    spec = candidate['spec']
    if spec['target'] != FG12_JP62_TARGET or spec['camera_models'] != ['Gemini 335Lg']:
        return False
    root = '/lib/modules/' + FG12_JP62_TARGET['kernel']
    expected_paths = {name: f'{root}/{directory}/{name}' for name, directory in FG12_JP62_MODULE_DIRS.items()}
    overlay = FG12_JP62_OVERLAY
    if spec['modules'] != expected_paths or spec['overlay'] != {
        'file': overlay, 'destination': '/boot/' + overlay
    }:
        return False
    public = next((item for item in catalogue['packages'] if item['id'] == 'jetpack-6.2'), None)
    if public is None:
        return False
    expected = {f"candidate/{item['name']}": item['sha256'] for item in public['modules']
                if item['name'] in expected_paths}
    if len(expected) != len(expected_paths):
        return False
    expected[f'candidate/{overlay}'] = FG12_JP62_OVERLAY_SHA256
    return {item['path']: item['sha256'] for item in candidate['members']} == expected


def plan(snapshot, request, catalogue, abi=None, local_candidate=None):
    if not isinstance(snapshot, dict) or not isinstance(request, dict):
        raise ValueError('snapshot and request must be JSON objects')
    base = {'schema_version': 1, 'snapshot': snapshot, 'request': request,
            'catalogue_commit': catalogue['commit'], 'hardware_status': 'not_verified',
            'installation_executed': False}
    missing = [k for k in IDENTITY if not isinstance(request.get(k), str) or not request[k].strip()]
    chip = request.get('deserializer')
    if 'deserializer' in request and (not isinstance(chip, str) or not chip.strip()):
        missing.append('deserializer')
    missing += [k for k in ('kernel', 'l4t', 'architecture')
                if not isinstance(snapshot.get(k), str) or not snapshot[k].strip()]
    if local_candidate is not None:
        missing += [k for k in ('model', 'compatible')
                    if not isinstance(snapshot.get(k), str) or not snapshot[k].strip()]
        if 'deserializer' not in request:
            missing.append('deserializer')
    models = request.get('camera_models')
    discovery = request.get('reference_discovery', False)
    if type(discovery) is not bool:
        raise ValueError('reference_discovery must be a boolean')
    if not discovery and (not isinstance(models, list) or not models
                          or not all(isinstance(m, str) and m for m in models)):
        missing.append('camera_models')
    if request.get('identity_confirmed') is not True:
        missing.append('identity_confirmed')
    if missing:
        return {**base, 'status': 'missing_information', 'missing': missing,
                'identity_evidence_to_check': {
                    key: IDENTITY_EVIDENCE[key] for key in missing if key in IDENTITY_EVIDENCE
                },
                'guide': 'knowledge/tasks/gmsl.md#gmsl-board-identity',
                'next_step': 'Ask early when the adapter name is unknown and continue checking the public source, BSP and live bindings. If the identification is unavailable, eliminate candidates with evidence and test one at a time once the stock-image workflow prerequisites are met.',
                'source_checks_guide': 'knowledge/tasks/gmsl-adaptation.md#gmsl-independent-source-check'}
    if discovery:
        if local_candidate is None:
            return {**base, 'status': 'blocked', 'blockers': ['reference_discovery_requires_local_candidate']}
        base['verification_purpose'] = 'camera_discovery'
    if local_candidate is None:
        packages = {p['id']: p for p in catalogue['packages']}
        combos = [c for c in catalogue['combinations'] if all(c[k] == request[k] for k in IDENTITY)]
        matched = [c for c in combos if packages[c['package_id']]['l4t'] == snapshot['l4t']]
        if not matched:
            return {**base, 'status': 'adaptation_required', 'reason_code': 'missing_public_board_bsp_combination',
                    'reason': 'no pinned public installer for this carrier, adapter, variant and L4T combination',
                    'candidate_ids': [c['id'] for c in combos],
                    'available_l4t_for_board': sorted({packages[c['package_id']]['l4t'] for c in combos}),
                    'next_step': 'qualify a local candidate with modules and an overlay for the actual target',
                    'guide': 'knowledge/tasks/gmsl-adaptation.md',
                    'local_candidate_guide': 'knowledge/tasks/gmsl-deployment.md#local-candidate'}
        if len(matched) != 1:
            return {**base, 'status': 'blocked', 'blockers': ['ambiguous_public_board_bsp_combination'],
                    'candidate_ids': [c['id'] for c in matched]}
        combo = matched[0]
        package = packages[combo['package_id']]
    else:
        import gmsl_local

        combo, package = gmsl_local.selection(local_candidate)
        base['local_candidate'] = local_candidate
    blockers = list(combo['blockers'])
    if chip is not None and chip.strip().upper() != combo['deserializer'].upper():
        blockers.append('deserializer_mismatch')
    for field, expect in (('kernel', package['expected_kernel']), ('architecture', package['architecture'])):
        if snapshot[field] != expect:
            blockers.append(field + '_mismatch')
    if local_candidate is None:
        if not package['script_payload_kernel_consistent']:
            blockers.append(ABI_CONFLICT)
        for model in models:
            minimum = catalogue['camera_minimum_driver'].get(model)
            if minimum is None:
                blockers.append('camera_not_in_support_table:' + model)
            elif version(package['driver_version']) < version(minimum):
                blockers.append('driver_below_camera_minimum:' + model)
        needs_abi = combo['id'] == ABI_COMBINATION and set(blockers) == {ABI_CONFLICT}
    else:
        spec = local_candidate['spec']
        if discovery:
            if 'camera_models' in request or not fg12_jp62_reference_matches(local_candidate, catalogue):
                blockers.append('reference_discovery_requires_exact_fg12_jp62_payload_and_no_camera_assertion')
            models = spec['camera_models']
        if snapshot['l4t'] != spec['target']['l4t']:
            blockers.append('l4t_mismatch')
        if spec['target']['compatible'] not in snapshot['compatible'].replace('\x00', ' ').split():
            blockers.append('device_tree_compatible_mismatch')
        blockers.extend(k + '_mismatch' for k in IDENTITY if request[k] != combo[k])
        blockers.extend('camera_not_in_local_candidate:' + model
                        for model in models if model not in spec['camera_models'])
        needs_abi = not blockers
    status = 'blocked' if blockers else 'matched_candidate'
    if needs_abi:
        status = 'abi_check_required'
    if abi is not None:
        binding = abi_binding(snapshot, combo, package)
        if (not needs_abi or not isinstance(abi, dict) or
                abi.get('binding') != binding or not isinstance(abi.get('report'), dict)):
            raise ValueError('ABI report does not match the candidate combination, archive and target')
        base['abi'] = abi
        if abi['report'].get('status') == 'abi_compatible_candidate':
            status = 'matched_candidate'
            blockers = []
        elif abi['report'].get('status') == 'abi_incompatible':
            status = 'blocked'
            blockers.append('module_abi_check_failed')
        else:
            raise ValueError('unrecognized ABI report status')
    result = {**base, 'status': status,
              'blockers': sorted(set(blockers)), 'combination_id': combo['id'],
              'package_id': package['id'], 'archive_sha256': package['sha256'],
              'script_member': combo['script_member'], 'reference_script': combo['reference_script'],
              'required_members': combo['required_members'], 'installation_verified': False,
              'changes_kernel_image': any(Path(x).name == 'Image' for x in combo['required_members'])}
    if chip is not None:
        result['expected_deserializer'] = combo['deserializer']
    return result


def recheck_plan(saved, catalogue):
    return plan(saved['snapshot'], saved['request'], catalogue, saved.get('abi'), saved.get('local_candidate'))


def candidate_inputs(checked, catalogue):
    if 'local_candidate' in checked:
        import gmsl_local

        return gmsl_local.selection(checked['local_candidate'])
    combo = next(c for c in catalogue['combinations'] if c['id'] == checked['combination_id'])
    package = next(p for p in catalogue['packages'] if p['id'] == checked['package_id'])
    return combo, package


def qualify_abi(snapshot, combo, package, archive, root):
    import gmsl_abi

    binding = abi_binding(snapshot, combo, package)
    if not all(binding['target'].values()):
        raise ValueError('live kernel, L4T, architecture, model and compatible are required for ABI qualification')
    data = read_verified_archive(archive, package)[0]
    with zipfile.ZipFile(io.BytesIO(data)) as zipped:
        members = {Path(name).name: zipped.read(name) for name in combo['required_members']
                   if name.endswith('.ko')}
    return {'binding': binding, 'report': gmsl_abi.check(Path(root), snapshot['kernel'], members)}


def abi_plan(request, archive, catalogue, local_candidate=None):
    snapshot = collect('/')
    checked = plan(snapshot, request, catalogue, local_candidate=local_candidate)
    if checked['status'] != 'abi_check_required':
        if checked['status'] in ('missing_information', 'adaptation_required', 'blocked'):
            return checked
        raise ValueError('abi-check requires a candidate with a pending target ABI check')
    combo, package = candidate_inputs(checked, catalogue)
    abi = qualify_abi(snapshot, combo, package, archive, '/')
    return plan(snapshot, request, catalogue, abi, local_candidate)


def verify_package(archive, package):
    """Verify the complete archive and each member; do not extract during validation."""
    return read_verified_archive(archive, package)[1]


def read_verified_archive(archive, package):
    with Path(archive).open('rb') as source:
        data = source.read(package['bytes'] + 1)
    return data, verify_archive_data(data, package)


def verify_archive_data(data, package):
    if len(data) != package['bytes'] or digest(data) != package['sha256']:
        raise ValueError('archive size or SHA256 mismatch')
    expected = {m['path']: m for m in package['members']}
    if len(expected) != len(package['members']):
        raise ValueError('duplicate catalogue member')
    total_limit = sum(m['bytes'] for m in package['members'])
    seen, total = set(), 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            rel = PurePosixPath(info.filename)
            mode = (info.external_attr >> 16) & 0xffff
            if (rel.is_absolute() or '..' in rel.parts or '\\' in info.filename
                    or ':' in info.filename or stat.S_ISLNK(mode)):
                raise ValueError('unsafe archive member')
            if info.is_dir():
                if not rel.parts or rel.parts[0] != package['archive_root']:
                    raise ValueError('unexpected archive directory')
                continue
            if info.filename in seen or info.filename not in expected:
                raise ValueError('unexpected or duplicate archive member')
            seen.add(info.filename)
            row = expected[info.filename]
            total += info.file_size
            if total > total_limit or info.file_size != row['bytes']:
                raise ValueError('member size mismatch')
            payload = z.read(info)
            if digest(payload) != row['sha256']:
                raise ValueError('member SHA256 mismatch')
            if rel.suffix == '.ko':
                meta = next((m for m in package['modules'] if m['name'] == rel.name), None)
                actual = re.search(rb'(?:\A|\x00)vermagic=([^\x00]+)', payload)
                if meta is None or actual is None or actual[1].decode() != meta['vermagic']:
                    raise ValueError('module metadata mismatch')
    if seen != set(expected):
        raise ValueError('missing archive member')
    return {'status': 'archive_verified', 'sha256': package['sha256'], 'members': len(seen),
            'uncompressed_bytes': total, 'hardware_status': 'not_verified'}


def stage(saved_plan, archive, output, catalogue):
    # Recompute selection; a caller-edited status or script path must not bypass matching.
    checked = recheck_plan(saved_plan, catalogue)
    if checked['status'] != 'matched_candidate' or checked != saved_plan:
        raise ValueError('plan must match current catalogue and be a matched_candidate')
    _, package = candidate_inputs(checked, catalogue)
    data, verified = read_verified_archive(archive, package)
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise ValueError('output already exists')
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix='.gmsl-stage-', dir=output.parent))
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for row in package['members']:
                dest = tmp / row['path']
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(row['path']))
        (tmp / 'plan.json').write_text(json.dumps(checked, ensure_ascii=False, indent=2) + '\n')
        runbook = {
            'status': 'prepared_only', 'execute_from': package['archive_root'],
            'managed_deployment': {'tool': 'gmsl_deploy.py (installed beside gmsl.py)',
                                   'inputs': ['this plan.json', 'the verified original archive', 'a new separate workspace directory'],
                                   'default': 'inspection only', 'apply_flag': '--apply',
                                   'repairs': 'manifests/gmsl-script-repairs.json',
                                   'boot_layout': 'current root is active APP/APP_b, or --active-boot-root explicitly selects a verified existing mount; unmounted active partitions remain blocked'},
            'file_state_tool': 'gmsl_transaction.py (installed beside gmsl.py)',
            'file_state_sequence': ['backup with explicit target root and this plan before deployment',
                                    'compare intended installed payload hashes and capture record-after',
                                    'restore previews changes; --apply requires the recorded after state to still match'],
            'before_install': ['Confirm carrier/adapter and metadata overlay against actual wiring and firmware.',
                               'Review exact installer and target BSP helper effects; back up /boot and the selected kernel module tree before replacing files.',
                               'Check available recovery boot entry/console and preserve its configuration.'],
            'after_install': ['Compare installed module/overlay hashes to selected archive; script exit alone is insufficient.',
                              'Reboot only in an authorized maintenance window, then collect a new system snapshot.',
                              'Check loaded module versions and kernel log, enumerate explicit target cameras, read real frames.',
                              'On failure use the preserved boot/module set; do not repeatedly overwrite the same installation.'],
            'changes_kernel_image': checked['changes_kernel_image'],
            'hardware_status': 'not_verified'}
        if 'local_candidate' in checked:
            runbook['managed_deployment']['inputs'].append('the independently reviewed candidate.json')
        else:
            runbook.update(vendor_install_argv=['bash', '-e', Path(checked['script_member']).name],
                           vendor_command_scope='Source reference only; the managed path verifies every file action.')
        (tmp / 'runbook.json').write_text(json.dumps(runbook, indent=2) + '\n')
        # Destination was absent; no existing deployment or archive is modified.
        tmp.rename(output)
    except Exception:
        shutil.rmtree(tmp)
        raise
    return {'status': 'prepared_only', 'output': str(output), 'verification': verified,
            'hardware_status': 'not_verified', 'installation_executed': False}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--catalogue', type=Path, default=CATALOGUE)
    sub = ap.add_subparsers(dest='command', required=True)
    p = sub.add_parser('collect'); p.add_argument('--root', default='/')
    p = sub.add_parser('plan'); p.add_argument('--snapshot', required=True, type=Path); p.add_argument('--request', required=True, type=Path)
    p.add_argument('--candidate', type=Path)
    p = sub.add_parser('abi-check', help='qualify a local or registered candidate on the running target')
    p.add_argument('--request', required=True, type=Path); p.add_argument('--archive', required=True, type=Path)
    p.add_argument('--candidate', type=Path)
    p = sub.add_parser('local-package', help='package an explicitly mapped local module set and device-tree overlay')
    p.add_argument('--spec', required=True, type=Path); p.add_argument('--directory', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p = sub.add_parser('verify-package'); p.add_argument('--archive', required=True, type=Path); p.add_argument('--package-id', required=True)
    p = sub.add_parser('stage'); p.add_argument('--plan', required=True, type=Path); p.add_argument('--archive', required=True, type=Path); p.add_argument('--output', required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        cat = json.loads(args.catalogue.read_text())
        candidate_path = getattr(args, 'candidate', None)
        candidate = json.loads(candidate_path.read_text()) if candidate_path else None
        if args.command == 'collect':
            result = collect(args.root)
        elif args.command == 'plan':
            result = plan(json.loads(args.snapshot.read_text()), json.loads(args.request.read_text()), cat,
                          local_candidate=candidate)
        elif args.command == 'abi-check':
            result = abi_plan(json.loads(args.request.read_text()), args.archive, cat, candidate)
        elif args.command == 'local-package':
            import gmsl_local

            result = gmsl_local.package(json.loads(args.spec.read_text()), args.directory, args.output)
        elif args.command == 'verify-package':
            package = next((p for p in cat['packages'] if p['id'] == args.package_id), None)
            if package is None:
                raise ValueError('unknown package ID')
            result = verify_package(args.archive, package)
        else:
            result = stage(json.loads(args.plan.read_text()), args.archive, args.output, cat)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get('status') in (
            'blocked', 'abi_check_required', 'unsupported_system', 'adaptation_required', 'missing_information') else 0
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
