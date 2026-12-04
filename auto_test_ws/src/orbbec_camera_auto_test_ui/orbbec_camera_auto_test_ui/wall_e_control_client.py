"""Keep a client's SSH permissions tied to its running test Web UI."""

from __future__ import annotations

import base64
import binascii
import fcntl
import hashlib
import hmac
import json
import os
import pwd
import re
import secrets
import selectors
import signal
import socket
import stat
import subprocess
import time
from collections.abc import Callable
from contextlib import closing, suppress
from dataclasses import dataclass, field
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ipaddress import IPv6Address, ip_address
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock, Thread, Timer
from urllib.parse import SplitResult, urlsplit

from .feedback import CHECKOUT_ROOT, FeedbackError
from .wall_e_control_protocol import ACTION_LABELS, CONTROL_FRAGMENT, CONTROL_PATH, TOKEN_PATTERN


_SERVICE_UNIT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,119}\.service")
_REQUEST_BYTES = 128
_OUTPUT_BYTES = 8192
_REPLY_BYTES = 64 * 1024
_ACTION_SECONDS = 15
_SOCKET_TIMEOUT = 3
_HOST_PUBLIC_KEYS = tuple(Path(f"/etc/ssh/ssh_host_{algorithm}_key.pub") for algorithm in ("ed25519", "ecdsa", "rsa"))
_HOST_KEY_TYPE = re.compile(rb"ssh-ed25519|ecdsa-sha2-nistp(?:256|384|521)|ssh-rsa")
_CENTRAL_ERRORS = {
    HTTPStatus.BAD_REQUEST: "SSH 地址、登录密码或设备信息格式无效。",
    HTTPStatus.UNAUTHORIZED: "SSH 登录失败，请检查当前 Linux 用户的登录密码。",
    HTTPStatus.FORBIDDEN: "服务端拒绝了此客户机的运行控制连接。",
    HTTPStatus.CONFLICT: "已有运行控制会话，请停止控制后重试。",
    HTTPStatus.TOO_MANY_REQUESTS: "正在连接客户机，请稍后重试。",
    HTTPStatus.BAD_GATEWAY: "服务端无法验证或登录客户机的 SSH 服务。",
    HTTPStatus.SERVICE_UNAVAILABLE: "服务端运行控制暂不可用。",
    HTTPStatus.GATEWAY_TIMEOUT: "服务端连接客户机 SSH 超时。",
}


def _socket_path() -> Path:
    checkout = hashlib.sha256(os.fsencode(CHECKOUT_ROOT)).hexdigest()[:16]
    return Path("/tmp") / f"orbbec-wall-e-control-{os.getuid()}" / f"{checkout}.sock"


def _private_path(path: Path, kind: Callable[[int], bool]) -> None:
    info = path.lstat()
    if not kind(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise OSError("WALL-E control path is not private")


def _ssh_address(value: object) -> tuple[str, int]:
    address = value.strip() if isinstance(value, str) else ""
    port = 22
    try:
        if not address or len(address) > 96 or "%" in address:
            raise ValueError
        if address.startswith("["):
            match = re.fullmatch(r"\[([^\]]+)\](?::([0-9]{1,5}))?", address)
            if match is None:
                raise ValueError
            address = str(IPv6Address(match[1]))
            if match[2] is not None:
                port = int(match[2])
        elif address.count(":") == 1:
            address, port_text = address.split(":", 1)
            if not re.fullmatch(r"[0-9]{1,5}", port_text):
                raise ValueError
            port = int(port_text)
        host = ip_address(address)
        if host.is_unspecified or host.is_multicast or not 1 <= port <= 65535:
            raise ValueError
        if isinstance(host, IPv6Address) and host.ipv4_mapped is not None:
            host = host.ipv4_mapped
    except ValueError:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请输入本机 SSH 的 IP 地址与有效端口。") from None
    return str(host), port


def _ssh_password(value: object) -> str:
    try:
        if isinstance(value, str) and 0 < len(value.encode("utf-8")) <= 1024 and not re.search(r"[\x00\r\n]", value):
            return value
    except UnicodeError:
        pass
    raise FeedbackError(HTTPStatus.BAD_REQUEST, "请输入当前 Linux 用户的 SSH 登录密码。")


def _host_keys() -> list[str]:
    keys = []
    for path in _HOST_PUBLIC_KEYS:
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                continue
            with path.open("rb") as source:
                parts = source.readline(8193).split()
            if len(parts) >= 2 and _HOST_KEY_TYPE.fullmatch(parts[0]) and 0 < len(parts[1]) <= 8192:
                base64.b64decode(parts[1], validate=True)
                keys.append(b" ".join(parts[:2]).decode("ascii"))
        except (OSError, binascii.Error, ValueError):
            continue
    if not keys:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "客户机找不到可信的 OpenSSH 主机公钥。")
    return keys


