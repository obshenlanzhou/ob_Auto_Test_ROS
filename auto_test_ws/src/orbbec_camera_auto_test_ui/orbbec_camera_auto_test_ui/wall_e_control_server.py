"""Dispatch approved WALL-E operations through a client's live SSH connection."""

from __future__ import annotations

import base64
import hmac
import json
import logging
import re
import selectors
import shlex
import socket
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from http import HTTPStatus
from ipaddress import IPv6Address, ip_address
from secrets import token_hex, token_urlsafe
from threading import Event, Lock, Timer

from .feedback import FeedbackError, SSH_USERNAME_PATTERN
from .wall_e_control_protocol import ACTION_LABELS, TOKEN_PATTERN


_CONNECT_TIMEOUT = 4
_LOGIN_DEADLINE = 8
_SSH_DEADLINE = 24
_MAX_PROTOCOL_BYTES = 128 * 1024
_MAX_OUTPUT_BYTES = 16 * 1024
_MAX_PEERS = 32
_MAX_CONNECTING = 4
_SCOPE = re.compile(r"[0-9a-f]{16}")
_HOST_KEY_TYPES = {"ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521"}
_LOG_CHANNEL = f"{__name__}.transport"
logging.getLogger(_LOG_CHANNEL).disabled = True

_GATE_ERRORS = {
    HTTPStatus.BAD_REQUEST: "客户端拒绝了此运行控制请求。",
    HTTPStatus.FORBIDDEN: "客户端尚未授权此操作。请检查客户端的运行控制开关和连接码。",
    HTTPStatus.CONFLICT: "客户端运行控制连接已失效，请重新连接。",
    HTTPStatus.TOO_MANY_REQUESTS: "客户端正在处理另一项运行控制操作。",
    HTTPStatus.BAD_GATEWAY: "客户端无法执行这项运行控制操作。",
    HTTPStatus.SERVICE_UNAVAILABLE: "客户端的运行控制暂不可用。",
    HTTPStatus.GATEWAY_TIMEOUT: "客户端处理运行控制操作超时。",
}
_REVOKED = {HTTPStatus.FORBIDDEN, HTTPStatus.CONFLICT}

# This program runs under the authenticated customer's OS account. It only
# relays the fixed control frame to that account's private UI socket.
_RELAY = r"""
import json, os, socket, stat, sys

def private_path(path, kind, uid):
    info = os.lstat(path)
    if not kind(info.st_mode) or info.st_uid != uid or info.st_mode & 0o077:
        raise PermissionError

def relay(scope, request):
    uid = os.getuid()
    base = f"/tmp/orbbec-wall-e-control-{uid}"
    path = f"{base}/{scope}.sock"
    private_path(base, stat.S_ISDIR, uid)
    private_path(path, stat.S_ISSOCK, uid)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(3)
        connection.connect(path)
        connection.sendall(request.encode("ascii") + b"\n")
        connection.settimeout(20)
        with connection.makefile("rb") as response:
            line = response.readline(65537)
    if not line.endswith(b"\n") or len(line) > 65536:
        raise OSError
    return line

try:
    reply = relay(*sys.argv[1:])
except (FileNotFoundError, ConnectionRefusedError, PermissionError):
    reply = json.dumps({"ok": False, "status": 403, "error": "control disabled"}).encode("ascii")
except TimeoutError:
    reply = json.dumps({"ok": False, "status": 504, "error": "client timed out"}).encode("ascii")
except (OSError, ValueError):
    reply = json.dumps({"ok": False, "status": 502, "error": "client relay failed"}).encode("ascii")
sys.stdout.buffer.write(reply)
"""


def _address(value: object) -> str:
    if not isinstance(value, str) or "%" in value:
        raise ValueError
    address = ip_address(value)
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return str(address)


def _valid_token(value: object) -> bool:
    return isinstance(value, str) and TOKEN_PATTERN.fullmatch(value) is not None


@dataclass(frozen=True)
class _Endpoint:
    host: str
    port: int
    username: str
    scope: str


def _host_keys(lines: object) -> tuple[tuple[str, bytes], ...]:
    if not isinstance(lines, list) or not 1 <= len(lines) <= len(_HOST_KEY_TYPES):
        raise ValueError
    keys = {}
    for line in lines:
        if not isinstance(line, str) or len(line) > 4096:
            raise ValueError
        kind, encoded = line.split(" ")
        if kind not in _HOST_KEY_TYPES or kind in keys or not encoded:
            raise ValueError
        keys[kind] = base64.b64decode(encoded, validate=True)
    return tuple(keys.items())


