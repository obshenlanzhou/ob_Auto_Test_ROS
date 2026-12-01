# Copyright 2026 Orbbec Inc.
# SPDX-License-Identifier: Apache-2.0

"""Start the CPU and CUDA cameras in turn, with the same stream configuration."""

from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from launch.actions import EmitEvent, GroupAction, IncludeLaunchDescription, LogInfo
from launch.actions import OpaqueFunction, RegisterEventHandler
from launch.event_handlers import OnProcessExit, OnProcessIO, OnShutdown
from launch.events import matches_action
from launch.events.process import ShutdownProcess
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import ComposableNodeContainer


CUDA_PHASE_REQUEST = b'ORBBEC_BENCHMARK_START_CUDA'


def cuda_camera_phases(context, probe, launches, camera_share, process_env):
    namespace = context.launch_configurations.get('ros_namespace', '')
    cameras = []
    for launch in launches:
        arguments = dict(launch['arguments'])
        settings = None
        if arguments.get('config_file_path'):
            source = Path(arguments['config_file_path']).expanduser()
            if not source.is_absolute() and not source.is_file():
                source = camera_share / 'config' / source
            settings = yaml.safe_load(source.read_text(encoding='utf-8'))
            if not isinstance(settings, dict):
                raise ValueError(f'Expected a camera parameter mapping in {source}')
        cameras.append((launch['path'], arguments, settings))

    configs = TemporaryDirectory(prefix='orbbec-cuda-benchmark-')

    def load_cameras(_context, container, gpu_enabled):
        includes = []
        for index, (path, launch_arguments, settings) in enumerate(cameras):
            arguments = dict(launch_arguments)
            arguments.update(
                component_container_name=container.node_name,
                use_intra_process_comms='false',
                enable_gpu_transport=str(gpu_enabled).lower(),
            )
            if settings is not None:
                overrides = {**settings, 'enable_gpu_transport': gpu_enabled,
                             'use_intra_process_comms': False}
                config = Path(configs.name) / f'{gpu_enabled}-{index}.yaml'
                config.write_text(yaml.safe_dump(overrides, sort_keys=False), encoding='utf-8')
                arguments['config_file_path'] = str(config)
            includes.append(GroupAction([IncludeLaunchDescription(
                PythonLaunchDescriptionSource(path),
                launch_arguments=arguments.items(),
            )]))
        return includes

    def camera_phase(name, gpu_enabled):
        container = ComposableNodeContainer(
            name=name, namespace='', package='rclcpp_components',
            executable='component_container', additional_env=process_env, output='screen',
        )
        return container, OpaqueFunction(
            function=load_cameras, args=[container, gpu_enabled],
        )

    cpu, load_cpu = camera_phase('cuda_benchmark_cpu_camera', False)
    cuda, load_cuda = camera_phase('cuda_benchmark_gpu_camera', True)
    switching = False
    pending = b''

    def request_cuda(event):
        nonlocal switching, pending
        if switching:
            return []
        *lines, pending = (pending + event.text).split(b'\n')
        if CUDA_PHASE_REQUEST in (line.strip() for line in lines):
            switching = True
            return [EmitEvent(event=ShutdownProcess(process_matcher=matches_action(cpu)))]
        return []

    def cpu_exited(event, context):
        if context.is_shutdown:
            return []
        if not switching or event.returncode != 0:
            raise RuntimeError(f'CPU camera container exited with code {event.returncode}')
        return [LogInfo(msg='Starting the camera with CUDA Buffer enabled'),
                GroupAction([cuda, load_cuda], launch_configurations={'ros_namespace': namespace})]

    def cuda_exited(event, context):
        if not context.is_shutdown:
            raise RuntimeError(f'CUDA camera container exited with code {event.returncode}')
        return []

    return [
        RegisterEventHandler(OnProcessIO(target_action=probe, on_stdout=request_cuda)),
        RegisterEventHandler(OnProcessExit(target_action=cpu, on_exit=cpu_exited)),
        RegisterEventHandler(OnProcessExit(target_action=cuda, on_exit=cuda_exited)),
        RegisterEventHandler(OnShutdown(on_shutdown=[
            OpaqueFunction(function=lambda _: configs.cleanup()),
        ])),
        probe,
        GroupAction([cpu, load_cpu]),
    ]
