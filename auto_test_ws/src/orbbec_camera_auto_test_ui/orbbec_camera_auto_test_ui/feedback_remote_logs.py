"""Read standard test logs over SFTP using the reporter's SSH password."""

from __future__ import annotations

import logging
import re
import socket
import stat
import threading
from http import HTTPStatus
from itertools import islice
from pathlib import PurePosixPath

from .feedback import FeedbackError
from .issue_analysis import _text


_CONNECT_TIMEOUT = 3
_SSH_DEADLINE = 10
_LOG_BYTES = 6000
_DIRECTORY_ENTRIES = 128
_ATTEMPT_DIR = re.compile(r"test_[0-9]{4,8}")
_LAUNCH_FILENAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}\.launch\.log")
_SSH_LOG_CHANNEL = f"{__name__}.transport"

# Paramiko can log device-supplied SSH banners, disconnect reasons and packet data.
logging.getLogger(_SSH_LOG_CHANNEL).disabled = True
logging.getLogger(f"{_SSH_LOG_CHANNEL}.sftp").disabled = True


def _shutdown_connection(connection: socket.socket) -> None:
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _read_log(sftp, path: PurePosixPath, password: str) -> str:
    filename = str(path)
    try:
        mode = sftp.lstat(filename).st_mode
        if mode is None or not stat.S_ISREG(mode) or sftp.normalize(filename) != filename:
            return ""
        with sftp.open(filename, "rb") as stream:
            attributes = stream.stat()
            if attributes.st_mode is None or not stat.S_ISREG(attributes.st_mode) or not attributes.st_size:
                return ""
            offset = max(0, attributes.st_size - _LOG_BYTES)
            stream.seek(offset)
            raw = stream.read(_LOG_BYTES)
    except FileNotFoundError:
        return ""

    if offset:
        raw = raw.partition(b"\n")[2]
    content = raw.replace(password.encode("utf-8"), b"[redacted]").decode("utf-8", errors="replace")
    return _text(content, _LOG_BYTES).replace(password, "")


def _matching_entries(sftp, path: PurePosixPath, pattern: re.Pattern, matches_type) -> list[str]:
    directory = str(path)
    try:
        mode = sftp.lstat(directory).st_mode
        if mode is None or not stat.S_ISDIR(mode) or sftp.normalize(directory) != directory:
            return []
        entries = sftp.listdir_iter(directory, read_aheads=1)
        return [
            entry.filename for entry in islice(entries, _DIRECTORY_ENTRIES)
            if entry.st_mode is not None and matches_type(entry.st_mode) and pattern.fullmatch(entry.filename)
        ]
    except FileNotFoundError:
        return []


def _read_launch_log(sftp, run: PurePosixPath, password: str) -> dict:
    logs = run / "logs"
    standard_log = logs / "camera.launch.log"
    if content := _read_log(sftp, standard_log, password):
        return {"filename": "logs/camera.launch.log".replace(password, "[已隐藏]"), "content": content}

    attempts = _matching_entries(sftp, logs, _ATTEMPT_DIR, stat.S_ISDIR)
    for attempt in reversed(sorted(attempts, key=lambda name: int(name[5:]))[-4:]):
        launch_dir = logs / attempt
        names = _matching_entries(sftp, launch_dir, _LAUNCH_FILENAME, stat.S_ISREG)
        for name in sorted(names)[:4]:
            log_path = launch_dir / name
            if content := _read_log(sftp, log_path, password):
                filename = log_path.relative_to(run).as_posix().replace(password, "[已隐藏]")
                return {"filename": filename, "content": content}
    return {}


def fetch_remote_log(host: str, username: str, port: int, password: str, results_root: str, run_id: str) -> dict:
    """Read bounded UI and launch log excerpts for one run."""
    try:
        import paramiko
    except ImportError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "反馈接收服务尚未安装 SSH 日志采集组件。") from None

    run = PurePosixPath(results_root) / run_id
    authenticated = False
    try:
        with paramiko.SSHClient() as client:
            client.set_log_channel(_SSH_LOG_CHANNEL)
            # A fresh client has no host-key file, so this policy accepts the peer key in memory only.
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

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
                        evidence = {}
                        if content := _read_log(sftp, run / "ui_stdout.log", password):
                            evidence["log_tail"] = content
                        if launch_log := _read_launch_log(sftp, run, password):
                            evidence["launch_log"] = launch_log
                        return evidence
                finally:
                    deadline.cancel()
    except FeedbackError:
        raise
    except paramiko.AuthenticationException:
        raise FeedbackError(HTTPStatus.UNAUTHORIZED, "SSH 登录失败，请核对测试电脑的登录密码。") from None
    except TimeoutError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "连接测试电脑超时，请确认 SSH 服务可以从反馈接收服务访问。") from None
    except (OSError, EOFError, ValueError, paramiko.SSHException, paramiko.SFTPError):
        if authenticated:
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, "远程日志读取失败，请确认测试电脑的 SFTP 服务和日志权限。") from None
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法连接测试电脑，请确认 SSH 服务可以从反馈接收服务访问。") from None
