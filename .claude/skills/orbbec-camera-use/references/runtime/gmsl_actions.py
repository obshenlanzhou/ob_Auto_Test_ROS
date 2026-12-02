#!/usr/bin/env python3
"""Compile the small, pinned installer language into explicit actions.

This is not a shell interpreter. Unknown syntax, paths, substitutions, command
options and unregistered repairs are rejected. Compilation never runs a shell.
The original script hash and each source line remain attached to the plan.
"""
import re
import shlex
from pathlib import Path, PurePosixPath

import gmsl


class Error(ValueError):
    pass


GUARD = '''EXPECTED_KERNEL_PATTERN="{kernel}"
EXPECTED_JETPACK="JetPack {jetpack}"
KVER=$(uname -r)

check_kernel_version()
{{
    case "$KVER" in
        {kernel})
            ;;
        *)
            echo "ERROR: unsupported Linux kernel version: $KVER" >&2
            echo "This driver package is built for ${{EXPECTED_JETPACK}} / Linux ${{EXPECTED_KERNEL_PATTERN}}." >&2
            echo "Refusing to install to avoid mixing kernel modules across JetPack versions." >&2
            exit 1
            ;;
    esac
}}

check_kernel_version'''


def compile_actions(raw, combo, package, repairs=()):
    if gmsl.digest(raw) != combo['script_sha256']:
        raise Error('installer SHA256 mismatch')
    kernel = package['expected_kernel']
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,127}', kernel) or '..' in kernel:
        raise Error('unsafe kernel name')
    lines = raw.decode('utf-8').splitlines()
    applied = []
    for repair in repairs:
        if repair['combination_id'] != combo['id']:
            continue
        n = repair['line']
        if (repair['script_sha256'] != combo['script_sha256'] or type(n) is not int
                or not 1 <= n <= len(lines) or lines[n-1] != repair['original']):
            raise Error('repair no longer matches its exact source')
        # Only the reviewed missing-separator correction is permitted.
        if repair['replacement'] != repair['original'].replace('ko];then', 'ko ];then') or 'ko];then' not in repair['original']:
            raise Error('unsupported installer repair')
        lines[n-1] = repair['replacement']
        applied.append(repair)
    skip = set()
    if package['id'] in ('jetpack-6.0', 'jetpack-7.2'):
        guard = GUARD.format(kernel=kernel, jetpack=package['id'].removeprefix('jetpack-')).splitlines()
        found = [i for i in range(len(lines)) if lines[i:i+len(guard)] == guard]
        if len(found) != 1:
            raise Error('expected kernel guard changed')
        skip.update(range(found[0], found[0]+len(guard)))
    variables = {'KVER': kernel} if skip else {}
    roots = ['/boot/', f'/lib/modules/{kernel}/', f'/usr/lib/modules/{kernel}/']
    members = {PurePosixPath(x['path']).name: x for x in package['members']}
    if len(members) != len(package['members']):
        raise Error('ambiguous archive basenames')

    def expand(value):
        value = value.replace('$(uname -r)', kernel)
        def replace(match):
            name = match[1] or match[2]
            if name not in variables:
                raise Error('unknown variable: ' + name)
            return variables[name]
        value = re.sub(r'\$\{(\w+)\}|\$(\w+)', replace, value)
        if '$' in value or '`' in value:
            raise Error('unrecognized shell substitution')
        return value

    def target(value):
        if (not re.fullmatch(r'/[A-Za-z0-9_./+-]+', value)
                or any(x in ('.', '..') for x in value.split('/'))
                or not any(value.startswith(prefix) for prefix in roots)):
            raise Error('target outside fixed boot/module scope: ' + value)
        # Several pinned scripts append /file to a variable ending in /.
        # Interior repeated separators have the same filesystem meaning.
        return re.sub(r'/+', '/', value)

    actions = []
    stack = [actions]
    phase = 'files'
    for index, line in enumerate(lines):
        if index in skip:
            continue
        text = line.strip()
        if not text or text.startswith('#'):
            continue
        if text.startswith('echo '):
            # Echoes in these pinned installers are messages only, not redirects.
            if any(x in text for x in ('$', '`', '>', '<', ';', '|', '&')):
                raise Error('unsupported echo expression')
            continue
        if text == 'fi':
            if len(stack) == 1:
                raise Error('unbalanced fi')
            stack.pop()
            continue
        conditional = re.fullmatch(r'if\s+\[\s+(!\s+)?(-e|-f)\s+(.+?)\s+\];\s*then', text)
        if conditional:
            if phase != 'files':
                raise Error('condition after external command')
            args = shlex.split(expand(conditional[3]))
            if len(args) != 1:
                raise Error('condition must have exactly one path')
            node = {'op': 'if', 'line': index+1, 'test': conditional[2],
                    'negate': bool(conditional[1]), 'path': target(args[0]), 'actions': []}
            stack[-1].append(node); stack.append(node['actions'])
            continue
        assignment = re.fullmatch(r'([A-Za-z_]\w*)=(.*)', text)
        if assignment:
            if phase != 'files' or len(stack) != 1:
                raise Error('assignment in unsupported position')
            values = shlex.split(expand(assignment[2]))
            if len(values) != 1:
                raise Error('assignment must be one path')
            variables[assignment[1]] = target(values[0])
            continue
        argv = shlex.split(expand(text))
        if not argv or argv[0] != 'sudo':
            raise Error(f'unsupported installer syntax at line {index+1}')
        argv = argv[1:]
        if not argv:
            raise Error('empty privileged command')
        base = {'line': index+1, 'source_line': raw.decode().splitlines()[index]}
        if argv[0] == 'cp' and len(argv) == 3 and phase == 'files':
            src, dest = argv[1:]
            if src.startswith('/'):
                source = {'kind': 'target', 'path': target(src)}
            elif src in members:
                source = {'kind': 'archive', **members[src]}
            else:
                raise Error('copy source not in fixed archive')
            stack[-1].append({**base, 'op': 'copy', 'source': source, 'destination': target(dest)})
        elif argv[0] == 'rm' and len(argv) == 2 and phase == 'files':
            stack[-1].append({**base, 'op': 'remove', 'path': target(argv[1])})
        elif (argv[:2] == ['/opt/nvidia/jetson-io/config-by-hardware.py', '-n']
              and len(argv) == 3 and re.fullmatch(r'[12]=Jetson Orbbec Camera G(?:335Lg|300)', argv[2])
              and phase == 'files' and len(stack) == 1):
            actions.append({**base, 'op': 'jetson_io', 'argv': argv}); phase = 'helper'
        elif argv == ['depmod'] and phase == 'helper' and len(stack) == 1:
            actions.append({**base, 'op': 'depmod', 'kernel': kernel}); phase = 'done'
        else:
            raise Error(f'unsupported command at line {index+1}: {argv}')
    if len(stack) != 1 or phase != 'done':
        raise Error('incomplete installer action sequence')
    return {'schema_version': 1, 'combination_id': combo['id'], 'package_id': package['id'],
            'script_sha256': combo['script_sha256'], 'archive_sha256': package['sha256'],
            'kernel': kernel, 'repairs': applied, 'actions': actions,
            'execution_performed': False, 'hardware_verified': False}
