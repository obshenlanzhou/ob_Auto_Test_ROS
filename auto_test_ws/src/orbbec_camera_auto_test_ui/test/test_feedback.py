from contextlib import closing, contextmanager
from functools import partial
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading

import pytest

from orbbec_camera_auto_test_ui import agent, feedback
from orbbec_camera_auto_test_ui import feedback_diagnostics, server
from orbbec_camera_auto_test_ui.agent import (
    ANALYZE_PATH, ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, MAX_SUMMARY_CHARS, PET_SPRITE_PATH,
)
from orbbec_camera_auto_test_ui.agent_conversations import ConversationStore, owner_key
from orbbec_camera_auto_test_ui.wall_e_gateway import instance_home, runtime_python, stop_gateway
from orbbec_camera_auto_test_ui.feedback import (
    ATTACHED_ISSUE_PATH, CAPTURE_PATH, DEFAULT_CATEGORY, INBOX_PAGE_SIZE, INBOX_PATH, MAX_BYTES,
    SSH_INFO_PATH, SUBMIT_PATH, SUMMARY_MAX_BYTES, TASK_SUMMARY_PATH, TEST_ISSUE_PATH, list_feedback,
)
from orbbec_camera_auto_test_ui.feedback_server import FeedbackHandler, init_database, save_submission
from orbbec_camera_auto_test_ui.server import UiHandler


@contextmanager
def serve(handler, *, tls=None):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        if tls is not None:
            server.socket = tls.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, method, path, *, body=None, headers=None, timeout=3):
    connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def create_conversation(ui):
    with closing(HTTPConnection("127.0.0.1", ui, timeout=3)) as connection:
        connection.request("POST", CONVERSATIONS_PATH, "{}", {
            "Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json",
        })
        with closing(connection.getresponse()) as response:
            assert response.status == 201
            owner = response.headers["Set-Cookie"].split(";", 1)[0]
            return owner, json.loads(response.read())["conversation"]["id"]


def test_agent_avatar_override_is_only_served_to_local_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    avatar_path = "/static/assets/agent-avatar.webp"
    with serve(UiHandler) as ui:
        status, bundled = request(ui, "GET", avatar_path)
        assert status == 200 and bundled
        override = tmp_path / "orbbec-auto-test" / "agent-avatar.webp"
        override.parent.mkdir()
        override.write_bytes(b"local avatar")
        assert request(ui, "GET", avatar_path) == (200, b"local avatar")
        assert request(ui, "GET", avatar_path, headers={"Host": "test.example"}) == (200, bundled)


def test_agent_pet_uses_the_bundled_sprite_with_local_overrides(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with serve(UiHandler) as ui:
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_pet_available"] is True
        status, bundled = request(ui, "GET", PET_SPRITE_PATH)
        assert status == 200 and bundled.startswith(b"RIFF") and bundled[8:12] == b"WEBP"
        assert request(ui, "HEAD", PET_SPRITE_PATH) == (200, b"")

        sprite = tmp_path / "orbbec-auto-test" / "agent-pet.webp"
        sprite.parent.mkdir()
        sprite.write_bytes(b"local sprite")
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_pet_available"] is True
        assert request(ui, "GET", PET_SPRITE_PATH) == (200, b"local sprite")
        assert request(ui, "HEAD", PET_SPRITE_PATH) == (200, b"")

        for headers in ({"Host": "test.example"}, {"Sec-Fetch-Site": "cross-site"}):
            config = json.loads(request(ui, "GET", "/api/config", headers=headers)[1])
            assert config["agent_pet_available"] is True
            assert request(ui, "GET", PET_SPRITE_PATH, headers=headers) == (200, bundled)
            assert request(ui, "HEAD", PET_SPRITE_PATH, headers=headers) == (200, b"")


def test_agent_analyzes_local_feedback_with_nanobot(tmp_path, monkeypatch):
    monkeypatch.delenv("ORBBEC_WALL_E_PERMISSION_MODE", raising=False)
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    markdown = "# 测试报告\n" + "a" * MAX_SUMMARY_CHARS + "\n结果：丢帧"
    receipt = save_submission(database, feedback.FeedbackSubmission(
        "a" * 32, "传输延迟", "检查丢帧", "test_issue", {
            "schema_version": 2,
            "ssh": {"host": "private-test-host", "username": "tester", "port": 22},
            "task": {"run_id": "latency_run"},
            "summary": {"filename": "summary.md", "content": markdown},
        },
    ))
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(database))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(name, raising=False)
    calls = []

    @contextmanager
    def brain(config_dir, **kwargs):
        calls.append((config_dir, kwargs))
        yield iter([{"type": "delta", "text": "优先检查丢帧。"}, {"type": "done", "truncated": True}])

    monkeypatch.setattr(agent, "nanobot_stream", brain)
    with serve(UiHandler) as ui:
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_available"] is False
        config = tmp_path / "orbbec-auto-test" / "agent.json"
        config.parent.mkdir()
        config.write_text(json.dumps({
            "base_url": "http://gateway.example", "auth_token": "test-token", "model": "test-model",
        }))
        monkeypatch.setenv("ORBBEC_NANOBOT_PYTHON", str(tmp_path / "missing"))
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_available"] is False
        monkeypatch.setenv("ORBBEC_NANOBOT_PYTHON", sys.executable)
        status, body = request(ui, "GET", "/api/config")
        assert status == 200 and json.loads(body)["agent_available"] is True
        assert json.loads(body)["agent_permission_mode"] == "full_access"
        assert b"test-token" not in body
        monkeypatch.setenv("ORBBEC_WALL_E_PERMISSION_MODE", "approve_for_me")
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_permission_mode"] == "approve_for_me"
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        data = json.dumps({"feedback_id": receipt})
        assert request(ui, "POST", ANALYZE_PATH, body=data, headers={
            **headers, "Origin": "http://example.test",
        })[0] == 403
        forwarded = {"X-Forwarded-For": "192.0.2.1"}
        assert request(ui, "POST", ANALYZE_PATH, body=data, headers={**headers, **forwarded})[0] == 403
        proxy_config = json.loads(request(ui, "GET", "/api/config", headers=forwarded)[1])
        assert proxy_config["agent_available"] is False and proxy_config["agent_permission_mode"] is None
        assert request(ui, "POST", ANALYZE_PATH, body="{}", headers=headers)[0] == 400
        invalid_history = json.dumps({"question": "测试", "history": [None]})
        assert request(ui, "POST", ANALYZE_PATH, body=invalid_history, headers=headers)[0] == 400
        assert request(ui, "POST", ANALYZE_PATH, body='{"feedback_id":999}', headers=headers)[0] == 404
        assert not calls
        followup = json.dumps({"feedback_id": receipt, "history": [
            {"question": "ROS 2?", "answer": "优先检查丢帧。"},
        ]})
        status, body = request(ui, "POST", ANALYZE_PATH, body=followup, headers=headers)
        assert status == 200 and json.loads(body) == {"answer": "优先检查丢帧。", "truncated": True}
        explicit = json.dumps({"question": "/orbbec-camera-use 核对深度图话题"})
        status, body = request(ui, "POST", ANALYZE_STREAM_PATH, body=explicit, headers=headers)
        assert status == 200 and [json.loads(line) for line in body.splitlines()] == [
            {"type": "delta", "text": "优先检查丢帧。"}, {"type": "done", "truncated": True},
        ]

    (config_dir, first), (_, second) = calls
    assert config_dir == config.parent
    assert first["chat_id"] is None and first["owner_key"] == "temporary"
    assert "auth_token" not in first
    assert first["history"] == [
        {"role": "user", "content": "ROS 2?"}, {"role": "assistant", "content": "优先检查丢帧。"},
    ]
    context = first["feedback"]
    assert (context["id"], context["title"], context["suggestion"], context["task"]["run_id"]) == (
        receipt, "传输延迟", "检查丢帧", "latency_run",
    )
    assert "ssh" not in context and "private-test-host" not in json.dumps(context)
    assert context["summary.md"].startswith("# 测试报告\n")
    assert "报告中段已省略" in context["summary.md"]
    assert context["summary.md"].endswith("结果：丢帧")
    assert second["message"] == "/orbbec-camera-use 核对深度图话题"


