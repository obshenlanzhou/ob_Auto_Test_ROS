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
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from _profile_readback import (
    ProfileReader, ProfileReadbackError, bind_depth_topics, canonical_format,
)
from _stream_diagnostics import (
    WINDOW_SECONDS, StreamDiagnostics, diagnose_missing_frames, format_rate,
)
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
    inactive_depth_images,
    is_hidden_topic,
    SensorCaptureMonitor,
    capture_sensor_artifacts,
    discover_sensor_topics,
    expand_topic_templates,
)


ENV_READY_VAR = "STREAM_TOGGLE_STRESS_TEST_ENV_READY"
INTERRUPTED = False
TOOL_VERSION = "2.3.1"
TEST_ID = "stream_toggle_stress_test"
DEFAULT_STRESS_LAUNCH_ARGS = {
    "enable_heartbeat": "true",
    "enable_firmware_log": "true",
}
RAW_IMAGE_TYPES = {"sensor_msgs/msg/Image", "sensor_msgs/Image"}
COMPRESSED_IMAGE_TYPES = {
    "sensor_msgs/msg/CompressedImage",
    "sensor_msgs/CompressedImage",
}
SET_BOOL_TYPES = {"std_srvs/srv/SetBool", "std_srvs/SetBool"}
PROFILE_ALREADY_ACTIVE_MESSAGE = "requested stream profiles are already active"


def timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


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
    launch_args: Dict[str, str], raw_launch_args: Sequence[str]
) -> Dict[str, str]:
    merged = dict(launch_args)
    for raw_arg in raw_launch_args:
        key, value = parse_launch_arg(raw_arg)
        merged[key] = value
    return merged


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def normalize_topic(topic: str) -> str:
    normalized = "/" + str(topic or "").strip().strip("/")
    return normalized if normalized != "/" else ""


def expand_camera_topic(topic: str, camera_name: str) -> str:
    return topic.replace("{camera}", camera_name).replace("${camera}", camera_name)


def launch_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def build_launch_command(
    *,
    ros_version: str,
    launch_package: str,
    launch_file: str,
    launch_args: Dict[str, str],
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


class StatusLogger:
    def __init__(self, events: Optional[EventWriter] = None) -> None:
        self.events = events

    def __call__(self, message: str, *, event: str = "log", **fields: Any) -> None:
        print(f"[{timestamp()}] {message}", flush=True)
        if self.events is not None:
            self.events.emit(event, message, **fields)


def individual_progress_fields(
    cycle_index: int,
    run_count: Optional[int],
    stream_index: int,
    stream_total: int,
) -> Dict[str, Any]:
    """Return progress fields with cycle and within-cycle stream dimensions separate."""
    return {
        "current": cycle_index,
        "total": run_count,
        "cycle": cycle_index,
        "stream_index": stream_index,
        "stream_total": stream_total,
    }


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


def apply_runtime_env(runtime_env: Dict[str, str]) -> None:
    # The UI exports both localhost settings before the setup files reveal ROS_DISTRO.
    # Select the supported setting for both rclpy and the child launch process.
    distro = runtime_env.get("ROS_DISTRO", "")
    if (
        runtime_env.get("ROS_VERSION") == "2"
        and distro
        and runtime_env.get("ROS_LOCALHOST_ONLY") == "1"
        and runtime_env.get("ROS_AUTOMATIC_DISCOVERY_RANGE") == "LOCALHOST"
    ):
        if distro in {"ardent", "bouncy", "crystal", "dashing", "eloquent", "foxy", "galactic", "humble"}:
            unused = ("ROS_AUTOMATIC_DISCOVERY_RANGE",)
        else:
            # The old localhost-only flag also disabled explicit remote peers.
            unused = ("ROS_LOCALHOST_ONLY", "ROS_STATIC_PEERS")
        for key in unused:
            runtime_env.pop(key, None)
            os.environ.pop(key, None)
    os.environ.update(runtime_env)
    for item in reversed(runtime_env.get("PYTHONPATH", "").split(os.pathsep)):
        if item and item not in sys.path:
            sys.path.insert(0, item)


class LaunchExitedError(RuntimeError):
    pass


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
        ensure_dir(self.log_path.parent)
        self._log_handle = self.log_path.open("w", encoding="utf-8")
        self._log_handle.write("$ " + " ".join(shlex.quote(item) for item in self.command) + "\n\n")
        self._log_handle.flush()
        try:
            self.process = subprocess.Popen(
                self.command,
                cwd=self.work_dir,
                env=self.env,
                stdout=self._log_handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                text=True,
            )
        except Exception:
            self._close_log()
            raise

    def poll(self) -> Optional[int]:
        return None if self.process is None else self.process.poll()

    def assert_running(self) -> None:
        code = self.poll()
        if code is not None:
            raise LaunchExitedError(f"launch process exited unexpectedly with code {code}")

    def stop(self, timeout: float = 10.0) -> None:
        if self.process is None or self.process.poll() is not None:
            self._close_log()
            return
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


@dataclass(frozen=True)
class StreamTarget:
    topic: str
    camera_namespace: str
    camera_name: str
    stream: str
    service: str


@dataclass(frozen=True)
class SaveImageTarget:
    topic: str
    target_topic: str
    topic_kind: str
    camera_name: str
    stream: str


@dataclass(frozen=True)
class StreamGroupTarget:
    camera_namespace: str
    camera_name: str
    service: str
    topics: Tuple[str, ...]

    @property
    def topic(self) -> str:
        return f"{self.camera_namespace}/*"


@dataclass(frozen=True)
class StreamProfileSpec:
    topic: str
    camera_namespace: str
    camera_name: str
    stream: str
    width: int
    height: int
    fps: int
    format: str

    def display_value(self) -> str:
        suffix = f":{self.format}" if self.format else ""
        return f"{self.width}x{self.height}@{self.fps}{suffix}"


@dataclass(frozen=True)
class StreamProfileGroup:
    camera_namespace: str
    camera_name: str
    service: str
    profiles: Tuple[StreamProfileSpec, ...]


def stream_target_from_topic(topic: str) -> StreamTarget:
    normalized = normalize_topic(topic)
    parts = [item for item in normalized.split("/") if item]
    if len(parts) < 3 or parts[-1] != "image_raw":
        raise ValueError(
            f"image topic must match /<camera-namespace>/<stream>/image_raw: {topic}"
        )
    # Both depth outputs are controlled by the same physical depth stream.
    stream = "depth" if parts[-2] == "depth_registered" else parts[-2]
    namespace_parts = parts[:-2]
    if not namespace_parts:
        raise ValueError(f"image topic does not contain a camera namespace: {topic}")
    camera_namespace = "/" + "/".join(namespace_parts)
    camera_name = "_".join(namespace_parts)
    service = f"{camera_namespace}/toggle_{stream}"
    return StreamTarget(normalized, camera_namespace, camera_name, stream, service)


def save_image_target_from_topic(topic: str) -> SaveImageTarget:
    normalized = normalize_topic(topic)
    compressed_suffix = "/compressed"
    if normalized.endswith(compressed_suffix):
        target_topic = normalized[: -len(compressed_suffix)]
        topic_kind = "compressed"
    else:
        target_topic = normalized
        topic_kind = "raw"
    stream_target = stream_target_from_topic(target_topic)
    return SaveImageTarget(
        topic=normalized,
        target_topic=stream_target.topic,
        topic_kind=topic_kind,
        camera_name=stream_target.camera_name,
        stream=stream_target.stream,
    )


def build_save_image_targets(
    targets: Sequence[StreamTarget],
    requested_topics: Sequence[str],
    topic_types: Dict[str, List[str]],
) -> Dict[str, List[SaveImageTarget]]:
    selected_topics = {target.topic for target in targets}
    topics = list(requested_topics) if requested_topics else sorted(selected_topics)
    by_target: Dict[str, List[SaveImageTarget]] = {
        target.topic: [] for target in targets
    }
    errors: List[str] = []
    for topic in topics:
        try:
            save_target = save_image_target_from_topic(topic)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if save_target.target_topic not in selected_topics:
            errors.append(
                f"save image topic does not match a selected stream: {save_target.topic}"
            )
            continue
        advertised_types = topic_types.get(save_target.topic, [])
        expected_types = (
            COMPRESSED_IMAGE_TYPES
            if save_target.topic_kind == "compressed"
            else RAW_IMAGE_TYPES
        )
        if not advertised_types:
            errors.append(f"save image topic not advertised: {save_target.topic}")
            continue
        if not expected_types.intersection(advertised_types):
            errors.append(
                f"save image topic has incompatible type: {save_target.topic} "
                f"({', '.join(advertised_types)})"
            )
            continue
        by_target[save_target.target_topic].append(save_target)
    if errors:
        raise RuntimeError("save image topic preflight failed: " + "; ".join(errors))
    return by_target


def parse_stream_profile_spec(raw: str, camera_name: str = "") -> StreamProfileSpec:
    text = expand_camera_topic(str(raw or "").strip(), camera_name)
    if "=" not in text:
        raise ValueError(
            "stream profile must be TOPIC=WIDTHxHEIGHT@FPS[:FORMAT]: " + str(raw)
        )
    topic_text, profile_text = text.rsplit("=", 1)
    target = stream_target_from_topic(topic_text.strip())
    match = re.fullmatch(
        r"([1-9]\d*)[xX]([1-9]\d*)@([1-9]\d*)(?::([A-Za-z0-9_]+))?",
        profile_text.strip(),
    )
    if not match:
        raise ValueError(
            "stream profile must be TOPIC=WIDTHxHEIGHT@FPS[:FORMAT] with positive "
            "integers and a valid format token: "
            + str(raw)
        )
    width, height, fps = (int(item) for item in match.groups()[:3])
    stream_format = str(match.group(4) or "").upper()
    return StreamProfileSpec(
        topic=target.topic,
        camera_namespace=target.camera_namespace,
        camera_name=target.camera_name,
        stream=target.stream,
        width=width,
        height=height,
        fps=fps,
        format=stream_format,
    )


def is_raw_image_type(type_names: Sequence[str]) -> bool:
    return any(type_name in RAW_IMAGE_TYPES for type_name in type_names)


def is_set_bool_type(type_names: Sequence[str]) -> bool:
    return any(type_name in SET_BOOL_TYPES for type_name in type_names)


def is_set_stream_profile_type(type_names: Sequence[str]) -> bool:
    return len(type_names) == 1 and (
        type_names[0] == "orbbec_camera/SetStreamProfile"
        or type_names[0].endswith("_camera_msgs/srv/SetStreamProfile")
    )


def build_profile_groups(
    specs: Sequence[StreamProfileSpec],
    targets: Sequence[StreamTarget],
    service_types: Dict[str, List[str]],
) -> List[StreamProfileGroup]:
    target_topics = {target.topic for target in targets}
    profiles_by_namespace: Dict[str, List[StreamProfileSpec]] = {}
    camera_names: Dict[str, str] = {}
    errors = []
    for spec in specs:
        if spec.topic not in target_topics:
            errors.append(f"profile topic is not a selected target stream: {spec.topic}")
            continue
        profiles_by_namespace.setdefault(spec.camera_namespace, []).append(spec)
        camera_names[spec.camera_namespace] = spec.camera_name
    groups = []
    for namespace in sorted(profiles_by_namespace):
        service = f"{namespace}/set_stream_profile"
        advertised_types = service_types.get(service, [])
        if not advertised_types:
            errors.append(f"stream-profile service not advertised: {service}")
            continue
        if not is_set_stream_profile_type(advertised_types):
            errors.append(
                f"stream-profile service has incompatible type: {service} "
                f"({', '.join(advertised_types)})"
            )
            continue
        groups.append(
            StreamProfileGroup(
                camera_namespace=namespace,
                camera_name=camera_names[namespace],
                service=service,
                profiles=tuple(
                    sorted(profiles_by_namespace[namespace], key=lambda item: item.stream)
                ),
            )
        )
    if errors:
        raise RuntimeError("stream-profile preflight failed: " + "; ".join(errors))
    return groups


def build_stream_groups(
    targets: Sequence[StreamTarget], service_types: Dict[str, List[str]]
) -> List[StreamGroupTarget]:
    topics_by_namespace: Dict[str, List[str]] = {}
    camera_names: Dict[str, str] = {}
    for target in targets:
        topics_by_namespace.setdefault(target.camera_namespace, []).append(target.topic)
        camera_names[target.camera_namespace] = target.camera_name
    groups = []
    errors = []
    for namespace in sorted(topics_by_namespace):
        service = f"{namespace}/set_streams_enable"
        advertised_types = service_types.get(service, [])
        if not advertised_types:
            errors.append(f"all-stream service not advertised: {service}")
            continue
        if not is_set_bool_type(advertised_types):
            errors.append(
                f"all-stream service is not std_srvs/SetBool: {service} "
                f"({', '.join(advertised_types)})"
            )
            continue
        groups.append(
            StreamGroupTarget(
                camera_namespace=namespace,
                camera_name=camera_names[namespace],
                service=service,
                topics=tuple(sorted(topics_by_namespace[namespace])),
            )
        )
    if errors:
        raise RuntimeError("all-stream preflight failed: " + "; ".join(errors))
    return groups


class RosHarness:
    def __init__(
        self,
        ros_version: str,
        node_name: str,
        queue_size: int,
        enable_profile_switch: bool = False,
    ) -> None:
        self.ros_version = ros_version
        self.node_name = node_name
        self.queue_size = queue_size
        self.enable_profile_switch = enable_profile_switch
        self._rclpy = None
        self._rospy = None
        self._image_type = None
        self._compressed_image_type = None
        self._point_cloud_type = None
        self._imu_type = None
        self._set_bool_type = None
        self._set_stream_profile_type = None
        self._set_stream_profile_request_type = None
        self._stream_profile_message_type = None
        self._rosservice = None
        self._sensor_qos = None
        self._executor = None
        self._executor_thread: Optional[threading.Thread] = None
        self._executor_error: Optional[BaseException] = None
        self._executor_stop_requested = False
        self._executor_type = None
        self._subscription_callback_group_type = None
        self._control_callback_group = None
        self._camera_callback_groups: Dict[str, Any] = {}
        self._set_bool_clients: Dict[str, Any] = {}
        self._profile_interfaces = {}
        self._set_stream_profile_clients: Dict[str, Any] = {}
        self._profile_query_clients: Dict[str, Any] = {}
        self.rmw_implementation = ""
        self.node = None
        self.subscriptions = []

    def __enter__(self) -> "RosHarness":
        if self.ros_version == "2":
            try:
                import rclpy
                from rclpy.callback_groups import (
                    MutuallyExclusiveCallbackGroup,
                    ReentrantCallbackGroup,
                )
                from rclpy.executors import MultiThreadedExecutor
                from rclpy.qos import (
                    DurabilityPolicy,
                    HistoryPolicy,
                    QoSProfile,
                    ReliabilityPolicy,
                )
                from sensor_msgs.msg import CompressedImage, Image, Imu, PointCloud2
                from std_srvs.srv import SetBool
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "failed to import ROS2 Python modules. Source ROS2 and camera setup "
                    "before running, or pass --ros-setup/--driver-setup. "
                    f"Original error: {exc}"
                ) from exc
            # Do not let rclpy parse this standalone tool's CLI. Tokens such as
            # ``--launch-arg camera_name:=camera`` are launch arguments, not ROS
            # remap rules for the monitor node.
            rclpy.init(args=[])
            self._rclpy = rclpy
            get_rmw_identifier = getattr(
                rclpy, "get_rmw_implementation_identifier", None
            )
            if callable(get_rmw_identifier):
                self.rmw_implementation = str(get_rmw_identifier())
            self.node = rclpy.create_node(self.node_name)
            # Keep ROS2 callbacks draining continuously in one long-lived MTE. Sensor
            # callbacks may run concurrently so high-bandwidth image topics cannot
            # serialize all work for one camera. Keep service control mutually exclusive.
            self._executor_type = MultiThreadedExecutor
            self._subscription_callback_group_type = ReentrantCallbackGroup
            self._control_callback_group = MutuallyExclusiveCallbackGroup()
            self._start_executor()
            self._image_type = Image
            self._compressed_image_type = CompressedImage
            self._point_cloud_type = PointCloud2
            self._imu_type = Imu
            self._set_bool_type = SetBool
            # Match the camera driver's reliable image publishers and retain the
            # configured history so short subscriber-side scheduling delays do not
            # drop samples.
            self._sensor_qos = QoSProfile(
                history=HistoryPolicy.KEEP_LAST,
                depth=self.queue_size,
                reliability=ReliabilityPolicy.RELIABLE,
                durability=DurabilityPolicy.VOLATILE,
            )
        else:
            try:
                import rosservice
                import rospy
                from sensor_msgs.msg import CompressedImage, Image, Imu, PointCloud2
                from std_srvs.srv import SetBool
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "failed to import ROS1 Python modules. Source ROS1 and camera setup "
                    "before running, or pass --ros-setup/--driver-setup. "
                    f"Original error: {exc}"
                ) from exc
            rospy.init_node(self.node_name, anonymous=True, disable_signals=True)
            self._rospy = rospy
            self._rosservice = rosservice
            self._image_type = Image
            self._compressed_image_type = CompressedImage
            self._point_cloud_type = PointCloud2
            self._imu_type = Imu
            self._set_bool_type = SetBool
            if self.enable_profile_switch:
                try:
                    from orbbec_camera.msg import StreamProfile
                    from orbbec_camera.srv import SetStreamProfile, SetStreamProfileRequest
                except Exception as exc:  # noqa: BLE001
                    raise RuntimeError(
                        "failed to import ROS1 set_stream_profile interfaces from "
                        f"orbbec_camera: {exc}"
                    ) from exc
                self._set_stream_profile_type = SetStreamProfile
                self._set_stream_profile_request_type = SetStreamProfileRequest
                self._stream_profile_message_type = StreamProfile
        return self

    def get_topic_names_and_types(self) -> Dict[str, List[str]]:
        if self.ros_version == "2":
            return {
                normalize_topic(name): list(types)
                for name, types in self.node.get_topic_names_and_types()
            }
        return {
            normalize_topic(name): [type_name]
            for name, type_name in self._rospy.get_published_topics(namespace="/")
        }

    def get_service_names_and_types(self) -> Dict[str, List[str]]:
        if self.ros_version == "2":
            return {
                normalize_topic(name): list(types)
                for name, types in self.node.get_service_names_and_types()
            }
        services: Dict[str, List[str]] = {}
        for name in self._rosservice.get_service_list():
            normalized = normalize_topic(name)
            try:
                type_name = self._rosservice.get_service_type(name)
            except Exception:  # service may disappear while the graph is queried
                type_name = None
            services[normalized] = [type_name] if type_name else []
        return services

    def create_image_subscription(self, topic: str, callback, topic_kind: str = "raw"):
        message_type = (
            self._compressed_image_type if topic_kind == "compressed" else self._image_type
        )
        if self.ros_version == "2":
            callback_group = self._callback_group_for_topic(topic)
            subscription = self.node.create_subscription(
                message_type,
                topic,
                callback,
                self._sensor_qos,
                callback_group=callback_group,
            )
        else:
            subscription = self._rospy.Subscriber(
                topic, message_type, callback, queue_size=self.queue_size
            )
        self.subscriptions.append(subscription)
        return subscription

    def create_sensor_subscription(self, topic: str, kind: str, callback):
        message_type = self._point_cloud_type if kind == "point_cloud" else self._imu_type
        if self.ros_version == "2":
            callback_group = self._callback_group_for_topic(topic)
            subscription = self.node.create_subscription(
                message_type,
                topic,
                callback,
                self._sensor_qos,
                callback_group=callback_group,
            )
        else:
            subscription = self._rospy.Subscriber(
                topic, message_type, callback, queue_size=self.queue_size
            )
        self.subscriptions.append(subscription)
        return subscription

    def destroy_subscription(self, subscription) -> None:
        if subscription not in self.subscriptions:
            return
        if self.ros_version == "2":
            self.node.destroy_subscription(subscription)
        else:
            subscription.unregister()
        self.subscriptions.remove(subscription)

    def _camera_namespace_for_topic(self, topic: str) -> str:
        normalized = normalize_topic(topic)
        for namespace in sorted(
            self._camera_callback_groups, key=len, reverse=True
        ):
            if normalized == namespace or normalized.startswith(namespace + "/"):
                return namespace
        raw_topic = (
            normalized[: -len("/compressed")]
            if normalized.endswith("/compressed")
            else normalized
        )
        try:
            return stream_target_from_topic(raw_topic).camera_namespace
        except ValueError:
            parts = [part for part in normalized.split("/") if part]
            return f"/{parts[0]}" if parts else "/"

    def _callback_group_for_topic(self, topic: str):
        namespace = self._camera_namespace_for_topic(topic)
        callback_group = self._camera_callback_groups.get(namespace)
        if callback_group is None:
            callback_group = self._subscription_callback_group_type()
            self._camera_callback_groups[namespace] = callback_group
        return callback_group

    def spin_once(self, timeout_sec: float) -> None:
        if self.ros_version == "2":
            if self._executor_error is not None:
                raise RuntimeError(
                    f"ROS2 executor stopped unexpectedly: {self._executor_error}"
                ) from self._executor_error
            # The background executor owns all ROS2 spinning. Call sites retain this
            # method as an interruptible polling wait shared with the ROS1 path.
            time.sleep(timeout_sec)
        else:
            time.sleep(timeout_sec)

    def _spin_executor(self, executor) -> None:
        try:
            executor.spin()
        except BaseException as exc:  # noqa: BLE001
            if not self._executor_stop_requested:
                self._executor_error = exc

    def _start_executor(self) -> None:
        if self.ros_version != "2" or self._executor_type is None:
            return
        self._executor_stop_requested = False
        self._executor_error = None
        # Let rclpy choose its standard worker count for the active ROS distro.
        self._executor = self._executor_type()
        self._executor.add_node(self.node)
        self._executor_thread = threading.Thread(
            target=self._spin_executor,
            args=(self._executor,),
            name=f"{self.node_name}_executor",
            daemon=True,
        )
        self._executor_thread.start()

    def _stop_executor(self) -> None:
        executor = self._executor
        thread = self._executor_thread
        if executor is None:
            return
        self._executor_stop_requested = True
        try:
            executor.shutdown(timeout_sec=5.0)
        finally:
            if thread is not None:
                thread.join(timeout=5.0)
            try:
                if self.node is not None:
                    executor.remove_node(self.node)
            except Exception:
                pass
            self._executor = None
            self._executor_thread = None

    def pause_executor(self) -> bool:
        if self.ros_version == "2":
            self._stop_executor()
            return True
        return False

    def rebuild_executor(self) -> None:
        if self.ros_version != "2":
            return
        self._stop_executor()
        self._start_executor()

    @staticmethod
    def _discard_pending_request(client: Any, future: Any) -> None:
        remove_pending_request = getattr(client, "remove_pending_request", None)
        if callable(remove_pending_request):
            try:
                remove_pending_request(future)
            except Exception:
                pass
        try:
            future.cancel()
        except Exception:
            pass

    def call_set_bool(self, service_name: str, enabled: bool, timeout: float) -> Dict[str, Any]:
        if self.ros_version == "2":
            client = self._set_bool_clients.get(service_name)
            if client is None:
                client = self.node.create_client(
                    self._set_bool_type,
                    service_name,
                    callback_group=self._control_callback_group,
                )
                self._set_bool_clients[service_name] = client
            started = time.monotonic()
            if not client.wait_for_service(timeout_sec=timeout):
                raise TimeoutError(f"service not available within {timeout:.1f}s")
            remaining = max(timeout - (time.monotonic() - started), 0.001)
            request = self._set_bool_type.Request()
            request.data = enabled
            future = client.call_async(request)
            deadline = time.monotonic() + remaining
            while not future.done() and time.monotonic() < deadline:
                self.spin_once(min(0.1, max(deadline - time.monotonic(), 0.001)))
            if not future.done():
                self._discard_pending_request(client, future)
                raise TimeoutError(f"service call timed out after {timeout:.1f}s")
            response = future.result()
            if response is None:
                raise RuntimeError("service returned no response")
            return {
                "success": bool(response.success),
                "message": str(response.message or ""),
            }

        self._rospy.wait_for_service(service_name, timeout=timeout)
        holder: Dict[str, Any] = {}

        def invoke() -> None:
            try:
                proxy = self._rospy.ServiceProxy(service_name, self._set_bool_type)
                holder["response"] = proxy(enabled)
            except BaseException as exc:  # noqa: BLE001
                holder["error"] = exc

        thread = threading.Thread(target=invoke, daemon=True)
        thread.start()
        thread.join(timeout)
        if thread.is_alive():
            raise TimeoutError(f"service call timed out after {timeout:.1f}s")
        if "error" in holder:
            raise RuntimeError(str(holder["error"]))
        response = holder["response"]
        return {
            "success": bool(response.success),
            "message": str(response.message or ""),
        }

    def prepare_profile_service(self, service, types):
        # ODM wrappers use the same service schema under their own message package.
        from rosidl_runtime_py.utilities import get_message, get_service

        package = types[0].split("/")[0]
        self._profile_interfaces[service] = (
            get_service(types[0]), get_message(f"{package}/msg/StreamProfile")
        )

    def query_profile_service(self, path, types, timeout, **kwargs):
        from rosidl_runtime_py.utilities import get_service

        if len(types) != 1:
            raise RuntimeError(f"ambiguous service types for {path}: {types}")
        client = self._profile_query_clients.get(path)
        if client is None:
            client = self.node.create_client(
                get_service(types[0]), path, callback_group=self._control_callback_group
            )
            self._profile_query_clients[path] = client
        deadline = time.monotonic() + timeout
        if not client.wait_for_service(timeout_sec=timeout):
            raise TimeoutError(f"{path} unavailable")
        future = client.call_async(client.srv_type.Request(**kwargs))
        while not future.done():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._discard_pending_request(client, future)
                raise TimeoutError(f"{path} timed out after {timeout:g}s")
            self.spin_once(min(0.05, remaining))
        response = future.result()
        if response is None or not getattr(response, "success", True):
            raise RuntimeError(f"{path}: {getattr(response, 'message', 'no response')}")
        return response

    def call_set_stream_profile(
        self,
        service_name: str,
        profiles: Sequence[StreamProfileSpec],
        timeout: float,
    ) -> Dict[str, Any]:
        if not self.enable_profile_switch:
            raise RuntimeError("stream-profile support was not initialized")
        if self.ros_version == "2":
            service_type, message_type = self._profile_interfaces[service_name]
            request = service_type.Request()
        else:
            message_type = self._stream_profile_message_type
            request = self._set_stream_profile_request_type()
        for profile in profiles:
            message = message_type()
            message.stream_name = profile.stream
            message.width = profile.width
            message.height = profile.height
            message.fps = profile.fps
            message.format = profile.format
            request.profiles.append(message)

        if self.ros_version == "2":
            client = self._set_stream_profile_clients.get(service_name)
            if client is None:
                client = self.node.create_client(
                    service_type,
                    service_name,
                    callback_group=self._control_callback_group,
                )
                self._set_stream_profile_clients[service_name] = client
            started = time.monotonic()
            if not client.wait_for_service(timeout_sec=timeout):
                raise TimeoutError(f"service not available within {timeout:.1f}s")
            remaining = max(timeout - (time.monotonic() - started), 0.001)
            future = client.call_async(request)
            deadline = time.monotonic() + remaining
            while not future.done() and time.monotonic() < deadline:
                self.spin_once(min(0.1, max(deadline - time.monotonic(), 0.001)))
            if not future.done():
                self._discard_pending_request(client, future)
                raise TimeoutError(f"service call timed out after {timeout:.1f}s")
            response = future.result()
            if response is None:
                raise RuntimeError("service returned no response")
            return {
                "success": bool(response.success),
                "message": str(response.message or ""),
            }

        self._rospy.wait_for_service(service_name, timeout=timeout)
        holder: Dict[str, Any] = {}

        def invoke() -> None:
            try:
                proxy = self._rospy.ServiceProxy(service_name, self._set_stream_profile_type)
                holder["response"] = proxy(request)
            except BaseException as exc:  # noqa: BLE001
                holder["error"] = exc

        thread = threading.Thread(target=invoke, daemon=True)
        thread.start()
        thread.join(timeout)
        if thread.is_alive():
            raise TimeoutError(f"service call timed out after {timeout:.1f}s")
        if "error" in holder:
            raise RuntimeError(str(holder["error"]))
        response = holder["response"]
        return {
            "success": bool(response.success),
            "message": str(response.message or ""),
        }

    def __exit__(self, exc_type, exc, tb) -> None:
        if self.ros_version == "2":
            self._stop_executor()
        for subscription in list(self.subscriptions):
            try:
                self.destroy_subscription(subscription)
            except Exception:
                pass
        self._camera_callback_groups.clear()
        if self.ros_version == "2":
            for client in [
                *self._set_bool_clients.values(),
                *self._set_stream_profile_clients.values(),
                *self._profile_query_clients.values(),
            ]:
                try:
                    self.node.destroy_client(client)
                except Exception:
                    pass
            self._set_bool_clients.clear()
            self._set_stream_profile_clients.clear()
            self._profile_query_clients.clear()
            try:
                if self.node is not None:
                    self.node.destroy_node()
            except Exception:
                pass
            try:
                if self._rclpy.ok():
                    self._rclpy.shutdown()
            except Exception:
                pass


