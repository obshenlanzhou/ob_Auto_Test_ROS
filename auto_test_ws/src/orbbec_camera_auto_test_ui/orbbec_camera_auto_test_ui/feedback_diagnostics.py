from __future__ import annotations

import json
import math
import os
import platform
import pwd
import re
import socket
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http import HTTPStatus
from ipaddress import ip_address
from pathlib import Path, PurePosixPath

import psutil

from orbbec_camera_auto_test.core.environment_info import _read_cpu_model
from orbbec_camera_auto_test.core.transport_config import read_transport_config

from .device_info import DeviceQueryError
from .feedback import (
    CHECKOUT_ROOT, DIAGNOSTICS_VERSION, RUN_ID_PATTERN, SUMMARY_MAX_BYTES, FeedbackError,
    encode_diagnostics, read_diagnostics, read_summary,
)
from .file_preview import read_text_head, read_text_tail
from .run_manager import MODE_CONFIG_KEYS, STANDALONE_ROOT, setup_defaults
from .standalone import manifest_catalog


USB_DEVICES = Path("/sys/bus/usb/devices")
FRAMEWORK_FIELDS = set(MODE_CONFIG_KEYS) | {"ros_version", "ros_setup", "camera_setup", "mode"}
HOST_FIELDS = {"os", "kernel", "architecture", "cpu_model", "logical_cpus", "total_memory_gb",
               "python_version", "ros_version", "ros_distro", "camera_driver_version", "ob_sdk_version"}
CAMERA_FIELDS = {"name", "camera_name", "camera_model", "pid", "serial", "serial_number", "connection",
                 "firmware_version", "hardware_version", "usb_port", "preset_version",
                 "sdk_version", "ob_sdk_version", "ros_sdk_version", "device_presets", "color_presets"}
SECRET_KEY = re.compile(r"password|passwd|token|secret|credential|private[-_]?key|api[-_]?key|authorization", re.I)
SECRET_TEXT = re.compile(
    r"(?im)(\b[\w-]*(?:password|passwd|token|secret|api[-_]?key|authorization)[\w-]*[ \t]*(?::=|:|=)[ \t]*)"
    r"(?:Bearer[ \t]+)?(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]+)",
)
URL_CREDENTIALS = re.compile(r"(https?://)[^\s/@]+@", re.I)


def _clean_text(value: str) -> str:
    return URL_CREDENTIALS.sub(r"\1[已隐藏]@", SECRET_TEXT.sub(r"\1[已隐藏]", value))


def _compact(value, depth: int = 0):
    if depth >= 5:
        return None
    if isinstance(value, dict):
        return {
            key: _compact(item, depth + 1)
            for key, item in list(value.items())[:96] if isinstance(key, str) and len(key) <= 100
            and not SECRET_KEY.search(key)
        }
    if isinstance(value, list):
        return [_compact(item, depth + 1) for item in value[:24]]
    if isinstance(value, str):
        return _clean_text(value[:1800].encode("utf-8", errors="replace").decode("utf-8"))
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value if isinstance(value, (bool, int, float)) else None


def _select_fields(data, keys: set[str]) -> dict:
    if not isinstance(data, dict):
        return {}
    return _compact({key: value for key, value in data.items() if key in keys and value not in (None, "")})


def _artifact(directory: Path, name: str) -> Path | None:
    path = (directory / name).resolve()
    return path if path.is_relative_to(directory) and path.is_file() else None


def _json_artifact(directory: Path, name: str) -> dict:
    path = _artifact(directory, name)
    if path is None:
        return {}
    try:
        with path.open("rb") as stream:
            raw = stream.read(128 * 1024 + 1)
        data = json.loads(raw) if len(raw) <= 128 * 1024 else None
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _run_directory(root: Path, run_id: str) -> Path:
    if not RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError("请选择有效的历史运行。")
    path = root.resolve() / run_id
    if path.is_symlink() or not path.is_dir():
        raise FileNotFoundError(run_id)
    return path


def _summary_artifact(directory: Path, name: str) -> Path | None:
    if (directory / name).is_symlink():
        return None
    path = _artifact(directory, name)
    return path if path and path.name == "summary.md" else None


