# Copyright 2026 Orbbec Inc.
# SPDX-License-Identifier: Apache-2.0

"""Load cameras from older Orbbec launches into the test component container."""

from ament_index_python.resources import get_resource
from launch import LaunchDescription
from launch.actions import GroupAction, IncludeLaunchDescription, OpaqueFunction, TimerAction
from launch.utilities import normalize_to_list_of_substitutions, perform_substitutions
from launch_ros.actions import ComposableNodeContainer, LoadComposableNodes, Node
from launch_ros.descriptions import ComposableNode


CAMERA_PACKAGE = "orbbec_camera"
CAMERA_PLUGIN = "orbbec_camera::OBCameraNodeDriver"


def load_in_test_container(camera_launch, target_container):
    try:
        components, _ = get_resource("rclcpp_components", CAMERA_PACKAGE)
    except LookupError:
        components = ""
    if not any(entry.partition(";")[0] == CAMERA_PLUGIN for entry in components.splitlines()):
        raise RuntimeError(f"IPC requires the installed camera component {CAMERA_PLUGIN}")
    return _redirect(camera_launch, target_container)


def _is_camera_component(context, description):
    return (perform_substitutions(context, description.package) == CAMERA_PACKAGE and
            perform_substitutions(context, description.node_plugin) == CAMERA_PLUGIN)


def _enable_camera_ipc(description):
    return ComposableNode(
        package=description.package, plugin=description.node_plugin,
        name=description.node_name, namespace=description.node_namespace,
        parameters=description.parameters, remappings=description.remappings,
        extra_arguments=[*(description.extra_arguments or ()), {"use_intra_process_comms": True}],
        condition=description.condition(),
    )


def _load_camera(context, action, target):
    # launch_ros has no accessors for these existing node options. Reuse its normalized
    # parameters and remappings so the original Launch and YAML still determine the values.
    if isinstance(action, ComposableNodeContainer):
        descriptions = action._ComposableNodeContainer__composable_node_descriptions or []
        cameras = [item for item in descriptions if _is_camera_component(context, item)]
        if not cameras:
            return [action]
        descriptions = [
            _enable_camera_ipc(item) if item in cameras else item for item in descriptions
            if item.condition() is None or item.condition().evaluate(context)
        ]
    else:
        if action.node_package is None or perform_substitutions(
            context, normalize_to_list_of_substitutions(action.node_package)
        ) != CAMERA_PACKAGE or perform_substitutions(
            context, normalize_to_list_of_substitutions(action.node_executable)
        ) != "orbbec_camera_node":
            return [action]
        if action._Node__arguments or action._Node__ros_arguments:
            raise RuntimeError("IPC cannot translate command-line arguments to orbbec_camera_node; "
                               "specify parameters and remappings through the camera Launch")
        descriptions = [ComposableNode(
            package=CAMERA_PACKAGE, plugin=CAMERA_PLUGIN,
            name=action._Node__node_name, namespace=action._Node__node_namespace,
            parameters=action._Node__parameters, remappings=action._Node__remappings,
            extra_arguments=[{"use_intra_process_comms": True}],
        )]
    return [LoadComposableNodes(target_container=target, composable_node_descriptions=descriptions)]


def _expand(context, action, target):
    return [_redirect(item, target) for item in action.execute(context) or []]


def _redirect(action, target):
    if isinstance(action, Node):
        return OpaqueFunction(function=_load_camera, args=[action, target], condition=action.condition)
    if isinstance(action, LaunchDescription):
        return LaunchDescription([_redirect(item, target) for item in action.entities])
    if isinstance(action, TimerAction):
        return TimerAction(period=action.period, actions=[_redirect(item, target) for item in action.actions],
                           condition=action.condition)
    if isinstance(action, (GroupAction, IncludeLaunchDescription, OpaqueFunction)):
        return OpaqueFunction(function=_expand, args=[action, target], condition=action.condition)
    return action
