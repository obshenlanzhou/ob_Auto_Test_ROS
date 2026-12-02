from contextlib import closing, contextmanager
from functools import partial
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
import threading

from orbbec_camera_auto_test_ui import agent, agent_cli, feedback
from orbbec_camera_auto_test_ui import feedback_diagnostics, server
from orbbec_camera_auto_test_ui.agent import (
    ANALYZE_PATH, ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, MAX_SUMMARY_CHARS, PET_SPRITE_PATH,
)
from orbbec_camera_auto_test_ui.feedback import (
    ATTACHED_ISSUE_PATH, CAPTURE_PATH, DEFAULT_CATEGORY, INBOX_PAGE_SIZE, INBOX_PATH, MAX_BYTES,
    SSH_INFO_PATH, SUBMIT_PATH, SUMMARY_MAX_BYTES, TASK_SUMMARY_PATH, TEST_ISSUE_PATH, list_feedback,
)
from orbbec_camera_auto_test_ui.feedback_server import FeedbackHandler, init_database, save_submission
from orbbec_camera_auto_test_ui.server import UiHandler


@contextmanager
def serve(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, method, path, *, body=None, headers=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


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


def test_agent_pet_sprite_is_only_served_to_local_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with serve(UiHandler) as ui:
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_pet_available"] is False
        assert request(ui, "GET", PET_SPRITE_PATH)[0] == 404

        sprite = tmp_path / "orbbec-auto-test" / "agent-pet.webp"
        sprite.parent.mkdir()
        sprite.write_bytes(b"local sprite")
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_pet_available"] is True
        assert request(ui, "GET", PET_SPRITE_PATH) == (200, b"local sprite")
        assert request(ui, "HEAD", PET_SPRITE_PATH) == (200, b"")

        for headers in ({"Host": "test.example"}, {"Sec-Fetch-Site": "cross-site"}):
            config = json.loads(request(ui, "GET", "/api/config", headers=headers)[1])
            assert config["agent_pet_available"] is False
            assert request(ui, "GET", PET_SPRITE_PATH, headers=headers)[0] == 404
            assert request(ui, "HEAD", PET_SPRITE_PATH, headers=headers)[0] == 404


def test_agent_analyzes_local_feedback_through_configured_gateway(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_cli, "CHECKOUT_ROOT", tmp_path)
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

    class Gateway(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, self.headers.get("Authorization"), payload))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"content": [
                {"type": "thinking", "thinking": "hidden"},
                {"type": "text", "text": "优先检查丢帧。"},
            ]}).encode())

    with serve(Gateway) as gateway, serve(UiHandler) as ui:
        assert json.loads(request(ui, "GET", "/api/config")[1])["agent_available"] is False
        config = tmp_path / "orbbec-auto-test" / "agent.json"
        config.parent.mkdir()
        legacy_skill = config.parent / "skills/orbbec-camera-use/SKILL.md"
        legacy_skill.parent.mkdir(parents=True)
        legacy_skill.write_text("---\nname: orbbec-camera-use\n---\n", encoding="utf-8")
        config.write_text(json.dumps({
            "base_url": f"http://127.0.0.1:{gateway}", "auth_token": "test-token", "model": "test-model",
        }))
        status, body = request(ui, "GET", "/api/config")
        assert status == 200 and json.loads(body)["agent_available"] is True
        assert b"test-token" not in body
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        data = json.dumps({"feedback_id": receipt})
        assert request(ui, "POST", ANALYZE_PATH, body=data, headers={
            **headers, "Origin": "http://example.test",
        })[0] == 403
        assert request(ui, "POST", ANALYZE_PATH, body="{}", headers=headers)[0] == 400
        invalid_history = json.dumps({"question": "测试", "history": [None]})
        assert request(ui, "POST", ANALYZE_PATH, body=invalid_history, headers=headers)[0] == 400
        assert request(ui, "POST", ANALYZE_PATH, body='{"feedback_id":999}', headers=headers)[0] == 404
        assert not calls
        assert request(ui, "POST", ANALYZE_PATH, body='{"question":"ROS 2?"}', headers=headers)[0] == 200
        followup = json.dumps({"feedback_id": receipt, "history": [
            {"question": "ROS 2?", "answer": "优先检查丢帧。"},
        ]})
        status, body = request(ui, "POST", ANALYZE_PATH, body=followup, headers=headers)
        assert status == 200 and json.loads(body) == {"answer": "优先检查丢帧。", "truncated": False}

    path, auth, payload = calls[0]
    assert (path, auth, payload["model"]) == ("/v1/messages", "Bearer test-token", "test-model")
    assert json.loads(payload["messages"][0]["content"]) == {"question": "ROS 2?"}
    messages = calls[1][2]["messages"]
    assert messages[:2] == [
        {"role": "user", "content": "ROS 2?"},
        {"role": "assistant", "content": "优先检查丢帧。"},
    ]
    context = json.loads(messages[-1]["content"])["feedback"]
    assert (context["id"], context["title"], context["suggestion"], context["task"]["run_id"]) == (
        receipt, "传输延迟", "检查丢帧", "latency_run",
    )
    assert "ssh" not in context and "private-test-host" not in json.dumps(context)
    assert context["summary.md"].startswith("# 测试报告\n")
    assert "报告中段已省略" in context["summary.md"]
    assert context["summary.md"].endswith("结果：丢帧")


