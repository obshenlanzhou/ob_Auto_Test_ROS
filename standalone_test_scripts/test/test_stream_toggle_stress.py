from __future__ import annotations

import importlib.util
import json
import sys
import threading
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "stream_toggle_stress_test" / "stream_toggle_stress_test.py"


def load_script():
    module_name = "standalone_stream_toggle_stress_test"
    spec = importlib.util.spec_from_file_location(module_name, SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


def test_stream_target_mapping_supports_nested_camera_namespace():
    module = load_script()

    target = module.stream_target_from_topic("/rig/camera_01/left_ir/image_raw")

    assert target.topic == "/rig/camera_01/left_ir/image_raw"
    assert target.camera_namespace == "/rig/camera_01"
    assert target.camera_name == "rig_camera_01"
    assert target.stream == "left_ir"
    assert target.service == "/rig/camera_01/toggle_left_ir"


@pytest.mark.parametrize(
    "topic",
    ["/camera/color/compressed", "/color/image_raw", "/camera/depth/image_unaligned"],
)
def test_stream_target_mapping_rejects_nonstandard_topics(topic):
    module = load_script()

    with pytest.raises(ValueError):
        module.stream_target_from_topic(topic)


def test_auto_discovery_filters_derived_and_incompatible_services():
    module = load_script()
    topic_types = {
        "/camera/color/image_raw": ["sensor_msgs/msg/Image"],
        "/camera/depth/image_raw": ["sensor_msgs/msg/Image"],
        "/camera/depth_to_color/image_raw": ["sensor_msgs/msg/Image"],
        "/camera/color/image_raw/compressed": ["sensor_msgs/msg/CompressedImage"],
    }
    service_types = {
        "/camera/toggle_color": ["std_srvs/srv/SetBool"],
        "/camera/toggle_depth": ["other_msgs/srv/SetBool"],
    }

    targets, skipped = module.evaluate_discovery(topic_types, service_types)

    assert [target.topic for target in targets] == ["/camera/color/image_raw"]
    reasons = {item["topic"]: item["reason"] for item in skipped}
    assert "not advertised" in reasons["/camera/depth_to_color/image_raw"]
    assert "incompatible type" in reasons["/camera/depth/image_raw"]
    assert "/camera/color/image_raw/compressed" not in reasons


def test_explicit_targets_are_strict_and_deterministically_sorted():
    module = load_script()
    explicit = ["/camera_02/depth/image_raw", "/camera_01/color/image_raw"]
    topic_types = {
        topic: ["sensor_msgs/Image"]
        for topic in explicit
    }
    service_types = {
        "/camera_01/toggle_color": ["std_srvs/SetBool"],
        "/camera_02/toggle_depth": ["std_srvs/SetBool"],
    }

    targets, errors = module.evaluate_explicit_targets(
        explicit, topic_types, service_types
    )

    assert not errors
    assert [target.topic for target in targets] == [
        "/camera_01/color/image_raw",
        "/camera_02/depth/image_raw",
    ]

    _, missing_errors = module.evaluate_explicit_targets(
        ["/camera_03/color/image_raw"], topic_types, service_types
    )
    assert missing_errors == ["image topic not advertised: /camera_03/color/image_raw"]


def test_all_stream_groups_require_one_set_bool_service_per_camera():
    module = load_script()
    targets = [
        module.stream_target_from_topic("/camera_02/depth/image_raw"),
        module.stream_target_from_topic("/camera_01/depth/image_raw"),
        module.stream_target_from_topic("/camera_01/color/image_raw"),
    ]
    service_types = {
        "/camera_01/set_streams_enable": ["std_srvs/srv/SetBool"],
        "/camera_02/set_streams_enable": ["std_srvs/srv/SetBool"],
    }

    groups = module.build_stream_groups(targets, service_types)

    assert [group.camera_namespace for group in groups] == ["/camera_01", "/camera_02"]
    assert groups[0].service == "/camera_01/set_streams_enable"
    assert groups[0].topics == (
        "/camera_01/color/image_raw",
        "/camera_01/depth/image_raw",
    )
    with pytest.raises(RuntimeError, match="/camera_02/set_streams_enable"):
        module.build_stream_groups(targets, {"/camera_01/set_streams_enable": ["std_srvs/SetBool"]})


def test_all_stream_groups_scale_to_four_discovered_camera_namespaces():
    module = load_script()
    camera_namespaces = [f"/camera_{index:02d}" for index in range(1, 5)]
    targets = [
        module.stream_target_from_topic(f"{namespace}/color/image_raw")
        for namespace in camera_namespaces
    ]
    service_types = {
        f"{namespace}/set_streams_enable": ["std_srvs/srv/SetBool"]
        for namespace in camera_namespaces
    }

    groups = module.build_stream_groups(targets, service_types)

    assert [group.camera_namespace for group in groups] == camera_namespaces
    assert [group.topics for group in groups] == [
        (f"{namespace}/color/image_raw",) for namespace in camera_namespaces
    ]


def test_toggle_mode_defaults_by_ros_version_and_accepts_explicit_override():
    module = load_script()

    assert (
        module.parse_args(
            ["--launch-file", "test.launch.py", "--ros-version", "2"]
        ).toggle_mode
        == "all"
    )
    assert (
        module.parse_args(
            ["--launch-file", "test.launch", "--ros-version", "1"]
        ).toggle_mode
        == "individual"
    )
    assert (
        module.parse_args(
            ["--launch-file", "test.launch.py", "--toggle-mode", "individual"]
        ).toggle_mode
        == "individual"
    )


def test_ros2_executor_thread_tuning_is_not_exposed_by_cli():
    module = load_script()

    args = module.parse_args(["--launch-file", "test.launch.py"])

    assert not hasattr(args, "executor_threads")


def test_individual_progress_fields_keep_cycle_and_stream_positions_separate():
    module = load_script()

    assert module.individual_progress_fields(53, 3000, 2, 2) == {
        "current": 53,
        "total": 3000,
        "cycle": 53,
        "stream_index": 2,
        "stream_total": 2,
    }


def test_stream_off_and_on_preview_times_default_to_four_and_keep_legacy_aliases():
    module = load_script()

    defaults = module.validate_args(
        module.parse_args(["--launch-file", "test.launch.py", "--run-count", "1"])
    )
    configured = module.validate_args(
        module.parse_args(
            [
                "--launch-file",
                "test.launch.py",
                "--run-count",
                "1",
                "--stream-off-seconds",
                "2.5",
                "--stream-on-preview-seconds",
                "7",
            ]
        )
    )
    legacy = module.parse_args(
        [
            "--launch-file",
            "test.launch.py",
            "--stop-stable-seconds",
            "3",
            "--stable-seconds",
            "8",
        ]
    )

    assert defaults["stream_off"] == 4.0
    assert defaults["stream_on_preview"] == 4.0
    assert configured["stream_off"] == 2.5
    assert configured["stream_on_preview"] == 7.0
    assert legacy.stream_off_seconds == "3"
    assert legacy.stream_on_preview_seconds == "8"


def test_save_image_topics_accept_raw_and_matching_compressed_sources():
    module = load_script()

    config = module.validate_args(
        module.parse_args(
            [
                "--launch-file",
                "test.launch.py",
                "--run-count",
                "1",
                "--image-topic",
                "/camera/color/image_raw",
                "--save-image-topic",
                "/camera/color/image_raw",
                "--save-image-topic",
                "/camera/color/image_raw/compressed",
            ]
        )
    )

    assert config["save_image_topics"] == [
        "/camera/color/image_raw",
        "/camera/color/image_raw/compressed",
    ]


def test_stream_profile_parser_supports_nested_namespace_and_camera_placeholder():
    module = load_script()

    nested = module.parse_stream_profile_spec(
        "/rig/camera_01/color/image_raw=1280x720@30:mjpg"
    )
    templated = module.parse_stream_profile_spec(
        "/{camera}/depth/image_raw=640X480@15", "camera_02"
    )

    assert (nested.camera_namespace, nested.stream) == ("/rig/camera_01", "color")
    assert (nested.width, nested.height, nested.fps) == (1280, 720, 30)
    assert nested.format == "MJPG"
    assert templated.topic == "/camera_02/depth/image_raw"
    assert (templated.width, templated.height, templated.fps) == (640, 480, 15)
    assert templated.format == ""
    with pytest.raises(ValueError, match="WIDTHxHEIGHT@FPS"):
        module.parse_stream_profile_spec("/camera/color/image_raw=640x480")


def test_stream_profile_switch_requires_two_different_matching_sets():
    module = load_script()
    common = [
        "--launch-file",
        "test.launch.py",
        "--run-count",
        "1",
        "--switch-stream-profile",
        "1",
        "--stream-profile-a",
        "/camera/color/image_raw=1280x720@30",
    ]

    with pytest.raises(ValueError, match="requires both"):
        module.validate_args(module.parse_args(common))
    with pytest.raises(ValueError, match="same topics"):
        module.validate_args(
            module.parse_args(
                common
                + [
                    "--stream-profile-b",
                    "/camera/depth/image_raw=640x480@30",
                ]
            )
        )
    with pytest.raises(ValueError, match="must be different"):
        module.validate_args(
            module.parse_args(
                common
                + [
                    "--stream-profile-b",
                    "/camera/color/image_raw=1280x720@30",
                ]
            )
        )

    config = module.validate_args(
        module.parse_args(
            common
            + [
                "--stream-profile-b",
                "/camera/color/image_raw=640x480@15",
            ]
        )
    )
    assert config["profile_switch_enabled"] is True
    assert config["profile_sets"]["B"][0].fps == 15

    format_only = module.validate_args(
        module.parse_args(
            [
                "--launch-file",
                "test.launch.py",
                "--run-count",
                "1",
                "--switch-stream-profile",
                "1",
                "--stream-profile-a",
                "/camera/color/image_raw=640x480@30:BGR",
                "--stream-profile-b",
                "/camera/color/image_raw=640x480@30:RGB888",
            ]
        )
    )
    assert format_only["profile_sets"]["A"][0].format == "BGR"
    assert format_only["profile_sets"]["B"][0].format == "RGB888"
    with pytest.raises(ValueError, match="cannot be distinguished"):
        module.validate_args(
            module.parse_args(
                [
                    "--ros-version", "1",
                    "--launch-file",
                    "test.launch.py",
                    "--run-count",
                    "1",
                    "--switch-stream-profile",
                    "1",
                    "--stream-profile-a",
                    "/camera/color/image_raw=640x480@30:MJPG",
                    "--stream-profile-b",
                    "/camera/color/image_raw=640x480@30:RGB888",
                ]
            )
        )


def test_profile_groups_require_service_and_selected_target():
    module = load_script()
    targets = [module.stream_target_from_topic("/camera_01/color/image_raw")]
    spec = module.parse_stream_profile_spec(
        "/camera_01/color/image_raw=1280x720@30"
    )
    services = {
        "/camera_01/set_stream_profile": [
            "orbbec_camera_msgs/srv/SetStreamProfile"
        ]
    }

    groups = module.build_profile_groups([spec], targets, services)

    assert len(groups) == 1
    assert groups[0].service == "/camera_01/set_stream_profile"
    assert groups[0].profiles == (spec,)
    with pytest.raises(RuntimeError, match="not advertised"):
        module.build_profile_groups([spec], targets, {})
    other = module.parse_stream_profile_spec(
        "/camera_02/color/image_raw=1280x720@30"
    )
    with pytest.raises(RuntimeError, match="not a selected target"):
        module.build_profile_groups([other], targets, services)


def test_profile_state_checks_resolution_without_fps_statistics():
    module = load_script()
    spec = module.parse_stream_profile_spec("/camera/color/image_raw=640x480@30")

    passed = module.evaluate_profile_state(
        [spec],
        [
            {
                "topic": spec.topic,
                "width": 640,
                "height": 480,
            }
        ],
    )
    bad_resolution = module.evaluate_profile_state(
        [spec],
        [
            {
                "topic": spec.topic,
                "width": 1280,
                "height": 720,
            }
        ],
    )

    assert passed["all_profiles_match"] is True
    assert bad_resolution["all_profiles_match"] is False
    assert "actual_fps" not in passed["profiles"][0]
    assert "fps_match" not in passed["profiles"][0]


def test_profile_state_does_not_match_ros_encoding_to_sdk_format():
    module = load_script()
    color = module.parse_stream_profile_spec(
        "/camera/color/image_raw=640x480@30:MJPG"
    )
    depth = module.parse_stream_profile_spec(
        "/camera/depth/image_raw=640x480@30:Y16"
    )
    snapshot = [
        {
            "topic": color.topic,
            "width": 640,
            "height": 480,
            "encoding": "rgb8",
        },
        {
            "topic": depth.topic,
            "width": 640,
            "height": 480,
            "encoding": "16UC1",
        },
    ]

    passed = module.evaluate_profile_state([color, depth], snapshot)
    snapshot[0]["encoding"] = "mono16"
    different_encoding = module.evaluate_profile_state([color, depth], snapshot)

    assert passed["all_profiles_match"] is True
    assert passed["profiles"][0]["expected_format"] == "MJPG"
    assert passed["profiles"][0]["actual_encoding"] == "rgb8"
    assert passed["profiles"][0]["format_encoding_checked"] is False
    assert different_encoding["all_profiles_match"] is True


def test_profile_service_retries_once_and_reports_degraded_success():
    module = load_script()
    spec = module.parse_stream_profile_spec("/camera/color/image_raw=640x480@30")
    group = module.StreamProfileGroup(
        camera_namespace="/camera",
        camera_name="camera",
        service="/camera/set_stream_profile",
        profiles=(spec,),
    )

    class Session:
        def assert_running(self):
            pass

    class Harness:
        calls = 0

        def call_set_stream_profile(self, service, profiles, timeout):
            assert service == group.service
            assert profiles == (spec,)
            assert timeout == 15
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("first call timed out")
            return {"success": True, "message": "success"}

    sleeps = []
    result = module.call_profile_with_retry(
        session=Session(),
        harness=Harness(),
        group=group,
        timeout=15,
        retry_delay=1,
        sleep=sleeps.append,
    )

    assert result["retried"] is True
    assert result["had_timeout"] is True
    assert result["recovered_as_already_active"] is False
    assert [attempt["success"] for attempt in result["attempts"]] == [False, True]
    assert sleeps == [1]


def test_profile_service_timeout_then_already_active_is_recovered():
    module = load_script()
    spec = module.parse_stream_profile_spec("/camera/color/image_raw=640x480@30")
    group = module.StreamProfileGroup(
        camera_namespace="/camera",
        camera_name="camera",
        service="/camera/set_stream_profile",
        profiles=(spec,),
    )

    class Session:
        def assert_running(self):
            pass

    class Harness:
        calls = 0

        def call_set_stream_profile(self, service, profiles, timeout):
            del service, profiles, timeout
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("service call timed out after 15.0s")
            return {
                "success": False,
                "message": module.PROFILE_ALREADY_ACTIVE_MESSAGE,
            }

    sleeps = []
    result = module.call_profile_with_retry(
        session=Session(),
        harness=Harness(),
        group=group,
        timeout=15,
        retry_delay=1,
        sleep=sleeps.append,
    )

    assert result["success"] is True
    assert result["retried"] is True
    assert result["had_timeout"] is True
    assert result["recovered_as_already_active"] is True
    assert [attempt["success"] for attempt in result["attempts"]] == [False, False]
    assert sleeps == [1]


def test_profile_timeout_recovery_is_reported_as_warning(monkeypatch):
    module = load_script()
    group = SimpleNamespace(
        camera_namespace="/camera",
        service="/camera/set_stream_profile",
    )
    recovered_call = {
        "success": True,
        "retried": True,
        "had_timeout": True,
        "recovered_as_already_active": True,
        "attempts": [
            {"attempt": 1, "success": False, "error": "service timed out"},
            {
                "attempt": 2,
                "success": False,
                "error": module.PROFILE_ALREADY_ACTIVE_MESSAGE,
            },
        ],
    }
    monkeypatch.setattr(
        module, "call_profile_with_retry", lambda **_kwargs: dict(recovered_call)
    )
    monkeypatch.setattr(
        module,
        "wait_for_profile_state",
        lambda **_kwargs: {"all_profiles_match": True, "profiles": [], "topics": []},
    )

    class Monitor:
        def reset_window(self):
            pass

    warnings = []
    emitted = []
    result = module.apply_profile_set(
        session=object(),
        harness=object(),
        monitor=Monitor(),
        groups=[group],
        specs=[],
        label="A",
        cycle_index=1761,
        service_timeout=15.0,
        retry_delay=1.0,
        stable_seconds=4.0,
        max_gap_seconds=1.5,
        stream_timeout=30.0,
        warnings=warnings,
        emit=lambda message, **fields: emitted.append(message),
    )

    assert result["services"][0]["success"] is True
    assert warnings == [
        {
            "cycle": 1761,
            "camera_namespace": "/camera",
            "action": "set-stream-profile",
            "profile_set": "A",
            "reason": "service-timeout",
            "recovered_as_already_active": True,
            "message": (
                "[WARN] Cycle=1761 Service=/camera/set_stream_profile "
                "Profile=A Retry confirmed active profile"
            ),
        }
    ]
    assert emitted == [warnings[0]["message"]]


def test_ros2_profile_timeout_removes_pending_request():
    module = load_script()
    spec = module.parse_stream_profile_spec("/camera/color/image_raw=640x480@30")

    class Request:
        def __init__(self):
            self.profiles = []

    class Message:
        pass

    class Future:
        def __init__(self):
            self.cancelled = False

        def done(self):
            return False

        def cancel(self):
            self.cancelled = True

    future = Future()

    class Client:
        def __init__(self):
            self.removed = []

        def wait_for_service(self, timeout_sec):
            assert timeout_sec == 0.001
            return True

        def call_async(self, request):
            assert len(request.profiles) == 1
            return future

        def remove_pending_request(self, pending_future):
            self.removed.append(pending_future)

    client = Client()
    harness = module.RosHarness("2", "test", 10, enable_profile_switch=True)
    harness._profile_interfaces["/camera/set_stream_profile"] = (SimpleNamespace(Request=Request), Message)
    harness._set_stream_profile_clients["/camera/set_stream_profile"] = client
    harness.spin_once = lambda _timeout: None

    with pytest.raises(TimeoutError, match="service call timed out"):
        harness.call_set_stream_profile(
            "/camera/set_stream_profile", (spec,), timeout=0.001
        )

    assert client.removed == [future]
    assert future.cancelled is True


def test_ros1_profile_request_batches_multiple_streams_for_one_camera():
    module = load_script()
    specs = (
        module.parse_stream_profile_spec("/camera/color/image_raw=1280x720@30:MJPG"),
        module.parse_stream_profile_spec("/camera/depth/image_raw=640x480@15:Y16"),
    )

    class Request:
        def __init__(self):
            self.profiles = []

    class Message:
        pass

    captured = {}

    class RosPy:
        @staticmethod
        def wait_for_service(service, timeout):
            assert service == "/camera/set_stream_profile"
            assert timeout == 15

        @staticmethod
        def ServiceProxy(service, service_type):
            del service, service_type

            def invoke(request):
                captured["request"] = request
                return SimpleNamespace(success=True, message="success")

            return invoke

    harness = module.RosHarness("1", "test", 10, enable_profile_switch=True)
    harness._rospy = RosPy()
    harness._set_stream_profile_type = object
    harness._set_stream_profile_request_type = Request
    harness._stream_profile_message_type = Message

    response = harness.call_set_stream_profile(
        "/camera/set_stream_profile", specs, timeout=15
    )

    assert response == {"success": True, "message": "success"}
    messages = captured["request"].profiles
    assert [(item.stream_name, item.width, item.height, item.fps, item.format) for item in messages] == [
        ("color", 1280, 720, 30, "MJPG"),
        ("depth", 640, 480, 15, "Y16"),
    ]


def test_ros1_service_graph_uses_rosservice_types():
    module = load_script()
    harness = module.RosHarness("1", "test", 10)

    class RosService:
        @staticmethod
        def get_service_list():
            return ["/camera/toggle_color", "/camera/toggle_depth"]

        @staticmethod
        def get_service_type(name):
            if name.endswith("color"):
                return "std_srvs/SetBool"
            return "orbbec_camera_msgs/GetBool"

    harness._rosservice = RosService()

    assert harness.get_service_names_and_types() == {
        "/camera/toggle_color": ["std_srvs/SetBool"],
        "/camera/toggle_depth": ["orbbec_camera_msgs/GetBool"],
    }


def test_ros2_set_bool_client_is_reused_across_toggle_cycles():
    module = load_script()

    class Request:
        data = False

    SetBool = type("SetBool", (), {"Request": Request})

    class Future:
        def done(self):
            return True

        def result(self):
            return SimpleNamespace(success=True, message="ok")

    class Client:
        def wait_for_service(self, timeout_sec):
            assert timeout_sec == 15
            return True

        def call_async(self, request):
            assert isinstance(request, Request)
            return Future()

    class Node:
        def __init__(self):
            self.created = []

        def create_client(self, service_type, service_name, callback_group):
            assert service_type is SetBool
            assert callback_group is harness._control_callback_group
            self.created.append(service_name)
            return Client()

    harness = module.RosHarness("2", "test", 10)
    harness.node = Node()
    harness._set_bool_type = SetBool

    assert harness.call_set_bool("/camera/set_streams_enable", False, 15)["success"]
    assert harness.call_set_bool("/camera/set_streams_enable", True, 15)["success"]
    assert harness.node.created == ["/camera/set_streams_enable"]


def test_ros2_subscriptions_share_groups_per_camera_and_use_configured_qos_depth():
    module = load_script()
    created = []

    class CallbackGroup:
        pass

    class Node:
        def create_subscription(
            self, message_type, topic, callback, qos, *, callback_group
        ):
            subscription = object()
            created.append(
                (subscription, message_type, topic, callback, qos, callback_group)
            )
            return subscription

    harness = module.RosHarness("2", "test", 10)
    harness.node = Node()
    harness._image_type = object()
    harness._sensor_qos = SimpleNamespace(depth=17)
    harness._subscription_callback_group_type = CallbackGroup

    first = harness.create_image_subscription(
        "/rig/camera_01/color/image_raw", lambda _m: None
    )
    second = harness.create_image_subscription(
        "/rig/camera_01/depth/image_raw", lambda _m: None
    )
    third = harness.create_image_subscription(
        "/rig/camera_02/color/image_raw", lambda _m: None
    )
    fourth = harness.create_sensor_subscription(
        "/rig/camera_01/gyro_accel/sample", "imu", lambda _m: None
    )

    assert first is created[0][0]
    assert second is created[1][0]
    assert third is created[2][0]
    assert fourth is created[3][0]
    assert created[0][4].depth == 17
    assert isinstance(created[0][5], CallbackGroup)
    assert isinstance(created[1][5], CallbackGroup)
    assert created[0][5] is created[1][5]
    assert created[0][5] is not created[2][5]
    assert created[0][5] is created[3][5]


def test_ros2_harness_uses_background_multithreaded_executor(monkeypatch):
    module = load_script()
    calls = []

    class FakeNode:
        def destroy_node(self):
            calls.append(("destroy_node",))

    node = FakeNode()

    class FakeExecutor:
        def __init__(self):
            self.stopped = threading.Event()
            calls.append(("executor_init",))

        def add_node(self, added_node):
            assert added_node is node
            calls.append(("add_node",))

        def spin(self):
            calls.append(("spin",))
            self.stopped.wait(timeout=5.0)

        def remove_node(self, removed_node):
            assert removed_node is node
            calls.append(("remove_node",))

        def shutdown(self, timeout_sec):
            calls.append(("executor_shutdown", timeout_sec))
            self.stopped.set()

    class FakeMutuallyExclusiveCallbackGroup:
        pass

    class FakeReentrantCallbackGroup:
        pass

    class FakeQoSProfile:
        def __init__(self, **kwargs):
            self.settings = kwargs

    rclpy = ModuleType("rclpy")
    rclpy.init = lambda *, args: calls.append(("rclpy_init", args))
    rclpy.create_node = lambda name: (
        calls.append(("create_node", name)) or node
    )
    rclpy.ok = lambda: True
    rclpy.shutdown = lambda: calls.append(("rclpy_shutdown",))

    executors = ModuleType("rclpy.executors")
    executors.MultiThreadedExecutor = FakeExecutor
    callback_groups = ModuleType("rclpy.callback_groups")
    callback_groups.MutuallyExclusiveCallbackGroup = (
        FakeMutuallyExclusiveCallbackGroup
    )
    callback_groups.ReentrantCallbackGroup = FakeReentrantCallbackGroup
    qos = ModuleType("rclpy.qos")
    qos.QoSProfile = FakeQoSProfile
    qos.HistoryPolicy = SimpleNamespace(KEEP_LAST="keep_last")
    qos.ReliabilityPolicy = SimpleNamespace(RELIABLE="reliable")
    qos.DurabilityPolicy = SimpleNamespace(VOLATILE="volatile")
    sensor_msgs = ModuleType("sensor_msgs")
    sensor_msgs_msg = ModuleType("sensor_msgs.msg")
    sensor_msgs_msg.CompressedImage = type("CompressedImage", (), {})
    sensor_msgs_msg.Image = type("Image", (), {})
    sensor_msgs_msg.Imu = type("Imu", (), {})
    sensor_msgs_msg.PointCloud2 = type("PointCloud2", (), {})
    std_srvs = ModuleType("std_srvs")
    std_srvs_srv = ModuleType("std_srvs.srv")
    std_srvs_srv.SetBool = type("SetBool", (), {})

    for name, fake_module in {
        "rclpy": rclpy,
        "rclpy.executors": executors,
        "rclpy.callback_groups": callback_groups,
        "rclpy.qos": qos,
        "sensor_msgs": sensor_msgs,
        "sensor_msgs.msg": sensor_msgs_msg,
        "std_srvs": std_srvs,
        "std_srvs.srv": std_srvs_srv,
    }.items():
        monkeypatch.setitem(sys.modules, name, fake_module)

    with module.RosHarness("2", "stream_toggle_test", 17) as harness:
        assert harness._sensor_qos.settings == {
            "history": "keep_last",
            "depth": 17,
            "reliability": "reliable",
            "durability": "volatile",
        }
        assert (
            harness._subscription_callback_group_type
            is FakeReentrantCallbackGroup
        )
        assert isinstance(
            harness._control_callback_group,
            FakeMutuallyExclusiveCallbackGroup,
        )
        assert isinstance(harness._executor, FakeExecutor)

    assert ("rclpy_init", []) in calls
    assert calls.count(("executor_init",)) == 1
    assert calls.count(("add_node",)) == 1
    assert calls.count(("remove_node",)) == 1
    assert calls.count(("executor_shutdown", 5.0)) == 1
    assert calls.count(("spin",)) == 1
    assert calls.index(("add_node",)) < calls.index(("spin",))
    assert calls.index(("remove_node",)) < calls.index(("destroy_node",))
    assert calls[-1] == ("rclpy_shutdown",)


def test_stream_monitor_reports_receive_and_header_timing(monkeypatch):
    module = load_script()
    monotonic_values = iter([0.0, 1.0, 1.05, 1.10])
    monkeypatch.setattr(module.time, "monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr(module.time, "time", lambda: 100.0)

    class Harness:
        def create_image_subscription(self, topic, callback):
            return SimpleNamespace(topic=topic, callback=callback)

        def destroy_subscription(self, _subscription):
            pass

    def image(stamp):
        seconds = int(stamp)
        return SimpleNamespace(
            width=848,
            height=480,
            encoding="rgb8",
            data=b"frame",
            header=SimpleNamespace(
                stamp=SimpleNamespace(
                    sec=seconds,
                    nanosec=int(round((stamp - seconds) * 1_000_000_000)),
                )
            ),
        )

    topic = "/camera_01/color/image_raw"
    monitor = module.StreamMonitor(Harness(), [topic])
    monitor._on_message(topic, image(99.0))
    monitor._on_message(topic, image(99.05))
    row = monitor.snapshot()[0]

    assert row["window_message_count"] == 2
    assert row["window_receive_max_gap_seconds"] == pytest.approx(0.05)
    assert row["window_header_max_gap_seconds"] == pytest.approx(0.05)
    assert row["window_receive_fps"] == pytest.approx(20.0)
    assert row["window_header_fps"] == pytest.approx(20.0)
    assert row["last_source_age_seconds"] == pytest.approx(0.95)
    assert row["stable_window_reset_count"] == 0


def test_single_camera_args_are_injected_only_when_provided():
    module = load_script()
    camera = {
        "name": "camera_01",
        "serial_number": "SN001",
        "usb_port": "2-1",
        "device_ip": "",
        "device_port": "",
        "config_file_path": "/tmp/camera.yaml",
    }

    assert module.camera_launch_args(None) == {}
    assert module.camera_launch_args(camera) == {
        "camera_name": "camera_01",
        "serial_number": "SN001",
        "usb_port": "2-1",
        "config_file_path": "/tmp/camera.yaml",
    }


def test_sdk_log_level_is_injected_without_explicit_camera():
    module = load_script()

    launch_args = module.build_stress_launch_args(None, "debug", [])

    assert launch_args["log_level"] == "debug"
    assert "log_file_name" not in launch_args


def test_camera_placeholder_requires_single_camera():
    module = load_script()
    args = module.parse_args(
        [
            "--launch-file",
            "test.launch.py",
            "--run-count",
            "1",
            "--image-topic",
            "/{camera}/color/image_raw",
        ]
    )
    with pytest.raises(ValueError, match="placeholder requires one --camera"):
        module.validate_args(args)

    args = module.parse_args(
        [
            "--launch-file",
            "test.launch.py",
            "--run-count",
            "1",
            "--camera",
            "name=camera_01",
            "--image-topic",
            "/{camera}/color/image_raw",
        ]
    )
    assert module.validate_args(args)["explicit_topics"] == [
        "/camera_01/color/image_raw"
    ]


def test_duration_and_run_count_default_empty_and_require_at_least_one():
    module = load_script()
    defaults = module.parse_args(["--launch-file", "test.launch.py"])

    assert defaults.duration == ""
    assert defaults.run_count is None
    with pytest.raises(
        ValueError, match="at least one of --duration or --run-count is required"
    ):
        module.validate_args(defaults)

    duration_only = module.validate_args(
        module.parse_args(
            ["--launch-file", "test.launch.py", "--duration", "15m"]
        )
    )
    count_only = module.validate_args(
        module.parse_args(
            ["--launch-file", "test.launch.py", "--run-count", "10"]
        )
    )
    both = module.validate_args(
        module.parse_args(
            [
                "--launch-file",
                "test.launch.py",
                "--duration",
                "1h",
                "--run-count",
                "20",
            ]
        )
    )

    assert duration_only["duration"] == 900.0
    assert count_only["duration"] is None
    assert both["duration"] == 3600.0


def test_toggle_retries_once_and_reports_degraded_success():
    module = load_script()
    target = module.stream_target_from_topic("/camera/color/image_raw")

    class Session:
        def assert_running(self):
            pass

    class Harness:
        calls = 0

        def call_set_bool(self, service, enabled, timeout):
            assert service == "/camera/toggle_color"
            assert enabled is False
            assert timeout == 15
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("first call timed out")
            return {"success": True, "message": "disabled"}

    sleeps = []
    result = module.call_toggle_with_retry(
        session=Session(),
        harness=Harness(),
        target=target,
        enabled=False,
        timeout=15,
        retry_delay=1,
        sleep=sleeps.append,
    )

    assert result["success"] is True
    assert result["retried"] is True
    assert [attempt["success"] for attempt in result["attempts"]] == [False, True]
    assert sleeps == [1]


def test_toggle_fails_after_exactly_two_attempts():
    module = load_script()
    target = module.stream_target_from_topic("/camera/depth/image_raw")

    class Session:
        def assert_running(self):
            pass

    class Harness:
        calls = 0

        def call_set_bool(self, service, enabled, timeout):
            self.calls += 1
            return {"success": False, "message": "busy"}

    harness = Harness()
    with pytest.raises(RuntimeError, match="after 2 service attempts"):
        module.call_toggle_with_retry(
            session=Session(),
            harness=harness,
            target=target,
            enabled=True,
            timeout=15,
            retry_delay=0,
        )
    assert harness.calls == 2


def test_profile_verification_recreates_zero_frame_subscriptions_once(monkeypatch):
    module = load_script()
    color_topic = "/camera/color/image_raw"
    depth_topic = "/camera/depth/image_raw"
    group = SimpleNamespace(
        camera_namespace="/camera",
        service="/camera/set_stream_profile",
    )

    monkeypatch.setattr(
        module,
        "call_profile_with_retry",
        lambda **_kwargs: {"success": True, "retried": False, "attempts": []},
    )
    verification_calls = []

    def wait_for_profile_state(**_kwargs):
        verification_calls.append(True)
        if len(verification_calls) == 1:
            raise module.StreamVerificationError(
                "timed out",
                {
                    "topics": [
                        {"topic": color_topic, "window_message_count": 0},
                        {"topic": depth_topic, "window_message_count": 200},
                    ]
                },
            )
        return {"all_profiles_match": True, "profiles": [], "topics": []}

    monkeypatch.setattr(module, "wait_for_profile_state", wait_for_profile_state)

    class Monitor:
        def __init__(self):
            self.reset_count = 0
            self.recreated = []

        def reset_window(self):
            self.reset_count += 1

        def recreate_subscriptions(self, topics):
            self.recreated.append(list(topics))

    monitor = Monitor()
    warnings = []
    emitted = []
    result = module.apply_profile_set(
        session=object(),
        harness=object(),
        monitor=monitor,
        groups=[group],
        specs=[],
        label="B",
        cycle_index=65,
        service_timeout=15.0,
        retry_delay=1.0,
        stable_seconds=4.0,
        max_gap_seconds=1.0,
        stream_timeout=20.0,
        warnings=warnings,
        emit=lambda message, **fields: emitted.append(message),
    )

    assert len(verification_calls) == 2
    assert monitor.recreated == [[color_topic]]
    assert warnings[0]["action"] == "recreate-stream-subscriptions"
    assert warnings[0]["topics"] == [color_topic]
    assert emitted[0].startswith("[WARN] Cycle=") and "Resubscribing" in emitted[0]
    assert result["subscription_recovery"]["attempted"] is True
    assert result["subscription_recovery"]["outcome"] == "recovered"
    assert warnings[0]["outcome"] == "recovered"
    assert emitted[-1].startswith("[RECOVERED]")


def test_profile_verification_does_not_recreate_when_frames_were_received(monkeypatch):
    module = load_script()
    topic = "/camera/color/image_raw"
    group = SimpleNamespace(
        camera_namespace="/camera",
        service="/camera/set_stream_profile",
    )
    monkeypatch.setattr(
        module,
        "call_profile_with_retry",
        lambda **_kwargs: {"success": True, "retried": False, "attempts": []},
    )

    def wait_for_profile_state(**_kwargs):
        raise module.StreamVerificationError(
            "timed out",
            {"topics": [{"topic": topic, "window_message_count": 1}]},
        )

    monkeypatch.setattr(module, "wait_for_profile_state", wait_for_profile_state)

    class Monitor:
        def reset_window(self):
            pass

        def recreate_subscriptions(self, _topics):
            raise AssertionError("subscription must not be recreated")

    with pytest.raises(module.StreamVerificationError):
        module.apply_profile_set(
            session=object(),
            harness=object(),
            monitor=Monitor(),
            groups=[group],
            specs=[],
            label="B",
            cycle_index=65,
            service_timeout=15.0,
            retry_delay=1.0,
            stable_seconds=4.0,
            max_gap_seconds=1.0,
            stream_timeout=20.0,
            warnings=[],
            emit=lambda _message: None,
        )


def test_enabled_verification_recreates_stalled_subscriptions_once(monkeypatch):
    module = load_script()
    color_topic = "/camera/color/image_raw"
    depth_topic = "/camera/depth/image_raw"
    verification_calls = []

    def wait_for_enabled_state(**_kwargs):
        verification_calls.append(True)
        if len(verification_calls) == 1:
            raise module.StreamVerificationError(
                "timed out",
                {
                    "topics": [
                        {"topic": color_topic, "window_message_count": 0},
                        {"topic": depth_topic, "window_message_count": 200},
                    ]
                },
            )
        return {"all_streams_stable": True, "topics": []}

    monkeypatch.setattr(module, "wait_for_enabled_state", wait_for_enabled_state)

    class Monitor:
        def __init__(self):
            self.reset_count = 0
            self.recreated = []

        def reset_window(self):
            self.reset_count += 1

        def recreate_subscriptions(self, topics):
            self.recreated.append(list(topics))

    monitor = Monitor()
    warnings = []
    emitted = []
    result = module.wait_for_enabled_state_with_subscription_recovery(
        session=object(),
        harness=object(),
        monitor=monitor,
        stable_seconds=5.0,
        max_gap_seconds=1.5,
        timeout=20.0,
        cycle_index=2,
        operation_label=color_topic,
        warnings=warnings,
        emit=lambda message, **fields: emitted.append(message),
    )

    assert len(verification_calls) == 2
    assert monitor.reset_count == 1
    assert monitor.recreated == [[color_topic]]
    assert warnings[0]["action"] == "recreate-stream-subscriptions"
    assert result["subscription_recovery"]["attempted"] is True
    assert result["subscription_recovery"]["outcome"] == "recovered"
    assert warnings[0]["outcome"] == "recovered"
    assert emitted[0].startswith("[WARN] Cycle=") and "Resubscribing" in emitted[0]
    assert emitted[-1].startswith("[RECOVERED]")


def test_enabled_verification_does_not_recreate_when_streams_are_stable(monkeypatch):
    module = load_script()
    expected = {"all_streams_stable": True, "topics": []}
    monkeypatch.setattr(
        module,
        "wait_for_enabled_state",
        lambda **_kwargs: dict(expected),
    )

    class Monitor:
        def __init__(self):
            self.reset_count = 0

        def reset_window(self):
            self.reset_count += 1

        def recreate_subscriptions(self, _topics):
            raise AssertionError("stable streams must not recreate subscriptions")

    monitor = Monitor()
    result = module.wait_for_enabled_state_with_subscription_recovery(
        session=object(),
        harness=object(),
        monitor=monitor,
        stable_seconds=5.0,
        max_gap_seconds=1.5,
        timeout=20.0,
        cycle_index=1,
        operation_label="all streams",
        warnings=[],
        emit=lambda _message: None,
    )

    assert monitor.reset_count == 1
    assert result["subscription_recovery"] == {"attempted": False, "topics": []}


def test_enabled_verification_preserves_recovery_details_after_retry_failure(
    monkeypatch,
):
    module = load_script()
    topic = "/camera/depth/image_raw"

    def wait_for_enabled_state(**_kwargs):
        raise module.StreamVerificationError(
            "timed out",
            {"topics": [{"topic": topic, "window_message_count": 0}]},
        )

    monkeypatch.setattr(module, "wait_for_enabled_state", wait_for_enabled_state)

    class Monitor:
        def reset_window(self):
            pass

        def recreate_subscriptions(self, topics):
            assert topics == [topic]

    warnings = []
    emitted = []
    with pytest.raises(module.StreamVerificationError) as raised:
        module.wait_for_enabled_state_with_subscription_recovery(
            session=object(),
            harness=object(),
            monitor=Monitor(),
            stable_seconds=5.0,
            max_gap_seconds=1.5,
            timeout=20.0,
            cycle_index=4,
            operation_label=topic,
            warnings=warnings,
            emit=lambda message, **fields: emitted.append(message),
        )

    recovery = raised.value.details["subscription_recovery"]
    assert recovery["attempted"] is True
    assert recovery["topics"] == [topic]
    assert recovery["outcome"] == "failed"
    assert warnings[0]["outcome"] == "failed"
    assert len(emitted) == 1 and emitted[0].startswith("[WARN]")
    assert "failed after resubscribing" in warnings[0]["outcome_message"]


def test_result_statistics_and_summary_distinguish_recovery_outcomes():
    module = load_script()
    result = {
        "status": "failed",
        "command": ["ros2", "launch", "orbbec_camera", "camera.launch.py"],
        "cycles": [
            {"cycle": 1, "status": "passed", "operations": []},
            {
                "cycle": 2,
                "status": "failed",
                "error": "stream-profile verification timed out after 30.0s",
                "profile_switch": {
                    "profile_set": "A",
                    "verification_failure": {
                        "subscription_recovery": {
                            "topics": ["/camera/color/image_raw"],
                            "outcome": "failed",
                        }
                    },
                },
                "operations": [],
            },
        ],
        "warnings": [
            {
                "action": "recreate-stream-subscriptions",
                "outcome": "recovered",
                "message": "retrying once",
                "outcome_message": "RECOVERED: cycle 1",
            },
            {
                "action": "recreate-stream-subscriptions",
                "outcome": "failed",
                "message": "retrying once",
                "outcome_message": "FAILED: cycle 2",
            },
        ],
        "errors": ["stream-profile verification timed out after 30.0s"],
    }

    statistics = module.build_result_statistics(result)
    summary = module.build_summary(result)

    assert statistics["attempted_cycles"] == 2
    assert statistics["passed_cycles"] == 1
    assert statistics["failed_cycles"] == 1
    assert statistics["recovery_successes"] == 1
    assert statistics["recovery_failures"] == 1
    assert "- Attempted cycles: 2" in summary
    assert "- Failed cycles: 1" in summary
    assert "## Failed Cycles" in summary
    assert "Cycle 2, profile set A" in summary
    assert "recovery topics: /camera/color/image_raw" in summary
    assert "- RECOVERED: cycle 1" in summary
    assert "- FAILED: cycle 2" in summary


def test_verification_failure_details_identify_camera_topic_and_reason():
    module = load_script()
    targets = [
        module.stream_target_from_topic("/camera_01/color/image_raw"),
        module.stream_target_from_topic("/camera_02/depth/image_raw"),
    ]
    details = module.verification_failure_details(
        {
            "topics": [
                {
                    "topic": "/camera_01/color/image_raw",
                    "message_count": 0,
                    "window_message_count": 0,
                },
                {
                    "topic": "/camera_02/depth/image_raw",
                    "message_count": 12,
                    "window_message_count": 0,
                    "seconds_since_last_message": 18.4,
                },
            ]
        },
        targets,
        stable_seconds=4.0,
        max_gap_seconds=1.5,
    )

    assert details == [
        {
            "camera": "camera_01",
            "topic": "/camera_01/color/image_raw",
            "code": "NO_FRAMES",
            "reason": "No valid frames since subscription.",
        },
        {
            "camera": "camera_02",
            "topic": "/camera_02/depth/image_raw",
            "code": "STREAM_STALLED",
            "reason": "Last frame was 18.4s ago.",
        },
    ]


def test_stream_toggle_summary_expands_failed_topic_details():
    module = load_script()
    result = {
        "status": "failed",
        "cycles": [
            {
                "cycle": 265,
                "status": "failed",
                "error": "enabled-state verification timed out after 20.0s",
                "profile_switch": {
                    "profile_set": "A",
                    "failure_details": [
                        {
                            "camera": "camera_02",
                            "topic": "/camera_02/depth/image_raw",
                            "reason": "no frames received",
                        }
                    ],
                },
                "operations": [],
            }
        ],
    }

    summary = module.build_summary(result)

    assert "Cycle 265, profile set A" in summary
    assert "camera `camera_02`" in summary
    assert "topic `/camera_02/depth/image_raw`: no frames received" in summary


def test_all_disabled_state_requires_every_target_to_be_quiet(monkeypatch):
    module = load_script()

    class Clock:
        now = 0.0

        def monotonic(self):
            return self.now

    class Session:
        def assert_running(self):
            pass

    class Harness:
        def spin_once(self, timeout):
            clock.now += timeout

    class Monitor:
        topics = ["/camera/color/image_raw", "/camera/depth/image_raw"]

        def topic_is_quiet(self, topic, quiet_seconds):
            if topic.endswith("color/image_raw"):
                return clock.now >= quiet_seconds
            return clock.now >= quiet_seconds + 0.5

        def snapshot(self):
            return [{"topic": topic} for topic in self.topics]

    clock = Clock()
    monkeypatch.setattr(module.time, "monotonic", clock.monotonic)

    result = module.wait_for_all_disabled_state(
        session=Session(),
        harness=Harness(),
        monitor=Monitor(),
        stop_stable_seconds=2.0,
        timeout=5.0,
    )

    assert result["all_streams_quiet"] is True
    assert result["elapsed_seconds"] >= 2.5


def test_image_paths_are_per_camera_stream_and_never_overwrite(tmp_path):
    module = load_script()
    target = module.save_image_target_from_topic("/camera_01/depth/image_raw")
    compressed = module.save_image_target_from_topic(
        "/camera_01/depth/image_raw/compressed"
    )
    existing = tmp_path / "camera_01" / "depth" / "image_0003.jpg"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"existing")

    sequence = module.ImagePathSequence(tmp_path)

    assert sequence.next_path(target) == (
        tmp_path / "camera_01" / "depth" / "image_0004.png"
    )
    assert sequence.next_path(compressed) == (
        tmp_path / "camera_01" / "depth_compressed" / "image_0001.jpg"
    )


def test_save_image_topics_map_strictly_to_selected_raw_streams():
    module = load_script()
    targets = [module.stream_target_from_topic("/camera_01/color/image_raw")]
    topic_types = {
        "/camera_01/color/image_raw": ["sensor_msgs/msg/Image"],
        "/camera_01/color/image_raw/compressed": [
            "sensor_msgs/msg/CompressedImage"
        ],
    }

    mapped = module.build_save_image_targets(
        targets,
        [
            "/camera_01/color/image_raw",
            "/camera_01/color/image_raw/compressed",
        ],
        topic_types,
    )

    assert [item.topic_kind for item in mapped[targets[0].topic]] == [
        "raw",
        "compressed",
    ]
    with pytest.raises(RuntimeError, match="does not match a selected stream"):
        module.build_save_image_targets(
            targets,
            ["/camera_01/depth/image_raw/compressed"],
            topic_types,
        )


def test_image_save_monitor_reuses_stream_monitor_for_raw_topics():
    module = load_script()
    raw_topic = "/camera_01/color/image_raw"
    compressed_topic = raw_topic + "/compressed"
    raw_message = object()
    compressed_message = object()

    class SharedMonitor:
        topics = [raw_topic]

        def latest(self, topic):
            assert topic == raw_topic
            return 7, raw_message

    class Harness:
        def __init__(self):
            self.created = []
            self.destroyed = []

        def create_image_subscription(self, topic, callback, topic_kind="raw"):
            subscription = (topic, callback, topic_kind)
            self.created.append(subscription)
            return subscription

        def destroy_subscription(self, subscription):
            self.destroyed.append(subscription)

    harness = Harness()
    targets = [
        module.save_image_target_from_topic(raw_topic),
        module.save_image_target_from_topic(compressed_topic),
    ]
    monitor = module.ImageSaveMonitor(
        harness,
        targets,
        shared_monitor=SharedMonitor(),
    )

    assert [subscription[0] for subscription in harness.created] == [compressed_topic]
    assert monitor.latest(raw_topic) == (7, raw_message)
    harness.created[0][1](compressed_message)
    assert monitor.latest(compressed_topic) == (1, compressed_message)

    monitor.close()
    assert harness.destroyed == harness.created


def test_stream_monitor_tracks_quiet_stability_and_max_gap(monkeypatch):
    module = load_script()

    class Clock:
        now = 0.0

        def monotonic(self):
            return self.now

    class Harness:
        def create_image_subscription(self, topic, callback):
            return (topic, callback)

        def destroy_subscription(self, subscription):
            pass

    clock = Clock()
    monkeypatch.setattr(module.time, "monotonic", clock.monotonic)
    monitor = module.StreamMonitor(
        Harness(), ["/camera/color/image_raw", "/camera/depth/image_raw"]
    )
    callbacks = {topic: callback for topic, callback in monitor.subscriptions}
    message = SimpleNamespace(width=640, height=480, encoding="rgb8", data=b"x")

    monitor.reset_window()
    callbacks["/camera/depth/image_raw"](message)
    clock.now = 1.0
    callbacks["/camera/depth/image_raw"](message)
    clock.now = 2.0
    callbacks["/camera/depth/image_raw"](message)

    assert monitor.topic_is_quiet("/camera/color/image_raw", 2.0)
    assert monitor.topics_are_stable(
        ["/camera/depth/image_raw"], stable_seconds=2.0, max_gap_seconds=1.5
    )

    clock.now = 4.0
    callbacks["/camera/depth/image_raw"](message)
    assert not monitor.topics_are_stable(
        ["/camera/depth/image_raw"], stable_seconds=2.0, max_gap_seconds=1.5
    )
    interrupted = monitor.snapshot()[1]
    assert interrupted["stable_window_reset_count"] == 1
    assert interrupted["last_exceeded_gap_seconds"] == pytest.approx(2.0)

    clock.now = 5.0
    callbacks["/camera/depth/image_raw"](message)
    clock.now = 6.0
    callbacks["/camera/depth/image_raw"](message)
    assert monitor.topics_are_stable(
        ["/camera/depth/image_raw"], stable_seconds=2.0, max_gap_seconds=1.5
    )


def test_stream_monitor_recreates_only_selected_subscription():
    module = load_script()
    color_topic = "/camera/color/image_raw"
    depth_topic = "/camera/depth/image_raw"

    class Harness:
        def __init__(self):
            self.created = []
            self.destroyed = []

        def create_image_subscription(self, topic, callback):
            subscription = (topic, len(self.created), callback)
            self.created.append(subscription)
            return subscription

        def destroy_subscription(self, subscription):
            self.destroyed.append(subscription)

    harness = Harness()
    monitor = module.StreamMonitor(harness, [color_topic, depth_topic])
    original_color, original_depth = monitor.subscriptions

    monitor.recreate_subscriptions([color_topic])

    assert harness.destroyed == [original_color]
    assert monitor.subscriptions[0] != original_color
    assert monitor.subscriptions[1] == original_depth


def test_stream_monitor_rebuilds_executor_after_subscription_recovery():
    module = load_script()
    topics = ["/camera/color/image_raw", "/camera/depth/image_raw"]

    class Harness:
        def __init__(self):
            self.created = []
            self.rebuild_count = 0
            self.destroyed = []

        def create_image_subscription(self, topic, callback):
            subscription = (topic, len(self.created), callback)
            self.created.append(subscription)
            return subscription

        def destroy_subscription(self, subscription):
            self.destroyed.append(subscription)

        def pause_executor(self):
            return True

        def rebuild_executor(self):
            self.rebuild_count += 1

    harness = Harness()
    monitor = module.StreamMonitor(harness, topics)
    original_color = monitor.subscriptions[0]

    scope = monitor.recreate_subscriptions([topics[0]])

    assert scope == "subscriptions-and-executor"
    assert harness.rebuild_count == 1
    assert harness.destroyed == [original_color]
    assert monitor.subscriptions[0] != original_color
    assert len(harness.created) == 3


def device_status(stamp, topic, rate, *, online=True, subscribed=True):
    return SimpleNamespace(
        header=SimpleNamespace(stamp=SimpleNamespace(sec=stamp, nanosec=0)),
        device_online=online,
        streams=[SimpleNamespace(topic_name=topic, publish_rate_hz=rate, has_subscribers=subscribed)],
    )


@pytest.mark.parametrize("rate,expected", [(0, "ROS_DRIVER"), (30, "TRANSPORT_OR_RECEIVER")])
def test_driver_evidence_is_scoped_to_attempt_camera_and_topic(tmp_path, monkeypatch, rate, expected):
    module = load_script()
    log = tmp_path / "camera.launch.log"
    ns = "/rig/camera"
    raw = ns + "/depth/image_raw"
    registered = ns + "/depth_registered/image_raw"
    targets = [module.stream_target_from_topic(t) for t in (registered, raw)]
    monkeypatch.setattr(module.time, "time", lambda: 100)
    log.write_text("[DEBUG] [102.0] [rig.camera.camera]: Depth FPS 90\n")
    diag = module.StreamDiagnostics(log, targets)
    with log.open("a") as file:
        for stamp, fps in [(101, 1), (102, 60), (107, 29), (108, 31), (109, 30)]:
            file.write(f"[camera-1] \x1b[32m[DEBUG] [{stamp}.5] [rig.camera.camera]: Depth FPS {fps}\x1b[0m\n")
            file.write(f"[INFO] [{stamp}] [rig.camera_2.camera]: Depth FPS 60\n")
            file.write(f"[INFO] [{stamp}] [rig.camera.camera]: Color FPS 50\n")
            diag.record_status(ns, device_status(stamp, registered, rate))
    data = diag.evidence([registered, raw], 110)
    assert data[registered]["driver_fps"] == 30
    assert data[registered]["driver_samples"] == [29, 31, 30]
    assert data[registered]["publish_fps"] == rate
    assert data[raw]["publish_fps"] is None
    monkeypatch.setattr(module.time, "time", lambda: 110)
    exc = module.StreamVerificationError("timeout", {
        "topics": [{"topic": registered, "message_count": 120, "recent_receive_fps": 0}],
    })
    emit = Mock()
    owner = {}
    module.report_failure(
        emit, owner, exc, "STREAM_ON_VERIFY", targets,
        {"stream_on_preview": 4, "max_gap": 1.5}, diag, cycle=7, total=100, count_failure=True,
    )
    lines = [call.args[0] for call in emit.call_args_list]
    assert lines[0] == "[FAIL] Cycle=7 Camera=rig_camera Stream=depth_registered Stage=STREAM_ON_VERIFY"
    assert lines[1] == f"[DATA] DriverFPS=30.00 PublishFPS={rate:.2f} ReceiveFPS=0.00"
    assert lines[2].startswith(f"[CAUSE] {expected} |")
    assert owner["failure_details"][0]["suspected_layer"] == expected
    assert emit.call_args_list[0].kwargs["total"] == 100
    assert emit.call_args_list[0].kwargs["event"] == "failure"


def test_no_output_requires_a_baseline_complete_log_and_fresh_status(monkeypatch, tmp_path):
    module = load_script()
    ns = "/cam"
    topic = ns + "/left_ir/image_raw"
    target = module.stream_target_from_topic(topic)
    log = tmp_path / "camera.launch.log"
    log.touch()
    monkeypatch.setattr(module.time, "time", lambda: 100)
    diag = module.StreamDiagnostics(log, [target])
    assert diag.evidence([topic], 110)[topic]["driver_fps"] is None
    log.write_text("[INFO] [101.0] [cam.cam]: Left Ir FPS 1\n"
                   "[INFO] [102.0] [cam.cam]: Left Ir FPS 30\n")
    monkeypatch.setattr(module.time, "time", lambda: 103)
    assert diag.capture_baseline() == {topic: 30}
    diag.begin_window()
    assert diag.evidence([topic], 104)[topic]["driver_fps"] is None
    for sec in (104, 106, 107, 108):
        diag.record_status(ns, device_status(sec, topic, 0))
    data = diag.evidence([topic], 109)[topic]
    assert data["driver_fps"] == "NO_OUTPUT"
    assert module.diagnose_missing_frames(dict(data, receive_fps=0))[0] == "DEVICE_OR_SDK"
    stale = diag.evidence([topic], 114)[topic]
    assert stale["publish_fps"] is None
    assert module.diagnose_missing_frames(dict(stale, receive_fps=0))[0] == "UNKNOWN"
    log.unlink()
    assert diag.evidence([topic], 109)[topic]["driver_fps"] is None


def test_status_offline_no_subscriber_and_invalid_rate(tmp_path, monkeypatch):
    module = load_script()
    topic = "/cam/depth/image_raw"
    monkeypatch.setattr(module.time, "time", lambda: 100)
    diag = module.StreamDiagnostics(tmp_path / "missing", [module.stream_target_from_topic(topic)])
    for sec, kwargs, expected in [
        (101, {"online": False}, "DEVICE_CONNECTION"),
        (102, {"subscribed": False}, "SUBSCRIPTION"),
        (103, {}, "UNKNOWN"),
    ]:
        rate = 0 if kwargs else float("nan")
        diag.record_status("/cam", device_status(sec, topic, rate, **kwargs))
        data = diag.evidence([topic], sec)[topic]
        assert module.diagnose_missing_frames(dict(data, receive_fps=0))[0] == expected
    assert data["publish_fps"] is None
    assert module.format_rate(data["publish_fps"]) == "N/A"


def test_disable_failure_uses_off_window_and_ignores_recovered_sibling():
    module = load_script()
    a, b = "/cam/color/image_raw", "/cam/depth/image_raw"
    exc = module.StreamVerificationError("timeout", {
        "disabled_target_topic": a, "target_quiet": False,
        "topics": [
            {"topic": a, "window_message_count": 1},
            {"topic": b, "window_message_count": 30, "window_stable_seconds": 2.5,
             "last_exceeded_gap_seconds": 2.0},
        ],
    })
    details = module.describe_failure(
        exc, "STREAM_OFF_VERIFY", [module.stream_target_from_topic(t) for t in (a, b)],
        {"stream_on_preview": 4, "stream_off": 2, "max_gap": 1.5}, None,
    )
    assert [d["topic"] for d in details] == [a]
    assert details[0]["code"] == "STILL_PUBLISHING"
    assert "RequiredQuiet=2s" in details[0]["reason"]


def test_sensor_failure_identifies_the_affected_topic():
    module = load_script()
    cloud = dict(camera="cam", topic="/cam/depth/points", kind="point_cloud",
                 message_count=13, skipped_count=13, skip_frames=30)
    imu = dict(camera="cam", topic="/cam/imu", kind="imu", message_count=0)
    details = list(module.sensor_failures([cloud, imu, dict(imu, completed_windows=1)]))
    assert [d["code"] for d in details] == ["SENSOR_WARMUP", "NO_DATA"]
    assert "13/30" in details[0]["reason"]
    cloud.update(message_count=31, skipped_count=30, error="point cloud has no finite XYZ points")
    details = list(module.sensor_failures([cloud, imu]))
    assert [d["topic"] for d in details] == [cloud["topic"]]
    assert details[0]["stage"] == "POINT_CLOUD_VERIFY"


@pytest.mark.parametrize("fail", [True, False])
def test_run_counts_each_cycle_once_and_keeps_total_out_of_logs(monkeypatch, tmp_path, fail):
    module = load_script()
    launch = MagicMock()
    launch.return_value.assert_running = Mock()
    harness = MagicMock()
    ros = harness.return_value.__enter__.return_value
    ros.rmw_implementation = ""
    ros.ros_version = "1"
    if fail:
        ros.call_set_bool.side_effect = TimeoutError("service call timed out after 15.0s")
    else:
        ros.call_set_bool.return_value = {"success": True}
    topics = ["/camera/depth/image_raw", "/camera/color/image_raw"]
    targets = [module.stream_target_from_topic(t) for t in topics]
    monkeypatch.setattr(module, "LaunchSession", launch)
    monkeypatch.setattr(module, "RosHarness", harness)
    monkeypatch.setattr(module, "StreamMonitor", MagicMock())
    monkeypatch.setattr(module, "install_terminal_log", Mock())
    monkeypatch.setattr(module, "prepare_runtime_env", Mock(return_value={}))
    monkeypatch.setattr(module, "collect_test_environment", Mock(return_value={"os": "test"}))
    monkeypatch.setattr(module, "discover_stream_targets", Mock(return_value=(targets, [])))
    monkeypatch.setattr(module, "discover_sensor_topics", Mock(return_value=([], [], {})))
    monkeypatch.setattr(module, "wait_for_initial_stability", Mock(return_value=[]))
    monkeypatch.setattr(module, "wait_for_disabled_state", Mock(return_value={}))
    monkeypatch.setattr(module, "wait_for_enabled_state", Mock(return_value={}))
    args = module.parse_args([
        "--toggle-mode", "individual", "--run-count", "1", "--save-image-count", "0",
        "--continue-on-failure", "--service-retry-delay", "0", "--ros-version", "1",
        "--launch-file", "example.launch", "--results-dir", str(tmp_path),
    ])
    assert module.run(args) == int(fail)
    events = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    messages = [e["message"] for e in events]
    assert messages[:2] == [
        "[INFO] Test started | Mode=INDIVIDUAL SaveCount=0 SkipFrames=0",
        f"results dir: {tmp_path}",
    ]
    assert messages[2].startswith("launch command: roslaunch ")
    assert messages[3:5] == [
        "[INFO] Cameras=1 Streams=/camera/depth/image_raw, /camera/color/image_raw",
        "[PASS] Baseline verified | PointCloud=0 IMU=0",
    ]
    assert messages[-3] == "[INFO] Stopping camera"
    assert messages[-2] == f"[INFO] Total=1 Passed={int(not fail)} Failed={int(fail)} Recovered=0"
    outcome = "FAIL" if fail else "PASS"
    assert messages[-1].startswith(f"[{outcome}] Test finished | Duration=")
    assert all("Cycle=1/" not in e["message"] for e in events)
    assert sum(e["event"] == "failure" for e in events) == int(fail)
    result = json.loads((tmp_path / "result.json").read_text())
    assert result["summary"]["failed_cycles"] == int(fail)
    if fail:
        errors = [e for e in events if e.get("level") == "error"]
        assert [e["topic"] for e in errors] == topics
        stats = result["details"]["statistics"]
        assert stats["failed_cycles_by_stage"] == {"STREAM_OFF_SERVICE": 1}
        assert stats["failed_cycles_by_cause"] == {"SERVICE_TIMEOUT": 1}
        summary = (tmp_path / "summary.md").read_text()
        assert "- STREAM_OFF_SERVICE: 1" in summary and "- SERVICE_TIMEOUT: 1" in summary
        assert all(e["code"] == "SERVICE_TIMEOUT" and e["stage"] == "STREAM_OFF_SERVICE" for e in errors)
        assert not any("[PASS] Cycle=" in e["message"] for e in events)
    else:
        lines = [e["message"] for e in events if e["event"] == "progress"]
        assert lines[0] == "[INFO] Cycle=1 Disable /camera/depth/image_raw"
        assert lines[1] == "[INFO] Cycle=1 Enable /camera/depth/image_raw"
        assert lines[-1].startswith("[PASS] Cycle=1 Duration=")


@pytest.mark.parametrize("distro,unused", [
    ("jazzy", "ROS_LOCALHOST_ONLY"),
    ("humble", "ROS_AUTOMATIC_DISCOVERY_RANGE"),
])
def test_local_discovery_uses_one_setting_for_node_and_launch(monkeypatch, distro, unused):
    module = load_script()
    env = dict(ROS_VERSION="2", ROS_DISTRO=distro, ROS_LOCALHOST_ONLY="1",
               ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST", ROS_STATIC_PEERS="example")
    monkeypatch.setattr(module.os, "environ", dict(env))
    expected = dict(env)
    del expected[unused]
    if distro == "jazzy":
        del expected["ROS_STATIC_PEERS"]
    module.apply_runtime_env(env)
    assert module.os.environ == env == expected


def test_nonlocal_discovery_settings_are_unchanged(monkeypatch):
    module = load_script()
    env = dict(ROS_VERSION="2", ROS_DISTRO="jazzy",
               ROS_AUTOMATIC_DISCOVERY_RANGE="SUBNET", ROS_LOCALHOST_ONLY="0",
               ROS_STATIC_PEERS="example")
    monkeypatch.setattr(module.os, "environ", {})
    module.apply_runtime_env(dict(env))
    assert module.os.environ == env


class TestImuToggle(unittest.TestCase):
    def test_imu_first_toggle_cycles(self):
        runner = load_script()
        names = ['/rig/front', '/rig/rear']
        images = [ns + '/depth/image_raw' for ns in names] + ['/rig/front/color/image_raw']
        targets = [runner.stream_target_from_topic(topic) for topic in images]
        imu = [ns + '/set_imu_enable' for ns in names]
        groups = [ns + '/set_streams_enable' for ns in names]
        topics = [ns + '/gyro_accel/sample' for ns in names]
        harness = MagicMock(rmw_implementation='', ros_version='2')
        services = {s: ['std_srvs/srv/SetBool'] for s in groups + imu}
        with self.assertRaisesRegex(RuntimeError, 'rear/set_imu_enable'):
            runner.build_imu_targets(targets, {**services, imu[1]: ['std_srvs/srv/Empty']}, topics)
        with self.assertRaisesRegex(RuntimeError, 'rear'):
            runner.build_imu_targets(targets, services, topics[:1])

        profile_services = [ns + '/set_stream_profile' for ns in names]

        def run(mode, first=None, fail=None, profiles=(), fail_after_switch=False):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                command = ['--launch-file', 'camera.launch.py', '--ros-version', '2',
                           '--run-count', '1', '--save-image-count', '0', '--toggle-mode', mode,
                           '--service-retry-delay', '0', '--results-dir', directory]
                if first:
                    command.append('--imu-first')
                if profiles:
                    command.extend(['--switch-stream-profile', '1'])
                    for topic in profiles:
                        command.extend(['--stream-profile-a', topic + '=640x480@30',
                                        '--stream-profile-b', topic + '=848x480@30'])
                args = runner.parse_args(command)
                self.assertIs(args.imu_first, bool(first))
                calls = []

                def should_fail():
                    return calls[-1] == fail and (not fail_after_switch or ('verify', frozenset(profiles)) in calls[:-1])

                def record(service, value, timeout):
                    calls.append((service, value))
                    return {'success': not should_fail()}

                def wait_off(**kwargs):
                    if profiles and first:
                        calls.append(('wait', kwargs['stop_stable_seconds'], kwargs.get('target_topic')))
                    return {}

                def snapshot(specs, rows, reader):
                    if first:
                        calls.append(('verify', frozenset(spec.topic for spec in specs)))
                        if should_fail():
                            raise runner.StreamVerificationError('profile mismatch', {})
                    return verify_snapshot(specs, rows, reader)

                verify_snapshot = runner.verify_profile_snapshot

                def verify(**kwargs):
                    calls.append(('verify', kwargs['specs'][0].width))
                    if calls[-1] == fail:
                        raise runner.StreamVerificationError('profile mismatch', {})
                    return {'all_profiles_match': True}

                harness.call_set_bool.side_effect = record
                harness.call_set_stream_profile.side_effect = (
                    lambda service, specs, timeout: record(service, specs[0].width, timeout))
                advertised = dict(services) if first else {s: services[s] for s in groups}
                if profiles:
                    advertised.update({s: ['orbbec_camera_msgs/srv/SetStreamProfile'] for s in profile_services})
                harness.get_service_names_and_types.return_value = advertised
                baseline = [dict(topic=t, width=640, height=480) for t in images]
                switched = [dict(topic=t, width=848, height=480) for t in profiles]
                with patch.multiple(
                    runner, LaunchSession=MagicMock(return_value=MagicMock(spec=runner.LaunchSession)),
                    install_terminal_log=MagicMock(),
                    prepare_runtime_env=lambda args: {},
                    collect_test_environment=lambda args: {}, StatusLogger=MagicMock(),
                    RosHarness=MagicMock(return_value=MagicMock(__enter__=lambda self: harness)),
                    discover_stream_targets=lambda **kw: (targets, []),
                    discover_sensor_topics=lambda **kw: ([], topics if first else [], {}),
                    StreamMonitor=MagicMock(), SensorCaptureMonitor=MagicMock(),
                    wait_for_initial_stability=lambda **kw: baseline, wait_for_disabled_state=wait_off,
                    wait_for_profile_state=verify,
                    wait_for_all_disabled_state=wait_off, verify_profile_snapshot=snapshot,
                    wait_for_enabled_state_with_subscription_recovery=lambda **kw: {'topics': switched},
                    capture_sensor_artifacts=lambda **kw: (True, [], ''),
                ):
                    status = runner.run(args)
                result = json.loads((root / 'result.json').read_text())
                self.assertEqual(status, int(bool(fail)), result['error'])
                self.assertIn(f'IMU first: {bool(first)}', (root / 'summary.md').read_text())
                cycle = result['details']['cycles'][0]
                operations = cycle['operations']
                self.assertEqual(cycle['status'], 'failed' if fail else 'passed')
                if profiles:
                    self.assertEqual(cycle['profile_switch']['status'],
                                     'failed' if fail and not fail_after_switch else 'passed')
                if fail and not profiles:
                    self.assertIn(imu[0], result['error'])
                    self.assertEqual(len(operations[0]['imu_services'][0]['attempts']), 2)
                    self.assertEqual(operations[0]['disable_services'], [])
                if not fail:
                    for operation in operations:
                        self.assertEqual('imu_services' in operation, bool(first))
                        if first and profiles and (mode == 'all' or operation['topic'] in profiles):
                            cameras = len({t.camera_namespace for t in targets if t.topic in profiles})
                            count = cameras if mode == 'all' else 1
                            self.assertEqual([r['enabled'] for r in operation['profile_imu']['imu_services']],
                                             [False] * count + [True] * count)
                            self.assertTrue(operation['profile_state_before_toggle']['all_profiles_match'])
                            self.assertTrue(operation['profile_state_after_toggle']['all_profiles_match'])
                return calls

        for first in (None, False, True):
            self.assertEqual(run('all', first), [(s, on) for on in (False, True)
                                                 for s in ((imu if first else []) + groups)])
            self.assertEqual(run('individual', first), [
                (s, on) for target in targets for on in (False, True)
                for s in ([target.camera_namespace + '/set_imu_enable'] if first else []) + [target.service]])
        self.assertEqual(run('all', True, fail=(imu[0], False)), [(imu[0], False)] * 2)
        stop = [(s, False) for s in imu]
        start = [(s, True) for s in imu]
        switch = [(s, 848) for s in profile_services]
        stop_images = [(s, False) for s in groups]
        start_images = [(s, True) for s in groups]
        for mode in ('all', 'individual'):
            self.assertEqual(run(mode, False, profiles=images),
                             switch + [('verify', 848)] + run(mode, False))
        verified = ('verify', frozenset(images))
        switched = stop + switch + start + [verified]
        toggled = stop + stop_images + [('wait', 4.0, None)] + start + start_images
        self.assertEqual(run('all', True, profiles=images), switched + toggled + [verified])
        front = [('verify', frozenset(images[:1]))]
        self.assertEqual(run('all', True, profiles=images[:1]),
                         stop[:1] + switch[:1] + start[:1] + front + toggled + front)

        def toggle_target(target):
            camera = names.index(target.camera_namespace)
            return [stop[camera], (target.service, False), ('wait', 4.0, target.topic),
                    start[camera], (target.service, True)]

        individual = []
        for index, target in enumerate(targets):
            camera = names.index(target.camera_namespace)
            checked = ('verify', frozenset(images[:index+1]))
            individual += [stop[camera], switch[camera], start[camera], checked] + toggle_target(target) + [checked]
        self.assertEqual(run('individual', True, profiles=images), individual)
        color = [('verify', frozenset(images[2:]))]
        self.assertEqual(run('individual', True, profiles=images[2:]),
                         toggle_target(targets[0]) + toggle_target(targets[1])
                         + [stop[0], switch[0], start[0]] + color + toggle_target(targets[2]) + color)
        self.assertEqual(run('all', True, fail=stop[1], profiles=images), stop + stop[1:] + start)
        self.assertEqual(run('all', True, fail=switch[0], profiles=images),
                         stop + switch[:1] * 2 + start)
        self.assertEqual(run('individual', True, fail=('verify', frozenset(images[:1])), profiles=images), individual[:4])
        self.assertEqual(run('all', True, fail=start[0], profiles=images),
                         stop + switch + start[:1] + start)
        self.assertEqual(run('all', True, fail=stop[1], profiles=images, fail_after_switch=True),
                         switched + stop + stop[1:] + start)
        self.assertEqual(run('all', True, fail=stop_images[0], profiles=images, fail_after_switch=True),
                         switched + stop + stop_images[:1] * 2 + start)
        self.assertEqual(run('all', True, fail=verified, profiles=images, fail_after_switch=True),
                         switched + toggled + [verified])
        args = runner.parse_args(['--ros-version', '1', '--launch-file', 'camera.launch', '--imu-first'])
        with self.assertRaisesRegex(ValueError, 'requires ROS 2'):
            runner.validate_args(args)


def test_imu_first_launch_defaults():
    runner = load_script()
    sync = "enable_sync_output_accel_gyro"
    assert sync not in runner.build_stress_launch_args(None, "info", [])
    assert runner.build_stress_launch_args(None, "info", [], imu_first=True)[sync] == "true"
    for key in ("enable_accel", "enable_gyro"):
        args = runner.build_stress_launch_args(None, "info", [key + ":=true"], imu_first=True)
        assert sync not in args


def test_d2c_checks_active_profile_and_image_independently():
    runner = load_script()
    spec = runner.parse_stream_profile_spec("/rig/front/depth/image_raw=848x480@30:Y16")
    ns = spec.camera_namespace
    endpoint = ns + "/camera"
    node = MagicMock()
    node.get_node_names_and_namespaces.return_value = [
        ("container", ns), ("camera", ns), ("camera", "/rig/rear")
    ]
    node.get_service_names_and_types_by_node.side_effect = lambda name, space: (
        [(space + "/set_stream_profile", []), (endpoint + "/get_parameters", [])]
        if name == "camera" else [(ns + "/container/get_parameters", [])]
    )
    services = {ns + "/get_device_config": [], endpoint + "/get_parameters": [],
                endpoint + "/describe_parameters": []}
    harness = MagicMock(ros_version="2", node=node)
    harness.get_service_names_and_types.return_value = services
    values = [SimpleNamespace(integer_value=v) for v in (848, 480, 30)]
    values.append(SimpleNamespace(string_value="Y16"))
    config = SimpleNamespace(depth_registration=True, align_target_stream="COLOR")
    managed = True

    def query(path, types, timeout, **kwargs):
        if path.endswith("/get_device_config"):
            return config
        assert path.startswith(endpoint + "/")
        assert kwargs["names"] == ["depth_width", "depth_height", "depth_fps", "depth_format"]
        if path.endswith("/describe_parameters"):
            return SimpleNamespace(descriptors=[
                SimpleNamespace(name=name, read_only=not managed,
                                additional_constraints="Managed by set_stream_profile.\nSection")
                for name in kwargs["names"]
            ])
        return SimpleNamespace(values=values)

    harness.query_profile_service.side_effect = query
    reader = runner.ProfileReader(harness, 5, Mock())
    reader.configure([spec], {})
    rows = [dict(topic=spec.topic, width=1280, height=720)]
    checked = runner.verify_profile_snapshot([spec], rows, reader)["profiles"][0]
    assert checked["actual_width"] == 848
    assert checked["image_width"] == 1280
    assert checked["profile_source"] == "ROS_PARAMETERS"
    with pytest.raises(runner.StreamVerificationError):
        runner.verify_profile_snapshot([spec], [], reader)
    for change in (dict(width=640), dict(fps=15), dict(format="Y8")):
        with pytest.raises(runner.StreamVerificationError):
            runner.verify_profile_snapshot([runner.replace(spec, **change)], rows, reader)
    values[0].integer_value = 0
    with pytest.raises(runner.ProfileReadbackError, match="invalid active profile"):
        reader.read([spec])
    managed = False
    with pytest.raises(runner.ProfileReadbackError, match="D2C depth requires"):
        reader.configure([spec], {})
    config.depth_registration = False
    reader.configure([spec], {})
    assert reader.read([spec]) == {}


def test_odm_registered_depth_uses_physical_profile():
    runner = load_script()
    spec = runner.parse_stream_profile_spec("/front/depth/image_raw=640x400@30:Y16")
    target = runner.stream_target_from_topic("/front/depth_registered/image_raw")
    specs = runner.bind_depth_topics([spec], [target])
    assert specs[0].topic == target.topic
    assert runner.is_set_stream_profile_type(["odm_camera_msgs/srv/SetStreamProfile"])
    harness = MagicMock(ros_version="2")
    harness.get_service_names_and_types.return_value = {"/front/get_runtime_config": []}
    depth = SimpleNamespace(name="depth", enabled=True, width=640, height=400, fps=30, format="Y16")
    harness.query_profile_service.return_value.state.streams = [depth]
    reader = runner.ProfileReader(harness, 5, Mock())
    reader.configure(specs, {})
    rows = [dict(topic=target.topic, width=1280, height=720)]
    check = runner.verify_profile_snapshot(specs, rows, reader)["profiles"][0]
    assert check["profile_source"] == "get_runtime_config"
    depth.enabled = False
    with pytest.raises(runner.ProfileReadbackError):
        reader.read(specs)


def test_ros1_keeps_image_only_profile_verification():
    runner = load_script()
    reader = runner.ProfileReader(SimpleNamespace(ros_version="1"), 5, Mock())
    spec = runner.parse_stream_profile_spec("/front/depth/image_raw=640x400@30")
    reader.configure([spec], {})
    assert reader.read([spec]) == {}
    with pytest.raises(runner.StreamVerificationError):
        runner.verify_profile_snapshot([spec], [dict(topic=spec.topic, width=1280, height=720)], reader)


def test_sw_d2c_unaligned_image_stops_with_depth():
    runner = load_script()
    depth = "/rig/cam/depth/image_raw"
    raw = "/rig/cam/depth/image_unaligned"
    color = "/rig/cam/color/image_raw"
    monitor = Mock(topics=[depth, raw, color])
    monitor.topic_is_quiet.side_effect = lambda topic, seconds: topic in (depth, raw)
    monitor.topics_are_stable.side_effect = lambda topics, *_: topics == [color]
    result = runner.wait_for_disabled_state(
        session=Mock(spec=runner.LaunchSession), harness=Mock(), monitor=monitor, target_topic=depth,
        stop_stable_seconds=1, stable_seconds=1, max_gap_seconds=1, timeout=0.1,
    )
    assert result["target_quiet"]
    assert {call.args[0] for call in monitor.topic_is_quiet.call_args_list} == {depth, raw}


def test_ros2_format_switch_can_share_ros_encoding():
    runner = load_script()
    args = runner.parse_args([
        "--ros-version", "2", "--launch-file", "camera.launch.py", "--run-count", "1",
        "--switch-stream-profile", "1",
        "--stream-profile-a", "/camera/color/image_raw=640x480@30:MJPG",
        "--stream-profile-b", "/camera/color/image_raw=640x480@30:RGB888",
    ])
    assert runner.validate_args(args)["profile_switch_enabled"]
    args.stream_profile_b = ["/camera/color/image_raw=640x480@30:MJPEG"]
    with pytest.raises(ValueError, match="explicit SDK formats"):
        runner.validate_args(args)