def feedback_task_summary(root: Path, run_id: str, name: str | None, active_run: dict) -> dict:
    directory = _run_directory(root, run_id)
    if name is None:
        saved = _json_artifact(directory, "ui_request.json")
        status = _json_artifact(directory, "ui_status.json")
        if active_run.get("run_id") == run_id:
            status = {**status, **active_run}
        task = {"run_id": run_id, **{
            key: str(status.get(key) or saved.get(key) or "")[:120] for key in ("status", "mode", "test_id")
        }}
        reports = sorted(
            (path.relative_to(directory).as_posix() for path in directory.rglob("summary.md")
             if _summary_artifact(directory, path.relative_to(directory).as_posix())),
            key=lambda path: (path.count("/"), path),
        )
        return {"task": task, "reports": reports[:100]}

    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or relative.name != "summary.md" or len(name) > 320:
        raise ValueError("请选择有效的 summary.md。")
    path = _summary_artifact(directory, relative.as_posix())
    if path is None:
        raise FileNotFoundError(relative)
    with path.open("rb") as stream:
        raw = stream.read(SUMMARY_MAX_BYTES + 1)
    if len(raw) > SUMMARY_MAX_BYTES:
        raise FeedbackError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "summary.md 超过 256 KiB。")
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("summary.md 必须使用 UTF-8 编码。") from exc
    return {"filename": "summary.md", "content": read_summary(content), "source": relative.as_posix()}


def _local_command_output(command: list[str]) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=2, check=False)
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def local_ssh_info() -> dict:
    hostname = socket.gethostname()
    username = pwd.getpwuid(os.geteuid()).pw_name
    try:
        with Path("/proc/net/route").open(encoding="utf-8") as stream:
            default_interfaces = {line.split()[0] for line in stream if re.match(r"^\S+\s+00000000\s", line)}
    except OSError:
        default_interfaces = set()
    addresses = []
    interfaces = psutil.net_if_stats()
    for interface, items in psutil.net_if_addrs().items():
        if interface not in interfaces or not interfaces[interface].isup:
            continue
        for item in items:
            if item.family not in {socket.AF_INET, socket.AF_INET6}:
                continue
            address = ip_address(item.address.split("%", 1)[0])
            if address.is_loopback or address.is_link_local or address.is_multicast or address.is_unspecified:
                continue
            addresses.append((interface not in default_interfaces, address.version != 4, str(address)))
    candidates = list(dict.fromkeys(address for _, _, address in sorted(addresses)))[:16]

    listeners = {}
    for line in _local_command_output(["ss", "-H", "-ltnp"]).splitlines():
        columns = line.split(maxsplit=5)
        if len(columns) >= 5 and (port := columns[3].rsplit(":", 1)[-1]).isdigit():
            listeners[int(port)] = listeners.get(int(port), False) or '"sshd' in line
    socket_config = _local_command_output(["systemctl", "show", "--property=Listen", "--value", "ssh.socket", "sshd.socket"])
    configured = {int(port) for port in re.findall(r":(\d+)\s+\(Stream\)", socket_config)}
    active = sorted({port for port, sshd in listeners.items() if sshd} | (configured & listeners.keys()))
    ports = active or sorted(configured) or [22]
    return {"hostname": hostname, "host": candidates[0] if candidates else hostname, "addresses": candidates,
            "username": username, "port": ports[0], "port_detected": bool(active), "ports": ports}


