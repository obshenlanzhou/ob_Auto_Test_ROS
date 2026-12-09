"""Start the pinned native Gateway in an isolated venv and private WALL-E workspace."""

import json
import os
import socket
import sys
from contextlib import nullcontext
from functools import partial
from pathlib import Path


def main():
    os.umask(0o077)
    home = Path(sys.argv[1]).resolve()
    launch = json.loads((home / "launcher.json").read_text(encoding="utf-8"))
    python = launch["python"]
    if os.path.abspath(sys.executable) != python:
        os.execv(python, [python, "-I", str(Path(__file__).resolve()), str(home)])
    # Native BaseSettings merges unspecified fields from the environment. A
    # systemd user manager may also run an unrelated, differently scoped bot.
    for name in list(os.environ):
        if name.upper().startswith("NANOBOT_"):
            del os.environ[name]
    os.environ.update(launch["env"])
    from nanobot.config.home import set_home_path
    from nanobot.utils.rotating_output import configure_background_output_from_env

    configure_background_output_from_env()
    set_home_path(home)
    from nanobot.agent import loop as agent_loop
    from nanobot.cli import gateway_runtime
    from nanobot.cli.runtime_config import _load_runtime_config
    from nanobot.execution.files import exclude_file_paths

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from orbbec_camera_auto_test_ui.wall_e_approval import ReviewedSSHTool
    from orbbec_camera_auto_test_ui.wall_e_config import APPROVE_FOR_ME, PERSONAL_MEMORY_PATHS, SKILL_NAME
    from orbbec_camera_auto_test_ui.wall_e_conversation_context import configure_conversation_context
    from orbbec_camera_auto_test_ui.wall_e_gateway import _private_directory
    from orbbec_camera_auto_test_ui.wall_e_sandbox import configure_shell_sandbox
    from orbbec_camera_auto_test_ui.wall_e_tools import (
        WallEToolRegistry, WallEWorkspaceResolver, configure_tool_loading,
    )

    config = _load_runtime_config(str(home / "config.json"))
    if "memory" not in config.agents.defaults.disabled_skills:
        config.agents.defaults.disabled_skills.append("memory")
    socket_path = config.channels.websocket.get("unixSocketPath")
    if not socket_path:
        raise ValueError("WALL-E requires a private Unix socket")
    _private_directory(Path(socket_path).parent)
    configure_tool_loading()
    configure_conversation_context()
    agent_loop.WorkspaceScopeResolver = WallEWorkspaceResolver
    if config.tools.exec.enable and config.tools.exec.sandbox == "bwrap":
        configure_shell_sandbox()
    gateway_runtime.ToolRegistry = partial(
        WallEToolRegistry, temporary=home.name == "temporary", exec_enabled=config.tools.exec.enable,
        mcp_servers=set(config.tools.mcp_servers),
        reviewed_ssh=ReviewedSSHTool(config) if launch.get("permission_mode") == APPROVE_FOR_ME else None,
    )
    workspace = config.workspace_path
    file_guard = exclude_file_paths(
        workspace / ".nanobot", workspace / "cron", workspace / "triggers",
        workspace / "plugins", workspace / "skills" / SKILL_NAME, writes_only=True,
    ) if config.tools.restrict_to_workspace else nullcontext()
    with exclude_file_paths(*(workspace / name for name in PERSONAL_MEMORY_PATHS)), file_guard, socket.socket() as probe:
        # v0.4.2 preflights a TCP port even for Unix listeners. Reserve an unused
        # loopback port without listening; all application traffic stays on the UDS.
        probe.bind(("127.0.0.1", 0))
        config.channels.websocket["port"] = probe.getsockname()[1]
        gateway_runtime._run_gateway(
            config, port=0, webui_static_dist=False, health_server_enabled=False,
        )


if __name__ == "__main__":
    main()
