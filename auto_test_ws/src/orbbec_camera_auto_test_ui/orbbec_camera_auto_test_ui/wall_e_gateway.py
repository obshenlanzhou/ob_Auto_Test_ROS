"""Lifecycle of a browser owner's private, long-running nanobot Gateway (ROS Python)."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from http import HTTPStatus
from pathlib import Path

from .agent_conversations import CUSTOMER_OWNER_PREFIX
from .feedback import FeedbackError
from .wall_e_config import RESTRICTED, owner_permission_mode, provision_instance


INSTALL_HINT = "请在测试工具服务端运行 auto_test_ws/install_wall_e.sh 安装 WALL-E 的 nanobot 运行环境。"
UNIT_TEMPLATE = "wall-e-nanobot@.service"
START_TIMEOUT = 30
ENTRY = Path(__file__).with_name("wall_e_gateway_entry.py").resolve()


def runtime_python(config_dir: Path) -> Path:
    override = os.environ.get("ORBBEC_NANOBOT_PYTHON")
    # The path of the venv symlink matters: resolving it discards its pyvenv.cfg.
    path = Path(override).expanduser() if override else config_dir / "nanobot-venv/bin/python"
    return path.absolute()


def runtime_available(config_dir: Path) -> bool:
    interpreter = runtime_python(config_dir)
    return interpreter.is_file() and os.access(interpreter, os.X_OK)


def permission_mode(owner_key: str) -> str:
    return owner_permission_mode() if re.fullmatch(r"[0-9a-f]{64}", owner_key) else RESTRICTED


def instance_home(data_dir: Path, owner_key: str) -> Path:
    digest = owner_key.removeprefix(CUSTOMER_OWNER_PREFIX)
    if owner_key != "temporary" and not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid gateway owner key")
    data_dir = data_dir.resolve()
    if override := os.environ.get("ORBBEC_NANOBOT_STATE_DIR"):
        root = Path(override).expanduser().resolve()
    elif any((p / ".git").exists() for p in (data_dir, *data_dir.parents)):
        # nanobot deliberately skips Dream's versioned memory inside a Git checkout.
        state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state").expanduser().absolute()
        checkout = hashlib.sha256(os.fsencode(data_dir)).hexdigest()[:16]
        root = state / "orbbec-auto-test/nanobot" / checkout
    else:
        root = data_dir / "nanobot"
    if owner_key == "temporary":
        return root / "temporary"
    namespace = "customers" if owner_key.startswith(CUSTOMER_OWNER_PREFIX) else "owners"
    return root / namespace / digest


def _socket_path(home: Path) -> Path:
    name = hashlib.sha256(os.fsencode(home)).hexdigest()[:32] + ".sock"
    if run_dir := os.environ.get("XDG_RUNTIME_DIR"):
        path = Path(run_dir) / "orbbec-wall-e" / name
        if path.is_absolute() and len(os.fsencode(path)) <= 100:
            return path
    return Path("/tmp") / f"orbbec-wall-e-{os.getuid()}" / name


def _private_directory(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise OSError("WALL-E directory must be private and owned by this user")


@contextmanager
def _instance_lock(home: Path):
    fd = os.open(home / "gateway.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _listening(path: Path) -> bool:
    if not path.is_socket():
        return False
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        try:
            sock.connect(str(path))
            # Close a valid HTTP exchange instead of aborting an incomplete WS handshake.
            sock.sendall(b"GET /api/health-probe HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
            return sock.recv(12).startswith(b"HTTP/1.")
        except OSError:
            return False


def gateway_endpoint(config_dir: Path, data_dir: Path, owner_key: str) -> tuple[Path, str] | None:
    """Discover a live instance without creating data or launching any process."""
    home = instance_home(data_dir, owner_key)
    path = _socket_path(home)
    if not _listening(path):
        return None
    try:
        with (home / "config.json").open(encoding="utf-8") as handle:
            ws = json.load(handle)["channels"]["websocket"]
        token = ws["token"]
        if ws["unixSocketPath"] == str(path) and isinstance(token, str) and token:
            return path, token
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return None


def _metadata(home: Path, python: Path, mode: str) -> None:
    # The unit's %f is the instance home, including for a non-default ROS/data setup.
    launcher = home / "launch.py"
    if not launcher.is_symlink() or launcher.readlink() != ENTRY:
        with tempfile.TemporaryDirectory(dir=home) as temporary:
            link = Path(temporary) / "launch.py"
            link.symlink_to(ENTRY)
            os.replace(link, launcher)
    env_keys = ["SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE"]
    if mode != RESTRICTED:
        env_keys.append("SSH_AUTH_SOCK")
    settings = {
        "python": str(python), "permission_mode": mode,
        "env": {key: os.environ[key] for key in env_keys if os.environ.get(key)},
    }
    path = home / "launcher.json"
    content = json.dumps(settings, ensure_ascii=False)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    with tempfile.NamedTemporaryFile(dir=home, mode="w", encoding="utf-8", delete=False) as temporary:
        temporary.write(content)
    os.replace(temporary.name, path)


def _systemd_unit(home: Path, config_dir: Path) -> str | None:
    if os.environ.get("ORBBEC_NANOBOT_SERVICE_MODE") == "standalone":
        return None
    template = config_dir.parent / "systemd/user" / UNIT_TEMPLATE
    if not template.is_file() or not shutil.which("systemctl") or not shutil.which("systemd-escape"):
        return None
    unit = subprocess.check_output(
        ["systemd-escape", "--path", f"--template={UNIT_TEMPLATE}", str(home)], text=True, timeout=5,
    ).strip()
    status = subprocess.run(
        ["systemctl", "--user", "show", unit, "--property=FragmentPath", "--value"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5,
    )
    return unit if status.returncode == 0 and status.stdout.strip() == str(template) else None


def _launch(python: Path, home: Path, unit: str | None, *, temporary: bool):
    if unit:
        action = ["start"] if temporary else ["enable", "--now"]
        subprocess.run(["systemctl", "--user", *action, unit], check=True, timeout=20, capture_output=True)
        return None
    # The unmanaged fallback survives the UI process. nanobot itself owns its
    # process lock, PID identity, memory, timers and graceful gateway stop.
    env = {key: os.environ[key] for key in (
        "HOME", "PATH", "LANG", "LC_ALL", "TZ", "XDG_RUNTIME_DIR", "XDG_CACHE_HOME",
        "XDG_DATA_HOME", "XDG_CONFIG_HOME",
    ) if key in os.environ}
    log = home / "gateway.log"
    env["_NANOBOT_BACKGROUND_LOG_PATH"] = str(log)
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "wb") as output:
        process = subprocess.Popen(
            [str(python), "-I", str(ENTRY), str(home)], stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT, cwd=home, env=env, start_new_session=True,
        )
    threading.Thread(target=process.wait, daemon=True).start()
    return process


def _permission_mode_loaded(home: Path, mode: str) -> bool:
    try:
        launch = json.loads((home / "launcher.json").read_text(encoding="utf-8"))
        return launch["permission_mode"] == mode
    except (OSError, KeyError, TypeError, ValueError):
        return False


def _stop(python: Path, home: Path, path: Path, unit: str | None, *, disable: bool = False) -> None:
    if unit:
        action = ["disable", "--now"] if disable else ["stop"]
        subprocess.run(["systemctl", "--user", *action, unit], check=True, timeout=30, capture_output=True)
    # A gateway launched before the user installed the unit may be detached.
    if unit is None or _listening(path):
        subprocess.run([str(python), "-I", "-m", "nanobot", "--home", str(home), "gateway", "stop"],
                       check=True, timeout=35, capture_output=True)


def ensure_gateway(config_dir: Path, data_dir: Path, owner_key: str) -> tuple[Path, str]:
    """Provision once per owner and wait until the native Unix listener accepts requests."""
    if not runtime_available(config_dir):
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, INSTALL_HINT)
    python = runtime_python(config_dir)
    home = instance_home(data_dir, owner_key)
    path = _socket_path(home)
    try:
        _private_directory(home)
        _private_directory(path.parent)
        with _instance_lock(home):
            temporary = owner_key == "temporary"
            customer = owner_key.startswith(CUSTOMER_OWNER_PREFIX)
            mode = permission_mode(owner_key)
            try:
                token = provision_instance(config_dir, home, path, python, temporary=temporary,
                                           customer=customer)
            except (KeyError, TypeError, ValueError) as exc:
                raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "WALL-E 模型或 Gateway 配置无效，请检查配置。") from exc
            listening = _listening(path)
            if listening and (mode == RESTRICTED or _permission_mode_loaded(home, mode)):
                return path, token
            unit = _systemd_unit(home, config_dir)
            if listening:
                # The native tool registry is fixed at startup. Existing local
                # instances need one restart after changing permission mode.
                _stop(python, home, path, unit)
            _metadata(home, python, mode)
            process = _launch(python, home, unit, temporary=temporary)
            deadline = time.monotonic() + START_TIMEOUT
            while time.monotonic() < deadline:
                if _listening(path):
                    return path, token
                if process and process.poll() is not None:
                    break
                time.sleep(0.1)
    except (OSError, subprocess.SubprocessError) as exc:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法启动 WALL-E Gateway，请检查运行环境和服务日志。") from exc
    raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "WALL-E Gateway 未就绪，请检查模型配置和服务日志。")


def stop_gateway(config_dir: Path, data_dir: Path, owner_key: str) -> None:
    home = instance_home(data_dir, owner_key)
    if not home.is_dir():
        return
    with _instance_lock(home):
        unit = _systemd_unit(home, config_dir)
        _stop(runtime_python(config_dir), home, _socket_path(home), unit, disable=True)