def _credentials(peer: str, payload: dict) -> tuple[_Endpoint, str, tuple[tuple[str, bytes], ...], str]:
    try:
        if payload.keys() != {"host", "port", "username", "password", "scope", "host_keys", "code"}:
            raise ValueError
        host, port, username = _address(payload["host"]), payload["port"], payload["username"]
        password, scope, code = payload["password"], payload["scope"], payload["code"]
        peer_ip = _address(peer)
        if (type(port) is not int or not 1 <= port <= 65535 or not isinstance(username, str)
                or not SSH_USERNAME_PATTERN.fullmatch(username) or not isinstance(scope, str) or not _SCOPE.fullmatch(scope)
                or not isinstance(password, str) or not 1 <= len(password.encode("utf-8")) <= 1024 or "\x00" in password
                or not _valid_token(code)):
            raise ValueError
        pins = _host_keys(payload["host_keys"])
    except (AttributeError, ValueError):
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请检查客户端的 SSH 地址、端口和登录信息。") from None
    if host != peer_ip:
        raise FeedbackError(HTTPStatus.FORBIDDEN, "SSH 地址必须与当前客户端的连接来源一致。")
    return _Endpoint(host, port, username, scope), password, pins, code


@dataclass
class _PasswordAuthentication:
    username: str
    password: str = field(repr=False)

    def authenticate(self, transport) -> None:
        try:
            transport.auth_password(self.username, self.password, fallback=False)
        finally:
            # Paramiko's default transport keeps the plaintext on its auth handler.
            if transport.auth_handler is not None:
                transport.auth_handler.password = None
            self.password = ""


def _shutdown(connection: socket.socket) -> None:
    with suppress(OSError):
        connection.shutdown(socket.SHUT_RDWR)


@contextmanager
def _deadline(connection: socket.socket, seconds: int):
    expired = Event()

    def expire() -> None:
        expired.set()
        _shutdown(connection)

    timer = Timer(seconds, expire)
    timer.daemon = True
    timer.start()
    try:
        yield expired
    finally:
        timer.cancel()


def _invalid_reply() -> FeedbackError:
    return FeedbackError(HTTPStatus.BAD_GATEWAY, "客户端返回了无效的运行控制结果。")


def _read_reply(channel, expired: Event) -> tuple[bytes, int]:
    stdout = bytearray()
    stderr_bytes = 0
    with selectors.DefaultSelector() as selector:
        selector.register(channel, selectors.EVENT_READ)
        while not expired.is_set():
            if channel.recv_ready():
                stdout.extend(channel.recv(8192))
            if channel.recv_stderr_ready():
                stderr_bytes += len(channel.recv_stderr(8192))
            if len(stdout) > _MAX_PROTOCOL_BYTES or stderr_bytes > _MAX_OUTPUT_BYTES:
                raise _invalid_reply()
            complete = channel.closed or channel.eof_received
            if channel.recv_ready() or channel.recv_stderr_ready():
                continue
            if complete:
                return bytes(stdout), channel.recv_exit_status()
            selector.select(0.25)
    raise TimeoutError


def _helper_response(raw: bytes, exit_code: int) -> dict:
    try:
        response = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise _invalid_reply() from None
    if not isinstance(response, dict) or exit_code < 0:
        raise _invalid_reply()
    if response.get("ok") is False:
        status, error = response.get("status"), response.get("error")
        if type(status) is not int or status not in _GATE_ERRORS or not isinstance(error, str) or not error:
            raise _invalid_reply()
        raise FeedbackError(HTTPStatus(status), _GATE_ERRORS[status])
    if response.get("ok") is not True or exit_code != 0:
        raise _invalid_reply()
    return response


def _relay_command(scope: str, verb: str, token: str, action: str | None) -> str:
    if (not _valid_token(token) or verb not in {"bind", "check", "run"}
            or not _SCOPE.fullmatch(scope) or (action not in ACTION_LABELS if verb == "run" else action is not None)):
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "无效的运行控制操作。")
    request = f"wall-e-control {verb} {token}"
    if action is not None:
        request += f" {action}"
    return shlex.join(("/usr/bin/python3", "-I", "-c", _RELAY, scope, request))


def _disconnect(client, connection: socket.socket | None) -> None:
    if connection is not None:
        _shutdown(connection)
    try:
        client.close()
    finally:
        if connection is not None:
            connection.close()


