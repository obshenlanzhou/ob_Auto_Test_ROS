from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import secrets
import signal
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import uuid
from collections import deque
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path
from typing import Any, Dict
from urllib.parse import parse_qs, unquote, urlparse

import yaml

from orbbec_camera_auto_test.core.session import capture_runtime_env
from orbbec_camera_auto_test.core.gpu_benchmark import (
    GPU_BACKENDS, camera_launch_options, driver_gpu_backend, gpu_launch_problem,
)
from orbbec_camera_auto_test.core.transport_build import ensure_transport_setup
from orbbec_camera_auto_test.core.transport_config import prepare_transport_config, read_transport_config
from orbbec_camera_auto_test.runners.transport import _package_share
from orbbec_camera_auto_test.profile.merger import load_merged_profile_data
from .agent import (
    ANALYZE_PATH, ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, MAX_MESSAGE_CHARS, PET_SPRITE_PATH,
    agent_config_dir, collect_answer, read_history, stream_analysis, stream_conversation,
)
from .agent_conversations import agent_data_dir
from .customer_access import customer_portal_url
from .agent_http import (
    agent_conversation_id as _agent_conversation_id, conversation_response,
    conversation_store as _conversation_store, send_agent_stream,
)
from .agent_portal_relay import PORTAL_API_PREFIX, configured_portal, serve_portal_request
from .wall_e_config import model_configured, owner_permission_mode
from .wall_e_gateway import INSTALL_HINT, runtime_available
from .device_info import DeviceQueryError, query_camera_devices
from .feedback import (
    CAPTURE_PATH, INBOX_PATH, ISSUE_DETAILS_VERSION, REMOTE_ISSUE_PATH, SSH_INFO_PATH, SUBMISSION_PATHS, TASK_SUMMARY_PATH,
    FeedbackError, default_database, feedback_inbox_page, feedback_workflow, forward_submission,
    get_feedback_diagnostics, get_feedback_record, read_feedback_json, read_field, read_json_object, read_remote_submission,
    read_submission, remote_feedback_available,
)
from .feedback_diagnostics import capture_diagnostics, feedback_task_summary, local_ssh_info, remote_log_source
from .issue_http import ISSUES_PATH, TRACKING_HEADER, serve_issue_request, tracking_key
from .file_preview import (
    PREVIEW_BYTES,
    read_event_tail,
    read_text_head,
    read_text_tail,
    result_preview_or_default,
)
from .repository_update import RepositoryUpdate, UpdateError
from .transport_comparison import compare_transport_runs
from .run_manager import (
    AUTO_TEST_WS,
    CONFIG_PATH,
    CORE_PACKAGE_ROOT,
    STANDALONE_ROOT,
    TRANSPORT_MODE,
    UI_RESULTS_ROOT,
    RunManager,
    ensure_dir,
    load_config,
    read_json,
    save_config,
    setup_defaults,
    _saved_or_detected_ros_setup,
)
from .standalone import (
    default_values,
    launch_file_matches,
    load_manifests,
    packageable_test_ids,
    public_manifest,
)
from .wall_e_control_client import ClientControl, detect_ssh_address
from .wall_e_control_protocol import CLIENT_CONTROL_PATH


MANAGER = RunManager()
PACKAGE_PROGRESS: Dict[str, Dict[str, Any]] = {}
PACKAGE_LOCK = threading.Lock()
OPERATION_LOCK = threading.Lock()
RESTART_REQUESTED = threading.Event()
UI_INSTANCE = uuid.uuid4().hex
REPOSITORY_UPDATE = RepositoryUpdate(AUTO_TEST_WS.parent)
UI_PACKAGE_DIR = Path(__file__).resolve().parent
RUNTIME_CONFIG: Dict[str, Any] = load_config()
AGENT_OWNER_COOKIE = "orbbec_wall_e_owner"
CLIENT_CONTROL = ClientControl()


def _read_asset(relative_path: str) -> bytes:
    asset_path = (UI_PACKAGE_DIR / relative_path).resolve()
    if UI_PACKAGE_DIR not in [asset_path, *asset_path.parents]:
        raise FileNotFoundError(relative_path)
    return asset_path.read_bytes()


def _load_yaml(path: Path) -> Dict[str, Any]:
    try:
        return load_merged_profile_data(path)
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def list_profiles() -> Dict[str, Any]:
    profiles_dir = CORE_PACKAGE_ROOT / "profiles"
    profiles_by_type: Dict[str, Any] = {"functional": [], "performance": []}
    all_profiles = []

    def append_profile(path: Path, profile_type: str) -> None:
        data = _load_yaml(path)
        camera_name = ""
        try:
            relative_parts = path.relative_to(profiles_dir).parts
            if len(relative_parts) >= 4 and relative_parts[0] == "cameras":
                camera_name = relative_parts[1]
        except ValueError:
            pass
        profile_name = data.get("profile_name") or path.stem
        profile_id = f"{camera_name}/{profile_name}" if camera_name else profile_name
        item = {
            "id": profile_id,
            "name": profile_name,
            "type": profile_type,
            "camera": camera_name,
            "path": str(path),
            "launch_file": data.get("launch_file", ""),
            "default_launch_args": data.get("default_launch_args", {}),
            "launch_scenarios": [
                {
                    "name": entry.get("name", ""),
                    "launch_args": entry.get("launch_args", {}),
                }
                for entry in data.get("launch_scenarios", [])
            ],
            "performance_scenarios": [
                {
                    "name": entry.get("name", ""),
                    "description": entry.get("description", ""),
                    "duration": entry.get("duration", ""),
                    "launch_args": entry.get("launch_args", {}),
                }
                for entry in data.get("performance_scenarios", [])
            ],
            "error": data.get("error"),
        }
        profiles_by_type.setdefault(profile_type, []).append(item)
        all_profiles.append(item)

    for profile_type in ("functional", "performance"):
        profile_paths = [
            *sorted((profiles_dir / profile_type).glob("*.yaml")),
            *sorted((profiles_dir / "cameras").glob(f"*/{profile_type}/*.yaml")),
        ]
        for path in profile_paths:
            append_profile(path, profile_type)

    for path in sorted(profiles_dir.glob("*.yaml")):
        append_profile(path, "legacy")

    return {
        "profiles": all_profiles,
        "profiles_by_type": profiles_by_type,
        "profiles_dir": str(profiles_dir),
    }


