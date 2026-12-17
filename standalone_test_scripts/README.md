# Standalone Test Scripts

中文文档: [README.zh-CN.md](README.zh-CN.md)

This directory contains customer-facing test scripts that can run without the
`orbbec_camera_auto_test` framework. Each script should be self-contained and
should only depend on ROS, the Orbbec camera driver workspace, and standard
Python modules where possible.

## Stress logs and reports

Distribute the entire tool directory, including the local Python helpers.
All six cycle-based tools use compact English logs. The live monitor retains
elapsed time, cycle, pass and failure counts at completion. Open the full
report manually. The UI shows the requested total and short timestamps.
See `ui_stdout.log` for full dates, the UI command and process exit status.

```text
[INFO] Cycle=7 Start launch
[PASS] Cycle=7 Duration=8.32s
[INFO] Cycle=8 Start launch
[FAIL] Cycle=8 Stage=STREAM_VERIFY Camera=camera Topic=/camera/color/image_raw Error=no frames received
[DATA] DriverFPS=30.00 PublishFPS=0.00 ReceiveFPS=0.00
[CAUSE] ROS_DRIVER | Driver received frames but no publishing activity was detected.
```

`Stage` identifies the failed check. A cause is a diagnostic hint. For a
zero-frame timeout, check the matching camera's DEBUG or INFO FPS logs and
the exact topic in ROS 2 `device_status`. Missing measurements appear as
`N/A`. Insufficient evidence yields `UNKNOWN`. A failed image save that the
tool treats as a warning remains a warning.