def _target_sort_key(target: StreamTarget) -> Tuple[str, str, str]:
    return target.camera_namespace, target.stream, target.topic


def evaluate_discovery(
    topic_types: Dict[str, List[str]],
    service_types: Dict[str, List[str]],
) -> Tuple[List[StreamTarget], List[Dict[str, str]]]:
    targets: List[StreamTarget] = []
    skipped: List[Dict[str, str]] = []
    for topic, types in sorted(topic_types.items()):
        if is_hidden_topic(topic):
            continue
        if not is_raw_image_type(types):
            continue
        try:
            target = stream_target_from_topic(topic)
        except ValueError as exc:
            skipped.append({"topic": topic, "reason": str(exc)})
            continue
        advertised_types = service_types.get(target.service, [])
        if not advertised_types:
            skipped.append(
                {"topic": topic, "reason": f"toggle service not advertised: {target.service}"}
            )
            continue
        if not is_set_bool_type(advertised_types):
            skipped.append(
                {
                    "topic": topic,
                    "reason": (
                        f"toggle service has incompatible type: {target.service} "
                        f"({', '.join(advertised_types)})"
                    ),
                }
            )
            continue
        targets.append(target)
    return sorted(set(targets), key=_target_sort_key), skipped


def evaluate_explicit_targets(
    explicit_topics: Sequence[str],
    topic_types: Dict[str, List[str]],
    service_types: Dict[str, List[str]],
) -> Tuple[List[StreamTarget], List[str]]:
    targets: List[StreamTarget] = []
    errors: List[str] = []
    for topic in explicit_topics:
        try:
            target = stream_target_from_topic(topic)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        types = topic_types.get(target.topic, [])
        if not types:
            errors.append(f"image topic not advertised: {target.topic}")
            continue
        if not is_raw_image_type(types):
            errors.append(
                f"image topic is not sensor_msgs/Image: {target.topic} ({', '.join(types)})"
            )
            continue
        service_types_for_target = service_types.get(target.service, [])
        if not service_types_for_target:
            errors.append(f"toggle service not advertised: {target.service}")
            continue
        if not is_set_bool_type(service_types_for_target):
            errors.append(
                f"toggle service is not std_srvs/SetBool: {target.service} "
                f"({', '.join(service_types_for_target)})"
            )
            continue
        targets.append(target)
    return sorted(set(targets), key=_target_sort_key), errors


def discover_stream_targets(
    *,
    session: LaunchSession,
    harness: RosHarness,
    explicit_topics: Sequence[str],
    timeout: float,
    settle_seconds: float,
) -> Tuple[List[StreamTarget], List[Dict[str, str]]]:
    deadline = time.monotonic() + timeout
    last_signature: Tuple[Tuple[str, str], ...] = ()
    settled_since: Optional[float] = None
    last_targets: List[StreamTarget] = []
    last_skipped: List[Dict[str, str]] = []
    last_explicit_errors: List[str] = []
    while time.monotonic() < deadline:
        session.assert_running()
        harness.spin_once(0.1)
        topic_types = harness.get_topic_names_and_types()
        service_types = harness.get_service_names_and_types()
        if explicit_topics:
            targets, errors = evaluate_explicit_targets(
                explicit_topics, topic_types, service_types
            )
            last_explicit_errors = errors
            if not errors and len(targets) == len(set(explicit_topics)):
                return targets, []
            continue
        targets, skipped = evaluate_discovery(topic_types, service_types)
        last_targets, last_skipped = targets, skipped
        signature = tuple((target.topic, target.service) for target in targets)
        if signature and signature != last_signature:
            last_signature = signature
            settled_since = time.monotonic()
        elif signature and settled_since is not None:
            if time.monotonic() - settled_since >= settle_seconds:
                break
    if explicit_topics:
        detail = "; ".join(last_explicit_errors) or "targets did not become ready"
        raise RuntimeError(f"explicit stream preflight failed within {timeout:.1f}s: {detail}")
    if last_targets:
        excluded = inactive_depth_images(
            harness, [target.topic for target in last_targets], one_per_stream=True
        )
        last_skipped.extend(
            {"topic": topic, "reason": reason} for topic, reason in excluded.items()
        )
        return [target for target in last_targets if target.topic not in excluded], last_skipped
    raise RuntimeError(
        f"no toggle-capable sensor_msgs/Image streams discovered within {timeout:.1f}s"
    )


def _valid_image(message: Any) -> bool:
    return (
        int(getattr(message, "width", 0) or 0) > 0
        and int(getattr(message, "height", 0) or 0) > 0
        and len(getattr(message, "data", b"") or b"") > 0
    )


def _header_stamp_seconds(message: Any) -> Optional[float]:
    header = getattr(message, "header", None)
    stamp = getattr(header, "stamp", None)
    if stamp is None:
        return None
    try:
        seconds = float(getattr(stamp, "sec", 0) or 0)
        nanoseconds = float(getattr(stamp, "nanosec", 0) or 0)
    except (TypeError, ValueError):
        return None
    value = seconds + nanoseconds / 1_000_000_000.0
    return value if value > 0.0 else None