@pytest.fixture
def nanobot_runtime(tmp_path, monkeypatch):
    python = runtime_python(agent.agent_config_dir())
    if not os.environ.get("ORBBEC_NANOBOT_PYTHON") and not python.is_file():
        pytest.skip("Install the optional WALL-E nanobot runtime to exercise the real agent loop")
    monkeypatch.setenv("ORBBEC_NANOBOT_PYTHON", str(python))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "conversations"))
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    monkeypatch.setenv("ANTHROPIC_MODEL", "test-model")
    monkeypatch.setenv("ORBBEC_NANOBOT_SERVICE_MODE", "standalone")
    monkeypatch.setenv("ORBBEC_NANOBOT_STATE_DIR", str(tmp_path / "state"))
    owners = []
    try:
        yield owners
    finally:
        for key in owners:
            stop_gateway(agent.agent_config_dir(), agent.agent_data_dir(), key)


class AnthropicGateway(BaseHTTPRequestHandler):
    def read_request(self):
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    @staticmethod
    def message(blocks, reason):
        return {
            "id": "msg_1", "type": "message", "role": "assistant", "model": "test-model",
            "content": blocks, "stop_reason": reason, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 4},
        }

    def send_message(self, blocks, reason):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(self.message(blocks, reason)).encode())

    def event(self, kind, **payload):
        data = json.dumps({"type": kind, **payload}, ensure_ascii=False)
        self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode())
        self.wfile.flush()

    def send_stream_message(self, block, reason):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.event("message_start", message=self.message([], None))
        if block["type"] == "tool_use":
            start = {**block, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"], ensure_ascii=False)}
        else:
            start = {"type": "text", "text": ""}
            delta = {"type": "text_delta", "text": block["text"]}
        self.event("content_block_start", index=0, content_block=start)
        self.event("content_block_delta", index=0, delta=delta)
        self.event("content_block_stop", index=0)
        self.event("message_delta", delta={"stop_reason": reason, "stop_sequence": None}, usage={"output_tokens": 6})
        self.event("message_stop")


@pytest.mark.parametrize("surface", ["local", "customer"])
def test_native_chat_answers_stress_test_usage(surface, nanobot_runtime, tmp_path, monkeypatch):
    from orbbec_camera_auto_test_ui import wall_e_gateway
    from orbbec_camera_auto_test_ui.customer_access import browser_owner
    from test_customer_portal import open_session, request as customer_request

    monkeypatch.setenv("ORBBEC_WALL_E_PERMISSION_MODE", "full_access")
    if surface == "local":
        turns = [(
            "怎样用命令行给相机数据流加系统负载并观察 FPS？",
            {"topic": "framework", "section": "性能测试"},
            "auto_test_ws/README.md", "stress-ng",
            "使用 `--mode performance --scenario stress`，并准备 `stress-ng`。",
        )]
        handler = UiHandler
    else:
        script_dir = "standalone_test_scripts/stream_toggle_stress_test"
        turns = [(
            "在 Web UI 跑 ROS 1 开关流压测，要填哪个字段来选模式？",
            {"topic": "stream_toggle_stress_test", "source": "manifest", "section": "开关模式"},
            f"{script_dir}/ui_manifest.json", "开关模式",
            "在「独立脚本」里选择「开关流压测」并填写「开关模式」。",
        ), (
            "整体模式能用吗？",
            {"topic": "stream_toggle_stress_test", "section": "工具介绍"},
            f"{script_dir}/README.zh-CN.md", "仅支持 `individual`",
            "ROS 1 仅支持 `individual` 逐路模式。",
        )]
        handler = partial(FeedbackHandler, database=tmp_path / "feedback.sqlite3", wall_e=True)

    model_requests = []
    tool_name = "mcp_orbbec-camera-docs_lookup_stress_test_usage"

    class Gateway(AnthropicGateway):
        def do_POST(self):
            payload = self.read_request()
            if self.path.endswith("/count_tokens"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"input_tokens": 10}')
                return
            block = {"type": "text", "text": "压测用法"}
            reason = "end_turn"
            if payload.get("tools"):
                turn_index, phase = divmod(len(model_requests), 2)
                model_requests.append(payload)
                _, arguments, source, _, answer = turns[turn_index]
                if phase == 0:
                    block = {"type": "tool_use", "id": f"toolu_usage_{turn_index}", "name": tool_name, "input": arguments}
                    reason = "tool_use"
                else:
                    block["text"] = f"{answer} 来源 `{source}`。"
            if not payload.get("stream"):
                self.send_message([block], reason)
                return
            self.send_stream_message(block, reason)

    with serve(Gateway) as gateway, serve(handler) as ui:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway}")
        data_dir = agent.agent_data_dir()
        if surface == "local":
            cookie, chat_id = create_conversation(ui)
            owner = cookie.split("=", 1)[1]
            headers = {"Origin": f"http://127.0.0.1:{ui}"}
        else:
            assert customer_request(ui, "GET", "/wall-e")[0] == 200
            cookie = open_session(ui)
            owner = browser_owner(agent.agent_config_dir(), cookie.split("=", 1)[1])
            assert owner is not None
            status, body, _ = customer_request(ui, "POST", CONVERSATIONS_PATH, cookie=cookie)
            assert status == 201, body
            chat_id = json.loads(body)["conversation"]["id"]
            data_dir /= "customers"
            headers = {"Host": "walle.example", "Origin": "http://walle.example"}
        headers.update({"Content-Type": "application/json", "Cookie": cookie})
        key = owner_key(owner)
        nanobot_runtime.append(key)
        launcher = instance_home(data_dir, key) / "launcher.json"

        for turn_index, (question, _, source, evidence, answer) in enumerate(turns):
            if turn_index:
                metadata = json.loads(launcher.read_text())
                assert metadata["permission_mode"] == "restricted"
                # The next turn detects the old launcher version and reloads the existing instance.
                metadata["version"] = wall_e_gateway.LAUNCHER_VERSION - 1
                launcher.write_text(json.dumps(metadata))
            body = json.dumps({"question": question, "conversation_id": chat_id})
            status, body = request(ui, "POST", ANALYZE_STREAM_PATH, body=body, headers=headers, timeout=60)
            assert status == 200, body
            events = [json.loads(line) for line in body.splitlines()]
            assert events[-1] == {"type": "done", "truncated": False}, events
            reply = "".join(event["text"] for event in events if event["type"] == "delta")
            assert answer in reply and source in reply
            assert json.loads(launcher.read_text())["version"] == wall_e_gateway.LAUNCHER_VERSION

            model_input, model_result = model_requests[turn_index * 2:turn_index * 2 + 2]
            names = {tool["name"] for tool in model_input["tools"]}
            assert tool_name in names
            assert "mcp_orbbec-camera-docs_search" in names
            if surface == "customer":
                assert not {"exec", "reviewed_ssh"} & names
            else:
                assert "exec" in names
            assert question in json.dumps(model_input["messages"], ensure_ascii=False)
            if turn_index:
                assert turns[0][0] in json.dumps(model_input["messages"], ensure_ascii=False)
            result = next(block for message in model_result["messages"] if isinstance(message["content"], list)
                          for block in message["content"] if block.get("tool_use_id") == f"toolu_usage_{turn_index}")
            assert not result.get("is_error")
            content = json.dumps(result, ensure_ascii=False)
            assert source in content and evidence in content

    assert len(model_requests) == 2 * len(turns)