def _run_evidence(directory: Path, include_log: bool) -> dict:
    evidence = {"artifacts": []}
    iterations = sorted(
        (path.name for path in directory.glob("iteration_*") if re.fullmatch(r"iteration_\d+", path.name)),
        key=lambda name: int(name.split("_")[1]), reverse=True,
    )[:2]
    prefixes = ["", "functional/", "performance/", *(f"{name}/" for name in iterations),
                *(f"{name}/{mode}/" for name in iterations for mode in ("functional", "performance"))]
    for prefix in prefixes:
        name = f"{prefix}result.json"
        if _artifact(directory, name):
            evidence["artifacts"].append(name)
        result = _json_artifact(directory, name)
        if result:
            evidence.setdefault("results", {})[name] = _select_fields(result, {"status", "error", "duration_seconds"})
            env = result.get("environment")
            if isinstance(env, dict):
                evidence.setdefault("recorded_host", {}).update(_select_fields(env.get("host"), HOST_FIELDS))
                cameras = env.get("cameras")
                if not isinstance(cameras, list):
                    cameras = [env.get("camera")]
                recorded = [_select_fields(camera, CAMERA_FIELDS) for camera in cameras[:16]]
                known = evidence.setdefault("recorded_cameras", [])
                known.extend(camera for camera in recorded if camera and camera not in known and len(known) < 16)

    remaining = 6600
    for prefix in prefixes:
        name = f"{prefix}summary.md"
        if path := _artifact(directory, name):
            evidence["artifacts"].append(name)
            if remaining == 0:
                continue
            try:
                size = min(remaining, 2200)
                text = _clean_text(read_text_head(path, size))
                evidence.setdefault("reports", {})[name] = text
                remaining = max(0, remaining - len(text.encode("utf-8")))
            except OSError:
                continue
    for prefix in prefixes:
        name = f"{prefix}transport_camera_config.yaml"
        if path := _artifact(directory, name):
            evidence["artifacts"].append(name)
            try:
                if path.stat().st_size <= 8000:
                    _, config = read_transport_config(path)
                    evidence["transport_camera_plan"] = _compact(config)
                break
            except (OSError, ValueError):
                continue
    if _artifact(directory, "logs/camera.launch.log"):
        evidence["artifacts"].append("logs/camera.launch.log")
    if path := _artifact(directory, "ui_stdout.log"):
        evidence["artifacts"].append("ui_stdout.log")
        if include_log:
            try:
                evidence["log_tail"] = _clean_text(read_text_tail(path, 6000))
            except OSError:
                pass
    return evidence


def _usb_cameras() -> list[dict]:
    def read(path: Path) -> str:
        try:
            with path.open(encoding="utf-8", errors="replace") as stream:
                return stream.read(320).strip()
        except OSError:
            return ""

    cameras = []
    for node in sorted(USB_DEVICES.glob("*")):
        if read(node / "idVendor").lower() != "2bc5":
            continue
        cameras.append({
            "name": read(node / "product"), "pid": read(node / "idProduct"), "serial": read(node / "serial"),
            "usb_port": node.name, "speed_mbps": read(node / "speed"), "connection": "USB",
        })
        if len(cameras) == 16:
            break
    return cameras


def remote_log_source(root: Path, run_id: str) -> dict:
    root = root.resolve()
    if not run_id and root.is_dir():
        run_id = max(
            (path.name for path in root.iterdir() if RUN_ID_PATTERN.fullmatch(path.name)
             and path.is_dir() and not path.is_symlink() and (path / "ui_stdout.log").is_file()),
            default="",
        )

    ssh = local_ssh_info()
    try:
        os_name = platform.freedesktop_os_release().get("PRETTY_NAME", platform.system())
    except OSError:
        os_name = platform.system()
    return {
        "username": ssh["username"],
        "port": ssh["port"],
        "results_root": str(root),
        "run_id": run_id,
        "host": {"hostname": ssh["hostname"], "os": os_name, "kernel": platform.release(),
                 "architecture": platform.machine()},
        "usb_cameras": [_select_fields(camera, {"name", "pid", "connection"}) for camera in _usb_cameras()],
    }


def _driver_version(setup: object) -> str:
    if not isinstance(setup, str) or not setup:
        return ""
    root = Path(setup).expanduser().parent
    for prefix in (root, root / "orbbec_camera"):
        path = prefix / "share/orbbec_camera/package.xml"
        if not path.is_file():
            continue
        try:
            with path.open("rb") as stream:
                return ET.fromstring(stream.read(32768)).findtext("version", "").strip()
        except (OSError, ET.ParseError):
            continue
    return ""