class StreamMonitor:
    def __init__(self, harness: RosHarness, topics: Sequence[str], diagnostics=None) -> None:
        self.diagnostics = diagnostics
        self.harness = harness
        self.topics = list(topics)
        self.lock = threading.Lock()
        self._capture_buffers: Optional[Dict[str, List[Any]]] = None
        self._capture_count = 0
        self._capture_skip_frames = 0
        self._capture_skipped: Dict[str, int] = {}
        now = self.receive_start = time.monotonic()
        self.state: Dict[str, Dict[str, Any]] = {
            topic: {
                "message_count": 0,
                "last_message_at": None,
                "latest_message": None,
                "width": 0,
                "height": 0,
                "encoding": "",
                "data_size": 0,
                "arrivals": deque(maxlen=4096),
                "invalid_images": 0,
                "window_started_at": now,
                "window_first_message_at": None,
                "window_last_message_at": None,
                "window_max_gap_seconds": 0.0,
                "window_first_header_stamp": None,
                "window_last_header_stamp": None,
                "window_header_max_gap_seconds": 0.0,
                "window_header_message_count": 0,
                "window_message_count": 0,
                "stable_window_reset_count": 0,
                "last_exceeded_gap_seconds": None,
                "last_source_age_seconds": None,
                "window_max_source_age_seconds": 0.0,
            }
            for topic in self.topics
        }
        self._subscriptions_by_topic = {
            topic: self._create_subscription(topic) for topic in self.topics
        }
        self.subscriptions = [
            self._subscriptions_by_topic[topic] for topic in self.topics
        ]

    def _create_subscription(self, topic: str):
        return self.harness.create_image_subscription(
            topic, lambda message, name=topic: self._on_message(name, message)
        )

    def recreate_subscriptions(self, topics: Sequence[str]) -> str:
        selected = set(topics)
        unknown = selected.difference(self.topics)
        if unknown:
            raise ValueError(
                "cannot recreate subscriptions for unknown topics: "
                + ", ".join(sorted(unknown))
            )
        pause_executor = getattr(self.harness, "pause_executor", None)
        rebuild_executor = getattr(self.harness, "rebuild_executor", None)
        executor_paused = False
        if callable(pause_executor) and callable(rebuild_executor):
            executor_paused = bool(pause_executor())
        try:
            for topic in self.topics:
                if topic not in selected:
                    continue
                old_subscription = self._subscriptions_by_topic[topic]
                self.harness.destroy_subscription(old_subscription)
                self._subscriptions_by_topic[topic] = self._create_subscription(topic)
        finally:
            if executor_paused:
                rebuild_executor()
        recovery_scope = (
            "subscriptions-and-executor" if executor_paused else "subscriptions"
        )
        self.subscriptions = [
            self._subscriptions_by_topic[topic] for topic in self.topics
        ]
        self.reset_window()
        return recovery_scope

    def _on_message(self, topic: str, message: Any) -> None:
        if not _valid_image(message):
            with self.lock:
                self.state[topic]["invalid_images"] += 1
            return
        now = time.monotonic()
        wall_now = time.time()
        header_stamp = _header_stamp_seconds(message)
        with self.lock:
            item = self.state[topic]
            item["arrivals"].append(now)
            previous = item["window_last_message_at"]
            if previous is not None:
                item["window_max_gap_seconds"] = max(
                    item["window_max_gap_seconds"], now - previous
                )
            if item["window_first_message_at"] is None:
                item["window_first_message_at"] = now
            previous_header_stamp = item["window_last_header_stamp"]
            if header_stamp is not None:
                if item["window_first_header_stamp"] is None:
                    item["window_first_header_stamp"] = header_stamp
                if (
                    previous_header_stamp is not None
                    and header_stamp >= previous_header_stamp
                ):
                    item["window_header_max_gap_seconds"] = max(
                        item["window_header_max_gap_seconds"],
                        header_stamp - previous_header_stamp,
                    )
                item["window_last_header_stamp"] = header_stamp
                item["window_header_message_count"] += 1
                source_age = max(0.0, wall_now - header_stamp)
                item["last_source_age_seconds"] = source_age
                item["window_max_source_age_seconds"] = max(
                    item["window_max_source_age_seconds"], source_age
                )
            item["window_last_message_at"] = now
            item["window_message_count"] += 1
            item["message_count"] += 1
            item["last_message_at"] = now
            item["latest_message"] = message
            if self._capture_buffers is not None and topic in self._capture_buffers:
                capture_buffer = self._capture_buffers[topic]
                if self._capture_skipped[topic] < self._capture_skip_frames:
                    self._capture_skipped[topic] += 1
                elif len(capture_buffer) < self._capture_count:
                    capture_buffer.append(message)
            item["width"] = int(getattr(message, "width", 0) or 0)
            item["height"] = int(getattr(message, "height", 0) or 0)
            item["encoding"] = str(getattr(message, "encoding", "") or "")
            item["data_size"] = len(getattr(message, "data", b"") or b"")

    def reset_window(self) -> None:
        if self.diagnostics is not None:
            self.diagnostics.begin_window()
        now = time.monotonic()
        with self.lock:
            self.receive_start = now
            for item in self.state.values():
                item["arrivals"].clear()
                item["invalid_images"] = 0
                item["window_started_at"] = now
                item["window_first_message_at"] = None
                item["window_last_message_at"] = None
                item["window_max_gap_seconds"] = 0.0
                item["window_first_header_stamp"] = None
                item["window_last_header_stamp"] = None
                item["window_header_max_gap_seconds"] = 0.0
                item["window_header_message_count"] = 0
                item["window_message_count"] = 0
                item["stable_window_reset_count"] = 0
                item["last_exceeded_gap_seconds"] = None
                item["last_source_age_seconds"] = None
                item["window_max_source_age_seconds"] = 0.0

    def topic_is_quiet(self, topic: str, quiet_seconds: float) -> bool:
        now = time.monotonic()
        with self.lock:
            item = self.state[topic]
            reference = item["window_last_message_at"] or item["window_started_at"]
            return now - reference >= quiet_seconds

    def topics_are_stable(
        self, topics: Sequence[str], stable_seconds: float, max_gap_seconds: float
    ) -> bool:
        if not topics:
            return True
        now = time.monotonic()
        with self.lock:
            recovering = False
            for topic in topics:
                item = self.state[topic]
                first = item["window_first_message_at"]
                last = item["window_last_message_at"]
                if first is None or last is None:
                    recovering = True
                    continue
                stale = now - last > max_gap_seconds
                gap_exceeded = item["window_max_gap_seconds"] > max_gap_seconds
                if stale or gap_exceeded:
                    # A timeout is the outer limit for finding a stable period. Discard
                    # only the interrupted candidate window so later steady frames can
                    # still satisfy the check before that timeout expires.
                    item["window_started_at"] = now
                    item["stable_window_reset_count"] += 1
                    item["last_exceeded_gap_seconds"] = max(
                        now - last if stale else 0.0,
                        item["window_max_gap_seconds"],
                    )
                    item["window_max_gap_seconds"] = 0.0
                    last_header_stamp = item["window_last_header_stamp"]
                    item["window_header_max_gap_seconds"] = 0.0
                    item["window_max_source_age_seconds"] = (
                        float(item["last_source_age_seconds"] or 0.0)
                    )
                    if stale:
                        item["window_first_message_at"] = None
                        item["window_last_message_at"] = None
                        item["window_first_header_stamp"] = None
                        item["window_last_header_stamp"] = None
                        item["window_header_message_count"] = 0
                        item["window_message_count"] = 0
                    else:
                        item["window_first_message_at"] = last
                        item["window_first_header_stamp"] = last_header_stamp
                        item["window_header_message_count"] = (
                            1 if last_header_stamp is not None else 0
                        )
                        item["window_message_count"] = 1
                    recovering = True
                    continue
                if now - first < stable_seconds:
                    recovering = True
            if recovering:
                return False
        return True

    def latest(self, topic: str) -> Tuple[int, Any]:
        with self.lock:
            item = self.state[topic]
            return int(item["message_count"]), item["latest_message"]

    def begin_capture(
        self, topics: Sequence[str], count: int, skip_frames: int = 0
    ) -> None:
        selected = set(topics)
        unknown = selected.difference(self.topics)
        if unknown:
            raise ValueError(
                "cannot capture unknown topics: " + ", ".join(sorted(unknown))
            )
        with self.lock:
            if self._capture_buffers is not None:
                raise RuntimeError("an image capture is already active")
            self._capture_count = max(int(count), 0)
            self._capture_skip_frames = max(int(skip_frames), 0)
            self._capture_buffers = {topic: [] for topic in selected}
            self._capture_skipped = {topic: 0 for topic in selected}

    def capture_ready(self) -> bool:
        with self.lock:
            return self._capture_buffers is not None and all(
                len(messages) >= self._capture_count
                for messages in self._capture_buffers.values()
            )

    def take_capture(self) -> Dict[str, List[Any]]:
        with self.lock:
            if self._capture_buffers is None:
                raise RuntimeError("no image capture is active")
            if not all(
                len(messages) >= self._capture_count
                for messages in self._capture_buffers.values()
            ):
                raise RuntimeError("image capture is not complete")
            captured = {
                topic: list(messages)
                for topic, messages in self._capture_buffers.items()
            }
            self._capture_buffers = None
            self._capture_count = 0
            self._capture_skip_frames = 0
            self._capture_skipped = {}
            return captured

    def cancel_capture(self) -> None:
        with self.lock:
            self._capture_buffers = None
            self._capture_count = 0
            self._capture_skip_frames = 0
            self._capture_skipped = {}

    def _recent_rate(self, arrivals, now):
        start = max(self.receive_start, now - WINDOW_SECONDS)
        if now <= start:
            return None
        return sum(start <= t <= now for t in arrivals) / (now - start)

    def snapshot(self, topics: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
        selected = list(topics) if topics is not None else self.topics
        now = time.monotonic()
        rows = []
        with self.lock:
            for topic in selected:
                item = self.state[topic]
                first = item["window_first_message_at"]
                last = item["window_last_message_at"]
                duration = (
                    last - first
                    if first is not None and last is not None and last > first
                    else 0.0
                )
                first_header_stamp = item["window_first_header_stamp"]
                last_header_stamp = item["window_last_header_stamp"]
                header_duration = (
                    last_header_stamp - first_header_stamp
                    if first_header_stamp is not None
                    and last_header_stamp is not None
                    and last_header_stamp > first_header_stamp
                    else 0.0
                )
                rows.append(
                    {
                        "topic": topic,
                        "message_count": item["message_count"],
                        "window_message_count": item["window_message_count"],
                        "invalid_images": item["invalid_images"],
                        # Independent of candidate stability resets on long gaps.
                        "recent_receive_fps": self._recent_rate(item["arrivals"], now),
                        "seconds_since_last_message": (
                            now - item["last_message_at"]
                            if item["last_message_at"] is not None
                            else None
                        ),
                        "window_stable_seconds": (
                            now - item["window_first_message_at"]
                            if item["window_first_message_at"] is not None
                            else 0.0
                        ),
                        "window_max_gap_seconds": item["window_max_gap_seconds"],
                        "window_receive_max_gap_seconds": item[
                            "window_max_gap_seconds"
                        ],
                        "window_header_max_gap_seconds": item[
                            "window_header_max_gap_seconds"
                        ],
                        "window_receive_fps": (
                            (item["window_message_count"] - 1) / duration
                            if duration > 0.0 and item["window_message_count"] > 1
                            else 0.0
                        ),
                        "window_header_fps": (
                            (item["window_header_message_count"] - 1)
                            / header_duration
                            if header_duration > 0.0
                            and item["window_header_message_count"] > 1
                            else 0.0
                        ),
                        "stable_window_reset_count": item[
                            "stable_window_reset_count"
                        ],
                        "last_exceeded_gap_seconds": item[
                            "last_exceeded_gap_seconds"
                        ],
                        "last_source_age_seconds": item[
                            "last_source_age_seconds"
                        ],
                        "window_max_source_age_seconds": item[
                            "window_max_source_age_seconds"
                        ],
                        "width": item["width"],
                        "height": item["height"],
                        "encoding": item["encoding"],
                        "data_size": item["data_size"],
                    }
                )
        return rows

    def close(self) -> None:
        self.cancel_capture()
        for subscription in list(self.subscriptions):
            self.harness.destroy_subscription(subscription)
        self.subscriptions = []
        self._subscriptions_by_topic = {}


class StreamVerificationError(RuntimeError):
    def __init__(self, message: str, details: Dict[str, Any]) -> None:
        super().__init__(message)
        self.details = details
        self.observed_at = time.time()


class ImageSaveError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        saved: Sequence[Dict[str, Any]],
        failures: Sequence[Dict[str, str]],
    ) -> None:
        super().__init__(message)
        self.saved = list(saved)
        self.failures = list(failures)


def wait_for_initial_stability(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: StreamMonitor,
    stable_seconds: float,
    max_gap_seconds: float,
    timeout: float,
) -> List[Dict[str, Any]]:
    monitor.reset_window()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        session.assert_running()
        harness.spin_once(0.1)
        if monitor.topics_are_stable(monitor.topics, stable_seconds, max_gap_seconds):
            return monitor.snapshot()
    raise StreamVerificationError(
        f"baseline image streams were not stable within {timeout:.1f}s",
        {"elapsed_seconds": timeout, "topics": monitor.snapshot()},
    )


def wait_for_disabled_state(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: StreamMonitor,
    target_topic: str,
    stop_stable_seconds: float,
    stable_seconds: float,
    max_gap_seconds: float,
    timeout: float,
) -> Dict[str, Any]:
    # The unaligned SW D2C image follows the same physical depth toggle.
    disabled = {target_topic}
    if target_topic.endswith("/depth/image_raw"):
        disabled.update(t for t in monitor.topics if t == target_topic.rsplit("/", 1)[0] + "/image_unaligned")
    other_topics = [topic for topic in monitor.topics if topic not in disabled]
    started = time.monotonic()
    deadline = started + timeout
    while time.monotonic() < deadline:
        session.assert_running()
        harness.spin_once(0.1)
        target_quiet = all(monitor.topic_is_quiet(t, stop_stable_seconds) for t in disabled)
        others_stable = monitor.topics_are_stable(
            other_topics, stable_seconds, max_gap_seconds
        )
        if target_quiet and others_stable:
            return {
                "elapsed_seconds": time.monotonic() - started,
                "target_quiet": True,
                "other_streams_stable": True,
                "topics": monitor.snapshot(),
            }
    raise StreamVerificationError(
        f"disabled-state verification timed out after {timeout:.1f}s for {target_topic}",
        {
            "elapsed_seconds": time.monotonic() - started,
            "disabled_target_topic": target_topic,
            "disabled_topics": sorted(disabled),
            "quiet_topics": sorted(t for t in disabled if monitor.topic_is_quiet(t, stop_stable_seconds)),
            "target_quiet": all(monitor.topic_is_quiet(t, stop_stable_seconds) for t in disabled),
            "other_streams_stable": monitor.topics_are_stable(
                other_topics, stable_seconds, max_gap_seconds
            ),
            "topics": monitor.snapshot(),
        },
    )


def wait_for_all_disabled_state(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: StreamMonitor,
    stop_stable_seconds: float,
    timeout: float,
) -> Dict[str, Any]:
    started = time.monotonic()
    deadline = started + timeout
    while time.monotonic() < deadline:
        session.assert_running()
        harness.spin_once(0.1)
        quiet_topics = [
            topic
            for topic in monitor.topics
            if monitor.topic_is_quiet(topic, stop_stable_seconds)
        ]
        if len(quiet_topics) == len(monitor.topics):
            return {
                "elapsed_seconds": time.monotonic() - started,
                "all_streams_quiet": True,
                "topics": monitor.snapshot(),
            }
    quiet_topics = [
        topic
        for topic in monitor.topics
        if monitor.topic_is_quiet(topic, stop_stable_seconds)
    ]
    raise StreamVerificationError(
        f"all-stream disabled-state verification timed out after {timeout:.1f}s",
        {
            "elapsed_seconds": time.monotonic() - started,
            "all_streams_quiet": len(quiet_topics) == len(monitor.topics),
            "quiet_topics": quiet_topics,
            "topics": monitor.snapshot(),
        },
    )


def wait_for_enabled_state(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: StreamMonitor,
    stable_seconds: float,
    max_gap_seconds: float,
    timeout: float,
) -> Dict[str, Any]:
    started = time.monotonic()
    deadline = started + timeout
    while time.monotonic() < deadline:
        session.assert_running()
        harness.spin_once(0.1)
        if monitor.topics_are_stable(monitor.topics, stable_seconds, max_gap_seconds):
            return {
                "elapsed_seconds": time.monotonic() - started,
                "all_streams_stable": True,
                "topics": monitor.snapshot(),
            }
    raise StreamVerificationError(
        f"enabled-state verification timed out after {timeout:.1f}s",
        {
            "elapsed_seconds": time.monotonic() - started,
            "all_streams_stable": monitor.topics_are_stable(
                monitor.topics, stable_seconds, max_gap_seconds
            ),
            "topics": monitor.snapshot(),
        },
    )


def stalled_topics_from_verification(error: StreamVerificationError) -> List[str]:
    return sorted(
        str(row.get("topic", ""))
        for row in error.details.get("topics", [])
        if row.get("topic") and int(row.get("window_message_count", 0) or 0) == 0
    )


def wait_for_enabled_state_with_subscription_recovery(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: StreamMonitor,
    stable_seconds: float,
    max_gap_seconds: float,
    timeout: float,
    cycle_index: int,
    operation_label: str,
    warnings: List[Dict[str, Any]],
    emit: StatusLogger,
) -> Dict[str, Any]:
    def verify():
        return wait_for_enabled_state(
            session=session, harness=harness, monitor=monitor,
            stable_seconds=stable_seconds, max_gap_seconds=max_gap_seconds, timeout=timeout,
        )

    state, recovery = verify_with_recovery(
        verify, monitor, cycle_index, warnings, emit, operation=operation_label
    )
    state["subscription_recovery"] = recovery
    return state


def verify_with_recovery(verify, monitor, cycle, warnings, emit, **context):
    monitor.reset_window()
    try:
        return verify(), {"attempted": False, "topics": []}
    except StreamVerificationError as first_error:
        topics = stalled_topics_from_verification(first_error)
        if not topics:
            raise
        recovery = {"attempted": True, "topics": topics, "initial_failure": first_error.details}

    label = f"Cycle={cycle}"
    if len(topics) == 1 and topics[0].endswith("/image_raw"):
        name, stream, _ = topics[0].rsplit("/", 2)
        label += f" Camera={name.strip('/').replace('/', '_')} Stream={stream}"
    else:
        label += f" Topics={','.join(topics)}"
    if context.get("profile_set"):
        label += f" Profile={context['profile_set']}"
    warning = {
        "cycle": cycle, "topics": topics, "action": "recreate-stream-subscriptions",
        "message": f"[WARN] {label} No frames received. Resubscribing.", **context,
    }
    warnings.append(warning)
    emit(warning["message"], event="warning", cycle=cycle, topics=topics)
    recovery["scope"] = monitor.recreate_subscriptions(topics) or "subscriptions"
    try:
        state = verify()
    except StreamVerificationError as retry_error:
        recovery["outcome"] = warning["outcome"] = "failed"
        warning["outcome_message"] = f"{label} Verification failed after resubscribing."
        retry_error.details["subscription_recovery"] = recovery
        # The operation reports the actual failure once, including the retry outcome.
        raise
    recovery["outcome"] = warning["outcome"] = "recovered"
    warning["outcome_message"] = f"[RECOVERED] {label} Frames resumed."
    emit(warning["outcome_message"], cycle=cycle, topics=topics, outcome="recovered")
    return state, recovery


def expected_ros_encodings(spec: StreamProfileSpec) -> Tuple[str, ...]:
    stream_format = spec.format.upper()
    if not stream_format or stream_format == "ANY":
        return ()
    is_depth = spec.stream == "depth"
    is_ir = spec.stream in {"ir", "left_ir", "right_ir"}
    if stream_format in {"Y8", "GRAY"}:
        return ("8uc1",) if is_depth else ("mono8",)
    if stream_format in {"Y10", "Y11", "Y12", "Y14", "Y16", "Z16", "RW16"}:
        return ("16uc1",) if is_depth else ("mono16",)
    if stream_format in {"MJPG", "MJPEG"}:
        return ("mono8",) if is_ir else ("rgb8",)
    if stream_format == "BGR":
        return ("bgr8",)
    if stream_format in {"RGB", "RGB888"}:
        return ("rgb8",)
    if stream_format == "BGRA":
        return ("bgra8",)
    if stream_format == "RGBA":
        return ("rgba8",)
    if stream_format in {"YUYV", "YUYV2", "UYVY", "I420", "NV12", "NV21"}:
        return ("rgb8",)
    return ()


