#!/usr/bin/env python3
"""Run a pinned Jetson-IO helper using an existing active-partition mount.

Invoked by gmsl_deploy.py, never mounts or unmounts a filesystem. The hooks remain
installed until process exit, including delayed Board destructors. No helper is
imported for --help; offline tests use only synthetic board objects.
"""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmsl_boot as boot
import gmsl_transaction as tx


SCRIPT = '/opt/nvidia/jetson-io/config-by-hardware.py'
BOARD = 'opt/nvidia/jetson-io/Jetson/board.py'


class ExistingMount:
    def __init__(self, layout, observe):
        if layout.get('mode') != 'separate_active_mounted':
            raise boot.Error('adapter requires a verified, already mounted active partition')
        self.layout = layout
        self.observe = observe
        self.fd = None
        self.events = []
        self.check()
        self.fd = os.open(layout['active_root'], tx.DIRECTORY)
        try:
            self.check_fd()
            # A separate tool subprocess can resolve this parent's held FD even
            # when its own exec closes inherited FDs. No target path is rebound.
            self.reference = f'/proc/{os.getpid()}/fd/{self.fd}'
        except BaseException:
            self.close()
            raise

    def check_fd(self):
        expected = self.layout['directory_identity']
        actual = os.fstat(self.fd)
        if (actual.st_dev, actual.st_ino) != (expected['device'], expected['inode']):
            raise boot.Error('opened active partition directory differs from the plan')

    def check(self):
        if self.observe() != self.layout:
            raise boot.Error('active boot binding changed')
        observed = boot.directory_identity(self.layout['active_root'], self.layout['active_mount'])
        if observed != self.layout['directory_identity']:
            raise boot.Error('visible active partition directory changed')
        if self.fd is not None:
            self.check_fd()

    def install(self, board):
        if not all(callable(getattr(board, name, None)) for name in (
                '_board_partition_is_root_mountpoint', '_board_partition_mount', '_board_partition_umount')):
            raise boot.Error('helper partition interface differs from the reviewed source')
        label = self.layout['partlabel']
        reference = self.reference
        events = self.events

        def validate(requested):
            if self.fd is None:
                raise boot.Error('active partition binding lease is closed')
            if requested != label:
                raise boot.Error('helper requested a different active partition label')
            self.check()

        def is_root(requested):
            validate(requested)
            events.append('separate_active_root_confirmed')
            return False

        def use_existing(requested):
            validate(requested)
            events.append('existing_mount_bound')
            return reference

        def keep_existing(path):
            # Do not invoke any original unmount function, including after this
            # lease closes or during interpreter shutdown.
            if path != reference:
                raise boot.Error('helper attempted to release an unexpected mount')
            events.append('existing_mount_retained')

        board._board_partition_is_root_mountpoint = is_root
        board._board_partition_mount = use_existing
        board._board_partition_umount = keep_existing

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def verify_helper_files(files, root=Path('/')):
    if (not isinstance(files, dict) or SCRIPT[1:] not in files or BOARD not in files):
        raise boot.Error('complete pinned helper identities are required')
    rootfd = os.open(root, tx.DIRECTORY)
    try:
        for rel, expected in files.items():
            if not tx.relative(rel) or not rel.startswith('opt/nvidia/jetson-io/'):
                raise boot.Error('invalid pinned helper path')
            folder, name = tx.parent(rootfd, rel)
            try:
                if hashlib.sha256(tx.read_at(folder, name)).hexdigest() != expected:
                    raise boot.Error('helper source changed: ' + rel)
            finally:
                os.close(folder)
    finally:
        os.close(rootfd)


def query(name, *args):
    executable = shutil.which(name, path='/usr/sbin:/usr/bin:/sbin:/bin')
    if not executable:
        raise boot.Error('missing target command: ' + name)
    return subprocess.run([executable, *args], check=True, capture_output=True,
                          text=True, timeout=30).stdout.strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binding', type=Path, required=True)
    parser.add_argument('helper_argv', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    helper_argv = args.helper_argv[1:] if args.helper_argv[:1] == ['--'] else args.helper_argv
    lease = None
    try:
        if not helper_argv or helper_argv[0] != SCRIPT:
            raise boot.Error('only the reviewed config-by-hardware entry is supported')
        binding = tx.decode(args.binding.read_bytes())
        layout = binding['layout']
        lease = ExistingMount(layout, lambda: boot.collect(query, layout['active_root']))
        verify_helper_files(binding['helper_files'])
        # Ignore preexisting vendor bytecode as well as disabling new writes.
        prefix = args.binding.parent / 'unused-adapter-pycache'
        if prefix.exists() or prefix.is_symlink():
            raise boot.Error('adapter bytecode cache location must be unused')
        sys.dont_write_bytecode = True
        sys.pycache_prefix = str(prefix)
        sys.path.insert(0, str(Path(SCRIPT).parent))
        board = importlib.import_module('Jetson.board')
        if Path(board.__file__).resolve() != Path('/' + BOARD):
            raise boot.Error('unexpected Jetson.board module location')
        lease.install(board)
        sys.argv = helper_argv
        runpy.run_path(SCRIPT, run_name='__main__')
        lease.check()
        if 'existing_mount_bound' not in lease.events:
            raise boot.Error('helper did not use the bound active partition')
        print(json.dumps({'adapter': 'existing_active_partition', 'events': lease.events,
                          'mounts_created': False, 'mounts_removed': False}))
        return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(json.dumps({'adapter': 'failed', 'error': str(exc)}), file=sys.stderr)
        return 2
    finally:
        if lease is not None:
            lease.close()


if __name__ == '__main__':
    raise SystemExit(main())
