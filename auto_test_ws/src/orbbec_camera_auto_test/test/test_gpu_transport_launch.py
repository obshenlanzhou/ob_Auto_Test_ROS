"""Exercise CUDA phase switching through the tool's launch without camera hardware."""

import sys
from pathlib import Path

import pytest
import yaml

pytest.importorskip("launch_ros")
from launch import LaunchDescription, LaunchService
from launch.actions import EmitEvent, ExecuteProcess, OpaqueFunction, TimerAction
from launch.events import Shutdown
from launch.launch_description_sources import load_python_launch_file_as_module


def test_cuda_restarts_camera_with_the_same_settings(tmp_path, monkeypatch):
    launches = Path(__file__).resolve().parents[2] / "orbbec_camera_transport_test/launch"
    benchmark = load_python_launch_file_as_module(launches / "transport_benchmark.launch.py")
    phases_path = launches / "cuda_benchmark_phases.py"
    phases = load_python_launch_file_as_module(phases_path)
    settings = tmp_path / "camera.yaml"
    settings.write_text("enable_gpu_transport: true\ncolor_fps: 30\n")
    stopped = tmp_path / "cpu-stopped"
    cpu_ready = tmp_path / "cpu-ready"
    observations = []

    def load_tool_phases(path):
        assert Path(path) == phases_path
        return phases

    def fake_container(*, name, **_kwargs):
        is_cpu = name == "cuda_benchmark_cpu_camera"
        code = (
            "import signal, sys\n"
            "from pathlib import Path\n"
            "def stop(*_):\n"
            "    if sys.argv[1] == 'True':\n"
            "        Path(sys.argv[2]).touch()\n"
            "    sys.exit(0)\n"
            "signal.signal(signal.SIGINT, stop)\n"
            "if sys.argv[1] == 'True':\n"
            "    Path(sys.argv[3]).touch()\n"
            "signal.pause()\n"
        )
        action = ExecuteProcess(cmd=[
            sys.executable, "-c", code, str(is_cpu), str(stopped), str(cpu_ready),
        ])
        action.node_name = "/" + name
        return action

    def record_camera(_, launch_arguments):
        camera = dict(launch_arguments)
        config = yaml.safe_load(Path(camera["config_file_path"]).read_text())
        observations.append((camera["enable_gpu_transport"], config, stopped.exists()))
        if config["enable_gpu_transport"]:
            return [EmitEvent(event=Shutdown(reason="CUDA phase started"))]
        return []

    def fake_probe(**kwargs):
        assert kwargs["package"] == "orbbec_camera_transport_test"
        assert kwargs["executable"] == "transport_subscriber"
        assert kwargs["parameters"][0]["topics"] == ["/camera/color/image_raw"]
        return ExecuteProcess(cmd=[
            sys.executable, "-c",
            "import sys, time\n"
            "from pathlib import Path\n"
            "for _ in range(100):\n"
            "    if Path(sys.argv[1]).is_file():\n"
            "        print('ORBBEC_BENCHMARK_START_', end='', flush=True)\n"
            "        time.sleep(0.05)\n"
            "        print('CUDA', flush=True)\n"
            "        break\n"
            "    time.sleep(0.02)\n",
            str(cpu_ready),
        ])

    monkeypatch.setattr(benchmark, "get_package_share_directory", lambda _name: str(tmp_path))
    monkeypatch.setattr(benchmark, "load_python_launch_file_as_module", load_tool_phases)
    monkeypatch.setattr(benchmark, "Node", fake_probe)
    monkeypatch.setattr(phases, "ComposableNodeContainer", fake_container)
    monkeypatch.setattr(phases, "IncludeLaunchDescription", lambda _, launch_arguments:
                        OpaqueFunction(function=record_camera, args=[list(launch_arguments)]))
    config = {
        "gpu_backend": "CUDA_BUFFER", "transport_mode": "cross_process",
        "transport_reliability": "best_effort", "duration_seconds": 2.0,
        "warmup_frames": 30, "warmup_timeout_sec": 60.0,
        "streams": [{"camera_name": "camera", "stream": "color", "kind": "image",
                     "topic": "/camera/color/image_raw", "host_clock": True}],
        "launches": [{"path": str(tmp_path / "camera.launch.py"),
                      "arguments": {"config_file_path": str(settings)}}],
    }
    service = LaunchService(noninteractive=True)
    actions = benchmark.setup_configured_benchmark(config, tmp_path / "config.json", service.context)
    service.include_launch_description(LaunchDescription([
        *actions,
        TimerAction(period=5.0, actions=[EmitEvent(event=Shutdown(reason="Test timed out"))]),
    ]))

    assert service.run() == 0
    assert observations == [
        ("false", {"enable_gpu_transport": False, "use_intra_process_comms": False,
                   "color_fps": 30}, False),
        ("true", {"enable_gpu_transport": True, "use_intra_process_comms": False,
                  "color_fps": 30}, True),
    ]
    assert yaml.safe_load(settings.read_text()) == {"enable_gpu_transport": True, "color_fps": 30}