def evaluate_profile_state(
    specs: Sequence[StreamProfileSpec],
    snapshot: Sequence[Dict[str, Any]],
    profiles=None,
) -> Dict[str, Any]:
    rows_by_topic = {str(row.get("topic", "")): row for row in snapshot}
    checks = []
    for spec in specs:
        row = rows_by_topic.get(spec.topic, {})
        actual_width = int(row.get("width", 0) or 0)
        actual_height = int(row.get("height", 0) or 0)
        actual_encoding = str(row.get("encoding", "") or "").lower()
        image_size = (actual_width, actual_height)
        active = (profiles or {}).get(spec.topic)
        if active:
            actual_width, actual_height = active.width, active.height
        resolution_match = (actual_width, actual_height) == (spec.width, spec.height)
        image_match = min(image_size) > 0 and (
            (active and active.aligned) or image_size == (spec.width, spec.height)
        )
        fps_match = active is None or active.fps == spec.fps
        format_match = active is None or spec.format in ("", "ANY") or (
            canonical_format(active.format) == canonical_format(spec.format)
        )
        checks.append(
            {
                "topic": spec.topic,
                "stream": spec.stream,
                "expected_width": spec.width,
                "expected_height": spec.height,
                "expected_fps": spec.fps,
                "expected_format": spec.format,
                "actual_width": actual_width,
                "actual_height": actual_height,
                "actual_encoding": actual_encoding,
                "profile_source": active.source if active else "IMAGE",
                "image_width": image_size[0],
                "image_height": image_size[1],
                "image_match": image_match,
                "resolution_match": resolution_match,
                # SDK stream formats do not always map one-to-one to the ROS image
                # encoding because the driver may publish the native pixels or a
                # converted image. Keep both values for diagnostics without using
                # them as a profile-verification condition.
                "format_encoding_checked": False,
                "passed": resolution_match and image_match and fps_match and format_match,
            }
        )
        if active:
            checks[-1].update(actual_fps=active.fps, actual_format=active.format,
                              fps_match=fps_match, format_match=format_match)
    return {
        "all_profiles_match": bool(checks) and all(item["passed"] for item in checks),
        "profiles": checks,
    }


def wait_for_profile_state(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: StreamMonitor,
    specs: Sequence[StreamProfileSpec],
    stable_seconds: float,
    max_gap_seconds: float,
    timeout: float,
    profile_reader=None,
) -> Dict[str, Any]:
    profiles = profile_reader.read(specs) if profile_reader else {}
    started = time.monotonic()
    deadline = started + timeout
    while time.monotonic() < deadline:
        session.assert_running()
        harness.spin_once(0.1)
        if not monitor.topics_are_stable(
            monitor.topics, stable_seconds, max_gap_seconds
        ):
            continue
        snapshot = monitor.snapshot()
        last_state = evaluate_profile_state(specs, snapshot, profiles)
        if last_state["all_profiles_match"]:
            return {
                "elapsed_seconds": time.monotonic() - started,
                **last_state,
                "topics": snapshot,
            }
    snapshot = monitor.snapshot()
    raise StreamVerificationError(
        f"stream-profile verification timed out after {timeout:.1f}s",
        {
            "elapsed_seconds": time.monotonic() - started,
            **evaluate_profile_state(specs, snapshot, profiles),
            "topics": snapshot,
        },
    )


def verify_profile_snapshot(
    specs: Sequence[StreamProfileSpec],
    snapshot: Sequence[Dict[str, Any]],
    profile_reader=None,
) -> Dict[str, Any]:
    profiles = profile_reader.read(specs) if profile_reader else {}
    state = evaluate_profile_state(specs, snapshot, profiles)
    if not state["all_profiles_match"]:
        raise StreamVerificationError(
            "stream profile changed or did not recover after toggle",
            {**state, "topics": list(snapshot)},
        )
    return state


class ProfileCallError(RuntimeError):
    def __init__(self, message, attempts, *, service):
        self.service = service
        self.topic = ""
        super().__init__(message)
        self.attempts = attempts


def call_profile_with_retry(
    *,
    session: LaunchSession,
    harness: RosHarness,
    group: StreamProfileGroup,
    timeout: float,
    retry_delay: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Dict[str, Any]:
    attempts = []
    for attempt_index in (1, 2):
        session.assert_running()
        started = time.monotonic()
        try:
            response = harness.call_set_stream_profile(
                group.service, group.profiles, timeout
            )
            success = bool(response.get("success"))
            message = str(response.get("message", ""))
            error = "" if success else (message or "service returned success=false")
        except Exception as exc:  # noqa: BLE001
            success = False
            message = ""
            error = str(exc)
        attempts.append(
            {
                "attempt": attempt_index,
                "success": success,
                "message": message,
                "error": error,
                "elapsed_seconds": time.monotonic() - started,
            }
        )
        had_timeout = any("timed out" in item["error"].lower() for item in attempts)
        already_active_after_timeout = (
            attempt_index > 1
            and had_timeout
            and not success
            and message.strip().lower() == PROFILE_ALREADY_ACTIVE_MESSAGE
        )
        if success or already_active_after_timeout:
            return {
                "success": True,
                "retried": attempt_index > 1,
                "had_timeout": had_timeout,
                "recovered_as_already_active": already_active_after_timeout,
                "attempts": attempts,
            }
        if attempt_index == 1:
            sleep(retry_delay)
    raise ProfileCallError(
        f"failed to set stream profiles for {group.camera_namespace} after 2 service "
        f"attempts: {attempts[-1]['error']}",
        attempts, service=group.service,
    )


def request_profile_groups(groups, label, cycle_index, session, harness, service_timeout,
                           retry_delay, warnings, emit, service_results):
    for group in groups:
        call = call_profile_with_retry(
            session=session,
            harness=harness,
            group=group,
            timeout=service_timeout,
            retry_delay=retry_delay,
        )
        call["camera_namespace"] = group.camera_namespace
        call["service"] = group.service
        service_results.append(call)
        if call["retried"]:
            outcome = ("Retry confirmed active profile" if call.get("recovered_as_already_active")
                       else "Retry succeeded")
            warning_message = (
                f"[WARN] Cycle={cycle_index} Service={group.service} Profile={label} {outcome}"
            )
            warning = {
                "cycle": cycle_index,
                "camera_namespace": group.camera_namespace,
                "action": "set-stream-profile",
                "profile_set": label,
                "reason": "service-timeout" if call.get("had_timeout") else "service-retry",
                "recovered_as_already_active": bool(
                    call.get("recovered_as_already_active")
                ),
                "message": warning_message,
            }
            warnings.append(warning)
            emit(warning["message"])


def apply_profile_set(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: StreamMonitor,
    groups: Sequence[StreamProfileGroup],
    specs: Sequence[StreamProfileSpec],
    label: str,
    cycle_index: int,
    service_timeout: float,
    retry_delay: float,
    stable_seconds: float,
    max_gap_seconds: float,
    stream_timeout: float,
    warnings: List[Dict[str, Any]],
    emit: StatusLogger,
    profile_reader=None,
) -> Dict[str, Any]:
    service_results = []
    request_profile_groups(groups, label, cycle_index, session, harness, service_timeout,
                           retry_delay, warnings, emit, service_results)

    def verify():
        return wait_for_profile_state(
            session=session, harness=harness, monitor=monitor, specs=specs,
            stable_seconds=stable_seconds, max_gap_seconds=max_gap_seconds,
            timeout=stream_timeout, profile_reader=profile_reader,
        )

    state, subscription_recovery = verify_with_recovery(
        verify, monitor, cycle_index, warnings, emit, profile_set=label
    )
    return {
        "profile_set": label,
        "services": service_results,
        "verification": state,
        "subscription_recovery": subscription_recovery,
    }


class ToggleCallError(RuntimeError):
    def __init__(self, message, *, enabled, attempts, service, topic):
        self.service = service
        self.topic = topic
        super().__init__(message)
        self.enabled = enabled
        self.attempts = attempts


def build_imu_targets(targets, service_types, imu_topics):
    controls = {}
    for target in targets:
        namespace = target.camera_namespace
        if namespace in controls:
            continue
        service = f"{namespace}/set_imu_enable"
        if not is_set_bool_type(service_types.get(service, [])):
            raise RuntimeError(f"IMU first requires a std_srvs/SetBool service at {service}")
        if not any(topic.rsplit("/", 2)[0] == namespace for topic in imu_topics):
            raise RuntimeError(f"IMU first requires an IMU topic for {namespace}")
        controls[namespace] = StreamTarget(service, namespace, target.camera_name, "imu", service)
    return controls


def toggle_imus(controls, enabled, operation, session, harness, config, emit):
    action = "enable" if enabled else "disable"
    for control in controls:
        emit(f"{action} IMU via {control.service}")
        record = {"service": control.service, "enabled": enabled}
        operation.setdefault("imu_services", []).append(record)
        try:
            record.update(call_toggle_with_retry(
                session=session, harness=harness, target=control, enabled=enabled,
                timeout=config["service_timeout"], retry_delay=config["service_retry_delay"],
            ))
        except ToggleCallError as exc:
            record.update(success=False, attempts=exc.attempts)
            raise


def select_live_profiles(groups, label, operation, config):
    # The driver restarts the pipeline for each live profile request.
    topic = operation.get("topic")
    specs = []
    requests = []
    for group in groups:
        selected = tuple(s for s in group.profiles if topic is None or s.topic == topic)
        if not selected:
            continue
        specs.extend(selected)
        if topic and selected[0] in config["profile_sets"]["B" if label == "A" else "A"]:
            continue  # This topic is identical in both sets.
        requests.append(replace(group, profiles=selected))
    return requests, tuple(specs)


def switch_live_profiles(groups, active, cycle, operation, imu_controls, config,
                         session, harness, monitor, warnings, emit):
    switch = cycle["profile_switch"]
    label = switch["profile_set"]
    requests, specs = select_live_profiles(groups, label, operation, config)
    if not specs:
        return active
    active += specs
    if requests:
        # Record this pause separately so it cannot mask a failed second stop.
        phase = operation["profile_imu"] = {}
        controls = [imu_controls[group.camera_namespace] for group in requests]
        try:
            toggle_imus(controls, False, phase, session, harness, config, emit)
            emit(f"cycle {cycle['cycle']}: request live profile {label}")
            request_profile_groups(
                requests, label, cycle["cycle"], session, harness,
                config["service_timeout"], config["service_retry_delay"],
                warnings, emit, switch["services"],
            )
            toggle_imus(controls, True, phase, session, harness, config, emit)
        except BaseException:
            recover_stopped_streams(phase, [], imu_controls, session, harness, config, emit)
            raise
    emit(f"cycle {cycle['cycle']}: verify profile {label} before regular toggle")
    state = wait_for_enabled_state_with_subscription_recovery(
        session=session, harness=harness, monitor=monitor,
        stable_seconds=config["stream_on_preview"], max_gap_seconds=config["max_gap"],
        timeout=config["stream_timeout"], cycle_index=cycle["cycle"],
        operation_label=f"profile {label}", warnings=warnings, emit=emit,
    )
    verification = verify_profile_snapshot(active, state["topics"], config["profile_reader"])
    operation["profile_state_before_toggle"] = verification
    if len(active) == len(config["profile_sets"][label]):
        switch.update(status="passed", verification=verification)
    return active


def recover_stopped_streams(operation, images, imu_controls, session, harness, config, emit):
    # Recover after a failed stop/switch without repeating exhausted retries.
    records = operation.get("imu_services", [])
    paused = {r["service"] for r in records if not r["enabled"]}
    resumed = {r["service"] for r in records if r["enabled"]}
    disabled = {r["service"] for r in operation.get("disable_services", [])}
    enabled = {r["service"] for r in operation.get("enable_services", [])}
    if "disable_service" in operation:
        disabled.add(operation["service"])
    if "enable_service" in operation:
        enabled.add(operation["service"])
    failed = {r["service"] for r in records if r["enabled"] and not r.get("success")}
    controls = [c for c in imu_controls.values() if c.service in paused - resumed]
    controls.extend(c for c in images if c.service in disabled - enabled)
    for control in controls:
        if imu_controls[control.camera_namespace].service in failed:
            emit(f"Cannot restart {control.service}: IMU failed to start")
            continue
        record = {"service": control.service, "enabled": True}
        operation.setdefault("recovery_services", []).append(record)
        try:
            emit(f"restore {control.service} after failure")
            record.update(call_toggle_with_retry(
                session=session, harness=harness, target=control, enabled=True,
                timeout=config["service_timeout"], retry_delay=config["service_retry_delay"],
            ))
        except RuntimeError as exc:
            failed.add(control.service)
            record.update(success=False, error=str(exc), attempts=getattr(exc, "attempts", []))
            emit(f"Failed to restore {control.service}: {exc}")


def call_toggle_with_retry(
    *,
    session: LaunchSession,
    harness: RosHarness,
    target: Any,
    enabled: bool,
    timeout: float,
    retry_delay: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Dict[str, Any]:
    attempts = []
    for attempt_index in (1, 2):
        session.assert_running()
        started = time.monotonic()
        try:
            response = harness.call_set_bool(target.service, enabled, timeout)
            success = bool(response.get("success"))
            message = str(response.get("message", ""))
            error = "" if success else (message or "service returned success=false")
        except Exception as exc:  # noqa: BLE001
            success = False
            message = ""
            error = str(exc)
        attempts.append(
            {
                "attempt": attempt_index,
                "success": success,
                "message": message,
                "error": error,
                "elapsed_seconds": time.monotonic() - started,
            }
        )
        if success:
            return {
                "success": True,
                "retried": attempt_index > 1,
                "attempts": attempts,
            }
        if attempt_index == 1:
            sleep(retry_delay)
    action = "enable" if enabled else "disable"
    raise ToggleCallError(
        f"failed to {action} {target.topic} after 2 service attempts: "
        f"{attempts[-1]['error']}",
        enabled=enabled,
        attempts=attempts, service=target.service,
        topic=target.topic if isinstance(target, StreamTarget) else "",
    )


def sanitize_path_part(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip("/")) or "unknown"


IMAGE_TRANSPORT_DIRECTORY_SUFFIXES = {
    "compressed": "compressed",
}


def image_stream_name(topic: str, fallback_stream: str) -> str:
    """Return a stable directory that uniquely identifies an image topic."""
    parts = [part for part in normalize_topic(topic).split("/") if part]
    transport_suffix = ""
    if parts:
        transport_suffix = IMAGE_TRANSPORT_DIRECTORY_SUFFIXES.get(
            parts[-1].lower(), ""
        )
        if transport_suffix:
            parts = parts[:-1]
    image_variant = ""
    for part in reversed(parts):
        if part.startswith("image"):
            candidate = part[len("image") :].strip("_")
            if candidate and candidate != "raw":
                image_variant = sanitize_path_part(candidate)
            break
    stream_name = sanitize_path_part(fallback_stream)
    if image_variant:
        stream_name += "_" + image_variant
    if transport_suffix:
        stream_name += "_" + transport_suffix
    return stream_name


class ImagePathSequence:
    def __init__(self, output_root: Path) -> None:
        self.output_root = output_root
        self._next_indices: Dict[Tuple[str, str], int] = {}
        self._lock = threading.Lock()

    def next_path(self, target: SaveImageTarget) -> Path:
        with self._lock:
            stream_name = image_stream_name(target.topic, target.stream)
            key = (target.camera_name, stream_name)
            directory = (
                self.output_root
                / sanitize_path_part(target.camera_name)
                / stream_name
            )
            if key not in self._next_indices:
                highest = 0
                if directory.is_dir():
                    for path in directory.glob("image_*.*"):
                        match = re.fullmatch(r"image_(\d+)\.(?:png|jpg)", path.name)
                        if match:
                            highest = max(highest, int(match.group(1)))
                self._next_indices[key] = highest + 1
            index = self._next_indices[key]
            self._next_indices[key] = index + 1
            suffix = ".jpg" if target.topic_kind == "compressed" else ".png"
            return directory / f"image_{index:04d}{suffix}"


class ImageSaveMonitor:
    def __init__(
        self,
        harness: RosHarness,
        targets: Sequence[SaveImageTarget],
        shared_monitor: Optional[StreamMonitor] = None,
    ) -> None:
        self.harness = harness
        self.shared_monitor = shared_monitor
        self.shared_topics = (
            set(shared_monitor.topics) if shared_monitor is not None else set()
        )
        self.lock = threading.Lock()
        self._capture_active = False
        self._capture_count = 0
        self._capture_skip_frames = 0
        self._capture_skipped: Dict[str, int] = {}
        self._capture_buffers: Dict[str, List[Any]] = {}
        self._capture_shared_topics: List[str] = []
        supplemental_targets = {
            target.topic: target
            for target in targets
            if target.topic not in self.shared_topics
        }
        self.state: Dict[str, Dict[str, Any]] = {
            topic: {"sequence": 0, "latest_message": None}
            for topic in supplemental_targets
        }
        self.subscriptions = [
            harness.create_image_subscription(
                target.topic,
                lambda message, name=target.topic: self._on_message(name, message),
                topic_kind=target.topic_kind,
            )
            for target in supplemental_targets.values()
        ]

    def _on_message(self, topic: str, message: Any) -> None:
        with self.lock:
            item = self.state[topic]
            item["sequence"] += 1
            item["latest_message"] = message
            if self._capture_active and topic in self._capture_buffers:
                capture_buffer = self._capture_buffers[topic]
                if self._capture_skipped[topic] < self._capture_skip_frames:
                    self._capture_skipped[topic] += 1
                elif len(capture_buffer) < self._capture_count:
                    capture_buffer.append(message)

    def latest(self, topic: str) -> Tuple[int, Any]:
        if topic in self.shared_topics and self.shared_monitor is not None:
            return self.shared_monitor.latest(topic)
        with self.lock:
            item = self.state[topic]
            return int(item["sequence"]), item["latest_message"]

    def begin_capture(
        self, topics: Sequence[str], count: int, skip_frames: int = 0
    ) -> None:
        selected = set(topics)
        known = self.shared_topics | set(self.state)
        unknown = selected.difference(known)
        if unknown:
            raise ValueError(
                "cannot capture unknown topics: " + ", ".join(sorted(unknown))
            )
        shared = sorted(selected & self.shared_topics)
        supplemental = sorted(selected - self.shared_topics)
        with self.lock:
            if self._capture_active:
                raise RuntimeError("an image capture is already active")
            self._capture_active = True
            self._capture_count = max(int(count), 0)
            self._capture_skip_frames = max(int(skip_frames), 0)
            self._capture_buffers = {topic: [] for topic in supplemental}
            self._capture_skipped = {topic: 0 for topic in supplemental}
            self._capture_shared_topics = shared
        if shared and self.shared_monitor is not None:
            try:
                self.shared_monitor.begin_capture(shared, count, skip_frames)
            except Exception:
                with self.lock:
                    self._capture_active = False
                    self._capture_count = 0
                    self._capture_skip_frames = 0
                    self._capture_buffers = {}
                    self._capture_skipped = {}
                    self._capture_shared_topics = []
                raise

    def capture_ready(self) -> bool:
        with self.lock:
            if not self._capture_active:
                return False
            supplemental_ready = all(
                len(messages) >= self._capture_count
                for messages in self._capture_buffers.values()
            )
            has_shared = bool(self._capture_shared_topics)
        shared_ready = (
            self.shared_monitor.capture_ready()
            if has_shared and self.shared_monitor is not None
            else True
        )
        return supplemental_ready and shared_ready

    def take_capture(self) -> Dict[str, List[Any]]:
        if not self.capture_ready():
            raise RuntimeError("image capture is not complete")
        shared_captured = (
            self.shared_monitor.take_capture()
            if self._capture_shared_topics and self.shared_monitor is not None
            else {}
        )
        with self.lock:
            captured = {
                topic: list(messages)
                for topic, messages in self._capture_buffers.items()
            }
            captured.update(shared_captured)
            self._capture_active = False
            self._capture_count = 0
            self._capture_skip_frames = 0
            self._capture_buffers = {}
            self._capture_skipped = {}
            self._capture_shared_topics = []
            return captured

    def cancel_capture(self) -> None:
        with self.lock:
            has_shared = bool(self._capture_shared_topics)
            self._capture_active = False
            self._capture_count = 0
            self._capture_skip_frames = 0
            self._capture_buffers = {}
            self._capture_skipped = {}
            self._capture_shared_topics = []
        if has_shared and self.shared_monitor is not None:
            self.shared_monitor.cancel_capture()

    def close(self) -> None:
        self.cancel_capture()
        for subscription in list(self.subscriptions):
            self.harness.destroy_subscription(subscription)
        self.subscriptions = []


class ImageWriter:
    def __init__(self, output_root: Path) -> None:
        self.cv2 = None
        self.bridge = None
        self.paths = ImagePathSequence(output_root)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="image-writer")

    def _ensure_cv_tools(self):
        if self.cv2 is not None and self.bridge is not None:
            return self.bridge, self.cv2
        try:
            import cv2
            from cv_bridge import CvBridge
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "saving raw images as PNG requires cv_bridge and OpenCV Python modules. "
                "Source the camera driver environment or set --save-image-count 0 "
                f"to disable image saving. Original error: {exc}"
            ) from exc
        self.cv2 = cv2
        self.bridge = CvBridge()
        return self.bridge, self.cv2

    def _colorize_depth(self, image: Any) -> Any:
        import numpy as np

        values = np.asarray(image)
        valid = np.isfinite(values) & (values > 0)
        normalized = np.zeros(values.shape, dtype=np.uint8)
        if np.any(valid):
            low, high = np.percentile(values[valid], [1, 99])
            if high > low:
                normalized[valid] = np.clip(
                    (values[valid].astype(np.float64) - low)
                    / (high - low)
                    * 255.0,
                    0,
                    255,
                ).astype(np.uint8)
            else:
                normalized[valid] = 255
        rendered = self.cv2.applyColorMap(normalized, self.cv2.COLORMAP_TURBO)
        rendered[~valid] = 0
        return rendered

    def write(self, target: SaveImageTarget, message: Any) -> Dict[str, Any]:
        path = self.paths.next_path(target)
        ensure_dir(path.parent)
        if target.topic_kind == "compressed":
            path.write_bytes(bytes(getattr(message, "data", b"") or b""))
            return {
                "path": str(path),
                "topic": target.topic,
                "topic_kind": target.topic_kind,
            }
        bridge, cv2 = self._ensure_cv_tools()
        encoding = str(getattr(message, "encoding", "") or "")
        image = bridge.imgmsg_to_cv2(message, desired_encoding="passthrough")
        if target.stream == "depth" and encoding.lower() in {"16uc1", "mono16"}:
            image = self._colorize_depth(image)
        elif encoding.lower() == "rgb8":
            image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        elif encoding.lower() == "rgba8":
            image = cv2.cvtColor(image, cv2.COLOR_RGBA2BGRA)
        ok = cv2.imwrite(
            str(path), image, [int(cv2.IMWRITE_PNG_COMPRESSION), 1]
        )
        if not ok:
            raise RuntimeError(f"failed to write PNG image: {path}")
        return {
            "path": str(path),
            "topic": target.topic,
            "topic_kind": target.topic_kind,
        }

    def submit(self, target: SaveImageTarget, message: Any):
        return self._executor.submit(self.write, target, message)

    def close(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=True)


