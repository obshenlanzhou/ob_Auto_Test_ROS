import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace

import pytest

from orbbec_camera_auto_test_ui.feedback import FeedbackError
from orbbec_camera_auto_test_ui import wall_e_control_client as client
from orbbec_camera_auto_test_ui.wall_e_control_protocol import TOKEN_PATTERN


@pytest.mark.parametrize(("source", "port", "expected"), [
    ("192.0.2.10", 22, "192.0.2.10"),
    ("2001:db8::10", 2222, "[2001:db8::10]:2222"),
])
def test_detect_ssh_address_uses_the_portal_route(monkeypatch, source, port, expected):
    def connection(host, *, port, timeout):
        assert (host, port, timeout) == ("test.example", 8765, 2)
        return SimpleNamespace(connect=lambda: None, close=lambda: None,
                               sock=SimpleNamespace(getsockname=lambda: (source, 10000)))

    monkeypatch.setattr(client, "HTTPSConnection", connection)
    assert client.detect_ssh_address("https://test.example:8765/wall-e", "192.0.2.1", port) == expected


def test_detect_ssh_address_falls_back_to_a_local_ip(monkeypatch):
    def offline(*args, **kwargs):
        raise OSError("unreachable")

    monkeypatch.setattr(client, "HTTPSConnection", offline)
    assert client.detect_ssh_address("https://test.example/wall-e", "192.0.2.10", 2222) == "192.0.2.10:2222"
    with pytest.raises(FeedbackError) as error:
        client.detect_ssh_address("https://test.example/wall-e", "local-hostname", 22)
    assert error.value.status == HTTPStatus.SERVICE_UNAVAILABLE


@pytest.fixture
def control(monkeypatch) -> Iterator[client.ClientControl]:
    # Keep the Unix socket path under Linux's address limit regardless of pytest's tmpdir.
    with TemporaryDirectory(prefix="wall-e-gate-") as directory:
        path = Path(directory) / "0123456789abcdef.sock"
        monkeypatch.setattr(client, "_socket_path", lambda: path)
        gate = client.ClientControl()
        try:
            yield gate
        finally:
            gate.close()


def test_handoff_is_single_use_and_control_ends_with_client_gate(control, monkeypatch):
    monkeypatch.delenv("ORBBEC_WALL_E_CLIENT_CAMERA_SERVICE", raising=False)
    with pytest.raises(FeedbackError) as denied:
        client._query_gate(f"wall-e-control bind {'x' * 43}")
    assert denied.value.status == HTTPStatus.FORBIDDEN

    handoff = control.enable()
    assert TOKEN_PATTERN.fullmatch(handoff) and control.status() == {"enabled": True}
    assert client._socket_path().stat().st_mode & 0o777 == 0o600
    binding = client._query_gate(f"wall-e-control bind {handoff}")
    assert binding["ok"] and binding["actions"] == ["system_status", "camera_devices"]
    session = binding["session"]
    assert session != handoff and TOKEN_PATTERN.fullmatch(session)
    assert client._query_gate(f"wall-e-control bind {handoff}")["status"] == HTTPStatus.FORBIDDEN
    assert client._query_gate(f"wall-e-control check {session}")["ok"]

    result = client._query_gate(f"wall-e-control run {session} system_status")
    assert result["result"]["exit_code"] == 0 and "Linux" in result["result"]["output"]
    assert client._query_gate(f"wall-e-control run {session} restart_camera_service")["status"] == HTTPStatus.FORBIDDEN
    control.disable()
    assert not client._socket_path().exists() and control.status() == {"enabled": False}
    replacement = control.enable()
    assert replacement != handoff
    assert client._query_gate(f"wall-e-control check {session}")["status"] == HTTPStatus.FORBIDDEN


def test_second_web_ui_cannot_replace_active_gate(control):
    handoff = control.enable()
    other = client.ClientControl()
    try:
        with pytest.raises(FeedbackError) as denied:
            other.enable()
        assert denied.value.status == HTTPStatus.CONFLICT
        assert client._query_gate(f"wall-e-control bind {handoff}")["ok"]
        control.disable()
        other.enable()
        control.disable()
        assert other.status() == {"enabled": True} and client._socket_path().is_socket()
    finally:
        other.close()


def test_stopping_control_interrupts_running_command(control, monkeypatch):
    started = Event()
    processes = []
    original = subprocess.Popen

    def launch(*args, **kwargs):
        process = original(*args, **kwargs)
        processes.append(process)
        started.set()
        return process

    monkeypatch.setattr(client, "_commands", lambda: {"system_status": [sys.executable, "-c", "import time; time.sleep(30)"]})
    monkeypatch.setattr(client.subprocess, "Popen", launch)
    session = client._query_gate(f"wall-e-control bind {control.enable()}")["session"]
    with ThreadPoolExecutor(max_workers=1) as threads:
        action = threads.submit(client._query_gate, f"wall-e-control run {session} system_status")
        assert started.wait(3)
        control.disable()
        assert action.result(timeout=3)["status"] == HTTPStatus.FORBIDDEN
        assert processes[0].poll() is not None


def test_gate_rejects_extra_arguments_and_arbitrary_commands(control):
    session = client._query_gate(f"wall-e-control bind {control.enable()}")["session"]
    for command in ("/usr/bin/uname", f"wall-e-control run {'x' * 43} system_status extra"):
        with pytest.raises(FeedbackError) as denied:
            client._query_gate(command)
        assert denied.value.status == HTTPStatus.FORBIDDEN
    assert client._query_gate(f"wall-e-control check {session}")["ok"]


def test_password_authorization_sends_client_details_then_releases_after_revocation(control, monkeypatch):
    monkeypatch.setattr(client, "_host_keys", lambda: ["ssh-ed25519 AAAA"])
    calls = []

    def central(portal, operation, payload):
        assert portal.geturl() == "https://test.example:8765/wall-e"
        calls.append(operation)
        if operation == "connect":
            assert payload["host"] == "2001:db8::1" and payload["port"] == 2222
            assert payload["username"] == client.pwd.getpwuid(client.os.getuid()).pw_name
            assert payload["password"] == " test password "
            assert payload["scope"] == "0123456789abcdef" and payload["host_keys"] == ["ssh-ed25519 AAAA"]
            assert client._query_gate(f"wall-e-control bind {payload['code']}")["ok"]
            return {"token": "x" * 43}
        assert operation == "release" and payload == {"token": "x" * 43}
        assert control.status() == {"enabled": False} and not client._socket_path().exists()
        return {}

    monkeypatch.setattr(client, "_central_request", central)
    chat = control.authorize("https://test.example:8765/wall-e", "[2001:db8::1]:2222", " test password ")
    assert chat == "https://test.example:8765/wall-e#wall-e-control=" + "x" * 43
    assert "test password" not in repr(vars(control))
    control.disable()
    assert calls == ["connect", "release"]


def test_failed_password_login_closes_client_gate(control, monkeypatch):
    monkeypatch.setattr(client, "_host_keys", lambda: ["ssh-ed25519 AAAA"])

    def fail(portal, operation, payload):
        assert operation == "connect" and control.status() == {"enabled": True}
        raise FeedbackError(HTTPStatus.UNAUTHORIZED, "wrong password")

    monkeypatch.setattr(client, "_central_request", fail)
    with pytest.raises(FeedbackError) as denied:
        control.authorize("https://test.example/wall-e", "192.0.2.1", "wrong")
    assert denied.value.status == HTTPStatus.UNAUTHORIZED
    assert control.status() == {"enabled": False} and not client._socket_path().exists()