def list_standalone_tests() -> Dict[str, Any]:
    config = load_config()
    saved = config.get("standalone_configs") or {}
    version_defaults = setup_defaults()
    tests = []
    for manifest in load_manifests(STANDALONE_ROOT):
        public = public_manifest(manifest)
        saved_values = saved.get(manifest["id"]) or {}
        launch_field = next((field for field in manifest["fields"] if field["name"] == "launch_file"), None)
        if launch_field and not launch_file_matches(launch_field, saved_values.get("launch_file")):
            saved_values = {key: value for key, value in saved_values.items() if key != "launch_file"}
        values = {
            **default_values(manifest, saved_values),
            **saved_values,
        }
        ros_version = str(values.get("ros_version") or "2")
        selected_defaults = version_defaults.get(ros_version, version_defaults["2"])
        saved_ros_setup = str(saved_values.get("ros_setup") or "").strip()
        known_ros_setups = {
            item["ros_setup"] for item in version_defaults.values()
        }
        if not saved_ros_setup or saved_ros_setup in known_ros_setups:
            values["ros_setup"] = selected_defaults["ros_setup"]
        else:
            values["ros_setup"] = _saved_or_detected_ros_setup(saved_ros_setup, ros_version)
        if not str(saved_values.get("driver_setup") or "").strip():
            values["driver_setup"] = selected_defaults["driver_setup"]
        launch_file = str(values.get("launch_file") or "").strip()
        if ros_version == "1" and launch_file.endswith(".launch.py"):
            values["launch_file"] = launch_file[:-3]
        elif ros_version == "2" and launch_file.endswith(".launch"):
            values["launch_file"] = f"{launch_file}.py"
        public["values"] = values
        tests.append(public)
    return {
        "tests": tests,
        "standalone_root": str(STANDALONE_ROOT),
        "setup_defaults": version_defaults,
    }


def _find_result_json(run_dir: Path) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for candidate in sorted(run_dir.rglob("result.json")):
        if not candidate.is_file() or _is_nested_result(run_dir, candidate):
            continue
        key = _report_key(run_dir, candidate, "result")
        result[key] = result_preview_or_default(candidate, {})
    return result


def _is_nested_result(run_dir: Path, candidate: Path) -> bool:
    try:
        return "scenarios" in candidate.parent.relative_to(run_dir).parts
    except ValueError:
        return False


def _report_key(run_dir: Path, candidate: Path, root_name: str) -> str:
    if candidate.parent == run_dir:
        return root_name
    try:
        return "/".join(candidate.parent.relative_to(run_dir).parts)
    except ValueError:
        return candidate.parent.name


def _read_summary_files(run_dir: Path) -> Dict[str, str]:
    summaries: Dict[str, str] = {}
    remaining = 4 * PREVIEW_BYTES
    for candidate in sorted(run_dir.rglob("summary.md")):
        if remaining <= 0:
            break
        if candidate.is_file():
            key = _report_key(run_dir, candidate, "summary")
            text = read_text_head(candidate, min(PREVIEW_BYTES, remaining))
            text = text.encode("utf-8")[:remaining].decode("utf-8", errors="ignore")
            summaries[key] = text
            remaining -= len(text.encode("utf-8"))
    return summaries


def _aggregate_status(run_dir: Path, ui_status: Dict[str, Any]) -> str:
    if ui_status.get("status"):
        return str(ui_status["status"])
    results = _find_result_json(run_dir)
    statuses = [
        str(item.get("status", "unknown")) for item in results.values() if isinstance(item, dict)
    ]
    if not statuses:
        return "unknown"
    if any(status == "failed" for status in statuses):
        return "failed"
    if any(status == "warning" for status in statuses):
        return "warning"
    if any(status == "interrupted" for status in statuses):
        return "interrupted"
    if all(status == "passed" for status in statuses):
        return "passed"
    return statuses[0]


def list_runs(limit: int | None = None) -> Dict[str, Any]:
    ensure_dir(UI_RESULTS_ROOT)
    packageable_ids = packageable_test_ids(STANDALONE_ROOT)
    current_run = MANAGER.current_run_info()
    runs = []
    for run_dir in sorted(UI_RESULTS_ROOT.iterdir(), reverse=True):
        if not run_dir.is_dir():
            continue
        ui_status = read_json(run_dir / "ui_status.json", {})
        if run_dir.name == current_run.get("run_id"):
            ui_status = {**ui_status, **current_run}
        request = read_json(run_dir / "ui_request.json", {})
        runner_type = ui_status.get("runner_type") or request.get(
            "runner_type", "framework"
        )
        test_id = ui_status.get("test_id") or request.get("test_id", "")
        runs.append(
            {
                "run_id": run_dir.name,
                "mode": ui_status.get("mode") or request.get("mode", ""),
                "runner_type": runner_type,
                "test_id": test_id,
                "package_supported": (
                    runner_type == "standalone" and test_id in packageable_ids
                ),
                "status": _aggregate_status(run_dir, ui_status),
                "package_progress": get_package_progress(run_dir.name),
                "started_at": ui_status.get("started_at", ""),
                "ended_at": ui_status.get("ended_at", ""),
                "results_dir": str(run_dir),
            }
        )
        if limit is not None and len(runs) >= limit:
            break
    return {"runs": runs, "results_root": str(UI_RESULTS_ROOT)}