def save_target_images(
    *,
    session: LaunchSession,
    harness: RosHarness,
    monitor: ImageSaveMonitor,
    writer: ImageWriter,
    targets: Sequence[SaveImageTarget],
    count: int,
    timeout: float,
    skip_frames: int = 0,
) -> List[Dict[str, Any]]:
    if count <= 0 or not targets:
        return []
    saved: List[Dict[str, Any]] = []
    saved_counts = {target.topic: 0 for target in targets}
    pending = []
    deadline = time.monotonic() + timeout
    failures: List[Dict[str, str]] = []

    def collect_completed() -> None:
        remaining = []
        for target, future in pending:
            if not future.done():
                remaining.append((target, future))
                continue
            try:
                saved.append(future.result())
                saved_counts[target.topic] += 1
            except Exception as exc:  # noqa: BLE001
                failures.append(
                    {"topic": target.topic, "message": str(exc)}
                )
        pending[:] = remaining

    def finish_submitted_tasks() -> None:
        for target, future in list(pending):
            try:
                saved.append(future.result())
                saved_counts[target.topic] += 1
            except Exception as exc:  # noqa: BLE001
                failures.append(
                    {"topic": target.topic, "message": str(exc)}
                )
        pending.clear()

    monitor.begin_capture(
        [target.topic for target in targets], count, skip_frames
    )
    try:
        while time.monotonic() < deadline and not monitor.capture_ready():
            session.assert_running()
            harness.spin_once(0.1)
        if monitor.capture_ready():
            captured = monitor.take_capture()
            for target in targets:
                for message in captured[target.topic]:
                    try:
                        pending.append((target, writer.submit(target, message)))
                    except Exception as exc:  # noqa: BLE001
                        failures.append(
                            {"topic": target.topic, "message": str(exc)}
                        )
            while pending:
                session.assert_running()
                harness.spin_once(0.1)
                collect_completed()
                if pending:
                    time.sleep(0.01)
    finally:
        monitor.cancel_capture()
        finish_submitted_tasks()
    if any(saved_counts[target.topic] != count for target in targets):
        suffix = (
            "; errors: "
            + " | ".join(
                f"{failure['topic']}: {failure['message']}"
                for failure in failures
            )
            if failures
            else ""
        )
        counts = ", ".join(
            f"{target.topic}={saved_counts[target.topic]}/{count}" for target in targets
        )
        raise ImageSaveError(
            f"image saving incomplete within {timeout:.1f}s: {counts}{suffix}",
            saved=saved,
            failures=failures,
        )
    return saved


def camera_launch_args(camera: Optional[Dict[str, str]]) -> Dict[str, str]:
    if camera is None:
        return {}
    launch_args: Dict[str, str] = {}
    mappings = {
        "name": "camera_name",
        "serial_number": "serial_number",
        "usb_port": "usb_port",
        "device_ip": "net_device_ip",
        "device_port": "net_device_port",
        "config_file_path": "config_file_path",
    }
    for source, target in mappings.items():
        value = camera.get(source, "")
        if value:
            launch_args[target] = value
    return launch_args


def build_stress_launch_args(
    camera: Optional[Dict[str, str]],
    sdk_log_level: str,
    raw_launch_args: Sequence[str],
    imu_first: bool = False,
) -> Dict[str, str]:
    launch_args = dict(DEFAULT_STRESS_LAUNCH_ARGS)
    launch_args.update(camera_launch_args(camera))
    launch_args["log_level"] = sdk_log_level
    if camera:
        launch_args["log_file_name"] = f"{camera['name']}.log"
    launch_args = merge_launch_arg_overrides(launch_args, raw_launch_args)
    if imu_first and not any(
        launch_args.get(key, "").lower() in {"true", "1", "yes", "on"}
        for key in ("enable_accel", "enable_gyro", "enable_sync_output_accel_gyro")
    ):
        launch_args["enable_sync_output_accel_gyro"] = "true"
    return launch_args


def build_result_statistics(result: Dict[str, Any]) -> Dict[str, Any]:
    cycles = [
        cycle
        for cycle in result.get("cycles", [])
        if isinstance(cycle, dict)
    ]
    recovery_attempts = [
        warning
        for warning in result.get("warnings", [])
        if isinstance(warning, dict)
        and warning.get("action") == "recreate-stream-subscriptions"
    ]
    stages, causes = Counter(), Counter()
    for cycle in cycles:
        if cycle.get("status") != "failed":
            continue
        # Multiple failed topics can describe the same incident in a cycle.
        details = failed_cycle_details(cycle)
        stages.update({d["stage"] for d in details if d.get("stage")})
        causes.update({d.get("suspected_layer", d["code"]) for d in details if d.get("code")})
    return {
        "failed_cycles_by_stage": dict(stages),
        "failed_cycles_by_cause": dict(causes),
        "attempted_cycles": len(cycles),
        "passed_cycles": sum(cycle.get("status") == "passed" for cycle in cycles),
        "failed_cycles": sum(cycle.get("status") == "failed" for cycle in cycles),
        "partial_cycles": sum(cycle.get("status") == "partial" for cycle in cycles),
        "interrupted_cycles": sum(
            cycle.get("status") == "interrupted" for cycle in cycles
        ),
        "recovery_attempts": len(recovery_attempts),
        "recovery_successes": sum(
            warning.get("outcome") == "recovered" for warning in recovery_attempts
        ),
        "recovery_failures": sum(
            warning.get("outcome") == "failed" for warning in recovery_attempts
        ),
    }


def verification_failure_details(
    verification: Dict[str, Any],
    targets: Sequence[Any],
    *,
    stable_seconds: float,
    max_gap_seconds: float,
) -> List[Dict[str, str]]:
    """Turn a raw stream verification snapshot into actionable failures."""
    target_cameras: Dict[str, str] = {}
    for target in targets:
        if isinstance(target, dict):
            topic = str(target.get("topic", ""))
            camera = str(
                target.get("camera_name") or target.get("camera_namespace") or ""
            ).strip("/")
        else:
            topic = str(getattr(target, "topic", ""))
            camera = str(
                getattr(target, "camera_name", "")
                or getattr(target, "camera_namespace", "")
            ).strip("/")
        if topic:
            target_cameras[topic] = camera

    profile_checks = {
        str(row.get("topic", "")): row
        for row in verification.get("profiles", [])
        if isinstance(row, dict) and row.get("topic")
    }
    quiet_topics = {
        str(topic) for topic in verification.get("quiet_topics", []) if topic
    }
    checking_disabled_state = "all_streams_quiet" in verification
    disabled_target_topic = str(verification.get("disabled_target_topic") or "")
    details: List[Dict[str, str]] = []
    for row in verification.get("topics", []):
        if not isinstance(row, dict):
            continue
        topic = str(row.get("topic") or row.get("name") or "")
        if not topic:
            continue
        count = int(row.get("window_message_count") or 0)
        stable = float(row.get("window_stable_seconds") or 0)
        gap = float(row.get("window_max_gap_seconds") or 0)
        previous_gap = float(row.get("last_exceeded_gap_seconds") or 0)
        profile = profile_checks.get(topic)
        if checking_disabled_state or topic in verification.get("disabled_topics", [disabled_target_topic]):
            if topic in quiet_topics or verification.get("target_quiet"):
                continue
            if count:
                code = "STILL_PUBLISHING"
                reason = f"FramesAfterDisable={count} RequiredQuiet={stable_seconds:g}s"
            else:
                code, reason = "QUIET_WINDOW", f"Quiet period shorter than {stable_seconds:g}s."
        elif not count:
            age = row.get("seconds_since_last_message")
            if row.get("invalid_images"):
                code = "INVALID_IMAGE"
                reason = f"InvalidImages={row['invalid_images']} Check dimensions and data."
            elif not row.get("message_count"):
                code, reason = "NO_FRAMES", "No valid frames since subscription."
            else:
                code, reason = "STREAM_STALLED", "No frames in the verification window."
                if age is not None:
                    reason = f"Last frame was {age:.1f}s ago."
        elif profile and not profile.get("passed"):
            code = "PROFILE_MISMATCH"
            reason = (
                f"Expected={profile['expected_width']}x{profile['expected_height']} "
                f"Actual={profile['actual_width']}x{profile['actual_height']}"
            )
            if profile.get("actual_fps") is not None:
                reason += (
                    f" FPS={profile['actual_fps']} ExpectedFPS={profile['expected_fps']}"
                    f" Format={profile['actual_format']} ExpectedFormat={profile['expected_format'] or 'ANY'}"
                    f" Image={profile['image_width']}x{profile['image_height']}"
                    f" Source={profile['profile_source']}"
                )
        elif gap > max_gap_seconds or (stable < stable_seconds and previous_gap > max_gap_seconds):
            code = "FRAME_GAP"
            reason = f"Gap={max(gap, previous_gap):.2f}s Limit={max_gap_seconds:g}s"
        elif stable < stable_seconds:
            code = "UNSTABLE"
            reason = f"Stable={stable:.1f}s Required={stable_seconds:g}s"
        else:
            continue
        details.append({
            "camera": target_cameras.get(topic) or "unknown", "topic": topic,
            "code": code, "reason": reason,
        })
    return details


def sensor_failures(rows):
    # A parsing error stops capture before unrelated streams can finish.
    aborted = any(row.get("error") for row in rows)
    for row in rows:
        cloud = row["kind"] == "point_cloud"
        received = row["message_count"]
        expected = max(1, row.get("expected_count", 0))
        completed = row.get("valid_message_count" if cloud else "completed_windows", 0)
        if row.get("error"):
            code = "SENSOR_ERROR"
            if row["error"] == "point cloud has no finite XYZ points":
                code = "INVALID_POINT_CLOUD"
            reason = row["error"]
        elif aborted or completed >= expected:
            continue
        elif not received:
            code, reason = "NO_DATA", "Received=0"
        elif row.get("skipped_count") == received:
            code, reason = "SENSOR_WARMUP", f"Skipped={received}/{row['skip_frames']}"
        else:
            code, reason = "INCOMPLETE", f"Received={received} Completed={completed}/{expected}"
        yield {
            "stage": "POINT_CLOUD_VERIFY" if cloud else "IMU_VERIFY",
            "topic": row["topic"], "camera": row.get("camera", ""),
            "code": code, "reason": reason,
        }


def service_failure(exc):
    last = exc.attempts[-1]
    error = last["error"]
    if last.get("message") or error == "service returned success=false":
        code = "SERVICE_REJECTED"
    elif error.startswith("service not available"):
        code = "SERVICE_UNAVAILABLE"
    elif "timed out" in error.lower():
        code = "SERVICE_TIMEOUT"
    elif error == "service returned no response":
        code = "SERVICE_NO_RESPONSE"
    else:
        code = "SERVICE_ERROR"
    return {
        "camera": exc.service.rsplit("/", 1)[0].strip("/").replace("/", "_"),
        "topic": exc.topic, "service": exc.service, "code": code,
        "reason": f"Service={exc.service} Attempts={len(exc.attempts)} {error}",
    }


def describe_failure(exc, stage, targets, config, diagnostics):
    if isinstance(exc, ProfileReadbackError):
        return [{"code": "PROFILE_READBACK", "reason": str(exc)}]
    if isinstance(exc, (ToggleCallError, ProfileCallError)):
        return [service_failure(exc)]
    if isinstance(exc, StreamVerificationError):
        snapshot = exc.details
        if "sensors" in snapshot:
            details = list(sensor_failures(snapshot["sensors"]))
        else:
            details = verification_failure_details(
                snapshot, targets,
                stable_seconds=config["stream_off" if stage == "STREAM_OFF_VERIFY" else "stream_on_preview"],
                max_gap_seconds=config["max_gap"],
            )
            topics = {d["topic"] for d in details if d["code"] != "PROFILE_MISMATCH"}
            if topics and diagnostics:
                evidence = diagnostics.evidence(topics, exc.observed_at)
                rows = {r.get("topic") or r.get("name"): r for r in snapshot["topics"]}
                for detail in details:
                    data = evidence.get(detail["topic"])
                    if data is None:
                        continue
                    row = rows[detail["topic"]]
                    data["receive_fps"] = row.get("recent_receive_fps", row.get("window_receive_fps"))
                    data["last_frame_age"] = row.get("seconds_since_last_message")
                    detail["evidence"] = data
                    if detail["code"] in ("STREAM_STALLED", "NO_FRAMES"):
                        layer, reason = diagnose_missing_frames(data)
                        detail["suspected_layer"] = layer
                        if (layer == "UNKNOWN" and detail["code"] == "NO_FRAMES"
                                and detail["topic"].endswith("/depth/image_raw")):
                            registered = detail["topic"].rsplit("/", 2)[0] + "/depth_registered/image_raw"
                            reason = f"No frames. If using hardware D2C, check {registered}."
                        detail["reason"] = reason
        if details:
            return details
    code = "ROS_DRIVER_PROCESS" if isinstance(exc, LaunchExitedError) else stage
    if str(exc).startswith("hardware D2C disables "):
        code = "D2C_TOPIC"
    return [{"code": code, "reason": str(exc)}]


def report_failure(emit, owner, exc, stage, targets, config, diagnostics, *,
                   cycle=None, total=None, count_failure=False, continuing=False):
    details = describe_failure(exc, stage, targets, config, diagnostics)
    owner["failure_details"] = details
    if isinstance(exc, StreamVerificationError):
        owner["verification_failure"] = exc.details
    for index, detail in enumerate(details):
        parts = ["[FAIL]"]
        if cycle is not None:
            detail["cycle"] = cycle
            parts.append(f"Cycle={cycle}")
        if detail.get("camera"):
            parts.append(f"Camera={detail['camera']}")
        topic = detail.get("topic", "")
        if topic.endswith("/image_raw"):
            parts.append(f"Stream={topic.split('/')[-2]}")
        elif topic:
            parts.append(f"Topic={topic}")
        detail.setdefault("stage", stage)
        parts.append(f"Stage={detail['stage']}")
        if owner.get("profile_set"):
            parts.append(f"Profile={owner['profile_set']}")
        if owner.get("topic") and owner["topic"] != topic:
            detail["operation_topic"] = owner["topic"]
            parts.append(f"Toggled={owner['topic']}")
        recovery = owner.get("verification_failure", {}).get("subscription_recovery", {})
        if recovery.get("outcome") == "failed":
            parts.append("Resubscribe=FAIL")
        if continuing:
            parts.append("Action=CONTINUE")
        fields = {"level": "error", "error": str(exc), **detail}
        if count_failure and index == 0:
            fields.update(event="failure", phase="failed-cycle", status="failed",
                          current=cycle, total=total)
        emit(" ".join(parts), **fields)
        data = detail.get("evidence")
        if data:
            emit(f"[DATA] {format_evidence(data)}")
        cause = detail.get("suspected_layer", detail["code"])
        emit(f"[CAUSE] {cause} | {' '.join(detail['reason'].split())}")

