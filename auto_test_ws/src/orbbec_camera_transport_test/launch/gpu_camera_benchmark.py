# Copyright 2026 Orbbec Inc.
# SPDX-License-Identifier: Apache-2.0

"""Start the GPU camera publishers and the matching test subscriber."""

from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from launch.actions import GroupAction, IncludeLaunchDescription, OpaqueFunction, RegisterEventHandler
from launch.event_handlers import OnShutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import ComposableNodeContainer, Node
from launch_ros.descriptions import ComposableNode


def setup_gpu_benchmark(launches, camera_share, process_env, parameters, shutdown):
    nitros = parameters['gpu_backend'].startswith('NITROS')
    package = 'orbbec_camera_transport_test'
    name = 'transport_benchmark_container' if nitros else 'cuda_benchmark_camera'
    camera_settings = TemporaryDirectory(prefix='orbbec-gpu-benchmark-')
    cameras = []
    for index, launch in enumerate(launches):
        arguments = dict(launch['arguments'])
        # NITROS data endpoints enable their own IPC. CUDA Buffer uses separate processes.
        arguments.update(component_container_name=f'/{name}',
                         use_intra_process_comms=False, enable_gpu_transport=True)
        if arguments.get('config_file_path'):
            source = Path(arguments['config_file_path']).expanduser()
            if not source.is_absolute() and not source.is_file():
                source = camera_share / 'config' / source
            settings = yaml.safe_load(source.read_text(encoding='utf-8'))
            if not isinstance(settings, dict):
                raise ValueError(f'Expected a camera parameter mapping in {source}')
            settings.update(enable_gpu_transport=True, use_intra_process_comms=False)
            config = Path(camera_settings.name) / f'camera-{index}.yaml'
            config.write_text(yaml.safe_dump(settings, sort_keys=False), encoding='utf-8')
            arguments['config_file_path'] = str(config)
        cameras.append(GroupAction([IncludeLaunchDescription(
            PythonLaunchDescriptionSource(launch['path']),
            launch_arguments={
                key: str(value).lower() if isinstance(value, bool) else str(value)
                for key, value in arguments.items()
            }.items(),
        )]))

    # Both processes exit during normal CUDA teardown. Emit Shutdown only once,
    # even if both exit events are queued before launch processes the first one.
    shutdown_requested = False

    def shutdown_once(event, context):
        nonlocal shutdown_requested
        if shutdown_requested or context.is_shutdown:
            return None
        shutdown_requested = True
        return shutdown

    components = []
    actions = [RegisterEventHandler(OnShutdown(on_shutdown=[
        OpaqueFunction(function=lambda _: camera_settings.cleanup()),
    ]))]
    if nitros:
        components.append(ComposableNode(
            package=package, plugin=f'{package}::TransportSubscriber', parameters=[parameters],
        ))
    else:
        actions.append(Node(package=package, executable='transport_subscriber',
                            parameters=[parameters], additional_env=process_env,
                            output='screen', on_exit=shutdown_once))
    actions.append(ComposableNodeContainer(
        name=name, namespace='/', package='rclcpp_components',
        executable='component_container_mt' if nitros else 'component_container',
        composable_node_descriptions=components, additional_env=process_env,
        output='screen', on_exit=shutdown_once,
    ))
    return [*actions, *cameras]
