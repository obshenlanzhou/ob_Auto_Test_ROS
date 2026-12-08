"""Select WALL-E's tools at the native Gateway's registry assembly point."""

from nanobot.agent.tools import loader
from nanobot.agent.tools.mcp import MCPPromptWrapper, MCPResourceWrapper, MCPToolWrapper
from nanobot.agent.tools.registry import ToolRegistry
from nanobot.security.workspace_access import WorkspaceScopeResolver


class _BuiltinToolLoader(loader.ToolLoader):
    def _discover_plugins(self):
        # v0.4.2 imports and constructs all nanobot.tools entry points before a
        # ToolRegistry can accept/reject them. WALL-E enables external tools via MCP.
        return {}


def configure_tool_loading():
    # AgentLoop imports ToolLoader at its native registration site.
    loader.ToolLoader = _BuiltinToolLoader


class WallEWorkspaceResolver(WorkspaceScopeResolver):
    def for_turn(self, *, channel, message_metadata, session_metadata):
        # A saved conversation or scheduled turn cannot widen the instance workspace.
        return super().for_turn(channel=channel, message_metadata=None, session_metadata=None)


class WallEToolRegistry(ToolRegistry):
    def __init__(self, *, temporary: bool = False, exec_enabled: bool = False, mcp_servers=(), reviewed_ssh=None):
        super().__init__()
        # nanobot 0.4.2 registers some tools even when shell and web are off.
        self.local_tools = {"read_file", "list_dir", "grep", "find_files"}
        if not temporary:
            self.local_tools.update({"write_file", "edit_file", "apply_patch", "cron"})
        if exec_enabled:
            self.local_tools.add("exec")
        self.mcp_servers = frozenset(mcp_servers)
        if reviewed_ssh is not None:
            super().register(reviewed_ssh)

    def register(self, tool):
        if tool.name in self.local_tools:
            super().register(tool)
        elif isinstance(tool, (MCPToolWrapper, MCPResourceWrapper, MCPPromptWrapper)):
            # The pinned SDK validates each server's enabledTools before registration.
            if tool._server_name in self.mcp_servers:
                super().register(tool)