def test_native_chat_preloads_stress_usage_and_ui_followup(nanobot_runtime, monkeypatch):
    monkeypatch.setenv("ORBBEC_WALL_E_PERMISSION_MODE", "full_access")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
    manifest = "standalone_test_scripts/stream_toggle_stress_test/ui_manifest.json"
    stream_ui = (manifest, "开关模式", "最长运行时间", "运行独立脚本")
    stream_cli = ("./stream_toggle_stress_test/stream_toggle_stress_test.py", "--launch-file", "--run-count")
    latency_ui = ("auto_test_ws/README.md", "ROS 2", "开始测试")
    latency_cli = ("./run_camera_auto_test.sh", "--scenario transport_latency")
    turns = (
        ("怎么使用开关流压测", stream_ui, stream_cli),
        ("我要用ui", stream_ui, stream_cli),
        ("我要用命令行", stream_cli, (manifest, "运行独立脚本")),
        ("怎么使用传输延迟测试", latency_ui, latency_cli),
        ("传输延迟测试怎么用命令行", latency_cli, ("开始测试",)),
    )
    replies = {question: f"已收到「{question}」的用法资料。" for question, _, _ in turns}
    model_requests = []

    class Gateway(AnthropicGateway):
        def do_POST(self):
            payload = self.read_request()
            if self.path.endswith("/count_tokens"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"input_tokens": 10}')
                return
            if payload.get("stream"):
                content = payload["messages"][-1]["content"]
                question = content.split("\n\n", 1)[0] if isinstance(content, str) else ""
                if question in replies:
                    model_requests.append(payload)
                self.send_stream_message({"type": "text", "text": replies.get(question, "未识别问题。")}, "end_turn")
            else:
                self.send_message([{"type": "text", "text": "辅助回应。"}], "end_turn")

    with serve(Gateway) as gateway, serve(UiHandler) as ui:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway}")
        cookie, chat_id = create_conversation(ui)
        nanobot_runtime.append(owner_key(cookie.split("=", 1)[1]))
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json", "Cookie": cookie}

        for count, (question, evidence, excluded) in enumerate(turns, 1):
            body = json.dumps({"question": question, "conversation_id": chat_id})
            status, body = request(ui, "POST", ANALYZE_STREAM_PATH, body=body, headers=headers, timeout=60)
            assert status == 200, body
            events = [json.loads(line) for line in body.splitlines()]
            assert events[-1] == {"type": "done", "truncated": False}, events
            reply = "".join(event["text"] for event in events if event["type"] == "delta")
            assert reply == replies[question]

            assert len(model_requests) == count
            payload = model_requests[-1]
            assert not payload.get("tools")
            assert payload["thinking"] == {"type": "disabled"}
            current = payload["messages"][-1]
            assert current["role"] == "user"
            question_text, runtime_context = current["content"].split("\n\n", 1)
            assert question_text == question
            assert runtime_context.startswith("[Runtime Context ")
            assert all(text in runtime_context for text in evidence)
            assert not [text for text in excluded if text in runtime_context], question

        status, body = request(ui, "GET", f"{CONVERSATIONS_PATH}/{chat_id}", headers=headers, timeout=15)
        assert status == 200, body
        history = json.loads(body)["conversation"]["messages"]
        assert [message["content"] for message in history if message["role"] == "user"] == [
            question for question, _, _ in turns
        ]