def capture_diagnostics(payload: dict, root: Path, current_run: dict, saved: dict, query_devices) -> dict:
    run_id = payload.get("run_id", "")
    if not isinstance(run_id, str):
        raise ValueError("请选择有效的历史运行。")
    source = payload.get("scenario") or {"request": saved}
    status = {}
    evidence = {}
    if run_id:
        directory = _run_directory(root, run_id)
        source = _json_artifact(directory, "ui_request.json")
        status = _json_artifact(directory, "ui_status.json")
        if run_id == current_run.get("run_id"):
            status.update(current_run)
        evidence = _run_evidence(directory, payload.get("include_log") is True)
    if not isinstance(source, dict) or not isinstance(source.get("request"), dict):
        raise ValueError("没有找到该场景的运行参数。")

    raw = source["request"]
    runner_type = "standalone" if source.get("runner_type") == "standalone" else "framework"
    test_id = source["test_id"][:120] if isinstance(source.get("test_id"), str) else ""
    fields = FRAMEWORK_FIELDS
    if runner_type == "standalone":
        manifest = manifest_catalog(STANDALONE_ROOT).get(test_id, {})
        fields = {field["name"] for field in manifest.get("fields", [])} | FRAMEWORK_FIELDS
    parameters = _select_fields(raw, fields | {"ros_domain_id", "ros_localhost_only", "driver_setup"})
    if len(encode_diagnostics(parameters).encode("utf-8", "replace")) > 17000:
        raise ValueError("场景参数过长，请缩短自定义参数或选择一条已记录的运行。")
    scenario = {"source": "history" if run_id else "current", "runner_type": runner_type,
                "mode": str(source.get("mode") or raw.get("mode") or test_id)[:120],
                "test_id": test_id, "parameters": parameters}
    if run_id:
        scenario.update(run_id=run_id, results_dir=str(directory),
                        **_select_fields(status, {"status", "started_at", "ended_at", "exit_code"}))

    try:
        os_info = platform.freedesktop_os_release().get("PRETTY_NAME", platform.system())
    except OSError:
        os_info = platform.system()
    try:
        git = subprocess.run(["git", "-C", str(CHECKOUT_ROOT), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=2, check=True)
        commit = git.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = ""
    try:
        status = subprocess.run(["git", "-C", str(CHECKOUT_ROOT), "status", "--porcelain", "--untracked-files=normal"],
                                capture_output=True, text=True, timeout=2, check=True)
        local_changes = bool(status.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        local_changes = None
    ros_setup = str(parameters.get("ros_setup") or "")
    ros_distro = re.search(r"(?:^|/)opt/ros/([^/]+)/", ros_setup)
    host = {"hostname": socket.gethostname(), "os": os_info, "kernel": platform.release(),
            "architecture": platform.machine(), "python_version": platform.python_version(),
            "cpu_model": _read_cpu_model(), "logical_cpus": os.cpu_count() or 0,
            "total_memory_gb": round(psutil.virtual_memory().total / 1024**3, 2),
            "tool_commit": commit, "tool_has_local_changes": local_changes, "workspace": str(CHECKOUT_ROOT),
            "ros_setup_distro": ros_distro.group(1) if ros_distro else "",
            "driver_package_version": _driver_version(raw.get("camera_setup") or raw.get("driver_setup"))}
    devices = {"usb": _usb_cameras(), "ros2": [], "ros2_status": "not_requested"}
    probe = {key: raw.get(key) for key in ("ros_version", "ros_setup", "ros_domain_id")}
    probe["ros_localhost_only"] = raw.get("ros_localhost_only", True)
    probe["camera_setup"] = raw.get("camera_setup") or raw.get("driver_setup")
    if str(probe.get("ros_version") or "2") == "2":
        defaults = setup_defaults()["2"]
        for key, default_key in (("ros_setup", "ros_setup"), ("camera_setup", "driver_setup")):
            requested = probe[key]
            fallback = defaults[default_key]
            if fallback and Path(fallback).is_file() and (
                not isinstance(requested, str) or not requested or not Path(requested).expanduser().is_file()
            ):
                probe[key] = fallback
        devices["ros2_probe"] = _select_fields(probe, {"ros_setup", "camera_setup", "ros_domain_id", "ros_localhost_only"})
        if version := _driver_version(probe["camera_setup"]):
            devices["ros2_probe"]["driver_package_version"] = version
        try:
            result = query_devices(probe)
            if result is None:
                devices["ros2_status"] = "skipped_while_testing"
            else:
                devices["ros2"] = [_select_fields(item, CAMERA_FIELDS) for item in result.get("devices", [])[:16]]
                devices["ros2_status"] = "queried" if devices["ros2"] else "no_devices"
                if not devices["ros2"] and "openUsbDevice failed" in result.get("output", ""):
                    devices.update(ros2_status="unavailable", ros2_error="ROS 2 驱动无法打开 USB 相机。")
        except (DeviceQueryError, OSError) as exc:
            devices.update(ros2_status="unavailable", ros2_error=_clean_text(str(exc))[:320])

    return read_diagnostics({"schema_version": DIAGNOSTICS_VERSION,
                             "collected_at": datetime.now(timezone.utc).isoformat(), "host": host,
                             "scenario": scenario, "devices": devices, "evidence": evidence})
