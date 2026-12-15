#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from _test_protocol import (
    EventWriter,
    artifact_list,
    atomic_write_json,
    collect_test_environment,
    contract_result,
    install_terminal_log,
    iso_now,
    namespace_request,
    parse_camera,
    test_environment_markdown,
)
from _sensor_artifacts import (
    is_hidden_topic,
    select_depth_images,
    SensorCaptureMonitor,
    SensorArtifactPathSequence,
    capture_sensor_artifacts,
    discover_sensor_topics,
    expand_topic_templates,
)

try:
    import yaml
except Exception as exc:  # noqa: BLE001
    yaml = None
    YAML_IMPORT_ERROR = exc
else:
    YAML_IMPORT_ERROR = None


ENV_READY_VAR = "LAUNCH_PARAM_LOAD_STRESS_ENV_READY"
INTERRUPTED = False
TOOL_VERSION = "2.3.1"
TEST_ID = "launch_param_load_stress"
POINT_CLOUD_RESUBSCRIBE_AFTER_SECONDS = 2.0
IMAGE_RESUBSCRIBE_AFTER_PEER_SECONDS = 2.0
IMAGE_RESUBSCRIBE_STARTUP_GRACE_SECONDS = 10.0
DEFAULT_STRESS_LAUNCH_ARGS = {
    "enable_heartbeat": "true",
    "enable_firmware_log": "true",
}


@dataclass
class CameraSpec:
    name: str
    serial_number: str = ""
    usb_port: str = ""
    device_ip: str = ""
    device_port: str = ""
    config_file_path: str = ""


def parse_camera_spec(raw: str) -> "CameraSpec":
    """Parse the unified repeatable --camera KEY=VALUE specification."""
    return CameraSpec(**parse_camera(raw))


PLACEHOLDER_VALUES = {"", "any", "none", "null"}
_LAUNCH_ERROR_RE = re.compile(r"\[(ERROR|FATAL)\]|process has died|Traceback \(most recent call last\)")
STREAM_TOPIC_MAP = {
    "enable_color": "/{camera}/color/image_raw",
    "enable_depth": "/{camera}/depth/image_raw",
    "enable_ir": "/{camera}/ir/image_raw",
    "enable_left_ir": "/{camera}/left_ir/image_raw",
    "enable_right_ir": "/{camera}/right_ir/image_raw",
    "enable_left_color": "/{camera}/left_color/image_raw",
    "enable_right_color": "/{camera}/right_color/image_raw",
}
SERVICE_CHECKS = {
    "color_exposure": ("get_color_exposure", "int"),
    "color_gain": ("get_color_gain", "int"),
    "color_white_balance": ("get_white_balance", "int"),
    "depth_exposure": ("get_depth_exposure", "int"),
    "depth_gain": ("get_depth_gain", "int"),
    "ir_exposure": ("get_ir_exposure", "int"),
    "ir_gain": ("get_ir_gain", "int"),
    "left_ir_exposure": ("get_left_ir_exposure", "int"),
    "left_ir_gain": ("get_left_ir_gain", "int"),
    "right_ir_exposure": ("get_right_ir_exposure", "int"),
    "right_ir_gain": ("get_right_ir_gain", "int"),
    "enable_laser": ("get_laser_status", "bool"),
    "enable_ldp": ("get_ldp_status", "bool"),
    "enable_ptp_config": ("get_ptp_config", "bool"),
    "point_cloud_decimation_filter_factor": ("get_point_cloud_decimation", "int"),
}
SERVICE_TYPES = {
    ("1", "int"): "orbbec_camera/GetInt32",
    ("1", "bool"): "orbbec_camera/GetBool",
    ("1", "string"): "orbbec_camera/GetString",
    ("2", "int"): "orbbec_camera_msgs/srv/GetInt32",
    ("2", "bool"): "orbbec_camera_msgs/srv/GetBool",
    ("2", "string"): "orbbec_camera_msgs/srv/GetString",
}


VERIFICATION_DESCRIPTION = """\
Config file verification map

1. Parameter check
   Every top-level YAML key is checked against the ROS driver parameter after launch.
   ROS2: ros2 param get /<camera_name>/ob_camera_node <param>
   ROS1: rosparam get /<camera_name>/<camera_name>/<param>
   The script normalizes bool/int/float/string values before comparing.

2. Topic behavior check
   These stream switch parameters are also checked by receiving image topics:
"""


def timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class StatusLogger:
    def __init__(self, events: Optional[EventWriter] = None) -> None:
        self.events = events

    def __call__(self, message: str, *, event: str = "log", **fields: Any) -> None:
        print(f"[{timestamp()}] {message}", flush=True)
        if self.events is not None:
            self.events.emit(event, message, **fields)


def emit_cycle_outcome(
    emit: Any,
    message: str,
    *,
    current: int,
    total: Optional[int],
    status: str,
) -> None:
    """Emit one terminal event for a completed or failed test cycle."""
    if status not in {"passed", "failed"}:
        raise ValueError(f"unsupported cycle outcome: {status}")
    emit(
        message,
        event="progress" if status == "passed" else "failure",
        status=status,
        current=current,
        total=total,
        phase="completed-cycle" if status == "passed" else "failed-cycle",
    )


def build_verification_map_text() -> str:
    lines = [VERIFICATION_DESCRIPTION.rstrip()]
    for key, topic in sorted(STREAM_TOPIC_MAP.items()):
        lines.append(f"   - {key}: {topic}")
    lines.extend(
        [
            "",
            "   Expected true: one image message must be received before --topic-timeout.",
            "   Expected false: no image message should be received during the short disabled-stream check.",
            "",
            "3. Getter service check",
            "   These parameters are also checked by read-only getter services when advertised:",
        ]
    )
    for key, (service_suffix, value_kind) in sorted(SERVICE_CHECKS.items()):
        service_type_ros1 = SERVICE_TYPES[("1", value_kind)]
        service_type_ros2 = SERVICE_TYPES[("2", value_kind)]
        lines.append(
            f"   - {key}: /<camera_name>/{service_suffix} "
            f"(ROS1 {service_type_ros1}, ROS2 {service_type_ros2})"
        )
    lines.extend(
        [
            "",
            "   Placeholder values (-1, empty string, ANY, none/null) are skipped at service level.",
            "   Missing getter services are reported as unsupported and do not fail the run.",
            "",
            "4. Result meanings",
            "   passed: expected and observed values/behavior match.",
            "   failed: parameter value, topic behavior, or advertised service readback does not match.",
            "   skipped: YAML key is not declared by the resolved launch file, or service value is a placeholder.",
            "   unsupported: getter service is not advertised by the current driver/device.",
        ]
    )
    return "\n".join(lines) + "\n"


def handle_sigint(signum, frame) -> None:
    del signum, frame
    global INTERRUPTED
    INTERRUPTED = True
    raise KeyboardInterrupt


def parse_duration(value: Any, default: float) -> float:
    if value is None or str(value).strip() == "":
        return default
    raw = str(value).strip().lower()
    multiplier = 1.0
    if raw.endswith("s"):
        raw = raw[:-1]
    elif raw.endswith("m"):
        raw = raw[:-1]
        multiplier = 60.0
    elif raw.endswith("h"):
        raw = raw[:-1]
        multiplier = 3600.0
    duration = float(raw) * multiplier
    if duration <= 0.0:
        raise ValueError("duration values must be > 0")
    return duration


def parse_launch_arg(raw: str) -> Tuple[str, str]:
    text = raw.strip()
    if ":=" in text:
        key, value = text.split(":=", 1)
    elif "=" in text:
        key, value = text.split("=", 1)
    else:
        raise ValueError(f"launch arg must be KEY=VALUE or KEY:=VALUE: {raw}")
    key = key.strip()
    if not key:
        raise ValueError(f"launch arg key is empty: {raw}")
    return key, value.strip()


def merge_launch_arg_overrides(
    launch_args: Dict[str, Any],
    raw_launch_args: List[str],
) -> Dict[str, Any]:
    merged = dict(launch_args)
    for raw_arg in raw_launch_args:
        key, value = parse_launch_arg(raw_arg)
        merged[key] = value
    return merged


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_yaml_file(path: Path) -> Dict[str, Any]:
    if yaml is None:
        raise RuntimeError(f"failed to import PyYAML: {YAML_IMPORT_ERROR}")
    if not path.is_file():
        raise FileNotFoundError(f"config yaml not found: {path}")
    with path.open("r", encoding="utf-8") as stream:
        data = yaml.safe_load(stream) or {}
    if not isinstance(data, dict):
        raise ValueError(f"config yaml must be a top-level mapping: {path}")
    return data


def capture_sourced_env(ros_setup: str, driver_setup: str, ros_version: str) -> Dict[str, str]:
    env = dict(os.environ)
    env["ROS_VERSION"] = ros_version
    command_parts = []
    for setup_file in (ros_setup, driver_setup):
        setup_file = str(setup_file or "").strip()
        if not setup_file:
            continue
        setup_path = Path(setup_file).expanduser()
        if not setup_path.is_file():
            raise FileNotFoundError(f"setup file not found: {setup_path}")
        command_parts.append(f"source {shlex.quote(str(setup_path))} >/dev/null 2>&1")
    if not command_parts:
        return env
    command = " && ".join(command_parts) + " && env -0"
    raw_output = subprocess.check_output(["bash", "-lc", command], env=env)
    sourced_env: Dict[str, str] = {}
    for chunk in raw_output.split(b"\0"):
        if not chunk or b"=" not in chunk:
            continue
        key, value = chunk.split(b"=", 1)
        sourced_env[key.decode("utf-8")] = value.decode("utf-8")
    sourced_env["ROS_VERSION"] = ros_version
    sourced_env["PYTHONUNBUFFERED"] = "1"
    return sourced_env


def prepare_runtime_env(args) -> Dict[str, str]:
    if os.environ.get(ENV_READY_VAR) == "1":
        runtime_env = dict(os.environ)
        runtime_env["ROS_VERSION"] = args.ros_version
        runtime_env["PYTHONUNBUFFERED"] = "1"
        return runtime_env

    runtime_env = capture_sourced_env(args.ros_setup, args.driver_setup, args.ros_version)
    runtime_env[ENV_READY_VAR] = "1"
    if args.ros_setup or args.driver_setup:
        executable = sys.executable or "python3"
        os.execvpe(executable, [executable, *sys.argv], runtime_env)
    return runtime_env