class _SSHTransport:
    def __init__(self, client, connection: socket.socket, scope: str, ssh_error: type[Exception]):
        self._client = client
        self._connection = connection
        self._scope = scope
        self._ssh_error = ssh_error
        self._lock = Lock()
        self._closed = False

    def is_active(self) -> bool:
        with self._lock:
            transport = None if self._closed else self._client.get_transport()
        return transport is not None and transport.is_authenticated()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        with suppress(OSError, EOFError, self._ssh_error):
            _disconnect(self._client, self._connection)

    def exchange(self, verb: str, token: str, action: str | None = None) -> dict:
        command = _relay_command(self._scope, verb, token, action)
        with self._lock:
            transport = None if self._closed else self._client.get_transport()
        if transport is None or not transport.is_authenticated():
            raise FeedbackError(HTTPStatus.CONFLICT, "客户机 SSH 连接已断开，请重新开启运行控制。")
        timeout = _SSH_DEADLINE if verb == "run" else _LOGIN_DEADLINE
        with _deadline(self._connection, timeout) as expired:
            try:
                with transport.open_session(window_size=64 * 1024, timeout=_CONNECT_TIMEOUT) as channel:
                    channel.settimeout(timeout)
                    channel.exec_command(command)
                    channel.shutdown_write()
                    raw, exit_code = _read_reply(channel, expired)
            except (OSError, EOFError, self._ssh_error) as exc:
                self.close()
                if expired.is_set() or isinstance(exc, TimeoutError):
                    raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "客户端 SSH 操作超时，无法确认操作结果。") from None
                raise FeedbackError(HTTPStatus.BAD_GATEWAY, "客户端 SSH 会话中断，无法确认操作结果。") from None
            if expired.is_set():
                self.close()
                raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "客户端 SSH 操作超时，无法确认操作结果。")
        return _helper_response(raw, exit_code)


def _connect_ssh(endpoint: _Endpoint, password: str, host_keys: tuple[tuple[str, bytes], ...]) -> _SSHTransport:

    try:
        import paramiko
        from cryptography.exceptions import UnsupportedAlgorithm
        from paramiko.pkey import UnknownKeyType
    except ImportError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "运行控制服务尚未安装 SSH 组件。") from None
    if not hasattr(paramiko.PKey, "from_type_string"):
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "运行控制服务需要 Paramiko 3.2 或更新版本。")

    client = paramiko.SSHClient()
    connection = None
    session = None
    expired = None
    strategy = _PasswordAuthentication(endpoint.username, password)
    password = ""
    try:
        client.set_log_channel(_LOG_CHANNEL)
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        host = endpoint.host if endpoint.port == 22 else f"[{endpoint.host}]:{endpoint.port}"
        for kind, data in host_keys:
            try:
                key = paramiko.PKey.from_type_string(kind, data)
            except (TypeError, ValueError, UnsupportedAlgorithm, UnknownKeyType, paramiko.SSHException):
                raise FeedbackError(HTTPStatus.BAD_REQUEST, "客户端提供的 SSH 主机公钥无效。") from None
            client.get_host_keys().add(host, kind, key)
        connection = socket.create_connection((endpoint.host, endpoint.port), timeout=_CONNECT_TIMEOUT)
        with _deadline(connection, _LOGIN_DEADLINE) as expired:
            client.connect(
                endpoint.host, port=endpoint.port, sock=connection, timeout=_CONNECT_TIMEOUT,
                banner_timeout=_CONNECT_TIMEOUT, auth_timeout=_LOGIN_DEADLINE, auth_strategy=strategy,
            )
            transport = client.get_transport()
            if not transport.is_authenticated():
                raise FeedbackError(HTTPStatus.UNAUTHORIZED, "客户端 SSH 密码未完成身份验证。")
            transport.set_keepalive(30)
        session = _SSHTransport(client, connection, endpoint.scope, paramiko.SSHException)
        return session
    except (OSError, EOFError, paramiko.SSHException) as exc:
        if expired is not None and expired.is_set() or isinstance(exc, TimeoutError):
            raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "连接客户端 SSH 服务超时。") from None
        if isinstance(exc, paramiko.BadHostKeyException):
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, "客户端的 SSH 主机密钥与它提供的公钥不一致。") from None
        if isinstance(exc, paramiko.AuthenticationException):
            raise FeedbackError(HTTPStatus.UNAUTHORIZED, "客户端 SSH 用户或密码认证失败。") from None
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "运行控制服务无法连接客户端的 SSH 服务。") from None
    finally:
        strategy.password = ""
        if session is None:
            with suppress(OSError, EOFError, paramiko.SSHException):
                _disconnect(client, connection)


