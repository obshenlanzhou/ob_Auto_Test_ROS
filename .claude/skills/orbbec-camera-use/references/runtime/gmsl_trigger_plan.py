#!/usr/bin/env python3
"""Check GMSL trigger ownership and read ROS 2 receiver readiness."""

import argparse
import json
import math
import re
import sys
import time
from pathlib import Path


ROS_PATH = re.compile(r'/[A-Za-z_][A-Za-z0-9_]*(?:/[A-Za-z_][A-Za-z0-9_]*)*\Z')


def validate_plan(value):
    if not isinstance(value, dict) or value.keys() != {'source', 'mode', 'cameras'}:
        raise ValueError('plan requires source, mode and cameras')
    source, mode, cameras = (value[k] for k in ('source', 'mode', 'cameras'))
    if source not in ('host', 'external') or mode not in ('HARDWARE_TRIGGERING', 'SECONDARY_SYNCED'):
        raise ValueError('use source host/external and mode HARDWARE_TRIGGERING/SECONDARY_SYNCED')
    if not isinstance(cameras, list) or not cameras:
        raise ValueError('cameras must be a nonempty list')
    names, serials, owners, receivers = set(), set(), [], []
    for camera in cameras:
        if not isinstance(camera, dict) or camera.keys() != {
                'namespace', 'serial', 'enable_gmsl_trigger', 'topics'}:
            raise ValueError('each camera requires namespace, serial, enable_gmsl_trigger and topics')
        name, serial = camera['namespace'], camera['serial']
        owner, topics = camera['enable_gmsl_trigger'], camera['topics']
        if not isinstance(name, str) or not ROS_PATH.fullmatch(name):
            raise ValueError('camera namespace must be an absolute ROS name')
        if not isinstance(serial, str) or not serial or serial != serial.strip():
            raise ValueError(f'{name} requires an exact serial')
        if name in names or serial in serials:
            raise ValueError(f'duplicate camera namespace or serial: {name}')
        if type(owner) is not bool:
            raise ValueError(f'{name} enable_gmsl_trigger must be boolean')
        if (not isinstance(topics, list) or not topics or
                any(not isinstance(t, str) or not t.startswith(name + '/') or
                    not ROS_PATH.fullmatch(t) for t in topics) or len(set(topics)) != len(topics)):
            raise ValueError(f'{name} topics must be distinct and inside its namespace')
        names.add(name)
        serials.add(serial)
        (owners if owner else receivers).append(camera)
    required = 1 if source == 'host' else 0
    if len(owners) != required:
        raise ValueError(f'{source} source requires exactly {required} host trigger owner(s)')
    return owners[0]['namespace'] if owners else None, receivers


def check_identity(camera, response, config, mode):
    name = camera['namespace']
    if not response.success or response.info.serial_number != camera['serial']:
        raise ValueError(f'{name} reported a different device or failed get_device_info')
    if not config.success or config.sync_mode != mode:
        raise ValueError(f'{name} did not report mode {mode}')


def wait_receivers(receivers, mode, timeout):
    if not receivers:
        return []
    import rclpy
    from orbbec_camera_msgs.srv import GetBool, GetDeviceConfig, GetDeviceInfo

    deadline = time.monotonic() + timeout
    rclpy.init()
    node = None
    try:
        node = rclpy.create_node('gmsl_receiver_readiness')
        clients = []
        for camera in receivers:
            services = {}
            for suffix, service in (('get_device_info', GetDeviceInfo),
                                    ('get_device_config', GetDeviceConfig),
                                    ('get_streams_enable', GetBool)):
                path = camera['namespace'] + '/' + suffix
                services[suffix] = (node.create_client(service, path), service.Request(), path)
            clients.append((camera, services))
        remaining = clients
        while time.monotonic() < deadline:
            remaining = []
            checked = []
            for camera, services in clients:
                if not all(client.service_is_ready() for client, _, _ in services.values()):
                    remaining.append((camera, services))
                    continue
                if not all(node.get_publishers_info_by_topic(t) for t in camera['topics']):
                    remaining.append((camera, services))
                    continue
                futures = {key: (client.call_async(request), path)
                           for key, (client, request, path) in services.items()}
                replies = {}
                for key, (future, path) in futures.items():
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError(path)
                    rclpy.spin_until_future_complete(node, future, timeout_sec=left)
                    if not future.done() or future.result() is None:
                        raise TimeoutError(path)
                    replies[key] = future.result()
                info, cfg, streams = (replies[k] for k in ('get_device_info', 'get_device_config',
                                                          'get_streams_enable'))
                check_identity(camera, info, cfg, mode)
                if streams.success and streams.data:
                    checked.append({'namespace': camera['namespace'], 'serial': info.info.serial_number,
                                    'sync_mode': cfg.sync_mode, 'topics': camera['topics']})
                else:
                    remaining.append((camera, services))
            if not remaining:
                return checked
            rclpy.spin_once(node, timeout_sec=max(0, min(0.2, deadline - time.monotonic())))
        raise TimeoutError(', '.join(camera['namespace'] for camera, _ in remaining))
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--wait-receivers', action='store_true')
    parser.add_argument('--timeout', type=float, default=25)
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('--timeout must be positive and finite')
    try:
        plan = json.loads(args.plan.read_text())
        owner, receivers = validate_plan(plan)
        result = {'status': 'plan_valid', 'source': plan['source'], 'owner': owner,
                  'expected_receivers': [camera['namespace'] for camera in receivers]}
        if args.wait_receivers:
            result['ready_receivers'] = wait_receivers(receivers, plan['mode'], args.timeout)
            result['status'] = 'receivers_ready'
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, TimeoutError, ImportError, RuntimeError) as error:
        print(json.dumps({'status': 'blocked', 'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
