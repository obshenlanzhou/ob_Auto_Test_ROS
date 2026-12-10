"""Expose the installed Orbbec Skill's documentation tools over MCP."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Literal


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
STRESS_USAGE_TOOL = "lookup_stress_test_usage"
WALL_E_DOCUMENTATION_TOOLS = DOCUMENTATION_TOOLS | {STRESS_USAGE_TOOL}

STANDALONE_TOPICS = (
    "export_load_stress_test",
    "firmware_update_stress_test",
    "image_receive_stats_test",
    "launch_param_load_stress",
    "launch_restart_stream_check",
    "preset_upgrade_stress_test",
    "stream_toggle_stress_test",
)
USAGE_TOPICS = ("overview", "framework", "results", *STANDALONE_TOPICS)
FRAMEWORK_GUIDE = "auto_test_ws/README.md"
STANDALONE_GUIDE = "standalone_test_scripts/README.zh-CN.md"
MAX_USAGE_SOURCE_CHARS = 48_000
MAX_USAGE_SECTION_CHARS = 4_000
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_MANIFEST_OVERVIEW_KEYS = (
    "schema_version", "id", "version", "title", "description", "script", "risk",
    "stop_policy", "package_results", "confirmation", "required_any",
)
_MANIFEST_FIELD_OVERVIEW_KEYS = (
    "name", "option", "type", "label", "label_en", "required", "default", "defaults_by_ros_version",
    "choices", "min", "max", "step", "max_items", "when", "config_file_required", "launch_filename_contains", "note",
)


def _read_usage_source(root: Path, path: str) -> str | None:
    candidate = root / path
    try:
        # Published source paths are regular files in the checkout, not links.
        if candidate.resolve(strict=True) != candidate or not candidate.is_file():
            return None
        with candidate.open(encoding="utf-8") as stream:
            content = stream.read(MAX_USAGE_SOURCE_CHARS + 1)
        if len(content) <= MAX_USAGE_SOURCE_CHARS:
            return content
    except (OSError, UnicodeError, RuntimeError):
        pass
    return None


def _markdown_headings(lines: list[str]) -> list[tuple[int, int, str]]:
    headings = []
    fence = ""
    for index, line in enumerate(lines):
        if match := _FENCE.fullmatch(line):
            marker, suffix = match.groups()
            if not fence:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence) and not suffix.strip():
                fence = ""
            continue
        if not fence and (match := _HEADING.fullmatch(line)):
            hashes, heading = match.groups()
            headings.append((index, len(hashes), heading))
    return headings


def _usage_manifest(root: Path, topic: str, field: str | None) -> dict:
    path = f"standalone_test_scripts/{topic}/ui_manifest.json"
    content = _read_usage_source(root, path)
    if content is None:
        return {"status": "source_unavailable", "path": path}
    try:
        manifest = json.loads(content)
        fields = manifest["fields"]
        if manifest["id"] != topic or not isinstance(fields, list):
            raise ValueError("Invalid usage manifest")
        if any(not isinstance(item, dict) or not isinstance(item.get("name"), str) for item in fields):
            raise ValueError("Invalid usage manifest")
    except (KeyError, TypeError, ValueError, RecursionError):
        return {"status": "source_unavailable", "path": path}

    result = {"status": "ok", "path": path}
    if field is None:
        overview = {key: manifest[key] for key in _MANIFEST_OVERVIEW_KEYS if key in manifest}
        overview["fields"] = [
            {key: item[key] for key in _MANIFEST_FIELD_OVERVIEW_KEYS if key in item}
            for item in fields if item.get("section") == "basic" or item.get("required")
        ]
        overview["advanced_fields"] = [item["name"] for item in fields if item.get("section") == "advanced"]
        return {**result, "manifest": overview}
    for item in fields:
        if field in (item.get("name"), item.get("option"), item.get("label"), item.get("label_en")):
            return {**result, "section": f"fields.{item['name']}", "field": item, "version": manifest.get("version")}
    return {"status": "field_not_found", "path": path, "fields": [item.get("name") for item in fields]}


def lookup_stress_test_usage(
    root: Path, topic: str, section: str | None = None, *,
    source: Literal["guide", "web_ui", "manifest"] = "guide", offset: int = 0,
) -> dict:
    if topic not in USAGE_TOPICS:
        return {"status": "unknown_topic", "topics": USAGE_TOPICS}
    if source == "manifest":
        if topic not in STANDALONE_TOPICS:
            return {"status": "source_not_applicable", "topics": STANDALONE_TOPICS}
        return _usage_manifest(root, topic, section)

    if source == "web_ui" or topic == "framework":
        paths = (FRAMEWORK_GUIDE,)
    elif topic == "overview":
        paths = ("README.md",)
    elif topic == "results":
        paths = (STANDALONE_GUIDE,)
    else:
        directory = f"standalone_test_scripts/{topic}"
        paths = (f"{directory}/README.zh-CN.md", f"{directory}/README.md")

    for path in paths:
        content = _read_usage_source(root, path)
        if content and content.strip():
            break
    else:
        return {"status": "source_unavailable", "paths": paths}

    lines = content.splitlines()
    headings = _markdown_headings(lines)
    if source == "web_ui":
        start = next((line for line, depth, title in headings if depth == 2 and title == "Web UI 操作"), None)
        if start is None:
            return {"status": "source_unavailable", "path": path}
        end = next((line for line, depth, _ in headings if line > start and depth <= 2), len(lines))
        headings = [(line, depth, title) for line, depth, title in headings if start <= line < end]
        lines = lines[:end]

    titles = [title for _, _, title in headings]
    result = {"status": "ok", "path": path}
    if section is None:
        if topic == "overview":
            result["topics"] = USAGE_TOPICS
        return {**result, "sections": titles}
    if topic == "framework" and section in {"传输延迟", "传输延迟测试", "单版本传输延迟测试"}:
        section = "传输延迟测试" if source == "web_ui" else "单版本传输延迟测试"
    if section not in titles:
        return {"status": "section_not_found", "path": path, "sections": titles}

    index = titles.index(section)
    line, depth, _ = headings[index]
    end = next((start for start, level, _ in headings[index + 1:] if level <= depth), len(lines))
    text = "\n".join(lines[line + 1:end]).strip()
    if offset < 0 or offset > len(text):
        return {"status": "invalid_offset", "path": path, "section": section}
    limit = offset + MAX_USAGE_SECTION_CHARS
    return {**result, "section": section, "text": text[offset:limit],
            "next_offset": limit if limit < len(text) else None}


async def documentation_server(skill_directory: Path, index_directory: Path, checkout_root: Path | None = None):
    skill_directory = skill_directory.resolve()
    retrieval_directory = skill_directory / "references" / "retrieval"
    if not (retrieval_directory / "orbbec_retrieval" / "server.py").is_file():
        raise ValueError("Orbbec Skill retrieval server is missing")

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(retrieval_directory))
    from orbbec_retrieval.server import create_server

    server = create_server(skill_directory, index_directory.resolve())
    registered = {tool.name for tool in await server.list_tools()}
    if missing := DOCUMENTATION_TOOLS - registered:
        raise ValueError(f"Orbbec Skill documentation tools are missing: {', '.join(sorted(missing))}")

    for name in registered - DOCUMENTATION_TOOLS:
        server.remove_tool(name)

    root = (checkout_root or Path(__file__).resolve().parents[4]).resolve()

    @server.tool(name=STRESS_USAGE_TOOL, structured_output=False)
    def usage(
        topic: str, section: str | None = None, source: Literal["guide", "web_ui", "manifest"] = "guide",
        offset: int = 0,
    ) -> str:
        """查当前发布随附的相机压测工具用法、Web UI、CLI 和结果说明。纯资料查询。

        topic 用 overview（工具未确定时）、framework、results 或具体的独立脚本 ID。
        framework 的常用章节为「性能测试」「传输延迟测试」「Launch 重启测试」「结果目录」。
        ROS 2 传输延迟用 topic=framework、section=传输延迟测试，页面操作指定 source=web_ui，完整说明和命令行示例用 source=guide。
        独立脚本打包见 results 的「精简打包压测结果」。
        参数 source=web_ui 列出通用的页面入口、启动、停止、日志与打包说明。独立脚本的 source=manifest
        返回基础和必填字段，advanced_fields 列出高级字段名称。用 section 指定字段名、CLI 参数或表单标签可查询该字段的完整配置。
        source=guide 查版本条件和命令。
        已知标题时直接传给 section 读取正文。省略 section 可查看目录。有 next_offset 时可用 offset 继续读该章节。
        用结果中的 path 和 section 或字段作为出处。缺失的资料不能证明某个选项存在或不存在。
        """
        result = lookup_stress_test_usage(root, topic, section, source=source, offset=offset)
        return json.dumps(result, ensure_ascii=False, separators=(",", ":"))

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill_directory", type=Path)
    parser.add_argument("index_directory", type=Path)
    parser.add_argument("--checkout-root", type=Path)
    args = parser.parse_args()
    try:
        server = asyncio.run(documentation_server(args.skill_directory, args.index_directory, args.checkout_root))
    except ValueError as exc:
        parser.error(str(exc))
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
