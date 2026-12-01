"""Resolve explicit camera and topic lists for the transport benchmark."""

import re
from pathlib import Path

import yaml

from .gpu_benchmark import GPU_STREAMS, camera_launch_options, gpu_launch_problem


STREAM_TOPICS = {
    "color": "color/image_raw",
    "depth": "depth/image_raw",
    "ir": "ir/image_raw",
    "left_ir": "left_ir/image_raw",
    "right_ir": "right_ir/image_raw",
    "left_color": "left_color/image_raw",
    "right_color": "right_color/image_raw",
    "points": "depth/points",
    "colored_points": "depth_registered/points",
}
POINT_STREAMS = {"points", "colored_points"}
ROS_NAME = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*(?:/[a-zA-Z_][a-zA-Z_0-9]*)*")


def read_transport_config(path):
    path = Path(path).expanduser().resolve()
    try:
        with path.open(encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid transport camera YAML: {exc}") from exc
    if not isinstance(config, dict) or set(config) - {"launch", "arguments", "cameras"}:
        raise ValueError("Transport camera config must contain cameras and optional launch/arguments")
    cameras = config.get("cameras")
    if not isinstance(cameras, list) or not cameras:
        raise ValueError("Transport camera config must list at least one camera")
    if config.get("arguments") and not config.get("launch"):
        raise ValueError("Put arguments on each camera when using individual launches")
    return path, config


def _launch_path(value, directory, share):
    if not isinstance(value, str) or not value.endswith(".launch.py"):
        raise ValueError("Specify a ROS 2 .launch.py file for each camera or for the whole test")
    path = Path(value).expanduser()
    if not path.is_absolute():
        local = directory / path
        path = local if local.is_file() or path.parent != Path(".") else share / "launch" / path
    if not path.is_file():
        raise ValueError(f"Camera Launch file not found: {path}")
    return path.resolve()


def _launch_arguments(values, directory):
    if values is None:
        return {}
    if not isinstance(values, dict) or any(
        not isinstance(key, str) or type(value) not in (str, bool, int, float)
        for key, value in values.items()
    ):
        raise ValueError("Launch arguments must map names to scalar values")
    arguments = {key: str(value).lower() if isinstance(value, bool) else str(value)
                 for key, value in values.items()}
    if arguments.get("config_file_path"):
        local = directory / Path(arguments["config_file_path"]).expanduser()
        if local.is_file():
            arguments["config_file_path"] = str(local.resolve())
    return arguments


def _camera_streams(camera, name, time_domain):
    settings = camera.get("streams")
    if isinstance(settings, list) and all(isinstance(stream, str) for stream in settings):
        if len(set(settings)) != len(settings):
            raise ValueError(f"{name}: streams must be unique")
        settings = dict.fromkeys(settings)
    if not isinstance(settings, dict) or not settings:
        raise ValueError(f"{name}: list the streams that must be measured")
    streams = []
    for stream, specified_topic in settings.items():
        if stream not in STREAM_TOPICS:
            raise ValueError(f"{name}: unknown stream {stream}")
        topic = specified_topic if specified_topic is not None else f"/{name}/{STREAM_TOPICS[stream]}"
        if not isinstance(topic, str) or not topic.startswith("/") or not ROS_NAME.fullmatch(topic[1:]):
            raise ValueError(f"{name}: expected an absolute topic name for {stream}")
        streams.append({
            "camera_name": name, "stream": stream, "topic": topic,
            "kind": "points" if stream in POINT_STREAMS else "image",
            "host_clock": time_domain in ("global", "system"),
        })
    return streams


def prepare_single_gpu_config(launch, arguments, share, env, backend, results_dir):
    defaults = camera_launch_options(launch, env)
    if problem := gpu_launch_problem(backend, defaults):
        raise ValueError(problem)
    arguments = dict(arguments)
    camera_config = arguments.get("config_file_path")
    overrides = {}
    if camera_config:
        source = Path(camera_config).expanduser()
        if not source.is_absolute() and not source.is_file():
            source = share / "config" / source
        overrides = yaml.safe_load(source.read_text(encoding="utf-8"))
        if not isinstance(overrides, dict):
            raise ValueError(f"Expected a camera parameter mapping in {source}")
        for key in ("serial_number", "usb_port"):
            if arguments.get(key) and key in overrides and str(arguments[key]) != str(overrides[key]):
                raise ValueError(f"Camera config overrides the requested {key}")
    effective = {**defaults, **arguments, **overrides}
    if effective.get("device_preset") == "Dual Color Streams":
        raise ValueError("The single-camera GPU comparison does not support the dual-color preset")
    for flag in ("enable_ir", "enable_left_color", "enable_right_color"):
        if str(overrides.get(flag, arguments.get(flag))).lower() == "true":
            raise ValueError(f"The single-camera GPU comparison does not support {flag.removeprefix('enable_')}")
    flags = {flag: str(effective.get(flag)).strip().lower() == "true" for flag in GPU_STREAMS.values()}
    if flags["enable_point_cloud"] and not flags["enable_depth"]:
        raise ValueError("Enable depth to measure the depth point cloud")
    if flags["enable_colored_point_cloud"] and not (flags["enable_color"] and flags["enable_depth"]):
        raise ValueError("Enable color and depth to measure the colored point cloud")
    streams = [stream for stream, flag in GPU_STREAMS.items() if flags[flag]]
    if not streams:
        raise ValueError("Enable a GPU image or point cloud stream")

    name = str(effective.get("camera_name") or "camera").strip("/")
    time_domain = str(effective.get("time_domain") or "global").strip().lower()
    required = {**flags, "enable_gpu_transport": True, "use_intra_process_comms": False}
    for flag in ("enable_ir", "enable_left_color", "enable_right_color"):
        if flag in defaults:
            required[flag] = False
    arguments.update(required, camera_name=name)
    if camera_config:
        # The camera Launch gives YAML settings priority over its arguments.
        target = results_dir / "gpu_camera_params.yaml"
        target.write_text(yaml.safe_dump({**overrides, **required}, sort_keys=False), encoding="utf-8")
        arguments["config_file_path"] = str(target)
    return ([{"path": str(launch), "arguments": arguments}],
            _camera_streams({"streams": streams}, name, time_domain))


def prepare_transport_config(path, share, env, backend, intra_process):
    path, config = read_transport_config(path)
    aggregate = config.get("launch")
    composed = intra_process or backend.startswith("NITROS")
    gpu = backend != "NONE"
    launches = []
    defaults_by_path = {}

    def add_launch(value, arguments, name=None):
        launch = _launch_path(value, path.parent, share)
        if launch not in defaults_by_path:
            defaults_by_path[launch] = camera_launch_options(launch, env)
        defaults = defaults_by_path[launch]
        if gpu:
            if problem := gpu_launch_problem(backend, defaults):
                raise ValueError(f"{launch.name}: {problem}")
        elif composed and not {
            "component_container_name", "use_intra_process_comms"
        } <= defaults.keys():
            raise ValueError(f"{launch.name} must forward component_container_name and use_intra_process_comms. "
                             "Use individual compatible camera launches in the configuration.")
        if name is not None:
            if "camera_name" not in defaults:
                raise ValueError(f"{launch.name} does not expose camera_name")
            arguments["camera_name"] = name
        if "use_intra_process_comms" in defaults:
            arguments["use_intra_process_comms"] = str(intra_process).lower()
        if "enable_gpu_transport" in defaults:
            arguments["enable_gpu_transport"] = str(gpu).lower()
        unknown = arguments.keys() - defaults.keys()
        if unknown:
            raise ValueError(f"{launch.name} does not declare: {', '.join(sorted(unknown))}")
        launches.append({"path": str(launch), "arguments": arguments})
        return defaults

    if aggregate:
        add_launch(aggregate, _launch_arguments(config.get("arguments"), path.parent))
    names = set()
    devices = set()
    streams = []
    for camera in config["cameras"]:
        if not isinstance(camera, dict) or set(camera) - {
            "name", "launch", "arguments", "streams", "time_domain",
        }:
            raise ValueError("Each camera must specify name and streams. "
                             "Optional keys are launch, arguments and time_domain.")
        name = camera.get("name")
        if not isinstance(name, str) or not ROS_NAME.fullmatch(name) or "/" in name or name in names:
            raise ValueError(f"Expected a unique camera namespace, got {name!r}")
        names.add(name)
        if aggregate:
            if camera.get("launch") or camera.get("arguments"):
                raise ValueError(f"{name}: use either the top-level launch or an individual launch")
            time_domain = camera.get("time_domain", "global")
        else:
            arguments = _launch_arguments(camera.get("arguments"), path.parent)
            defaults = add_launch(camera.get("launch"), arguments, name)
            for selector in ("serial_number", "usb_port"):
                value = arguments.get(selector)
                if value:
                    if (selector, value) in devices:
                        raise ValueError(f"Duplicate camera {selector}: {value}")
                    devices.add((selector, value))
            if len(config["cameras"]) > 1 and not any(arguments.get(key) for key in ("serial_number", "usb_port")):
                raise ValueError(f"{name}: specify serial_number or usb_port")
            if "device_num" in defaults:
                arguments.setdefault("device_num", str(len(config["cameras"])))
            if "time_domain" in defaults:
                arguments.setdefault("time_domain", str(camera.get("time_domain", "global")))
            time_domain = arguments.get("time_domain", camera.get("time_domain", "global"))
            if arguments.get("config_file_path"):
                camera_config = Path(arguments["config_file_path"]).expanduser()
                if not camera_config.is_absolute():
                    camera_config = share / "config" / camera_config
                with camera_config.open(encoding="utf-8") as file:
                    overrides = yaml.safe_load(file)
                if not isinstance(overrides, dict):
                    raise ValueError(f"Expected a camera parameter mapping in {camera_config}")
                for key in ("camera_name", "serial_number", "usb_port",
                            "enable_gpu_transport", "use_intra_process_comms"):
                    if backend == "CUDA_BUFFER" and key in (
                        "enable_gpu_transport", "use_intra_process_comms",
                    ):
                        continue  # The phase launcher supplies both settings in its YAML copy.
                    if key not in overrides or key not in arguments:
                        continue
                    value = overrides[key]
                    text = str(value).lower() if isinstance(value, bool) else str(value)
                    if text != arguments[key]:
                        raise ValueError(f"{name}: {camera_config.name} overrides requested {key}")
                time_domain = overrides.get("time_domain", time_domain)
                arguments["config_file_path"] = str(camera_config.resolve())
        if time_domain not in ("global", "system", "device", "unknown"):
            raise ValueError(f"{name}: invalid time_domain {time_domain!r}")
        streams.extend(_camera_streams(camera, name, time_domain))
    if len({stream["topic"] for stream in streams}) != len(streams):
        raise ValueError("Each selected stream must have a unique topic")
    return launches, streams
