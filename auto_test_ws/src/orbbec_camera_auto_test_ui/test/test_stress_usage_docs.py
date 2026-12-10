import os
import subprocess
from pathlib import Path

import pytest

from orbbec_camera_auto_test_ui import orbbec_skill_mcp as usage
from orbbec_camera_auto_test_ui.feedback import CHECKOUT_ROOT
from orbbec_camera_auto_test_ui.wall_e_gateway import runtime_python


def test_release_documents_cover_framework_and_standalone_usage():
    lookup = usage.lookup_stress_test_usage
    overview = lookup(CHECKOUT_ROOT, "overview")
    assert overview["path"] == "README.md" and "快速入口" in overview["sections"]
    assert set(usage.STANDALONE_TOPICS) <= set(overview["topics"])
    for topic in usage.STANDALONE_TOPICS:
        guide = lookup(CHECKOUT_ROOT, topic)
        ui = lookup(CHECKOUT_ROOT, topic, source="manifest")
        assert guide["status"] == ui["status"] == "ok"
        assert guide["path"].startswith(f"standalone_test_scripts/{topic}/") and guide["sections"]
        assert ui["manifest"]["package_results"] is (topic != "image_receive_stats_test")
    performance = lookup(CHECKOUT_ROOT, "framework", "性能测试")
    assert performance["path"] == "auto_test_ws/README.md" and "--scenario stress" in performance["text"]
    assert "--mode restart" in lookup(CHECKOUT_ROOT, "framework", "Launch 重启测试")["text"]
    assert "--snapshot" in lookup(CHECKOUT_ROOT, "results", "精简打包压测结果")["text"]
    web_ui = lookup(CHECKOUT_ROOT, "framework", "停止、查看结果和打包", source="web_ui")
    assert "实时日志" in web_ui["text"] and "安全点" in web_ui["text"]
    assert "反馈服务" not in lookup(CHECKOUT_ROOT, "framework", source="web_ui")["sections"]
    field = lookup(CHECKOUT_ROOT, "stream_toggle_stress_test", "开关模式", source="manifest")
    assert field["section"] == "fields.toggle_mode"
    assert field["field"]["defaults_by_ros_version"] == {"2": "all", "1": "individual"}


def test_unknown_topics_paths_and_symbolic_links(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()
    private = tmp_path / "private.md"
    private.write_text("# Private\nprivate content", encoding="utf-8")
    (root / "README.md").symlink_to(private)
    (root / "auto_test_ws").symlink_to(tmp_path, target_is_directory=True)
    (tmp_path / "README.md").write_text("# Private directory\nprivate content", encoding="utf-8")
    lookup = usage.lookup_stress_test_usage
    assert lookup(root, "../private.md")["status"] == "unknown_topic"
    assert lookup(root, "overview")["status"] == "source_unavailable"
    assert lookup(root, "framework")["status"] == "source_unavailable"
    scripts = root / "standalone_test_scripts" / "stream_toggle_stress_test"
    scripts.mkdir(parents=True)
    assert lookup(root, "stream_toggle_stress_test")["status"] == "source_unavailable"
    (scripts / "README.md").write_text("# English\nGuide fallback", encoding="utf-8")
    assert lookup(root, "stream_toggle_stress_test", "English")["text"] == "Guide fallback"
    (scripts / "ui_manifest.json").write_text(
        '{"id":"stream_toggle_stress_test","fields":[{"label":"invalid"}]}', encoding="utf-8",
    )
    assert lookup(root, "stream_toggle_stress_test", "invalid", source="manifest")["status"] == "source_unavailable"


def test_usage_sections_are_bounded_and_ignore_shell_comments(tmp_path):
    body = "```bash\n# Not a heading\n```\n" + "用" * (usage.MAX_USAGE_SECTION_CHARS + 10)
    (tmp_path / "README.md").write_text(f"# Guide\n{body}\n# Next\nOther section", encoding="utf-8")
    lookup = usage.lookup_stress_test_usage
    assert lookup(tmp_path, "overview")["sections"] == ["Guide", "Next"]
    assert lookup(tmp_path, "overview", "Not a heading")["status"] == "section_not_found"
    first = lookup(tmp_path, "overview", "Guide")
    assert len(first["text"]) == usage.MAX_USAGE_SECTION_CHARS
    last = lookup(tmp_path, "overview", "Guide", offset=first["next_offset"])
    assert first["text"] + last["text"] == body
    assert last["next_offset"] is None
    assert lookup(tmp_path, "overview", "Guide", offset=-1)["status"] == "invalid_offset"


def test_missing_release_documents_do_not_disable_camera_mcp(tmp_path):
    config_home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    python = runtime_python(config_home / "orbbec-auto-test")
    if not python.is_file():
        pytest.skip("The independent WALL-E Gateway environment is not installed")
    script = """
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def verify():
    parameters = StdioServerParameters(command=sys.executable, args=["-I", *sys.argv[1:]])
    async with stdio_client(parameters) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        usage = await session.call_tool("lookup_stress_test_usage", {"topic": "framework"})
        assert not usage.isError
        assert json.loads(usage.content[0].text)["status"] == "source_unavailable"
        camera = await session.call_tool("list_manuals", {"model": "Gemini 305", "limit": 1})
        assert not camera.isError and "Gemini 305" in str(camera.content)

asyncio.run(verify())
"""
    subprocess.run([
        str(python), "-I", "-c", script, usage.__file__,
        str(CHECKOUT_ROOT / ".claude/skills/orbbec-camera-use"), str(tmp_path / "index"),
        "--checkout-root", str(tmp_path),
    ], check=True, timeout=40)