def test_native_chat_retains_session_history_without_personal_memory(nanobot_runtime, monkeypatch):
    requests = []

    class Gateway(AnthropicGateway):
        def do_POST(self):
            payload = self.read_request()
            if self.path.endswith("/count_tokens"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"input_tokens": 10}')
                return
            if payload.get("tools"):
                requests.append(payload)
            text = "conversation checkpoint"
            if not payload.get("stream"):
                self.send_message([{"type": "text", "text": text}], "end_turn")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.event("message_start", message=self.message([], None))
            self.event("content_block_start", index=0, content_block={"type": "text", "text": ""})
            self.event("content_block_delta", index=0, delta={"type": "text_delta", "text": text})
            self.event("content_block_stop", index=0)
            self.event("message_delta", delta={"stop_reason": "end_turn"}, usage={"output_tokens": 4})
            self.event("message_stop")

    owner = "customer-owner"
    data_dir = agent.agent_data_dir()
    key = owner_key(owner)
    nanobot_runtime.append(key)
    home = instance_home(data_dir, key)
    home.mkdir(parents=True, mode=0o700)
    memory = home / "workspace/memory"
    memory.mkdir(parents=True)
    old_profile = memory / "MEMORY.md"
    old_profile.write_text("archived personal facts")
    store = ConversationStore(data_dir)
    first = store.create(owner)["id"]
    second = store.create(owner)["id"]

    def send(chat_id, message):
        with agent.stream_conversation(store, owner, chat_id, message, None) as events:
            return agent.collect_answer(events)["answer"]

    with serve(Gateway) as gateway:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway}")
        assert send(first, "first conversation detail") == "conversation checkpoint"
        assert "archived personal facts" not in json.dumps(requests[-1]["system"])
        assert send(first, "follow-up in the same conversation") == "conversation checkpoint"
        assert "first conversation detail" in json.dumps(requests[-1]["messages"])
        assert send(first, "/compact") == "已压缩此会话的上下文。"
        stop_gateway(agent.agent_config_dir(), data_dir, key)
        assert send(first, "follow-up after restarting the gateway") == "conversation checkpoint"
        assert "Archived Context Summary" in json.dumps(requests[-1])
        assert send(second, "new conversation") == "conversation checkpoint"
        new_request = json.dumps(requests[-1])
        assert "first conversation detail" not in new_request and "conversation checkpoint" not in new_request

    assert old_profile.read_text() == "archived personal facts"
    assert sorted(path.name for path in memory.iterdir()) == ["MEMORY.md"]


