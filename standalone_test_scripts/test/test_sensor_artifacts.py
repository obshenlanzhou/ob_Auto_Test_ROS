from __future__ import annotations

import importlib.util
import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
HELPERS = [
    ROOT / directory / "_sensor_artifacts.py"
    for directory in (
        "export_load_stress_test",
        "launch_param_load_stress",
        "preset_upgrade_stress_test",
        "stream_toggle_stress_test",
        "launch_restart_stream_check",
    )
]


def load_helper():
    path = HELPERS[0]
    spec = importlib.util.spec_from_file_location("standalone_sensor_artifacts", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_script(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


def point_cloud_message(*, bigendian=False, row_padding=0):
    byte_order = ">" if bigendian else "<"
    points = [
        (0.0, 0.0, 1.0, 0x00FF0000),
        (1.0, 0.0, 2.0, 0x0000FF00),
        (0.0, 1.0, 3.0, 0x000000FF),
        (float("nan"), 1.0, 4.0, 0x00FFFFFF),
    ]
    payload = b"".join(struct.pack(byte_order + "fffI", *point) for point in points)
    payload += b"\0" * row_padding
    fields = [
        SimpleNamespace(name="x", offset=0, datatype=7),
        SimpleNamespace(name="y", offset=4, datatype=7),
        SimpleNamespace(name="z", offset=8, datatype=7),
        SimpleNamespace(name="rgb", offset=12, datatype=6),
    ]
    return SimpleNamespace(
        fields=fields,
        is_bigendian=bigendian,
        height=1,
        width=4,
        point_step=16,
        row_step=64 + row_padding,
        data=payload,
    )


def imu_message():
    return SimpleNamespace(
        header=SimpleNamespace(stamp=SimpleNamespace(sec=1, nanosec=2)),
        linear_acceleration=SimpleNamespace(x=0.1, y=0.2, z=9.8),
        angular_velocity=SimpleNamespace(x=0.01, y=0.02, z=0.03),
    )


class FakeHarness:
    def __init__(self, topic_types=None):
        self.topic_types = topic_types or {}
        self.callbacks = {}

    def get_topic_names_and_types(self):
        return self.topic_types

    def spin_once(self, _timeout):
        return None

    def create_sensor_subscription(self, topic, kind, callback):
        self.callbacks[topic] = (kind, callback)
        return topic

    def destroy_subscription(self, subscription):
        self.callbacks.pop(subscription, None)


def test_local_helpers_remain_identical_for_independent_delivery():
    expected = HELPERS[0].read_bytes()
    assert all(path.read_bytes() == expected for path in HELPERS)


def test_topic_template_expansion_and_ros1_ros2_discovery():
    module = load_helper()
    assert (
        module.camera_for_topic(
            "/rig/camera_01/depth/points", ["camera_01"]
        )
        == "camera_01"
    )
    assert module.expand_topic_templates(
        ["/{camera}/depth/points", "/camera_01/gyro/sample"],
        ["camera_01", "camera_02"],
    ) == [
        "/camera_01/depth/points",
        "/camera_01/gyro/sample",
        "/camera_02/depth/points",
    ]
    harness = FakeHarness(
        {
            "/camera_01/depth/points": ["sensor_msgs/msg/PointCloud2"],
            "/camera_01/gyro/sample": ["sensor_msgs/Imu"],
            "/camera_02/depth/points": ["sensor_msgs/PointCloud2"],
            "/other/gyro/sample": ["sensor_msgs/msg/Imu"],
        }
    )
    point_clouds, imus, cameras = module.discover_sensor_topics(
        harness=harness,
        camera_names=["camera_01", "camera_02"],
        point_cloud_topics=[],
        imu_topics=[],
        timeout=0,
        settle_seconds=0,
    )
    assert point_clouds == [
        "/camera_01/depth/points",
        "/camera_02/depth/points",
    ]
    assert imus == ["/camera_01/gyro/sample"]
    assert cameras["/camera_02/depth/points"] == "camera_02"


def test_explicit_sensor_topic_is_required():
    module = load_helper()
    with pytest.raises(TimeoutError, match="configured sensor topic"):
        module.discover_sensor_topics(
            harness=FakeHarness(),
            camera_names=["camera"],
            point_cloud_topics=["/camera/depth/points"],
            imu_topics=[],
            timeout=0,
            settle_seconds=0,
        )


@pytest.mark.parametrize("topic, hidden", [
    ("/camera/depth/points/_buf_cpu", True),
    ("/camera/_internal/depth/points", True),
    ("/_rig/camera/imu/sample", True),
    ("/camera_01/depth/image_raw", False),
])
def test_hidden_names_follow_ros_path_token_rules(topic, hidden):
    assert load_helper().is_hidden_topic(topic) is hidden


def test_sensor_discovery_filters_hidden_topics_but_keeps_explicit_selection():
    module = load_helper()
    normal = "/camera/depth/points"
    hidden = normal + "/_buf_cpu"
    hidden_imu = "/camera/_internal/imu"
    harness = FakeHarness({
        normal: ["sensor_msgs/msg/PointCloud2"],
        hidden: ["sensor_msgs/msg/PointCloud2"],
        "/camera/_internal/depth/points": ["sensor_msgs/PointCloud2"],
        "/camera/imu/sample": ["sensor_msgs/msg/Imu"],
        hidden_imu: ["sensor_msgs/Imu"],
    })
    options = dict(harness=harness, camera_names=["camera"], timeout=0, settle_seconds=0)
    clouds, imus, _ = module.discover_sensor_topics(
        **options, point_cloud_topics=[], imu_topics=[])
    assert clouds == [normal]
    assert imus == ["/camera/imu/sample"]
    clouds, imus, _ = module.discover_sensor_topics(
        **options, point_cloud_topics=[hidden], imu_topics=[hidden_imu])
    assert clouds == [hidden]
    assert imus == [hidden_imu]


@pytest.mark.parametrize("folder", [
    "launch_restart_stream_check", "export_load_stress_test", "launch_param_load_stress",
    "preset_upgrade_stress_test",
])
def test_every_image_auto_discovery_excludes_hidden_names(folder):
    module = load_script(ROOT / folder / (folder + ".py"), "hidden_images_" + folder)
    harness = FakeHarness({
        "/camera/color/image_raw": ["sensor_msgs/msg/Image"],
        "/camera/color/image_raw/_buf_cpu": ["sensor_msgs/msg/Image"],
        "/camera/_internal/depth/image_raw": ["sensor_msgs/Image"],
    })
    if folder == "launch_restart_stream_check":
        topics = module.RosImageHarness.list_image_topics(harness)
    elif folder == "launch_param_load_stress":
        topics = module.discover_image_topics(
            harness=harness, camera_name="camera", timeout=0.1, settle_seconds=0)
    else:
        topics, _ = module.discover_image_topics(
            harness=harness, camera_names=["camera"], sessions=[], timeout=0.1, settle_seconds=0)
    assert topics == ["/camera/color/image_raw"]


def test_toggle_auto_discovery_ignores_hidden_namespace():
    module = load_script(ROOT / "stream_toggle_stress_test/stream_toggle_stress_test.py",
                         "hidden_toggle")
    targets, skipped = module.evaluate_discovery({
        "/camera/_internal/color/image_raw": ["sensor_msgs/msg/Image"],
        "/camera/color/image_raw/_buf_cpu": ["sensor_msgs/msg/Image"],
    }, {})
    assert targets == []
    assert skipped == []


def test_warmup_reception_is_distinct_from_parsing_and_saving(tmp_path):
    module = load_helper()
    harness = FakeHarness()
    topic = "/camera/depth/points"
    monitor = module.SensorCaptureMonitor(
        harness=harness, point_cloud_topics=[topic], imu_topics=[],
        topic_cameras={topic: "camera"}, output_root=tmp_path, save_count=1, skip_frames=30)
    try:
        for _ in range(13):
            harness.callbacks[topic][1](point_cloud_message())
        row = monitor.snapshot()[0]
        assert (row["message_count"], row["skipped_count"], row["skip_frames"],
                row["valid_message_count"], row["saved_count"]) == (13, 13, 30, 0, 0)
        assert "received 13" in module.sensor_capture_progress(row)
        assert "skipped 13/30" in module.sensor_capture_progress(row)
        assert not monitor.complete()
        runner = load_script(ROOT / "launch_restart_stream_check/launch_restart_stream_check.py",
                             "warmup_restart")
        reason = runner.sensor_failure_details([row])[0]["reason"]
        assert "received 13" in reason
        assert "parsed 0" in reason
        assert "saved 0" in reason
        for _ in range(18):
            harness.callbacks[topic][1](point_cloud_message())
        monitor.wait_for_pending_output(2)
        row = monitor.snapshot()[0]
        assert row["skipped_count"] == 30
        assert row["saved_count"] == 1
        assert Path(row["files"][0]).is_file()
    finally:
        monitor.close()


def test_file_write_failure_keeps_successful_parse_count(tmp_path, monkeypatch):
    module = load_helper()
    harness = FakeHarness()
    topic = "/camera/depth/points"
    def fail_write(*args, **kwargs):
        raise OSError("test output unavailable")
    monkeypatch.setattr(module, "write_point_cloud_ply", fail_write)
    monitor = module.SensorCaptureMonitor(
        harness=harness, point_cloud_topics=[topic], imu_topics=[],
        topic_cameras={topic: "camera"}, output_root=tmp_path, save_count=1)
    try:
        harness.callbacks[topic][1](point_cloud_message())
        monitor.wait_for_pending_output(2)
        row = monitor.snapshot()[0]
        assert row["message_count"] == row["parsed_count"] == 1
        assert row["saved_count"] == 0
        assert row["error"] == "test output unavailable"
        assert "parsed 1, saved 0" in module.sensor_capture_progress(row)
    finally:
        monitor.close()


@pytest.mark.parametrize("bigendian", [False, True])
def test_point_cloud_parser_handles_endianness_and_packed_rgb(bigendian):
    np = pytest.importorskip("numpy")
    module = load_helper()
    points, colors, valid_count = module.extract_point_cloud(
        point_cloud_message(bigendian=bigendian), max_points=50_000
    )
    assert valid_count == 3
    assert points.shape == (3, 3)
    assert np.allclose(points[:, 2], [1.0, 2.0, 3.0])
    assert colors.tolist() == [[255, 0, 0], [0, 255, 0], [0, 0, 255]]


def test_point_cloud_ply_writer_and_imu_png_renderer(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    module = load_helper()
    points, colors, _valid_count = module.extract_point_cloud(
        point_cloud_message(), max_points=None
    )
    point_cloud_path = tmp_path / "point_cloud.ply"
    module.write_point_cloud_ply(
        point_cloud_path,
        points=points,
        colors=colors,
    )
    header, payload = point_cloud_path.read_bytes().split(b"end_header\n", 1)
    assert b"format binary_little_endian 1.0" in header
    assert b"element vertex 3" in header
    vertices = np.frombuffer(
        payload,
        dtype=np.dtype(
            [
                ("x", "<f4"),
                ("y", "<f4"),
                ("z", "<f4"),
                ("red", "u1"),
                ("green", "u1"),
                ("blue", "u1"),
            ]
        ),
    )
    assert np.allclose(vertices["z"], [1.0, 2.0, 3.0])
    assert vertices[["red", "green", "blue"]].tolist() == [
        (255, 0, 0),
        (0, 255, 0),
        (0, 0, 255),
    ]
    samples = [
        {
            "received_at": index * 0.25,
            "linear": (index * 0.1, index * 0.2, 9.8),
            "angular": (index * 0.01, index * 0.02, index * 0.03),
        }
        for index in range(10)
    ]
    imu_path = tmp_path / "imu.png"
    module.render_imu_png(
        imu_path,
        topic="/camera/gyro_accel/sample",
        samples=samples,
    )
    assert cv2.imread(str(imu_path)).shape == (790, 1000, 3)


def test_sensor_monitor_validates_when_saving_is_disabled(monkeypatch, tmp_path):
    module = load_helper()
    harness = FakeHarness()
    monitor = module.SensorCaptureMonitor(
        harness=harness,
        point_cloud_topics=["/camera/depth/points"],
        imu_topics=["/camera/accel/sample"],
        topic_cameras={
            "/camera/depth/points": "camera",
            "/camera/accel/sample": "camera",
        },
        output_root=tmp_path,
        save_count=0,
    )
    times = iter(index * 0.25 for index in range(10))
    monkeypatch.setattr(module.time, "monotonic", lambda: next(times))
    harness.callbacks["/camera/depth/points"][1](point_cloud_message())
    for _ in range(10):
        harness.callbacks["/camera/accel/sample"][1](imu_message())
    monitor.wait_for_pending_output(1.0)
    assert monitor.complete()
    snapshot = {row["topic"]: row for row in monitor.snapshot()}
    assert snapshot["/camera/depth/points"]["finite_point_count"] == 3
    assert snapshot["/camera/accel/sample"]["completed_windows"] == 1
    assert not list(tmp_path.rglob("*.png"))
    assert not list(tmp_path.rglob("*.ply"))
    monitor.close()


def test_sensor_monitor_skips_point_cloud_and_imu_messages_per_topic(tmp_path):
    module = load_helper()
    harness = FakeHarness()
    point_cloud_topic = "/camera/depth/points"
    imu_topic = "/camera/accel/sample"
    monitor = module.SensorCaptureMonitor(
        harness=harness,
        point_cloud_topics=[point_cloud_topic],
        imu_topics=[imu_topic],
        topic_cameras={
            point_cloud_topic: "camera",
            imu_topic: "camera",
        },
        output_root=tmp_path,
        save_count=0,
        skip_frames=2,
        imu_window_seconds=0,
        imu_min_samples=1,
    )

    for _ in range(3):
        harness.callbacks[point_cloud_topic][1](point_cloud_message())
        harness.callbacks[imu_topic][1](imu_message())

    monitor.wait_for_pending_output(1.0)
    assert monitor.complete()
    snapshot = {row["topic"]: row for row in monitor.snapshot()}
    assert snapshot[point_cloud_topic]["message_count"] == 3
    assert snapshot[point_cloud_topic]["skipped_count"] == 2
    assert snapshot[point_cloud_topic]["valid_message_count"] == 1
    assert snapshot[imu_topic]["message_count"] == 3
    assert snapshot[imu_topic]["skipped_count"] == 2
    assert snapshot[imu_topic]["valid_sample_count"] == 1
    assert snapshot[imu_topic]["completed_windows"] == 1
    monitor.close()


def test_sensor_point_cloud_processing_runs_outside_ros_callback(monkeypatch, tmp_path):
    module = load_helper()
    harness = FakeHarness()
    monitor = module.SensorCaptureMonitor(
        harness=harness,
        point_cloud_topics=["/camera/depth/points"],
        imu_topics=[],
        topic_cameras={"/camera/depth/points": "camera"},
        output_root=tmp_path,
        save_count=0,
    )
    worker_started = module.threading.Event()
    release_worker = module.threading.Event()
    original_extract = module.extract_point_cloud

    def blocking_extract(message, max_points):
        worker_started.set()
        assert release_worker.wait(1.0)
        return original_extract(message, max_points=max_points)

    monkeypatch.setattr(module, "extract_point_cloud", blocking_extract)
    callback = harness.callbacks["/camera/depth/points"][1]
    caller = module.threading.Thread(target=callback, args=(point_cloud_message(),))
    caller.start()
    assert worker_started.wait(1.0)
    caller.join(0.1)
    assert not caller.is_alive()
    assert not monitor.complete()

    release_worker.set()
    monitor.wait_for_pending_output(1.0)
    assert monitor.complete()
    monitor.close()


def test_persistent_sensor_monitor_reuses_subscriptions_across_captures(tmp_path):
    module = load_helper()

    class PublishingHarness(FakeHarness):
        def __init__(self):
            super().__init__()
            self.create_count = 0
            self.destroy_count = 0

        def create_sensor_subscription(self, topic, kind, callback):
            self.create_count += 1
            return super().create_sensor_subscription(topic, kind, callback)

        def destroy_subscription(self, subscription):
            self.destroy_count += 1
            super().destroy_subscription(subscription)

        def spin_once(self, _timeout):
            self.callbacks["/camera/depth/points"][1](point_cloud_message())

    harness = PublishingHarness()
    monitor = module.SensorCaptureMonitor(
        harness=harness,
        point_cloud_topics=["/camera/depth/points"],
        imu_topics=[],
        topic_cameras={"/camera/depth/points": "camera"},
        output_root=tmp_path,
        save_count=0,
        active=False,
    )

    snapshots = []
    for _ in range(2):
        ok, snapshot, _message = module.capture_sensor_artifacts(
            harness=harness,
            point_cloud_topics=["/camera/depth/points"],
            imu_topics=[],
            topic_cameras={"/camera/depth/points": "camera"},
            output_root=tmp_path,
            save_count=0,
            timeout=1,
            skip_frames=1,
            monitor=monitor,
        )
        assert ok
        snapshots.append(snapshot)

    assert [snapshot[0]["message_count"] for snapshot in snapshots] == [2, 2]
    assert [snapshot[0]["skipped_count"] for snapshot in snapshots] == [1, 1]
    assert harness.create_count == 1
    assert harness.destroy_count == 0
    assert len(harness.callbacks) == 1

    monitor.close()
    assert harness.destroy_count == 1
    assert not harness.callbacks


def test_point_cloud_subscription_is_recreated_and_capture_recovers(tmp_path):
    module = load_helper()

    class RecoveringHarness(FakeHarness):
        def __init__(self):
            super().__init__()
            self.create_count = 0
            self.destroy_count = 0

        def create_sensor_subscription(self, topic, kind, callback):
            self.create_count += 1
            return super().create_sensor_subscription(topic, kind, callback)

        def destroy_subscription(self, subscription):
            self.destroy_count += 1
            super().destroy_subscription(subscription)

        def spin_once(self, _timeout):
            if self.create_count >= 2:
                self.callbacks["/camera/depth/points"][1](point_cloud_message())

    harness = RecoveringHarness()
    monitor = module.SensorCaptureMonitor(
        harness=harness,
        point_cloud_topics=["/camera/depth/points"],
        imu_topics=[],
        topic_cameras={"/camera/depth/points": "camera"},
        output_root=tmp_path,
        save_count=0,
        active=False,
    )
    resubscribe_events = []

    ok, snapshot, _message = module.capture_sensor_artifacts(
        harness=harness,
        point_cloud_topics=["/camera/depth/points"],
        imu_topics=[],
        topic_cameras={"/camera/depth/points": "camera"},
        output_root=tmp_path,
        save_count=0,
        timeout=1,
        monitor=monitor,
        resubscribe_after_seconds=0,
        on_resubscribe=lambda topics, elapsed: resubscribe_events.append(
            (list(topics), elapsed)
        ),
    )

    assert ok
    assert snapshot[0]["valid_message_count"] == 1
    assert resubscribe_events[0][0] == ["/camera/depth/points"]
    assert monitor.resubscribed_point_cloud_topics == ["/camera/depth/points"]
    assert harness.create_count == 2
    assert harness.destroy_count == 1

    monitor.close()
    assert harness.destroy_count == 2


def test_sensor_paths_use_stable_stream_names_and_continue_indices(tmp_path):
    module = load_helper()
    existing = tmp_path / "camera" / "point_cloud_depth" / "image_0003.png"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"existing")
    sequence = module.SensorArtifactPathSequence(tmp_path)
    assert sequence.next_path(
        "camera", "/camera/depth/points", "point_cloud"
    ) == tmp_path / "camera" / "point_cloud_depth" / "point_cloud_0004.ply"
    assert sequence.next_path(
        "camera", "/camera/gyro_accel/sample", "imu"
    ) == tmp_path / "camera" / "imu_gyro_accel" / "image_0001.png"


def test_launch_restart_recreates_point_cloud_subscriptions_between_rounds(
    tmp_path, monkeypatch,
):
    runner = load_script(
        ROOT / "launch_restart_stream_check/launch_restart_stream_check.py",
        "launch_restart_subscription_lifecycle",
    )
    events = []
    image = "/camera/color/image_raw"
    points = "/camera/depth/points"
    imu = "/camera/imu/sample"

    class Harness(FakeHarness):
        def __init__(self, *_args):
            super().__init__()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            assert not self.callbacks

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, topic, callback, topic_kind):
            return self.create_sensor_subscription(topic, topic_kind, callback)

        def create_sensor_subscription(self, topic, kind, callback):
            assert topic not in self.callbacks
            events.append(("subscribe", topic))
            return super().create_sensor_subscription(topic, kind, callback)

        def destroy_subscription(self, subscription):
            assert subscription in self.callbacks
            events.append(("unsubscribe", subscription))
            super().destroy_subscription(subscription)

    class Session:
        def __init__(self, *, log_path, **_kwargs):
            self.round = log_path.parent.name

        def start(self):
            events.append(("start", self.round))

        def stop(self):
            events.append(("stop", self.round))

        def assert_running(self):
            pass

    image_outcomes = iter((True, False, True, True))
    sensor_outcomes = iter((True, False, True))
    monkeypatch.setattr(runner, "RosImageHarness", Harness)
    monkeypatch.setattr(runner, "LaunchSession", Session)
    monkeypatch.setattr(runner, "prepare_runtime_env", lambda _args: {})
    monkeypatch.setattr(runner, "collect_test_environment", lambda _args: {})
    monkeypatch.setattr(runner, "install_terminal_log", lambda _path: None)
    monkeypatch.setattr(runner, "save_images", lambda **_kwargs: (True, [], "images saved"))
    monkeypatch.setattr(runner, "wait_for_stable_streams", lambda **_kwargs: (
        next(image_outcomes), [], "image check",
    ))
    monkeypatch.setattr(runner, "discover_sensor_topics", lambda **_kwargs: (
        [points], [imu], {points: "camera", imu: "camera"},
    ))
    monkeypatch.setattr(runner, "capture_sensor_artifacts", lambda **_kwargs: (
        next(sensor_outcomes), [], "sensor check",
    ))

    args = runner.parse_args([
        "--launch-file", "test.launch.py", "--image-topic", image,
        "--run-count", "4", "--restart-delay", "0", "--continue-on-failure",
        "--results-dir", str(tmp_path),
    ])
    assert runner.run(args) == 1
    result = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert [attempt["status"] for attempt in result["details"]["attempts"]] == [
        "passed", "failed", "failed", "passed",
    ]
    assert events[:-3] == [
        ("start", "test_0001"), ("subscribe", image), ("subscribe", points),
        ("subscribe", imu), ("stop", "test_0001"),
        ("unsubscribe", points), ("subscribe", points),
        ("start", "test_0002"), ("stop", "test_0002"),
        ("unsubscribe", points), ("subscribe", points),
        ("start", "test_0003"), ("stop", "test_0003"),
        ("unsubscribe", points), ("subscribe", points),
        ("start", "test_0004"), ("stop", "test_0004"),
    ]
    assert set(events[-3:]) == {
        ("unsubscribe", imu), ("unsubscribe", points), ("unsubscribe", image),
    }


def test_launch_restart_image_paths_are_per_camera_stream_and_non_overwriting(
    tmp_path,
):
    module = load_script(
        ROOT
        / "launch_restart_stream_check"
        / "launch_restart_stream_check.py",
        "launch_restart_stream_check_for_sensor_test",
    )
    existing = tmp_path / "camera_01" / "depth" / "image_0003.png"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"existing")
    sequence = module.ImagePathSequence(tmp_path)
    assert sequence.next_path(
        "/camera_01/depth/image_raw", ".png"
    ) == tmp_path / "camera_01" / "depth" / "image_0004.png"
    assert sequence.next_path(
        "/camera_02/color/image_raw", ".png"
    ) == tmp_path / "camera_02" / "color" / "image_0001.png"
    assert sequence.next_path(
        "/camera_01/depth/image_unaligned", ".png"
    ) == tmp_path / "camera_01" / "depth_unaligned" / "image_0001.png"
    assert sequence.next_path(
        "/camera_01/depth/image_raw/compressedDepth", ".jpg"
    ) == tmp_path / "camera_01" / "depth_compressed_depth" / "image_0001.jpg"