@dataclass
class _Lease:
    peer: str
    token: str = field(repr=False)
    _session: str = field(repr=False)
    transport: _SSHTransport = field(repr=False)
    actions: tuple[str, ...]
    owner: str | None = field(default=None, repr=False)
    busy: bool = False


@dataclass(frozen=True)
class Access:
    _owner: str = field(repr=False)
    _lease: _Lease = field(repr=False)

    @property
    def actions(self) -> dict[str, str]:
        return {action: ACTION_LABELS[action] for action in self._lease.actions}

    @property
    def label(self) -> str:
        return self._lease.peer


@dataclass(frozen=True)
class _Proposal:
    id: str
    conversation_id: str
    action: str


def _run_result(response: dict, session: str) -> dict:
    result = response.get("result")
    if not isinstance(result, dict):
        raise _invalid_reply()
    code, output, truncated = result.get("exit_code"), result.get("output"), result.get("truncated")
    if type(code) is not int or not -255 <= code <= 255 or not isinstance(output, str) or type(truncated) is not bool:
        raise _invalid_reply()
    try:
        encoded = output.replace(session, "[已隐藏]").encode("utf-8")
    except UnicodeEncodeError:
        raise _invalid_reply() from None
    text = encoded[:_MAX_OUTPUT_BYTES].decode("utf-8", errors="ignore")
    text = "".join(char for char in text if char in "\n\t" or char.isprintable()).strip()
    return {"exit_code": code, "output": text, "truncated": truncated or len(encoded) > _MAX_OUTPUT_BYTES}