def test_agent_stream_relays_text_before_gateway_finishes(tmp_path, monkeypatch):
    release = threading.Event()
    calls = []
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(agent_cli, "CHECKOUT_ROOT", tmp_path)

    class Gateway(BaseHTTPRequestHandler):
        def event(self, kind, **payload):
            data = json.dumps({"type": kind, **payload}, ensure_ascii=False)
            self.wfile.write(f"event: {kind}\r\ndata: {data}\r\n\r\n".encode())
            self.wfile.flush()

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, self.headers["Authorization"], self.headers["Accept"], payload))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.end_headers()
            self.event("message_start")
            self.event("content_block_start", index=0, content_block={"type": "thinking", "thinking": "private"})
            self.event("content_block_delta", index=0, delta={"type": "thinking_delta", "thinking": "private"})
            self.event("ping")
            self.event("content_block_start", index=1, content_block={"type": "text", "text": ""})
            self.event("content_block_delta", index=1, delta={"type": "text_delta", "text": "首先"})
            assert release.wait(5)
            self.event("content_block_delta", index=1, delta={"type": "text_delta", "text": "检查曝光。"})
            self.event("content_block_start", index=2, content_block={"type": "text", "text": "再检查帧率。"})
            self.event("message_delta", delta={"stop_reason": "max_tokens"})
            self.event("message_stop")

    with serve(Gateway) as gateway, serve(UiHandler) as ui:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway}")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
        monkeypatch.setenv("ANTHROPIC_MODEL", "test-model")
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        data = json.dumps({"question": "怎么排查丢帧？", "history": [{"question": "你好", "answer": "你好！"}]})
        assert request(ui, "POST", ANALYZE_STREAM_PATH, body=data, headers={
            **headers, "Origin": "http://example.test",
        })[0] == 403
        assert request(ui, "POST", ANALYZE_STREAM_PATH, body='{"feedback_id":-1}', headers=headers)[0] == 400
        try:
            with closing(HTTPConnection("127.0.0.1", ui, timeout=3)) as connection:
                connection.request("POST", ANALYZE_STREAM_PATH, data, headers)
                with closing(connection.getresponse()) as response:
                    assert response.status == 200
                    assert response.getheader("Content-Type") == "application/x-ndjson; charset=utf-8"
                    assert json.loads(response.readline()) == {"type": "delta", "text": "首先"}
                    assert request(ui, "POST", ANALYZE_PATH, body=data, headers=headers)[0] == 429
                    release.set()
                    assert [json.loads(line) for line in response] == [
                        {"type": "delta", "text": "检查曝光。"},
                        {"type": "delta", "text": "\n\n再检查帧率。"},
                        {"type": "done", "truncated": True},
                    ]
        finally:
            release.set()

    [(path, token, accept, payload)] = calls
    assert (path, token, accept) == ("/v1/messages", "Bearer test-token", "text/event-stream")
    assert payload["model"] == "test-model" and payload["stream"] is True
    assert payload["messages"][:2] == [
        {"role": "user", "content": "你好"}, {"role": "assistant", "content": "你好！"},
    ]
    assert json.loads(payload["messages"][2]["content"]) == {"question": "怎么排查丢帧？"}


def test_agent_routes_an_installed_skill_through_the_cli(tmp_path, monkeypatch):
    config = tmp_path / "orbbec-auto-test"
    checkout = tmp_path / "checkout"
    skill = checkout / ".claude/skills/orbbec-camera-use/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: orbbec-camera-use\n---\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(agent_cli, "CHECKOUT_ROOT", checkout)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://gateway.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    calls = []

    @contextmanager
    def cli(config_path, **kwargs):
        calls.append((config_path, kwargs))
        yield iter([{"type": "delta", "text": "请核对深度图话题。"}, {"type": "done", "truncated": False}])

    monkeypatch.setattr(agent, "native_agent_stream", cli)
    request_body = json.dumps({
        "question": "这个话题怎么查？",
        "history": [{"question": "相机没图", "answer": "先检查话题。"}],
    })
    with serve(UiHandler) as ui:
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        status, body = request(ui, "POST", ANALYZE_STREAM_PATH, body=request_body, headers=headers)
        assert status == 200 and [json.loads(line) for line in body.splitlines()] == [
            {"type": "delta", "text": "请核对深度图话题。"}, {"type": "done", "truncated": False},
        ]
        status, body = request(ui, "POST", ANALYZE_PATH, body=request_body, headers=headers)
        assert status == 200 and json.loads(body) == {"answer": "请核对深度图话题。", "truncated": False}
        explicit = json.dumps({"question": "/orbbec-camera-use 核对深度图话题"})
        assert request(ui, "POST", ANALYZE_PATH, body=explicit, headers=headers)[0] == 200
    assert len(calls) == 3
    for config_path, params in calls[:2]:
        assert config_path == config and params["base_url"] == "http://gateway.example"
        assert "Skill orbbec-camera-use" in params["system"]
        assert json.loads(params["message"]) == {
            "question": "这个话题怎么查？",
            "conversation": [{"role": "user", "content": "相机没图"}, {"role": "assistant", "content": "先检查话题。"}],
        }
    command, _, payload = calls[-1][1]["message"].partition(" ")
    assert command == "/orbbec-camera-use"
    assert json.loads(payload) == {"question": "核对深度图话题"}