def get_run(run_id: str) -> Dict[str, Any]:
    run_dir = (UI_RESULTS_ROOT / run_id).resolve()
    if UI_RESULTS_ROOT.resolve() not in [run_dir, *run_dir.parents] or not run_dir.is_dir():
        raise FileNotFoundError(run_id)
    return {
        "run_id": run_id,
        "ui_status": read_json(run_dir / "ui_status.json", {}),
        "ui_request": read_json(run_dir / "ui_request.json", {}),
        "results": _find_result_json(run_dir),
        "summaries": _read_summary_files(run_dir),
        "logs": _read_log_previews(run_dir),
        "events": list(deque(
            (
                event
                for path in sorted(run_dir.rglob("events.jsonl"))
                for event in _read_json_lines(path)
            ),
            maxlen=1000,
        )),
    }


def _read_log_previews(run_dir: Path) -> Dict[str, str]:
    logs: Dict[str, str] = {}
    remaining = 4 * PREVIEW_BYTES
    for path in sorted(run_dir.rglob("*.log")):
        if remaining <= 0 or len(logs) >= 50:
            break
        try:
            text = read_text_tail(path, min(PREVIEW_BYTES, remaining))[-20000:]
        except OSError:
            continue
        text = text.encode("utf-8")[:remaining].decode("utf-8", errors="ignore")
        key = path.name if path.name not in logs else str(path.relative_to(run_dir))
        logs[key] = text
        remaining -= len(text.encode("utf-8"))
    return logs


def _read_json_lines(path: Path) -> list[Dict[str, Any]]:
    return read_event_tail(path)


def delete_run(run_id: str) -> tuple[Dict[str, Any], HTTPStatus]:
    run_dir = (UI_RESULTS_ROOT / run_id).resolve()
    root = UI_RESULTS_ROOT.resolve()
    if run_dir == root or root not in [run_dir, *run_dir.parents] or not run_dir.is_dir():
        raise FileNotFoundError(run_id)
    if MANAGER.is_active_run(run_id):
        return {"error": "cannot delete a running test"}, HTTPStatus.CONFLICT
    shutil.rmtree(run_dir)
    return {"deleted": run_id, "results_dir": str(run_dir)}, HTTPStatus.OK


