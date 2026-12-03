from contextlib import closing, contextmanager
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import threading

import pytest

from orbbec_camera_auto_test_ui import agent
from orbbec_camera_auto_test_ui.agent import ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, PET_SPRITE_PATH
from orbbec_camera_auto_test_ui.customer_portal import PORTAL_FILES, SESSION_PATH
from orbbec_camera_auto_test_ui.feedback_server import FeedbackHandler


@contextmanager
def listener(directory, *, enabled):
    handler = partial(FeedbackHandler, database=directory / "feedback.sqlite3", wall_e=enabled)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, method, path, *, cookie="", payload=None, origin="http://walle.example", site=None):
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
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as connection:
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
    for path in (pet_stylesheet, pet_script):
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
    for command in ("/restart", "!help", "/model non-configured", "/trigger", "/dream-restore"):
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
