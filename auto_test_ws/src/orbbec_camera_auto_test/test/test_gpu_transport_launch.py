"""Verify that GPU tests start the selected camera launch once with GPU enabled."""

from pathlib import Path

import pytest
import yaml

pytest.importorskip("launch_ros")
from launch import LaunchDescription, LaunchService
from launch.actions import EmitEvent, OpaqueFunction
from launch.events import Shutdown
from launch.launch_description_sources import load_python_launch_file_as_module


@pytest.mark.parametrize("backend", ["NITROS_GXF", "NITROS_BUFFER", "CUDA_BUFFER"])
def test_gpu_launch_starts_only_gpu_publishers(tmp_path, monkeypatch, backend):
    launches = Path(__file__).resolve().parents[2] / "orbbec_camera_transport_test/launch"
    benchmark = load_python_launch_file_as_module(str(launches / "transport_benchmark.launch.py"))
    gpu_launch_path = launches / "gpu_camera_benchmark.py"
    gpu_launch = load_python_launch_file_as_module(str(gpu_launch_path))
    settings = tmp_path / "camera.yaml"
    original = {"enable_gpu_transport": False, "use_intra_process_comms": True, "color_fps": 30}
    settings.write_text(yaml.safe_dump(original))
    nitros = backend.startswith("NITROS")
    container = "transport_benchmark_container" if nitros else "cuda_benchmark_camera"
    topic = "/camera/color/image_raw"
    started = []

    def load_gpu_launch(path):
        assert path == str(gpu_launch_path)
        return gpu_launch

    def fake_container(*, name, executable, composable_node_descriptions, **_options):
        assert name == container
        assert executable == ("component_container_mt" if nitros else "component_container")
        if nitros:
            probe, = composable_node_descriptions
            assert probe["plugin"] == "orbbec_camera_transport_test::TransportSubscriber"
            assert probe["parameters"][0]["topics"] == [topic]
        else:
            assert not composable_node_descriptions
        return OpaqueFunction(function=lambda _: started.append("container"))

    def fake_probe(**kwargs):
        assert kwargs["package"] == "orbbec_camera_transport_test"
        assert kwargs["executable"] == "transport_subscriber"
        assert kwargs["parameters"][0]["topics"] == [topic]
        return OpaqueFunction(function=lambda _: started.append("probe"))

    def record_camera(_, launch_arguments):
        args = dict(launch_arguments)
        assert args["component_container_name"] == f"/{container}"
        assert args["enable_gpu_transport"] == "true"
        assert args["use_intra_process_comms"] == "false"
        assert args["enable_color"] == "true"
        assert args["color_fps"] == "30"
        config = yaml.safe_load(Path(args["config_file_path"]).read_text())
        assert config == {"enable_gpu_transport": True, "use_intra_process_comms": False,
                          "color_fps": 30}
        started.append("camera")
        return [EmitEvent(event=Shutdown(reason="GPU camera started"))]

    monkeypatch.setattr(benchmark, "get_package_share_directory", lambda _name: str(tmp_path))
    monkeypatch.setattr(benchmark, "load_python_launch_file_as_module", load_gpu_launch)
    monkeypatch.setattr(gpu_launch, "Node", fake_probe)
    monkeypatch.setattr(gpu_launch, "ComposableNodeContainer", fake_container)
    monkeypatch.setattr(gpu_launch, "ComposableNode", lambda **kwargs: kwargs)
    monkeypatch.setattr(gpu_launch, "IncludeLaunchDescription", lambda _, launch_arguments:
                        OpaqueFunction(function=record_camera, args=[list(launch_arguments)]))
    config = {
        "gpu_backend": backend, "transport_mode": "intra_process" if nitros else "cross_process",
        "transport_reliability": "best_effort", "duration_seconds": 2.0,
        "warmup_frames": 30, "warmup_timeout_sec": 60.0,
        "streams": [{"camera_name": "camera", "stream": "color", "kind": "image",
                     "topic": topic, "host_clock": True}],
        "launches": [{"path": str(tmp_path / "camera.launch.py"),
                      "arguments": {"config_file_path": str(settings), "enable_color": True,
                                    "color_fps": 30}}],
    }
    service = LaunchService(noninteractive=True)
    actions = benchmark.setup_configured_benchmark(config, tmp_path / "config.json", service.context)
    service.include_launch_description(LaunchDescription(actions))

    assert service.run() == 0
    assert started == (["container", "camera"] if nitros else ["probe", "container", "camera"])
    assert yaml.safe_load(settings.read_text()) == original
