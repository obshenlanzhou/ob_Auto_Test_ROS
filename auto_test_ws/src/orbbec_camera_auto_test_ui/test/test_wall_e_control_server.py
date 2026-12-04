import shlex
from http import HTTPStatus

import pytest

from orbbec_camera_auto_test_ui import wall_e_control_server as control
from orbbec_camera_auto_test_ui.feedback import FeedbackError


CODE, SESSION = "a" * 43, "b" * 43
PEER = "192.0.2.9"
PAYLOAD = {"host": PEER, "port": 22, "username": "test-user", "password": " exact test password ",
           "scope": "0123456789abcdef", "host_keys": ["ssh-ed25519 cHVibGlj"], "code": CODE}


class Transport:
    def __init__(self):
        self.calls = []
        self.closed = False
        self.gate_enabled = True

    def exchange(self, verb, token, action=None):
        assert not self.closed
        self.calls.append((verb, token, action))
        if not self.gate_enabled:
            raise FeedbackError(HTTPStatus.FORBIDDEN, "closed")
        if verb == "bind":
            return {"ok": True, "session": SESSION, "actions": ["system_status"]}
        return {"ok": True, "result": {"exit_code": 1, "output": "diagnostic\x00\n", "truncated": False}}

    def is_active(self):
        return not self.closed

    def close(self):
        self.closed = True


@pytest.fixture
def remote(monkeypatch):
    sessions = []

    def connect(endpoint, password, keys):
        assert endpoint.host in {PEER, "192.0.2.10"}
        assert keys == (("ssh-ed25519", b"public"),)
        if password != PAYLOAD["password"]:
            raise FeedbackError(HTTPStatus.UNAUTHORIZED, "password rejected")
        sessions.append(Transport())
        return sessions[-1]

    monkeypatch.setattr(control, "_connect_ssh", connect)
    registry = control.RemoteControl()
    try:
        yield registry, sessions
    finally:
        registry.close()


def test_connect_is_limited_to_the_real_peer_and_browser_token_is_one_use(remote):
    registry, sessions = remote
    with pytest.raises(FeedbackError) as foreign:
        registry.connect("192.0.2.10", PAYLOAD)
    assert foreign.value.status == HTTPStatus.FORBIDDEN and not sessions
    with pytest.raises(FeedbackError) as invalid:
        registry.connect(PEER, {**PAYLOAD, "host_keys": ["ssh-ed25519 cHVibGlj comment"]})
    assert invalid.value.status == HTTPStatus.BAD_REQUEST and not sessions

    token = registry.connect("::ffff:192.0.2.9", PAYLOAD)["token"]
    assert token not in {CODE, SESSION} and sessions[0].calls == [("bind", CODE, None)]
    with pytest.raises(FeedbackError):
        registry.bind("owner", "192.0.2.10", token)
    assert registry.bind("owner", PEER, token) == {"device": {"label": PEER}}
    with pytest.raises(FeedbackError) as consumed:
        registry.bind("other", PEER, token)
    assert consumed.value.status == HTTPStatus.CONFLICT
    access = registry.access("owner")
    assert access.actions == {"system_status": "查看系统状态"}
    assert all(value not in repr(access) for value in (token, CODE, SESSION, PAYLOAD["password"]))


def test_failed_reauthentication_keeps_old_transport_and_release_is_peer_scoped(remote):
    registry, sessions = remote
    old = registry.connect(PEER, PAYLOAD)["token"]
    registry.bind("owner", PEER, old)
    registry.release("192.0.2.10", old)
    assert not sessions[0].closed
    with pytest.raises(FeedbackError):
        registry.connect(PEER, {**PAYLOAD, "password": "wrong"})
    assert not sessions[0].closed and registry.status("owner")["device"]

    replacement = registry.connect(PEER, PAYLOAD)["token"]
    assert sessions[0].closed and registry.status("owner") == {"device": None}
    registry.release(PEER, old)
    assert not sessions[1].closed
    registry.release(PEER, replacement)
    assert sessions[1].closed
    with pytest.raises(FeedbackError):
        registry.bind("owner", PEER, replacement)


def test_command_proposals_require_one_approval_on_the_bound_chat(remote):
    registry, sessions = remote
    token = registry.connect(PEER, PAYLOAD)["token"]
    registry.bind("owner", PEER, token)
    access = registry.access("owner")
    assert registry.propose(access, "chat", "restart_camera_service") is None
    proposal = registry.propose(access, "chat", "system_status")
    for owner, chat in (("other", "chat"), ("owner", "other")):
        with pytest.raises(FeedbackError):
            registry.resolve(owner, chat, proposal["id"], approve=True)
    assert sessions[0].calls == [("bind", CODE, None)]
    assert registry.resolve("owner", "chat", proposal["id"], approve=True) == {
        "exit_code": 1, "output": "diagnostic", "truncated": False,
    }
    with pytest.raises(FeedbackError):
        registry.resolve("owner", "chat", proposal["id"], approve=True)
    assert sessions[0].calls[-1] == ("run", SESSION, "system_status")
    sessions[0].gate_enabled = False
    assert registry.status("owner")["device"] and len(sessions[0].calls) == 2
    assert registry.status("owner", verify=True) == {"device": None}
    assert sessions[0].closed


def test_relay_command_and_response_accept_only_fixed_protocol(monkeypatch):
    argv = shlex.split(control._relay_command(PAYLOAD["scope"], "run", SESSION, "camera_devices"))
    assert argv[:3] == ["/usr/bin/python3", "-I", "-c"]
    assert argv[4:] == [PAYLOAD["scope"], f"wall-e-control run {SESSION} camera_devices"]
    for scope, action in (("0123456789abc../", "camera_devices"), (PAYLOAD["scope"], "camera_devices;id")):
        with pytest.raises(FeedbackError):
            control._relay_command(scope, "run", SESSION, action)
    with pytest.raises(FeedbackError) as refused:
        control._helper_response(b'{"ok":false,"status":403,"error":"private details"}', 1)
    assert refused.value.status == HTTPStatus.FORBIDDEN and "private" not in str(refused.value)
    monkeypatch.setattr(control, "_MAX_OUTPUT_BYTES", 5)
    assert control._run_result({"result": {"exit_code": 0, "output": "相机", "truncated": False}}, SESSION) == {
        "exit_code": 0, "output": "相", "truncated": True,
    }