def format_evidence(data):
    message = (
        f"DriverFPS={format_rate(data['driver_fps'])} "
        f"PublishFPS={format_rate(data['publish_fps'])} "
        f"ReceiveFPS={format_rate(data['receive_fps'])}"
    )
    if data["last_frame_age"] is not None:
        message += f" LastFrame={data['last_frame_age']:.1f}s"
    return message


def failure_summary(detail):
    parts = []
    if detail.get("stage"):
        parts.append(detail["stage"])
    if detail.get("code"):
        parts.append(detail.get("suspected_layer", detail["code"]))
    location = ", ".join(
        f"{key} `{detail[key]}`" for key in ("camera", "topic") if detail.get(key)
    )
    parts.append((f"{location}: " if location else "") + detail.get("reason", ""))
    if detail.get("evidence"):
        parts.append(format_evidence(detail["evidence"]))
    return " | ".join(parts)


def failed_cycle_summary(cycle: Dict[str, Any]) -> str:
    cycle_index = cycle.get("cycle", "?")
    error = str(cycle.get("error") or "cycle failed")
    context = ""
    recovery_topics: List[str] = []
    profile_switch = cycle.get("profile_switch")
    if isinstance(profile_switch, dict):
        profile_set = profile_switch.get("profile_set")
        if profile_set:
            context = f", profile set {profile_set}"
        verification = profile_switch.get("verification_failure")
        if isinstance(verification, dict):
            recovery = verification.get("subscription_recovery")
            if isinstance(recovery, dict):
                recovery_topics.extend(str(topic) for topic in recovery.get("topics", []))
    for operation in cycle.get("operations", []):
        if not isinstance(operation, dict) or operation.get("status") != "failed":
            continue
        topic = operation.get("topic")
        if topic and not context:
            context = f", topic {topic}"
        verification = operation.get("verification_failure")
        if not isinstance(verification, dict):
            continue
        recovery = verification.get("subscription_recovery")
        if isinstance(recovery, dict):
            recovery_topics.extend(str(topic) for topic in recovery.get("topics", []))
    unique_topics = list(dict.fromkeys(topic for topic in recovery_topics if topic))
    topics_text = f"; recovery topics: {', '.join(unique_topics)}" if unique_topics else ""
    return f"Cycle {cycle_index}{context}: {error}{topics_text}"


def failed_cycle_details(cycle: Dict[str, Any]) -> List[Dict[str, Any]]:
    details = list(cycle.get("failure_details", []))
    profile_switch = cycle.get("profile_switch")
    if isinstance(profile_switch, dict):
        details.extend(profile_switch.get("failure_details", []))
    for operation in cycle.get("operations", []):
        if isinstance(operation, dict):
            details.extend(operation.get("failure_details", []))
    return [detail for detail in details if isinstance(detail, dict)]


def build_summary(result: Dict[str, Any]) -> str:
    command_text = " ".join(
        shlex.quote(str(item)) for item in result.get("command", [])
    )
    statistics = build_result_statistics(result)
    lines = [
        "# Stream Toggle Stress Test",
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
        f"- ROS 2 middleware: {result.get('rmw_implementation', '') or 'n/a'}",
        f"- Target camera count: {result.get('camera_count', 0)}",
        f"- ROS 2 executor: {result.get('ros2_executor', '') or 'n/a'}",
        f"- ROS 2 subscription depth: "
        f"{result.get('ros2_subscription_depth') or 'n/a'}",
        f"- IMU first: {result.get('imu_first', False)}",
        "- Toggle mode: "
        + (
            result.get("toggle_mode")
            or ("all" if result.get("ros_version") == "2" else "individual")
        ),
        f"- Stream profile switching: "
        f"{'enabled' if result.get('profile_switch_enabled') else 'disabled'}",
        f"- Initial profile set: {result.get('initial_profile_set', 'disabled')}",
        f"- Last active profile set: {result.get('active_profile_set', '') or 'none'}",
        f"- Stream off seconds: {result.get('stream_off_seconds', 4)}",
        f"- Stream on/preview seconds: {result.get('stream_on_preview_seconds', 4)}",
        f"- Attempted cycles: {statistics['attempted_cycles']}",
        f"- Passed cycles: {statistics['passed_cycles']}",
        f"- Failed cycles: {statistics['failed_cycles']}",
        f"- Completed stream operations: {result.get('completed_operations', 0)}",
        f"- Subscription recovery attempts: {statistics['recovery_attempts']}",
        f"- Subscription recoveries succeeded: {statistics['recovery_successes']}",
        f"- Subscription recoveries failed: {statistics['recovery_failures']}",
        f"- Total warnings: {len(result.get('warnings', []))}",
        f"- Saved images: {result.get('saved_image_count', 0)}",
        f"- Messages skipped per artifact topic per capture: {result.get('skip_image_frames', 0)}",
        f"- Saved point cloud/IMU artifacts: {result.get('saved_sensor_plot_count', 0)}",
        f"- Elapsed seconds: {float(result.get('elapsed_seconds', 0.0) or 0.0):.1f}",
        "",
        "## Target Streams",
        "",
    ]
    targets = result.get("targets", [])
    if targets:
        for target in targets:
            lines.append(f"- `{target.get('topic', '')}` → `{target.get('service', '')}`")
    else:
        lines.append("- None")
    lines.extend(["", "## Point Cloud Topics", ""])
    lines.extend(f"- `{topic}`" for topic in result.get("point_cloud_topics", []))
    if not result.get("point_cloud_topics"):
        lines.append("- None")
    lines.extend(["", "## IMU Topics", ""])
    lines.extend(f"- `{topic}`" for topic in result.get("imu_topics", []))
    if not result.get("imu_topics"):
        lines.append("- None")
    skipped = result.get("skipped_image_topics", [])
    if skipped:
        lines.extend(["", "## Skipped Image Topics", ""])
        for item in skipped:
            lines.append(f"- `{item.get('topic', '')}`: {item.get('reason', '')}")
    failed_cycles = [
        cycle
        for cycle in result.get("cycles", [])
        if isinstance(cycle, dict) and cycle.get("status") == "failed"
    ]
    for category in ("stage", "cause"):
        counts = statistics[f"failed_cycles_by_{category}"]
        if counts:
            lines.extend(["", f"## Failed Cycles by {category.title()}", ""])
            lines.extend(f"- {key}: {count}" for key, count in sorted(counts.items()))
    lines.extend(["", "## Failed Cycles", ""])
    if failed_cycles:
        for cycle in failed_cycles:
            lines.append(f"- {failed_cycle_summary(cycle)}")
            for detail in failed_cycle_details(cycle):
                lines.append(f"  - {failure_summary(detail)}")
    else:
        lines.append("- None")
    if result.get("failure_details"):
        lines.extend(["", "## Failure Details", ""])
        for detail in result["failure_details"]:
            lines.append(f"- {failure_summary(detail)}")
    if result.get("warnings"):
        lines.extend(["", "## Warnings", ""])
        for warning in result["warnings"]:
            if isinstance(warning, dict):
                message = warning.get("outcome_message") or warning.get("message", warning)
            else:
                message = warning
            lines.append(f"- {message}")
    if result.get("errors"):
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in dict.fromkeys(result["errors"]))
    if result.get("error") and result["error"] not in result.get("errors", []):
        lines.extend(["", "## Error", "", str(result["error"])])
    return "\n".join(lines) + "\n"


def validate_args(args) -> Dict[str, Any]:
    if args.imu_first and args.ros_version != "2":
        raise ValueError("--imu-first requires ROS 2")
    if not args.launch_file:
        raise ValueError("--launch-file is required")
    duration_text = str(args.duration or "").strip()
    run_count = args.run_count
    if not duration_text and run_count is None:
        raise ValueError("at least one of --duration or --run-count is required")
    if run_count is not None and run_count <= 0:
        raise ValueError("--run-count must be > 0")
    duration = parse_duration(duration_text, 0.0) if duration_text else None
    if len(args.camera) > 1:
        raise ValueError("stream toggle stress test accepts at most one --camera")
    camera = parse_camera(args.camera[0]) if args.camera else None
    template_camera = camera["name"] if camera else ""
    explicit_topics = []
    for raw_topic in args.image_topic:
        topic = str(raw_topic or "").strip()
        if not topic:
            continue
        if ("{camera}" in topic or "${camera}" in topic) and not camera:
            raise ValueError("image topic {camera} placeholder requires one --camera")
        explicit_topics.append(
            normalize_topic(expand_camera_topic(topic, template_camera))
        )
    if len(set(explicit_topics)) != len(explicit_topics):
        raise ValueError("--image-topic contains duplicate topics")
    save_image_topics = []
    for raw_topic in args.save_image_topic:
        topic = str(raw_topic or "").strip()
        if not topic:
            continue
        if ("{camera}" in topic or "${camera}" in topic) and not camera:
            raise ValueError("save image topic {camera} placeholder requires one --camera")
        normalized = normalize_topic(expand_camera_topic(topic, template_camera))
        save_image_target_from_topic(normalized)
        save_image_topics.append(normalized)
    if len(set(save_image_topics)) != len(save_image_topics):
        raise ValueError("--save-image-topic contains duplicate topics")
    if explicit_topics:
        selected_topics = set(explicit_topics)
        unmatched = [
            topic
            for topic in save_image_topics
            if save_image_target_from_topic(topic).target_topic not in selected_topics
        ]
        if unmatched:
            raise ValueError(
                "--save-image-topic does not match a selected --image-topic: "
                + ", ".join(unmatched)
            )
    profile_switch_enabled = args.switch_stream_profile == 1
    profile_sets: Dict[str, List[StreamProfileSpec]] = {"A": [], "B": []}
    for label, raw_specs in (
        ("A", args.stream_profile_a),
        ("B", args.stream_profile_b),
    ):
        if not camera and any(
            "{camera}" in raw or "${camera}" in raw for raw in raw_specs
        ):
            raise ValueError(
                f"stream profile set {label} {{camera}} placeholder requires one --camera"
            )
        parsed_specs = [
            parse_stream_profile_spec(raw, template_camera) for raw in raw_specs
        ]
        topics = [spec.topic for spec in parsed_specs]
        if len(set(topics)) != len(topics):
            raise ValueError(f"--stream-profile-{label.lower()} contains duplicate topics")
        profile_sets[label] = parsed_specs
    if not profile_switch_enabled and (profile_sets["A"] or profile_sets["B"]):
        raise ValueError(
            "--stream-profile-a/--stream-profile-b require --switch-stream-profile 1"
        )
    if profile_switch_enabled:
        if not profile_sets["A"] or not profile_sets["B"]:
            raise ValueError(
                "--switch-stream-profile 1 requires both --stream-profile-a and "
                "--stream-profile-b"
            )
        topics_a = {spec.topic for spec in profile_sets["A"]}
        topics_b = {spec.topic for spec in profile_sets["B"]}
        if topics_a != topics_b:
            raise ValueError("stream profile sets A and B must configure the same topics")
        values_a = {
            spec.topic: (spec.width, spec.height, spec.fps, spec.format)
            for spec in profile_sets["A"]
        }
        values_b = {
            spec.topic: (spec.width, spec.height, spec.fps, spec.format)
            for spec in profile_sets["B"]
        }
        if values_a == values_b:
            raise ValueError("stream profile sets A and B must be different")
        specs_a_by_topic = {spec.topic: spec for spec in profile_sets["A"]}
        specs_b_by_topic = {spec.topic: spec for spec in profile_sets["B"]}
        namespaces = sorted({spec.camera_namespace for spec in profile_sets["A"]})
        for namespace in namespaces:
            namespace_topics = [
                spec.topic
                for spec in profile_sets["A"]
                if spec.camera_namespace == namespace
            ]
            distinguishable = False
            for topic in namespace_topics:
                spec_a = specs_a_by_topic[topic]
                spec_b = specs_b_by_topic[topic]
                if (spec_a.width, spec_a.height, spec_a.fps) != (
                    spec_b.width,
                    spec_b.height,
                    spec_b.fps,
                ):
                    distinguishable = True
                    break
                if args.ros_version == "2":
                    explicit = all(fmt not in ("", "ANY") for fmt in (spec_a.format, spec_b.format))
                    if explicit and canonical_format(spec_a.format) != canonical_format(spec_b.format):
                        distinguishable = True
                        break
                    continue
                encodings_a = expected_ros_encodings(spec_a)
                encodings_b = expected_ros_encodings(spec_b)
                if encodings_a and encodings_b and encodings_a != encodings_b:
                    distinguishable = True
                    break
            if not distinguishable and args.ros_version == "2":
                raise ValueError(
                    f"profile sets A and B for {namespace} require different resolutions, "
                    "frame rates or explicit SDK formats"
                )
            if not distinguishable:
                raise ValueError(
                    f"profile sets A and B for {namespace} cannot be distinguished from "
                    "sensor_msgs/Image; change resolution/FPS or use formats with different "
                    "ROS encodings"
                )
    if args.save_image_count < 0:
        raise ValueError("--save-image-count must be >= 0")
    if args.skip_image_frames < 0:
        raise ValueError("--skip-image-frames must be >= 0")
    if args.queue_size <= 0:
        raise ValueError("--queue-size must be > 0")
    retry_delay = float(args.service_retry_delay)
    if retry_delay < 0:
        raise ValueError("--service-retry-delay must be >= 0")
    return {
        "camera": camera,
        "explicit_topics": explicit_topics,
        "save_image_topics": save_image_topics,
        "duration": duration,
        "discovery_timeout": parse_duration(args.topic_discovery_timeout, 30.0),
        "discovery_settle": parse_duration(args.topic_discovery_settle, 2.0),
        "stream_off": parse_duration(args.stream_off_seconds, 4.0),
        "stream_on_preview": parse_duration(args.stream_on_preview_seconds, 4.0),
        "stream_timeout": parse_duration(args.stream_timeout, 20.0),
        "max_gap": parse_duration(args.max_gap_seconds, 1.5),
        "service_timeout": parse_duration(args.service_timeout, 15.0),
        "service_retry_delay": retry_delay,
        "save_image_timeout": parse_duration(args.save_image_timeout, 30.0),
        "skip_image_frames": args.skip_image_frames,
        "profile_switch_enabled": profile_switch_enabled,
        "profile_sets": profile_sets,
    }


