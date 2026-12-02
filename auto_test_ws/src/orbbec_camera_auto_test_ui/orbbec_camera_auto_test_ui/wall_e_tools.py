"""Select WALL-E's tools at the native Gateway's registry assembly point."""

from nanobot.agent.tools import loader
from nanobot.agent.tools.mcp import MCPPromptWrapper, MCPResourceWrapper, MCPToolWrapper
from nanobot.agent.tools.registry import ToolRegistry


class _BuiltinToolLoader(loader.ToolLoader):
    def _discover_plugins(self):
        # v0.4.2 imports and constructs all nanobot.tools entry points before a
        # ToolRegistry can accept/reject them. WALL-E enables external tools via MCP.
        return {}


def configure_tool_loading():
    # AgentLoop imports ToolLoader at its native registration site.
    loader.ToolLoader = _BuiltinToolLoader


class WallEToolRegistry(ToolRegistry):
    def __init__(self, *, temporary: bool = False, mcp_servers=()):
        super().__init__()
        # nanobot 0.4.2 registers some tools even when shell and web are off.
        self.local_tools = {"read_file", "list_dir", "grep", "find_files"}
        if not temporary:
            self.local_tools.update({"write_file", "edit_file", "apply_patch", "cron"})
        self.mcp_servers = frozenset(mcp_servers)

    def register(self, tool):
        if tool.name in self.local_tools:
            super().register(tool)
        elif isinstance(tool, (MCPToolWrapper, MCPResourceWrapper, MCPPromptWrapper)):
            # The pinned SDK validates each server's enabledTools before registration.
            if tool._server_name in self.mcp_servers:
                super().register(tool)
