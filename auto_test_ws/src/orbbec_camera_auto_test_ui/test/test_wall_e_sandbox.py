"""Verify that the native shell launcher enforces WALL-E's workspace boundary."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


def test_local_shell_sandbox_isolates_host_data_processes_and_network(tmp_path):
    config_home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    python = Path(os.getenv("ORBBEC_NANOBOT_PYTHON") or config_home / "orbbec-auto-test/nanobot-venv/bin/python")
    launcher = shutil.which("bwrap", path=os.defpath)
    if not python.is_file() or not launcher:
        pytest.skip("WALL-E runtime and Bubblewrap are required")

    probe = subprocess.run([
        launcher, "--unshare-all", "--unshare-user", "--disable-userns", "--ro-bind", "/usr", "/usr",
        "--ro-bind-try", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64", "/usr/bin/true",
    ], capture_output=True, timeout=10)
    if probe.returncode:
        pytest.skip("Linux user namespaces are not available for this test")

    code = r"""
import asyncio
import os
import shlex
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from nanobot.agent.tools import shell
from nanobot.config.home import set_home_path
from nanobot.security.sandbox_launcher import SandboxLauncherError

sys.path.insert(0, sys.argv[1])
from orbbec_camera_auto_test_ui.wall_e_sandbox import configure_shell_sandbox

home = Path(sys.argv[2]).resolve()
set_home_path(home)
workspace = home / "workspace"
workspace.mkdir()
(home / "private.txt").write_text("private runtime state")
(workspace / "cron").mkdir()
(workspace / "cron" / "jobs.json").write_text("scheduled work")
configure_shell_sandbox()
try:
    shell.build_sandbox_argv("bwrap", "true", str(home), str(home))
except SandboxLauncherError as error:
    assert error.reason == "wall_e_workspace_mismatch"
else:
    raise AssertionError("The shell accepted a different workspace")

check = "; ".join([
    "from pathlib import Path", "import os",
    f"assert os.readlink('/proc/self/ns/net') != {os.readlink('/proc/self/ns/net')!r}",
    f"assert os.readlink('/proc/self/ns/pid') != {os.readlink('/proc/self/ns/pid')!r}",
    "assert not (Path.cwd().parent / 'private.txt').exists()",
    "assert not os.access('cron', os.W_OK)",
    "Path('marker.txt').write_text('inside workspace')",
])
argv = shell.build_sandbox_argv("bwrap", shlex.join(["python3", "-c", check]), str(workspace), str(workspace))
subprocess.run(argv, check=True, timeout=10)
assert (workspace / "marker.txt").read_text() == "inside workspace"

tool = shell.ExecTool(working_dir=str(workspace), sandbox="bwrap", restrict_to_workspace=True)
with patch("orbbec_camera_auto_test_ui.wall_e_sandbox.resolve_sandbox_launcher",
           side_effect=SandboxLauncherError("launcher_missing", launcher="bwrap")):
    result = asyncio.run(tool.execute_to_completion("touch unexpected.txt", str(workspace)))
assert result.is_error and result.error_code == "sandbox_launcher_missing"
assert not (workspace / "unexpected.txt").exists()
"""
    package = Path(__file__).resolve().parents[1]
    subprocess.run([str(python), "-I", "-c", code, str(package), str(tmp_path)], check=True, timeout=25)
