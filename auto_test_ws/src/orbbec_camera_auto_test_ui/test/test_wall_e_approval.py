"""Verify WALL-E's reviewed SSH capability with the pinned nanobot venv."""

import os
import subprocess
import sys
from pathlib import Path


def test_reviewed_ssh_with_native_tools():
    import pytest

    root = Path(__file__).resolve().parent.parent
    config_home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    python = Path(os.getenv("ORBBEC_NANOBOT_PYTHON") or config_home / "orbbec-auto-test/nanobot-venv/bin/python")
    if not python.is_file():
        pytest.skip("The independent WALL-E Gateway environment is not installed")
    subprocess.run([str(python), "-I", str(Path(__file__).resolve()), str(root)], check=True, timeout=45)


if __name__ == "__main__":
    import asyncio
    import json
    import unittest
    from dataclasses import replace
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    sys.path.insert(0, sys.argv[1])
    from nanobot.agent.tools.context import RequestContext, request_context

    from orbbec_camera_auto_test_ui import wall_e_approval as approval
    from orbbec_camera_auto_test_ui.nanobot_ws_client import prompt

    class ReviewedSSHTest(unittest.IsolatedAsyncioTestCase):
        def setUp(self):
            self.tool = approval.ReviewedSSHTool(object())
            self.request = RequestContext(
                channel="websocket", chat_id="test-chat", sender_id="wall-e", turn_id="test-turn",
                original_user_text="用 SSH 查看 lab@camera-box 的 Orbbec USB 相机。",
            )
            self.provider = SimpleNamespace(
                chat=AsyncMock(return_value=SimpleNamespace(finish_reason="stop", tool_calls=[], content="ALLOW")),
                aclose=AsyncMock(),
            )

        async def test_explicit_approval_is_bound_to_one_fixed_operation(self):
            self.request = replace(self.request, original_user_text=prompt(
                self.request.original_user_text, {"summary.md": "无关的报告内容"}, [], 65536,
            )[0])
            snapshot = SimpleNamespace(model="test-model", provider=self.provider)
            with patch.object(approval, "build_provider_snapshot", return_value=snapshot), \
                    patch.object(approval, "_run_ssh", new=AsyncMock(return_value="Orbbec camera")) as run, \
                    request_context(self.request):
                assert await self.tool.execute("lab@camera-box", "camera_devices") == "Orbbec camera"
            review = self.provider.chat.call_args.kwargs
            assert review["tools"] is None and review["model"] == "test-model"
            assert json.loads(review["messages"][1]["content"]) == {
                "question": "用 SSH 查看 lab@camera-box 的 Orbbec USB 相机。", "target": "lab@camera-box",
                "command": ["lsusb", "-d", "2bc5:"],
            }
            self.provider.aclose.assert_awaited_once()
            (argv,), _ = run.call_args
            assert argv[0] == "/usr/bin/ssh" and argv[-5:] == ("--", "lab@camera-box", "lsusb", "-d", "2bc5:")
            assert {"-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", "-oClearAllForwardings=yes"} <= set(argv)

        async def test_missing_authenticated_target_or_invalid_operation_never_requests_review(self):
            snapshot = SimpleNamespace(model="test-model", provider=self.provider)
            assert approval._valid_target("lab@2001:db8::1")
            with patch.object(approval, "build_provider_snapshot", return_value=snapshot) as make, \
                    patch.object(approval, "_run_ssh", new=AsyncMock()) as run:
                report = prompt("请查看报告", {"summary.md": self.request.original_user_text}, [], 65536)[0]
                for request, target, action in (
                    (replace(self.request, original_user_text=report), "lab@camera-box", "hostname"),
                    (replace(self.request, sender_id="cron"), "lab@camera-box", "hostname"),
                    (replace(self.request, metadata={approval.LOCAL_TRIGGER_META: {}}), "lab@camera-box", "hostname"),
                    (replace(self.request, metadata={approval.CRON_TRIGGER_META: {}}), "lab@camera-box", "hostname"),
                    (replace(self.request, persist_session=False), "lab@camera-box", "hostname"),
                    (self.request, "camera-box", "hostname"),
                    (self.request, "lab@camera-box", "restart"),
                    (self.request, "-oProxyCommand=bad", "hostname"),
                ):
                    with self.subTest(target=target, action=action), request_context(request):
                        assert (await self.tool.execute(target, action)).is_error
                make.assert_not_called()
                run.assert_not_awaited()

        async def test_denial_invalid_verdict_and_timeout_do_not_start_ssh(self):
            snapshot = SimpleNamespace(model="test-model", provider=self.provider)
            with patch.object(approval, "build_provider_snapshot", return_value=snapshot), \
                    patch.object(approval, "_run_ssh", new=AsyncMock()) as run, request_context(self.request):
                for verdict in (
                    SimpleNamespace(finish_reason="stop", tool_calls=[], content="DENY"),
                    SimpleNamespace(finish_reason="length", tool_calls=[], content="ALLOW"),
                    SimpleNamespace(finish_reason="stop", tool_calls=[object()], content="ALLOW"),
                    SimpleNamespace(finish_reason="stop", tool_calls=[], content="ALLOW and proceed"),
                    None,
                ):
                    self.provider.chat.return_value = verdict
                    assert (await self.tool.execute("lab@camera-box", "camera_devices")).is_error

                async def slow(**kwargs):
                    await asyncio.sleep(10)

                self.provider.chat.side_effect = slow
                with patch.object(approval, "_REVIEW_TIMEOUT", 0.01):
                    assert (await self.tool.execute("lab@camera-box", "camera_devices")).is_error
                run.assert_not_awaited()

        async def test_process_output_is_bounded(self):
            assert await approval._run_ssh(("/usr/bin/printf", "sample\x1b")) == "sample"
            result = await approval._run_ssh(("/usr/bin/printf", "%*s", "16000", "sample"))
            assert result.endswith("[SSH 输出已截断]")
            assert len(result) <= approval._OUTPUT_BYTES + 32

    unittest.main(argv=[sys.argv[0]])