class RemoteControl:
    """Keep one client SSH connection and one pending approval per bound browser."""

    def __init__(self):
        self._lock = Lock()
        self._leases: dict[str, _Lease] = {}
        self._grants: dict[str, Access] = {}
        self._proposals: dict[str, _Proposal] = {}
        self._connecting: set[str] = set()
        self._closed = False

    def _reserve_locked(self, lease: _Lease) -> None:
        if lease.busy:
            raise FeedbackError(HTTPStatus.TOO_MANY_REQUESTS, "正在联系这个客户端，请稍后重试。")
        lease.busy = True

    def _remove_locked(self, lease: _Lease) -> _SSHTransport | None:
        if self._leases.get(lease.peer) is not lease:
            return None
        self._leases.pop(lease.peer)
        if lease.owner is not None:
            self._grants.pop(lease.owner, None)
            self._proposals.pop(lease.owner, None)
        return lease.transport

    def _close_inactive(self) -> None:
        with self._lock:
            inactive = [self._remove_locked(lease) for lease in list(self._leases.values())
                        if not lease.transport.is_active()]
        for transport in inactive:
            transport.close()

    def _operate(self, lease: _Lease, verb: str, action: str | None = None) -> dict:
        try:
            return lease.transport.exchange(verb, lease._session, action)
        except FeedbackError as exc:
            if exc.status in _REVOKED or not lease.transport.is_active():
                with self._lock:
                    transport = self._remove_locked(lease)
                if transport is not None:
                    transport.close()
            raise
        finally:
            with self._lock:
                lease.busy = False

    def connect(self, peer: str, payload: dict) -> dict:
        endpoint, password, host_keys, handoff = _credentials(peer, payload)
        self._close_inactive()
        with self._lock:
            if self._closed:
                raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "运行控制服务正在关闭。")
            if endpoint.host in self._connecting or len(self._connecting) >= _MAX_CONNECTING:
                raise FeedbackError(HTTPStatus.TOO_MANY_REQUESTS, "SSH 登录请求过多，请稍后重试。")
            if endpoint.host not in self._leases and len(self._leases.keys() | self._connecting) >= _MAX_PEERS:
                raise FeedbackError(HTTPStatus.TOO_MANY_REQUESTS, "运行控制连接已达到上限，请稍后重试。")
            self._connecting.add(endpoint.host)

        transport = None
        installed = False
        try:
            try:
                transport = _connect_ssh(endpoint, password, host_keys)
            finally:
                password = ""
            result = transport.exchange("bind", handoff)
            session, actions = result.get("session"), result.get("actions")
            if (not _valid_token(session) or not isinstance(actions, list) or len(actions) > len(ACTION_LABELS)
                    or any(not isinstance(action, str) or action not in ACTION_LABELS for action in actions)
                    or len(set(actions)) != len(actions)):
                raise _invalid_reply()
            if not transport.is_active():
                raise FeedbackError(HTTPStatus.BAD_GATEWAY, "客户端 SSH 连接已断开，请重新开启运行控制。")
            lease = _Lease(endpoint.host, token_urlsafe(32), session, transport, tuple(actions))
            with self._lock:
                if self._closed:
                    raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "运行控制服务正在关闭。")
                previous = self._leases.get(lease.peer)
                old_transport = self._remove_locked(previous) if previous is not None else None
                self._leases[lease.peer] = lease
                installed = True
            if old_transport is not None:
                old_transport.close()
            return {"token": lease.token}
        finally:
            with self._lock:
                self._connecting.remove(endpoint.host)
            if transport is not None and not installed:
                transport.close()

    def bind(self, owner: str, peer: str, code: object) -> dict:
        if not _valid_token(code):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "请输入客户端显示的运行控制连接码。")
        try:
            peer_ip = _address(peer)
        except ValueError:
            raise FeedbackError(HTTPStatus.FORBIDDEN, "当前浏览器来源无法绑定运行控制连接。") from None
        with self._lock:
            lease = self._leases.get(peer_ip)
            if lease is None or not hmac.compare_digest(lease.token, code) or not lease.transport.is_active():
                raise FeedbackError(HTTPStatus.FORBIDDEN, "运行控制连接码无效，或来源地址已改变。")
            if lease.owner is not None:
                raise FeedbackError(HTTPStatus.CONFLICT, "此连接码已绑定浏览器。请在客户端重新开启运行控制。")
            previous = self._grants.get(owner)
            old_transport = self._remove_locked(previous._lease) if previous is not None else None
            lease.owner = owner
            access = Access(owner, lease)
            self._grants[owner] = access
        if old_transport is not None:
            old_transport.close()
        return {"device": {"label": access.label}}

    def release(self, peer: str, token: object) -> dict:
        try:
            peer_ip = _address(peer)
        except ValueError:
            raise FeedbackError(HTTPStatus.FORBIDDEN, "当前客户端来源无法撤销运行控制连接。") from None
        if not _valid_token(token):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "无效的运行控制连接码。")
        with self._lock:
            lease = self._leases.get(peer_ip)
            transport = self._remove_locked(lease) if lease is not None and hmac.compare_digest(lease.token, token) else None
        if transport is not None:
            transport.close()
        return {"released": True}

    def close(self) -> None:
        with self._lock:
            self._closed = True
            transports = [lease.transport for lease in self._leases.values()]
            self._leases.clear()
            self._grants.clear()
            self._proposals.clear()
        for transport in transports:
            transport.close()

    def _access_locked(self, owner: str) -> Access | None:
        access = self._grants.get(owner)
        return access if access is not None and access._lease.transport.is_active() else None

    def access(self, owner: str) -> Access | None:
        with self._lock:
            return self._access_locked(owner)

    def status(self, owner: str, *, verify: bool = False) -> dict:
        with self._lock:
            access = self._access_locked(owner)
            if access is not None and verify:
                self._reserve_locked(access._lease)
        if access is not None and verify:
            try:
                self._operate(access._lease, "check")
            except FeedbackError as exc:
                if exc.status not in _REVOKED:
                    raise
            access = self.access(owner)
        return {"device": {"label": access.label} if access is not None else None}

    def propose(self, access: Access, conversation_id: str, action: str) -> dict | None:
        label = access.actions.get(action)
        with self._lock:
            if label is None or self._access_locked(access._owner) is not access:
                return None
            pending = _Proposal(token_hex(16), conversation_id, action)
            self._proposals[access._owner] = pending
            return {"id": pending.id, "label": label, "device": access.label}

    def resolve(self, owner: str, conversation_id: str, proposal_id: object, *, approve: bool) -> dict:
        with self._lock:
            access = self._access_locked(owner)
            pending = self._proposals.get(owner)
            if access is None or pending is None or pending.id != proposal_id or pending.conversation_id != conversation_id:
                raise FeedbackError(HTTPStatus.CONFLICT, "待确认操作已失效，请在当前对话中重新提出。")
            lease = access._lease
            if approve:
                self._reserve_locked(lease)
            self._proposals.pop(owner)
        if not approve:
            return {"dismissed": True}
        reply = self._operate(lease, "run", pending.action)
        return _run_result(reply, lease._session)
