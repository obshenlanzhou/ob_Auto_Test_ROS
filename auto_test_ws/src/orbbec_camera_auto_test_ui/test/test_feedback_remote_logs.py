import io
import logging
import stat
import sys
from http import HTTPStatus
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from orbbec_camera_auto_test_ui import feedback_remote_logs as remote
from orbbec_camera_auto_test_ui.feedback import FeedbackError


def test_remote_log_is_bounded_and_scrubbed():
    password = " p@ss+字 "
    raw = ("old line\n" * 2000 + f"ERROR frame dropped {password}\n"
           "Authorization: Bearer private-token\n").encode()
    path = PurePosixPath("/workspace/auto_test_ws/results/ui_runs/run1/ui_stdout.log")
    sftp = MagicMock()
    info = SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_size=len(raw))
    sftp.lstat.return_value = info
    sftp.normalize.return_value = str(path)
    stream = sftp.open.return_value.__enter__.return_value
    stream.stat.return_value = info
    contents = io.BytesIO(raw)
    stream.seek.side_effect = contents.seek
    stream.read.side_effect = contents.read

    evidence = remote._read_log(sftp, path, password)

    sftp.open.assert_called_once_with(str(path), "rb")
    stream.seek.assert_called_once_with(len(raw) - remote._LOG_BYTES)
    stream.read.assert_called_once_with(remote._LOG_BYTES)
    assert "ERROR frame dropped" in evidence["log_tail"]
    assert password.strip() not in evidence["log_tail"]
    assert "private-token" not in evidence["log_tail"]


@pytest.mark.parametrize("mode, normalized", [
    (stat.S_IFLNK, "/run/ui_stdout.log"),
    (stat.S_IFREG, "/outside/ui_stdout.log"),
])
def test_remote_log_ignores_symlinks(mode, normalized):
    sftp = MagicMock()
    sftp.lstat.return_value.st_mode = mode
    sftp.normalize.return_value = normalized

    assert remote._read_log(sftp, PurePosixPath("/run/ui_stdout.log"), "secret") == {}
    sftp.open.assert_not_called()


@pytest.fixture
def ssh_client(monkeypatch):
    client = MagicMock()
    paramiko = SimpleNamespace(
        SSHClient=MagicMock(return_value=MagicMock(**{"__enter__.return_value": client})),
        SSHException=type("SSHException", (Exception,), {}),
        SFTPError=type("SFTPError", (Exception,), {}),
        BadHostKeyException=type("BadHostKeyException", (Exception,), {}),
        AuthenticationException=type("AuthenticationException", (Exception,), {}),
        hostkeys=SimpleNamespace(InvalidHostKey=type("InvalidHostKey", (Exception,), {})),
    )
    monkeypatch.setitem(sys.modules, "paramiko", paramiko)
    connect = MagicMock()
    monkeypatch.setattr(remote.socket, "create_connection", connect)
    return client, connect, paramiko


def test_password_is_never_sent_to_unregistered_host(ssh_client):
    client, connect, _ = ssh_client
    client.get_host_keys.return_value.lookup.return_value = None

    with pytest.raises(FeedbackError) as exc:
        remote.fetch_remote_log("192.0.2.10", "test", 2222, "secret", "/results", "run1")

    assert exc.value.status == HTTPStatus.FORBIDDEN
    client.get_host_keys.return_value.lookup.assert_called_once_with("[192.0.2.10]:2222")
    connect.assert_not_called()
    client.connect.assert_not_called()


def test_known_hosts_read_error_is_generic_and_precedes_connection(ssh_client):
    client, connect, paramiko = ssh_client
    client.get_host_keys.return_value.load.side_effect = paramiko.hostkeys.InvalidHostKey("private-record")

    with pytest.raises(FeedbackError) as exc:
        remote.fetch_remote_log("192.0.2.10", "test", 2222, "secret", "/results", "run1")

    assert exc.value.status == HTTPStatus.SERVICE_UNAVAILABLE
    assert "private-record" not in str(exc.value)
    connect.assert_not_called()


def test_sftp_errors_and_ssh_logs_do_not_expose_server_text(ssh_client, caplog):
    client, _, paramiko = ssh_client
    caplog.set_level(logging.DEBUG)

    def open_sftp():
        channel = client.set_log_channel.call_args.args[0]
        logging.getLogger(channel).error("private-server-banner")
        logging.getLogger(f"{channel}.sftp").error("private-server-packet")
        raise paramiko.SFTPError("private-server-error")

    client.open_sftp.side_effect = open_sftp

    with pytest.raises(FeedbackError) as exc:
        remote.fetch_remote_log("192.0.2.10", "test", 2222, "secret", "/results", "run1")

    assert exc.value.status == HTTPStatus.BAD_GATEWAY
    assert "private-server" not in str(exc.value)
    assert "private-server" not in caplog.text


def test_password_alone_must_complete_authentication_even_without_a_run(ssh_client):
    client, _, _ = ssh_client
    client.get_transport.return_value.is_authenticated.return_value = False

    with pytest.raises(FeedbackError) as exc:
        remote.fetch_remote_log("192.0.2.10", "test", 2222, "secret", "/results", "")

    assert exc.value.status == HTTPStatus.UNAUTHORIZED
    client.open_sftp.assert_not_called()