| Test | Stages to check |
| --- | --- |
| Launch restart | `LAUNCH_EXIT`, `TOPIC_DISCOVERY`, `STREAM_VERIFY`, `SENSOR_CAPTURE` |
| Launch parameters | `LAUNCH_READY`, `PARAMETER_VERIFY`, `TOPIC_VERIFY`, `SERVICE_VERIFY` |
| Config export | `CONFIG_LOAD`, `EXPORT_SERVICE`, `EXPORT_FILE`, `CONFIG_COMPARE` |
| Preset | `PRESET_UPGRADE`, `PRESET_VERIFY`, `SENSOR_CAPTURE` |
| Firmware | `FIRMWARE_UPDATE` for command errors, `FIRMWARE_VERIFY` for missing or inconsistent success output |
| Stream toggle | See [stream toggle diagnostics](stream_toggle_stress_test/README.md#reading-the-logs) |

Preset A and B share a cycle number. Each preset has its own result and counts
toward `Total`. Check `terminal.log` for console output, `summary.md` for
stage counts and `result.json` for per-record `failure_details`.

## Depth topics during D2C stress tests

Launch restart, launch parameter load, export/load, preset upgrade and stream toggle
tests select depth topics per camera. Leave the image and point cloud lists empty
for automatic discovery. Explicitly selected topics are required.

- With hardware D2C, the public driver publishes aligned depth on `depth/image_raw`.
  The tests keep both advertised point clouds, `depth/points` and `depth_registered/points`.
  If `depth/image_unaligned` also appears, the tests check `get_device_config`
  and monitor that extra image only for software D2C.
- When `get_runtime_config` confirms that hardware D2C suppresses native depth,
  the tests select `depth_registered/image_raw` when both depth images are advertised.
  Discovery skips `depth/points` and keeps `depth_registered/points` when advertised.
- With software D2C, restart and configuration tests monitor both depth images.
  Automatic stream toggle discovery picks one image per `toggle_depth` service,
  preferring `depth/image_raw`.

Drivers without a configuration service retain the existing frame checks.
Missing frames alone never cause the tests to skip a topic.

## Directory Layout

```text
standalone_test_scripts/
├── README.md
├── README.zh-CN.md
├── export_load_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── export_load_stress_test.py
│   ├── config/
│   └── results/                  # Generated at runtime
├── preset_upgrade_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── preset_upgrade_stress_test.py
│   ├── config/
│   └── results/                  # Generated at runtime
├── firmware_update_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── firmware_update_stress_test.py
│   └── results/                  # Generated at runtime
├── launch_restart_stream_check/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── launch_restart_stream_check.py
│   └── results/                  # Generated at runtime
├── stream_toggle_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── stream_toggle_stress_test.py
│   └── results/                  # Generated at runtime
├── launch_param_load_stress/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── launch_param_load_stress.py
│   ├── config/
│   └── results/                  # Generated at runtime
├── image_receive_stats_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   └── image_topic_receive_stats.py
```

Most stress-test script directories own their generated `results/` directory.
`image_receive_stats_test` writes to the configured output directory instead.

## Package Compact Stress Results

After a stress run finishes, package one standalone result directory into a compact
`.tar.gz` archive:

```bash
python3 ./package_stress_results.py \
  ./stream_toggle_stress_test/results/20260824_150213_stream_toggle_v2.3.1
```

The default output is `<result-directory>.tar.gz` next to the source directory.
Use `--output /path/to/archive.tar.gz` to select another destination:

```bash
python3 ./package_stress_results.py /path/to/result \
  --output /path/to/camera_stress_result.tar.gz
```

Both completed-run archives and live failure snapshots support all six standalone stress scripts: export/load, firmware update, launch parameter load, launch restart, preset upgrade, and stream toggle. Image receive statistics is not a round-based packaging target. Preset windows use the actual `test_index` matching each log directory, not the outer loop that can contain multiple presets. Live snapshots also recognize `test_XXXX` identifiers in older preset events. Launch parameter packaging supports both the current `logs/test_XXXX` directory and the legacy `test_XXXX` layout.

When failures exist, packaging includes each failed round and up to two completed rounds before and after it, merging overlapping windows. Runs without failures retain the last five rounds.

While a standalone stress test is running, the UI package button creates a separate `_snapshot.tar.gz` without stopping the test. The equivalent CLI command is:

```bash
python3 ./package_stress_results.py /path/to/result \
  --snapshot --test-id stream_toggle_stress_test
```

Live snapshots identify completed rounds from `events.jsonl`, without requiring the final `result.json`. A failed round is included once the next round starts. If fewer than two following rounds have completed, only those available are included. If no finished failure exists, retry later. `packaging_snapshot.json` lists the selected rounds. Repeated packaging replaces the snapshot, leaving the final archive separate.

Per-round logs are limited to selected rounds. Shared events, terminal output, and continuous camera/SDK logs (including stream toggle logs) retain their full captured prefix, rather than an exact round slice. Appended data does not extend the archive being written.

## Environment

Most scripts that launch the camera driver can source ROS and camera driver
environments by command-line options:

```bash
--ros-setup /opt/ros/humble/setup.bash
--driver-setup /path/to/orbbec_camera_ws/install/setup.bash
```

`image_receive_stats_test` is a subscriber-only tool, but accepts the same
environment options so it can be launched consistently.

## Common Command and Result Contract

All public long options use kebab-case. Scripts use `--run-count` for a cycle
limit and `--duration` for a wall-time limit; when both are supplied, the first
limit reached stops the run. A camera is supplied as a repeatable launch-style
specification:

```bash
--camera name=camera_01,serial-number=SN001,usb-port=2-1
```

The supported fields are `name`, `serial-number`, `usb-port`, `device-ip`,
`device-port`, and `config-file-path`. Every field is optional and compatible
fields may be combined. Scripts that do not require explicit camera
configuration provide their own default.

All scripts expose `--continue-on-failure`. It is disabled by default, so the
first failure stops the test. When enabled, the failure is recorded and the
script continues with the next cycle, preset, update, or frame as applicable;
the final result and exit code still report failure.

Every run writes `terminal.log`, teeing the script's stdout and stderr without suppressing live terminal output.
When `--results-dir` is omitted, the default result directory name uses the
`YYYYMMDD_HHMMSS_<test-name>_v<tool-version>` format.
Every completed run also writes `result.json`, `summary.md`, and `events.jsonl`.
The `invocation` field in `result.json` records the complete reproducible command,
the original argument array, and the working directory.
`result.json` uses the common status values `passed`, `failed`, and
`interrupted`; the corresponding process exit codes are `0`, `1`, and `130`.
Invalid command-line usage returns `2`. Script-specific logs, images, CSV files,
and exports are listed in `result.json` under `artifacts`.

## Local Web UI Integration

Each script directory contains a developer-maintained `ui_manifest.json`.
The local Web UI discovers these manifests and generates basic and advanced
forms without exposing a raw argument field:

```text
http://127.0.0.1:8000/?workspace=standalone
```

UI run directories live under `auto_test_ws/results/ui_runs/` and use the
`YYYYMMDD_HHMMSS_standalone_<test-id>_v<tool-version>` format.

The manifest declares field types, defaults, risk level, and stop policy. Keep
the script independent: the manifest may describe its CLI, but the script must
not import the Web UI package.

## Script Index

| Script directory | Purpose | Details |
| --- | --- | --- |
| [launch_restart_stream_check](launch_restart_stream_check/README.md) | Repeatedly restart a launch file and check stream recovery | Saves image, point-cloud, and IMU evidence after every restart |
| [stream_toggle_stress_test](stream_toggle_stress_test/README.md) | Toggle individual/all image streams and verify recovery | Verifies point-cloud/IMU recovery during on states; supports ROS1/ROS2 |
| [launch_param_load_stress](launch_param_load_stress/README.md) | Stress-test launch parameter loading via `config_file_path` | Verifies parameters, services, images, point clouds, and IMU streams |
| [export_load_stress_test](export_load_stress_test/README.md) | Alternate JSON import/export and compare parameters | Also fixes and verifies a point-cloud/IMU baseline |
| [preset_upgrade_stress_test](preset_upgrade_stress_test/README.md) | Alternately update optional depth presets and verify streams | Saves image, point-cloud, and IMU evidence per preset test |
| [firmware_update_stress_test](firmware_update_stress_test/README.md) | Repeatedly call `firmware_update_tool --firmware_path` and check success logs | Firmware update command stress test; supports serial-number batch updates |
| [image_receive_stats_test](image_receive_stats_test/README.md) | Subscribe image topics and record receive-gap statistics | ROS1/ROS2 subscriber-side stream stall and timestamp monitor |

## Adding New Standalone Scripts

When adding a new script:

```text
Put each test script in its own directory
Include README.md and README.zh-CN.md in the script directory
Include a ui_manifest.json when the script should appear in the local Web UI
Use a clear name that describes the test scenario
Keep it independent from orbbec_camera_auto_test framework modules
Support --ros-version, --ros-setup, --driver-setup when ROS is needed
Accept the common camera, lifecycle, and environment options when applicable
Support --continue-on-failure and keep it disabled by default
Write result.json, summary.md, and events.jsonl using the common contract
Return 0 for pass, 1 for failure, 130 for interruption, and 2 for invalid arguments
```
