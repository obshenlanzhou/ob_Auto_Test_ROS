"""Expose the installed Orbbec Skill's documentation tools over MCP."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path


DOCUMENTATION_TOOLS = {
    "research",
    "search",
    "get_chunk",
    "lookup_api",
    "get_api_entry",
    "search_resources",
    "list_manuals",
    "get_manual_page",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill_directory", type=Path)
    parser.add_argument("index_directory", type=Path)
    args = parser.parse_args()

    skill_directory = args.skill_directory.resolve()
    retrieval_directory = skill_directory / "references" / "retrieval"
    if not (retrieval_directory / "orbbec_retrieval" / "server.py").is_file():
        parser.error("Orbbec Skill retrieval server is missing")

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(retrieval_directory))
    from orbbec_retrieval.server import create_server

    server = create_server(skill_directory, args.index_directory.resolve())
    registered = {tool.name for tool in asyncio.run(server.list_tools())}
    if missing := DOCUMENTATION_TOOLS - registered:
        parser.error(f"Orbbec Skill documentation tools are missing: {', '.join(sorted(missing))}")

    for name in registered - DOCUMENTATION_TOOLS:
        server.remove_tool(name)

    server.run(transport="stdio")


if __name__ == "__main__":
    main()