def _open_directory(path: Path) -> bool:
    opener = shutil.which("xdg-open")
    if not opener:
        return False
    subprocess.Popen(
        [opener, str(path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return True


def open_run_directory(run_id: str) -> tuple[Dict[str, Any], HTTPStatus]:
    run_dir = (UI_RESULTS_ROOT / run_id).resolve()
    root = UI_RESULTS_ROOT.resolve()
    if run_dir == root or root not in [run_dir, *run_dir.parents] or not run_dir.is_dir():
        raise FileNotFoundError(run_id)

    try:
        opened = _open_directory(run_dir)
    except OSError as exc:
        return {"error": f"directory could not be opened: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR
    if not opened:
        return {"error": "xdg-open is unavailable"}, HTTPStatus.SERVICE_UNAVAILABLE
    return {"directory": str(run_dir), "opened": True}, HTTPStatus.OK


def get_package_progress(run_id: str) -> Dict[str, Any]:
    with PACKAGE_LOCK:
        return dict(PACKAGE_PROGRESS.get(run_id, {"status": "idle"}))


def package_run_results(run_id: str) -> tuple[Dict[str, Any], HTTPStatus]:
    with OPERATION_LOCK, PACKAGE_LOCK:
        if RESTART_REQUESTED.is_set():
            return {"error": "Web UI 正在重启。"}, HTTPStatus.CONFLICT
        if PACKAGE_PROGRESS.get(run_id, {}).get("status") in {"preparing", "running", "finalizing"}:
            return {
                "error": "result packaging is already running",
                "code": "packaging_in_progress",
                "progress": dict(PACKAGE_PROGRESS[run_id]),
            }, HTTPStatus.CONFLICT
        PACKAGE_PROGRESS[run_id] = {"status": "preparing", "package_id": uuid.uuid4().hex}
    try:
        response, status = _package_run_results(run_id)
    except Exception as exc:
        with PACKAGE_LOCK:
            PACKAGE_PROGRESS[run_id] = {**PACKAGE_PROGRESS[run_id], "status": "failed", "error": str(exc)}
        raise
    with PACKAGE_LOCK:
        PACKAGE_PROGRESS[run_id] = {
            **PACKAGE_PROGRESS[run_id],
            "status": "completed" if status == HTTPStatus.OK else "failed",
            **response,
        }
    return response, status


def start_run(payload: Dict[str, Any], *, standalone: bool = False) -> tuple[int, Dict[str, Any]]:
    with OPERATION_LOCK:
        if RESTART_REQUESTED.is_set():
            return HTTPStatus.CONFLICT, {"error": "Web UI 正在重启。"}
        return MANAGER.start_standalone(payload) if standalone else MANAGER.start(payload)


def _diagnostic_camera_query(payload: dict) -> dict | None:
    if not OPERATION_LOCK.acquire(blocking=False):
        return None
    try:
        if MANAGER.has_active_job() or RESTART_REQUESTED.is_set():
            return None
        return query_camera_devices(payload)
    finally:
        OPERATION_LOCK.release()


def apply_repository_update(payload: Dict[str, Any]) -> str:
    with OPERATION_LOCK:
        if RESTART_REQUESTED.is_set():
            raise UpdateError("Web UI 正在重启。")
        if MANAGER.has_active_job():
            raise UpdateError("请等待当前测试结束后再更新。")
        with PACKAGE_LOCK:
            if any(item.get("status") in {"preparing", "running", "finalizing"}
                   for item in PACKAGE_PROGRESS.values()):
                raise UpdateError("请等待测试结果打包完成后再更新。")
        revision = REPOSITORY_UPDATE.apply(payload)
        RESTART_REQUESTED.set()
        return revision


def _package_run_results(run_id: str) -> tuple[Dict[str, Any], HTTPStatus]:
    run_dir = (UI_RESULTS_ROOT / run_id).resolve()
    root = UI_RESULTS_ROOT.resolve()
    if run_dir == root or root not in [run_dir, *run_dir.parents] or not run_dir.is_dir():
        raise FileNotFoundError(run_id)
    snapshot = MANAGER.is_active_run(run_id)

    ui_status = read_json(run_dir / "ui_status.json", {})
    ui_request = read_json(run_dir / "ui_request.json", {})
    runner_type = ui_status.get("runner_type") or ui_request.get("runner_type")
    if runner_type != "standalone":
        return {"error": "only standalone stress results can be packaged"}, HTTPStatus.BAD_REQUEST
    test_id = ui_status.get("test_id") or ui_request.get("test_id")
    if test_id not in packageable_test_ids(STANDALONE_ROOT):
        return {
            "error": f"result packaging is not supported for test: {test_id or '<missing>'}"
        }, HTTPStatus.BAD_REQUEST

    script = STANDALONE_ROOT / "package_stress_results.py"
    suffix = "_snapshot.tar.gz" if snapshot else ".tar.gz"
    archive = run_dir / f"{run_dir.name}{suffix}"
    command = [sys.executable, str(script), str(run_dir), "--output", str(archive), "--progress-json"]
    if snapshot:
        command.extend(["--snapshot", "--test-id", test_id])
    errors = []
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    ) as process:
        for line in process.stdout:
            try:
                progress = json.loads(line)
            except json.JSONDecodeError:
                errors.append(line.strip())
                errors = errors[-20:]
                continue
            if isinstance(progress, dict) and "processed_bytes" in progress:
                with PACKAGE_LOCK:
                    # Success is published only once the subprocess exits cleanly.
                    PACKAGE_PROGRESS[run_id] = {
                        **PACKAGE_PROGRESS[run_id],
                        **progress,
                        "status": "finalizing" if progress["status"] == "completed" else progress["status"],
                    }
        returncode = process.wait()
    if returncode != 0:
        return {"error": "\n".join(errors) or "packaging failed"}, HTTPStatus.INTERNAL_SERVER_ERROR

    response: Dict[str, Any] = {
        "archive": str(archive),
        "snapshot": snapshot,
        "progress": get_package_progress(run_id),
        "directory": str(run_dir),
        "opened": False,
    }
    try:
        response["opened"] = _open_directory(run_dir)
        if not response["opened"]:
            response["warning"] = "xdg-open is unavailable; open the directory manually"
    except OSError as exc:
        response["warning"] = f"archive created, but the directory could not be opened: {exc}"
    return response, HTTPStatus.OK


def transport_launch_arguments(payload: Dict[str, Any]) -> Dict[str, Any]:
    launch_file = str(payload.get("launch_file") or "")
    camera_plan = str(payload.get("transport_camera_config") or "").strip()
    if not camera_plan and not re.fullmatch(r"[\w-]+\.launch\.py", launch_file):
        raise ValueError("Select a ROS 2 camera launch file")
    env = capture_runtime_env(
        str(payload.get("camera_setup") or "").strip(),
        ros_setup=str(payload.get("ros_setup") or "").strip(),
    )
    camera_share = _package_share("orbbec_camera", env)
    backend = driver_gpu_backend(camera_share)
    if camera_plan:
        read_transport_config(camera_plan)
        problem = ""
        if backend not in GPU_BACKENDS:
            problem = f"The selected driver has no supported GPU backend ({backend})"
        else:
            try:
                prepare_transport_config(camera_plan, camera_share, env, backend, False)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                problem = str(exc)
        return {"arguments": [], "gpu_backend": backend, "gpu_problem": problem}
    arguments = camera_launch_options(launch_file, env)
    return {"arguments": list(arguments), "gpu_backend": backend,
            "gpu_problem": gpu_launch_problem(backend, arguments)}


def transport_camera_config(payload: Dict[str, Any]) -> Dict[str, Any]:
    directory = CONFIG_PATH.parent / "transport_camera_configs"
    if "load_path" in payload:
        path = Path(str(payload["load_path"])).expanduser().resolve()
        saved = load_config()["mode_configs"].get(TRANSPORT_MODE, {}).get("transport_camera_config")
        if path.parent != directory.resolve() and (not saved or path != Path(saved).expanduser().resolve()):
            raise ValueError("无权打开此相机配置")
        path, config = read_transport_config(path)
        for entry in (config, *config["cameras"]):
            if not isinstance(entry, dict):
                raise ValueError("无效的多相机配置")
            arguments = entry.get("arguments") or {}
            if not isinstance(arguments, dict):
                raise ValueError("无效的 Launch 参数")
            for values, key in ((entry, "launch"), (arguments, "config_file_path")):
                value = values.get(key)
                if isinstance(value, str) and (path.parent / Path(value).expanduser()).is_file():
                    values[key] = str((path.parent / Path(value).expanduser()).resolve())
        return {"config": config}

    config = payload.get("config")
    if not isinstance(config, dict) or not isinstance(config.get("cameras"), list):
        raise ValueError("请填写多相机配置")
    if len(config["cameras"]) < 2:
        raise ValueError("多相机测试至少需要两台相机")
    env = capture_runtime_env(
        str(payload.get("camera_setup") or "").strip(),
        ros_setup=str(payload.get("ros_setup") or "").strip(),
    )
    camera_share = _package_share("orbbec_camera", env)
    contents = yaml.safe_dump(config, allow_unicode=True, sort_keys=False).encode()
    path = ensure_dir(directory) / f"{hashlib.sha256(contents).hexdigest()}.yaml"
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".yaml", delete=False) as output:
        temporary = Path(output.name)
        output.write(contents)
    try:
        prepare_transport_config(temporary, camera_share, env, "NONE", False)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    save_config({"mode": TRANSPORT_MODE, "transport_camera_config": str(path)})
    return {"path": str(path), "config": config}


class UiHandler(BaseHTTPRequestHandler):
    server_version = "OrbbecAutoTestUI/0.1"

    def log_message(self, format: str, *args: Any) -> None:
        status = args[1] if len(args) > 1 else ""
        try:
            if int(status) < 400:
                return
        except (TypeError, ValueError):
            pass
        print(f"[UI HTTP] {self.address_string()} - {format % args}", file=sys.stderr)

    def _send_bytes(
        self, body: bytes, status: int = 200, content_type: str = "application/octet-stream",
        download_filename: str = "", *, set_cookie: str = "",
    ) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if download_filename:
                self.send_header("Content-Disposition", f'attachment; filename="{download_filename}"')
            if set_cookie:
                self.send_header("Set-Cookie", set_cookie)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _send_json(self, payload: Any, status: int = 200, *, set_cookie: str = "") -> None:
        self._send_bytes(
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            status=status,
            content_type="application/json; charset=utf-8",
            set_cookie=set_cookie,
        )

    def do_HEAD(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == PET_SPRITE_PATH and self._agent_pet() is None:
            self.send_response(HTTPStatus.NOT_FOUND)
            self.end_headers()
        elif (parsed.path in {"/", "/feedback"} or parsed.path == "/issues" and self._feedback_local_client()
              or parsed.path.startswith("/static/")):
            self.send_response(HTTPStatus.OK)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        else:
            self.send_response(HTTPStatus.NOT_FOUND)
            self.end_headers()

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        body = self.rfile.read(length)
        return json.loads(body.decode("utf-8"))

    def _local_client(self) -> bool:
        try:
            host = urlparse(f"http://{self.headers.get('Host', '')}").hostname
            return ip_address(self.client_address[0]).is_loopback and (
                host == "localhost" or ip_address(host).is_loopback
            )
        except ValueError:
            return False

    def _feedback_local_client(self) -> bool:
        request_site = self.headers.get("Sec-Fetch-Site")
        return self._local_client() and request_site in {None, "none", "same-origin"}

    def _agent_pet(self) -> Path | None:
        if self._feedback_local_client():
            override = agent_config_dir() / "agent-pet.webp"
            if override.is_file():
                return override
        sprite = UI_PACKAGE_DIR / PET_SPRITE_PATH.lstrip("/")
        return sprite if sprite.is_file() else None

    def _require_local_agent(self) -> None:
        if not self._device_control_local():
            raise FeedbackError(HTTPStatus.FORBIDDEN, "请在测试工具的本机主页面打开测试助手。")

    def _device_control_local(self) -> bool:
        forwarded = ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP")
        return (self._feedback_local_client() and len(self.headers.get_all("Host", [])) == 1
                and not any(name in self.headers for name in forwarded))

    def _device_control(self, *, detect_address: bool = False) -> None:
        origins = self.headers.get_all("Origin", [])
        if not self._device_control_local() or not (
            origins == [f"http://{self.headers['Host']}"] or self.command == "GET" and not origins
        ):
            raise FeedbackError(HTTPStatus.FORBIDDEN, "请在客户机上直接打开测试 Web UI 进行授权。")
        if self.command == "GET":
            if detect_address:
                ssh = local_ssh_info()
                self._send_json({"address": detect_ssh_address(customer_portal_url(), ssh["host"], ssh["port"])})
            else:
                self._send_json(CLIENT_CONTROL.status())
            return
        if self.headers.get_content_type() != "application/json":
            raise FeedbackError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "请使用 JSON 请求。")
        payload = read_json_object(self, limit=4096)
        enabled = payload.get("enabled")
        expected = {"enabled", "address", "password"} if enabled is True else {"enabled"}
        if type(enabled) is not bool or payload.keys() != expected:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "客户机控制请求格式无效。")
        if not enabled:
            CLIENT_CONTROL.disable()
            self._send_json(CLIENT_CONTROL.status())
            return
        portal = customer_portal_url()
        if not portal.startswith("https://"):
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "请先将测试助手的服务地址配置为 HTTPS。")
        chat_url = CLIENT_CONTROL.authorize(portal, payload["address"], payload.pop("password"))
        self._send_json({"enabled": True, "chat_url": chat_url})

    def _agent_owner(self) -> str | None:
        try:
            owner = SimpleCookie(self.headers.get("Cookie", "")).get(AGENT_OWNER_COOKIE)
        except CookieError:
            return None
        return owner.value if owner and re.fullmatch(r"[0-9a-f]{64}", owner.value) else None

    def _agent_conversations(self, conversation_id: str | None = None, *, create: bool = False) -> None:
        self._require_local_agent()
        if create:
            read_feedback_json(self, require_origin=True, limit=1024)
        owner = self._agent_owner() or secrets.token_hex(32)
        payload, status = conversation_response(
            _conversation_store(agent_data_dir()), owner, conversation_id=conversation_id, create=create,
        )
        self._send_json(
            payload, status, set_cookie=f"{AGENT_OWNER_COOKIE}={owner}; Path=/api/agent; "
            "Max-Age=31536000; HttpOnly; SameSite=Strict",
        )

    def _analyze_agent_request(self, *, stream: bool) -> None:
        self._require_local_agent()
        payload = read_feedback_json(self, require_origin=True, limit=220_000)
        question = read_field(payload.get("question", ""), MAX_MESSAGE_CHARS)
        conversation_id = payload.get("conversation_id")
        if conversation_id is not None:
            conversation_id = _agent_conversation_id(conversation_id)
            owner = self._agent_owner()
            if owner is None:
                raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到该对话。")
        else:
            history = read_history(payload.get("history", []))
        receipt = payload.get("feedback_id")
        if not question and receipt is None:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "请输入问题或选择一条反馈。")
        if not model_configured(agent_config_dir()):
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "请先在测试工具服务端配置模型服务。")
        record = None
        if receipt is not None:
            if type(receipt) is not int or not 0 < receipt < 2**63:
                raise FeedbackError(HTTPStatus.BAD_REQUEST, "反馈编号无效。")
            path = default_database()
            try:
                record = get_feedback_record(path, receipt) if path.is_file() else None
            except (sqlite3.Error, json.JSONDecodeError) as exc:
                raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法读取所选反馈。") from exc
            if record is None:
                raise FeedbackError(HTTPStatus.NOT_FOUND, "所选反馈已不存在，请刷新反馈列表。")
        if conversation_id is not None:
            reply = stream_conversation(
                _conversation_store(agent_data_dir()), owner, conversation_id, question, record,
            )
        else:
            reply = stream_analysis(question, record, history)
        if stream:
            send_agent_stream(self, reply, finish_on_disconnect=conversation_id is not None)
        else:
            with reply as events:
                result = collect_answer(events)
            self._send_json(result)

    def _feedback_inbox_database(self) -> Path:
        if not self._feedback_local_client():
            raise FeedbackError(HTTPStatus.FORBIDDEN, "请在反馈服务器的本机 Web UI 操作。")
        path = default_database()
        if not path.is_file():
            raise FeedbackError(HTTPStatus.NOT_FOUND, "本机尚未创建反馈数据库。")
        return path

    def _send_feedback_inbox(self, query: dict) -> None:
        path = self._feedback_inbox_database()
        cursor = (query.get("before") or [None])[0]
        try:
            before = int(cursor) if cursor is not None else None
            if before is not None and not 0 < before < 2**63:
                raise ValueError
        except ValueError:
            self._send_json({"error": "反馈分页编号无效。"}, status=HTTPStatus.BAD_REQUEST)
            return

        try:
            page = feedback_inbox_page(path, before=before, status=(query.get("status") or [None])[0],
                                       overview=query.get("overview") == ["1"])
        except sqlite3.Error as exc:
            self.log_error("Could not read feedback: %s", exc)
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法读取反馈，请刷新重试。") from exc
        self._send_json(page)

    def _send_feedback_workflow(self, receipt: int) -> None:
        path = self._feedback_inbox_database()
        if not 0 < receipt < 2**63:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "反馈编号无效。")
        try:
            workflow = feedback_workflow(path, receipt)
        except sqlite3.Error as exc:
            self.log_error("Could not access feedback workflow: %s", exc)
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法访问反馈处理记录，请稍后重试。") from exc
        self._send_json(workflow)

    def _download_feedback_diagnostics(self, receipt: int, attachment: str) -> None:
        if not self._feedback_local_client():
            self._send_json({"error": "请在反馈服务器的本机 Web UI 下载。"}, status=HTTPStatus.FORBIDDEN)
            return
        path = default_database()
        try:
            record = get_feedback_diagnostics(path, receipt) if 0 < receipt < 2**63 and path.is_file() else None
        except sqlite3.Error as exc:
            self.log_error("Could not read feedback diagnostics: %s", exc)
            self._send_json({"error": "暂时无法读取诊断资料。"}, status=HTTPStatus.SERVICE_UNAVAILABLE)
            return
        if record is None:
            self._send_json({"error": "这条反馈没有诊断资料。"}, status=HTTPStatus.NOT_FOUND)
            return
        if attachment == "summary.md":
            diagnostics = record["diagnostics"]
            summary = diagnostics.get("summary") if diagnostics.get("schema_version") == ISSUE_DETAILS_VERSION else None
            if not summary:
                self._send_json({"error": "这条反馈没有 summary.md。"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_bytes(summary["content"].encode("utf-8"), content_type="text/markdown; charset=utf-8",
                             download_filename="summary.md")
            return
        self._send_bytes(json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"),
                         content_type="application/json; charset=utf-8", download_filename=f"feedback-{receipt}.json")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            if path == "/":
                self._send_bytes(_read_asset("templates/index.html"), content_type="text/html")
            elif path == "/issues" and self._feedback_local_client():
                self._send_bytes(_read_asset("templates/issue_workspace.html"), content_type="text/html; charset=utf-8")
            elif path == "/feedback":
                page = _read_asset("templates/feedback.html")
                if self._feedback_local_client() and remote_feedback_available():
                    page = page.replace(b"<body>", b"<body data-auto-ssh>", 1)
                self._send_bytes(page, content_type="text/html; charset=utf-8")
            elif path == INBOX_PATH:
                self._send_feedback_inbox(query)
            elif path == ISSUES_PATH or path.startswith(ISSUES_PATH + "/"):
                serve_issue_request(self, self._feedback_inbox_database(), path, query, self._send_json, reporter=False)
            elif match := re.fullmatch(rf"{INBOX_PATH}/([0-9]{{1,19}})/workflow", path):
                self._send_feedback_workflow(int(match[1]))
            elif path == CONVERSATIONS_PATH:
                self._agent_conversations()
            elif path in {CLIENT_CONTROL_PATH, f"{CLIENT_CONTROL_PATH}/address"}:
                self._device_control(detect_address=path.endswith("/address"))
            elif path.startswith(f"{CONVERSATIONS_PATH}/"):
                self._agent_conversations(_agent_conversation_id(path.removeprefix(f"{CONVERSATIONS_PATH}/")))
            elif path.startswith(f"{PORTAL_API_PREFIX}/"):
                serve_portal_request(self, path)
            elif match := re.fullmatch(rf"{INBOX_PATH}/([0-9]{{1,19}})/(diagnostics|summary\.md)", path):
                self._download_feedback_diagnostics(int(match[1]), match[2])
            elif path in {CAPTURE_PATH, SSH_INFO_PATH, TASK_SUMMARY_PATH}:
                if not self._feedback_local_client():
                    self._send_json({"error": "请在测试电脑的本机 Web UI 采集。"}, status=HTTPStatus.FORBIDDEN)
                    return
                if path == SSH_INFO_PATH:
                    self._send_json(local_ssh_info())
                elif path == TASK_SUMMARY_PATH:
                    run_id = (query.get("run_id") or [""])[0]
                    name = (query.get("name") or [None])[0]
                    self._send_json(feedback_task_summary(UI_RESULTS_ROOT, run_id, name, MANAGER.current_run_info()))
                else:
                    self._send_json({"runs": [
                        {key: run[key] for key in ("run_id", "status")} for run in list_runs(limit=30)["runs"]
                    ]})
            elif path == PET_SPRITE_PATH:
                sprite = self._agent_pet()
                if sprite is None:
                    raise FileNotFoundError(path)
                self._send_bytes(sprite.read_bytes(), content_type="image/webp")
            elif path == "/static/assets/agent-avatar.webp" and self._feedback_local_client():
                try:
                    avatar = (agent_config_dir() / "agent-avatar.webp").read_bytes()
                except OSError:
                    avatar = _read_asset(path.lstrip("/"))
                self._send_bytes(avatar, content_type="image/webp")
            elif path.startswith("/static/"):
                asset_path = path.lstrip("/")
                content_type = mimetypes.guess_type(asset_path)[0] or "application/octet-stream"
                self._send_bytes(_read_asset(asset_path), content_type=content_type)
            elif path == "/api/config":
                config = load_config()
                agent_configured = self._device_control_local() and model_configured(agent_config_dir())
                needs_runtime = agent_configured and not runtime_available(agent_config_dir())
                agent_available = agent_configured and not needs_runtime
                config.update(
                    {
                        "host": RUNTIME_CONFIG.get("host", config.get("host")),
                        "port": RUNTIME_CONFIG.get("port", config.get("port")),
                        "auto_test_ws": str(AUTO_TEST_WS),
                        "config_path": str(CONFIG_PATH),
                        "setup_defaults": setup_defaults(),
                        "feedback_inbox_available": self._local_client() and default_database().is_file(),
                        "agent_available": agent_available,
                        "agent_permission_mode": owner_permission_mode() if agent_available else None,
                        "agent_device_control_available": self._device_control_local(),
                        "agent_portal_available": self._device_control_local() and configured_portal() is not None,
                        "agent_portal_url": customer_portal_url(),
                        "agent_setup_hint": INSTALL_HINT if needs_runtime else "",
                        "agent_pet_available": self._agent_pet() is not None,
                    }
                )
                self._send_json(config)
            elif path == "/api/profiles":
                self._send_json(list_profiles())
            elif path == "/api/standalone/tests":
                self._send_json(list_standalone_tests())
            elif path == "/api/update":
                info = REPOSITORY_UPDATE.local() if self._local_client() else {
                    "enabled": False, "message": "请在运行测试工具的电脑上打开本机页面进行更新。",
                }
                self._send_json({**info, "instance": UI_INSTANCE})
            elif path == "/api/status":
                offset = int((query.get("offset") or ["0"])[0] or "0")
                self._send_json(MANAGER.current_snapshot(log_offset=offset))
            elif path == "/api/runs":
                self._send_json(list_runs())
            elif path.startswith("/api/runs/") and path.endswith("/transport-comparison"):
                run_id = unquote(path.removeprefix("/api/runs/").removesuffix("/transport-comparison"))
                self._send_json(compare_transport_runs(
                    UI_RESULTS_ROOT, run_id,
                    report=query.get("report", [""])[0],
                    baseline_run_id=query.get("baseline_run_id", [""])[0],
                    baseline_report=query.get("baseline_report", [""])[0],
                ))
            elif path.startswith("/api/runs/") and path.endswith("/package-progress"):
                run_id = unquote(path.removeprefix("/api/runs/").removesuffix("/package-progress"))
                self._send_json(get_package_progress(run_id))
            elif path.startswith("/api/runs/"):
                run_id = unquote(path.removeprefix("/api/runs/"))
                self._send_json(get_run(run_id))
            else:
                self._send_json({"error": "not found"}, status=HTTPStatus.NOT_FOUND)
        except FileNotFoundError:
            self._send_json({"error": "not found"}, status=HTTPStatus.NOT_FOUND)
        except FeedbackError as exc:
            self._send_json({"error": str(exc)}, status=exc.status)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path.startswith(ISSUES_PATH + "/"):
                serve_issue_request(self, self._feedback_inbox_database(), parsed.path, {}, self._send_json, reporter=False)
                return
            if match := re.fullmatch(rf"{INBOX_PATH}/([0-9]{{1,19}})/workflow", parsed.path):
                self._feedback_inbox_database()
                raise FeedbackError(HTTPStatus.GONE, "请在 Agent 问题处理中心审核分析结果。")
            if parsed.path == CONVERSATIONS_PATH:
                self._agent_conversations(create=True)
                return
            if parsed.path == CLIENT_CONTROL_PATH:
                self._device_control()
                return
            if parsed.path in {ANALYZE_PATH, ANALYZE_STREAM_PATH}:
                self._analyze_agent_request(stream=parsed.path == ANALYZE_STREAM_PATH)
                return
            if parsed.path.startswith(f"{PORTAL_API_PREFIX}/"):
                serve_portal_request(self, parsed.path)
                return
            if parsed.path == REMOTE_ISSUE_PATH:
                if not self._feedback_local_client():
                    raise FeedbackError(HTTPStatus.FORBIDDEN, "请在测试设备上用 127.0.0.1 打开 Web UI 后提交。")
                submission, password, _ = read_remote_submission(self, require_origin=True)
                key = self.headers.get(TRACKING_HEADER, "")
                task = (submission.diagnostics or {}).get("task", {})
                source = remote_log_source(UI_RESULTS_ROOT, task.get("run_id", ""))
                entry = forward_submission(submission, tracking_key(key) if key else "",
                                           source=source, ssh_password=password)
                self._send_json(entry, status=HTTPStatus.CREATED)
                return
            if parsed.path in SUBMISSION_PATHS:
                submission = read_submission(self, require_origin=True)
                key = self.headers.get(TRACKING_HEADER, "")
                entry = forward_submission(submission, tracking_key(key) if key else "")
                self._send_json(entry, status=HTTPStatus.CREATED)
                return
            if parsed.path == CAPTURE_PATH:
                if not self._feedback_local_client():
                    self._send_json({"error": "请在测试电脑的本机 Web UI 采集。"}, status=HTTPStatus.FORBIDDEN)
                    return
                payload = read_feedback_json(self, require_origin=True, limit=32_000)
                try:
                    diagnostics = capture_diagnostics(payload, UI_RESULTS_ROOT, MANAGER.current_run_info(),
                                                      load_config(), _diagnostic_camera_query)
                except FileNotFoundError:
                    self._send_json({"error": "该历史运行已不存在。"}, status=HTTPStatus.NOT_FOUND)
                    return
                self._send_json(diagnostics)
                return
            if parsed.path in {"/api/update/check", "/api/update/apply"} and (
                not self._local_client()
                or self.headers.get("Origin") != f"http://{self.headers.get('Host', '')}"
                or self.headers.get_content_type() != "application/json"
            ):
                self._send_json({"error": "请从本机测试工具页面操作。"}, status=HTTPStatus.FORBIDDEN)
                return
            payload = self._read_json_body()
            if parsed.path == "/api/config":
                self._send_json(save_config(payload))
            elif parsed.path == "/api/run":
                status, response = start_run(payload)
                self._send_json(response, status=status)
            elif parsed.path == "/api/standalone/run":
                status, response = start_run(payload, standalone=True)
                self._send_json(response, status=status)
            elif parsed.path == "/api/update/check":
                if not isinstance(payload, dict):
                    raise ValueError("无效的更新请求。")
                self._send_json({**REPOSITORY_UPDATE.check(payload.get("target_channel")), "instance": UI_INSTANCE})
            elif parsed.path == "/api/update/apply":
                if not isinstance(payload, dict):
                    raise ValueError("无效的更新请求。")
                revision = apply_repository_update(payload)
                self._send_json({"latest": revision, "instance": UI_INSTANCE})
                self.server.shutdown()
            elif parsed.path == "/api/devices":
                self._send_json(query_camera_devices(payload))
            elif parsed.path == "/api/transport/launch-arguments":
                self._send_json(transport_launch_arguments(payload))
            elif parsed.path == "/api/transport/camera-config":
                self._send_json(transport_camera_config(payload))
            elif parsed.path == "/api/stop":
                self._send_json(MANAGER.stop())
            elif parsed.path.startswith("/api/runs/") and parsed.path.endswith(
                "/open-directory"
            ):
                encoded_run_id = parsed.path.removeprefix("/api/runs/").removesuffix(
                    "/open-directory"
                )
                response, status = open_run_directory(unquote(encoded_run_id))
                self._send_json(response, status=status)
            elif parsed.path.startswith("/api/runs/") and parsed.path.endswith("/package"):
                encoded_run_id = parsed.path.removeprefix("/api/runs/").removesuffix(
                    "/package"
                )
                response, status = package_run_results(unquote(encoded_run_id))
                self._send_json(response, status=status)
            else:
                self._send_json({"error": "not found"}, status=HTTPStatus.NOT_FOUND)
        except json.JSONDecodeError as exc:
            self._send_json({"error": f"invalid json: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        except DeviceQueryError as exc:
            response = {"error": str(exc)}
            if exc.output:
                response["output"] = exc.output
            self._send_json(response, status=exc.status)
        except FeedbackError as exc:
            self._send_json({"error": str(exc)}, status=exc.status)
        except UpdateError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.CONFLICT)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            if parsed.path.startswith("/api/runs/"):
                run_id = unquote(parsed.path.removeprefix("/api/runs/"))
                response, status = delete_run(run_id)
                self._send_json(response, status=status)
            else:
                self._send_json({"error": "not found"}, status=HTTPStatus.NOT_FOUND)
        except FileNotFoundError:
            self._send_json({"error": "not found"}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)


def parse_args() -> argparse.Namespace:
    config = load_config()
    parser = argparse.ArgumentParser(description="Run the Orbbec camera auto test web UI")
    parser.add_argument("--host", default=str(config.get("host") or "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(config.get("port") or 8000))
    return parser.parse_args()


def prepare_transport_test(config: Dict[str, Any]) -> None:
    if os.environ.get("ORBBEC_TRANSPORT_SETUP"):
        return
    ros2_selected = config.get("ros_version") == "2"
    ros_setup = config.get("ros_setup") if ros2_selected else ""
    ros_setup = ros_setup or setup_defaults()["2"]["ros_setup"]
    if not ros_setup:
        return
    transport_config = config.get("mode_configs", {}).get(TRANSPORT_MODE, config)
    gpu = ros2_selected and transport_config.get("transport_receiver") == "gpu"
    if ros2_selected and not gpu and transport_config.get("transport_setup"):
        return
    try:
        if gpu:
            driver_setup = str(config.get("camera_setup") or "").strip()
            env = capture_runtime_env(driver_setup, ros_setup=ros_setup)
            backend = driver_gpu_backend(_package_share("orbbec_camera", env))
            if backend not in GPU_BACKENDS:
                raise RuntimeError(f"The selected driver has no supported GPU backend ({backend})")
            ensure_transport_setup(AUTO_TEST_WS, ros_setup, driver_setup=driver_setup, backend=backend)
        else:
            ensure_transport_setup(AUTO_TEST_WS, ros_setup)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"[Transport] Could not prepare the test component: {exc}", file=sys.stderr, flush=True)


def main() -> None:
    args = parse_args()
    prepare_transport_test(RUNTIME_CONFIG)
    RUNTIME_CONFIG["host"] = args.host
    RUNTIME_CONFIG["port"] = args.port
    host = args.host
    port = args.port
    ensure_dir(UI_RESULTS_ROOT)
    server = ThreadingHTTPServer((host, port), UiHandler)
    threading.Thread(target=REPOSITORY_UPDATE.initialize_archive, daemon=True).start()
    print(f"Orbbec camera auto test UI: http://{host}:{port}", flush=True)
    print(f"Results root: {UI_RESULTS_ROOT}", flush=True)

    def request_shutdown(_signum: int, _frame: Any) -> None:
        raise KeyboardInterrupt

    previous_sigterm = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, request_shutdown)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping UI server and active test...", flush=True)
        try:
            MANAGER.shutdown()
        except KeyboardInterrupt:
            print("Second interrupt received; forcing active test to stop...", flush=True)
            MANAGER.shutdown(timeout=3.0, force=True)
    finally:
        CLIENT_CONTROL.close()
        server.server_close()
        signal.signal(signal.SIGTERM, previous_sigterm)
    if RESTART_REQUESTED.is_set():
        print("Restarting UI after repository update", flush=True)
        os.execv(sys.executable, [sys.executable, "-m", "orbbec_camera_auto_test_ui.server",
                                  "--host", host, "--port", str(server.server_port)])
    print("UI server stopped", flush=True)


if __name__ == "__main__":
    main()
