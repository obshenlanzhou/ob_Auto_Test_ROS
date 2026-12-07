from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path


ZIP_REMOTE = "https://gitee.com/kong-yue1/ob_Auto_Test_ROS.git"
HTTPS_FALLBACK_HOSTS = {"github.com", "gitee.com"}
UPDATE_CHANNELS = {"refs/heads/main": "stable", "refs/heads/develop": "preview"}
_NUMBER = r"(0|[1-9][0-9]*)"
_CORE_VERSION = rf"v{_NUMBER}\.{_NUMBER}\.{_NUMBER}"
_RELEASE_TAGS = {
    "stable": re.compile(_CORE_VERSION),
    "preview": re.compile(rf"{_CORE_VERSION}-beta\.([1-9][0-9]*)"),
}
_OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_LOCAL_UPDATE_FIELDS = ("current", "branch", "remote", "ref", "source", "channel")
_STALE_UPDATE = "本地或远端版本已变化，请重新检查更新。"


class UpdateError(RuntimeError):
    pass


def _version_key(tag: str, channel: str) -> tuple[tuple[int, str], ...]:
    match = _RELEASE_TAGS[channel].fullmatch(tag)
    # Compare decimal fields without imposing an integer size limit on versions.
    return tuple((len(part), part) for part in match.groups()) if match else ()


