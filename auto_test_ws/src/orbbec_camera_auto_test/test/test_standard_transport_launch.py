"""Exercise shared IPC loading through the older Orbbec Launch layouts."""

import json
from pathlib import Path

import pytest

pytest.importorskip("launch_ros")
from launch import LaunchDescription, LaunchService
from launch.actions import OpaqueFunction
from launch.launch_description_sources import load_python_launch_file_as_module
from launch_ros.actions import ComposableNodeContainer
from launch_ros.actions.load_composable_nodes import get_composable_node_load_request
from rclpy.parameter import Parameter


LAUNCH_DIR = Path(__file__).resolve().parents[2] / "orbbec_camera_transport_test/launch"
CAMERA_LAUNCH = """
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import ComposableNodeContainer, Node, PushRosNamespace
from launch_ros.descriptions import ComposableNode, ParameterValue

def generate_launch_description():
    camera = LaunchConfiguration("camera_name")

    def start(context):
        params = [{"serial_number": ParameterValue(LaunchConfiguration("serial_number"), value_type=str),
                   "enable_color": True}]
        options = dict(package="orbbec_camera", parameters=params,
                       remappings=[("color/image_raw", "color/test_image")])
        if STANDALONE:
            return [Node(executable="orbbec_camera_node", name="ob_camera_node",
                         namespace=camera, **options)]
        component = ComposableNode(plugin="orbbec_camera::OBCameraNodeDriver",
                                   name=camera, namespace="", **options)
        return [GroupAction([PushRosNamespace(camera), ComposableNodeContainer(
            name="camera_container", namespace="", package="rclcpp_components",
            executable="component_container", composable_node_descriptions=[component],
        )])]

    return LaunchDescription([
        DeclareLaunchArgument("camera_name", default_value="camera"),
        DeclareLaunchArgument("serial_number", default_value="001"),
        OpaqueFunction(function=start),
    ])
"""


@pytest.fixture
def legacy_ipc(monkeypatch):
    benchmark = load_python_launch_file_as_module(str(LAUNCH_DIR / "transport_benchmark.launch.py"))
    adapter = load_python_launch_file_as_module(str(LAUNCH_DIR / "legacy_camera_ipc.py"))
    monkeypatch.setattr(benchmark, "load_python_launch_file_as_module", lambda path:
                        adapter if Path(path).name == "legacy_camera_ipc.py"
                        else load_python_launch_file_as_module(path))
    monkeypatch.setattr(adapter, "get_resource", lambda *_: (
        "orbbec_camera::OBCameraNodeDriver;lib/liborbbec_camera.so", "/test"
    ))
    requests = []

    def record(context, target, descriptions):
        for description in descriptions:
            requests.append((target, get_composable_node_load_request(description, context)))
        return []

    def fake_load(*, target_container, composable_node_descriptions):
        return OpaqueFunction(function=record, args=[target_container, composable_node_descriptions])

    monkeypatch.setattr(adapter, "LoadComposableNodes", fake_load)
    return benchmark, adapter, requests


@pytest.mark.parametrize("standalone", [False, True])
def test_single_camera_uses_legacy_launch_parameters_for_ipc(tmp_path, legacy_ipc, standalone):
    benchmark, _, requests = legacy_ipc
    camera = tmp_path / "camera.launch.py"
    camera.write_text(f"STANDALONE = {standalone}\n" + CAMERA_LAUNCH)
    config = tmp_path / "transport_config.json"
    config.write_text(json.dumps({
        "camera_launch": str(camera), "camera_arguments": {"camera_name": "cam"},
        "transport_mode": "intra_process", "duration_seconds": 2.0,
    }))
    service = LaunchService(noninteractive=True)
    service.context.launch_configurations["benchmark_config"] = str(config)
    container, camera_action = benchmark.setup_benchmark(service.context)
    assert isinstance(container, ComposableNodeContainer)
    probe, = container._ComposableNodeContainer__composable_node_descriptions
    request = get_composable_node_load_request(probe, service.context)
    assert {param.name: Parameter.from_parameter_msg(param).value
            for param in request.extra_arguments} == {"use_intra_process_comms": True}
    service.include_launch_description(LaunchDescription([camera_action]))
    assert service.run() == 0

    (target, request), = requests
    assert target == benchmark.CONTAINER
    assert request.node_namespace == "/cam"
    assert request.node_name == ("ob_camera_node" if standalone else "cam")
    assert request.remap_rules == ["color/image_raw:=color/test_image"]
    assert {param.name: Parameter.from_parameter_msg(param).value
            for param in request.parameters} == {"serial_number": "001", "enable_color": True}
    assert {param.name: Parameter.from_parameter_msg(param).value
            for param in request.extra_arguments} == {"use_intra_process_comms": True}


def test_legacy_multi_camera_includes_keep_start_order_and_camera_arguments(tmp_path, legacy_ipc):
    benchmark, _, requests = legacy_ipc
    camera = tmp_path / "camera.launch.py"
    camera.write_text("STANDALONE = False\n" + CAMERA_LAUNCH)
    multi = tmp_path / "multi_camera.launch.py"
    multi.write_text(f"""
from launch import LaunchDescription
from launch.actions import GroupAction, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource

def generate_launch_description():
    def camera(name, serial):
        return GroupAction([IncludeLaunchDescription(
            PythonLaunchDescriptionSource({str(camera)!r}),
            launch_arguments={{"camera_name": name, "serial_number": serial}}.items(),
        )])
    return LaunchDescription([
        TimerAction(period=0.0, actions=[camera("secondary", "002")]),
        TimerAction(period=0.05, actions=[camera("primary", "001")]),
    ])
""")
    config = {
        "gpu_backend": "NONE", "transport_mode": "intra_process",
        "transport_reliability": "best_effort", "duration_seconds": 2.0,
        "warmup_frames": 30, "warmup_timeout_sec": 60.0,
        "streams": [{"camera_name": name, "stream": "color", "kind": "image",
                     "topic": f"/{name}/color/image_raw", "host_clock": True}
                    for name in ("primary", "secondary")],
        "launches": [{"path": str(multi), "arguments": {}}],
    }
    service = LaunchService(noninteractive=True)
    container, camera_action = benchmark.setup_configured_benchmark(
        config, tmp_path / "transport_config.json", service.context,
    )
    assert isinstance(container, ComposableNodeContainer)
    service.include_launch_description(LaunchDescription([camera_action]))
    assert service.run() == 0
    assert [(target, request.node_namespace) for target, request in requests] == [
        (benchmark.CONTAINER, "/secondary"), (benchmark.CONTAINER, "/primary"),
    ]
    assert [Parameter.from_parameter_msg(request.parameters[0]).value for _, request in requests] == [
        "002", "001",
    ]
    assert all(Parameter.from_parameter_msg(request.extra_arguments[-1]).value
               for _, request in requests)


def test_legacy_ipc_reports_missing_camera_component(legacy_ipc, monkeypatch):
    _, adapter, _ = legacy_ipc

    def missing(*_args):
        raise LookupError("No registered components")

    monkeypatch.setattr(adapter, "get_resource", missing)
    with pytest.raises(RuntimeError, match="IPC requires.*OBCameraNodeDriver"):
        adapter.load_in_test_container(LaunchDescription(), "/test")
