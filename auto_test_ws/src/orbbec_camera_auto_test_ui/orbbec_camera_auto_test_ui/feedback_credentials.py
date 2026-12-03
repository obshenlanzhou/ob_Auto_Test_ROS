"""Protect SSH passwords queued for the feedback worker."""

from __future__ import annotations

import os
import stat
import tempfile
from http import HTTPStatus
from pathlib import Path

from .feedback import FeedbackError


def _read_key(path: Path) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise PermissionError
        key = stream.read(45)
    if len(key) != 44:
        raise ValueError
    return key


def _create_key(path: Path, key: bytes) -> None:
    # Publish the complete key at once and keep the first key if requests race.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".feedback-ssh-") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(key)
        stream.flush()
        os.fsync(stream.fileno())
        try:
            os.link(stream.name, path)
        except FileExistsError:
            pass


def _cipher(*, create: bool):
    from cryptography.fernet import Fernet

    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state").expanduser()
    directory = state / "orbbec-auto-test"
    if create:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise PermissionError
    path = directory / "feedback-ssh.key"
    try:
        key = _read_key(path)
    except FileNotFoundError:
        if not create:
            raise
        _create_key(path, Fernet.generate_key())
        key = _read_key(path)
    return Fernet(key)


def seal_ssh_password(password: str) -> bytes:
    try:
        return _cipher(create=True).encrypt(password.encode("utf-8"))
    except (ImportError, OSError, ValueError):
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "反馈接收服务暂时无法保存 SSH 登录凭据。") from None


def open_ssh_password(sealed: bytes) -> str:
    try:
        from cryptography.fernet import InvalidToken

        return _cipher(create=False).decrypt(sealed).decode("utf-8")
    except ImportError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "反馈接收服务缺少 SSH 凭据处理组件。") from None
    except (OSError, TypeError, ValueError, InvalidToken):
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "反馈接收服务暂时无法读取 SSH 登录凭据。") from None
