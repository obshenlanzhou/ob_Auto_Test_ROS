from __future__ import annotations

import csv
import json
import math
import os
import re
import shlex
import signal
import shutil
import subprocess
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from statistics import fmean
from typing import Any, Deque, Dict, List, Optional

from orbbec_camera_auto_test.core.gpu_benchmark import number
from orbbec_camera_auto_test.core.transport_config import read_transport_config

from .file_preview import PREVIEW_BYTES, READ_CHUNK, result_preview_or_default
from .standalone import (
    build_command as build_standalone_command,
    last_events,
    manifest_catalog,
    validate_request as validate_standalone_request,
    validate_result_contract,
)


DEFAULT_ROS_SETUP = "/opt/ros/humble/setup.bash"
DEFAULT_ROS1_SETUP = "/opt/ros/one/setup.bash"
ROS_INSTALL_ROOT = Path("/opt/ros")
MAX_BUFFERED_LOG_LINES = 2000


def _first_existing_setup(base_dir: Path) -> str:
    for name in ("setup.bash", "setup.zsh"):
        candidate = base_dir / name
        if candidate.is_file():
            return str(candidate)
    return str(base_dir / "setup.bash")


def _setup_from_env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if not value:
            continue
        path = Path(value).expanduser()
        if path.is_dir():
            return _first_existing_setup(path)
        return str(path)
    return ""


DEFAULT_CAMERA_SETUP = _setup_from_env("ORBBEC_ROS2_CAMERA_SETUP", "ORBBEC_DRIVER_SETUP")
DEFAULT_ROS1_CAMERA_SETUP = _setup_from_env("ORBBEC_ROS1_CAMERA_SETUP")
SPECIAL_LAUNCH_CONFIGS = {
    "gemini_301_series.launch.py": {"dual_color": "gemini305_dual_color.yaml"},
    "gemini_301_series.launch": {"dual_color": "gemini305_dual_color.yaml"},
    "gemini2L.launch.py": {"dual_ir": "gemini2L_dual_ir.yaml"},
    "gemini2L.launch": {"dual_ir": "gemini2L_dual_ir.yaml"},
}
STREAM_LAUNCH_ARGS = {
    "enable_color",
    "enable_left_color",
    "enable_right_color",
    "enable_depth",
    "enable_ir",
    "enable_left_ir",
    "enable_right_ir",
    "enable_point_cloud",
    "enable_colored_point_cloud",
    "enable_accel",
    "enable_gyro",
    "enable_sync_output_accel_gyro",
}
STREAM_PROFILE_OPTIONS = {
    f"{stream}_{field}": field
    for stream in ("color", "depth", "ir", "left_ir", "right_ir", "left_color", "right_color")
    for field in ("width", "height", "fps", "format")
}
PRESET_IMAGE_STREAMS = {
    "dual_color": ("left_color", "right_color"),
    "dual_ir": ("left_ir", "right_ir"),
}


def _installed_ros_version(prefix: Path) -> str:
    for directory in ("environment", "catkin_env_hook"):
        hook = prefix / "share" / "ros_environment" / directory / "1.ros_version.sh"
        try:
            content = hook.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        match = re.search(r"(?m)^\s*export\s+ROS_VERSION=['\"]?([12])['\"]?\s*$", content)
        if match:
            return match.group(1)
    return ""


def _default_ros_setup_for_version(ros_version: str) -> str:
    ros_version = str(ros_version)
    # Preserve overlay/underlay order from the sourced environment. Sorting all
    # prefixes together would prefer a system install over an active custom one.
    variables = ("AMENT_PREFIX_PATH", "CMAKE_PREFIX_PATH") if ros_version == "2" else ("CMAKE_PREFIX_PATH", "AMENT_PREFIX_PATH")
    active_prefixes = list(dict.fromkeys(
        Path(value).expanduser().resolve()
        for variable in variables
        for value in os.environ.get(variable, "").split(os.pathsep) if value
    ))
    prefixes = list(active_prefixes)
    if ROS_INSTALL_ROOT.is_dir():
        prefixes.extend(sorted(ROS_INSTALL_ROOT.iterdir()))
    candidates = list(dict.fromkeys(
        (prefix / "setup.bash").resolve()
        for prefix in prefixes
        if _installed_ros_version(prefix) == ros_version and (prefix / "setup.bash").is_file()
    ))
    if os.environ.get("ROS_VERSION", ros_version) == ros_version:
        for prefix in active_prefixes:
            setup = (prefix / "setup.bash").resolve()
            if setup in candidates:
                return str(setup)
    active_distro = os.environ.get("ROS_DISTRO", "").strip()
    active = (ROS_INSTALL_ROOT / active_distro / "setup.bash").resolve()
    if active_distro and active in candidates:
        return str(active)
    return str(candidates[0]) if len(candidates) == 1 else ""


def _saved_or_detected_ros_setup(saved: Any, ros_version: str) -> str:
    value = str(saved or "").strip()
    # Migrate only missing historical UI defaults; preserve custom paths.
    if value in {DEFAULT_ROS_SETUP, DEFAULT_ROS1_SETUP} and not Path(value).is_file():
        value = ""
    return value or _default_ros_setup_for_version(ros_version)


def _default_camera_setup_for_version(ros_version: str) -> str:
    return DEFAULT_ROS1_CAMERA_SETUP if str(ros_version) == "1" else DEFAULT_CAMERA_SETUP


def _find_auto_test_ws() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "run_camera_auto_test.sh").is_file() and (parent / "src").is_dir():
            return parent

    cwd = Path.cwd().resolve()
    for parent in [cwd, *cwd.parents]:
        if (parent / "run_camera_auto_test.sh").is_file() and (parent / "src").is_dir():
            return parent

    return cwd


AUTO_TEST_WS = _find_auto_test_ws()
CORE_PACKAGE_ROOT = AUTO_TEST_WS / "src" / "orbbec_camera_auto_test"
RESULTS_ROOT = AUTO_TEST_WS / "results"
UI_RESULTS_ROOT = RESULTS_ROOT / "ui_runs"
CONFIG_PATH = RESULTS_ROOT / "ui_config.json"
STANDALONE_ROOT = AUTO_TEST_WS.parent / "standalone_test_scripts"
LOCALHOST_SHM_PROFILE = Path(__file__).resolve().with_name("fastdds_localhost.xml")
TRANSPORT_MODE = "transport_latency"
FRAMEWORK_MODES = {"functional", "performance", TRANSPORT_MODE, "restart", "stream_stall", "all"}
MODE_CONFIG_KEYS = (
    "performance_scenario",
    "transport_mode",
    "transport_receiver",
    "transport_camera_config",
    "transport_reliability",
    "transport_setup",
    "transport_warmup_frames",
    "transport_warmup_timeout_sec",
    "launch_file",
    "launch_config",
    "stream_options",
    "run_count",
    "continue_on_error",
    "duration",
    "stable_seconds",
    "stream_timeout",
    "max_gap_seconds",
    "restart_delay",
    "image_topics",
    "warning_interval_sec",
    "warmup_sec",
    "save_csv",
    "queue_size",
    "camera_name",
    "serial_number",
    "usb_port",
    "config_file_path",
    "launch_args",
)


def _discover_sibling_driver_setup(ros_version: str) -> str:
    repositories_root = AUTO_TEST_WS.parent.parent
    if not repositories_root.is_dir():
        return ""
    if str(ros_version) == "1":
        marker = Path("src/OrbbecSDK_ROS1")
        setup = Path("devel/setup.bash")
    else:
        marker = Path("src/OrbbecSDK_ROS2")
        setup = Path("install/setup.bash")
    candidates = [
        repository / setup
        for repository in sorted(repositories_root.iterdir())
        if repository.is_dir()
        and (repository / marker).is_dir()
        and (repository / setup).is_file()
    ]
    preferred = [
        candidate
        for candidate in candidates
        if "v2" in candidate.parent.parent.name.lower()
    ]
    if len(preferred) == 1:
        return str(preferred[0])
    return str(candidates[0]) if len(candidates) == 1 else ""


DEFAULT_CAMERA_SETUP = DEFAULT_CAMERA_SETUP or _discover_sibling_driver_setup("2")
DEFAULT_ROS1_CAMERA_SETUP = DEFAULT_ROS1_CAMERA_SETUP or _discover_sibling_driver_setup("1")


def setup_defaults() -> Dict[str, Dict[str, str]]:
    return {
        "2": {
            "ros_setup": _default_ros_setup_for_version("2"),
            "driver_setup": DEFAULT_CAMERA_SETUP,
        },
        "1": {
            "ros_setup": _default_ros_setup_for_version("1"),
            "driver_setup": DEFAULT_ROS1_CAMERA_SETUP,
        },
    }


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def create_unique_run_dir(base_run_id: str) -> tuple[str, Path]:
    ensure_dir(UI_RESULTS_ROOT)
    for index in range(1, 1000):
        run_id = base_run_id if index == 1 else f"{base_run_id}_{index:02d}"
        run_root = UI_RESULTS_ROOT / run_id
        try:
            run_root.mkdir()
        except FileExistsError:
            continue
        return run_id, run_root
    raise RuntimeError(f"unable to allocate results directory for {base_run_id}")


def read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def _read_latest_csv_row(path: Path) -> Dict[str, str]:
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as stream:
            header = stream.readline().decode("utf-8", errors="replace").strip()
            if not header:
                return {}
            stream.seek(0, os.SEEK_END)
            end = stream.tell()
            chunk_size = min(8192, end)
            stream.seek(max(0, end - chunk_size))
            tail = stream.read().decode("utf-8", errors="replace")
    except OSError:
        return {}
    lines = [line for line in tail.splitlines() if line.strip()]
    if not lines:
        return {}
    if lines[0] == header and len(lines) == 1:
        return {}
    last_line = lines[-1]
    try:
        headers = next(csv.reader([header]))
        values = next(csv.reader([last_line]))
    except csv.Error:
        return {}
    return dict(zip(headers, values))