def test_agent_stream_reports_gateway_interruptions_and_releases_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(agent_cli, "CHECKOUT_ROOT", tmp_path)

    class Gateway(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            question = json.loads(payload["messages"][-1]["content"])["question"]
            self.send_response(200)
            self.send_header("Content-Type", "application/json" if question == "non-stream" else "text/event-stream")
            self.end_headers()
            self.wfile.write(b'data: {"type":"content_block_delta","index":0,\n'
                             b'data: "delta":{"type":"text_delta","text":"partial"}}\n\n')
            if question == "error":
                self.wfile.write(b'event: error\ndata: {"error":{"message":"private upstream details"}}\n\n')

    with serve(Gateway) as gateway, serve(UiHandler) as ui:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway}")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        for question in ("error", "early-eof"):
            status, body = request(ui, "POST", ANALYZE_STREAM_PATH, body=json.dumps({"question": question}),
                                   headers=headers)
            assert status == 200
            first, last = [json.loads(line) for line in body.splitlines()]
            assert first == {"type": "delta", "text": "partial"}
            assert last["type"] == "error" and last["error"]
            assert b"private upstream details" not in body
        status, body = request(ui, "POST", ANALYZE_STREAM_PATH, body='{"question":"non-stream"}', headers=headers)
        assert status == 502 and "没有返回流式回复" in json.loads(body)["error"]


def test_saved_agent_resumes_native_conversation_after_server_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "memory"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://gateway.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    monkeypatch.setattr(agent, "native_skill_installed", lambda: True)
    calls = []

    @contextmanager
    def cli(_config_path, **kwargs):
        calls.append(kwargs)
        if json.loads(kwargs["message"])["question"] == "failed turn":
            raise feedback.FeedbackError(502, "gateway error")
        yield iter([
            {"type": "delta", "text": f"answer {len(calls)}"},
            {"type": "done", "truncated": False, "native_offset": len(calls) * 50},
        ])

    monkeypatch.setattr(agent, "native_agent_stream", cli)

    def send(ui, owner, conversation_id, question):
        return request(ui, "POST", ANALYZE_STREAM_PATH, body=json.dumps({
            "conversation_id": conversation_id, "question": question,
            "history": "ignored for a saved conversation",
        }), headers={"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json", "Cookie": owner})

    with serve(UiHandler) as ui, closing(HTTPConnection("127.0.0.1", ui, timeout=3)) as connection:
        connection.request("POST", CONVERSATIONS_PATH, "{}", {
            "Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json",
        })
        with closing(connection.getresponse()) as response:
            assert response.status == 201
            owner = response.headers["Set-Cookie"].split(";", 1)[0]
            conversation_id = json.loads(response.read())["conversation"]["id"]
        for question in ("remember my test device", "second", "third", "fourth", "fifth"):
            status, body = send(ui, owner, conversation_id, question)
            assert status == 200
            assert json.loads(body.splitlines()[-1]) == {"type": "done", "truncated": False}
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
        assert conversation["title"] == "remember my test device" and not conversation["busy"]
        messages = conversation["messages"]
        assert len(messages) == 12
        assert messages[0] == {"role": "user", "content": "remember my test device"}
        assert messages[-2:] == [
            {"role": "user", "content": "which device?"}, {"role": "assistant", "content": "answer 7"},
        ]

    assert all(call["session_id"] == conversation_id for call in calls)
    assert all(call["session_home"] == tmp_path / "memory" / "claude" for call in calls)
    assert [call["session_offset"] for call in calls] == [0, 50, 100, 150, 200, 250, 250]
    assert json.loads(calls[-1]["message"]) == {"question": "which device?"}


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
        assert request(ui, "GET", "/feedback")[1] == request(receiver, "GET", "/feedback")[1]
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

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT title, suggestion, category FROM feedback ORDER BY id").fetchall() == [
            ("工具优化", "增加保存选项\n保留原设置", DEFAULT_CATEGORY),
            ("测试问题", "测试启动时无图像", "test_issue"),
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
        for invalid in ("{", json.dumps({"request_id": "b" * 32, "suggestion": " "}),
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
