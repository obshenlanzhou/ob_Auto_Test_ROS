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

    content = remote._read_log(sftp, path, password)

    sftp.open.assert_called_once_with(str(path), "rb")
    stream.seek.assert_called_once_with(len(raw) - remote._LOG_BYTES)
    stream.read.assert_called_once_with(remote._LOG_BYTES)
    assert "ERROR frame dropped" in content
    assert password.strip() not in content
    assert "private-token" not in content


@pytest.mark.parametrize("mode, normalized", [
    (stat.S_IFLNK, "/run/ui_stdout.log"),
    (stat.S_IFREG, "/outside/ui_stdout.log"),
])
def test_remote_log_ignores_symlinks(mode, normalized):
    sftp = MagicMock()
    sftp.lstat.return_value.st_mode = mode
    sftp.normalize.return_value = normalized

    assert remote._read_log(sftp, PurePosixPath("/run/ui_stdout.log"), "secret") == ""
    sftp.open.assert_not_called()


@pytest.fixture
def ssh_client(monkeypatch):
    client = MagicMock()
    paramiko = SimpleNamespace(
        SSHClient=MagicMock(return_value=MagicMock(**{"__enter__.return_value": client})),
        AutoAddPolicy=MagicMock(),
        SSHException=type("SSHException", (Exception,), {}),
        SFTPError=type("SFTPError", (Exception,), {}),
        AuthenticationException=type("AuthenticationException", (Exception,), {}),
    )
    monkeypatch.setitem(sys.modules, "paramiko", paramiko)
    connect = MagicMock()
    monkeypatch.setattr(remote.socket, "create_connection", connect)
    return client, connect, paramiko


def test_remote_device_does_not_need_host_key_enrollment(ssh_client):
    client, connect, paramiko = ssh_client

    assert remote.fetch_remote_log("192.0.2.10", "test", 2222, "secret", "/results", "") == {}
    client.set_missing_host_key_policy.assert_called_once_with(paramiko.AutoAddPolicy.return_value)
    client.get_host_keys.assert_not_called()
    client.load_host_keys.assert_not_called()
    client.load_system_host_keys.assert_not_called()
    client.save_host_keys.assert_not_called()
    connect.assert_called_once_with(("192.0.2.10", 2222), timeout=remote._CONNECT_TIMEOUT)
    assert client.connect.call_args.kwargs["password"] == "secret"
    assert client.connect.call_args.kwargs["allow_agent"] is False
    assert client.connect.call_args.kwargs["look_for_keys"] is False


def test_remote_collection_reads_standard_ui_and_latest_attempt_launch_log(ssh_client):
    client, _, _ = ssh_client
    sftp = client.open_sftp.return_value.__enter__.return_value
    run = "/results/run1"
    logs = f"{run}/logs"
    latest = f"{logs}/test_0002"
    files = {
        f"{run}/ui_stdout.log": b"UI test started\n",
        f"{latest}/left-camera.launch.log": b"ERROR camera startup failed with secret\n",
    }
    directories = {
        logs: [("test_0001", stat.S_IFDIR), ("test_0002", stat.S_IFDIR),
               ("test_9999", stat.S_IFLNK), ("../test_9999", stat.S_IFDIR)],
        latest: [("left-camera.launch.log", stat.S_IFREG), ("linked.launch.log", stat.S_IFLNK),
                 ("../../outside.launch.log", stat.S_IFREG), ("other.log", stat.S_IFREG)],
    }

    def file_status(path):
        if path in directories:
            return SimpleNamespace(st_mode=stat.S_IFDIR)
        if path in files:
            return SimpleNamespace(st_mode=stat.S_IFREG, st_size=len(files[path]))
        raise FileNotFoundError(path)

    def open_file(path, mode):
        assert mode == "rb"
        stream = io.BytesIO(files[path])
        stream.stat = lambda: file_status(path)
        return stream

    sftp.lstat.side_effect = file_status
    sftp.normalize.side_effect = lambda path: path
    sftp.open.side_effect = open_file
    sftp.listdir_iter.side_effect = lambda path, read_aheads: (
        SimpleNamespace(filename=name, st_mode=mode) for name, mode in directories[path]
    )

    evidence = remote.fetch_remote_log("192.0.2.10", "test", 22, "secret", "/results", "run1")

    assert evidence["log_tail"] == "UI test started"
    assert evidence["launch_log"]["filename"] == "logs/test_0002/left-camera.launch.log"
    assert "ERROR camera startup failed" in evidence["launch_log"]["content"]
    assert "secret" not in evidence["launch_log"]["content"]
    assert sftp.open.call_count == 2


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