def launch_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def build_launch_command(
    *,
    ros_version: str,
    launch_package: str,
    launch_file: str,
    launch_args: Dict[str, Any],
) -> List[str]:
    launch_path = Path(launch_file).expanduser()
    if launch_path.is_absolute() or launch_path.parent != Path("."):
        command = (
            ["roslaunch", str(launch_path)]
            if ros_version == "1"
            else ["ros2", "launch", str(launch_path)]
        )
    else:
        command = (
            ["roslaunch", launch_package, launch_file]
            if ros_version == "1"
            else ["ros2", "launch", launch_package, launch_file]
        )
    for key, value in sorted(launch_args.items()):
        if value is None or value == "":
            continue
        command.append(f"{key}:={launch_value(value)}")
    return command


def run_command(
    command: List[str],
    *,
    env: Dict[str, str],
    timeout: float,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(shlex.quote(item) for item in command)}\n"
            f"{result.stdout.strip()}"
        )
    return result


class LaunchSession:
    def __init__(
        self,
        *,
        command: List[str],
        work_dir: Path,
        env: Dict[str, str],
        log_path: Path,
        emit: StatusLogger,
    ) -> None:
        self.command = command
        self.work_dir = work_dir
        self.env = env
        self.log_path = log_path
        self.emit = emit
        self.process: Optional[subprocess.Popen[str]] = None
        self._log_handle = None

    def start(self) -> None:
        if self.process is not None:
            raise RuntimeError("launch is already running")
        self._log_handle = self.log_path.open("w", encoding="utf-8")
        self._log_handle.write("$ " + " ".join(shlex.quote(item) for item in self.command) + "\n\n")
        self._log_handle.flush()
        self.process = subprocess.Popen(
            self.command,
            cwd=self.work_dir,
            env=self.env,
            stdout=self._log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            text=True,
        )

    def poll(self) -> Optional[int]:
        if self.process is None:
            return None
        return self.process.poll()

    def assert_running(self) -> None:
        code = self.poll()
        if code is not None:
            raise RuntimeError(f"launch process exited unexpectedly with code {code}")

    def stop(self, timeout: float = 10.0) -> None:
        if self.process is None:
            self._close_log()
            return
        if self.process.poll() is None:
            try:
                os.killpg(os.getpgid(self.process.pid), signal.SIGINT)
            except ProcessLookupError:
                pass
            try:
                self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.emit("launch did not stop after SIGINT, sending SIGTERM")
                try:
                    os.killpg(os.getpgid(self.process.pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    self.process.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    self.emit("launch did not stop after SIGTERM, sending SIGKILL")
                    try:
                        os.killpg(os.getpgid(self.process.pid), signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    self.process.wait(timeout=5.0)
        self._close_log()

    def _close_log(self) -> None:
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None


def resolve_launch_file_path(
    *,
    ros_version: str,
    launch_package: str,
    launch_file: str,
    env: Dict[str, str],
) -> Optional[Path]:
    launch_path = Path(launch_file).expanduser()
    if launch_path.is_file():
        return launch_path.resolve()
    if launch_path.is_absolute() or launch_path.parent != Path("."):
        return None
    try:
        if ros_version == "1":
            pkg = run_command(["rospack", "find", launch_package], env=env, timeout=10, check=True)
            base = Path(pkg.stdout.strip())
        else:
            prefix = run_command(["ros2", "pkg", "prefix", launch_package], env=env, timeout=10, check=True)
            base = Path(prefix.stdout.strip()) / "share" / launch_package
    except Exception:
        return None
    candidate = base / "launch" / launch_file
    return candidate if candidate.is_file() else None


def discover_supported_params(launch_path: Optional[Path], ros_version: str) -> Tuple[set[str], str]:
    if launch_path is None:
        return set(), "launch file could not be resolved; YAML keys will be checked without declaration filtering"
    try:
        text = launch_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return set(), f"failed to read launch file: {launch_path}"
    if ros_version == "1":
        names = set(re.findall(r"<arg\s+name=[\"']([^\"']+)[\"']", text))
    else:
        names = set(re.findall(r"DeclareLaunchArgument\(\s*[\"']([^\"']+)[\"']", text))
    return names, f"parsed {len(names)} launch arguments from {launch_path}"


def normalize_value(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    if isinstance(value, str):
        raw = value.strip()
        lowered = raw.lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
        if lowered in {"none", "null"}:
            return None
        try:
            int_value = int(raw, 0)
        except ValueError:
            pass
        else:
            return int_value
        try:
            float_value = float(raw)
        except ValueError:
            return raw
        return int(float_value) if float_value.is_integer() else float_value
    return value


def is_placeholder_value(value: Any) -> bool:
    normalized = normalize_value(value)
    if normalized == -1:
        return True
    if isinstance(value, str) and value.strip().lower() in PLACEHOLDER_VALUES:
        return True
    return False


def values_match(expected: Any, actual: Any) -> bool:
    expected_norm = normalize_value(expected)
    actual_norm = normalize_value(actual)
    if isinstance(expected_norm, float) or isinstance(actual_norm, float):
        try:
            return abs(float(expected_norm) - float(actual_norm)) < 0.000001
        except (TypeError, ValueError):
            return False
    return expected_norm == actual_norm


def parse_ros2_param_output(output: str) -> Any:
    text = output.strip()
    if "Parameter not set" in text or "not set" in text:
        raise ValueError(text)
    if " is: " in text:
        text = text.split(" is: ", 1)[1]
    return normalize_value(text)


def _query_param_single(
    *,
    ros_version: str,
    camera_name: str,
    param_name: str,
    env: Dict[str, str],
    timeout: float,
) -> Tuple[bool, Any, str]:
    if ros_version == "1":
        command = ["rosparam", "get", f"/{camera_name}/{camera_name}/{param_name}"]
        result = run_command(command, env=env, timeout=timeout)
        if result.returncode != 0:
            return False, None, result.stdout.strip()
        return True, normalize_value(result.stdout.strip()), ""
    node_name = f"/{camera_name}/{camera_name}"
    result = run_command(["ros2", "param", "get", node_name, param_name], env=env, timeout=timeout)
    if result.returncode != 0:
        return False, None, result.stdout.strip()
    try:
        return True, parse_ros2_param_output(result.stdout), ""
    except ValueError as exc:
        return False, None, str(exc)


def bulk_query_params(
    *,
    ros_version: str,
    camera_name: str,
    env: Dict[str, str],
    timeout: float,
) -> Tuple[bool, Dict[str, Any], str]:
    if yaml is None:
        return False, {}, "PyYAML not available"
    node_path = f"/{camera_name}/{camera_name}"
    if ros_version == "1":
        result = run_command(["rosparam", "get", node_path], env=env, timeout=timeout)
        if result.returncode != 0:
            return False, {}, result.stdout.strip()
        try:
            data = yaml.safe_load(result.stdout)
            if isinstance(data, dict):
                return True, {k: normalize_value(v) for k, v in data.items() if not isinstance(v, (dict, list))}, ""
        except Exception as exc:
            return False, {}, str(exc)
    else:
        result = run_command(["ros2", "param", "dump", node_path], env=env, timeout=timeout)
        if result.returncode != 0:
            return False, {}, result.stdout.strip()
        try:
            data = yaml.safe_load(result.stdout)
            if isinstance(data, dict):
                ros_params = data.get(node_path, {}).get("ros__parameters", {})
                if isinstance(ros_params, dict):
                    return True, {k: normalize_value(v) for k, v in ros_params.items() if not isinstance(v, (dict, list))}, ""
        except Exception as exc:
            return False, {}, str(exc)
    return False, {}, "failed to parse param dump output"


def param_timeout_message(exc: subprocess.TimeoutExpired) -> str:
    message = str(exc)
    output = exc.stdout
    if isinstance(output, bytes):
        output = output.decode("utf-8", errors="replace")
    if output and output.strip():
        message += f"; output: {output.strip()}"
    return message


def check_params(
    *,
    yaml_params: Dict[str, Any],
    supported_params: set[str],
    declaration_filter_enabled: bool,
    ros_version: str,
    camera_name: str,
    env: Dict[str, str],
    timeout: float,
    emit: StatusLogger,
    warnings: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    # A new CLI client can race DDS service discovery. Retry a timed-out
    # bulk query once; preserve evidence even if the subsequent query passes.
    for attempt in range(1, 3):
        try:
            bulk_ok, all_params, bulk_err = bulk_query_params(
                ros_version=ros_version,
                camera_name=camera_name,
                env=env,
                timeout=timeout,
            )
            if bulk_ok and attempt > 1:
                emit(f"[PARAM][WARN] camera={camera_name}: bulk query recovered on retry")
            break
        except subprocess.TimeoutExpired as exc:
            bulk_ok, all_params, bulk_err = False, {}, param_timeout_message(exc)
            message = (
                f"camera={camera_name}: bulk query attempt {attempt}/2 timed out: "
                f"{bulk_err}; "
                + ("retrying in 1s" if attempt == 1 else "falling back to per-param queries")
            )
            emit(f"[PARAM][WARN] {message}")
            if warnings is not None:
                warnings.append({
                    "camera": camera_name,
                    "action": "param-bulk-timeout",
                    "attempt": attempt,
                    "message": message,
                })
            if attempt == 1:
                time.sleep(1.0)
    if not bulk_ok:
        emit(f"[PARAM] bulk query failed ({bulk_err}), falling back to per-param queries")

    rows = []
    for key, expected in sorted(yaml_params.items()):
        row = {"name": key, "expected": expected, "actual": None, "status": "pending", "message": ""}
        if declaration_filter_enabled and key not in supported_params:
            row["status"] = "skipped"
            row["message"] = "not declared by launch file"
            emit(f"[PARAM][SKIPPED] {key}: not declared by launch file")
            rows.append(row)
            continue
        if bulk_ok:
            if key in all_params:
                ok, actual, message = True, all_params[key], ""
            else:
                ok, actual, message = False, None, "parameter not found"
        else:
            try:
                ok, actual, message = _query_param_single(
                    ros_version=ros_version,
                    camera_name=camera_name,
                    param_name=key,
                    env=env,
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired as exc:
                ok, actual, message = False, None, param_timeout_message(exc)
        row["actual"] = actual
        if not ok:
            row["status"] = "failed"
            row["message"] = message or "parameter query failed"
            emit(f"[PARAM][FAIL] camera={camera_name} parameter={key}: {row['message']}")
        elif values_match(expected, actual):
            row["status"] = "passed"
            row["message"] = "matches"
            emit(f"[PARAM][PASS] {key}: {actual!r}")
        else:
            row["status"] = "failed"
            row["message"] = f"expected {expected!r}, got {actual!r}"
            emit(f"[PARAM][FAIL] camera={camera_name} parameter={key}: {row['message']}")
        rows.append(row)
    return rows


def topic_echo_command(ros_version: str, topic: str) -> List[str]:
    if ros_version == "1":
        return ["rostopic", "echo", "-n", "1", f"{topic}/header"]
    return ["ros2", "topic", "echo", "--once", topic, "--field", "header"]


def topic_has_message(
    *,
    ros_version: str,
    topic: str,
    env: Dict[str, str],
    timeout: float,
) -> Tuple[bool, str]:
    try:
        result = run_command(topic_echo_command(ros_version, topic), env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"no message within {timeout:.1f}s"
    return result.returncode == 0, result.stdout.strip()


def check_topics(
    *,
    yaml_params: Dict[str, Any],
    ros_version: str,
    camera_name: str,
    env: Dict[str, str],
    timeout: float,
    emit: StatusLogger,
) -> List[Dict[str, Any]]:
    rows = []
    for key, topic_template in sorted(STREAM_TOPIC_MAP.items()):
        if key not in yaml_params:
            continue
        expected_enabled = bool(normalize_value(yaml_params[key]))
        topic = topic_template.format(camera=camera_name)
        row = {
            "name": key,
            "topic": topic,
            "expected_enabled": expected_enabled,
            "status": "pending",
            "message": "",
        }
        has_message, message = topic_has_message(
            ros_version=ros_version,
            topic=topic,
            env=env,
            timeout=timeout if expected_enabled else min(timeout, 3.0),
        )
        if expected_enabled and has_message:
            row["status"] = "passed"
            row["message"] = "received message"
            emit(f"[TOPIC][PASS] {topic}: received message")
        elif expected_enabled:
            row["status"] = "failed"
            row["message"] = message
            emit(f"[TOPIC][FAIL] camera={camera_name} topic={topic}: {message}")
        elif has_message:
            row["status"] = "failed"
            row["message"] = "received message although stream is disabled"
            emit(
                f"[TOPIC][FAIL] camera={camera_name} topic={topic}: "
                "disabled but received message"
            )
        else:
            row["status"] = "passed"
            row["message"] = "no message observed while disabled"
            emit(f"[TOPIC][PASS] {topic}: disabled, no message observed")
        rows.append(row)
    return rows


def sanitize_path_part(value: str) -> str:
    text = value.strip().strip("/")
    if not text:
        return "root"
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in text)


STREAM_DIRECTORY_NAMES = {
    "color": "color",
    "depth": "depth",
    "ir": "ir",
    "left_ir": "ir_left",
    "right_ir": "ir_right",
    "left_color": "color_left",
    "right_color": "color_right",
}
IMAGE_TRANSPORT_DIRECTORY_SUFFIXES = {
    "compressed": "compressed",
    "compresseddepth": "compressed_depth",
}
IMAGE_FILE_PATTERN = re.compile(r"^image_(\d+)\.(?:png|jpg)$", re.IGNORECASE)


def image_stream_name(topic: str) -> str:
    """Return a stable directory that uniquely identifies an image topic."""
    parts = [part for part in topic.strip().split("/") if part]
    transport_suffix = ""
    if parts:
        transport_suffix = IMAGE_TRANSPORT_DIRECTORY_SUFFIXES.get(
            parts[-1].lower(), ""
        )
        if transport_suffix:
            parts = parts[:-1]
    for index in range(len(parts) - 1, -1, -1):
        image_part = parts[index]
        if not image_part.startswith("image") or index == 0:
            continue
        stream_part = parts[index - 1]
        stream_name = STREAM_DIRECTORY_NAMES.get(
            stream_part, sanitize_path_part(stream_part)
        )
        image_variant = image_part[len("image") :].strip("_")
        if image_variant and image_variant != "raw":
            stream_name += "_" + sanitize_path_part(image_variant)
        if transport_suffix:
            stream_name += "_" + transport_suffix
        return stream_name
    for part in reversed(parts):
        if part in STREAM_DIRECTORY_NAMES:
            return STREAM_DIRECTORY_NAMES[part]
    return sanitize_path_part(parts[-1] if parts else topic)


class ImagePathSequence:
    """Allocate non-overwriting paths per camera and stream."""

    def __init__(self, output_root: Path) -> None:
        self.output_root = output_root
        self._next_indices: Dict[tuple[str, str], int] = {}
        self._lock = threading.Lock()

    def next_path(self, topic: str, camera_name: str, suffix: str = ".png") -> Path:
        with self._lock:
            stream_name = image_stream_name(topic)
            safe_camera_name = sanitize_path_part(camera_name or "unknown_camera")
            sequence_key = (safe_camera_name, stream_name)
            stream_dir = ensure_dir(self.output_root / safe_camera_name / stream_name)
            next_index = self._next_indices.get(sequence_key)
            if next_index is None:
                existing_indices = [
                    int(match.group(1))
                    for path in stream_dir.iterdir()
                    if path.is_file() and (match := IMAGE_FILE_PATTERN.match(path.name))
                ]
                next_index = max(existing_indices, default=0) + 1
            target = stream_dir / f"image_{next_index:04d}{suffix}"
            while target.exists():
                next_index += 1
                target = stream_dir / f"image_{next_index:04d}{suffix}"
            self._next_indices[sequence_key] = next_index + 1
            return target


class RosImageHarness:
    def __init__(self, ros_version: str, node_name: str, queue_size: int = 10) -> None:
        self.ros_version = str(ros_version)
        self.node_name = node_name
        self.queue_size = queue_size
        self._rclpy = None
        self._rospy = None
        self.node = None
        self._sensor_qos = None
        self.subscriptions: list = []
        self.message_types = {}

    def __enter__(self) -> "RosImageHarness":
        if self.ros_version == "2":
            try:
                import rclpy
                from rclpy.qos import qos_profile_sensor_data
                from sensor_msgs.msg import CompressedImage, Image, Imu, PointCloud2
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "failed to import ROS2 Python modules. Source ROS2 and camera setup "
                    "before running, or pass --ros-setup/--driver-setup. "
                    f"Original error: {exc}"
                ) from exc
            rclpy.init(args=None)
            self._rclpy = rclpy
            self._sensor_qos = qos_profile_sensor_data
            self.node = rclpy.create_node(self.node_name)
            self.message_types = {
                "raw": Image,
                "compressed": CompressedImage,
                "point_cloud": PointCloud2,
                "imu": Imu,
            }
        else:
            try:
                import rospy
                from sensor_msgs.msg import CompressedImage, Image, Imu, PointCloud2
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "failed to import ROS1 Python modules. Source ROS1 and camera setup "
                    "before running, or pass --ros-setup/--driver-setup. "
                    f"Original error: {exc}"
                ) from exc
            if not rospy.core.is_initialized():
                rospy.init_node(self.node_name, anonymous=True, disable_signals=True)
            self._rospy = rospy
            self.message_types = {
                "raw": Image,
                "compressed": CompressedImage,
                "point_cloud": PointCloud2,
                "imu": Imu,
            }
        return self

    def resolve_image_topic_kind(self, topic: str) -> str:
        topic_types = self.get_topic_names_and_types()
        candidate_names = [topic, "/" + topic.strip("/")]
        for candidate_name in candidate_names:
            for type_name in topic_types.get(candidate_name, []):
                if type_name in {"sensor_msgs/msg/CompressedImage", "sensor_msgs/CompressedImage"}:
                    return "compressed"
                if type_name in {"sensor_msgs/msg/Image", "sensor_msgs/Image"}:
                    return "raw"
        return "compressed" if topic.rstrip("/").endswith("/compressed") else "raw"

    def create_subscription(self, topic: str, callback, topic_kind: Optional[str] = None):
        topic_kind = topic_kind or self.resolve_image_topic_kind(topic)
        message_type = self.message_types[topic_kind]
        if self.ros_version == "2":
            sub = self.node.create_subscription(message_type, topic, callback, self.queue_size)
        else:
            sub = self._rospy.Subscriber(topic, message_type, callback, queue_size=self.queue_size)
        self.subscriptions.append(sub)
        return sub

    def create_sensor_subscription(self, topic: str, kind: str, callback):
        message_type = self.message_types[kind]
        if self.ros_version == "2":
            sub = self.node.create_subscription(
                message_type, topic, callback, self._sensor_qos
            )
        else:
            sub = self._rospy.Subscriber(
                topic, message_type, callback, queue_size=self.queue_size
            )
        self.subscriptions.append(sub)
        return sub

    def destroy_subscription(self, subscription) -> None:
        if self.ros_version == "2":
            self.node.destroy_subscription(subscription)
        else:
            subscription.unregister()
        if subscription in self.subscriptions:
            self.subscriptions.remove(subscription)

    def get_topic_names_and_types(self) -> Dict[str, List[str]]:
        if self.ros_version == "2":
            return {
                topic_name: list(type_names)
                for topic_name, type_names in self.node.get_topic_names_and_types()
            }
        return {
            topic_name: [type_name]
            for topic_name, type_name in self._rospy.get_published_topics(namespace="/")
        }

    def spin_once(self, timeout_sec: float) -> None:
        if self.ros_version == "2":
            self._rclpy.spin_once(self.node, timeout_sec=timeout_sec)
        else:
            time.sleep(timeout_sec)

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.ros_version == "2":
            for sub in list(self.subscriptions):
                try:
                    self.node.destroy_subscription(sub)
                except Exception:
                    pass
            try:
                self.node.destroy_node()
            except Exception:
                pass
            try:
                if self._rclpy.ok():
                    self._rclpy.shutdown()
            except Exception:
                pass
        else:
            for sub in list(self.subscriptions):
                try:
                    sub.unregister()
                except Exception:
                    pass


def discover_image_topics(
    *,
    harness: RosImageHarness,
    camera_name: str,
    timeout: float,
    settle_seconds: float = 1.0,
) -> List[str]:
    """Discover stable raw image topics within one camera namespace."""
    image_types = {"sensor_msgs/msg/Image", "sensor_msgs/Image"}
    camera_prefix = "/" + camera_name.strip("/") + "/"
    deadline = time.monotonic() + timeout
    last_topics: List[str] = []
    unchanged_since: Optional[float] = None
    while time.monotonic() < deadline:
        topics = sorted(
            topic
            for topic, type_names in harness.get_topic_names_and_types().items()
            if ("/" + topic.strip("/")).startswith(camera_prefix)
            and not is_hidden_topic(topic)
            and any(type_name in image_types for type_name in type_names)
        )
        now = time.monotonic()
        if topics != last_topics:
            last_topics = topics
            unchanged_since = now
        if (
            topics
            and unchanged_since is not None
            and now - unchanged_since >= settle_seconds
        ):
            return select_depth_images(harness, topics)
        harness.spin_once(0.1)
    raise TimeoutError(
        f"image topic discovery for {camera_name} timed out after {timeout:.1f}s"
    )


def camera_for_topic(topic: str, camera_names: List[str]) -> Optional[str]:
    normalized_topic = "/" + topic.strip("/")
    for camera_name in sorted(camera_names, key=len, reverse=True):
        camera_prefix = "/" + camera_name.strip("/")
        if normalized_topic.startswith(camera_prefix + "/"):
            return camera_name
    return None


def resolve_image_topics(
    topic_templates: List[str], camera_names: List[str]
) -> tuple[List[str], Dict[str, str]]:
    """Expand image topic templates once and map each unique topic to its camera."""
    topics = expand_topic_templates(topic_templates, camera_names)
    topic_cameras: Dict[str, str] = {}
    for topic in topics:
        camera_name = camera_for_topic(topic, camera_names)
        if camera_name is None:
            if len(camera_names) == 1:
                camera_name = camera_names[0]
            else:
                raise ValueError(
                    f"--image-topic '{topic}' is not under any configured camera "
                    "namespace; use /{camera}/... or an explicit /CAMERA_NAME/... topic"
                )
        topic_cameras[topic] = camera_name
    return topics, topic_cameras


def image_topics_for_camera(
    topics: List[str], topic_cameras: Dict[str, str], camera_name: str
) -> List[str]:
    return [topic for topic in topics if topic_cameras.get(topic) == camera_name]


def colorize_depth_image(image: Any, cv2: Any) -> Any:
    import numpy as np

    values = np.asarray(image)
    valid = np.isfinite(values) & (values > 0)
    normalized = np.zeros(values.shape, dtype=np.uint8)
    if np.any(valid):
        low, high = np.percentile(values[valid], [1, 99])
        if high > low:
            normalized[valid] = np.clip(
                (values[valid].astype(np.float64) - low) / (high - low) * 255.0,
                0,
                255,
            ).astype(np.uint8)
        else:
            normalized[valid] = 255
    rendered = cv2.applyColorMap(normalized, cv2.COLORMAP_TURBO)
    rendered[~valid] = 0
    return rendered


def is_depth_image_topic(topic: str) -> bool:
    return any(
        part == "depth" or part.startswith("depth_")
        for part in topic.strip("/").lower().split("/")
    )


class ImageCaptureMonitor:
    def __init__(
        self,
        *,
        harness: RosImageHarness,
        camera_name: str,
        topics: List[str],
        output_root: Path,
        save_images_count: int,
        skip_frames: int = 0,
        path_sequence: Optional[ImagePathSequence] = None,
        active: bool = True,
    ) -> None:
        self.harness = harness
        self.camera_name = camera_name
        self.save_images_count = save_images_count
        self.skip_frames = skip_frames
        self.output_root = output_root
        self.topic_kinds = {
            topic: self.harness.resolve_image_topic_kind(topic) for topic in topics
        }
        self.state: Dict[str, Dict[str, Any]] = self._new_state()
        self.subscriptions = []
        self.image_subscriptions: Dict[str, Any] = {}
        self.resubscribed_image_topics: List[str] = []
        self._bridge = None
        self._cv2 = None
        self._image_paths = path_sequence or ImagePathSequence(output_root)
        self._state_lock = threading.Lock()
        self._state_changed = threading.Condition(self._state_lock)
        self._writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="image-writer")
        self._frozen = False
        self._active = bool(active)
        for topic in topics:
            subscription = self._create_image_subscription(topic)
            self.image_subscriptions[topic] = subscription
            self.subscriptions.append(subscription)

    def _new_state(self) -> Dict[str, Dict[str, Any]]:
        return {
            topic: {
                "saved_files": [],
                "first_at": None,
                "topic_kind": topic_kind,
                "pending_saves": 0,
                "selected_count": 0,
                "received_count": 0,
                "skipped_count": 0,
                "buffer": deque(maxlen=self.save_images_count),
                "error": "",
                "errors": [],
            }
            for topic, topic_kind in self.topic_kinds.items()
        }

    def _create_image_subscription(self, topic: str) -> Any:
        return self.harness.create_subscription(
            topic,
            lambda msg, topic_name=topic: self._on_message(topic_name, msg),
            topic_kind=self.topic_kinds[topic],
        )

    def image_recovery_candidates(
        self,
        *,
        elapsed: float,
        peer_wait_seconds: float,
        startup_grace_seconds: float,
        excluded_topics: Iterable[str],
    ) -> List[str]:
        excluded = set(excluded_topics)
        now = time.monotonic()
        with self._state_lock:
            missing = [
                topic
                for topic, item in self.state.items()
                if item["first_at"] is None and topic not in excluded
            ]
            if elapsed >= max(float(startup_grace_seconds), 0.0):
                return missing
            peer_first_messages = [
                item["first_at"]
                for item in self.state.values()
                if item["first_at"] is not None
            ]
            if peer_first_messages and now - min(peer_first_messages) >= max(
                float(peer_wait_seconds), 0.0
            ):
                return missing
            return []

    def recreate_image_subscriptions(self, topics: Iterable[str]) -> List[str]:
        recreated: List[str] = []
        for topic in topics:
            old_subscription = self.image_subscriptions.get(topic)
            if old_subscription is None:
                continue
            self.harness.destroy_subscription(old_subscription)
            if old_subscription in self.subscriptions:
                self.subscriptions.remove(old_subscription)
            new_subscription = self._create_image_subscription(topic)
            self.image_subscriptions[topic] = new_subscription
            self.subscriptions.append(new_subscription)
            recreated.append(topic)
        self.resubscribed_image_topics.extend(recreated)
        return recreated

    def begin_capture(self, skip_frames: Optional[int] = None) -> None:
        with self._state_changed:
            while any(item["pending_saves"] for item in self.state.values()):
                self._state_changed.wait()
            if skip_frames is not None:
                self.skip_frames = max(int(skip_frames), 0)
            self.state = self._new_state()
            self.resubscribed_image_topics = []
            self._frozen = False
            self._active = True

    def end_capture(self) -> None:
        with self._state_lock:
            self._active = False

    def _ensure_cv_tools(self):
        if self._bridge is not None:
            return self._bridge, self._cv2
        try:
            import cv2
            from cv_bridge import CvBridge
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "saving raw images as PNG requires cv_bridge and OpenCV. "
                "Source the camera driver environment or set --save-image-count 0. "
                f"Original error: {exc}"
            ) from exc
        self._bridge = CvBridge()
        self._cv2 = cv2
        return self._bridge, self._cv2

    def _write_image(self, topic: str, message: Any, target_path: Path) -> None:
        ensure_dir(target_path.parent)
        if self.state[topic]["topic_kind"] == "compressed":
            target_path.write_bytes(bytes(getattr(message, "data", b"") or b""))
            return
        bridge, cv2 = self._ensure_cv_tools()
        encoding = str(getattr(message, "encoding", "") or "")
        image = bridge.imgmsg_to_cv2(message, desired_encoding="passthrough")
        if is_depth_image_topic(topic) and encoding.lower() in {"16uc1", "mono16"}:
            image = colorize_depth_image(image, cv2)
        elif encoding.lower() == "rgb8":
            image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        elif encoding.lower() == "rgba8":
            image = cv2.cvtColor(image, cv2.COLOR_RGBA2BGRA)
        if not cv2.imwrite(
            str(target_path), image, [int(cv2.IMWRITE_PNG_COMPRESSION), 1]
        ):
            raise RuntimeError(f"failed to write PNG: {target_path}")

    def _on_message(self, topic: str, message: Any) -> None:
        with self._state_lock:
            if not self._active:
                return
            item = self.state[topic]
            if item["first_at"] is None:
                item["first_at"] = time.monotonic()
            item["received_count"] += 1
            if self.save_images_count <= 0:
                return
            if item["skipped_count"] < self.skip_frames:
                item["skipped_count"] += 1
                return
            if (
                self._frozen
                or item["error"]
                or len(item["buffer"]) >= self.save_images_count
            ):
                return
            item["buffer"].append(message)

    def buffer_ready(self) -> bool:
        with self._state_lock:
            return all(
                len(item["buffer"]) >= self.save_images_count
                for item in self.state.values()
            )

    def submit_first_frames(self) -> None:
        with self._state_lock:
            if self._frozen or self.save_images_count <= 0:
                return
            if not all(
                len(item["buffer"]) >= self.save_images_count
                for item in self.state.values()
            ):
                return
            self._frozen = True
            for topic, item in self.state.items():
                messages = list(item["buffer"])
                item["buffer"].clear()
                item["selected_count"] = len(messages)
                item["pending_saves"] = len(messages)
                for message in messages:
                    try:
                        self._writer.submit(self._save_message, topic, message)
                    except Exception as exc:  # noqa: BLE001
                        error = str(exc)
                        if not item["error"]:
                            item["error"] = error
                        item["errors"].append(error)
                        item["pending_saves"] -= 1
            self._state_changed.notify_all()

    def _save_message(self, topic: str, message: Any) -> None:
        try:
            suffix = (
                ".jpg"
                if self.state[topic]["topic_kind"] == "compressed"
                else ".png"
            )
            target = self._image_paths.next_path(topic, self.camera_name, suffix)
            self._write_image(topic, message, target)
            with self._state_lock:
                self.state[topic]["saved_files"].append(str(target))
        except Exception as exc:  # noqa: BLE001
            with self._state_lock:
                error = str(exc)
                if not self.state[topic]["error"]:
                    self.state[topic]["error"] = error
                self.state[topic]["errors"].append(error)
        finally:
            with self._state_changed:
                self.state[topic]["pending_saves"] -= 1
                self._state_changed.notify_all()

    def wait_for_pending_save(self, timeout: float) -> None:
        with self._state_changed:
            if any(item["pending_saves"] for item in self.state.values()):
                self._state_changed.wait(timeout=max(float(timeout), 0.0))

    def first_error(self) -> str:
        with self._state_lock:
            for topic, item in self.state.items():
                if item["error"]:
                    return f"{topic}: {item['error']}"
        return ""

    def saving_finished(self) -> bool:
        with self._state_lock:
            return self._frozen and not any(
                item["pending_saves"] for item in self.state.values()
            )

    def all_done(self) -> bool:
        with self._state_lock:
            for item in self.state.values():
                if item["first_at"] is None:
                    return False
                if (
                    self.save_images_count > 0
                    and len(item["saved_files"]) < self.save_images_count
                ):
                    return False
            return True

    def saved_files(self) -> List[str]:
        with self._state_lock:
            files = []
            for item in self.state.values():
                files.extend(item["saved_files"])
            return files

    def close(self) -> None:
        for subscription in list(self.subscriptions):
            self.harness.destroy_subscription(subscription)
        self.subscriptions = []
        self.image_subscriptions = {}
        self._writer.shutdown(wait=True, cancel_futures=True)


def drain_inactive_subscriptions(harness: RosImageHarness, topic_count: int) -> None:
    if getattr(harness, "ros_version", "2") != "2":
        return
    queue_depth = max(int(getattr(harness, "queue_size", 10) or 10), 1)
    for _ in range(max(32, queue_depth * max(topic_count, 1) * 2)):
        harness.spin_once(0.0)


def save_topic_images(
    *,
    ros_version: str,
    camera_name: str,
    image_topic_templates: List[str],
    output_root: Path,
    save_images_count: int,
    skip_frames: int = 0,
    timeout: float,
    emit: StatusLogger,
    path_sequence: Optional[ImagePathSequence] = None,
    auto_discover_image_topics: Optional[bool] = None,
    harness: Optional[RosImageHarness] = None,
    monitor: Optional[ImageCaptureMonitor] = None,
) -> tuple[List[str], List[str], str]:
    emit(
        f"[IMAGE] saving up to {save_images_count} image(s) per topic for "
        f"{camera_name} after skipping {skip_frames} frame(s)"
    )
    node_name = f"launch_param_load_stress_{camera_name}".replace("-", "_")
    image_topics: List[str] = []
    saved: List[str] = []
    try:
        with ExitStack() as resources:
            if harness is None:
                harness = resources.enter_context(RosImageHarness(ros_version, node_name))
            auto_discover = (
                not image_topic_templates
                if auto_discover_image_topics is None
                else auto_discover_image_topics
            )
            if monitor is not None:
                image_topics = list(monitor.state)
            elif not auto_discover:
                image_topics = [
                    topic_template.replace("{camera}", camera_name).replace(
                        "${camera}", camera_name
                    )
                    for topic_template in image_topic_templates
                ]
                emit(f"[IMAGE] configured topics for {camera_name}: {', '.join(image_topics)}")
            else:
                image_topics = discover_image_topics(
                    harness=harness,
                    camera_name=camera_name,
                    timeout=timeout,
                )
                emit(f"[IMAGE] discovered topics for {camera_name}: {', '.join(image_topics)}")
            owns_monitor = monitor is None
            if monitor is None:
                monitor = ImageCaptureMonitor(
                    harness=harness,
                    camera_name=camera_name,
                    topics=image_topics,
                    output_root=output_root,
                    save_images_count=save_images_count,
                    skip_frames=skip_frames,
                    path_sequence=path_sequence,
                    active=False,
                )
                resources.callback(monitor.close)
            if monitor.save_images_count != save_images_count:
                raise ValueError("persistent image monitor configuration does not match capture")
            if not owns_monitor:
                drain_inactive_subscriptions(harness, len(image_topics))
            monitor.begin_capture(skip_frames=skip_frames)
            try:
                started_at = time.monotonic()
                deadline = started_at + timeout
                recovery_attempted_topics: set[str] = set()
                while time.monotonic() < deadline and not monitor.buffer_ready():
                    harness.spin_once(0.1)
                    elapsed = time.monotonic() - started_at
                    recovery_topics = monitor.image_recovery_candidates(
                        elapsed=elapsed,
                        peer_wait_seconds=IMAGE_RESUBSCRIBE_AFTER_PEER_SECONDS,
                        startup_grace_seconds=min(
                            IMAGE_RESUBSCRIBE_STARTUP_GRACE_SECONDS,
                            timeout / 2.0,
                        ),
                        excluded_topics=recovery_attempted_topics,
                    )
                    if recovery_topics:
                        recreated = monitor.recreate_image_subscriptions(recovery_topics)
                        recovery_attempted_topics.update(recreated)
                        if recreated:
                            emit(
                                f"[IMAGE][WARN] {camera_name}: no messages from "
                                f"{', '.join(recreated)} after {elapsed:.1f}s; "
                                "recreated subscription(s)"
                            )
                if not monitor.buffer_ready():
                    raise TimeoutError(
                        f"did not receive {save_images_count} image(s) per topic after "
                        f"skipping {skip_frames} frame(s) "
                        f"within {timeout:.1f}s"
                    )
                monitor.submit_first_frames()
                while not monitor.saving_finished():
                    harness.spin_once(0.1)
                    monitor.wait_for_pending_save(0.01)
                if monitor.first_error():
                    saved = monitor.saved_files()
                    raise RuntimeError(monitor.first_error())
                saved = monitor.saved_files()
                if monitor.resubscribed_image_topics:
                    emit(
                        f"[IMAGE][WARN] {camera_name}: recovered after subscription "
                        f"recreation: {', '.join(sorted(set(monitor.resubscribed_image_topics)))}"
                    )
                emit(f"[IMAGE] saved {len(saved)} image(s) for {camera_name}")
                return saved, image_topics, ""
            finally:
                monitor.end_capture()
    except Exception as exc:  # noqa: BLE001
        emit(f"[IMAGE][WARN] image saving failed for {camera_name}: {exc}")
        return saved, image_topics, str(exc)


def list_services(ros_version: str, env: Dict[str, str], timeout: float) -> set[str]:
    command = ["rosservice", "list"] if ros_version == "1" else ["ros2", "service", "list"]
    result = run_command(command, env=env, timeout=timeout)
    if result.returncode != 0:
        return set()
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def parse_service_data(output: str, value_kind: str) -> Tuple[bool, Any, str]:
    success_match = re.search(r"\bsuccess[=:]\s*(true|false|True|False|0|1)", output)
    if success_match and normalize_value(success_match.group(1)) is False:
        message_match = re.search(r"\bmessage[=:]\s*['\"]?(.+?)['\"]?\s*$", output, re.MULTILINE)
        return False, None, message_match.group(1) if message_match else "service returned success=false"
    data_match = re.search(r"\bdata[=:]\s*([^\n\r,)]+)", output)
    if not data_match:
        return False, None, "response does not contain data field"
    raw_data = data_match.group(1).strip().strip("'\"")
    if value_kind == "bool":
        return True, bool(normalize_value(raw_data)), ""
    return True, normalize_value(raw_data), ""


def call_getter_service(
    *,
    ros_version: str,
    service_name: str,
    value_kind: str,
    env: Dict[str, str],
    timeout: float,
) -> Tuple[bool, Any, str]:
    if ros_version == "1":
        command = ["rosservice", "call", service_name]
    else:
        command = [
            "ros2",
            "service",
            "call",
            service_name,
            SERVICE_TYPES[(ros_version, value_kind)],
            "{}",
        ]
    try:
        result = run_command(command, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, None, f"service call timed out after {timeout:.1f}s"
    if result.returncode != 0:
        return False, None, result.stdout.strip()
    return parse_service_data(result.stdout, value_kind)


def check_services(
    *,
    yaml_params: Dict[str, Any],
    ros_version: str,
    camera_name: str,
    env: Dict[str, str],
    timeout: float,
    emit: StatusLogger,
) -> List[Dict[str, Any]]:
    advertised = list_services(ros_version, env, timeout)
    rows = []
    for key, (service_suffix, value_kind) in sorted(SERVICE_CHECKS.items()):
        if key not in yaml_params:
            continue
        expected = yaml_params[key]
        service_name = f"/{camera_name}/{service_suffix}"
        row = {
            "name": key,
            "service": service_name,
            "expected": expected,
            "actual": None,
            "status": "pending",
            "message": "",
        }
        if is_placeholder_value(expected):
            row["status"] = "skipped"
            row["message"] = "placeholder value uses device default or auto selection"
            emit(f"[SERVICE][SKIPPED] {service_name}: placeholder value")
            rows.append(row)
            continue
        if service_name not in advertised:
            row["status"] = "unsupported"
            row["message"] = "service is not advertised"
            emit(f"[SERVICE][UNSUPPORTED] {service_name}: not advertised")
            rows.append(row)
            continue
        ok, actual, message = call_getter_service(
            ros_version=ros_version,
            service_name=service_name,
            value_kind=value_kind,
            env=env,
            timeout=timeout,
        )
        row["actual"] = actual
        if not ok:
            row["status"] = "failed"
            row["message"] = message
            emit(
                f"[SERVICE][FAIL] camera={camera_name} service={service_name}: {message}"
            )
        elif values_match(expected, actual):
            row["status"] = "passed"
            row["message"] = "matches"
            emit(f"[SERVICE][PASS] {service_name}: {actual!r}")
        else:
            row["status"] = "failed"
            row["message"] = f"expected {expected!r}, got {actual!r}"
            emit(
                f"[SERVICE][FAIL] camera={camera_name} service={service_name}: "
                f"{row['message']}"
            )
        rows.append(row)
    return rows


def scan_launch_log_errors(log_path: Path, from_line: int) -> Tuple[List[str], int]:
    try:
        lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return [], from_line
    new_lines = lines[from_line:]
    errors = [line.strip() for line in new_lines if _LAUNCH_ERROR_RE.search(line)]
    return errors, len(lines)


def wait_for_launch_start(
    session: LaunchSession,
    startup_timeout: float,
    *,
    camera_count: int = 1,
    emit: StatusLogger,
) -> None:
    ready_marker = "Initialize device cost:"
    deadline = time.monotonic() + startup_timeout
    emit(f"waiting for {camera_count} camera(s) to print '{ready_marker}' (timeout {startup_timeout:.1f}s)")
    log_line = 0
    while time.monotonic() < deadline:
        session.assert_running()
        error_lines, log_line = scan_launch_log_errors(session.log_path, log_line)
        if error_lines:
            raise RuntimeError(
                "launch log contains errors:\n"
                + "\n".join(f"  {line}" for line in error_lines[:10])
            )
        try:
            text = session.log_path.read_text(encoding="utf-8", errors="ignore")
            if text.count(ready_marker) >= camera_count:
                emit("all cameras startup confirmed")
                return
        except OSError:
            pass
        time.sleep(0.5)
    session.assert_running()
    raise RuntimeError(
        f"launch did not become ready within {startup_timeout:.1f}s "
        f"('{ready_marker}' never appeared for all {camera_count} camera(s))"
    )


def status_has_failure(rows: Iterable[Dict[str, Any]]) -> bool:
    return any(row.get("status") == "failed" for row in rows)


def run_log_directory(results_dir: Path, run_index: int) -> Path:
    return results_dir / "logs" / f"test_{run_index:04d}"


def failed_run_reason(run: Dict[str, Any]) -> str:
    if run.get("error"):
        return str(run["error"])

    reasons: List[str] = []
    for camera in run.get("cameras", []):
        camera_name = str(camera.get("camera", "") or "camera")
        if camera.get("error"):
            reasons.append(f"{camera_name}: {camera['error']}")
            continue
        for check_group in ("param_checks", "topic_checks", "service_checks"):
            for check in camera.get(check_group, []):
                if check.get("status") != "failed":
                    continue
                check_name = str(
                    check.get("name")
                    or check.get("topic")
                    or check.get("service")
                    or check_group
                )
                message = str(check.get("message") or "check failed")
                reasons.append(f"{camera_name}/{check_name}: {message}")
    return "; ".join(reasons) or "run failed"


def run_failure_details(run: Dict[str, Any]) -> List[Dict[str, str]]:
    details: List[Dict[str, str]] = []
    for camera in run.get("cameras", []):
        camera_name = str(camera.get("camera", "") or "unknown")
        for group, kind in (
            ("param_checks", "parameter"),
            ("topic_checks", "topic"),
            ("service_checks", "service"),
        ):
            for check in camera.get(group, []):
                if check.get("status") != "failed":
                    continue
                target = str(
                    check.get("topic")
                    or check.get("service")
                    or check.get("name")
                    or kind
                )
                details.append(
                    {
                        "camera": camera_name,
                        "topic": target,
                        "reason": str(check.get("message") or f"{kind} check failed"),
                    }
                )
    if not details and run.get("error"):
        details.append(
            {"camera": "unknown", "topic": "run", "reason": str(run["error"])}
        )
    return details


def build_summary(result: Dict[str, Any]) -> str:
    command = result.get("command", [])
    command_text = " ".join(shlex.quote(str(item)) for item in command) if command else ""
    runs_passed = result.get("runs_passed", 0)
    runs = result.get("runs", [])
    failed_runs = [run for run in runs if run.get("status") == "failed"]
    lines = [
        "# Launch Param Load Stress",
        "",
        *test_environment_markdown(result.get("environment", {})),
        "## Command",
        "",
        "```bash",
        command_text,
        "```",
        "",
        "## Result",
        "",
        f"- Status: {result.get('status', '')}",
        f"- Tool version: {result.get('tool_version', '')}",
        f"- ROS version: {result.get('ros_version', '')}",
        f"- Launch file: {result.get('launch_file', '')}",
        f"- SDK log level: {result.get('sdk_log_level', '')}",
        f"- Runs: {runs_passed}/{len(runs)} completed runs passed",
        f"- Failed runs: {len(failed_runs)}",
        f"- Visual artifacts per topic per run: {result.get('save_image_count', 0)}",
        f"- Messages skipped per artifact topic per run: {result.get('skip_image_frames', 0)}",
        "",
    ]
    lines += ["## Point Cloud Topics", ""]
    lines += [f"- {topic}" for topic in result.get("point_cloud_topics", [])] or ["- None"]
    lines += ["", "## IMU Topics", ""]
    lines += [f"- {topic}" for topic in result.get("imu_topics", [])] or ["- None"]
    lines.append("")
    notes = result.get("notes", [])
    if notes:
        lines += ["## Notes", ""]
        lines += [f"- {note}" for note in notes]
        lines.append("")
    warnings = [item for item in result.get("warnings", []) if isinstance(item, dict)]
    if warnings:
        lines += ["## Warnings", ""]
        for warning in warnings:
            topics = ", ".join(f"`{topic}`" for topic in warning.get("topics", []))
            topic_suffix = f", topics {topics}" if topics else ""
            lines.append(
                f"- run `{warning.get('run', '')}`{topic_suffix}: "
                f"{warning.get('message', '')}"
            )
        lines.append("")
    lines += ["## Failed Runs", ""]
    if failed_runs:
        lines += [
            "| Run | Reason | Launch Logs |",
            "| ---: | --- | --- |",
        ]
        for run in failed_runs:
            run_idx = run.get("run", "?")
            reason = failed_run_reason(run).replace("\n", "<br>").replace("|", "\\|")
            log_path = (
                f"logs/test_{int(run_idx):04d}/*.launch.log"
                if str(run_idx).isdigit()
                else ""
            )
            lines.append(f"| {run_idx} | {reason} | {log_path} |")
    else:
        lines.append("- None")
    return "\n".join(lines) + "\n"


def _check_one_camera(
    *,
    camera_name: str,
    yaml_params: Dict[str, Any],
    supported_params: set,
    declaration_filter_enabled: bool,
    ros_version: str,
    runtime_env: Dict[str, str],
    topic_timeout: float,
    service_timeout: float,
    skip_topic_check: bool,
    skip_service_check: bool,
    save_images_count: int,
    skip_image_frames: int = 0,
    image_topic_templates: List[str],
    images_dir: Optional[Path],
    image_path_sequence: Optional[ImagePathSequence] = None,
    auto_discover_image_topics: Optional[bool] = None,
    image_harness: Optional[RosImageHarness] = None,
    image_monitor: Optional[ImageCaptureMonitor] = None,
    emit: StatusLogger,
) -> Dict[str, Any]:
    cam: Dict[str, Any] = {
        "camera": camera_name,
        "param_checks": [],
        "topic_checks": [],
        "service_checks": [],
        "image_topics": [],
        "saved_images": [],
        "image_save_status": "disabled",
        "image_save_error": "",
    }
    if save_images_count > 0 and images_dir is not None:
        (
            cam["saved_images"],
            cam["image_topics"],
            cam["image_save_error"],
        ) = save_topic_images(
            ros_version=ros_version,
            camera_name=camera_name,
            image_topic_templates=image_topic_templates,
            output_root=images_dir,
            save_images_count=save_images_count,
            skip_frames=skip_image_frames,
            timeout=topic_timeout,
            emit=emit,
            path_sequence=image_path_sequence,
            auto_discover_image_topics=auto_discover_image_topics,
            harness=image_harness,
            monitor=image_monitor,
        )
        cam["image_save_status"] = (
            "failed" if cam["image_save_error"] else "passed"
        )
        if image_monitor is not None:
            cam["resubscribed_image_topics"] = sorted(
                set(image_monitor.resubscribed_image_topics)
            )
    cam["param_checks"] = check_params(
        yaml_params=yaml_params,
        supported_params=supported_params,
        declaration_filter_enabled=declaration_filter_enabled,
        ros_version=ros_version,
        camera_name=camera_name,
        env=runtime_env,
        timeout=service_timeout,
        emit=emit,
        warnings=cam.setdefault("warnings", []),
    )
    if skip_topic_check:
        pass
    else:
        cam["topic_checks"] = check_topics(
            yaml_params=yaml_params,
            ros_version=ros_version,
            camera_name=camera_name,
            env=runtime_env,
            timeout=topic_timeout,
            emit=emit,
        )
    if skip_service_check:
        pass
    else:
        cam["service_checks"] = check_services(
            yaml_params=yaml_params,
            ros_version=ros_version,
            camera_name=camera_name,
            env=runtime_env,
            timeout=service_timeout,
            emit=emit,
        )
    return cam


def _build_camera_launch_args(
    common_launch_args: Dict[str, Any],
    camera: "CameraSpec",
    shared_config_path: Optional[Path],
) -> Dict[str, Any]:
    launch_args = dict(common_launch_args)
    launch_args["camera_name"] = camera.name
    cfg = camera.config_file_path or (str(shared_config_path) if shared_config_path else "")
    if cfg:
        launch_args["config_file_path"] = cfg
    if camera.serial_number:
        launch_args["serial_number"] = camera.serial_number
    if camera.usb_port:
        launch_args["usb_port"] = camera.usb_port
    if camera.device_ip:
        launch_args["net_device_ip"] = camera.device_ip
    if camera.device_port:
        launch_args["net_device_port"] = camera.device_port
    return launch_args


def run(args) -> int:
    previous_sigint_handler = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, handle_sigint)
    runtime_env = prepare_runtime_env(args)
    environment = collect_test_environment(args)

    cameras = [parse_camera_spec(raw) for raw in args.camera]
    shared_config_path = None

    # Load yaml_params per camera (per-camera config overrides shared config)
    camera_configs: List[Path] = []
    for camera in cameras:
        if camera.config_file_path:
            camera_configs.append(Path(camera.config_file_path).expanduser().resolve())
        elif shared_config_path:
            camera_configs.append(shared_config_path)
        else:
            raise ValueError(f"no config-file-path for camera '{camera.name}'")
    yaml_params_list = [load_yaml_file(p) for p in camera_configs]

    # Common launch args (everything except per-camera overrides)
    common_launch_args = merge_launch_arg_overrides(
        DEFAULT_STRESS_LAUNCH_ARGS,
        args.launch_arg,
    )

    launch_path = resolve_launch_file_path(
        ros_version=args.ros_version,
        launch_package=args.launch_package,
        launch_file=args.launch_file,
        env=runtime_env,
    )
    supported_params, declaration_note = discover_supported_params(launch_path, args.ros_version)
    declaration_filter_enabled = bool(supported_params)

    startup_timeout = parse_duration(args.startup_timeout, 30.0)
    launch_start_interval = parse_duration(args.launch_start_interval, 2.0)
    topic_timeout = parse_duration(args.topic_timeout, 20.0)
    service_timeout = parse_duration(args.service_timeout, 15.0)
    run_count = args.run_count
    duration_text = str(args.duration or "").strip()
    if not duration_text and run_count is None:
        raise ValueError("at least one of --duration or --run-count is required")
    duration_seconds = (
        parse_duration(duration_text, 0.0) if duration_text else None
    )
    save_images_count = args.save_image_count
    skip_image_frames = args.skip_image_frames
    image_topic_templates = [topic.strip() for topic in args.image_topic if topic.strip()]
    camera_names = [camera.name for camera in cameras]
    auto_discover_image_topics = not image_topic_templates
    configured_image_topics, image_topic_cameras = resolve_image_topics(
        image_topic_templates, camera_names
    )
    configured_point_cloud_topics = expand_topic_templates(
        args.point_cloud_topic, camera_names
    )
    configured_imu_topics = expand_topic_templates(args.imu_topic, camera_names)
    sensor_baseline: Optional[tuple[List[str], List[str], Dict[str, str]]] = None

    run_id = (
        datetime.now().strftime("%Y%m%d_%H%M%S_launch_param_load_stress")
        + f"_v{TOOL_VERSION}"
    )
    run_started_at = iso_now()
    default_results_dir = Path(__file__).resolve().parent / "results" / run_id
    results_dir = ensure_dir(Path(args.results_dir).resolve() if args.results_dir else default_results_dir)
    image_paths = ImagePathSequence(results_dir / "images")
    sensor_paths = SensorArtifactPathSequence(results_dir / "images")
    install_terminal_log(results_dir / "terminal.log")
    events = EventWriter(results_dir / "events.jsonl")
    emit = StatusLogger(events)

    result: Dict[str, Any] = {
        "status": "failed",
        "tool_version": TOOL_VERSION,
        "environment": environment,
        "ros_version": args.ros_version,
        "cameras": [asdict(c) for c in cameras],
        "launch_package": args.launch_package,
        "launch_file": args.launch_file,
        "sdk_log_level": args.sdk_log_level,
        "image_topic_mode": "explicit" if image_topic_templates else "auto-discover",
        "configured_image_topics": image_topic_templates,
        "point_cloud_topics": configured_point_cloud_topics,
        "imu_topics": configured_imu_topics,
        "notes": [declaration_note],
        "run_count": run_count,
        "save_image_count": save_images_count,
        "skip_image_frames": skip_image_frames,
        "continue_on_failure": args.continue_on_failure,
        "duration_limit_seconds": duration_seconds,
        "runs_passed": 0,
        "runs": [],
        "elapsed_seconds": 0.0,
    }

    emit("test started", event="phase", phase="starting")
    emit(f"tool version: {TOOL_VERSION}")
    emit(f"results dir: {results_dir}")
    emit(f"cameras: {', '.join(c.name for c in cameras)}")
    emit(f"run count: {run_count if run_count is not None else 'duration-limited'}")
    emit(f"SDK log level: {args.sdk_log_level}")
    if save_images_count > 0:
        emit(
            f"save {save_images_count} image(s) per topic after skipping the first "
            f"{skip_image_frames} message(s) per artifact topic"
        )
    if image_topic_templates:
        emit(f"save image topics: {', '.join(image_topic_templates)}")
    else:
        emit("save image topics: auto-discover all published image streams")

    test_start_monotonic = time.monotonic()
    deadline = (
        test_start_monotonic + duration_seconds
        if duration_seconds is not None
        else None
    )
    resources = ExitStack()
    image_monitors: Dict[str, ImageCaptureMonitor] = {}
    sensor_monitor: Optional[SensorCaptureMonitor] = None
    try:
        stream_harness = resources.enter_context(
            RosImageHarness(args.ros_version, "launch_param_load_stress_streams")
        )
        run_index = 0
        while run_count is None or run_index < run_count:
            if deadline is not None and time.monotonic() >= deadline:
                break
            if INTERRUPTED:
                break
            run_index += 1
            emit(
                f"--- run {run_index}/{run_count if run_count is not None else 'duration'} ---",
                event="progress",
                current=run_index,
                total=run_count,
                phase="running",
            )
            test_name = f"test_{run_index:04d}"
            run_dir = ensure_dir(run_log_directory(results_dir, run_index))
            run_result: Dict[str, Any] = {
                "run": run_index,
                "status": "failed",
                "cameras": [],
                "sensors": [],
            }
            sessions: List[LaunchSession] = []
            try:
                # Start all camera launches
                for index, camera in enumerate(cameras):
                    sdk_log_file_name = f"{camera.name}.log"
                    launch_args = _build_camera_launch_args(common_launch_args, camera, shared_config_path)
                    launch_args["log_level"] = args.sdk_log_level
                    launch_args["log_file_name"] = sdk_log_file_name
                    command = build_launch_command(
                        ros_version=args.ros_version,
                        launch_package=args.launch_package,
                        launch_file=args.launch_file,
                        launch_args=launch_args,
                    )
                    log_path = run_dir / f"{camera.name}.launch.log"
                    sdk_log_root = ensure_dir(run_dir / "sdk")
                    session_env = dict(runtime_env)
                    session_env["ORBBEC_LOG_DIR"] = str(sdk_log_root)
                    session = LaunchSession(
                        command=command,
                        work_dir=run_dir,
                        env=session_env,
                        log_path=log_path,
                        emit=emit,
                    )
                    emit(f"launch {camera.name}: " + " ".join(shlex.quote(a) for a in command))
                    session.start()
                    sessions.append(session)
                    if index < len(cameras) - 1:
                        time.sleep(launch_start_interval)

                # Wait for each camera to be ready
                for camera, session in zip(cameras, sessions):
                    emit(f"waiting for {camera.name} to start...")
                    try:
                        wait_for_launch_start(session, startup_timeout, emit=emit)
                    except Exception as exc:
                        raise RuntimeError(f"camera={camera.name}: {exc}") from exc

                # Check each camera
                images_dir = results_dir / "images" if save_images_count > 0 else None
                for camera, session, yaml_params in zip(cameras, sessions, yaml_params_list):
                    emit(f"checking camera: {camera.name}")
                    camera_image_topics = image_topics_for_camera(
                        configured_image_topics,
                        image_topic_cameras,
                        camera.name,
                    )
                    if save_images_count > 0 and camera.name not in image_monitors:
                        if auto_discover_image_topics:
                            camera_image_topics = discover_image_topics(
                                harness=stream_harness,
                                camera_name=camera.name,
                                timeout=topic_timeout,
                            )
                            emit(
                                f"[IMAGE] discovered topics for {camera.name}: "
                                + ", ".join(camera_image_topics)
                            )
                        image_monitor = ImageCaptureMonitor(
                            harness=stream_harness,
                            camera_name=camera.name,
                            topics=camera_image_topics,
                            output_root=results_dir / "images",
                            save_images_count=save_images_count,
                            skip_frames=skip_image_frames,
                            path_sequence=image_paths,
                            active=False,
                        )
                        image_monitors[camera.name] = image_monitor
                        resources.callback(image_monitor.close)
                        emit(f"persistent image subscriptions are ready for {camera.name}")
                    cam = _check_one_camera(
                        camera_name=camera.name,
                        yaml_params=yaml_params,
                        supported_params=supported_params,
                        declaration_filter_enabled=declaration_filter_enabled,
                        ros_version=args.ros_version,
                        runtime_env=runtime_env,
                        topic_timeout=topic_timeout,
                        service_timeout=service_timeout,
                        skip_topic_check=args.skip_topic_check,
                        skip_service_check=args.skip_service_check,
                        save_images_count=save_images_count,
                        skip_image_frames=skip_image_frames,
                        image_topic_templates=camera_image_topics,
                        images_dir=images_dir,
                        image_path_sequence=image_paths,
                        auto_discover_image_topics=False,
                        image_harness=stream_harness,
                        image_monitor=image_monitors.get(camera.name),
                        emit=emit,
                    )
                    run_result["cameras"].append(cam)
                    for camera_warning in cam.get("warnings", []):
                        warning = {**camera_warning, "run": run_index}
                        run_result.setdefault("warnings", []).append(warning)
                        result.setdefault("warnings", []).append(warning)
                    if cam.get("resubscribed_image_topics"):
                        recovered_topics = list(cam["resubscribed_image_topics"])
                        recovered = cam["image_save_status"] == "passed"
                        warning = {
                            "run": run_index,
                            "camera": camera.name,
                            "action": "recreate-image-subscription",
                            "topics": recovered_topics,
                            "outcome": "recovered" if recovered else "failed",
                            "message": (
                                "image streams recovered after subscription recreation; "
                                "run accepted"
                                if recovered
                                else "image streams did not recover after subscription recreation"
                            ),
                        }
                        run_result.setdefault("warnings", []).append(warning)
                        result.setdefault("warnings", []).append(warning)
                    if cam["image_save_status"] == "failed":
                        warning = {
                            "run": run_index,
                            "camera": camera.name,
                            "action": "save-images",
                            "message": cam["image_save_error"],
                        }
                        run_result.setdefault("warnings", []).append(warning)
                        result.setdefault("warnings", []).append(warning)

                if sensor_baseline is None:
                    sensor_baseline = discover_sensor_topics(
                        harness=stream_harness,
                        camera_names=camera_names,
                        point_cloud_topics=configured_point_cloud_topics,
                        imu_topics=configured_imu_topics,
                        timeout=topic_timeout,
                        ensure_running=lambda: [
                            session.assert_running() for session in sessions
                        ],
                    )
                    result["point_cloud_topics"] = sensor_baseline[0]
                    result["imu_topics"] = sensor_baseline[1]
                    emit(
                        f"sensor baseline: {len(sensor_baseline[0])} point cloud, "
                        f"{len(sensor_baseline[1])} IMU topic(s)"
                    )
                point_cloud_topics, imu_topics, sensor_topic_cameras = sensor_baseline
                if sensor_monitor is None and (point_cloud_topics or imu_topics):
                    sensor_monitor = SensorCaptureMonitor(
                        harness=stream_harness,
                        point_cloud_topics=point_cloud_topics,
                        imu_topics=imu_topics,
                        topic_cameras=sensor_topic_cameras,
                        output_root=results_dir / "images",
                        save_count=save_images_count,
                        skip_frames=skip_image_frames,
                        active=False,
                        path_sequence=sensor_paths,
                    )
                    resources.callback(sensor_monitor.close)
                    emit("persistent point cloud/IMU subscriptions are ready")
                sensor_timeout = max(
                    topic_timeout,
                    2.0 * max(save_images_count, 1) + 5.0,
                )
                resubscribed_point_cloud_topics: List[str] = []

                def log_point_cloud_resubscribe(topics, elapsed: float) -> None:
                    resubscribed_point_cloud_topics.extend(topics)
                    emit(
                        f"[POINT_CLOUD][WARN] run {run_index}: no messages from "
                        f"{', '.join(topics)} after {elapsed:.1f}s; "
                        "recreating subscription(s)"
                    )

                sensor_ok, sensor_snapshot, sensor_message = (
                    capture_sensor_artifacts(
                        harness=stream_harness,
                        point_cloud_topics=point_cloud_topics,
                        imu_topics=imu_topics,
                        topic_cameras=sensor_topic_cameras,
                        output_root=results_dir / "images",
                        save_count=save_images_count,
                        timeout=sensor_timeout,
                        skip_frames=skip_image_frames,
                        path_sequence=sensor_paths,
                        ensure_running=lambda: [
                            session.assert_running() for session in sessions
                        ],
                        monitor=sensor_monitor,
                        resubscribe_after_seconds=POINT_CLOUD_RESUBSCRIBE_AFTER_SECONDS,
                        on_resubscribe=log_point_cloud_resubscribe,
                    )
                )
                run_result["sensors"] = sensor_snapshot
                if resubscribed_point_cloud_topics:
                    recovered_topics = sorted(set(resubscribed_point_cloud_topics))
                    recovered = sensor_ok
                    warning = {
                        "run": run_index,
                        "action": "recreate-point-cloud-subscription",
                        "topics": recovered_topics,
                        "outcome": "recovered" if recovered else "failed",
                        "message": (
                            "point cloud recovered after subscription recreation; run accepted"
                            if recovered
                            else "point cloud did not recover after subscription recreation"
                        ),
                    }
                    run_result.setdefault("warnings", []).append(warning)
                    result.setdefault("warnings", []).append(warning)
                    emit(
                        f"[POINT_CLOUD][WARN] run {run_index}: "
                        f"{'recovered' if recovered else 'failed'} after subscription "
                        f"recreation: {', '.join(recovered_topics)}"
                        + ("; accepting run" if recovered else "")
                    )
                if not sensor_ok:
                    raise RuntimeError(sensor_message)
                emit(sensor_message)

                failed = any(
                    status_has_failure(cam[k])
                    for cam in run_result["cameras"]
                    for k in ("param_checks", "topic_checks", "service_checks")
                )
                run_result["status"] = "failed" if failed else "passed"
                if failed:
                    run_result["failure_details"] = run_failure_details(run_result)
            except KeyboardInterrupt:
                run_result["status"] = "interrupted"
                emit("run interrupted by user")
            except Exception as exc:  # noqa: BLE001
                run_result["status"] = "failed"
                run_result["error"] = str(exc)
                run_result["failure_details"] = run_failure_details(run_result)
                emit(f"run failed: {exc}")
            finally:
                for session in sessions:
                    session.stop()

            result["runs"].append(run_result)
            if run_result["status"] == "passed":
                result["runs_passed"] += 1
            outcome_message = (
                f"run {run_index}/"
                f"{run_count if run_count is not None else 'duration'}: "
                f"{run_result['status']}"
            )
            if run_result["status"] in {"passed", "failed"}:
                emit_cycle_outcome(
                    emit,
                    outcome_message,
                    current=run_index,
                    total=run_count,
                    status=run_result["status"],
                )
            else:
                emit(outcome_message)
            if INTERRUPTED:
                break
            if run_result["status"] == "failed" and not args.continue_on_failure:
                emit("stopping after failed run (use --continue-on-failure to continue)")
                break

        if INTERRUPTED:
            result["status"] = "interrupted"
        else:
            completed = len(result["runs"])
            result["status"] = (
                "passed" if result["runs_passed"] == completed else "failed"
            )
    except KeyboardInterrupt:
        result["status"] = "interrupted"
        emit("test interrupted by user")
    finally:
        resources.close()
        result["elapsed_seconds"] = time.monotonic() - test_start_monotonic
        (results_dir / "summary.md").write_text(build_summary(result), encoding="utf-8")
        emit(
            f"test finished with status {result['status']}",
            event="completed",
            status=result["status"],
        )
        payload = contract_result(
            test_id=TEST_ID,
            run_id=run_id,
            started_at=run_started_at,
            ended_at=iso_now(),
            request=namespace_request(args),
            details=result,
            summary={
                "passed_runs": result["runs_passed"],
                "completed_runs": len(result["runs"]),
            },
            artifacts=artifact_list(results_dir),
        )
        atomic_write_json(results_dir / "result.json", payload)
        signal.signal(signal.SIGINT, previous_sigint_handler)

    passed = result["runs_passed"]
    emit(f"finished: {passed}/{len(result['runs'])} completed runs passed")
    if result["status"] == "passed":
        return 0
    if result["status"] == "interrupted":
        return 130
    return 1


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Stress-test Orbbec camera launch parameter loading via config_file_path.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  # Single camera\n"
            "  python3 ./launch_param_load_stress.py --ros-version 2 "
            "--launch-file gemini_330_series.launch.py "
            "--camera name=camera,config-file-path=/path/to/test_config.yaml\n\n"
            "  # Multi-camera (each with own serial and config)\n"
            "  python3 ./launch_param_load_stress.py --ros-version 2 "
            "--launch-file gemini_330_series.launch.py "
            "--camera name=camera1,serial-number=SN001,config-file-path=/path/cam1.yaml "
            "--camera name=camera2,serial-number=SN002,config-file-path=/path/cam2.yaml\n\n"
            "  # Stress test (repeat 20 times)\n"
            "  python3 ./launch_param_load_stress.py --ros-version 2 "
            "--launch-file gemini_330_series.launch.py "
            "--camera name=camera,config-file-path=/path/to/test_config.yaml --run-count 20\n"
        ),
    )
    parser.add_argument(
        "--show-verification-map",
        action="store_true",
        help="Print what each verification layer checks and exit without launching",
    )
    parser.add_argument("--ros-version", choices=("1", "2"), default=os.environ.get("ROS_VERSION", "2"))
    parser.add_argument("--ros-setup", default=os.environ.get("ORBBEC_ROS_SETUP", ""))
    parser.add_argument(
        "--driver-setup",
        default=os.environ.get("ORBBEC_DRIVER_SETUP", os.environ.get("ORBBEC_CAMERA_SETUP", "")),
    )
    parser.add_argument("--launch-package", default="orbbec_camera")
    parser.add_argument("--launch-file", default="", help="Launch filename or absolute/relative launch path")
    parser.add_argument(
        "--camera",
        action="append",
        default=[],
        metavar="SPEC",
        help=(
            "Camera launch arguments as comma-separated KEY=VALUE fields. "
            "Supported keys: name, serial-number, usb-port, device-ip, "
            "device-port, config-file-path. Repeat for multiple cameras."
        ),
    )
    parser.add_argument("--launch-arg", action="append", default=[], help="Extra launch arg, KEY=VALUE or KEY:=VALUE")
    parser.add_argument(
        "--sdk-log-level",
        choices=("debug", "info", "warn", "error", "fatal", "none"),
        default="debug",
        help="Orbbec SDK file log level (default: debug)",
    )
    parser.add_argument("--startup-timeout", default="30", help="Wait time before checks, supports seconds, 1m")
    parser.add_argument(
        "--launch-start-interval",
        default="2",
        help="Delay in seconds between starting each camera launch (default: 2)",
    )
    parser.add_argument("--topic-timeout", default="20", help="Max wait time for each enabled stream topic")
    parser.add_argument("--service-timeout", default="15", help="Max wait time for each param/service command")
    parser.add_argument("--run-count", type=int, default=None, metavar="N",
                        help="Optional maximum complete test cycles")
    parser.add_argument(
        "--continue-on-failure",
        action="store_true",
        help="Continue with the next test cycle after a failed cycle (default: stop)",
    )
    parser.add_argument(
        "--duration",
        default="",
        help="Optional maximum wall time, such as 300, 15m, or 2h",
    )
    parser.add_argument("--results-dir", default="")
    parser.add_argument("--skip-topic-check", action="store_true")
    parser.add_argument("--skip-service-check", action="store_true")
    parser.add_argument(
        "--image-topic",
        action="append",
        default=[],
        help=(
            "Image or CompressedImage topic to save; can repeat and supports {camera}. "
            "When omitted, all published image streams under each camera are discovered."
        ),
    )
    parser.add_argument(
        "--point-cloud-topic",
        action="append",
        default=[],
        help=(
            "PointCloud2 topic template to require; can repeat and supports {camera}. "
            "When omitted, point cloud topics are discovered on the first run."
        ),
    )
    parser.add_argument(
        "--imu-topic",
        action="append",
        default=[],
        help=(
            "Imu topic template to require; can repeat and supports {camera}. "
            "When omitted, IMU topics are discovered on the first run."
        ),
    )
    parser.add_argument(
        "--save-image-count",
        type=int,
        default=1,
        metavar="N",
        help=(
            "Save N artifacts per topic per run (image/IMU PNG, point cloud PLY; "
            "0 = validation only)"
        ),
    )
    parser.add_argument(
        "--skip-image-frames",
        type=int,
        default=0,
        metavar="N",
        help=(
            "Skip the first N messages per image, point cloud, and IMU topic "
            "before capture (default: 0)"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s {}".format(TOOL_VERSION),
    )
    args = parser.parse_args(argv)
    if not args.show_verification_map:
        if not args.launch_file:
            parser.error("--launch-file is required unless --show-verification-map is used")
        if not args.camera:
            parser.error("at least one --camera with config-file-path is required")
        if not str(args.duration or "").strip() and args.run_count is None:
            parser.error("at least one of --duration or --run-count is required")
        if args.run_count is not None and args.run_count < 1:
            parser.error("--run-count must be >= 1")
        if args.save_image_count < 0:
            parser.error("--save-image-count must be >= 0")
        if args.skip_image_frames < 0:
            parser.error("--skip-image-frames must be >= 0")
    return args


def main() -> None:
    try:
        args = parse_args()
        if args.show_verification_map:
            print(build_verification_map_text(), end="")
            sys.exit(0)
        sys.exit(run(args))
    except KeyboardInterrupt:
        print(f"[{timestamp()}] test interrupted by user", flush=True)
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        if INTERRUPTED:
            print(f"[{timestamp()}] test interrupted by user", flush=True)
            sys.exit(130)
        print(f"[{timestamp()}] error: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