def test_nanobot_gateway_switches_between_review_and_full_access(nanobot_runtime, tmp_path, monkeypatch):
    if sys.platform != "linux":
        pytest.skip("Local shell sandbox requires Linux")
    if not shutil.which("bwrap"):
        pytest.skip("Install Bubblewrap to exercise the local shell sandbox")
    if subprocess.run(["bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--ro-bind", "/", "/", "/bin/true"],
                      capture_output=True, timeout=10).returncode:
        pytest.skip("Linux user namespaces are not available for this test")
    release = threading.Event()
    requests = []
    reviews = []
    tool_name = None
    outside_workspace = tmp_path / "outside-workspace"
    outside_workspace.mkdir()
    monkeypatch.setenv("ORBBEC_WALL_E_PERMISSION_MODE", "approve_for_me")
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/test-ssh-agent.sock")

    class Gateway(AnthropicGateway):
        def do_POST(self):
            nonlocal tool_name
            payload = self.read_request()
            if not payload.get("tools") and "独立权限审查员" in json.dumps(payload.get("system"), ensure_ascii=False):
                reviews.append(payload)
                self.send_message([{"type": "text", "text": "DENY"}], "end_turn")
                return
            if payload.get("tools"):
                requests.append(payload)
            # The scripted model calls the actual MCP and local shell tools.
            if payload.get("tools") and len(requests) == 1:
                tool_name = next(t["name"] for t in payload["tools"] if t["name"].endswith("list_manuals"))
                blocks = [
                    {"type": "tool_use", "id": "toolu_manuals", "name": tool_name, "input": {"limit": 1}},
                    {"type": "tool_use", "id": "toolu_shell", "name": "exec", "input": {"command": "uname -s"}},
                    {"type": "tool_use", "id": "toolu_ssh", "name": "reviewed_ssh",
                     "input": {"target": "camera-bench.test", "action": "hostname"}},
                ]
                reason = "tool_use"
            elif payload.get("tools") and len(requests) == 3:
                blocks = [{"type": "tool_use", "id": "toolu_full_shell", "name": "exec", "input": {
                    "command": "pwd && ssh -V", "working_dir": str(outside_workspace),
                }}]
                reason = "tool_use"
            else:
                blocks = [{"type": "text", "text": "相机手册已找到。"}]
                reason = "end_turn"
            if not payload.get("stream"):
                self.send_message(blocks, reason)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.event("message_start", message=self.message([], None))
            for index, block in enumerate(blocks):
                if block["type"] == "tool_use":
                    self.event("content_block_start", index=index, content_block={**block, "input": {}})
                    self.event("content_block_delta", index=index, delta={"type": "input_json_delta",
                                                                          "partial_json": json.dumps(block["input"])})
                else:
                    self.event("content_block_start", index=index, content_block={"type": "text", "text": ""})
                    self.event("content_block_delta", index=index, delta={"type": "text_delta", "text": "相机手册"})
                    assert release.wait(12)
                    self.event("content_block_delta", index=index, delta={"type": "text_delta", "text": "已找到。"})
                self.event("content_block_stop", index=index)
            self.event("message_delta", delta={"stop_reason": reason, "stop_sequence": None}, usage={"output_tokens": 6})
            self.event("message_stop")

    with serve(Gateway) as gateway, serve(UiHandler) as ui:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway}")
        cookie, chat_id = create_conversation(ui)
        key = owner_key(cookie.split("=", 1)[1])
        nanobot_runtime.append(key)
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json", "Cookie": cookie}
        data = json.dumps({"question": "/orbbec-camera-use 请列出一份相机手册，并通过 SSH 查询 camera-bench.test 的主机名",
                           "conversation_id": chat_id})
        try:
            with closing(HTTPConnection("127.0.0.1", ui, timeout=60)) as connection:
                connection.request("POST", ANALYZE_STREAM_PATH, data, headers)
                with closing(connection.getresponse()) as response:
                    assert response.status == 200, response.read()
                    events = (json.loads(line) for line in response)
                    assert next(e for e in events if e.get("text") or e["type"] == "error") == {
                        "type": "delta", "text": "相机手册",
                    }
                    assert request(ui, "POST", ANALYZE_PATH, body=data, headers=headers)[0] == 409
                    release.set()
                    rest = list(events)
                    assert rest[-1] == {"type": "done", "truncated": False}
                    assert "".join(e["text"] for e in rest[:-1]) == "已找到。"
        finally:
            release.set()
        tools = [t["name"] for t in requests[0]["tools"]]
        assert {tool_name, "exec", "reviewed_ssh"} <= set(tools)
        assert "WALL-E" in json.dumps(requests[0]["system"])
        results = [block for message in requests[1]["messages"] if isinstance(message["content"], list)
                   for block in message["content"] if block["type"] == "tool_result"]
        assert any("source_url" in json.dumps(block) for block in results)
        assert any("Linux" in json.dumps(block) and "Exit code: 0" in json.dumps(block) for block in results)
        assert any("自动审查未批准" in json.dumps(block, ensure_ascii=False) for block in results)
        assert len(reviews) == 1 and "camera-bench.test" in json.dumps(reviews[0]["messages"])
        status, body = request(ui, "GET", f"{CONVERSATIONS_PATH}/{chat_id}", headers=headers, timeout=15)
        assert status == 200
        assert json.loads(body)["conversation"]["messages"][-1]["content"] == "相机手册已找到。"
        assert "gateway_offline" not in json.loads(body)["conversation"]
        assert request(ui, "GET", f"{CONVERSATIONS_PATH}/{chat_id}")[0] == 404
        # Change modes with the same conversation and verify its saved scope follows each launch.
        home = instance_home(agent.agent_data_dir(), key)
        workspace_id = (home / "workspace/.nanobot/workspace-id").read_text().strip()
        sessions_db = home / "sessions" / workspace_id / "sessions.sqlite3"
        session_key = f"websocket:{chat_id}"
        launcher_path = home / "launcher.json"
        assert json.loads(launcher_path.read_text())["permission_mode"] == "approve_for_me"

        def saved_access_mode():
            with closing(sqlite3.connect(sessions_db)) as database:
                mode, = database.execute("SELECT json_extract(metadata, '$.workspace_scope.access_mode') "
                                         "FROM sessions WHERE key = ?", (session_key,)).fetchone()
                return mode

        assert saved_access_mode() == "restricted"
        monkeypatch.delenv("ORBBEC_WALL_E_PERMISSION_MODE")
        follow = json.dumps({"question": "刚才是哪本手册？", "conversation_id": chat_id})
        status, body = request(ui, "POST", ANALYZE_PATH, body=follow, headers=headers, timeout=60)
        assert status == 200 and json.loads(body)["answer"] == "相机手册已找到。"
        assert json.loads(launcher_path.read_text())["permission_mode"] == "full_access"
        assert saved_access_mode() == "full"
        assert "reviewed_ssh" not in {tool["name"] for tool in requests[-1]["tools"]}
        full_result = next(block for message in requests[-1]["messages"] if isinstance(message["content"], list)
                           for block in message["content"] if block.get("tool_use_id") == "toolu_full_shell")
        assert str(outside_workspace) in json.dumps(full_result) and "OpenSSH" in json.dumps(full_result)

        monkeypatch.setenv("ORBBEC_WALL_E_PERMISSION_MODE", "approve_for_me")
        status, body = request(ui, "POST", ANALYZE_PATH, body=follow, headers=headers, timeout=60)
        assert status == 200 and json.loads(body)["answer"] == "相机手册已找到。"
        assert any("source_url" in json.dumps(m) for m in requests[-1]["messages"])
        assert saved_access_mode() == "restricted"
        launch = json.loads(launcher_path.read_text())
        assert launch["permission_mode"] == "approve_for_me"
        assert launch["env"]["SSH_AUTH_SOCK"] == "/tmp/test-ssh-agent.sock"


def test_agent_stream_reports_worker_interruptions_and_releases_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("ORBBEC_NANOBOT_PYTHON", sys.executable)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://gateway.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")

    @contextmanager
    def brain(_config_dir, **kwargs):
        def events():
            yield {"type": "delta", "text": "partial"}
            raise feedback.FeedbackError(502, "模型服务中断了回复。")
        yield events()

    monkeypatch.setattr(agent, "nanobot_stream", brain)
    with serve(UiHandler) as ui:
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        for _ in range(2):
            status, body = request(ui, "POST", ANALYZE_STREAM_PATH, body='{"question":"test"}', headers=headers)
            assert status == 200
            first, last = [json.loads(line) for line in body.splitlines()]
            assert first == {"type": "delta", "text": "partial"}
            assert last["type"] == "error" and last["error"]


