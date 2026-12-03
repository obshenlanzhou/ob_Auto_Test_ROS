"""Collect a bounded run log using the reporter's one-time SSH password."""

from __future__ import annotations

import logging
import socket
import stat
import threading
from http import HTTPStatus
from pathlib import Path, PurePosixPath

from .feedback import FeedbackError
from .issue_analysis import _text


_CONNECT_TIMEOUT = 3
_SSH_DEADLINE = 10
_LOG_BYTES = 6000
_SSH_LOG_CHANNEL = f"{__name__}.transport"

# Paramiko can log device-supplied SSH banners, disconnect reasons and packet data.
logging.getLogger(_SSH_LOG_CHANNEL).disabled = True
logging.getLogger(f"{_SSH_LOG_CHANNEL}.sftp").disabled = True


def _shutdown_connection(connection: socket.socket) -> None:
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _read_log(sftp, path: PurePosixPath, password: str) -> dict:
    filename = str(path)
    try:
        mode = sftp.lstat(filename).st_mode
        if mode is None or not stat.S_ISREG(mode) or sftp.normalize(filename) != filename:
            return {}
        with sftp.open(filename, "rb") as stream:
            attributes = stream.stat()
            if attributes.st_mode is None or not stat.S_ISREG(attributes.st_mode) or not attributes.st_size:
                return {}
            offset = max(0, attributes.st_size - _LOG_BYTES)
            stream.seek(offset)
            raw = stream.read(_LOG_BYTES)
    except FileNotFoundError:
        return {}

    if offset:
        raw = raw.partition(b"\n")[2]
    content = raw.replace(password.encode("utf-8"), b"[redacted]").decode("utf-8", errors="replace")
    content = _text(content, _LOG_BYTES).replace(password, "")
    return {"log_tail": content} if content else {}


def fetch_remote_log(host: str, username: str, port: int, password: str, results_root: str, run_id: str) -> dict:
    """Use the verified host key and SFTP to read only this run's UI log."""
    try:
        import paramiko
    except ImportError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "反馈接收服务尚未安装 SSH 日志采集组件。") from None

    host_entry = host if port == 22 else f"[{host}]:{port}"
    path = PurePosixPath(results_root) / run_id / "ui_stdout.log"
    authenticated = False
    try:
        with paramiko.SSHClient() as client:
            client.set_log_channel(_SSH_LOG_CHANNEL)
            # Precheck the service account's registered hosts before opening a socket.
            keys = client.get_host_keys()
            try:
                keys.load(str(Path.home() / ".ssh" / "known_hosts"))
            except FileNotFoundError:
                pass
            except (OSError, ValueError, paramiko.hostkeys.InvalidHostKey):
                raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "反馈接收服务无法读取已登记的 SSH 主机密钥。") from None
            if not keys.lookup(host_entry):
                raise FeedbackError(HTTPStatus.FORBIDDEN, "反馈接收服务尚未登记这台测试电脑的 SSH 主机密钥。")

            with socket.create_connection((host, port), timeout=_CONNECT_TIMEOUT) as connection:
                # Also bound SFTP negotiation and reads if the device stops responding.
                deadline = threading.Timer(_SSH_DEADLINE, _shutdown_connection, args=(connection,))
                deadline.daemon = True
                deadline.start()
                try:
                    client.connect(host, port=port, sock=connection, username=username, password=password,
                                   allow_agent=False, look_for_keys=False, timeout=_CONNECT_TIMEOUT,
                                   banner_timeout=_CONNECT_TIMEOUT, auth_timeout=_CONNECT_TIMEOUT,
                                   channel_timeout=_CONNECT_TIMEOUT)
                    if not client.get_transport().is_authenticated():
                        raise FeedbackError(HTTPStatus.UNAUTHORIZED, "设备的 SSH 登录还需要额外身份验证。")
                    authenticated = True
                    if not run_id:
                        return {}
                    with client.open_sftp() as sftp:
                        sftp.get_channel().settimeout(_CONNECT_TIMEOUT)
                        return _read_log(sftp, path, password)
                finally:
                    deadline.cancel()
    except FeedbackError:
        raise
    except paramiko.BadHostKeyException:
        raise FeedbackError(HTTPStatus.FORBIDDEN, "测试电脑的 SSH 主机密钥与登记记录不一致。") from None
    except paramiko.AuthenticationException:
        raise FeedbackError(HTTPStatus.UNAUTHORIZED, "SSH 登录失败，请核对测试电脑的登录密码。") from None
    except TimeoutError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "连接测试电脑超时，请确认 SSH 服务可以从反馈接收服务访问。") from None
    except (OSError, EOFError, ValueError, paramiko.SSHException, paramiko.SFTPError):
        if authenticated:
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, "远程日志读取失败，请确认测试电脑的 SFTP 服务和日志权限。") from None
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法连接测试电脑，请确认 SSH 服务可以从反馈接收服务访问。") from None
