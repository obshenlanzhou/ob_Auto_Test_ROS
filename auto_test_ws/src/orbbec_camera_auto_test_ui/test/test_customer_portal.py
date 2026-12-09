from contextlib import closing, contextmanager
import base64
from functools import partial
from http.client import HTTPConnection, HTTPSConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import ssl
import subprocess
from tempfile import TemporaryDirectory
import threading

import pytest

from orbbec_camera_auto_test_ui import agent
from orbbec_camera_auto_test_ui.agent import ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, PET_SPRITE_PATH
from orbbec_camera_auto_test_ui.customer_portal import PORTAL_FILES, SESSION_PATH
from orbbec_camera_auto_test_ui.feedback_server import FeedbackHandler


@contextmanager
def listener(directory, *, enabled, tls=None, remote_control=None):
    handler = partial(FeedbackHandler, database=directory / "feedback.sqlite3", wall_e=enabled,
                      remote_control=remote_control)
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


def request(port, method, path, *, cookie="", payload=None, origin="http://walle.example", site=None, tls=None):
    # Customers access the network name, unlike the existing loopback-only operator UI.
    headers = {"Host": "walle.example"}
    body = None
    if cookie:
        headers["Cookie"] = cookie
    if site is not None:
        headers["Sec-Fetch-Site"] = site
    if method == "POST":
        body = json.dumps(payload or {}).encode()
        headers["Content-Type"] = "application/json"
        if origin is not None:
            headers["Origin"] = origin
    client = (HTTPSConnection("127.0.0.1", port, timeout=5, context=tls) if tls is not None
              else HTTPConnection("127.0.0.1", port, timeout=5))
    with closing(client) as connection:
        connection.request(method, path, body, headers)
        with closing(connection.getresponse()) as response:
            return response.status, response.read(), response.getheader("Set-Cookie", "")