def _portal(value: str) -> SplitResult:
    try:
        portal = urlsplit(value)
        if (portal.scheme != "https" or not portal.hostname or portal.port == 0 or portal.username is not None
                or portal.path.rstrip("/") != "/wall-e" or portal.query or portal.fragment
                or any(ord(char) <= 32 or char in "\\\x7f" for char in value)):
            raise ValueError
    except ValueError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "请将测试助手的服务地址配置为 HTTPS。") from None
    return portal


def detect_ssh_address(portal_url: str, fallback_host: str, port: int) -> str:
    host = fallback_host
    if portal_url:
        portal = urlsplit(portal_url)
        connection_type = HTTPSConnection if portal.scheme == "https" else HTTPConnection
        try:
            # Use the same route as the authorization request, without sending any request data.
            with closing(connection_type(portal.hostname, port=portal.port, timeout=2)) as connection:
                connection.connect()
                if connection.sock is not None:
                    source, _ = _ssh_address(connection.sock.getsockname()[0])
                    if not ip_address(source).is_link_local:
                        host = source
        except (FeedbackError, HTTPException, OSError):
            pass
    try:
        host, _ = _ssh_address(host)
    except FeedbackError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法识别本机 SSH 地址，请手动填写。") from None
    if port == 22:
        return host
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def _central_request(portal: SplitResult, operation: str, body: dict) -> dict:
    release = operation == "release"
    connect_timeout, request_timeout = (2, 3) if release else (6, 32)
    timer = None
    try:
        with closing(HTTPSConnection(portal.hostname, port=portal.port, timeout=connect_timeout)) as connection:
            connection.connect()
            network = connection.sock
            assert network is not None

            def stop_request() -> None:
                with suppress(OSError):
                    network.shutdown(socket.SHUT_RDWR)

            network.settimeout(request_timeout)
            timer = Timer(request_timeout, stop_request)
            timer.daemon = True
            timer.start()
            connection.request("POST", f"{CONTROL_PATH}/{operation}", body=json.dumps(body).encode("utf-8"),
                               headers={"Content-Type": "application/json", "Accept": "application/json"})
            with closing(connection.getresponse()) as response:
                if response.status in (200, 204) and release:
                    return {}
                if response.status not in (200, 201) or release:
                    if response.status in _CENTRAL_ERRORS:
                        raise FeedbackError(HTTPStatus(response.status), _CENTRAL_ERRORS[response.status])
                    raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "服务端暂不支持客户机运行控制。")
                raw = response.read(2049)
                data = json.loads(raw) if len(raw) <= 2048 else None
                if (not isinstance(data, dict) or not isinstance(data.get("token"), str)
                        or not TOKEN_PATTERN.fullmatch(data["token"])):
                    raise ValueError
                return data
    except FeedbackError:
        raise
    except TimeoutError:
        raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "联系运行控制服务超时。") from None
    except (OSError, HTTPException, ValueError, RecursionError):
        raise FeedbackError(HTTPStatus.BAD_GATEWAY, "无法验证或连接 HTTPS 运行控制服务。") from None
    finally:
        if timer is not None:
            timer.cancel()


def _parse_command(value: str) -> tuple[str, str, str]:
    parts = value.split(" ")
    if (len(parts) in {3, 4} and parts[0] == "wall-e-control" and TOKEN_PATTERN.fullmatch(parts[2])):
        if len(parts) == 3 and parts[1] in {"bind", "check"}:
            return parts[1], parts[2], ""
        if len(parts) == 4 and parts[1] == "run" and parts[3] in ACTION_LABELS:
            return parts[1], parts[2], parts[3]
    raise FeedbackError(HTTPStatus.FORBIDDEN, "该通道仅支持 WALL-E 授权操作。")


def _commands() -> dict[str, list[str]]:
    result = {
        "system_status": ["/usr/bin/uname", "-srm"],
        "camera_devices": ["/usr/bin/lsusb", "-d", "2bc5:"],
    }
    service = os.environ.get("ORBBEC_WALL_E_CLIENT_CAMERA_SERVICE", "")
    if _SERVICE_UNIT.fullmatch(service):
        systemctl = ["/usr/bin/systemctl", "--user", "--no-pager", "--no-ask-password"]
        result["camera_service_status"] = [
            *systemctl, "show", "--property=Id,LoadState,ActiveState,SubState,Result,MainPID", "--", service,
        ]
        result["restart_camera_service"] = [*systemctl, "restart", "--", service]
    return result


def _error(status: int, message: str) -> dict:
    return {"ok": False, "status": status, "error": message}


