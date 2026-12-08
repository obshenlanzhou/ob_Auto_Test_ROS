from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
import shutil
import ssl
import subprocess
from types import SimpleNamespace

import pytest

from orbbec_camera_auto_test_ui import agent, customer_portal, server
from orbbec_camera_auto_test_ui.agent_portal_relay import PORTAL_API_PREFIX, PORTAL_COOKIE

from test_customer_portal import listener, open_session, request as central_request
from test_feedback import create_conversation, serve


def call(ui, path, payload=None, *, cookie="", headers=None):
    request_headers = {"Cookie": cookie, **(headers or {})}
    if payload is not None:
        request_headers.setdefault("Origin", f"http://127.0.0.1:{ui}")
        request_headers.setdefault("Content-Type", "application/json")
    with closing(HTTPConnection("127.0.0.1", ui, timeout=4)) as connection:
        connection.request("GET" if payload is None else "POST", path,
                           None if payload is None else json.dumps(payload), request_headers)
        with closing(connection.getresponse()) as response:
            return response.status, response.read(), response.getheader("Set-Cookie", "")


def test_loopback_relay_uses_only_server_issued_cookie_and_keeps_chat_histories_distinct(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://model.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-only")
    monkeypatch.setattr(server, "model_configured", lambda _: False)
    cookies_seen = []
    read_session = customer_portal._session

    def capture_cookie(request):
        cookies_seen.append(request.headers.get("Cookie", ""))
        return read_session(request)

    @contextmanager
    def model(_config_dir, **kwargs):
        assert kwargs["message"] == "检查相机。"
        assert kwargs["feedback"] is None
        yield iter([{"type": "delta", "text": "回复"}, {"type": "done", "truncated": False}])

    monkeypatch.setattr(customer_portal, "_session", capture_cookie)
    monkeypatch.setattr(agent, "nanobot_stream", model)
    with listener(tmp_path, enabled=True) as central, serve(server.UiHandler) as ui:
        portal_url = f"http://127.0.0.1:{central}/wall-e"
        monkeypatch.setenv("ORBBEC_AGENT_PORTAL_URL", portal_url)
        config = json.loads(call(ui, "/api/config")[1])
        assert not config["agent_available"] and config["agent_portal_available"]
        assert not json.loads(call(ui, "/api/config", headers={"Host": "device.example"})[1])["agent_portal_available"]

        prefix = PORTAL_API_PREFIX
        session, conversations = f"{prefix}/session", f"{prefix}/conversations"
        agent_owner, local_conversation = create_conversation(ui)
        assert call(ui, conversations, cookie=agent_owner)[0] == 401
        status, body, cookie = call(ui, session, {}, cookie=f"{agent_owner}; secret=local-only")
        assert status == 200 and json.loads(body) == {"ready": True}
        assert cookie.startswith(PORTAL_COOKIE + "=") and f"Path={prefix}" in cookie
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
        scoped = cookie.split(";", 1)[0]
        assert not cookies_seen[-1]

        assert json.loads(call(ui, conversations, cookie=scoped)[1]) == {"conversations": []}
        status, body, _ = call(ui, conversations, {}, cookie=scoped)
        assert status == 201
        hosted = json.loads(body)["conversation"]["id"]
        assert hosted != local_conversation
        assert cookies_seen[-1].startswith("orbbec_wall_e_customer=") and ";" not in cookies_seen[-1]
        direct = open_session(central)
        assert central_request(central, "GET", f"/api/agent/conversations/{hosted}", cookie=direct)[0] == 404
        assert call(ui, f"{conversations}/{local_conversation}", cookie=scoped)[0] == 404
        assert call(ui, f"/api/agent/conversations/{hosted}", cookie=agent_owner)[0] == 404

        question = {"conversation_id": hosted, "question": "检查相机。"}
        stream = f"{prefix}/analyze/stream"
        status, reply, _ = call(ui, stream, question, cookie=scoped)
        assert status == 200 and [json.loads(line) for line in reply.splitlines()] == [
            {"type": "delta", "text": "回复"}, {"type": "done", "truncated": False},
        ]
        assert json.loads(call(ui, f"{conversations}/{hosted}", cookie=scoped)[1])["conversation"]["messages"][-1] == {
            "role": "assistant", "content": "回复",
        }
        assert call(ui, stream, {**question, "feedback_id": 1}, cookie=scoped)[0] == 400
        assert call(ui, f"{prefix}/control/status", cookie=scoped)[0] == 404
        assert call(ui, f"{prefix}/control/connect", {"password": "local-only"}, cookie=scoped)[0] == 404
        assert call(ui, f"{conversations}?url=https://elsewhere.example", cookie=scoped)[0] == 400
        for headers in ({"X-Forwarded-For": "192.0.2.5"}, {"Origin": "http://elsewhere.example"}):
            assert call(ui, session, {}, cookie=scoped, headers=headers)[0] == 403
        monkeypatch.setenv("ORBBEC_AGENT_PORTAL_URL", f"http://localhost:{central}/wall-e")
        assert call(ui, conversations, cookie=scoped)[0] == 401


def test_https_relay_preserves_only_authorized_control_messages(tmp_path, monkeypatch):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("TLS integration requires openssl")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj",
                    "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", str(key), "-out", str(cert)],
                   check=True, capture_output=True)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://model.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-only")
    proposal = {"id": "a" * 32, "device": "测试机", "label": "查看系统状态"}
    resolved = []
    owners = set()

    class Control:
        def status(self, owner, *, verify=False):
            return {"device": {"label": "测试机"} if owner in owners else None}

        def bind(self, owner, peer, code):
            assert peer == "127.0.0.1" and code == "b" * 43
            owners.add(owner)
            return self.status(owner)

        def access(self, owner):
            return SimpleNamespace(actions={"system_status": "查看系统状态"}) if owner in owners else None

        def propose(self, access, chat, action):
            assert action in access.actions
            return {**proposal, "extra": "unused"}

        def resolve(self, owner, conversation_id, proposal_id, *, approve):
            assert owner in owners and proposal_id == proposal["id"]
            resolved.append((conversation_id, approve))
            return ({"exit_code": 0, "output": "Linux\n", "truncated": False, "extra": "unused"} if approve
                    else {"dismissed": True})

    @contextmanager
    def model(_config_dir, **kwargs):
        assert "system_status" in kwargs["control_context"]
        yield iter([{"type": "delta", "text": "诊断。\n[[wall-e-control:system_status]]"},
                    {"type": "done", "truncated": False}])

    monkeypatch.setattr(agent, "nanobot_stream", model)
    with listener(tmp_path, enabled=True, tls=tls, remote_control=Control()) as central, serve(server.UiHandler) as ui:
        monkeypatch.setenv("ORBBEC_AGENT_PORTAL_URL", f"https://127.0.0.1:{central}/wall-e")
        prefix = PORTAL_API_PREFIX
        status, body, cookie = call(ui, f"{prefix}/session", {})
        assert status == 200 and json.loads(body)["ssh_control"] == {"device": None}
        scoped = cookie.split(";", 1)[0]
        assert call(ui, f"{prefix}/control/bind", {"code": "b" * 43}, cookie=scoped)[0] == 200
        assert json.loads(call(ui, f"{prefix}/control/status", cookie=scoped)[1]) == {"device": {"label": "测试机"}}
        chat = json.loads(call(ui, f"{prefix}/conversations", {}, cookie=scoped)[1])["conversation"]["id"]
        status, body, _ = call(ui, f"{prefix}/analyze/stream", {"question": "状态", "conversation_id": chat}, cookie=scoped)
        assert status == 200 and json.loads(body.splitlines()[-1])["ssh_proposal"] == proposal
        body = {"conversation_id": chat, "proposal_id": proposal["id"]}
        for operation, approve in (("approve", True), ("dismiss", False)):
            status, result, _ = call(ui, f"{prefix}/control/{operation}", body, cookie=scoped)
            assert status == 200 and "extra" not in json.loads(result)
            assert resolved[-1] == (chat, approve)