def _https_fallback(remote_url: str) -> str | None:
    match = re.fullmatch(
        r"(?:git@([\w.-]+):|ssh://git@([\w.-]+)/)([\w.-]+/[\w.-]+)", remote_url, flags=re.ASCII,
    )
    if not match:
        return None
    scp_host, ssh_host, path = match.groups()
    host = (scp_host or ssh_host).lower()
    if host not in HTTPS_FALLBACK_HOSTS:
        try:
            # Read the effective HostName for an alias without connecting to it.
            config = subprocess.run(
                ["ssh", "-G", "--", f"git@{scp_host or ssh_host}"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if config.returncode:
            return None
        host = next((line.partition(" ")[2].strip().lower() for line in config.stdout.splitlines()
                     if line.startswith("hostname ")), "")
    if host in HTTPS_FALLBACK_HOSTS:
        return f"https://{host}/{path}"
    return None


class RepositoryUpdate:
    """Fast-forward to a published version or to a custom upstream's tip."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._archive_lock = threading.Lock()
        self._archive_status = {"state": "unavailable", "message": "等待初始化 ZIP 工作区。"}

    def _git(self, *args: str, timeout: int = 5) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", SSH_ASKPASS_REQUIRE="never")
        return subprocess.run(
            ["git", "-C", str(self.root), "-c", "credential.interactive=never", *args],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )

    def _is_archive(self) -> bool:
        return not os.path.lexists(self.root / ".git") and (
            self.root / "auto_test_ws" / "run_camera_auto_test_ui.sh"
        ).is_file()

    def initialize_archive(self) -> None:
        if not self._is_archive() or shutil.which("git") is None:
            return
        with self._archive_lock:
            if not self._is_archive():
                return
            self._archive_status = {"state": "initializing", "message": "正在从 Gitee 识别 ZIP 版本…"}
            try:
                self._attach_archive_metadata()
            except UpdateError as exc:
                message = str(exc)
            except subprocess.TimeoutExpired:
                message = "初始化 ZIP 工作区超时，请检查网络后重试。"
            except OSError:
                message = "无法写入 Git 元数据，请检查解压目录的权限和磁盘空间。"
            else:
                message = "ZIP 工作区已初始化。"
            self._archive_status = {"state": "unavailable", "message": message}

    def _attach_archive_metadata(self) -> None:
        with tempfile.TemporaryDirectory(prefix=".orbbec-zip-", dir=self.root) as folder:
            clone = self._git("clone", "--no-checkout", "--single-branch", "--branch", "main",
                              "--no-tags", "--", ZIP_REMOTE, folder, timeout=60)
            if clone.returncode:
                raise UpdateError("无法从 Gitee 获取 ZIP 对应的版本，请检查网络后重试。")
            metadata = Path(folder) / ".git"
            # A shutdown during cloning can leave an older staging directory behind.
            exclude = metadata / "info" / "exclude"
            exclude.parent.mkdir(exist_ok=True)
            with exclude.open("a", encoding="utf-8") as stream:
                stream.write("\n/.orbbec-zip-*/\n")

            def git(*args: str) -> str:
                result = self._git(f"--git-dir={metadata}", f"--work-tree={self.root}",
                                   "-c", "core.hooksPath=/dev/null", *args, timeout=15)
                if result.returncode:
                    raise UpdateError("无法校验 ZIP 工作区，请检查目录权限后重试。")
                return result.stdout

            # Build a snapshot in the temporary index so user files stay intact.
            git("add", "--all", "--", ".")
            snapshot = git("write-tree").strip()
            history = [line.split() for line in git(
                "log", "--first-parent", "--format=%H %T", "refs/remotes/origin/main",
            ).splitlines()]
            revision = next((commit for commit, tree in history if tree == snapshot), "")
            if not revision:
                # Some ZIP extractors drop the executable bits. Compare paths and blobs
                # while retaining the distinction between regular files and symlinks.
                contents = _tree_contents(git("ls-tree", "-rz", snapshot))
                reviewed = set()
                for commit, tree in history:
                    if tree in reviewed:
                        continue
                    reviewed.add(tree)
                    if _tree_contents(git("ls-tree", "-rz", tree)) == contents:
                        revision = commit
                        git("config", "core.filemode", "false")
                        break
            if not revision:
                raise UpdateError("ZIP 文件与 Gitee 的提交不匹配。请保留此目录，并另行克隆仓库。")

            git("update-ref", "refs/heads/main", revision)
            git("read-tree", revision)
            if git("status", "--porcelain", "--untracked-files=normal"):
                raise UpdateError("初始化期间工作区文件发生变化，请重新检查更新。")
            destination = self.root / ".git"
            if not os.path.lexists(destination):
                metadata.rename(destination)

    def local(self) -> dict:
        unavailable = {"enabled": False, "state": "unavailable"}
        try:
            root = self._git("rev-parse", "--show-toplevel")
        except (OSError, subprocess.TimeoutExpired):
            return {**unavailable, "message": "无法运行 Git，请确认 Git 已安装。"}
        if root.returncode or Path(root.stdout.strip()).resolve() != self.root:
            if self._is_archive():
                status = self._archive_status
                return {**unavailable, **status, "retry_initialization": status["state"] != "initializing"}
            return {**unavailable, "message": "在线更新需要通过 Git 克隆测试工具仓库。"}

        current = self._git("rev-parse", "--verify", "HEAD").stdout.strip()
        branch = self._git("symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
        remote = self._git("config", "--get", f"branch.{branch}.remote").stdout.strip()
        ref = self._git("config", "--get", f"branch.{branch}.merge").stdout.strip()
        info = {"current": current, "branch": branch, "remote": remote, "ref": ref}
        if not current or not branch:
            return {**info, **unavailable, "message": "请切换到有提交记录的本地分支。"}
        if not remote or remote == "." or not ref.startswith("refs/heads/"):
            return {**info, **unavailable, "message": "当前分支需要配置远程跟踪分支。"}
        source = self._remote_source(remote)
        if not source:
            return {**info, **unavailable, "message": "无法读取远程仓库地址。"}
        channel = UPDATE_CHANNELS.get(ref, "custom")
        info.update(source=source, channel=channel, current_version=None)
        if channel != "custom":
            info["current_version"] = self._installed_version(info)
        return {**info, "enabled": True, "state": "unchecked"}

    def _remote_source(self, remote: str) -> str:
        url = self._git("remote", "get-url", "--", remote).stdout.strip()
        return hashlib.sha256(url.encode()).hexdigest() if url else ""

    def _remote_git(self, remote: str, *args: str) -> str:
        timed_out = False
        try:
            result = self._git(*args, timeout=15)
        except subprocess.TimeoutExpired:
            timed_out = True
        else:
            if result.returncode == 0:
                return result.stdout
        remote_url = self._git("remote", "get-url", "--", remote).stdout.strip()
        fallback_url = _https_fallback(remote_url)
        if fallback_url:
            try:
                result = self._git("-c", f"url.{fallback_url}.insteadOf={remote_url}", *args, timeout=15)
            except subprocess.TimeoutExpired as exc:
                raise UpdateError("连接远程仓库超时。") from exc
            if result.returncode == 0:
                return result.stdout
        if timed_out:
            raise UpdateError("连接远程仓库超时。")
        raise UpdateError("无法读取远程仓库，请检查网络、仓库地址和 Git 授权。")

    def _fetch(self, remote: str, ref: str) -> str:
        # A private destination avoids changing a user's same-name tag.
        temporary_ref = f"refs/orbbec-ui-update/{uuid.uuid4().hex}"
        options = ("--refmap=",) if ref.startswith("refs/tags/") else ()
        try:
            self._remote_git(remote, "fetch", "--no-tags", "--no-prune", "--no-recurse-submodules",
                             *options, "--", remote, f"{ref}:{temporary_ref}")
            result = self._git("rev-parse", "--verify", f"{temporary_ref}^{{commit}}")
            if result.returncode == 0:
                return result.stdout.strip()
            raise UpdateError("远程引用没有指向有效的提交，请重新检查更新。")
        except subprocess.TimeoutExpired as exc:
            raise UpdateError("连接远程仓库超时。") from exc
        finally:
            self._git("update-ref", "-d", temporary_ref)

    def _published_tags(self, remote: str, channel: str) -> list[tuple[str, str]]:
        listing = self._remote_git(remote, "ls-remote", "--tags", "--", remote, "refs/tags/v*")
        tags: dict[str, str] = {}
        peeled: dict[str, str] = {}
        for row in listing.splitlines():
            object_id, _, ref = row.partition("\t")
            if not ref.startswith("refs/tags/") or not _OBJECT_ID.fullmatch(object_id):
                continue
            tag = ref.removeprefix("refs/tags/")
            if tag.endswith("^{}"):
                peeled[tag.removesuffix("^{}")] = object_id
            elif _version_key(tag, channel):
                tags[tag] = object_id
        ordered = sorted(tags, key=lambda tag: _version_key(tag, channel), reverse=True)
        return [(tag, peeled.get(tag, tags[tag])) for tag in ordered]

    def _verified_tags_ref(self, info: dict) -> str:
        return f"refs/orbbec-ui-update/verified/{info['source']}/{info['channel']}/"

    def _installed_version(self, info: dict) -> str | None:
        matches = self._git("for-each-ref", f"--points-at={info['current']}",
                            "--format=%(refname:strip=-1)", self._verified_tags_ref(info))
        tags = (tag for tag in matches.stdout.splitlines() if _version_key(tag, info["channel"]))
        tag = max(tags, key=lambda tag: _version_key(tag, info["channel"]), default="")
        return tag[1:] or None

    def _remember_release(self, info: dict, tag: str, revision: str) -> None:
        ref = self._verified_tags_ref(info) + tag
        # Creating the ref conditionally also makes simultaneous checks idempotent.
        if self._git("update-ref", ref, revision, "").returncode:
            saved = self._git("rev-parse", "--verify", "--quiet", ref).stdout.strip()
            if saved and saved != revision:
                raise UpdateError("发布标签指向的提交已变化，请重新检查更新或联系维护者。")
            if not saved:
                raise UpdateError("无法保存已验证的版本，请检查 Git 元数据目录的权限和磁盘空间。")

    def _is_ancestor(self, older: str, newer: str) -> bool:
        return self._git("merge-base", "--is-ancestor", older, newer).returncode == 0

    def _is_shallow(self) -> bool:
        return self._git("rev-parse", "--is-shallow-repository").stdout.strip() == "true"

    def _release_target(self, info: dict, upstream: str) -> tuple[str, str] | None:
        remote, channel, current = info["remote"], info["channel"], info["current"]
        tags = self._published_tags(remote, channel)
        target = None
        installed = None
        for tag, revision in tags:
            if target and revision != current:
                continue
            if not self._is_ancestor(revision, upstream):
                continue
            if self._fetch(remote, f"refs/tags/{tag}") != revision:
                raise UpdateError(_STALE_UPDATE)
            if not target:
                target = (tag, revision)
            if revision == current:
                installed = (tag, revision)
                break
        if self._remote_source(remote) != info["source"]:
            raise UpdateError(_STALE_UPDATE)
        if target:
            self._remember_release(info, *target)
        if installed and installed != target:
            self._remember_release(info, *installed)
        info["current_version"] = self._installed_version(info)
        if not target and tags and self._is_shallow():
            raise UpdateError("无法确认发布提交的历史，请补齐浅克隆历史后重试。")
        return target

    def _working_tree_blocker(self) -> str:
        git_dir = self._git("rev-parse", "--absolute-git-dir")
        if git_dir.returncode:
            raise UpdateError("无法读取 Git 仓库状态。")
        root = Path(git_dir.stdout.strip())
        if any((root / marker).exists() for marker in (
            "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer",
        )):
            return "请先完成当前 Git 操作。"
        status = self._git("status", "--porcelain", "--untracked-files=normal")
        if status.returncode:
            raise UpdateError("无法读取工作区状态。")
        return "工作区有本地改动，请处理后再更新。" if status.stdout else ""

    def check(self) -> dict:
        info = self.local()
        if info.get("retry_initialization"):
            self.initialize_archive()
            info = self.local()
        if not info["enabled"]:
            return info
        current = info["current"]
        latest = self._fetch(info["remote"], info["ref"])
        official = info["channel"] != "custom"
        info.update(latest_tag=None, latest_version=None)
        if official:
            target = self._release_target(info, latest)
            if target is None:
                return {**info, "state": "no_release", "message": "当前更新源暂无此渠道发布版本。"}
            tag, latest = target
            info.update(latest_tag=tag, latest_version=tag[1:])
        info["latest"] = latest
        if current == latest:
            message = "当前已是最新发布版本。" if official else "当前已是远端最新版本。"
            return {**info, "state": "current", "message": message}
        blocker = self._working_tree_blocker()
        if blocker:
            return {**info, "state": "blocked", "message": blocker}
        installed = info["current_version"]
        if official and installed and (
            _version_key(info["latest_tag"], info["channel"]) < _version_key(f"v{installed}", info["channel"])
        ):
            return {**info, "state": "blocked", "message": "当前版本号已领先此来源的最新发布版本。"}
        if not self._is_ancestor(current, latest):
            if official and self._is_ancestor(latest, current):
                message = "当前提交已领先最新发布版本，无法快进更新。"
            elif official and self._is_shallow():
                message = "无法确认提交的祖先关系，请补齐浅克隆历史后重试。"
            else:
                message = "本地分支有远端未包含的提交，无法快进更新。"
            return {**info, "state": "blocked", "message": message}
        return {**info, "state": "available", "message": "发现新版本，更新后会重启 Web UI。"}

    def apply(self, expected: dict) -> str:
        if not expected.get("current") or not expected.get("latest"):
            raise UpdateError("请先检查更新。")
        local = self.local()
        if any(local.get(key) != expected.get(key) for key in _LOCAL_UPDATE_FIELDS):
            raise UpdateError(_STALE_UPDATE)
        info = self.check()
        if any(expected.get(key) != info.get(key) for key in (*_LOCAL_UPDATE_FIELDS, "latest", "latest_tag")):
            raise UpdateError(_STALE_UPDATE)
        if info["state"] != "available":
            raise UpdateError(info["message"])
        local = self.local()
        if any(local.get(key) != info[key] for key in _LOCAL_UPDATE_FIELDS):
            raise UpdateError("本地分支已变化，请重新检查更新。")
        blocker = self._working_tree_blocker()
        if blocker:
            raise UpdateError(blocker)
        latest = info["latest"]
        merged = self._git("-c", "merge.autostash=false", "-c", "core.hooksPath=/dev/null", "merge",
                           "--ff-only", "--no-edit", "--no-overwrite-ignore", latest, timeout=30)
        if merged.returncode:
            raise UpdateError("快进更新失败，请检查 Git 工作区后重试。")
        return latest


def _tree_contents(entries: str) -> dict:
    contents = {}
    for entry in entries.split("\0"):
        if entry:
            metadata, path = entry.split("\t", 1)
            mode, _, object_id = metadata.split()
            contents[path] = ("100644" if mode == "100755" else mode, object_id)
    return contents