def _inactive() -> FeedbackError:
    return FeedbackError(HTTPStatus.FORBIDDEN, "客户机已停止 WALL-E 控制，或授权已失效。")


def _read_line(connection: socket.socket, limit: int) -> str:
    with connection.makefile("rb") as source:
        line = source.readline(limit + 1)
    if len(line) > limit or not line.endswith(b"\n"):
        raise OSError("invalid control frame")
    return line[:-1].decode("utf-8")


def _kill(process: subprocess.Popen) -> None:
    if process.poll() is None:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)


def _read_output(process: subprocess.Popen) -> dict:
    deadline = time.monotonic() + _ACTION_SECONDS + 2
    kept = bytearray()
    truncated = False
    assert process.stdout is not None
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise subprocess.TimeoutExpired(process.args, _ACTION_SECONDS)
            chunk = os.read(process.stdout.fileno(), 4096)
            if not chunk:
                break
            space = _OUTPUT_BYTES - len(kept)
            kept.extend(chunk[:space])
            truncated = truncated or len(chunk) > space
    code = process.wait(timeout=max(0, deadline - time.monotonic()))
    if code == 124:
        raise subprocess.TimeoutExpired(process.args, _ACTION_SECONDS)
    output = "".join(char for char in kept.decode("utf-8", "replace") if char in "\n\t" or char.isprintable())
    return {"exit_code": code, "output": output, "truncated": truncated}


@dataclass
class _Gate:
    path: Path
    listener: socket.socket
    file_lock: int
    commands: dict[str, list[str]]
    handoff: str = field(repr=False)
    session: str = field(default="", repr=False)
    stopped: Event = field(default_factory=Event)
    process: subprocess.Popen | None = None