@pytest.fixture
def portal(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ORBBEC_AGENT_PORTAL_URL", "http://walle.example")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://models.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    with listener(tmp_path, enabled=True) as port:
        yield port


def open_session(port, previous=""):
    status, data, cookie = request(port, "POST", SESSION_PATH, cookie=previous)
    assert status == 200 and json.loads(data)["ready"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Path=/api/agent" in cookie
    return cookie.split(";", 1)[0]


def test_customer_surface_is_opt_in_and_only_serves_chat_assets(portal, tmp_path):
    pet_stylesheet = "/static/agent-pet.css"
    pet_script = "/static/agent-pet.js"
    receipt_script = "/static/feedback-receipts.js"
    with listener(tmp_path, enabled=False) as feedback:
        assert request(feedback, "GET", "/health")[0] == 200
        for path in ("/wall-e", pet_stylesheet, pet_script, PET_SPRITE_PATH):
            assert request(feedback, "GET", path)[0] == 404
        assert request(feedback, "POST", SESSION_PATH)[0] == 404
    for asset in PORTAL_FILES:
        status, body, _ = request(portal, "GET", asset)
        assert status == 200 and body
    status, page, _ = request(portal, "GET", "/wall-e")
    assert status == 200 and pet_stylesheet.encode() in page and pet_script.encode() in page
    assert b"/static/assets/agent-avatar.webp" not in page
    assert b'id="open-local-ssh"' in page and receipt_script.encode() in page
    status, script, _ = request(portal, "GET", "/static/customer-agent.js")
    assert status == 200 and b"http://127.0.0.1:8000" in script and b"/?wall-e-ssh=1" in script
    for path in (pet_stylesheet, pet_script, receipt_script):
        assert request(portal, "GET", path)[0] == 200
    config_dir = agent.agent_config_dir()
    config_dir.mkdir()
    (config_dir / "agent-pet.webp").write_bytes(b"local sprite")
    status, sprite, _ = request(portal, "GET", PET_SPRITE_PATH)
    bundled_sprite = Path(agent.__file__).with_name("static") / "assets" / "agent-pet.webp"
    assert status == 200 and sprite == bundled_sprite.read_bytes()
    for path in ("/api/config", "/api/feedback/inbox", "/static/app.js", "/"):
        assert request(portal, "GET", path)[0] == 404
    for path in ("/api/run", "/api/devices", "/api/agent/analyze", "/api/agent/login", "/api/agent/logout"):
        assert request(portal, "POST", path)[0] == 404
    assert request(portal, "GET", CONVERSATIONS_PATH)[0] == 401
    for origin in (None, "http://another.example"):
        assert request(portal, "POST", SESSION_PATH, origin=origin)[0] == 403
    assert request(portal, "POST", SESSION_PATH, site="cross-site")[0] == 403
    status, _, cookie = request(portal, "POST", SESSION_PATH, origin="https://walle.example")
    assert status == 200 and "; Secure" in cookie
    assert not (tmp_path / "state").exists()
    assert request(portal, "GET", CONVERSATIONS_PATH)[0] == 401


def test_customer_chats_are_scoped_to_the_server_issued_session(portal, monkeypatch):
    observed = []

    @contextmanager
    def model(_config_dir, **kwargs):
        observed.append(kwargs)
        yield iter([{"type": "delta", "text": "相机手册"}, {"type": "done", "truncated": False}])

    monkeypatch.setattr(agent, "nanobot_stream", model)
    first, second = open_session(portal), open_session(portal)
    status, data, _ = request(portal, "POST", CONVERSATIONS_PATH, cookie=first)
    assert status == 201
    chat = json.loads(data)["conversation"]["id"]
    path = f"{CONVERSATIONS_PATH}/{chat}"
    message = {"question": "/orbbec-camera-use 如何查手册？", "conversation_id": chat}
    assert request(portal, "GET", path, cookie=second)[0] == 404
    assert request(portal, "POST", ANALYZE_STREAM_PATH, cookie=second, payload=message)[0] == 404
    assert request(portal, "GET", path, cookie=first, site="same-site")[0] == 403
    assert request(portal, "POST", ANALYZE_STREAM_PATH, cookie=first, payload={"question": "test"})[0] == 400
    assert request(portal, "POST", ANALYZE_STREAM_PATH, cookie=first, payload={**message, "feedback_id": 1})[0] == 403
    for command in ("/restart", "!help", "/model non-configured", "/trigger", "/dream", "/dream-log", "/dream-restore"):
        assert request(portal, "POST", ANALYZE_STREAM_PATH, cookie=first,
                       payload={**message, "question": command})[0] == 403
    assert not observed
    status, body, _ = request(portal, "POST", ANALYZE_STREAM_PATH, cookie=first, payload=message)
    assert status == 200 and [json.loads(line)["type"] for line in body.splitlines()] == ["delta", "done"]
    assert len(observed) == 1 and observed[0]["owner_key"].startswith("customer-")
    assert observed[0]["data_dir"] == agent.agent_data_dir() / "customers"
    assert observed[0]["feedback"] is None
    status, data, _ = request(portal, "GET", path, cookie=first)
    assert status == 200
    assert json.loads(data)["conversation"]["messages"][-1] == {"role": "assistant", "content": "相机手册"}
    (agent.agent_config_dir() / "nanobot.json").write_text(json.dumps({
        "agents": {"defaults": {"modelPreset": "camera"}},
        "modelPresets": {"camera": {"provider": "custom", "model": "test"}},
    }))
    status, _, _ = request(portal, "POST", ANALYZE_STREAM_PATH, cookie=first,
                           payload={**message, "question": "/model camera"})
    assert status == 200 and observed[-1]["message"] == "/model camera"
    assert request(portal, "GET", CONVERSATIONS_PATH, cookie=second)[1] == b'{"conversations": []}'
    renewed = open_session(portal, previous=first)
    assert request(portal, "GET", path, cookie=renewed)[0] == 200
    assert request(portal, "GET", path, cookie=open_session(portal))[0] == 404
    # A body supplied by the client never selects an owner, even if copied from a saved browser.
    _, _, cookie = request(portal, "POST", SESSION_PATH, payload={"key": first, "owner": observed[0]["owner_key"]})
    assert request(portal, "GET", path, cookie=cookie.split(";", 1)[0])[0] == 404


def test_client_authorizes_server_control_and_revokes_pending_actions(tmp_path, monkeypatch):
    from orbbec_camera_auto_test_ui import server, wall_e_control_client, wall_e_control_server
    from orbbec_camera_auto_test_ui.feedback import FeedbackError
    from orbbec_camera_auto_test_ui.wall_e_control_protocol import CLIENT_CONTROL_PATH, CONTROL_FRAGMENT, CONTROL_PATH
    from test_feedback import request as local_request, serve

    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("openssl is needed for the TLS control integration test")
    cert, key = tmp_path / "tls.pem", tmp_path / "tls.key"
    subprocess.run(
        [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=localhost",
         "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", str(key), "-out", str(cert)],
        check=True, capture_output=True,
    )
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert, key)
    client_tls = ssl.create_default_context(cafile=str(cert))
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://models.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-only")
    monkeypatch.delenv("ORBBEC_WALL_E_CLIENT_CAMERA_SERVICE", raising=False)
    remote_control = wall_e_control_server.RemoteControl()
    executed, prompts, ssh_connections = [], [], []
    password = "test-ssh-password"
    public_key = "ssh-ed25519 " + base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0 " + b"p" * 32).decode()

    class Connection:
        active = True

        def exchange(self, operation, token, action=None):
            assert self.active
            if operation == "run":
                executed.append(action)
            command = f"wall-e-control {operation} {token}" + (f" {action}" if action else "")
            result = wall_e_control_client._query_gate(command)
            if not result["ok"]:
                raise FeedbackError(result["status"], result["error"])
            return result

        def is_active(self):
            return self.active

        def close(self):
            self.active = False

    def connect(endpoint, secret, _host_keys):
        assert endpoint.host == "127.0.0.1"
        if secret != password:
            raise FeedbackError(401, "客户机 SSH 密码认证失败。")
        connection = Connection()
        ssh_connections.append(connection)
        return connection

    @contextmanager
    def model(_config_dir, **kwargs):
        prompts.append(kwargs)
        events = [{"type": "delta", "text": "查看系统状态。"}]
        if kwargs.get("control_context"):
            events.extend([{"type": "delta", "text": "\n[[wall-e-control:"},
                           {"type": "delta", "text": "system_status]]"}])
        yield iter([*events, {"type": "done", "truncated": False}])

    monkeypatch.setattr(wall_e_control_server, "_connect_ssh", connect)
    monkeypatch.setattr(wall_e_control_client, "_host_keys", lambda: [public_key])
    monkeypatch.setattr(server, "local_ssh_info", lambda: {"host": "192.0.2.10", "port": 2222})
    monkeypatch.setattr(agent, "nanobot_stream", model)
    local = wall_e_control_client.ClientControl()
    monkeypatch.setattr(server, "CLIENT_CONTROL", local)
    with TemporaryDirectory(prefix="wall-e-gate-") as gate_dir:
        monkeypatch.setattr(wall_e_control_client, "_socket_path", lambda: Path(gate_dir) / "0123456789abcdef.sock")
        try:
            with listener(tmp_path, enabled=True, remote_control=remote_control) as plain:
                assert request(plain, "POST", f"{CONTROL_PATH}/bind", origin="https://walle.example")[0] == 404
            with listener(tmp_path, enabled=True, tls=server_tls, remote_control=remote_control) as central, serve(server.UiHandler) as ui:
                monkeypatch.setenv("ORBBEC_AGENT_PORTAL_URL", f"https://127.0.0.1:{central}/wall-e")
                status, address = local_request(ui, "GET", f"{CLIENT_CONTROL_PATH}/address")
                assert status == 200 and json.loads(address) == {"address": "127.0.0.1:2222"}
                assert local_request(ui, "GET", f"{CLIENT_CONTROL_PATH}/address", headers={"Host": "device.example"})[0] == 403
                assert not local.status()["enabled"] and not ssh_connections

                def call(path, payload=None, *, cookie="", **headers):
                    method = "GET" if payload is None else "POST"
                    status, data, header = request(central, method, path, cookie=cookie, payload=payload,
                                                   origin="https://walle.example", tls=client_tls, **headers)
                    body = ([json.loads(line) for line in data.splitlines()]
                            if path == ANALYZE_STREAM_PATH else json.loads(data))
                    return status, body, header.split(";", 1)[0]

                def toggle(enabled, *, address="127.0.0.1", secret=password, **headers):
                    body = {"enabled": enabled}
                    if enabled:
                        body.update(address=address, password=secret)
                    return local_request(ui, "POST", CLIENT_CONTROL_PATH, body=json.dumps(body),
                                         headers={"Origin": f"http://127.0.0.1:{ui}",
                                                  "Content-Type": "application/json", **headers})

                assert toggle(True, Origin="https://foreign.example")[0] == 403
                assert toggle(True, Host="device.example")[0] == 403
                assert not local.status()["enabled"]
                _, body, first = call(SESSION_PATH, {})
                assert body["ssh_control"] == {"device": None}
                _, _, second = call(SESSION_PATH, {})
                assert call(f"{CONTROL_PATH}/connect", {})[0] == 403
                assert toggle(True, address="192.0.2.10")[0] == 403
                assert toggle(True, secret="wrong")[0] == 401
                assert not ssh_connections and not local.status()["enabled"]

                status, data = toggle(True)
                assert status == 200
                code = json.loads(data)["chat_url"].split(f"#{CONTROL_FRAGMENT}=", 1)[1]
                assert call(f"{CONTROL_PATH}/bind", {"code": code}, cookie=first, site="cross-site")[0] == 403
                status, binding, _ = call(f"{CONTROL_PATH}/bind", {"code": code}, cookie=first)
                assert status == 200 and "127.0.0.1" in binding["device"]["label"]
                assert call(f"{CONTROL_PATH}/bind", {"code": code}, cookie=second)[0] == 409
                _, chat, _ = call(CONVERSATIONS_PATH, {}, cookie=first)
                chat_id = chat["conversation"]["id"]
                payload = {"conversation_id": chat_id, "question": "查看测试机系统状态"}

                def suggest():
                    status, events, _ = call(ANALYZE_STREAM_PATH, payload, cookie=first)
                    assert status == 200 and events[0] == {"type": "delta", "text": "查看系统状态。"}
                    return events[-1]["ssh_proposal"]

                proposal = suggest()
                assert proposal["label"] == "查看系统状态" and "system_status" in prompts[-1]["control_context"]
                assert code not in repr(prompts) and password not in repr(prompts) and not executed
                approval = {"conversation_id": chat_id, "proposal_id": proposal["id"]}
                assert call(f"{CONTROL_PATH}/approve", approval, cookie=second)[0] == 409
                status, result, _ = call(f"{CONTROL_PATH}/approve", approval, cookie=first)
                assert status == 200 and result["exit_code"] == 0 and "Linux" in result["output"]
                assert call(f"{CONTROL_PATH}/approve", approval, cookie=first)[0] == 409
                assert executed == ["system_status"]
                approval["proposal_id"] = suggest()["id"]
                assert toggle(False)[0] == 200
                assert len(ssh_connections) == 1 and not ssh_connections[0].is_active()
                assert call(f"{CONTROL_PATH}/approve", approval, cookie=first)[0] == 409
                assert executed == ["system_status"]
                assert call(f"{CONTROL_PATH}/status", cookie=first)[1] == {"device": None}
                assert call(ANALYZE_STREAM_PATH, payload, cookie=first)[1][-1] == {"type": "done", "truncated": False}
        finally:
            local.close()
            remote_control.close()