def run(args) -> int:
    previous_sigint_handler = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, handle_sigint)
    config = validate_args(args)
    runtime_env = prepare_runtime_env(args)
    apply_runtime_env(runtime_env)
    environment = collect_test_environment(args)

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_stream_toggle") + f"_v{TOOL_VERSION}"
    started_at = iso_now()
    default_results_dir = Path(__file__).resolve().parent / "results" / run_id
    results_dir = ensure_dir(
        Path(args.results_dir).resolve() if args.results_dir else default_results_dir
    )
    install_terminal_log(results_dir / "terminal.log")
    logs_dir = ensure_dir(results_dir / "logs")
    events = EventWriter(results_dir / "events.jsonl")
    emit = StatusLogger(events)

    camera = config["camera"]
    launch_args = build_stress_launch_args(
        camera, args.sdk_log_level, args.launch_arg, imu_first=args.imu_first
    )
    command = build_launch_command(
        ros_version=args.ros_version,
        launch_package=args.launch_package,
        launch_file=args.launch_file,
        launch_args=launch_args,
    )

    result: Dict[str, Any] = {
        "status": "passed",
        "tool_version": TOOL_VERSION,
        "environment": environment,
        "ros_version": args.ros_version,
        "command": command,
        "launch_file": args.launch_file,
        "launch_package": args.launch_package,
        "launch_args": launch_args,
        "camera": camera,
        "imu_first": args.imu_first,
        "toggle_mode": args.toggle_mode,
        "profile_switch_enabled": config["profile_switch_enabled"],
        "stream_off_seconds": config["stream_off"],
        "stream_on_preview_seconds": config["stream_on_preview"],
        "stream_profile_sets": {
            label: [asdict(spec) for spec in specs]
            for label, specs in config["profile_sets"].items()
        },
        "profile_groups": {},
        "initial_profile_set": "disabled",
        "active_profile_set": "",
        "topic_mode": "manual" if config["explicit_topics"] else "auto",
        "requested_image_topics": config["explicit_topics"],
        "requested_save_image_topics": config["save_image_topics"],
        "requested_point_cloud_topics": list(args.point_cloud_topic),
        "requested_imu_topics": list(args.imu_topic),
        "point_cloud_topics": [],
        "imu_topics": [],
        "save_image_topics": [],
        "targets": [],
        "stream_groups": [],
        "skipped_image_topics": [],
        "duration_limit_seconds": config["duration"],
        "run_count": args.run_count,
        "continue_on_failure": args.continue_on_failure,
        "camera_count": 0,
        "ros2_executor": (
            "MultiThreadedExecutor (rclpy default workers)"
            if args.ros_version == "2"
            else None
        ),
        "ros2_subscription_depth": (
            args.queue_size if args.ros_version == "2" else None
        ),
        "completed_cycles": 0,
        "completed_operations": 0,
        "saved_image_count": 0,
        "save_image_count": args.save_image_count,
        "skip_image_frames": config["skip_image_frames"],
        "saved_sensor_plot_count": 0,
        "warnings": [],
        "cycles": [],
        "elapsed_seconds": 0.0,
    }
    launch_env = dict(runtime_env)
    launch_env["ORBBEC_LOG_DIR"] = str(ensure_dir(logs_dir / "sdk"))
    session = LaunchSession(
        command=command,
        work_dir=results_dir,
        env=launch_env,
        log_path=logs_dir / "camera.launch.log",
        emit=emit,
    )
    image_writer: Optional[ImageWriter] = None
    image_save_monitor: Optional[ImageSaveMonitor] = None
    monitor: Optional[StreamMonitor] = None
    test_started_monotonic = time.monotonic()
    deadline = (
        test_started_monotonic + config["duration"]
        if config["duration"] is not None
        else None
    )

    stage = "LAUNCH"
    diagnostics = None
    reported_error = None

    def fail_cycle(exc, owner, *, fatal=False):
        nonlocal reported_error
        first = cycle["status"] != "failed"
        owner.update(status="failed", error=str(exc))
        cycle.update(status="failed", error=str(exc))
        result["status"] = "failed"
        result.setdefault("errors", []).append(str(exc))
        report_failure(
            emit, owner, exc, stage, targets, config, diagnostics, cycle=cycle_index,
            total=args.run_count, count_failure=first, continuing=args.continue_on_failure and not fatal,
        )
        if not args.continue_on_failure:
            reported_error = exc

    def recover_operation(exc, operation, images):
        nonlocal stage
        if combined and cycle["profile_switch"]["status"] == "pending":
            switch = cycle["profile_switch"]
            switch.update(status="failed", error=str(exc))
            if isinstance(exc, ProfileCallError):
                switch.update(service=exc.service, attempts=exc.attempts)
            if isinstance(exc, StreamVerificationError) and stage == "PROFILE_SWITCH":
                stage = "PROFILE_VERIFY"
                switch["verification_failure"] = exc.details
        if combined or any(r.get("success") for r in operation.get("imu_services", [])):
            recover_stopped_streams(operation, images, imu_controls, session, harness, config, emit)

    def pass_cycle():
        cycle["duration_seconds"] = time.monotonic() - cycle_started
        cycle["status"] = "passed"
        result["completed_cycles"] += 1
        emit(
            f"[PASS] Cycle={cycle_index} Duration={cycle['duration_seconds']:.2f}s",
            event="progress", current=cycle_index, cycle=cycle_index,
            total=args.run_count, phase="completed-cycle",
        )

    try:
        if args.save_image_count > 0:
            image_writer = ImageWriter(results_dir / "images")
        emit(
            f"[INFO] Test started | Mode={args.toggle_mode.upper()} "
            f"SaveCount={args.save_image_count} SkipFrames={config['skip_image_frames']}",
            event="phase", phase="starting",
        )
        emit(f"results dir: {results_dir}")
        emit("launch command: " + " ".join(shlex.quote(item) for item in command))
        session.start()
        with RosHarness(
            args.ros_version,
            "stream_toggle_stress_test",
            args.queue_size,
            enable_profile_switch=config["profile_switch_enabled"],
        ) as harness:
            if harness.rmw_implementation:
                result["rmw_implementation"] = harness.rmw_implementation
                emit(f"ROS2 middleware: {harness.rmw_implementation}")
            stage = "PREFLIGHT"
            targets, skipped = discover_stream_targets(
                session=session,
                harness=harness,
                explicit_topics=config["explicit_topics"],
                timeout=config["discovery_timeout"],
                settle_seconds=config["discovery_settle"],
            )
            if args.toggle_mode == "individual" and len({t.service for t in targets}) != len(targets):
                raise ValueError("Select one depth image per camera for individual stream toggles")
            result["targets"] = [asdict(target) for target in targets]
            result["skipped_image_topics"] = skipped
            camera_count = len({target.camera_namespace for target in targets})
            result["camera_count"] = camera_count
            save_targets_by_topic: Dict[str, List[SaveImageTarget]] = {
                target.topic: [] for target in targets
            }
            all_save_targets: List[SaveImageTarget] = []
            if image_writer is not None:
                save_targets_by_topic = build_save_image_targets(
                    targets,
                    config["save_image_topics"],
                    harness.get_topic_names_and_types(),
                )
                all_save_targets = [
                    save_target
                    for target in targets
                    for save_target in save_targets_by_topic[target.topic]
                ]
                result["save_image_topics"] = [
                    asdict(save_target) for save_target in all_save_targets
                ]
            service_types = harness.get_service_names_and_types()
            groups: List[StreamGroupTarget] = []
            if args.toggle_mode == "all":
                groups = build_stream_groups(targets, service_types)
                result["stream_groups"] = [asdict(group) for group in groups]
                emit(
                    "all-stream services: "
                    + ", ".join(group.service for group in groups)
                )
            profile_groups: Dict[str, List[StreamProfileGroup]] = {"A": [], "B": []}
            if config["profile_switch_enabled"]:
                for label in ("A", "B"):
                    if args.ros_version == "2":
                        config["profile_sets"][label] = bind_depth_topics(
                            config["profile_sets"][label], targets
                        )
                    profile_groups[label] = build_profile_groups(
                        config["profile_sets"][label], targets, service_types
                    )
                if args.ros_version == "2":
                    for group in profile_groups["A"]:
                        harness.prepare_profile_service(group.service, service_types[group.service])
                result["profile_groups"] = {
                    label: [asdict(group) for group in profile_groups[label]]
                    for label in ("A", "B")
                }
                profiles_b = {spec.topic: spec for spec in config["profile_sets"]["B"]}
                for spec in config["profile_sets"]["A"]:
                    emit(
                        f"[INFO] Profile={spec.topic} A={spec.display_value()} "
                        f"B={profiles_b[spec.topic].display_value()}"
                    )
            emit(
                f"[INFO] Cameras={camera_count} Streams=" + ", ".join(t.topic for t in targets),
                event="phase",
                phase="preflight",
            )
            monitored_topics = [target.topic for target in targets]
            if config["profile_switch_enabled"] and args.ros_version == "2":
                advertised = harness.get_topic_names_and_types()
                for spec in config["profile_sets"]["A"]:
                    raw = f"{spec.camera_namespace}/depth/image_unaligned"
                    if not spec.topic.endswith("/depth/image_raw") or raw not in advertised:
                        continue
                    if raw not in inactive_depth_images(harness, [spec.topic, raw]):
                        monitored_topics.append(raw)
                        skipped = [item for item in skipped if item["topic"] != raw]
                        emit(f"[INFO] Monitor unaligned depth alongside {spec.topic}")
                result["skipped_image_topics"] = skipped
            for item in skipped:
                emit(f"skip image topic {item['topic']}: {item['reason']}")
            diagnostics = StreamDiagnostics(logs_dir / "camera.launch.log", targets)
            diagnostics.subscribe(harness)
            monitor = StreamMonitor(harness, monitored_topics, diagnostics)
            if image_writer is not None:
                # Raw save topics are already subscribed by StreamMonitor. Reuse that
                # message stream so image saving does not double the DDS traffic and
                # starve verification callbacks. Only supplemental topics such as
                # /compressed need their own subscription.
                image_save_monitor = ImageSaveMonitor(
                    harness,
                    all_save_targets,
                    shared_monitor=monitor,
                )
            stage = "BASELINE"
            result["baseline"] = wait_for_initial_stability(
                session=session,
                harness=harness,
                monitor=monitor,
                stable_seconds=config["stream_on_preview"],
                max_gap_seconds=config["max_gap"],
                timeout=config["stream_timeout"],
            )
            result["baseline_driver_fps"] = diagnostics.capture_baseline()
            stage = "PREFLIGHT"
            camera_names = sorted({target.camera_name for target in targets})
            if args.imu_first:
                camera_names = sorted({t.camera_namespace.strip("/") for t in targets})
            configured_point_cloud_topics = expand_topic_templates(
                args.point_cloud_topic, camera_names
            )
            configured_imu_topics = expand_topic_templates(
                args.imu_topic, camera_names
            )
            point_cloud_topics, imu_topics, sensor_topic_cameras = (
                discover_sensor_topics(
                    harness=harness,
                    camera_names=camera_names,
                    point_cloud_topics=configured_point_cloud_topics,
                    imu_topics=configured_imu_topics,
                    timeout=config["discovery_timeout"],
                    ensure_running=session.assert_running,
                    settle_seconds=config["discovery_settle"],
                )
            )
            result["point_cloud_topics"] = point_cloud_topics
            if args.imu_first:
                imu_controls = build_imu_targets(targets, service_types, imu_topics)
            result["imu_topics"] = imu_topics
            sensor_monitor = (
                SensorCaptureMonitor(
                    harness=harness,
                    point_cloud_topics=point_cloud_topics,
                    imu_topics=imu_topics,
                    topic_cameras=sensor_topic_cameras,
                    output_root=results_dir / "images",
                    save_count=args.save_image_count,
                    active=False,
                )
                if point_cloud_topics or imu_topics
                else None
            )

            def capture_on_state_sensors():
                sensor_timeout = max(
                    config["save_image_timeout"],
                    2.0 * max(args.save_image_count, 1) + 5.0,
                )
                ok, snapshot, message = capture_sensor_artifacts(
                    harness=harness,
                    point_cloud_topics=point_cloud_topics,
                    imu_topics=imu_topics,
                    topic_cameras=sensor_topic_cameras,
                    output_root=results_dir / "images",
                    save_count=args.save_image_count,
                    timeout=sensor_timeout,
                    skip_frames=config["skip_image_frames"],
                    ensure_running=session.assert_running,
                    monitor=sensor_monitor,
                )
                if not ok:
                    raise StreamVerificationError(message, {"sensors": snapshot})
                result["saved_sensor_plot_count"] += sum(
                    len(row.get("files", [])) for row in snapshot
                )
                return snapshot

            def save_images_nonfatal(
                operation: Dict[str, Any],
                selected_targets: Sequence[SaveImageTarget],
            ) -> List[Dict[str, Any]]:
                if image_writer is None or image_save_monitor is None:
                    return []
                try:
                    return save_target_images(
                        session=session,
                        harness=harness,
                        monitor=image_save_monitor,
                        writer=image_writer,
                        targets=selected_targets,
                        count=args.save_image_count,
                        timeout=config["save_image_timeout"],
                        skip_frames=config["skip_image_frames"],
                    )
                except Exception as exc:  # noqa: BLE001
                    saved = list(exc.saved) if isinstance(exc, ImageSaveError) else []
                    warning = {
                        "cycle": cycle_index,
                        "action": "save-images",
                        "topics": [target.topic for target in selected_targets],
                        "message": str(exc),
                        "saved_count": len(saved),
                        "failures": (
                            list(exc.failures)
                            if isinstance(exc, ImageSaveError)
                            else []
                        ),
                    }
                    operation.setdefault("image_save_failures", []).append(warning)
                    result["warnings"].append(warning)
                    emit(
                        f"[WARN] Cycle={cycle_index} Topic={','.join(warning['topics'])} "
                        "Stage=IMAGE_SAVE Action=CONTINUE",
                        event="warning",
                        cycle=cycle_index,
                        action="save-images",
                        topics=warning["topics"],
                        error=str(exc),
                    )
                    timed_out = isinstance(exc, ImageSaveError) and not exc.failures
                    code = "SAVE_TIMEOUT" if timed_out else "SAVE_ERROR"
                    expected = args.save_image_count * len(selected_targets)
                    cause = f"Saved={len(saved)}/{expected}"
                    if code == "SAVE_TIMEOUT":
                        cause += f" Timeout={config['save_image_timeout']:g}s"
                    else:
                        cause += f" {' '.join(str(exc).split())}"
                    emit(f"[CAUSE] {code} | {cause}")
                    return saved

            profile_sequence = ("A", "B")
            if config["profile_switch_enabled"]:
                reader = ProfileReader(harness, config["service_timeout"], emit)
                reader.configure(config["profile_sets"]["A"], launch_args)
                config["profile_reader"] = reader
                baseline_profiles = reader.read(config["profile_sets"]["A"])
                if args.ros_version == "2":
                    for ns in {s.camera_namespace for s in config["profile_sets"]["A"]}:
                        group = [s for s in config["profile_sets"]["A"] if s.camera_namespace == ns]
                        if not any(s.topic in baseline_profiles or
                                   (s.width, s.height) != (profiles_b[s.topic].width, profiles_b[s.topic].height)
                                   for s in group):
                            raise ProfileReadbackError(
                                f"{ns}: FPS/format-only switches require active profile readback"
                            )
                result["initial_profile_checks"] = {
                    label: evaluate_profile_state(specs, result["baseline"], baseline_profiles)
                    for label, specs in config["profile_sets"].items()
                }
                initial_a = result["initial_profile_checks"]["A"]["all_profiles_match"]
                initial_b = result["initial_profile_checks"]["B"]["all_profiles_match"]
                if initial_a and not initial_b:
                    result["initial_profile_set"] = "A"
                    profile_sequence = ("B", "A")
                elif initial_b and not initial_a:
                    result["initial_profile_set"] = "B"
                    profile_sequence = ("A", "B")
                else:
                    result["initial_profile_set"] = "unknown"
            emit(
                f"[PASS] Baseline verified | PointCloud={len(point_cloud_topics)} IMU={len(imu_topics)}",
                event="phase", phase="running",
            )

            cycle_index = 0
            stop_requested = False
            while not stop_requested:
                if args.run_count is not None and cycle_index >= args.run_count:
                    break
                if (
                    cycle_index > 0
                    and deadline is not None
                    and time.monotonic() >= deadline
                ):
                    break
                cycle_index += 1
                cycle_started = time.monotonic()
                cycle = {
                    "cycle": cycle_index,
                    "status": "running",
                    "started_at": iso_now(),
                    "ended_at": "",
                    "operations": [],
                }
                result["cycles"].append(cycle)
                active_profile_specs: Sequence[StreamProfileSpec] = ()
                combined = args.imu_first and config["profile_switch_enabled"]
                if combined:
                    profile_label = profile_sequence[(cycle_index - 1) % 2]
                    cycle["profile_switch"] = {"profile_set": profile_label, "status": "pending", "services": []}
                elif config["profile_switch_enabled"]:
                    profile_label = profile_sequence[(cycle_index - 1) % 2]
                    active_profile_specs = config["profile_sets"][profile_label]
                    emit(
                        f"[INFO] Cycle={cycle_index} Switch to profile set {profile_label}",
                        event="progress",
                        current=cycle_index,
                        total=args.run_count,
                        cycle=cycle_index,
                        phase="switching-stream-profile",
                    )
                    stage = "PROFILE_SWITCH"
                    try:
                        cycle["profile_switch"] = apply_profile_set(
                            session=session,
                            harness=harness,
                            monitor=monitor,
                            groups=profile_groups[profile_label],
                            specs=active_profile_specs,
                            label=profile_label,
                            cycle_index=cycle_index,
                            service_timeout=config["service_timeout"],
                            retry_delay=config["service_retry_delay"],
                            stable_seconds=config["stream_on_preview"],
                            max_gap_seconds=config["max_gap"],
                            stream_timeout=config["stream_timeout"],
                            profile_reader=config["profile_reader"],
                            warnings=result["warnings"],
                            emit=emit,
                        )
                        cycle["profile_switch"]["status"] = "passed"
                        result["active_profile_set"] = profile_label
                    except (ProfileCallError, StreamVerificationError, ProfileReadbackError) as exc:
                        switch = {"profile_set": profile_label}
                        if isinstance(exc, ProfileCallError):
                            switch.update(service=exc.service, attempts=exc.attempts)
                        else:
                            stage = "PROFILE_VERIFY"
                        cycle["profile_switch"] = switch
                        fail_cycle(exc, switch)
                        cycle["ended_at"] = iso_now()
                        if not args.continue_on_failure:
                            raise
                        continue
                if args.toggle_mode == "all":
                    operation = {
                        "index": 1,
                        "mode": "all",
                        "topics": [target.topic for target in targets],
                        "services": [group.service for group in groups],
                        "status": "running",
                        "started_at": iso_now(),
                        "ended_at": "",
                        "disable_services": [],
                        "enable_services": [],
                        "images": [],
                        "sensors": [],
                    }
                    cycle["operations"].append(operation)
                    emit(
                        f"[INFO] Cycle={cycle_index} Disable all streams",
                        event="progress",
                        current=cycle_index,
                        total=args.run_count,
                        cycle=cycle_index,
                        phase="disabling-all",
                    )
                    stage = "STREAM_OFF_SERVICE"
                    try:
                        if combined:
                            stage = "PROFILE_SWITCH"
                            active_profile_specs = switch_live_profiles(
                                profile_groups[profile_label], active_profile_specs, cycle, operation,
                                imu_controls, config, session, harness, monitor, result["warnings"], emit,
                            )
                            if cycle["profile_switch"]["status"] == "passed":
                                result["active_profile_set"] = profile_label
                            stage = "STREAM_OFF_SERVICE"
                        if args.imu_first:
                            toggle_imus(imu_controls.values(), False, operation,
                                        session, harness, config, emit)
                            emit("disable image streams")
                        for group in groups:
                            disable = call_toggle_with_retry(
                                session=session,
                                harness=harness,
                                target=group,
                                enabled=False,
                                timeout=config["service_timeout"],
                                retry_delay=config["service_retry_delay"],
                            )
                            disable["camera_namespace"] = group.camera_namespace
                            disable["service"] = group.service
                            operation["disable_services"].append(disable)
                            if disable["retried"]:
                                warning = {
                                    "cycle": cycle_index,
                                    "camera_namespace": group.camera_namespace,
                                    "action": "disable-all",
                                    "message": (
                                        f"[WARN] Cycle={cycle_index} Service={group.service} Retry succeeded"
                                    ),
                                }
                                result["warnings"].append(warning)
                                emit(warning["message"])
                        stage = "STREAM_OFF_VERIFY"
                        monitor.reset_window()
                        operation["disabled_state"] = wait_for_all_disabled_state(
                            session=session,
                            harness=harness,
                            monitor=monitor,
                            stop_stable_seconds=config["stream_off"],
                            timeout=config["stream_timeout"],
                        )

                        emit(
                            f"[INFO] Cycle={cycle_index} Enable all streams",
                            event="progress",
                            current=cycle_index,
                            total=args.run_count,
                            cycle=cycle_index,
                            phase="enabling-all",
                        )
                        stage = "STREAM_ON_SERVICE"
                        if args.imu_first:
                            toggle_imus(imu_controls.values(), True, operation,
                                        session, harness, config, emit)
                            emit("enable image streams")
                        for group in groups:
                            enable = call_toggle_with_retry(
                                session=session,
                                harness=harness,
                                target=group,
                                enabled=True,
                                timeout=config["service_timeout"],
                                retry_delay=config["service_retry_delay"],
                            )
                            enable["camera_namespace"] = group.camera_namespace
                            enable["service"] = group.service
                            operation["enable_services"].append(enable)
                            if enable["retried"]:
                                warning = {
                                    "cycle": cycle_index,
                                    "camera_namespace": group.camera_namespace,
                                    "action": "enable-all",
                                    "message": (
                                        f"[WARN] Cycle={cycle_index} Service={group.service} Retry succeeded"
                                    ),
                                }
                                result["warnings"].append(warning)
                                emit(warning["message"])
                        if image_writer is not None and image_save_monitor is not None:
                            for target in targets:
                                images = save_images_nonfatal(
                                    operation,
                                    save_targets_by_topic[target.topic],
                                )
                                operation["images"].extend(images)
                                result["saved_image_count"] += len(images)
                        stage = "STREAM_ON_VERIFY"
                        operation["enabled_state"] = (
                            wait_for_enabled_state_with_subscription_recovery(
                                session=session,
                                harness=harness,
                                monitor=monitor,
                                stable_seconds=config["stream_on_preview"],
                                max_gap_seconds=config["max_gap"],
                                timeout=config["stream_timeout"],
                                cycle_index=cycle_index,
                                operation_label="all streams",
                                warnings=result["warnings"],
                                emit=emit,
                            )
                        )
                        if active_profile_specs:
                            stage = "PROFILE_VERIFY"
                            operation["profile_state_after_toggle"] = verify_profile_snapshot(
                                active_profile_specs,
                                operation["enabled_state"]["topics"],
                                config["profile_reader"],
                            )
                        stage = "SENSOR_VERIFY"
                        operation["sensors"] = capture_on_state_sensors()
                        operation["status"] = "passed"
                        result["completed_operations"] += len(targets)
                    except BaseException as exc:
                        operation["status"] = (
                            "interrupted" if INTERRUPTED else "failed"
                        )
                        operation["error"] = str(exc)
                        if args.imu_first:
                            recover_operation(exc, operation, groups)
                        cycle["error"] = str(exc)
                        if isinstance(exc, ToggleCallError) and exc.service in operation["services"]:
                            key = "enable_services" if exc.enabled else "disable_services"
                            operation[key].append(
                                {
                                    "success": False,
                                    "retried": True,
                                    "service": exc.service,
                                    "attempts": exc.attempts,
                                }
                            )
                        if isinstance(exc, (KeyboardInterrupt, SystemExit)) or INTERRUPTED:
                            raise
                        fail_cycle(exc, operation)
                        if not args.continue_on_failure:
                            raise
                    finally:
                        operation["ended_at"] = iso_now()
                    cycle["ended_at"] = iso_now()
                    if cycle["status"] == "running":
                        pass_cycle()
                    continue
                for target_index, target in enumerate(targets, start=1):
                    if (
                        cycle_index > 1
                        and deadline is not None
                        and time.monotonic() >= deadline
                    ):
                        cycle["status"] = "partial"
                        stop_requested = True
                        break
                    operation = {
                        "index": target_index,
                        "topic": target.topic,
                        "service": target.service,
                        "status": "running",
                        "started_at": iso_now(),
                        "ended_at": "",
                        "images": [],
                        "sensors": [],
                    }
                    cycle["operations"].append(operation)
                    emit(
                        f"[INFO] Cycle={cycle_index} Disable {target.topic}",
                        event="progress",
                        **individual_progress_fields(
                            cycle_index, args.run_count, target_index, len(targets)
                        ),
                        phase="disabling",
                    )
                    stage = "STREAM_OFF_SERVICE"
                    try:
                        if combined:
                            stage = "PROFILE_SWITCH"
                            active_profile_specs = switch_live_profiles(
                                profile_groups[profile_label], active_profile_specs, cycle, operation,
                                imu_controls, config, session, harness, monitor, result["warnings"], emit,
                            )
                            if cycle["profile_switch"]["status"] == "passed":
                                result["active_profile_set"] = profile_label
                            stage = "STREAM_OFF_SERVICE"
                        if args.imu_first:
                            toggle_imus([imu_controls[target.camera_namespace]], False, operation,
                                        session, harness, config, emit)
                            emit(f"disable image via {target.service}")
                        disable = call_toggle_with_retry(
                            session=session,
                            harness=harness,
                            target=target,
                            enabled=False,
                            timeout=config["service_timeout"],
                            retry_delay=config["service_retry_delay"],
                        )
                        operation["disable_service"] = disable
                        if disable["retried"]:
                            warning = {
                                "cycle": cycle_index,
                                "topic": target.topic,
                                "action": "disable",
                                "message": (
                                    f"[WARN] Cycle={cycle_index} Service={target.service} Retry succeeded"
                                ),
                            }
                            result["warnings"].append(warning)
                            emit(warning["message"])
                        stage = "STREAM_OFF_VERIFY"
                        monitor.reset_window()
                        operation["disabled_state"] = wait_for_disabled_state(
                            session=session,
                            harness=harness,
                            monitor=monitor,
                            target_topic=target.topic,
                            stop_stable_seconds=config["stream_off"],
                            stable_seconds=config["stream_off"],
                            max_gap_seconds=config["max_gap"],
                            timeout=config["stream_timeout"],
                        )

                        emit(
                            f"[INFO] Cycle={cycle_index} Enable {target.topic}",
                            event="progress",
                            **individual_progress_fields(
                                cycle_index, args.run_count, target_index, len(targets)
                            ),
                            phase="enabling",
                        )
                        stage = "STREAM_ON_SERVICE"
                        if args.imu_first:
                            toggle_imus([imu_controls[target.camera_namespace]], True, operation,
                                        session, harness, config, emit)
                            emit(f"enable image via {target.service}")
                        enable = call_toggle_with_retry(
                            session=session,
                            harness=harness,
                            target=target,
                            enabled=True,
                            timeout=config["service_timeout"],
                            retry_delay=config["service_retry_delay"],
                        )
                        operation["enable_service"] = enable
                        if enable["retried"]:
                            warning = {
                                "cycle": cycle_index,
                                "topic": target.topic,
                                "action": "enable",
                                "message": (
                                    f"[WARN] Cycle={cycle_index} Service={target.service} Retry succeeded"
                                ),
                            }
                            result["warnings"].append(warning)
                            emit(warning["message"])
                        if image_writer is not None and image_save_monitor is not None:
                            operation["images"] = save_images_nonfatal(
                                operation,
                                save_targets_by_topic[target.topic],
                            )
                            result["saved_image_count"] += len(operation["images"])
                        stage = "STREAM_ON_VERIFY"
                        operation["enabled_state"] = (
                            wait_for_enabled_state_with_subscription_recovery(
                                session=session,
                                harness=harness,
                                monitor=monitor,
                                stable_seconds=config["stream_on_preview"],
                                max_gap_seconds=config["max_gap"],
                                timeout=config["stream_timeout"],
                                cycle_index=cycle_index,
                                operation_label=target.topic,
                                warnings=result["warnings"],
                                emit=emit,
                            )
                        )
                        if active_profile_specs:
                            stage = "PROFILE_VERIFY"
                            operation["profile_state_after_toggle"] = verify_profile_snapshot(
                                active_profile_specs,
                                operation["enabled_state"]["topics"],
                                config["profile_reader"],
                            )
                        stage = "SENSOR_VERIFY"
                        operation["sensors"] = capture_on_state_sensors()
                        operation["status"] = "passed"
                        result["completed_operations"] += 1
                    except BaseException as exc:
                        operation["status"] = (
                            "interrupted" if INTERRUPTED else "failed"
                        )
                        operation["error"] = str(exc)
                        if args.imu_first:
                            recover_operation(exc, operation, [target])
                        cycle["error"] = str(exc)
                        if isinstance(exc, ToggleCallError) and exc.service == target.service:
                            key = "enable_service" if exc.enabled else "disable_service"
                            operation[key] = {
                                "success": False,
                                "retried": True,
                                "attempts": exc.attempts,
                            }
                        if isinstance(exc, (KeyboardInterrupt, SystemExit)) or INTERRUPTED:
                            raise
                        fail_cycle(exc, operation)
                        if not args.continue_on_failure:
                            raise
                    finally:
                        operation["ended_at"] = iso_now()
                cycle["ended_at"] = iso_now()
                if cycle["status"] == "running":
                    pass_cycle()
    except KeyboardInterrupt:
        result["status"] = "interrupted"
        emit("test interrupted by user")
        if result["cycles"] and result["cycles"][-1]["status"] == "running":
            result["cycles"][-1]["status"] = "interrupted"
            result["cycles"][-1]["ended_at"] = iso_now()
    except Exception as exc:  # noqa: BLE001
        if INTERRUPTED:
            result["status"] = "interrupted"
            emit("test interrupted by user")
        else:
            result["status"] = "failed"
            result["error"] = str(exc)
            if isinstance(exc, StreamVerificationError):
                result["verification_failure"] = exc.details
            if exc is not reported_error:
                active = result["cycles"][-1] if result["cycles"] else None
                if active and active["status"] == "running":
                    fail_cycle(exc, active, fatal=True)
                    active["ended_at"] = iso_now()
                else:
                    report_failure(emit, result, exc, stage, result["targets"], config, diagnostics)
        if result["cycles"] and result["cycles"][-1]["status"] == "running":
            result["cycles"][-1]["status"] = result["status"]
            result["cycles"][-1]["ended_at"] = iso_now()
    finally:
        if image_save_monitor is not None:
            try:
                image_save_monitor.close()
            except Exception as exc:  # noqa: BLE001
                result.setdefault("cleanup_errors", []).append(str(exc))
        if image_writer is not None:
            try:
                image_writer.close()
            except Exception as exc:  # noqa: BLE001
                result.setdefault("cleanup_errors", []).append(str(exc))
        if monitor is not None:
            try:
                monitor.close()
            except Exception as exc:  # noqa: BLE001
                result.setdefault("cleanup_errors", []).append(str(exc))
        emit("[INFO] Stopping camera", event="phase", phase="stopping")
        try:
            session.stop()
        except Exception as exc:  # noqa: BLE001
            result.setdefault("cleanup_errors", []).append(str(exc))
            if result["status"] == "passed":
                result["status"] = "failed"
                result["error"] = f"failed to stop launch cleanly: {exc}"
            emit(f"[FAIL] Stage=CLEANUP Error={exc}", level="error")
        result["elapsed_seconds"] = time.monotonic() - test_started_monotonic
        stats = build_result_statistics(result)
        result["statistics"] = stats
        (results_dir / "summary.md").write_text(build_summary(result), encoding="utf-8")
        counts = (
            f"[INFO] Total={stats['attempted_cycles']} Passed={stats['passed_cycles']} "
            f"Failed={stats['failed_cycles']} Recovered={stats['recovery_successes']}"
        )
        if stats["partial_cycles"]:
            counts += f" Partial={stats['partial_cycles']}"
        if stats["interrupted_cycles"]:
            counts += f" Interrupted={stats['interrupted_cycles']}"
        emit(counts)
        outcome = {"passed": "PASS", "failed": "FAIL", "interrupted": "INTERRUPTED"}[result["status"]]
        emit(
            f"[{outcome}] Test finished | Duration={result['elapsed_seconds']:.2f}s",
            event="completed",
            status=result["status"],
        )
        payload = contract_result(
            test_id=TEST_ID,
            run_id=run_id,
            started_at=started_at,
            ended_at=iso_now(),
            request=namespace_request(args),
            details=result,
            summary={
                "attempted_cycles": result["statistics"]["attempted_cycles"],
                "passed_cycles": result["statistics"]["passed_cycles"],
                "failed_cycles": result["statistics"]["failed_cycles"],
                "recovery_successes": result["statistics"]["recovery_successes"],
                "recovery_failures": result["statistics"]["recovery_failures"],
                "warning_count": len(result["warnings"]),
                "completed_cycles": result["completed_cycles"],
                "completed_operations": result["completed_operations"],
                "saved_image_count": result["saved_image_count"],
                "saved_sensor_plot_count": result["saved_sensor_plot_count"],
            },
            artifacts=artifact_list(results_dir),
        )
        atomic_write_json(results_dir / "result.json", payload)
        signal.signal(signal.SIGINT, previous_sigint_handler)

    if result["status"] == "passed":
        return 0
    if result["status"] == "interrupted":
        return 130
    return 1


