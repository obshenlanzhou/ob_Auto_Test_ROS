from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPSConnection
import json
import shutil
import ssl
import subprocess
from types import SimpleNamespace

import pytest

from orbbec_camera_auto_test_ui import agent
from orbbec_camera_auto_test_ui.customer_portal import CUSTOMER_COOKIE, PANEL_PATH

from test_customer_portal import listener, open_session


ORIGIN = "http://127.0.0.1:8000"


def request(port, method, path, *, origin=ORIGIN, token=None, body=None, headers=None, tls=None):
    outgoing = {"Host": "wall-e.example", **(headers or {})}
    if origin is not None:
        outgoing["Origin"] = origin
    if token is not None:
        outgoing["Authorization"] = f"Bearer {token}"
    if body is not None:
        outgoing.setdefault("Content-Type", "application/json")
    connection = HTTPSConnection("127.0.0.1", port, timeout=4, context=tls) if tls else HTTPConnection(
        "127.0.0.1", port, timeout=4,
    )
    with closing(connection):
        connection.request(method, path, None if body is None else json.dumps(body).encode(), outgoing)
        with closing(connection.getresponse()) as response:
            return response.status, response.read(), response.headers


@pytest.fixture(autouse=True)
def model_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://model.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-only")


def test_panel_cors_is_limited_to_loopback_origin_route_method_and_headers(tmp_path):
    with listener(tmp_path, enabled=True) as port:
        path = f"{PANEL_PATH}/conversations"
        preflight = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization, content-type"}
        status, body, headers = request(port, "OPTIONS", path, headers=preflight)
        assert status == 204 and not body
        assert headers["Access-Control-Allow-Origin"] == ORIGIN
        assert headers["Access-Control-Allow-Methods"] == "GET" and headers["Vary"] == "Origin"
        assert headers["Access-Control-Allow-Credentials"] is None
        for origin in (None, "null", "https://other.example", "http://127.0.0.1.example:8000",
                       "http://localhost:65536", "https://localhost/", "http://localhost@127.0.0.1"):
            status, _, headers = request(port, "OPTIONS", path, origin=origin, headers=preflight)
            assert status == 403 and headers["Access-Control-Allow-Origin"] is None
        for blocked in ("/api/agent/session", "/api/agent/control/connect", f"{PANEL_PATH}/control/release", "/api/feedback"):
            status, _, headers = request(port, "OPTIONS", blocked, headers=preflight)
            assert status == 404 and headers["Access-Control-Allow-Origin"] is None
        for override in ({"Access-Control-Request-Method": "PATCH"}, {"Access-Control-Request-Headers": "authorization, cookie"}):
            status, _, headers = request(port, "OPTIONS", path, headers={**preflight, **override})
            assert status in (403, 404) and headers["Access-Control-Allow-Origin"] is None


def test_http_panel_bearer_provides_chat_and_isolated_history(tmp_path, monkeypatch):
    @contextmanager
    def model(_config_dir, **kwargs):
        assert not kwargs.get("control_context") and kwargs["feedback"] is None
        yield iter([{"type": "delta", "text": "回复"}, {"type": "done", "truncated": False}])

    monkeypatch.setattr(agent, "nanobot_stream", model)
    with listener(tmp_path, enabled=True) as port:
        session, chats = f"{PANEL_PATH}/session", f"{PANEL_PATH}/conversations"
        status, raw, headers = request(port, "POST", session, body={})
        data = json.loads(raw)
        assert status == 200 and data["ready"] and data["token"].startswith("p1.") and "ssh_control" not in data
        assert headers["Set-Cookie"] is None and headers["Cache-Control"] == "no-store"
        token = data["token"]
        status, raw, _ = request(port, "POST", chats, token=token, body={})
        assert status == 201
        chat = json.loads(raw)["conversation"]["id"]
        status, data, headers = request(port, "POST", f"{PANEL_PATH}/analyze/stream", token=token,
                                        body={"conversation_id": chat, "question": "测试"})
        assert status == 200 and headers["Access-Control-Allow-Origin"] == ORIGIN
        assert [json.loads(line) for line in data.splitlines()] == [
            {"type": "delta", "text": "回复"}, {"type": "done", "truncated": False},
        ]
        status, raw, _ = request(port, "POST", session, token=token, body={})
        assert status == 200
        renewed = json.loads(raw)["token"]
        assert request(port, "GET", f"{chats}/{chat}", token=renewed)[0] == 200
        status, _, headers = request(port, "GET", chats, token=token, origin="http://localhost:8000")
        assert status == 401 and headers["Access-Control-Allow-Origin"] == "http://localhost:8000"

        legacy = open_session(port)
        assert request(port, "GET", chats, headers={"Cookie": legacy})[0] == 401
        assert request(port, "POST", session, token=legacy.split("=", 1)[1], body={})[0] == 401
        assert request(port, "GET", "/api/agent/conversations", origin=None, headers={"Cookie": f"{CUSTOMER_COOKIE}={token}"})[0] == 401
        assert request(port, "GET", f"{PANEL_PATH}/control/status", token=token)[0] == 404
        assert request(port, "POST", f"{PANEL_PATH}/control/connect", token=token, body={"password": "ignored"})[0] == 404


