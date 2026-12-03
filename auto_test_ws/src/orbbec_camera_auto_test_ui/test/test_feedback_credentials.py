import stat
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus

import pytest

from orbbec_camera_auto_test_ui.feedback import FeedbackError
from orbbec_camera_auto_test_ui.feedback_credentials import open_ssh_password, seal_ssh_password


@pytest.fixture
def key_path(tmp_path, monkeypatch):
    pytest.importorskip("cryptography.fernet")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    return tmp_path / "orbbec-auto-test" / "feedback-ssh.key"


def test_concurrent_submissions_share_one_private_key(key_path):
    passwords = [f"  示例密码 {index}  " for index in range(12)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        tokens = list(pool.map(seal_ssh_password, passwords))

    assert stat.S_IMODE(key_path.stat().st_mode) == 0o600
    assert list(key_path.parent.iterdir()) == [key_path]
    assert all(password.encode() not in token for password, token in zip(passwords, tokens, strict=True))
    assert [open_ssh_password(token) for token in tokens] == passwords


def test_opening_a_record_after_key_loss_does_not_replace_the_key(key_path):
    token = seal_ssh_password("test-password")
    key_path.unlink()

    with pytest.raises(FeedbackError) as error:
        open_ssh_password(token)

    assert error.value.status == HTTPStatus.SERVICE_UNAVAILABLE
    assert not key_path.exists()


def test_rejects_bad_permissions_and_symlinks(key_path):
    token = seal_ssh_password("test-password")
    key_path.chmod(0o644)
    with pytest.raises(FeedbackError):
        open_ssh_password(token)

    target = key_path.with_suffix(".original")
    key_path.rename(target)
    target.chmod(0o600)
    key_path.symlink_to(target)
    with pytest.raises(FeedbackError):
        seal_ssh_password("another-password")
    assert key_path.is_symlink()