def test_saved_agent_resumes_old_and_new_conversations_after_restart(tmp_path, monkeypatch):
    data_dir = tmp_path / "memory"
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(data_dir))
    monkeypatch.setenv("ORBBEC_NANOBOT_PYTHON", sys.executable)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://gateway.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    calls = []

    @contextmanager
    def brain(_config_dir, **kwargs):
        calls.append(kwargs)
        if kwargs["message"] == "failed turn":
            raise feedback.FeedbackError(502, "gateway error")
        yield iter([
            {"type": "delta", "text": f"answer {len(calls)}"},
            {"type": "done", "truncated": False,
             "legacy_context_sent": bool(kwargs["history"]) and kwargs["message"] != "/model"},
        ])

    monkeypatch.setattr(agent, "nanobot_stream", brain)

    def send(ui, owner, conversation_id, question):
        return request(ui, "POST", ANALYZE_STREAM_PATH, body=json.dumps({
            "conversation_id": conversation_id, "question": question,
            "history": "ignored for a saved conversation",
        }), headers={"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json", "Cookie": owner})

    # Pre-existing databases have no column for nanobot's intermediate tool messages.
    data_dir.mkdir()
    with closing(sqlite3.connect(data_dir / "conversations.sqlite3")) as database, database:
        database.execute("""
            CREATE TABLE conversation_turns (
                id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id),
                question TEXT NOT NULL, answer TEXT NOT NULL, feedback_label TEXT, model_input TEXT
            )
        """)
    with serve(UiHandler) as ui:
        owner, conversation_id = create_conversation(ui)
        with closing(sqlite3.connect(data_dir / "conversations.sqlite3")) as database, database:
            database.execute("UPDATE conversations SET title='old chat', native_offset=250 WHERE id=?", (conversation_id,))
            database.execute("INSERT INTO conversation_turns (conversation_id,question,answer) VALUES (?,?,?)",
                             (conversation_id, "remember my test device", "old device"))
        assert send(ui, owner, conversation_id, "/model")[0] == 200
        assert send(ui, owner, conversation_id, "first new question")[0] == 200
        assert send(ui, owner, conversation_id, "failed turn")[0] == 502

    server._conversation_store.cache_clear()
    with serve(UiHandler) as ui:
        path = f"{CONVERSATIONS_PATH}/{conversation_id}"
        assert request(ui, "GET", path)[0] == 404
        assert request(ui, "GET", path, headers={"Cookie": owner, "Sec-Fetch-Site": "cross-site"})[0] == 403
        status, body = request(ui, "GET", CONVERSATIONS_PATH, headers={"Cookie": owner})
        assert status == 200
        assert [item["id"] for item in json.loads(body)["conversations"]] == [conversation_id]
        assert send(ui, owner, conversation_id, "which device?")[0] == 200
        status, body = request(ui, "GET", path, headers={"Cookie": owner})
        assert status == 200
        conversation = json.loads(body)["conversation"]
        assert conversation["title"] == "old chat" and not conversation["busy"]
        assert conversation["gateway_offline"]
        assert len(conversation["messages"]) == 8
        assert conversation["messages"][-1]["content"] == "answer 4"

        # A delivery with no active HTTP request arrives through the native thread.
        native = {"messages": [*conversation["messages"][2:], {"role": "assistant", "content": "定时提醒"}],
                  "busy": False}
        monkeypatch.setattr(agent, "gateway_history", lambda *args: native)
        restored = json.loads(request(ui, "GET", path, headers={"Cookie": owner})[1])["conversation"]
        assert restored["messages"] == [*conversation["messages"], {"role": "assistant", "content": "定时提醒"}]
        assert "gateway_offline" not in restored
    assert calls[1]["history"] == [
        {"role": "user", "content": "remember my test device"}, {"role": "assistant", "content": "old device"},
    ]
    assert calls[-1]["history"] == [] and calls[-1]["chat_id"] == conversation_id


def test_database_path_prefers_checkout_and_preserves_legacy_data(tmp_path, monkeypatch):
    checkout = tmp_path / "checkout"
    state_dir = tmp_path / "state"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(feedback, "CHECKOUT_ROOT", checkout)
    monkeypatch.setenv("XDG_STATE_HOME", str(state_dir))
    monkeypatch.delenv("ORBBEC_FEEDBACK_DATABASE", raising=False)

    target = checkout / "feedback.sqlite3"
    assert feedback.default_database() == target

    legacy = state_dir / "orbbec-auto-test" / "feedback.sqlite3"
    init_database(legacy)
    assert feedback.default_database() == legacy

    init_database(target)
    assert feedback.default_database() == target

    configured = tmp_path / "custom.sqlite3"
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(configured))
    assert feedback.default_database() == configured


def test_ui_submits_to_separate_receiver_and_retries_without_duplicate(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    content = {"request_id": "a" * 32, "title": " ", "suggestion": "增加保存选项\n保留原设置"}
    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", f"http://127.0.0.1:{receiver}")
        assert b'href="/feedback"' in request(ui, "GET", "/")[1]
        public_form = request(receiver, "GET", "/feedback")[1]
        assert b"data-auto-ssh" not in public_form
        assert request(ui, "GET", "/feedback")[1] == public_form.replace(b"<body>", b"<body data-auto-ssh>", 1)
        status, stylesheet = request(receiver, "GET", "/static/feedback.css")
        assert status == 200 and stylesheet
        assert request(ui, "GET", "/static/feedback.css") == (200, stylesheet)
        assert request(receiver, "GET", "/api/runs")[0] == 404
        assert request(receiver, "GET", SUBMIT_PATH)[0] == 404

        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{ui}"}
        for _ in range(2):
            status, response = request(ui, "POST", SUBMIT_PATH, body=json.dumps(content), headers=headers)
            assert status == 201
            assert json.loads(response) == {"id": 1, "category": DEFAULT_CATEGORY}

        issue = {**content, "category": "test_issue", "title": "工具优化"}
        assert request(ui, "POST", TEST_ISSUE_PATH, body=json.dumps(issue), headers=headers)[0] == 409
        issue.update(request_id="c" * 32, title="", suggestion="测试启动时无图像")
        status, response = request(ui, "POST", TEST_ISSUE_PATH, body=json.dumps(issue), headers=headers)
        assert status == 201
        assert json.loads(response) == {"id": 2, "category": "test_issue"}

        issue.update(request_id="e" * 32, title="仅填写标题", suggestion=" \n")
        assert request(ui, "POST", TEST_ISSUE_PATH, body=json.dumps(issue), headers=headers)[0] == 201

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT title, suggestion, category FROM feedback ORDER BY id").fetchall() == [
            ("工具优化", "增加保存选项\n保留原设置", DEFAULT_CATEGORY),
            ("测试问题", "测试启动时无图像", "test_issue"),
            ("仅填写标题", "", "test_issue"),
        ]


