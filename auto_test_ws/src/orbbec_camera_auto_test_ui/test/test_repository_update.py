from io import BytesIO
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orbbec_camera_auto_test_ui.repository_update import RepositoryUpdate, UpdateError
from orbbec_camera_auto_test_ui import repository_update, server


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def commit(root, name, content):
    (root / name).write_text(content)
    git(root, "add", name)
    git(root, "commit", "-m", content)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def checkout(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init")
    git(source, "symbolic-ref", "HEAD", "refs/heads/main")
    launcher = source / "auto_test_ws/run_camera_auto_test_ui.sh"
    launcher.parent.mkdir()
    launcher.write_text("#!/usr/bin/env bash\n")
    launcher.chmod(0o755)
    (source / ".gitignore").write_text("results/\n")
    git(source, "add", ".gitignore", "auto_test_ws")
    current = commit(source, "version.txt", "original")
    mirror = tmp_path / "mirror"
    git(tmp_path, "clone", "--bare", str(source), str(mirror))
    local = tmp_path / "local"
    git(tmp_path, "clone", "--origin", "gitee", str(mirror), str(local))
    git(source, "remote", "add", "mirror", str(mirror))
    latest = commit(source, "version.txt", "latest")
    git(source, "tag", "-a", "v2.4.0", "-m", "Stable release")
    git(source, "push", "mirror", "main", "refs/tags/v2.4.0")
    return source, local, current, latest


def test_fast_forward_uses_the_configured_upstream(checkout):
    _, local, current, latest = checkout
    updater = RepositoryUpdate(local)
    assert updater.local()["current_version"] is None

    info = updater.check()
    assert (info["state"], info["remote"], info["current"], info["latest"]) == (
        "available", "gitee", current, latest,
    )
    assert (info["channel"], info["latest_version"], info["latest_tag"]) == ("stable", "2.4.0", "v2.4.0")
    assert (local / "version.txt").read_text() == "original"
    assert updater.apply(info) == latest
    assert RepositoryUpdate(local).local()["current_version"] == "2.4.0"
    assert updater.check()["state"] == "current"
    assert (local / "version.txt").read_text() == "latest"
    assert git(local, "status", "--porcelain", "--branch") == "## main...gitee/main"


def test_stable_selects_highest_reachable_tag_not_the_branch_tip(checkout):
    source, local, current, latest = checkout
    git(source, "tag", "v2.9.0", current)
    git(source, "tag", "v2.10.0", latest)
    git(source, "tag", "v2.11.0-beta.1", latest)
    git(source, "tag", "v02.99.0", latest)
    git(source, "tag", "v20.0.0", git(source, "rev-parse", "HEAD^{tree}"))
    git(source, "switch", "-c", "develop", current)
    preview = commit(source, "version.txt", "preview")
    git(source, "tag", "v3.0.0", preview)
    git(source, "switch", "main")
    commit(source, "version.txt", "unreleased")
    git(source, "push", "--tags", "mirror", "main", "develop")
    git(local, "tag", "v2.10.0", current)

    updater = RepositoryUpdate(local)
    info = updater.check()
    assert info["latest"] == latest
    assert info["latest_version"] == "2.10.0"
    assert info["current_version"] == "2.9.0"
    assert updater.apply(info) == latest
    assert git(local, "rev-parse", "refs/tags/v2.10.0") == current
    assert not git(local, "tag", "--list", "v3.0.0")
    assert updater.check()["state"] == "current"


def test_preview_uses_its_source_and_compares_beta_numbers(checkout, tmp_path):
    source, local, current, latest = checkout
    git(source, "switch", "-c", "develop")
    git(source, "tag", "v2.5.0-beta.2", current)
    git(source, "tag", "-a", "v2.5.0-beta.10", latest, "-m", "Preview release")
    commit(source, "version.txt", "unreleased preview")
    github = tmp_path / "github"
    git(tmp_path, "clone", "--bare", str(source), str(github))
    git(local, "remote", "add", "github", str(github))
    git(local, "fetch", "--no-tags", "github")
    git(local, "switch", "-c", "installed-preview", current)
    git(local, "branch", "--set-upstream-to=github/develop")

    updater = RepositoryUpdate(local)
    info = updater.check()
    assert (info["channel"], info["remote"], info["latest"], info["latest_version"]) == (
        "preview", "github", latest, "2.5.0-beta.10",
    )
    assert updater.apply(info) == latest
    assert RepositoryUpdate(local).local()["current_version"] == "2.5.0-beta.10"
    git(local, "switch", "main")
    stable = updater.check()
    assert (stable["channel"], stable["latest"], stable["latest_version"]) == ("stable", latest, "2.4.0")
    updater.apply(stable)
    assert RepositoryUpdate(local).local()["current_version"] == "2.4.0"


def test_custom_upstream_still_tracks_commits(checkout):
    source, local, current, latest = checkout
    git(source, "push", "mirror", "main:refs/heads/test-branch")
    git(local, "fetch", "gitee")
    git(local, "switch", "-c", "local-test", current)
    git(local, "branch", "--set-upstream-to=gitee/test-branch")
    updater = RepositoryUpdate(local)

    info = updater.check()
    assert (info["channel"], info["state"], info["latest"], info["latest_tag"]) == (
        "custom", "available", latest, None,
    )
    assert not info["switchable"]
    with pytest.raises(UpdateError, match="无法切换"):
        updater.check("preview")
    assert updater.apply(info) == latest


@pytest.fixture
def switching_checkout(checkout):
    source, local, original, _ = checkout
    marker = Path("auto_test_ws/src/orbbec_camera_auto_test_ui/orbbec_camera_auto_test_ui/repository_update.py")
    (source / marker).parent.mkdir(parents=True)
    stable = commit(source, marker, "CHANNEL_SWITCH_PROTOCOL = 1\n")
    git(source, "tag", "v2.4.1", stable)
    git(source, "push", "mirror", "main", "refs/tags/v2.4.1")
    git(source, "switch", "-c", "develop")
    preview = commit(source, "version.txt", "preview release")
    git(source, "tag", "v2.5.0-beta.1", preview)
    commit(source, "version.txt", "unreleased preview")
    git(source, "push", "mirror", "develop", "refs/tags/v2.5.0-beta.1")
    git(local, "pull", "--ff-only")
    git(local, "branch", "develop", original)
    return source, local, stable, preview


def test_switch_channels_uses_verified_versions_and_preserves_original_branches(switching_checkout):
    _, local, stable, preview = switching_checkout
    original_develop = git(local, "rev-parse", "refs/heads/develop")
    results = local / "auto_test_ws/results"
    results.mkdir()
    config = results / "ui_config.json"
    config.write_text('{"kept": true}')
    updater = RepositoryUpdate(local)
    assert updater.local()["switchable"]
    assert updater.check()["state"] == "current"

    target = updater.check("preview")
    assert (target["state"], target["channel"], target["target_channel"], target["target_ref"]) == (
        "available", "stable", "preview", "refs/heads/develop",
    )
    assert (target["latest"], target["latest_version"]) == (preview, "2.5.0-beta.1")
    assert target["current_version"] == "2.4.1"
    assert git(local, "rev-parse", "HEAD") == stable
    assert updater.apply(target) == preview
    preview_info = RepositoryUpdate(local).local()
    assert (preview_info["channel"], preview_info["current_version"]) == ("preview", "2.5.0-beta.1")
    assert git(local, "rev-parse", "--abbrev-ref", "@{upstream}") == "gitee/develop"

    target = updater.check("stable")
    assert (target["state"], target["latest"], target["latest_version"]) == ("available", stable, "2.4.1")
    assert updater.apply(target) == stable
    assert updater.local()["channel"] == "stable"
    assert git(local, "rev-parse", "refs/heads/main") == stable
    assert git(local, "rev-parse", "refs/heads/develop") == original_develop
    assert config.read_text() == '{"kept": true}'


def test_switch_channels_when_both_tags_point_to_the_same_commit(switching_checkout):
    source, local, stable, _ = switching_checkout
    git(source, "tag", "v2.5.0-beta.2", stable)
    git(source, "push", "mirror", "refs/tags/v2.5.0-beta.2")
    updater = RepositoryUpdate(local)

    target = updater.check("preview")
    assert (target["state"], target["current"], target["latest"]) == ("available", stable, stable)
    updater.apply(target)
    assert (updater.local()["channel"], updater.local()["current_version"]) == ("preview", "2.5.0-beta.2")


def test_switch_can_advance_the_inactive_target_branch(switching_checkout):
    source, local, _, preview = switching_checkout
    updater = RepositoryUpdate(local)
    assert updater.apply(updater.check("preview")) == preview
    updater.apply(updater.check("stable"))
    newer = commit(source, "version.txt", "second preview release")
    git(source, "tag", "v2.5.0-beta.2", newer)
    git(source, "push", "mirror", "develop", "refs/tags/v2.5.0-beta.2")

    assert updater.apply(updater.check("preview")) == newer
    assert updater.local()["current_version"] == "2.5.0-beta.2"


def test_switch_rejects_a_changed_check_and_a_dirty_worktree(switching_checkout):
    _, local, stable, _ = switching_checkout
    updater = RepositoryUpdate(local)
    with pytest.raises(UpdateError, match="无法切换"):
        updater.check(["preview"])
    checked = updater.check("preview")
    with pytest.raises(UpdateError, match="重新检查"):
        updater.apply({**checked, "target_ref": "refs/heads/main"})

    (local / "version.txt").write_text("local draft")
    with pytest.raises(UpdateError, match="本地改动"):
        updater.apply(checked)
    assert git(local, "rev-parse", "HEAD") == stable
    assert updater.local()["channel"] == "stable"
    assert (local / "version.txt").read_text() == "local draft"


def test_switch_preserves_local_commits_on_the_target_branch(switching_checkout):
    _, local, stable, _ = switching_checkout
    updater = RepositoryUpdate(local)
    updater.apply(updater.check("preview"))
    target_branch = git(local, "symbolic-ref", "HEAD")
    user_commit = commit(local, "version.txt", "local preview commit")
    updater.apply(updater.check("stable"))

    target = updater.check("preview")
    with pytest.raises(UpdateError):
        updater.apply(target)
    assert git(local, "rev-parse", target_branch) == user_commit
    assert git(local, "rev-parse", "HEAD") == stable


def test_switch_does_not_replace_a_user_owned_branch_with_the_reserved_name(switching_checkout):
    _, local, stable, _ = switching_checkout
    updater = RepositoryUpdate(local)
    target = updater.check("preview")
    git(local, "branch", "orbbec-update/develop", stable)

    with pytest.raises(UpdateError):
        updater.apply(target)
    assert git(local, "rev-parse", "refs/heads/orbbec-update/develop") == stable
    assert git(local, "symbolic-ref", "--short", "HEAD") == "main"


def test_switch_rejects_missing_and_incompatible_target_releases(checkout):
    source, local, original, unsupported = checkout
    git(source, "push", "mirror", "main:refs/heads/develop")
    updater = RepositoryUpdate(local)
    assert updater.check("preview")["state"] == "no_release"

    git(source, "tag", "v2.5.0-beta.1", unsupported)
    git(source, "push", "mirror", "refs/tags/v2.5.0-beta.1")
    target = updater.check("preview")
    assert target["state"] == "blocked"
    assert "渠道切换" in target["message"]
    with pytest.raises(UpdateError):
        updater.apply(target)
    assert git(local, "rev-parse", "HEAD") == original


def test_switch_refuses_to_overwrite_ignored_results(switching_checkout):
    source, local, stable, _ = switching_checkout
    relative = Path("auto_test_ws/results/ui_config.json")
    (source / relative).parent.mkdir()
    (source / relative).write_text("preview version file")
    git(source, "add", "--force", "--", str(relative))
    git(source, "commit", "-m", "conflicting preview file")
    git(source, "tag", "v2.5.0-beta.2")
    git(source, "push", "mirror", "develop", "refs/tags/v2.5.0-beta.2")
    (local / relative).parent.mkdir()
    (local / relative).write_text("local test settings")

    updater = RepositoryUpdate(local)
    with pytest.raises(UpdateError):
        updater.apply(updater.check("preview"))
    assert git(local, "rev-parse", "HEAD") == stable
    assert (local / relative).read_text() == "local test settings"


def test_switch_after_zip_initialization(switching_checkout, tmp_path, monkeypatch):
    source, _, stable, preview = switching_checkout
    monkeypatch.setattr(repository_update, "ZIP_REMOTE", str(tmp_path / "mirror"))
    data = subprocess.check_output(["git", "-C", str(source), "archive", "--format=zip", stable])
    directory = tmp_path / "switchable-zip"
    with ZipFile(BytesIO(data)) as zipped:
        zipped.extractall(directory)
    updater = RepositoryUpdate(directory)
    updater.initialize_archive()
    assert updater.local()["current"] == stable

    assert updater.apply(updater.check("preview")) == preview
    assert git(directory, "rev-parse", "--abbrev-ref", "@{upstream}") == "origin/develop"
    assert updater.apply(updater.check("stable")) == stable


def test_no_release_differs_from_remote_failure(checkout, tmp_path):
    _, local, _, _ = checkout
    git(tmp_path / "mirror", "tag", "-d", "v2.4.0")
    updater = RepositoryUpdate(local)
    info = updater.check()
    assert info["state"] == "no_release"
    assert "latest" not in info

    git(local, "remote", "set-url", "gitee", str(tmp_path / "unavailable"))
    with pytest.raises(UpdateError, match="无法读取远程仓库"):
        updater.check()


@pytest.mark.parametrize(("host", "expected"), [
    ("github.com", "https://github.com/owner/tool.git"),
    ("gitee.com", "https://gitee.com/owner/tool.git"),
    ("internal.example", None),
])
def test_https_fallback_resolves_ssh_alias_without_connecting(monkeypatch, host, expected):
    def ssh(args, **kwargs):
        assert args == ["ssh", "-G", "--", "git@tool-alias"]
        return subprocess.CompletedProcess(args, 0, f"user git\nhostname {host}\n")

    monkeypatch.setattr(repository_update.subprocess, "run", ssh)
    assert repository_update._https_fallback("git@tool-alias:owner/tool.git") == expected


def test_update_refuses_to_overwrite_working_tree(checkout):
    _, local, current, _ = checkout
    updater = RepositoryUpdate(local)
    info = updater.check()
    (local / "version.txt").write_text("local draft")
    assert updater.check()["state"] == "blocked"
    with pytest.raises(UpdateError, match="本地改动"):
        updater.apply(info)
    assert (local / "version.txt").read_text() == "local draft"
    assert git(local, "rev-parse", "HEAD") == current


def test_update_refuses_a_diverged_branch(checkout):
    _, local, _, _ = checkout
    current = commit(local, "version.txt", "local commit")
    updater = RepositoryUpdate(local)
    info = updater.check()
    assert info["state"] == "blocked"
    with pytest.raises(UpdateError, match="无法快进"):
        updater.apply(info)
    assert git(local, "rev-parse", "HEAD") == current


def test_update_requires_a_fresh_check_if_new_version_is_published(checkout):
    source, local, current, latest = checkout
    updater = RepositoryUpdate(local)
    info = updater.check()
    assert info["latest"] == latest
    newer = commit(source, "version.txt", "newer")
    git(source, "tag", "v2.4.1")
    git(source, "push", "mirror", "main", "refs/tags/v2.4.1")

    with pytest.raises(UpdateError, match="远端版本已变化"):
        updater.apply(info)
    assert git(local, "rev-parse", "HEAD") == current
    assert updater.check()["latest"] == newer


def test_update_refuses_when_the_same_tag_is_moved(checkout):
    source, local, current, _ = checkout
    updater = RepositoryUpdate(local)
    info = updater.check()
    commit(source, "version.txt", "different release contents")
    git(source, "tag", "--force", "v2.4.0")
    git(source, "push", "mirror", "main", "+refs/tags/v2.4.0")

    with pytest.raises(UpdateError, match="请重新检查更新"):
        updater.apply(info)
    assert git(local, "rev-parse", "HEAD") == current


def test_update_refuses_when_remote_url_changes(checkout, tmp_path):
    _, local, current, _ = checkout
    updater = RepositoryUpdate(local)
    info = updater.check()
    alternate = tmp_path / "alternate"
    git(tmp_path, "clone", "--bare", str(tmp_path / "mirror"), str(alternate))
    git(local, "remote", "set-url", "gitee", str(alternate))

    with pytest.raises(UpdateError, match="远端版本已变化"):
        updater.apply(info)
    assert git(local, "rev-parse", "HEAD") == current


def test_update_refuses_when_current_commit_changes(checkout):
    _, local, _, _ = checkout
    updater = RepositoryUpdate(local)
    info = updater.check()
    current = commit(local, "version.txt", "local commit")

    with pytest.raises(UpdateError, match="本地或远端版本已变化"):
        updater.apply(info)
    assert git(local, "rev-parse", "HEAD") == current


def test_unmarked_install_ahead_of_release_does_not_downgrade(checkout):
    source, local, _, latest = checkout
    ahead = commit(source, "version.txt", "already deployed without a tag")
    git(source, "push", "mirror", "main")
    git(local, "pull", "--ff-only")
    updater = RepositoryUpdate(local)

    info = updater.check()
    assert (info["state"], info["current"], info["latest"]) == ("blocked", ahead, latest)
    with pytest.raises(UpdateError, match="已领先"):
        updater.apply(info)
    assert git(local, "rev-parse", "HEAD") == ahead


def test_known_version_does_not_downgrade_when_remote_tags_change(checkout, tmp_path):
    source, local, _, latest = checkout
    updater = RepositoryUpdate(local)
    assert updater.apply(updater.check()) == latest
    commit(source, "version.txt", "new commit with an older tag")
    git(source, "tag", "v2.3.9")
    git(source, "push", "mirror", "main", "refs/tags/v2.3.9")
    git(tmp_path / "mirror", "tag", "-d", "v2.4.0")

    info = updater.check()
    assert (info["state"], info["current_version"], info["latest_version"]) == ("blocked", "2.4.0", "2.3.9")
    with pytest.raises(UpdateError, match="版本号已领先"):
        updater.apply(info)
    assert git(local, "rev-parse", "HEAD") == latest


def test_checkout_must_be_the_tool_repository_root(checkout):
    _, local, _, _ = checkout
    directory = local / "archive"
    directory.mkdir()
    assert RepositoryUpdate(directory).local()["enabled"] is False


def test_running_tests_block_updates(monkeypatch):
    monkeypatch.setattr(server.MANAGER, "has_active_job", lambda: True)
    with pytest.raises(UpdateError, match="当前测试结束"):
        server.apply_repository_update({})


def test_packaging_results_blocks_updates(monkeypatch):
    monkeypatch.setattr(server.MANAGER, "has_active_job", lambda: False)
    monkeypatch.setattr(server, "PACKAGE_PROGRESS", {"run": {"status": "finalizing"}})
    with pytest.raises(UpdateError, match="打包完成"):
        server.apply_repository_update({})


@pytest.fixture
def archive(checkout, tmp_path, monkeypatch):
    source, _, current, latest = checkout
    monkeypatch.setattr(repository_update, "ZIP_REMOTE", str(tmp_path / "mirror"))
    data = subprocess.check_output(["git", "-C", str(source), "archive", "--format=zip", current])
    directory = tmp_path / "extracted"
    with ZipFile(BytesIO(data)) as zipped:
        zipped.extractall(directory)
    results = directory / "auto_test_ws/results"
    results.mkdir()
    (results / "ui_config.json").write_text('{"retained": true}')
    return directory, current, latest


def test_older_zip_initializes_in_place_and_can_update(archive):
    directory, current, latest = archive
    updater = RepositoryUpdate(directory)
    launcher = directory / "auto_test_ws/run_camera_auto_test_ui.sh"
    launcher_mode = launcher.stat().st_mode

    updater.initialize_archive()

    assert updater.local()["current"] == current
    info = updater.check()
    assert (info["channel"], info["latest"], info["latest_version"]) == ("stable", latest, "2.4.0")
    assert (directory / "version.txt").read_text() == "original"
    assert launcher.stat().st_mode == launcher_mode
    assert git(directory, "status", "--porcelain") == ""
    assert updater.apply(info) == latest
    assert (directory / "auto_test_ws/results/ui_config.json").read_text() == '{"retained": true}'


def test_zip_with_local_edits_is_preserved_and_can_retry(archive):
    directory, current, latest = archive
    updater = RepositoryUpdate(directory)
    version = directory / "version.txt"
    version.write_text("edited after extraction")

    updater.initialize_archive()

    assert "不匹配" in updater.local()["message"]
    assert not (directory / ".git").exists()
    assert not list(directory.glob(".orbbec-zip-*"))
    assert version.read_text() == "edited after extraction"

    version.write_text("original")
    info = updater.check()
    assert (info["state"], info["current"], info["latest"]) == ("available", current, latest)


def test_zip_network_failure_can_retry(archive, tmp_path, monkeypatch):
    directory, current, latest = archive
    updater = RepositoryUpdate(directory)
    monkeypatch.setattr(repository_update, "ZIP_REMOTE", str(tmp_path / "unreachable"))

    updater.initialize_archive()

    assert "请检查网络" in updater.local()["message"]
    assert not (directory / ".git").exists()

    interrupted = directory / ".orbbec-zip-interrupted"
    interrupted.mkdir()
    (interrupted / "partial-clone").write_text("staging")
    monkeypatch.setattr(repository_update, "ZIP_REMOTE", str(tmp_path / "mirror"))
    info = updater.check()
    assert (info["current"], info["latest"]) == (current, latest)
    assert git(directory, "status", "--porcelain") == ""