def parse_args(argv: Optional[Sequence[str]] = None):
    parser = argparse.ArgumentParser(
        description=(
            "Stress-test individual or all-stream camera toggles, optionally alternate "
            "resolution/FPS/format profiles, and verify recovery."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python3 ./stream_toggle_stress_test/stream_toggle_stress_test.py "
            "--ros-version 2 --driver-setup /path/to/install/setup.bash "
            "--launch-file gemini_330_series.launch.py --camera name=camera "
            "--duration 1h\n\n"
            "  python3 ./stream_toggle_stress_test/stream_toggle_stress_test.py "
            "--launch-file /path/to/multi_camera.launch.py "
            "--image-topic /camera_01/color/image_raw "
            "--image-topic /camera_02/depth/image_raw --run-count 10\n"
        ),
    )
    parser.add_argument(
        "--ros-version", choices=("1", "2"), default=os.environ.get("ROS_VERSION", "2")
    )
    parser.add_argument("--ros-setup", default=os.environ.get("ORBBEC_ROS_SETUP", ""))
    parser.add_argument(
        "--driver-setup",
        default=os.environ.get(
            "ORBBEC_DRIVER_SETUP", os.environ.get("ORBBEC_CAMERA_SETUP", "")
        ),
    )
    parser.add_argument("--launch-package", default="orbbec_camera")
    parser.add_argument("--launch-file", required=True)
    parser.add_argument(
        "--launch-arg", action="append", default=[], help="Extra launch arg, KEY=VALUE or KEY:=VALUE"
    )
    parser.add_argument(
        "--sdk-log-level",
        choices=("debug", "info", "warn", "error", "fatal", "none"),
        default="debug",
    )
    parser.add_argument(
        "--camera",
        action="append",
        default=[],
        help=(
            "Optional single-camera launch arguments as comma-separated KEY=VALUE fields. "
            "Do not use for a preconfigured multi-camera launch."
        ),
    )
    parser.add_argument(
        "--image-topic",
        action="append",
        default=[],
        help=(
            "Required sensor_msgs/Image topic; repeat to select streams. If omitted, "
            "all raw image topics with matching toggle services are auto-discovered."
        ),
    )
    parser.add_argument(
        "--save-image-topic",
        action="append",
        default=[],
        help=(
            "Image topic to save; repeat to save raw PNG and/or the matching "
            "image_raw/compressed payload. Defaults to selected raw image topics."
        ),
    )
    parser.add_argument(
        "--point-cloud-topic",
        action="append",
        default=[],
        help=(
            "PointCloud2 topic to require during each enabled state; can repeat and "
            "supports {camera}. When omitted, topics are discovered before cycling."
        ),
    )
    parser.add_argument(
        "--imu-topic",
        action="append",
        default=[],
        help=(
            "Imu topic to require during each enabled state; can repeat and supports "
            "{camera}. When omitted, topics are discovered before cycling."
        ),
    )
    parser.add_argument(
        "--imu-first",
        action="store_true",
        help="Toggle IMU first. For A/B, pause IMU during the profile switch, "
        "verify, then toggle and recheck (ROS 2 only)",
    )
    parser.add_argument(
        "--toggle-mode",
        choices=("individual", "all"),
        default=None,
        help=(
            "individual toggles one stream at a time; all uses each camera's "
            "set_streams_enable service (default: all for ROS 2, individual for ROS 1)"
        ),
    )
    parser.add_argument(
        "--switch-stream-profile",
        type=int,
        choices=(0, 1),
        default=0,
        help="0 keeps launch stream profiles; 1 alternates configured profile sets A and B",
    )
    parser.add_argument(
        "--stream-profile-a",
        action="append",
        default=[],
        metavar="TOPIC=WIDTHxHEIGHT@FPS[:FORMAT]",
        help="Profile-set A entry with optional SDK format; repeat for streams/cameras",
    )
    parser.add_argument(
        "--stream-profile-b",
        action="append",
        default=[],
        metavar="TOPIC=WIDTHxHEIGHT@FPS[:FORMAT]",
        help="Profile-set B entry with optional SDK format; repeat for streams/cameras",
    )
    parser.add_argument(
        "--duration",
        default="",
        help="Maximum duration; at least one of --duration or --run-count is required",
    )
    parser.add_argument(
        "--run-count",
        type=int,
        default=None,
        help="Maximum completed cycles; at least one of --duration or --run-count is required",
    )
    parser.add_argument(
        "--continue-on-failure",
        action="store_true",
        help="Continue with the next cycle after a failed cycle (default: stop)",
    )
    parser.add_argument("--topic-discovery-timeout", default="30")
    parser.add_argument("--topic-discovery-settle", default="2")
    parser.add_argument(
        "--stream-off-seconds",
        "--stop-stable-seconds",
        dest="stream_off_seconds",
        default="4",
        help="Seconds to keep and verify the selected stream(s) off",
    )
    parser.add_argument(
        "--stream-on-preview-seconds",
        "--stable-seconds",
        dest="stream_on_preview_seconds",
        default="4",
        help="Seconds to preview and continuously verify streams after enabling",
    )
    parser.add_argument("--stream-timeout", default="20")
    parser.add_argument("--max-gap-seconds", default="1.5")
    parser.add_argument("--service-timeout", default="15")
    parser.add_argument("--service-retry-delay", default="1")
    parser.add_argument(
        "--save-image-count",
        type=int,
        default=1,
        help=(
            "Artifacts per topic for each enabled state (image/IMU PNG, point "
            "cloud PLY); 0 keeps validation but disables saving"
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
    parser.add_argument("--save-image-timeout", default="30")
    parser.add_argument(
        "--queue-size",
        type=int,
        default=10,
        help=(
            "subscriber queue depth (ROS1 queue_size; ROS2 RELIABLE KEEP_LAST depth)"
        ),
    )
    parser.add_argument("--results-dir", default="")
    parser.add_argument("--version", action="version", version=f"%(prog)s {TOOL_VERSION}")
    args = parser.parse_args(argv)
    if args.toggle_mode is None:
        args.toggle_mode = "all" if args.ros_version == "2" else "individual"
    return args


def main() -> None:
    try:
        sys.exit(run(parse_args()))
    except ValueError as exc:
        print(f"[{timestamp()}] [FAIL] Stage=ARGUMENT Error={exc}", file=sys.stderr, flush=True)
        sys.exit(2)
    except KeyboardInterrupt:
        print(f"[{timestamp()}] test interrupted by user", flush=True)
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        if INTERRUPTED:
            print(f"[{timestamp()}] test interrupted by user", flush=True)
            sys.exit(130)
        print(f"[{timestamp()}] [FAIL] Stage=SETUP Error={exc}", file=sys.stderr, flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