def _read_csv_rows(path: Path, *, tail_bytes: int | None = None) -> List[Dict[str, str]]:
    if not path.is_file():
        return []
    try:
        with path.open("rb") as stream:
            header = stream.readline().decode("utf-8", errors="replace").strip()
            if not header:
                return []
            stream.seek(0, os.SEEK_END)
            end = stream.tell()
            offset = max(0, end - tail_bytes) if tail_bytes is not None else 0
            if not offset:
                stream.seek(0)
            else:
                stream.seek(offset - 1)
                if stream.read(1) != b"\n":
                    stream.readline()
            tail = stream.read().decode("utf-8", errors="replace")
    except OSError:
        return []

    # An append may be in progress. Only parse complete CSV lines.
    lines = [line for line in tail.rpartition("\n")[0].splitlines() if line.strip()]
    if not lines:
        return []
    if lines[0] == header:
        lines = lines[1:]
    try:
        headers = next(csv.reader([header]))
    except csv.Error:
        return []

    rows: List[Dict[str, str]] = []
    for line in lines:
        try:
            values = next(csv.reader([line]))
        except csv.Error:
            continue
        if len(values) == len(headers):
            rows.append(dict(zip(headers, values)))
    return rows


def _latest_csv_sample(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    if not rows:
        return []

    latest_elapsed = max(_float_value(row, "elapsed_seconds", -1.0) for row in rows)
    if latest_elapsed < 0.0:
        return [rows[-1]]
    return [
        row
        for row in rows
        if abs(_float_value(row, "elapsed_seconds", -1.0) - latest_elapsed) < 0.0005
    ]


def _read_latest_csv_rows(path: Path) -> List[Dict[str, str]]:
    return _latest_csv_sample(_read_csv_rows(path, tail_bytes=32768))


def _average_system_scopes(rows: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    groups: dict[tuple[str, str], list[Dict[str, str]]] = {}
    for row in rows:
        key = (row.get("scope", ""), row.get("camera_name", ""))
        groups.setdefault(key, []).append(row)

    averages = []
    for (scope, camera_name), samples in groups.items():
        average: Dict[str, Any] = {
            "scope": scope,
            "camera_name": camera_name,
            "label": ":".join(filter(None, (scope, camera_name))) or "总计",
        }
        for key in ("cpu_percent", "memory_rss_mb", "pid_count"):
            values = [value for row in samples if (value := number(row.get(key))) is not None]
            average[key] = fmean(values) if values else None

        gpu_samples: dict[str, list[float]] = {}
        for row in samples:
            value = number(row.get("gpu_percent"))
            if value is not None:
                gpu_samples.setdefault(row.get("gpu_scope") or "", []).append(value)
        gpu_scope = next((key for key in ("process", "device", "") if key in gpu_samples), None)
        values = gpu_samples.get(gpu_scope or "", [])
        average.update(
            gpu_scope=gpu_scope or None,
            gpu_percent=fmean(values) if values else None,
        )
        averages.append(average)
    return averages


def _latest_file(root: Path, name: str) -> Path | None:
    candidates = [path for path in root.rglob(name) if path.is_file()]
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _float_value(payload: Dict[str, str], key: str, default: float = 0.0) -> float:
    try:
        return float(payload.get(key, default) or default)
    except (TypeError, ValueError):
        return default


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _wall_elapsed_seconds(started_at: str | None, ended_at: str | None) -> float:
    start = _parse_datetime(started_at)
    if start is None:
        return 0.0
    end = _parse_datetime(ended_at) or datetime.now()
    return max(0.0, (end - start).total_seconds())


def _positive_int(value: Any) -> Optional[int]:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _build_standalone_progress(
    events: List[Dict[str, Any]],
    *,
    supported: bool,
    requested_total: Optional[int],
    result: Optional[Dict[str, Any]] = None,
    event_counts: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    current = 0
    total = requested_total
    if event_counts is None:
        successes = sum(
            1
            for event in events
            if event.get("event") == "progress"
            and event.get("phase") == "completed-cycle"
        )
        failures = sum(
            1
            for event in events
            if (
                event.get("event") == "failure"
                or (
                    event.get("event") == "progress"
                    and event.get("phase") in {"failed-cycle", "failed"}
                )
            )
        )
    else:
        successes = max(0, int(event_counts.get("successes", 0)))
        failures = max(0, int(event_counts.get("failures", 0)))

    result_details = result.get("details") if isinstance(result, dict) else None
    if not isinstance(result_details, dict):
        result_details = result if isinstance(result, dict) else {}
    preview = result.get("_preview") if isinstance(result, dict) else None
    round_counts = preview.get("round_counts", {}) if isinstance(preview, dict) else {}
    for collection_name in ("cycles", "attempts", "tests", "runs"):
        counts = round_counts.get(collection_name) if isinstance(round_counts, dict) else None
        if (
            isinstance(counts, dict)
            and all(isinstance(value, int) and value >= 0 for value in counts.values())
            and any(counts.get(status, 0) for status in ("passed", "failed", "interrupted"))
        ):
            successes = counts.get("passed", 0)
            failures = counts.get("failed", 0)
            break
        records = result_details.get(collection_name)
        if not isinstance(records, list):
            continue
        status_values = [
            str(record.get("status") or "").lower()
            for record in records
            if isinstance(record, dict)
        ]
        if not any(
            status in {"passed", "failed", "interrupted"}
            for status in status_values
        ):
            continue
        successes = sum(status == "passed" for status in status_values)
        failures = sum(status == "failed" for status in status_values)
        break
    else:
        summary = result.get("summary", {}) if isinstance(result, dict) else {}
        if isinstance(summary, dict):
            for key in ("passed_cycles", "successful_restarts", "passed_tests", "passed_runs"):
                if key in summary:
                    try:
                        successes = max(0, int(summary[key] or 0))
                    except (TypeError, ValueError, OverflowError):
                        continue
                    break
            for key in ("failed_cycles", "failed_attempts", "failed_tests", "failed_runs"):
                if key in summary:
                    try:
                        failures = max(0, int(summary[key] or 0))
                    except (TypeError, ValueError, OverflowError):
                        continue
                    break
        result_status = (
            str(result.get("status") or "").lower()
            if isinstance(result, dict)
            else ""
        )
        if result_status == "passed" and not successes and not failures:
            successes = 1
        elif result_status == "failed" and not successes and not failures:
            failures = 1

    if not supported:
        return {
            "supported": False,
            "current": None,
            "total": None,
            "successes": successes,
            "failures": failures,
        }

    for event in reversed(events):
        if event.get("event") != "progress":
            continue
        event_current = _positive_int(event.get("current"))
        event_total = _positive_int(event.get("total"))
        event_cycle = _positive_int(event.get("cycle"))
        if event_cycle is not None and event.get("stream_index") is not None:
            event_current = event_cycle
            if requested_total is not None:
                event_total = requested_total
        if event_current is not None:
            current = event_current
        if event_total is not None:
            total = event_total
        break
    return {
        "supported": True,
        "current": current,
        "total": total,
        "successes": successes,
        "failures": failures,
    }


def _duration_like_value(value: str) -> float:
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
    return float(raw) * multiplier


def _runs_transport(mode: str, scenario: str) -> bool:
    return mode == TRANSPORT_MODE or (mode in {"performance", "all"} and scenario == TRANSPORT_MODE)


def _int_value(payload: Dict[str, str], key: str, default: int = 0) -> int:
    try:
        return int(float(payload.get(key, default) or default))
    except (TypeError, ValueError):
        return default


def _format_topic_label(label: str) -> str:
    if not label:
        return ""
    stream_markers = (
        ("left_color", "_left_color_"),
        ("right_color", "_right_color_"),
        ("left_ir", "_left_ir_"),
        ("right_ir", "_right_ir_"),
        ("color", "_color_"),
        ("depth", "_depth_"),
        ("ir", "_ir_"),
    )
    padded = f"_{label}_"
    for stream_name, marker in stream_markers:
        if marker not in padded:
            continue
        before, after = padded.split(marker, 1)
        camera_name = before.strip("_")
        suffix = after.strip("_").replace("_", "/").replace("image/raw", "image_raw")
        if camera_name:
            return f"/{camera_name}/{stream_name}/{suffix}".rstrip("/")
        return f"/{stream_name}/{suffix}".rstrip("/")
    return "/" + label.replace("_", "/").replace("image/raw", "image_raw")


_FRAME_CONFIG_RE = re.compile(
    r"\[(?P<node>[^\]]+)\]: (?P<stream>left_color|right_color|color|depth|left_ir|right_ir|ir) Frame - Width: "
    r"(?P<width>\d+) Height: (?P<height>\d+) fps: (?P<fps>\d+) Format: (?P<format>\S+)"
)


def _read_stream_config_from_launch_log(run_root: Path) -> Dict[tuple[str, str], Dict[str, Any]]:
    launch_path = _latest_file(run_root, "launch.log")
    if launch_path is None:
        return {}
    configs: Dict[tuple[str, str], Dict[str, Any]] = {}
    try:
        lines = launch_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    for line in lines:
        match = _FRAME_CONFIG_RE.search(line)
        if not match:
            continue
        node_name = match.group("node").split(".")[0]
        stream = match.group("stream")
        configs[(node_name, stream)] = {
            "width": int(match.group("width")),
            "height": int(match.group("height")),
            "fps": int(match.group("fps")),
            "format": match.group("format"),
        }
    return configs


def _stream_key_from_topic(topic_name: str) -> str:
    if "/left_color/" in topic_name:
        return "left_color"
    if "/right_color/" in topic_name:
        return "right_color"
    if "/left_ir/" in topic_name:
        return "left_ir"
    if "/right_ir/" in topic_name:
        return "right_ir"
    if "/color/" in topic_name:
        return "color"
    if "/depth/" in topic_name:
        return "depth"
    if "/ir/" in topic_name:
        return "ir"
    return ""


def _camera_name_from_topic(topic_name: str) -> str:
    parts = [part for part in topic_name.split("/") if part]
    if len(parts) >= 2:
        return parts[0]
    return ""


def _point_cloud_format(topic_name: str) -> str:
    normalized = topic_name.rstrip("/")
    if normalized.endswith("/depth_registered/points"):
        return "XYZRGB"
    if normalized.endswith("/points"):
        return "XYZ"
    return ""


def build_performance_metrics(
    run_root: Path,
    *,
    started_at: str | None = None,
    ended_at: str | None = None,
    transport_run: bool = False,
) -> Dict[str, Any]:
    system_path = _latest_file(run_root, "system_usage.csv")
    fps_path = _latest_file(run_root, "fps.csv")
    gpu_path = _latest_file(run_root, "gpu_transport_progress.json")
    gpu_transport = read_json(gpu_path, {}) if gpu_path else {}
    progress_path = _latest_file(run_root, "transport_progress.csv")
    transport_rows = []
    transport_final = False
    if progress_path:
        transport_rows = _read_latest_csv_rows(progress_path.with_name("transport_summary.csv"))
        transport_final = bool(transport_rows)
        if not transport_final:
            transport_rows = _read_latest_csv_rows(progress_path)
    elif not gpu_transport:
        partial_path = _latest_file(run_root, "transport_phase_summary.csv")
        if partial_path:
            transport_rows = _read_latest_csv_rows(partial_path)
    system_averages = []
    system_rows = []
    if system_path:
        if transport_run or progress_path or gpu_transport or transport_rows:
            system_history = _read_csv_rows(system_path)
            system_rows = _latest_csv_sample(system_history)
            system_averages = _average_system_scopes(system_history)
        else:
            system_rows = _read_latest_csv_rows(system_path)
    system_row = system_rows[-1] if system_rows else {}
    fps_row = _read_latest_csv_row(fps_path) if fps_path else {}
    preferred_system_row = next(
        (
            row
            for row in system_rows
            if row.get("scope") == "total" and row.get("camera_name") == "all"
        ),
        None,
    )
    if preferred_system_row is None:
        preferred_system_row = next(
            (row for row in system_rows if row.get("scope") == "shared_container"),
            None,
        )
    if preferred_system_row is None:
        preferred_system_row = system_row

    sampled_elapsed_seconds = max(
        _float_value(system_row, "elapsed_seconds"),
        _float_value(fps_row, "elapsed_seconds"),
        _float_value(transport_rows[-1], "elapsed_seconds") if transport_rows else 0.0,
    )
    elapsed_seconds = sampled_elapsed_seconds or _wall_elapsed_seconds(started_at, ended_at)
    stream_configs = _read_stream_config_from_launch_log(run_root)
    if isinstance(gpu_transport, dict) and gpu_transport.get("rows"):
        # The legacy benchmark has one camera and identifies rows by stream only.
        gpu_stream_configs = {stream: config for (_, stream), config in stream_configs.items()}
        cloud_formats = {"points": "XYZ", "colored_points": "XYZRGB"}
        for row in gpu_transport["rows"]:
            stream = row["stream"]
            camera = row.get("camera_name")
            config = stream_configs.get((camera, stream), {}) if camera else gpu_stream_configs.get(stream, {})
            width, height = config.get("width"), config.get("height")
            row["resolution"] = f"{width} x {height}" if width and height else None
            row["stream_format"] = cloud_formats.get(stream) or config.get("format")
    topics: List[Dict[str, Any]] = []
    suffixes = (
        "_ideal_fps",
        "_current_fps",
        "_avg_fps",
        "_dropped_frames",
        "_drop_rate",
    )
    labels = sorted(
        {
            key[: -len(suffix)]
            for key in fps_row
            for suffix in suffixes
            if key.endswith(suffix)
        }
    )
    for label in labels:
        topic_name = _format_topic_label(label)
        point_cloud_format = _point_cloud_format(topic_name)
        is_point_cloud = bool(point_cloud_format)
        stream_key = _stream_key_from_topic(topic_name)
        camera_name = _camera_name_from_topic(topic_name)
        stream_config = (
            stream_configs.get((camera_name, stream_key))
            or stream_configs.get(("", stream_key))
            or {}
        )
        topics.append(
            {
                "label": label,
                "topic": topic_name,
                "resolution": (
                    f"{stream_config.get('width')} x {stream_config.get('height')}"
                    if not is_point_cloud
                    and stream_config.get("width")
                    and stream_config.get("height")
                    else ""
                ),
                "stream_format": (
                    point_cloud_format if is_point_cloud else stream_config.get("format", "")
                ),
                "ideal_fps": _float_value(
                    {"value": stream_config.get("fps")},
                    "value",
                    _float_value(fps_row, f"{label}_ideal_fps"),
                ),
                "current_fps": _float_value(fps_row, f"{label}_current_fps"),
                "avg_fps": _float_value(fps_row, f"{label}_avg_fps"),
                "dropped_frames": _int_value(fps_row, f"{label}_dropped_frames"),
                "drop_rate": _float_value(fps_row, f"{label}_drop_rate"),
            }
        )

    if transport_rows:
        topics = []
        for row in transport_rows:
            topic = row.get("topic")
            if not topic:
                continue
            stream_key = row.get("stream") or _stream_key_from_topic(topic)
            cloud_format = {"points": "XYZ", "colored_points": "XYZRGB"}.get(stream_key) or _point_cloud_format(topic)
            camera = row.get("camera_name") or _camera_name_from_topic(topic)
            config = stream_configs.get((camera, stream_key), stream_configs.get(("", stream_key), {}))
            width, height = config.get("width"), config.get("height")
            topics.append({
                "topic": topic,
                "stream": row.get("stream") or {"XYZ": "points", "XYZRGB": "colored_points"}.get(cloud_format, stream_key),
                "camera_name": camera,
                "resolution": f"{width} x {height}" if not cloud_format and width and height else "",
                "stream_format": cloud_format or config.get("format", ""),
                "samples": _int_value(row, "samples"),
                "current_fps": _float_value(row, "current_fps"),
                "avg_fps": _float_value(row, "avg_fps"),
                "latency_avg_ms": _float_value(row, "latency_avg_ms") if row.get("latency_avg_ms") else None,
                "latency_p95_ms": _float_value(row, "latency_p95_ms") if row.get("latency_p95_ms") else None,
            })

    system_scopes: List[Dict[str, Any]] = []
    for row in system_rows:
        scope = row.get("scope", "")
        camera_name = row.get("camera_name", "")
        if not scope and not camera_name:
            continue
        system_scopes.append(
            {
                "scope": scope,
                "camera_name": camera_name,
                "label": f"{scope}:{camera_name}" if scope and camera_name else camera_name or scope,
                "pid_count": _int_value(row, "pid_count"),
                "cpu_percent": _float_value(row, "cpu_percent"),
                "gpu_percent": number(row.get("gpu_percent")),
                "memory_rss_mb": _float_value(row, "memory_rss_mb"),
            }
        )

    return {
        "transport_configured": any(row.get("camera_name") for row in transport_rows),
        "available": bool(system_row or fps_row or transport_rows or gpu_transport),
        "transport": bool(transport_rows),
        "gpu_transport": gpu_transport,
        "transport_final": transport_final,
        "transport_sampling_seconds": (
            _float_value(transport_rows[-1], "elapsed_seconds") if transport_rows else None
        ),
        "elapsed_seconds": elapsed_seconds,
        "sampled_elapsed_seconds": sampled_elapsed_seconds,
        "pid_count": _int_value(preferred_system_row, "pid_count"),
        "cpu_percent": _float_value(preferred_system_row, "cpu_percent"),
        "gpu_percent": number(preferred_system_row.get("gpu_percent")),
        "gpu_scope": preferred_system_row.get("gpu_scope") or None,
        "memory_rss_mb": _float_value(preferred_system_row, "memory_rss_mb"),
        "system_scopes": system_scopes,
        "system_averages": system_averages,
        "fps_topics": topics,
        "system_csv": str(system_path) if system_path else "",
        "fps_csv": str(fps_path) if fps_path else "",
    }


def build_restart_metrics(run_root: Path) -> Dict[str, Any]:
    result_path = _latest_file(run_root, "result.json")
    result = read_json(result_path, {}) if result_path else {}
    if isinstance(result, dict) and isinstance(result.get("details"), dict):
        result = result["details"]
    if not isinstance(result, dict) or "successful_restarts" not in result:
        return {"available": False}

    attempts = result.get("attempts", [])
    current_attempt = attempts[-1] if attempts else {}
    return {
        "available": True,
        "status": result.get("status", ""),
        "successful_restarts": int(result.get("successful_restarts", 0) or 0),
        "launch_attempts": int(result.get("launch_attempts", 0) or 0),
        "duration_seconds": float(result.get("duration_seconds", 0.0) or 0.0),
        "stable_seconds_required": float(result.get("stable_seconds_required", 0.0) or 0.0),
        "current_attempt": current_attempt.get("attempt", ""),
        "current_attempt_status": current_attempt.get("status", ""),
        "message": result.get("warning") or current_attempt.get("message", ""),
        "result_json": str(result_path) if result_path else "",
    }


def normalize_ros_domain_id(value: Any) -> str:
    text = "" if value is None else str(value).strip()
    if not text:
        return ""
    if not re.fullmatch(r"\d+", text):
        raise ValueError("ROS Domain ID must be an integer between 0 and 232")
    domain_id = int(text)
    if domain_id > 232:
        raise ValueError("ROS Domain ID must be an integer between 0 and 232")
    return str(domain_id)


def _ros_domain_environment_command(ros_version: Any, value: Any) -> str:
    if str(ros_version or "2").strip() != "2":
        return ""
    domain_id = normalize_ros_domain_id(value)
    return (
        f"export ROS_DOMAIN_ID={shlex.quote(domain_id)}"
        if domain_id
        else "unset ROS_DOMAIN_ID"
    )


def _ros_localhost_environment_command(
    ros_version: Any,
    value: Any,
    *,
    ros_distro_available: bool = True,
) -> str:
    if str(ros_version or "2").strip() != "2":
        return ""
    if not _bool_value(value):
        return "unset ROS_LOCALHOST_ONLY ROS_AUTOMATIC_DISCOVERY_RANGE"
    if ros_distro_available:
        commands = [
            'case "${ROS_DISTRO:-}" in',
            "  ardent|bouncy|crystal|dashing|eloquent|foxy|galactic|humble)",
            "    export ROS_LOCALHOST_ONLY=1",
            "    unset ROS_AUTOMATIC_DISCOVERY_RANGE",
            "    ;;",
            "  *)",
            "    unset ROS_LOCALHOST_ONLY",
            "    export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST",
            "    ;;",
            "esac",
        ]
    else:
        commands = [
            "export ROS_LOCALHOST_ONLY=1",
            "export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST",
        ]
    # Static peers can extend LOCALHOST discovery to other machines.
    commands.append("unset ROS_STATIC_PEERS")
    helper = LOCALHOST_SHM_PROFILE.with_suffix(".sh")
    distro = '"${ROS_DISTRO:-}"' if ros_distro_available else "unknown"
    commands.append(f"source {shlex.quote(str(helper))} {shlex.quote(str(LOCALHOST_SHM_PROFILE))} {distro}")
    return "\n".join(commands)


def load_config() -> Dict[str, Any]:
    config = read_json(CONFIG_PATH, {})
    ros_version = str(config.get("ros_version") or "2")
    if ros_version not in {"1", "2"}:
        ros_version = "2"
    domain_value = config.get("ros_domain_id", "")
    try:
        ros_domain_id = normalize_ros_domain_id(domain_value)
    except ValueError:
        ros_domain_id = ""
    loaded = {
        "ros_version": ros_version,
        "ros_domain_id": ros_domain_id,
        "ros_localhost_only": _bool_value(config.get("ros_localhost_only", True)),
        "ros_setup": _saved_or_detected_ros_setup(config.get("ros_setup"), ros_version),
        "camera_setup": config.get("camera_setup") or _default_camera_setup_for_version(ros_version),
        "host": config.get("host") or "127.0.0.1",
        "port": int(config.get("port") or 8000),
        "mode": config.get("mode") or "functional",
        "performance_scenario": config.get("performance_scenario") or "",
        "transport_mode": config.get("transport_mode") or "cross_process",
        "transport_receiver": config.get("transport_receiver") or "standard",
        "transport_camera_config": config.get("transport_camera_config") or "",
        "transport_reliability": config.get("transport_reliability") or "best_effort",
        "transport_setup": config.get("transport_setup") or "",
        "transport_warmup_frames": config.get("transport_warmup_frames") or "",
        "transport_warmup_timeout_sec": config.get("transport_warmup_timeout_sec") or "",
        "launch_file": config.get("launch_file") or "",
        "launch_config": config.get("launch_config") or "generic",
        "stream_options": config.get("stream_options") or {},
        "run_count": config.get("run_count") or "1",
        "continue_on_error": config.get("continue_on_error", False),
        "duration": config.get("duration") or "",
        "stable_seconds": config.get("stable_seconds") or "10",
        "stream_timeout": config.get("stream_timeout") or "60",
        "max_gap_seconds": config.get("max_gap_seconds") or "1.5",
        "restart_delay": config.get("restart_delay") or "2",
        "image_topics": config.get("image_topics") or "",
        "warning_interval_sec": config.get("warning_interval_sec") or "1.0",
        "warmup_sec": config.get("warmup_sec") or "2.0",
        "save_csv": config.get("save_csv") or "true",
        "queue_size": config.get("queue_size") or "10",
        "camera_name": config.get("camera_name") or "",
        "serial_number": config.get("serial_number") or "",
        "usb_port": config.get("usb_port") or "",
        "config_file_path": config.get("config_file_path") or "",
        "launch_args": config.get("launch_args") or "",
        "standalone_configs": config.get("standalone_configs") or {},
    }
    raw_mode_configs = config.get("mode_configs")
    mode_configs = (
        {
            mode: {
                key: value
                for key, value in values.items()
                if key in MODE_CONFIG_KEYS
            }
            for mode, values in raw_mode_configs.items()
            if mode in FRAMEWORK_MODES and isinstance(values, dict)
        }
        if isinstance(raw_mode_configs, dict)
        else {}
    )
    active_mode = loaded["mode"]
    if active_mode not in mode_configs:
        # Migrate the previous single-history format without discarding it.
        mode_configs[active_mode] = {
            key: loaded[key] for key in MODE_CONFIG_KEYS
        }
    performance_config = mode_configs.get("performance", {})
    if performance_config.get("performance_scenario") == TRANSPORT_MODE:
        transport_config = mode_configs.setdefault(
            TRANSPORT_MODE, {**performance_config, "performance_scenario": ""}
        )
        performance_config["performance_scenario"] = ""
        if active_mode == "performance":
            loaded.update(transport_config, mode=TRANSPORT_MODE)
    loaded["mode_configs"] = mode_configs
    return loaded


def save_config(payload: Dict[str, Any]) -> Dict[str, Any]:
    config = load_config()
    for key in (
        "ros_setup",
        "ros_version",
        "ros_domain_id",
        "ros_localhost_only",
        "camera_setup",
        "host",
        "port",
        "mode",
        "performance_scenario",
        "transport_mode",
        "transport_receiver",
        "transport_camera_config",
        "transport_reliability",
        "transport_setup",
        "transport_warmup_frames",
        "transport_warmup_timeout_sec",
        "launch_file",
        "launch_config",
        "stream_options",
        "run_count",
        "continue_on_error",
        "duration",
        "stable_seconds",
        "stream_timeout",
        "max_gap_seconds",
        "restart_delay",
        "image_topics",
        "warning_interval_sec",
        "warmup_sec",
        "save_csv",
        "queue_size",
        "camera_name",
        "serial_number",
        "usb_port",
        "config_file_path",
        "launch_args",
        "standalone_configs",
    ):
        if key in payload:
            value = payload[key]
            if key == "ros_domain_id":
                value = normalize_ros_domain_id(value)
            elif key == "ros_localhost_only":
                value = _bool_value(value)
            config[key] = value
    mode = _safe_text(payload.get("mode") or config.get("mode")) or "functional"
    if mode in FRAMEWORK_MODES:
        mode_config = dict(config.get("mode_configs", {}).get(mode, {}))
        for key in MODE_CONFIG_KEYS:
            if key in payload:
                mode_config[key] = payload[key]
        config.setdefault("mode_configs", {})[mode] = mode_config
    write_json(CONFIG_PATH, config)
    return config


def _safe_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _standalone_base_run_id(test_id: str, tool_version: str) -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{timestamp}_standalone_{test_id}_v{tool_version}"


def _append_arg(args: List[str], name: str, value: Any) -> None:
    text = _safe_text(value)
    if text:
        args.extend([name, text])


def _parse_extra_launch_args(raw: Any) -> List[str]:
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    return [line.strip() for line in str(raw or "").splitlines() if line.strip()]


def _parse_multiline_values(raw: Any) -> List[str]:
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    return [line.strip() for line in str(raw or "").splitlines() if line.strip()]


def _parse_run_count(raw: Any) -> int:
    text = _safe_text(raw) or "1"
    return int(text)


def _bool_value(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    return _safe_text(raw).lower() in {"1", "true", "yes", "on"}


def _selected_config_file(payload: Dict[str, Any]) -> str:
    launch_file = _safe_text(payload.get("launch_file"))
    launch_config = _safe_text(payload.get("launch_config")) or "generic"
    if launch_config == "generic":
        return _safe_text(payload.get("config_file_path"))
    return SPECIAL_LAUNCH_CONFIGS.get(launch_file, {}).get(launch_config, "")


def _normalize_stream_option(name: str, raw: Any) -> str:
    value = _safe_text(raw)
    if name in STREAM_LAUNCH_ARGS:
        value = value.lower()
        if value not in {"", "true", "false"}:
            raise ValueError(f"stream option {name} must be default, true, or false")
        return value
    if name not in STREAM_PROFILE_OPTIONS:
        raise ValueError(f"unsupported stream option: {name}")
    if not value:
        return ""
    if STREAM_PROFILE_OPTIONS[name] == "format":
        if not re.fullmatch(r"[A-Za-z0-9_]+", value):
            raise ValueError(f"{name} must be a format name such as MJPG or Y16")
        return value.upper()
    if not re.fullmatch(r"[0-9]*[1-9][0-9]*", value):
        raise ValueError(f"{name} must be a positive integer")
    return value.lstrip("0")


def _stream_launch_args(payload: Dict[str, Any]) -> List[str]:
    if (_safe_text(payload.get("launch_config")) or "generic") != "generic":
        return []
    raw_options = payload.get("stream_options")
    if not isinstance(raw_options, dict):
        return []
    result = []
    for name, raw in sorted(raw_options.items()):
        value = _normalize_stream_option(name, raw)
        if value:
            result.append(f"{name}={value}")
    return result


def _preset_stream_profiles(payload: Dict[str, Any]) -> List[str]:
    streams = PRESET_IMAGE_STREAMS.get(payload.get("launch_config"), ())
    prefixes = tuple(f"{stream}_" for stream in streams)
    options = payload.get("stream_options") or {}
    result = []
    for name, raw in options.items():
        if name in STREAM_PROFILE_OPTIONS and name.startswith(prefixes):
            value = _normalize_stream_option(name, raw)
            if value:
                result.append(f"{name}={value}")
    return result


def _special_launch_args(payload: Dict[str, Any]) -> List[str]:
    launch_config = _safe_text(payload.get("launch_config"))
    if launch_config == "generic":
        return []
    config_file = _selected_config_file(payload)
    result = [f"config_file_path={config_file}"] if config_file else []
    if launch_config == "dual_color":
        result.append("device_preset=Dual Color Streams")
    return result


def _build_runner_args(payload: Dict[str, Any], mode: str, results_dir: Path) -> List[str]:
    modules = {
        "functional": "orbbec_camera_auto_test.runners.functional",
        "performance": "orbbec_camera_auto_test.runners.performance",
        "restart": "orbbec_camera_auto_test.runners.restart",
        "stream_stall": "orbbec_camera_auto_test.runners.stream_stall",
    }
    module = modules.get(mode, "orbbec_camera_auto_test.runners.performance")
    args = ["python3", "-m", module]
    transport = mode == "performance" and payload.get("performance_scenario") == TRANSPORT_MODE
    camera_plan = _safe_text(payload.get("transport_camera_config")) if transport else ""
    ros_version = _safe_text(payload.get("ros_version")) or "2"
    args.extend(["--ros-version", ros_version])
    _append_arg(args, "--ros-setup", payload.get("ros_setup"))
    _append_arg(args, "--results-dir", str(results_dir))
    if not camera_plan:
        _append_arg(args, "--launch-file", payload.get("launch_file"))
        _append_arg(args, "--camera-name", payload.get("camera_name"))
        _append_arg(args, "--serial-number", payload.get("serial_number"))
        _append_arg(args, "--usb-port", payload.get("usb_port"))
        _append_arg(args, "--config-file-path", _selected_config_file(payload))
    _append_arg(args, "--driver-setup", payload.get("camera_setup"))

    if mode == "performance":
        _append_arg(args, "--scenario", payload.get("performance_scenario"))
        if transport:
            receiver = _safe_text(payload.get("transport_receiver")) or "standard"
            _append_arg(args, "--transport-receiver", payload.get("transport_receiver"))
            _append_arg(args, "--transport-camera-config", camera_plan)
            if receiver == "standard":
                _append_arg(args, "--transport-mode", payload.get("transport_mode"))
                _append_arg(args, "--transport-reliability", payload.get("transport_reliability"))
                _append_arg(args, "--transport-setup", payload.get("transport_setup"))
                _append_arg(
                    args, "--transport-warmup-timeout-sec", payload.get("transport_warmup_timeout_sec")
                )
            _append_arg(args, "--transport-warmup-frames", payload.get("transport_warmup_frames"))
            if not camera_plan:
                for setting in _preset_stream_profiles(payload):
                    args.extend(["--transport-preset-profile", setting])
        _append_arg(args, "--duration", payload.get("duration"))
    if mode == "restart":
        _append_arg(args, "--duration", payload.get("duration"))
        _append_arg(args, "--stable-seconds", payload.get("stable_seconds"))
        _append_arg(args, "--stream-timeout", payload.get("stream_timeout"))
        _append_arg(args, "--max-gap-seconds", payload.get("max_gap_seconds"))
        _append_arg(args, "--restart-delay", payload.get("restart_delay"))
        for topic in _parse_multiline_values(payload.get("image_topics")):
            args.extend(["--image-topic", topic])
    if mode == "stream_stall":
        _append_arg(args, "--duration", payload.get("duration"))
        _append_arg(args, "--warning-interval-sec", payload.get("warning_interval_sec"))
        _append_arg(args, "--warmup-sec", payload.get("warmup_sec"))
        _append_arg(args, "--save-csv", payload.get("save_csv"))
        _append_arg(args, "--queue-size", payload.get("queue_size"))
        for topic in _parse_multiline_values(payload.get("image_topics")):
            args.extend(["--image-topic", topic])

    if not camera_plan:
        launch_args = [
            *_stream_launch_args(payload),
            *_parse_extra_launch_args(payload.get("launch_args")),
            *_special_launch_args(payload),
        ]
        for launch_arg in launch_args:
            args.extend(["--launch-arg", launch_arg])
    return args


def _quote_command(args: List[str]) -> str:
    return " ".join(shlex.quote(item) for item in args)


def _append_runner_command(
    commands: List[str],
    displayed: List[str],
    args: List[str],
    *,
    continue_on_error: bool,
) -> None:
    command_line = _quote_command(args)
    displayed.append(command_line)
    commands.append(f"echo {shlex.quote(f'[UI] command: {command_line}')}")
    if not continue_on_error:
        commands.append(command_line)
        commands.append("echo '[UI] command done'")
        return
    commands.extend(
        [
            f"if {command_line}; then",
            "  echo '[UI] command done'",
            "else",
            "  UI_COMMAND_STATUS=$?",
            "  echo \"[UI] command failed with exit code ${UI_COMMAND_STATUS}; continuing\"",
            "  echo '[UI] command done'",
            "  if [ \"${UI_COMMAND_STATUS}\" -ge 128 ]; then exit \"${UI_COMMAND_STATUS}\"; fi",
            "  if [ \"${UI_EXIT_CODE}\" -eq 0 ]; then UI_EXIT_CODE=\"${UI_COMMAND_STATUS}\"; fi",
            "fi",
        ]
    )


def _matching_setup_variant(path: str, suffix: str) -> str:
    setup_path = Path(path)
    if setup_path.name not in {"setup.bash", "setup.zsh"}:
        return path
    candidate = setup_path.with_name(f"setup.{suffix}")
    return str(candidate) if candidate.is_file() else path


def _shell_for_setup(camera_setup: str, ros_setup: str = "") -> str:
    return "zsh" if camera_setup.endswith(".zsh") or ros_setup.endswith(".zsh") else "bash"


def _build_shell_script(payload: Dict[str, Any], run_root: Path) -> tuple[str, List[str], str]:
    mode = _safe_text(payload.get("mode")) or "functional"
    camera_setup = _safe_text(payload.get("camera_setup"))
    ros_version = _safe_text(payload.get("ros_version")) or "2"
    ros_setup = _safe_text(payload.get("ros_setup")) or _default_ros_setup_for_version(ros_version)
    shell = _shell_for_setup(camera_setup, ros_setup)
    if shell == "zsh":
        ros_setup = _matching_setup_variant(ros_setup, "zsh")
    commands = [
        "set -e",
    ]
    if ros_version == "1":
        commands.extend(
            [
                "unset ROS_DISTRO ROS_ETC_DIR AMENT_PREFIX_PATH COLCON_PREFIX_PATH",
                "export PATH=$(printf '%s' \"$PATH\" | tr ':' '\\n' | { grep -v '/opt/ros/humble' || true; } | paste -sd ':' -)",
                "export PYTHONPATH=$(printf '%s' \"${PYTHONPATH:-}\" | tr ':' '\\n' | { grep -v '/opt/ros/humble' || true; } | paste -sd ':' -)",
                "export LD_LIBRARY_PATH=$(printf '%s' \"${LD_LIBRARY_PATH:-}\" | tr ':' '\\n' | { grep -v '/opt/ros/humble' || true; } | paste -sd ':' -)",
            ]
        )
    else:
        commands.append("unset ROS_MASTER_URI ROS_ROOT ROS_PACKAGE_PATH")
    commands.append(f"source {shlex.quote(ros_setup)}")
    if camera_setup:
        commands.append(f"source {shlex.quote(camera_setup)}")
    domain_id = normalize_ros_domain_id(payload.get("ros_domain_id"))
    domain_command = _ros_domain_environment_command(ros_version, domain_id)
    if domain_command:
        commands.append(domain_command)
        domain_message = (
            f"[UI] ROS_DOMAIN_ID={domain_id}"
            if domain_id
            else "[UI] ROS_DOMAIN_ID is not set"
        )
        commands.append(f"echo {shlex.quote(domain_message)}")
    localhost_only = _bool_value(payload.get("ros_localhost_only", True))
    localhost_command = _ros_localhost_environment_command(
        ros_version, localhost_only
    )
    if localhost_command:
        commands.append(localhost_command)
        localhost_message = (
            "[UI] ROS discovery is limited to localhost"
            if localhost_only
            else "[UI] ROS localhost-only discovery is disabled"
        )
        commands.append(f"echo {shlex.quote(localhost_message)}")
    commands.append(f"export ORBBEC_ROS_VERSION={shlex.quote(ros_version)}")
    commands.append(f"export ORBBEC_ROS_SETUP={shlex.quote(ros_setup)}")
    commands.append(f"export PYTHONPATH={shlex.quote(str(CORE_PACKAGE_ROOT))}:\"${{PYTHONPATH:-}}\"")
    commands.append(f"cd {shlex.quote(str(AUTO_TEST_WS))}")

    displayed: List[str] = []
    run_count = _parse_run_count(payload.get("run_count"))
    continue_on_error = _bool_value(payload.get("continue_on_error"))
    if continue_on_error:
        commands.append("UI_EXIT_CODE=0")
    for iteration in range(1, run_count + 1):
        iteration_root = run_root / f"iteration_{iteration:02d}" if run_count > 1 else run_root
        if run_count > 1:
            commands.append(f"echo {shlex.quote(f'[UI] starting iteration {iteration}/{run_count}')}")

        if mode in ("functional", "all"):
            functional_dir = iteration_root / "functional" if mode == "all" else iteration_root
            args = _build_runner_args(payload, "functional", functional_dir)
            _append_runner_command(commands, displayed, args, continue_on_error=continue_on_error)
        if mode in ("performance", "all", TRANSPORT_MODE):
            performance_dir = iteration_root / "performance" if mode == "all" else iteration_root
            performance_payload = (
                {**payload, "performance_scenario": TRANSPORT_MODE}
                if mode == TRANSPORT_MODE else payload
            )
            args = _build_runner_args(performance_payload, "performance", performance_dir)
            _append_runner_command(commands, displayed, args, continue_on_error=continue_on_error)
        if mode == "restart":
            args = _build_runner_args(payload, "restart", iteration_root)
            _append_runner_command(commands, displayed, args, continue_on_error=continue_on_error)
        if mode == "stream_stall":
            args = _build_runner_args(payload, "stream_stall", iteration_root)
            _append_runner_command(commands, displayed, args, continue_on_error=continue_on_error)
    if continue_on_error:
        commands.append("exit \"${UI_EXIT_CODE}\"")

    return "\n".join(commands), displayed, shell


def validate_run_payload(payload: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    mode = _safe_text(payload.get("mode")) or "functional"
    if mode not in FRAMEWORK_MODES:
        errors.append(f"unsupported mode: {mode}")
    ros_version = _safe_text(payload.get("ros_version")) or "2"
    if ros_version not in {"1", "2"}:
        errors.append(f"unsupported ROS version: {ros_version}")
    try:
        normalize_ros_domain_id(payload.get("ros_domain_id"))
    except ValueError as exc:
        errors.append(str(exc))

    scenario = _safe_text(payload.get("performance_scenario"))
    if scenario and scenario not in {"default", "stress", "drop_frame", TRANSPORT_MODE}:
        errors.append(f"unsupported performance scenario: {scenario}")
    runs_transport = _runs_transport(mode, scenario)
    camera_plan = _safe_text(payload.get("transport_camera_config")) if runs_transport else ""
    launch_file = _safe_text(payload.get("launch_file"))
    launch_config = _safe_text(payload.get("launch_config")) or "generic"
    if camera_plan:
        try:
            read_transport_config(camera_plan)
        except (OSError, ValueError) as exc:
            errors.append(f"transport_camera_config: {exc}")
    else:
        if not launch_file:
            errors.append("launch_file is required")
        if launch_config != "generic" and not _selected_config_file(payload):
            errors.append(f"launch config '{launch_config}' is not supported by '{launch_file}'")
    receiver = _safe_text(payload.get("transport_receiver")) or "standard"
    if runs_transport:
        if ros_version != "2":
            errors.append("传输延迟测试需要 ROS 2")
        if receiver not in {"standard", "gpu"}:
            errors.append("transport_receiver must be standard or gpu")
        if receiver == "gpu" and not camera_plan and launch_config == "dual_color":
            errors.append("当前单机 GPU 测试不支持双彩色预设")
        transport_mode = _safe_text(payload.get("transport_mode")) or "cross_process"
        if receiver == "standard" and transport_mode not in {"cross_process", "intra_process"}:
            errors.append(f"unsupported transport mode: {transport_mode}")
        reliability = _safe_text(payload.get("transport_reliability")) or "best_effort"
        if receiver == "standard" and reliability not in {"best_effort", "reliable"}:
            errors.append("transport_reliability must be best_effort or reliable")
        transport_setup = _safe_text(payload.get("transport_setup"))
        if receiver == "standard" and transport_setup and not Path(transport_setup).expanduser().is_file():
            errors.append(f"Test setup file not found: {transport_setup}")
        warmup_frames = _safe_text(payload.get("transport_warmup_frames"))
        if warmup_frames:
            try:
                frames = int(warmup_frames)
                if not (0 <= frames <= 100000 if receiver == "gpu" else 1 <= frames < 2**63):
                    raise ValueError
            except ValueError:
                errors.append("transport_warmup_frames must be an integer within 0..100000 for GPU"
                              if receiver == "gpu" else
                              "transport_warmup_frames must be a positive integer within the ROS 2 integer range")
        warmup_timeout = _safe_text(payload.get("transport_warmup_timeout_sec"))
        if receiver == "standard" and warmup_timeout:
            try:
                seconds = float(warmup_timeout)
                if not math.isfinite(seconds) or seconds <= 0.0:
                    raise ValueError
            except ValueError:
                errors.append("transport_warmup_timeout_sec must be a positive number of seconds")
    stream_options = None if camera_plan else payload.get("stream_options")
    if stream_options is not None and not isinstance(stream_options, dict):
        errors.append("stream_options must be an object")
    elif isinstance(stream_options, dict):
        for name, value in stream_options.items():
            try:
                _normalize_stream_option(name, value)
            except ValueError as exc:
                errors.append(str(exc))
    ros_setup = Path(_safe_text(payload.get("ros_setup")) or _default_ros_setup_for_version(ros_version))
    if not ros_setup.is_file():
        errors.append(f"ROS setup file not found: {ros_setup}")

    camera_setup = _safe_text(payload.get("camera_setup"))
    if camera_setup and not Path(camera_setup).is_file():
        errors.append(f"camera ROS setup file not found: {camera_setup}")
    if (camera_setup.endswith(".zsh") or str(ros_setup).endswith(".zsh")) and shutil.which("zsh") is None:
        errors.append("zsh setup was selected, but zsh was not found in PATH")

    if not camera_plan:
        for launch_arg in _parse_extra_launch_args(payload.get("launch_args")):
            if "=" not in launch_arg:
                errors.append(f"launch arg must be KEY=VALUE: {launch_arg}")
    if mode in {"restart", "stream_stall"} and not _safe_text(payload.get("duration")):
        errors.append("duration is required for this mode")

    run_count = _safe_text(payload.get("run_count")) or "1"
    try:
        if int(run_count) <= 0:
            errors.append("run_count must be > 0")
    except ValueError:
        errors.append(f"run_count must be an integer: {run_count}")

    for key in ("duration", "stable_seconds", "stream_timeout", "max_gap_seconds", "warmup_sec"):
        value = _safe_text(payload.get(key))
        if not value:
            continue
        try:
            seconds = _duration_like_value(value)
            if key == "duration" and runs_transport and (not math.isfinite(seconds) or seconds <= 0):
                errors.append("duration must be > 0")
            elif key == "duration" and runs_transport and receiver == "gpu" and (
                not seconds.is_integer() or not 1 <= seconds <= 3600
            ):
                errors.append("GPU sampling duration must be an integer from 1 to 3600 seconds")
            elif seconds < 0.0:
                errors.append(f"{key} must be >= 0")
        except ValueError:
            errors.append(f"{key} must be numeric or use s/m/h suffix: {value}")
    restart_delay = _safe_text(payload.get("restart_delay"))
    if restart_delay:
        try:
            if float(restart_delay) < 0.0:
                errors.append("restart_delay must be >= 0")
        except ValueError:
            errors.append(f"restart_delay must be numeric: {restart_delay}")
    for key in ("warning_interval_sec", "queue_size"):
        value = _safe_text(payload.get(key))
        if not value:
            continue
        try:
            if float(value) <= 0.0:
                errors.append(f"{key} must be > 0")
        except ValueError:
            errors.append(f"{key} must be numeric: {value}")
    save_csv = _safe_text(payload.get("save_csv"))
    if save_csv and save_csv.lower() not in {"true", "false", "1", "0", "yes", "no", "on", "off"}:
        errors.append(f"save_csv must be true or false: {save_csv}")
    return errors


@dataclass
class TestJob:
    run_id: str
    mode: str
    run_root: Path
    command_lines: List[str]
    shell: str
    transport_mode: str = ""
    transport_receiver: str = ""
    transport_reliability: str = ""
    transport_duration_seconds: Optional[float] = None
    runner_type: str = "framework"
    test_id: str = ""
    stop_policy: str = "immediate"
    standalone_rounds_supported: bool = False
    standalone_round_total: Optional[int] = None
    process: Optional[subprocess.Popen[str]] = None
    status: str = "starting"
    exit_code: Optional[int] = None
    started_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    ended_at: Optional[str] = None
    logs: Deque[str] = field(
        default_factory=lambda: deque(maxlen=MAX_BUFFERED_LOG_LINES)
    )
    log_line_count: int = field(default=0, init=False)
    lock: threading.Lock = field(default_factory=threading.Lock)
    stop_requested: bool = False
    stop_signal_sent: bool = False
    done_event: threading.Event = field(default_factory=threading.Event)
    standalone_event_byte_offset: int = field(default=0, init=False)
    standalone_event_remainder: bytes = field(default=b"", init=False)
    standalone_event_discarding: bool = field(default=False, init=False)
    standalone_event_identity: Optional[tuple[int, int]] = field(default=None, init=False)
    standalone_successes: int = field(default=0, init=False)
    standalone_failures: int = field(default=0, init=False)

    def add_command_line(self, command_line: str) -> None:
        with self.lock:
            self.command_lines = [command_line]

    def clear_command_line(self) -> None:
        with self.lock:
            self.command_lines = []

    def _update_standalone_event_counts(self) -> Dict[str, int]:
        if self.runner_type != "standalone":
            return {"successes": 0, "failures": 0}
        path = self.run_root / "events.jsonl"
        try:
            with self.lock:
                with path.open("rb") as stream:
                    stat = os.fstat(stream.fileno())
                    size = stat.st_size
                    identity = (stat.st_dev, stat.st_ino)
                    if (
                        identity != self.standalone_event_identity
                        or size < self.standalone_event_byte_offset
                    ):
                        self.standalone_event_byte_offset = 0
                        self.standalone_event_remainder = b""
                        self.standalone_event_discarding = False
                        self.standalone_successes = 0
                        self.standalone_failures = 0
                    self.standalone_event_identity = identity
                    stream.seek(self.standalone_event_byte_offset)
                    while self.standalone_event_byte_offset < size:
                        chunk = stream.read(min(
                            READ_CHUNK, size - self.standalone_event_byte_offset
                        ))
                        if not chunk:
                            break
                        self.standalone_event_byte_offset += len(chunk)
                        lines = (self.standalone_event_remainder + chunk).split(b"\n")
                        self.standalone_event_remainder = lines.pop()
                        for raw_line in lines:
                            if self.standalone_event_discarding:
                                self.standalone_event_discarding = False
                                continue
                            if len(raw_line) > PREVIEW_BYTES:
                                continue
                            try:
                                event = json.loads(raw_line)
                            except (ValueError, UnicodeError):
                                continue
                            if not isinstance(event, dict):
                                continue
                            if (
                                event.get("event") == "progress"
                                and event.get("phase") == "completed-cycle"
                            ):
                                self.standalone_successes += 1
                            elif event.get("event") == "failure" or (
                                event.get("event") == "progress"
                                and event.get("phase") in {"failed-cycle", "failed"}
                            ):
                                self.standalone_failures += 1
                        if (
                            self.standalone_event_discarding
                            or len(self.standalone_event_remainder) > PREVIEW_BYTES
                        ):
                            self.standalone_event_remainder = b""
                            self.standalone_event_discarding = True
                return {
                    "successes": self.standalone_successes,
                    "failures": self.standalone_failures,
                }
        except OSError:
            with self.lock:
                return {
                    "successes": self.standalone_successes,
                    "failures": self.standalone_failures,
                }

    def add_log(self, line: str) -> None:
        text = line.rstrip("\n")
        log_path = self.run_root / "ui_stdout.log"
        ensure_dir(log_path.parent)
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(text + "\n")

        compact = self.runner_type == "standalone" and self.standalone_rounds_supported
        if compact:
            # Only visible lines advance the cursor used by the live log poller.
            if text.startswith((
                "[UI] run id: ", "[UI] results dir: ", "[UI] shell: ", "[UI] command: ",
            )):
                return
            text = re.sub(r"^\[\d{4}-\d{2}-\d{2} (\d\d:\d\d:\d\d)\]", r"[\1]", text)
        with self.lock:
            if compact and text.startswith("[UI] finished with status=") and self.logs:
                # Retain unexpected exits and UI errors, even if the script printed a summary.
                tag = {
                    ("passed", 0): "PASS", ("failed", 1): "FAIL", ("interrupted", 130): "INTERRUPTED",
                }.get((self.status, self.exit_code))
                if tag and f"[{tag}] Test finished |" in self.logs[-1]:
                    return
            self.logs.append(text)
            self.log_line_count += 1

    def snapshot(self, log_offset: int = 0) -> Dict[str, Any]:
        standalone_event_counts = self._update_standalone_event_counts()
        with self.lock:
            logs = list(self.logs)
            command_lines = list(self.command_lines)
            log_end_offset = self.log_line_count
        log_start_offset = log_end_offset - len(logs)
        if log_start_offset <= log_offset <= log_end_offset:
            log_index = log_offset - log_start_offset
        else:
            # The client fell behind the rolling buffer or supplied a stale
            # cursor from another run. Return all retained logs so it catches up.
            log_index = 0
        pending_logs = logs[log_index:]
        standalone_events = (
            last_events(self.run_root / "events.jsonl", limit=1000)
            if self.runner_type == "standalone"
            else []
        )
        standalone_result = (
            result_preview_or_default(self.run_root / "result.json", {})
            if self.runner_type == "standalone"
            else {}
        )
        elapsed_seconds = _wall_elapsed_seconds(self.started_at, self.ended_at)
        performance = (
            {"elapsed_seconds": elapsed_seconds}
            if self.runner_type == "standalone"
            else build_performance_metrics(
                self.run_root,
                started_at=self.started_at,
                ended_at=self.ended_at,
                transport_run=bool(self.transport_receiver or self.transport_mode),
            )
        )
        if self.transport_receiver or self.transport_mode:
            performance.update(
                transport=True,
                transport_receiver=self.transport_receiver,
                transport_mode=self.transport_mode,
                transport_reliability=self.transport_reliability,
                transport_duration_seconds=self.transport_duration_seconds,
            )
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "status": self.status,
            "exit_code": self.exit_code,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "results_dir": str(self.run_root),
            "command_lines": command_lines,
            "shell": self.shell,
            "runner_type": self.runner_type,
            "test_id": self.test_id,
            "stop_policy": self.stop_policy,
            "performance": performance,
            "restart": (
                {"available": False}
                if self.runner_type == "standalone"
                else build_restart_metrics(self.run_root)
            ),
            "standalone": {
                "available": self.runner_type == "standalone",
                "test_id": self.test_id,
                "elapsed_seconds": elapsed_seconds,
                "progress": _build_standalone_progress(
                    standalone_events,
                    supported=self.standalone_rounds_supported,
                    requested_total=self.standalone_round_total,
                    result=standalone_result,
                    event_counts=standalone_event_counts,
                ),
                "events": standalone_events[-25:],
                "result": standalone_result,
            },
            "log_offset": log_end_offset,
            "logs": pending_logs,
        }


class RunManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._current: Optional[TestJob] = None

    def current_snapshot(self, log_offset: int = 0) -> Dict[str, Any]:
        with self._lock:
            job = self._current
        if job is None:
            return {"status": "idle", "logs": [], "log_offset": 0}
        return job.snapshot(log_offset=log_offset)

    def has_active_job(self) -> bool:
        with self._lock:
            return self._current is not None and not self._current.done_event.is_set()

    def current_run_info(self) -> Dict[str, Any]:
        """Return history metadata without reading logs or computing metrics."""
        with self._lock:
            job = self._current
            if job is None:
                return {}
            return {
                "run_id": job.run_id,
                "mode": job.mode,
                "runner_type": job.runner_type,
                "test_id": job.test_id,
                "status": job.status,
                "started_at": job.started_at,
                "ended_at": job.ended_at,
            }

    def is_active_run(self, run_id: str) -> bool:
        with self._lock:
            job = self._current
        return (
            job is not None
            and job.run_id == run_id
            and job.status in {"starting", "running", "stopping"}
        )

    def start(self, payload: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
        with self._lock:
            if self._current is not None and self._current.status in {"starting", "running", "stopping"}:
                return 409, {"error": "a test is already running"}

        errors = validate_run_payload(payload)
        if errors:
            return 400, {"errors": errors}

        gpu = payload.get("transport_receiver") == "gpu"
        camera_plan = _safe_text(payload.get("transport_camera_config")) if _runs_transport(
            _safe_text(payload.get("mode")), _safe_text(payload.get("performance_scenario"))
        ) else ""
        config = save_config(
            {
                "ros_version": payload.get("ros_version") or "2",
                "ros_domain_id": normalize_ros_domain_id(payload.get("ros_domain_id")),
                "ros_localhost_only": _bool_value(
                    payload.get("ros_localhost_only", True)
                ),
                "ros_setup": payload.get("ros_setup")
                or _default_ros_setup_for_version(payload.get("ros_version") or "2"),
                "camera_setup": payload.get("camera_setup")
                or _default_camera_setup_for_version(payload.get("ros_version") or "2"),
                "mode": payload.get("mode") or "functional",
                "performance_scenario": payload.get("performance_scenario") or "",
                "transport_receiver": _safe_text(payload.get("transport_receiver")) or "standard",
                **({"transport_camera_config": camera_plan} if camera_plan else {}),
                **({} if gpu else {
                    "transport_mode": payload.get("transport_mode") or "cross_process",
                    "transport_reliability": _safe_text(payload.get("transport_reliability")) or "best_effort",
                    "transport_warmup_timeout_sec": _safe_text(payload.get("transport_warmup_timeout_sec")),
                }),
                "transport_setup": payload.get("transport_setup") or "",
                "transport_warmup_frames": _safe_text(payload.get("transport_warmup_frames")),
                "launch_file": payload.get("launch_file") or "",
                "launch_config": payload.get("launch_config") or "generic",
                "stream_options": payload.get("stream_options") or {},
                "run_count": payload.get("run_count") or "1",
                "continue_on_error": _bool_value(payload.get("continue_on_error")),
                "duration": payload.get("duration") or "",
                "stable_seconds": payload.get("stable_seconds") or "10",
                "stream_timeout": payload.get("stream_timeout") or "60",
                "max_gap_seconds": payload.get("max_gap_seconds") or "1.5",
                "restart_delay": payload.get("restart_delay") or "2",
                "image_topics": payload.get("image_topics") or "",
                "warning_interval_sec": payload.get("warning_interval_sec") or "1.0",
                "warmup_sec": payload.get("warmup_sec") or "2.0",
                "save_csv": payload.get("save_csv") or "true",
                "queue_size": payload.get("queue_size") or "10",
                "camera_name": payload.get("camera_name") or "",
                "serial_number": payload.get("serial_number") or "",
                "usb_port": payload.get("usb_port") or "",
                "config_file_path": payload.get("config_file_path") or "",
                "launch_args": payload.get("launch_args") or "",
            }
        )
        payload = {**payload, **config, "transport_camera_config": camera_plan}
        mode = _safe_text(payload.get("mode")) or "functional"
        runs_transport = _runs_transport(mode, payload["performance_scenario"])
        run_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{mode}"
        run_root = ensure_dir(UI_RESULTS_ROOT / run_id)
        script, command_lines, shell = _build_shell_script(payload, run_root)
        write_json(
            run_root / "ui_request.json",
            {
                "run_id": run_id,
                "mode": mode,
                "request": payload,
                "command_lines": command_lines,
                "auto_test_ws": str(AUTO_TEST_WS),
            },
        )

        job = TestJob(
            run_id=run_id,
            mode=mode,
            run_root=run_root,
            command_lines=[],
            shell=shell,
            transport_mode=payload["transport_mode"] if runs_transport else "",
            transport_receiver=payload["transport_receiver"] if runs_transport else "",
            transport_reliability=payload["transport_reliability"] if runs_transport else "",
            transport_duration_seconds=(
                _duration_like_value(payload["duration"] or "60") if runs_transport else None
            ),
        )
        with self._lock:
            self._current = job

        thread = threading.Thread(target=self._run_job, args=(job, script), daemon=True)
        thread.start()
        return 200, job.snapshot()

    def start_standalone(self, payload: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
        with self._lock:
            if self._current is not None and self._current.status in {
                "starting",
                "running",
                "stopping",
            }:
                return 409, {"error": "a test is already running"}

        test_id = _safe_text(payload.get("test_id"))
        manifest = manifest_catalog(STANDALONE_ROOT).get(test_id)
        if manifest is None:
            return 400, {"errors": [f"unsupported standalone test: {test_id}"]}
        if manifest["risk"] == "high" and payload.get("confirmed_test_id") != test_id:
            return 400, {"errors": ["high-risk confirmation is required"]}

        values, errors = validate_standalone_request(manifest, payload.get("values"))
        raw_values = payload.get("values")
        raw_values = raw_values if isinstance(raw_values, dict) else {}
        values["ros_setup"] = _saved_or_detected_ros_setup(
            raw_values.get("ros_setup"), str(values.get("ros_version") or "2")
        )
        if not values["ros_setup"]:
            errors.append("未识别到唯一 ROS 环境，请填写 ROS 环境脚本路径")
        try:
            ros_domain_id = normalize_ros_domain_id(payload.get("ros_domain_id"))
        except ValueError as exc:
            errors.append(str(exc))
        if errors:
            return 400, {"errors": errors}

        config = load_config()
        standalone_configs = dict(config.get("standalone_configs") or {})
        standalone_configs[test_id] = values
        localhost_only = _bool_value(payload.get("ros_localhost_only", True))
        save_config(
            {
                "ros_domain_id": ros_domain_id,
                "ros_localhost_only": localhost_only,
                "standalone_configs": standalone_configs,
            }
        )

        base_run_id = _standalone_base_run_id(test_id, manifest["version"])
        run_id, run_root = create_unique_run_dir(base_run_id)
        args, values = build_standalone_command(manifest, values, run_root)
        command_line = _quote_command(args)
        domain_command = _ros_domain_environment_command(
            values.get("ros_version"), ros_domain_id
        )
        localhost_command = _ros_localhost_environment_command(
            values.get("ros_version"),
            localhost_only,
            ros_distro_available=False,
        )
        displayed_environment = []
        if domain_command and ros_domain_id:
            displayed_environment.append(
                f"export ROS_DOMAIN_ID={shlex.quote(ros_domain_id)}"
            )
        if localhost_command and localhost_only:
            displayed_environment.append("; ".join(localhost_command.splitlines()))
        displayed_command = "; ".join([*displayed_environment, command_line])
        script_lines = [
            "set -e",
            f"cd {shlex.quote(str(AUTO_TEST_WS.parent))}",
            f"echo {shlex.quote(f'[UI] command: {displayed_command}')}",
        ]
        if domain_command:
            script_lines.append(domain_command)
        if localhost_command:
            script_lines.append(localhost_command)
        script_lines.append(f"exec {command_line}")
        script = "\n".join(script_lines)
        write_json(
            run_root / "ui_request.json",
            {
                "run_id": run_id,
                "mode": f"standalone:{test_id}",
                "runner_type": "standalone",
                "test_id": test_id,
                "request": {
                    **values,
                    "ros_domain_id": ros_domain_id,
                    "ros_localhost_only": localhost_only,
                },
                "command_lines": [displayed_command],
                "manifest_path": manifest["manifest_path"],
                "auto_test_ws": str(AUTO_TEST_WS),
            },
        )

        job = TestJob(
            run_id=run_id,
            mode=f"standalone:{test_id}",
            run_root=run_root,
            command_lines=[],
            shell="bash",
            runner_type="standalone",
            test_id=test_id,
            stop_policy=manifest["stop_policy"],
            standalone_rounds_supported=any(
                field.get("name") == "run_count" for field in manifest["fields"]
            ),
            standalone_round_total=_positive_int(values.get("run_count")),
        )
        with self._lock:
            self._current = job
        thread = threading.Thread(target=self._run_job, args=(job, script), daemon=True)
        thread.start()
        return 200, job.snapshot()

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            job = self._current
        if job is None or job.status not in {"starting", "running", "stopping"}:
            return {"status": "idle"}

        first_request = not job.stop_requested
        job.stop_requested = True
        job.status = "stopping"
        if first_request:
            if job.stop_policy == "safe-point":
                job.add_log("[UI] requesting safe-point stop with SIGINT")
            else:
                job.add_log("[UI] stopping test with SIGINT")
        self._send_requested_stop(job)
        return job.snapshot()

    @staticmethod
    def _signal_process(job: TestJob, sig: signal.Signals, *, process_group: bool) -> None:
        process = job.process
        if process is None or process.poll() is not None:
            return
        try:
            if process_group:
                os.killpg(os.getpgid(process.pid), sig)
            else:
                process.send_signal(sig)
        except OSError:
            pass

    def _send_requested_stop(self, job: TestJob) -> None:
        with job.lock:
            if job.process is None or job.stop_signal_sent:
                return
            job.stop_signal_sent = True
        self._signal_process(
            job,
            signal.SIGINT,
            process_group=job.stop_policy != "safe-point",
        )

    def shutdown(self, timeout: float = 10.0, *, force: bool = False) -> bool:
        """Stop the active job and wait until its status/results are finalized."""
        with self._lock:
            job = self._current
        if job is None or job.status not in {"starting", "running", "stopping"}:
            return True

        self.stop()
        if force:
            job.add_log("[UI] forcing shutdown with SIGTERM")
            self._signal_process(job, signal.SIGTERM, process_group=True)
        elif job.stop_policy == "safe-point":
            job.add_log("[UI] waiting for the current operation to reach a safe point")
            job.done_event.wait()
            return True

        if job.done_event.wait(timeout=max(0.0, timeout)):
            return True

        job.add_log("[UI] test did not stop in time; sending SIGTERM")
        self._signal_process(job, signal.SIGTERM, process_group=True)
        if job.done_event.wait(timeout=5.0):
            return True

        job.add_log("[UI] test did not terminate; sending SIGKILL")
        self._signal_process(job, signal.SIGKILL, process_group=True)
        return job.done_event.wait(timeout=5.0)

    def _run_job(self, job: TestJob, script: str) -> None:
        if not job.stop_requested:
            job.status = "running"
        job.add_log(f"[UI] run id: {job.run_id}")
        job.add_log(f"[UI] results dir: {job.run_root}")
        job.add_log(f"[UI] shell: {job.shell}")

        try:
            process = subprocess.Popen(
                [job.shell, "-lc", script],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                start_new_session=True,
            )
            with job.lock:
                job.process = process
            if job.stop_requested:
                self._send_requested_stop(job)
            assert process.stdout is not None
            for line in process.stdout:
                text = line.rstrip("\n")
                if text.startswith("[UI] command: "):
                    job.add_command_line(text.removeprefix("[UI] command: ").strip())
                elif text == "[UI] command done":
                    job.clear_command_line()
                job.add_log(line)
            job.exit_code = process.wait()
            if job.runner_type == "standalone":
                result, contract_errors = validate_result_contract(
                    job.run_root / "result.json",
                    job.test_id,
                )
                if contract_errors:
                    job.status = "failed"
                    for error in contract_errors:
                        job.add_log(f"[UI] result contract error: {error}")
                elif job.status == "stopping" or job.exit_code == 130:
                    job.status = "interrupted"
                elif job.exit_code != 0:
                    job.status = "failed"
                else:
                    job.status = str(result["status"])
            elif job.status == "stopping" or job.exit_code == 130:
                job.status = "interrupted"
            elif job.exit_code == 0:
                job.status = "passed"
            elif job.exit_code == 2:
                job.status = "warning"
            else:
                job.status = "failed"
        except Exception as exc:  # noqa: BLE001
            job.status = "failed"
            job.exit_code = 1
            job.add_log(f"[UI] failed to run test: {exc}")
        finally:
            job.ended_at = datetime.now().isoformat(timespec="seconds")
            try:
                write_json(
                    job.run_root / "ui_status.json",
                    {
                        "run_id": job.run_id,
                        "mode": job.mode,
                        "status": job.status,
                        "exit_code": job.exit_code,
                        "started_at": job.started_at,
                        "ended_at": job.ended_at,
                        "results_dir": str(job.run_root),
                        "command_lines": job.command_lines,
                        "shell": job.shell,
                        "runner_type": job.runner_type,
                        "test_id": job.test_id,
                        "stop_policy": job.stop_policy,
                    },
                )
                job.add_log(
                    f"[UI] finished with status={job.status}, exit_code={job.exit_code}"
                )
            finally:
                job.done_event.set()