class ClientControl:
    def __init__(self) -> None:
        self._lock = Lock()
        self._authorization_lock = Lock()
        self._connections = BoundedSemaphore(8)
        self._gate: _Gate | None = None
        self._remote: tuple[SplitResult, str] | None = None
        self._closed = False

    def status(self) -> dict:
        with self._lock:
            return {"enabled": self._gate is not None}

    def enable(self) -> str:
        with self._lock:
            return self._enable_locked().handoff

    def _enable_locked(self) -> _Gate:
        if self._closed:
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "测试 Web UI 正在关闭。")
        if self._gate is not None:
            raise FeedbackError(HTTPStatus.CONFLICT, "本机已开启 WALL-E 控制，请先停止控制。")
        path = _socket_path()
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        descriptor = None
        bound = False
        try:
            path.parent.mkdir(mode=0o700, exist_ok=True)
            _private_path(path.parent, stat.S_ISDIR)
            descriptor = os.open(path.with_suffix(".lock"), os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise OSError("WALL-E control lock is not private")
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with suppress(FileNotFoundError):
                _private_path(path, stat.S_ISSOCK)
                path.unlink()
            listener.bind(str(path))
            bound = True
            path.chmod(0o600)
            listener.listen(8)
            listener.settimeout(0.25)
            gate = _Gate(path, listener, descriptor, _commands(), secrets.token_urlsafe(32))
            self._gate = gate
            Thread(target=self._listen, args=(gate,), name="wall-e-client-control", daemon=True).start()
        except (OSError, RuntimeError) as exc:
            self._gate = None
            listener.close()
            if bound:
                path.unlink(missing_ok=True)
            if descriptor is not None:
                os.close(descriptor)
            if isinstance(exc, BlockingIOError):
                raise FeedbackError(HTTPStatus.CONFLICT, "另一个测试 Web UI 已开启 WALL-E 控制。") from None
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法启动本机 WALL-E 授权通道。") from None
        return gate

    def authorize(self, portal_url: str, address: object, password: object) -> str:
        portal = _portal(portal_url)
        host, port = _ssh_address(address)
        password = _ssh_password(password)
        try:
            account = pwd.getpwuid(os.getuid()).pw_name
        except (KeyError, OSError):
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法识别运行测试 Web UI 的 Linux 用户。") from None
        if not self._authorization_lock.acquire(blocking=False):
            raise FeedbackError(HTTPStatus.TOO_MANY_REQUESTS, "正在连接客户机，请稍后重试。")
        try:
            keys = _host_keys()
            with self._lock:
                gate = self._enable_locked()
                code = gate.handoff
            payload = {"host": host, "port": port, "username": account, "password": password,
                       "scope": gate.path.stem, "host_keys": keys, "code": code}
            password = ""
            try:
                token = _central_request(portal, "connect", payload)["token"]
            except FeedbackError:
                with self._lock:
                    if self._gate is gate:
                        self._disable_locked()
                raise
            finally:
                payload.pop("password")
            with self._lock:
                if self._gate is gate:
                    self._remote = (portal, token)
                    return f"{portal_url}#{CONTROL_FRAGMENT}={token}"
            self._release((portal, token))
            raise _inactive()
        finally:
            self._authorization_lock.release()

    def _disable_locked(self) -> None:
        gate, self._gate = self._gate, None
        if gate is not None:
            gate.stopped.set()
            gate.listener.close()
            if gate.process is not None:
                _kill(gate.process)
            try:
                gate.path.unlink(missing_ok=True)
            finally:
                os.close(gate.file_lock)

    def disable(self) -> None:
        with self._lock:
            self._disable_locked()
            grant, self._remote = self._remote, None
        self._release(grant)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._disable_locked()
            grant, self._remote = self._remote, None
        self._release(grant)

    @staticmethod
    def _release(grant: tuple[SplitResult, str] | None) -> None:
        if grant is not None:
            portal, token = grant
            with suppress(FeedbackError):
                _central_request(portal, "release", {"token": token})

    def _listen(self, gate: _Gate) -> None:
        while not gate.stopped.is_set():
            try:
                connection, _ = gate.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if not self._connections.acquire(blocking=False):
                connection.close()
                continue
            try:
                Thread(target=self._serve, args=(gate, connection), daemon=True).start()
            except RuntimeError:
                connection.close()
                self._connections.release()

    def _serve(self, gate: _Gate, connection: socket.socket) -> None:
        try:
            with connection:
                connection.settimeout(_SOCKET_TIMEOUT)
                try:
                    operation, token, action = _parse_command(_read_line(connection, _REQUEST_BYTES))
                    payload = self._dispatch(gate, operation, token, action)
                except FeedbackError as exc:
                    payload = _error(exc.status, str(exc))
                except (OSError, ValueError):
                    payload = _error(HTTPStatus.BAD_GATEWAY, "无法处理本机 WALL-E 控制请求。")
                with suppress(OSError):
                    connection.sendall(json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n")
        finally:
            self._connections.release()

    def _dispatch(self, gate: _Gate, operation: str, token: str, action: str) -> dict:
        with self._lock:
            if self._gate is not gate:
                raise _inactive()
            if operation == "bind":
                if not gate.handoff or not hmac.compare_digest(gate.handoff, token):
                    raise _inactive()
                gate.handoff = ""
                gate.session = secrets.token_urlsafe(32)
                return {"ok": True, "session": gate.session, "actions": list(gate.commands)}
            if not gate.session or not hmac.compare_digest(gate.session, token):
                raise _inactive()
            if operation == "check":
                return {"ok": True, "actions": list(gate.commands)}
            if action not in gate.commands:
                raise FeedbackError(HTTPStatus.FORBIDDEN, "该操作未在客户机启用。")
            if gate.process is not None:
                raise FeedbackError(HTTPStatus.TOO_MANY_REQUESTS, "客户机正在执行上一项操作。")
            command = ["/usr/bin/timeout", "--foreground", "--kill-after=1s", f"{_ACTION_SECONDS}s", *gate.commands[action]]
            runtime_dir = f"/run/user/{os.getuid()}"
            process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env={"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin", "SYSTEMD_COLORS": "0", "XDG_RUNTIME_DIR": runtime_dir,
                     "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime_dir}/bus"}, start_new_session=True,
            )
            gate.process = process
        try:
            result = _read_output(process)
            if gate.stopped.is_set():
                raise _inactive()
            return {"ok": True, "result": result}
        except subprocess.TimeoutExpired:
            raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "客户机操作超时，无法确认结果。") from None
        finally:
            with self._lock:
                _kill(process)
                gate.process = None
            process.wait()
            if process.stdout is not None:
                process.stdout.close()


def _query_gate(command: str) -> dict:
    _parse_command(command)
    path = _socket_path()
    try:
        _private_path(path.parent, stat.S_ISDIR)
        _private_path(path, stat.S_ISSOCK)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_SOCKET_TIMEOUT)
            connection.connect(str(path))
            connection.sendall(command.encode("ascii") + b"\n")
            connection.settimeout(_ACTION_SECONDS + 5)
            payload = json.loads(_read_line(connection, _REPLY_BYTES))
    except (FileNotFoundError, ConnectionRefusedError, PermissionError):
        raise _inactive() from None
    except TimeoutError:
        raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "客户机授权通道超时。") from None
    except (OSError, ValueError):
        raise FeedbackError(HTTPStatus.BAD_GATEWAY, "客户机授权通道无法读取操作结果。") from None
    if not isinstance(payload, dict) or type(payload.get("ok")) is not bool:
        raise FeedbackError(HTTPStatus.BAD_GATEWAY, "客户机返回了无效的操作结果。")
    return payload