def test_submission_validation_and_unavailable_receiver(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    data = json.dumps({"request_id": "b" * 32, "suggestion": "建议内容"})
    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        headers = {"Content-Type": "application/json"}
        assert request(ui, "POST", SUBMIT_PATH, body=data, headers=headers)[0] == 403
        headers["Origin"] = "http://unrelated.example"
        assert request(receiver, "POST", SUBMIT_PATH, body=data, headers=headers)[0] == 403
        headers["Origin"] = f"http://127.0.0.1:{receiver}"
        assert request(receiver, "POST", SUBMIT_PATH, body=b"x" * (MAX_BYTES + 1), headers=headers)[0] == 413
        for invalid in ("{", json.dumps({"request_id": "b" * 32, "suggestion": "x" * 1501}),
                        json.dumps({"request_id": "b" * 32, "suggestion": "\ud800"}),
                        json.dumps({"request_id": "b" * 32, "suggestion": "建议内容", "category": []})):
            assert request(receiver, "POST", SUBMIT_PATH, body=invalid, headers=headers)[0] == 400

        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", f"http://127.0.0.1:{receiver}/run")
        headers["Origin"] = f"http://127.0.0.1:{ui}"
        assert request(ui, "POST", SUBMIT_PATH, body=data, headers=headers)[0] == 503


def test_inbox_reads_local_database_in_pages_and_keeps_receiver_submit_only(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(database))
    with serve(UiHandler) as ui:
        assert json.loads(request(ui, "GET", "/api/config")[1])["feedback_inbox_available"] is False
        assert request(ui, "GET", INBOX_PATH)[0] == 404

        init_database(database)
        assert json.loads(request(ui, "GET", "/api/config")[1])["feedback_inbox_available"] is True
        assert json.loads(request(ui, "GET", INBOX_PATH)[1]) == {"entries": [], "next_before": None}

        total = INBOX_PAGE_SIZE + 2
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.executemany(
                "INSERT INTO feedback (request_id, title, suggestion) VALUES (?, ?, ?)",
                ((f"{index:032x}", "优化建议", "建议正文\n保留换行") for index in range(total)),
            )

        status, payload = request(ui, "GET", INBOX_PATH, headers={"Sec-Fetch-Site": "same-origin"})
        assert status == 200
        page = json.loads(payload)
        assert [entry["id"] for entry in page["entries"]] == list(range(total, 2, -1))
        assert page["entries"][0]["suggestion"] == "建议正文\n保留换行"
        assert "request_id" not in page["entries"][0]
        next_page = json.loads(request(ui, "GET", f"{INBOX_PATH}?before={page['next_before']}")[1])
        assert [entry["id"] for entry in next_page["entries"]] == [2, 1]
        assert next_page["next_before"] is None
        assert request(ui, "GET", f"{INBOX_PATH}?before={2**63}")[0] == 400

        assert request(ui, "GET", INBOX_PATH, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
        assert request(ui, "GET", INBOX_PATH, headers={"Host": "feedback.example"})[0] == 403
        with serve(partial(FeedbackHandler, database=database)) as receiver:
            assert request(receiver, "GET", INBOX_PATH)[0] == 404


def test_existing_database_keeps_feedback_and_adds_default_category(tmp_path):
    database = tmp_path / "feedback.sqlite3"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("""
            CREATE TABLE feedback (
                id INTEGER PRIMARY KEY,
                request_id TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                suggestion TEXT NOT NULL,
                received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            )
        """)
        connection.execute("INSERT INTO feedback (id, request_id, title, suggestion) VALUES (?, ?, ?, ?)",
                           (12, "a" * 32, "原有标题", "原有反馈"))

    entries = list(list_feedback(database))
    assert entries[0]["category"] == DEFAULT_CATEGORY
    init_database(database)
    init_database(database)
    assert list(list_feedback(database)) == entries
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT id, category FROM feedback").fetchall() == [(12, DEFAULT_CATEGORY)]


def test_legacy_workflow_history_readable_after_manual_writes_retire(tmp_path, monkeypatch):
    path = tmp_path / "legacy.sqlite3"
    init_database(path)
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(path))
    receipt = save_submission(path, feedback.FeedbackSubmission("c" * 32, "测试异常", "无数据", "test_issue"))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE feedback_workflow_events (feedback_id INTEGER, revision INTEGER,
                      status TEXT, note TEXT, created_at TEXT)""")
        db.execute("INSERT INTO feedback_workflow_events VALUES (?, 1, 'blocked', '等待测试机', '2020-01-03T00:00:00Z')",
                   (receipt,))
    route = f"{INBOX_PATH}/{receipt}/workflow"
    with serve(UiHandler) as ui:
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        status, payload = request(ui, "GET", route)
        assert status == 200
        flow = json.loads(payload)
        assert flow["status"] == "blocked"
        assert flow["events"][-1] == {"status": "blocked", "note": "等待测试机", "created_at": "2020-01-03T00:00:00Z"}
        assert request(ui, "GET", route, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
        change = json.dumps({"expected_revision": 1, "status": "in_progress", "note": "重新处理"})
        assert request(ui, "POST", route, body=change, headers=headers)[0] == 410
        assert json.loads(request(ui, "GET", route)[1]) == flow


def test_capture_and_attach_historical_diagnostics_with_private_download(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(database))
    run_id = "20261201_103000_functional"
    directory = tmp_path / "runs" / run_id
    directory.mkdir(parents=True)
    monkeypatch.setattr(server, "UI_RESULTS_ROOT", directory.parent)
    outdated_setup = str(tmp_path / "old" / "setup.bash")
    for file, contents in {
        "ui_request.json": {"mode": "functional", "request": {
            "ros_version": "2", "launch_file": "gemini.launch.py", "stream_options": {"depth": "true"},
            "camera_setup": outdated_setup,
            "launch_args": "depth_fps:=30\napi_token:=dummy-launch-secret",
        }},
        "ui_status.json": {"status": "failed", "exit_code": 1},
        "result.json": {"status": "failed", "environment": {"camera": {
            "camera_model": "Gemini", "firmware_version": "1.2.3", "serial_number": "HISTORICAL",
        }}},
    }.items():
        (directory / file).write_text(json.dumps(contents), encoding="utf-8")
    (directory / "summary.md").write_text("Camera did not stream", encoding="utf-8")
    (directory / "ui_stdout.log").write_text("Authorization: Bearer dummy-log-secret\nstream timeout", encoding="utf-8")

    sysfs = tmp_path / "usb"
    camera = sysfs / "1-2"
    camera.mkdir(parents=True)
    for file, value in {"idVendor": "2bc5", "idProduct": "066b", "serial": "USB-SERIAL", "speed": "5000"}.items():
        (camera / file).write_text(value, encoding="utf-8")
    monkeypatch.setattr(feedback_diagnostics, "USB_DEVICES", sysfs)
    driver_setup = tmp_path / "setup.bash"
    driver_setup.touch()
    monkeypatch.setattr(feedback_diagnostics, "setup_defaults", lambda: {
        "2": {"ros_setup": "", "driver_setup": str(driver_setup)},
    })
    monkeypatch.setattr(server, "_diagnostic_camera_query", lambda payload: {
        "devices": [{"serial": "LIVE", "firmware_version": "2.0", "ignored": "unneeded"}],
        "output": "raw driver output should not transfer",
    })

    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", f"http://127.0.0.1:{receiver}")
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        assert request(receiver, "GET", CAPTURE_PATH)[0] == 404
        assert request(ui, "GET", CAPTURE_PATH, headers={"Host": "test.example"})[0] == 403
        assert request(ui, "POST", CAPTURE_PATH, body="{}")[0] == 403
        assert json.loads(request(ui, "GET", CAPTURE_PATH)[1])["runs"][0]["run_id"] == run_id
        invalid = json.dumps({"run_id": "../outside"})
        assert request(ui, "POST", CAPTURE_PATH, body=invalid, headers=headers)[0] == 400

        source = {"run_id": run_id}
        status, response = request(ui, "POST", CAPTURE_PATH, body=json.dumps(source), headers=headers)
        assert status == 200
        assert "log_tail" not in json.loads(response)["evidence"]
        source["include_log"] = True
        status, response = request(ui, "POST", CAPTURE_PATH, body=json.dumps(source), headers=headers)
        assert status == 200
        diagnostics = json.loads(response)
        assert diagnostics["scenario"]["parameters"]["launch_file"] == "gemini.launch.py"
        assert diagnostics["scenario"]["parameters"]["camera_setup"] == outdated_setup
        assert diagnostics["devices"]["ros2_probe"]["camera_setup"] == str(driver_setup)
        assert diagnostics["scenario"]["exit_code"] == 1
        assert diagnostics["devices"]["usb"][0]["speed_mbps"] == "5000"
        assert diagnostics["devices"]["ros2"][0] == {"serial": "LIVE", "firmware_version": "2.0"}
        assert diagnostics["evidence"]["recorded_cameras"][0]["serial_number"] == "HISTORICAL"
        assert b"stream timeout" in response and b"dummy-" not in response
        assert b"raw driver output should not transfer" not in response

        entry = {"request_id": "c" * 32, "category": "test_issue", "suggestion": "图像流超时",
                 "diagnostics": diagnostics}
        for _ in range(2):
            status, response = request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(entry), headers=headers)
            assert status == 201
            assert json.loads(response) == {"id": 1, "category": "test_issue", "has_diagnostics": True}
        entry["diagnostics"] = {**diagnostics, "new_value": "changed"}
        assert request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(entry), headers=headers)[0] == 409
        assert request(ui, "POST", SUBMIT_PATH, body=json.dumps(entry), headers=headers)[0] == 400

        records = json.loads(request(ui, "GET", INBOX_PATH)[1])["entries"]
        assert len(records) == 1 and records[0]["has_diagnostics"] and "diagnostics" not in records[0]
        export = f"{INBOX_PATH}/1/diagnostics"
        assert request(receiver, "GET", export)[0] == 404
        assert request(ui, "GET", export, headers={"Host": "test.example"})[0] == 403
        assert json.loads(request(ui, "GET", export)[1])["diagnostics"] == diagnostics


def test_test_issue_preserves_summary_and_only_saves_ssh_connection_fields(tmp_path, monkeypatch):
    from urllib.parse import urlencode

    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(database))
    run_id = "20261201_103000_functional"
    run = tmp_path / "runs" / run_id
    run.mkdir(parents=True)
    monkeypatch.setattr(server, "UI_RESULTS_ROOT", run.parent)
    (run / "ui_request.json").write_text('{"mode":"functional"}', encoding="utf-8")
    (run / "ui_status.json").write_text('{"status":"failed"}', encoding="utf-8")
    markdown = "\ufeff# 测试报告\r\n\r\n" + "a" * 70_000
    (run / "summary.md").write_bytes(markdown.encode("utf-8"))
    (run / "iteration_01").mkdir()
    (run / "iteration_01" / "summary.md").write_text("# 本轮报告", encoding="utf-8")
    (run / "iteration_02").mkdir()
    (run / "iteration_02" / "summary.md").symlink_to(run / "ui_request.json")
    # Only summary.md files inside the selected run can be fetched.
    (tmp_path / "summary.md").write_text("hidden", encoding="utf-8")
    (run / "outside").mkdir()
    (run / "outside" / "summary.md").symlink_to(tmp_path / "summary.md")
    monkeypatch.setattr(server, "local_ssh_info", lambda: {"host": "test-machine", "username": "tester", "port": 2222})

    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        monkeypatch.delenv("ORBBEC_FEEDBACK_URL", raising=False)
        monkeypatch.setattr(feedback, "DEFAULT_FEEDBACK_URL", f"http://127.0.0.1:{receiver}")
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        assert request(receiver, "GET", SSH_INFO_PATH)[0] == 404
        assert request(ui, "GET", SSH_INFO_PATH, headers={"Host": "example.test"})[0] == 403
        ssh = json.loads(request(ui, "GET", SSH_INFO_PATH)[1])
        assert ssh["port"] == 2222

        path = f"{TASK_SUMMARY_PATH}?{urlencode({'run_id': run_id})}"
        info = json.loads(request(ui, "GET", path)[1])
        assert info["task"]["mode"] == "functional"
        assert info["reports"] == ["summary.md", "iteration_01/summary.md"]
        assert request(ui, "GET", f"{path}&name=../summary.md")[0] == 400
        assert request(ui, "GET", f"{path}&name=iteration_02/summary.md")[0] == 404
        status, body = request(ui, "GET", f"{path}&name=summary.md")
        assert status == 200
        report = json.loads(body)
        assert report["content"] == markdown

        details = {"schema_version": 2, "ssh": {**ssh, "password": "dummy-password"},
                   "summary": report, "task": info["task"]}
        payload = {"request_id": "d" * 32, "category": "test_issue", "suggestion": "测试失败",
                   "diagnostics": details}
        status, body = request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(payload), headers=headers)
        assert status == 201 and json.loads(body)["has_diagnostics"]
        exported = f"{INBOX_PATH}/1"
        status, body = request(ui, "GET", f"{exported}/diagnostics")
        assert status == 200
        assert json.loads(body)["diagnostics"]["ssh"] == ssh
        assert request(ui, "GET", f"{exported}/summary.md") == (200, markdown.encode("utf-8"))
        assert request(receiver, "GET", f"{exported}/summary.md")[0] == 404

        details["summary"]["content"] = "a" * (SUMMARY_MAX_BYTES + 1)
        assert request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(payload), headers=headers)[0] == 413