def test_https_panel_keeps_the_ssh_gate_and_cannot_receive_plain_http_tokens(tmp_path, monkeypatch):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("TLS integration requires openssl")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj",
                    "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", str(key), "-out", str(cert)],
                   check=True, capture_output=True)
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert, key)
    client_tls = ssl.create_default_context(cafile=str(cert))
    bound = set()
    proposal = {"id": "a" * 32, "device": "测试机", "label": "查看系统状态"}

    class Control:
        def status(self, owner, *, verify=False):
            return {"device": {"label": "测试机"} if owner in bound else None}

        def bind(self, owner, peer, code):
            assert peer == "127.0.0.1" and code == "b" * 43
            bound.add(owner)
            return self.status(owner)

        def access(self, owner):
            return SimpleNamespace(actions={"system_status": "查看系统状态"}) if owner in bound else None

        def propose(self, access, chat, action):
            assert action in access.actions
            return proposal

        def resolve(self, owner, conversation_id, proposal_id, *, approve):
            assert owner in bound and proposal_id == proposal["id"]
            return {"exit_code": 0, "output": "Linux", "truncated": False} if approve else {"dismissed": True}

    @contextmanager
    def model(_config_dir, **kwargs):
        assert "system_status" in kwargs["control_context"]
        yield iter([{"type": "delta", "text": "诊断。\n[[wall-e-control:system_status]]"},
                    {"type": "done", "truncated": False}])

    monkeypatch.setattr(agent, "nanobot_stream", model)
    control = Control()
    with listener(tmp_path, enabled=True, remote_control=control) as plain, listener(
        tmp_path, enabled=True, tls=server_tls, remote_control=control,
    ) as secure:
        session, chats = f"{PANEL_PATH}/session", f"{PANEL_PATH}/conversations"
        plain_token = json.loads(request(plain, "POST", session, body={})[1])["token"]
        assert request(secure, "GET", chats, token=plain_token, tls=client_tls)[0] == 401
        assert request(secure, "POST", session, token=plain_token, body={}, tls=client_tls)[0] == 401
        status, data, _ = request(secure, "POST", session, body={}, tls=client_tls)
        session_data = json.loads(data)
        assert status == 200 and session_data["ssh_control"] == {"device": None}
        token = session_data["token"]
        assert request(plain, "GET", chats, token=token)[0] == 401
        assert request(secure, "POST", f"{PANEL_PATH}/control/bind", token=token, body={"code": "b" * 43},
                       tls=client_tls)[0] == 200
        assert request(secure, "GET", f"{PANEL_PATH}/control/status", token=token, tls=client_tls,
                       headers={"Forwarded": "for=127.0.0.1"})[0] == 404
        chat = json.loads(request(secure, "POST", chats, token=token, body={}, tls=client_tls)[1])["conversation"]["id"]
        status, reply, _ = request(secure, "POST", f"{PANEL_PATH}/analyze/stream", token=token, tls=client_tls,
                                   body={"conversation_id": chat, "question": "诊断"})
        assert status == 200 and json.loads(reply.splitlines()[-1])["ssh_proposal"] == proposal
        approve = {"conversation_id": chat, "proposal_id": proposal["id"]}
        for verb in ("approve", "dismiss"):
            assert request(secure, "POST", f"{PANEL_PATH}/control/{verb}", token=token, body=approve, tls=client_tls)[0] == 200
