"""Confine the local WALL-E command tool to its instance workspace."""

import sys
from pathlib import Path

from nanobot.agent.tools import shell
from nanobot.config.home import get_selected_home_path
from nanobot.config.paths import get_media_dir
from nanobot.execution.sandbox import build_sandbox_argv
from nanobot.security.sandbox_launcher import SandboxLauncherError, resolve_sandbox_launcher

from .wall_e_config import PERSONAL_MEMORY_PATHS, SKILL_NAME


_PROTECTED_PATHS = (*PERSONAL_MEMORY_PATHS, ".nanobot", "cron", "triggers", "plugins", f"skills/{SKILL_NAME}")


def _isolated_argv(sandbox: str, command: str, workspace: str, cwd: str, **_ignored) -> list[str]:
    home = get_selected_home_path()
    if sys.platform != "linux" or sandbox != "bwrap" or home is None:
        raise SandboxLauncherError("wall_e_sandbox_unavailable")
    root = home / "workspace"
    if Path(workspace).resolve() != root or not root.is_dir() or get_media_dir().resolve() != home / "media":
        raise SandboxLauncherError("wall_e_workspace_mismatch")

    # Passing the resolved launcher as an explicit path invokes nanobot's
    # ownership checks. Ignore external bind overrides in this permission mode.
    launcher = resolve_sandbox_launcher("bwrap")
    argv = build_sandbox_argv("bwrap", command, str(root), cwd, launcher=launcher)
    isolation = ["--unshare-all", "--unshare-user", "--disable-userns", "--cap-drop", "ALL"]
    masks = []
    for rel in _PROTECTED_PATHS:
        path = root / rel
        if path.resolve() == path:
            if path.is_dir():
                masks.extend(("--tmpfs", str(path), "--remount-ro", str(path)))
            elif path.is_file():
                masks.extend(("--ro-bind", "/dev/null", str(path)))
    chdir = argv.index("--chdir")
    return [argv[0], *isolation, *argv[1:chdir], *masks, *argv[chdir:]]


def configure_shell_sandbox() -> None:
    # The pinned ExecTool captures this import at module load. Its native
    # Bubblewrap arguments otherwise share the host network and PID namespace.
    shell.build_sandbox_argv = _isolated_argv
