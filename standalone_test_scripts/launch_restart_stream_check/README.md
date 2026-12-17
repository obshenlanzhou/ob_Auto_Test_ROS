# Launch Restart Stream Check

中文文档: [README.zh-CN.md](README.zh-CN.md)

## Introduction

Repeatedly restart a ROS launch file and verify that every image stream recovers
and remains stable after each restart.

Typical flow per restart:

```text
Start launch → discover or subscribe to image topics
Save the first images as soon as streams publish → verify continued stability
Stop launch → wait restart delay → repeat until duration ends
```

## Usage

### Single Camera

```bash
cd standalone_test_scripts

python3 ./launch_restart_stream_check/launch_restart_stream_check.py \
  --ros-version 2 \
  --ros-setup /opt/ros/humble/setup.bash \
  --driver-setup /path/to/camera_ws/install/setup.bash \
  --launch-file gemini_330_series.launch.py \
  --duration 1h
```

ROS 1:

```bash
python3 ./launch_restart_stream_check/launch_restart_stream_check.py \
  --ros-version 1 \
  --ros-setup /opt/ros/noetic/setup.bash \
  --driver-setup /path/to/camera_ws/devel/setup.bash \
  --launch-file gemini_330_series.launch \
  --duration 1h
```

If `--image-topic` is not given, the script auto-discovers all
`sensor_msgs/Image` topics during the first launch and monitors the same list
in later restarts.

### Multi-Camera

Pass `--image-topic` once per topic to monitor, or omit it to auto-discover all
streams from a multi-camera launch file:

> **Note:** The tool cannot configure the current multi-camera launch. Before running, edit each
> camera's name, serial number/USB port, `log_level`, and `log_file_name` in the launch file.

```bash
python3 ./launch_restart_stream_check/launch_restart_stream_check.py \
  --ros-version 2 \
  --ros-setup /opt/ros/humble/setup.bash \
  --driver-setup /path/to/camera_ws/install/setup.bash \
  --launch-file multi_camera.launch.py \
  --image-topic /camera_01/color/image_raw \
  --image-topic /camera_01/depth/image_raw \
  --image-topic /camera_02/color/image_raw \
  --image-topic /camera_02/depth/image_raw \
  --duration 1h
```

### Options

| Option | Default | Description |
| --- | --- | --- |
| `--ros-version` | `$ROS_VERSION` or `2` | ROS version, either `1` or `2` |
| `--ros-setup` | `$ORBBEC_ROS_SETUP` or empty | Path to the ROS environment setup script |
| `--driver-setup` | `$ORBBEC_CAMERA_SETUP` or empty | Path to the Orbbec driver environment setup script |
| `--camera-model` | empty | Camera model with a built-in default launch, such as `gemini_301` |
| `--launch-file` | empty | Launch filename or path; required unless a built-in `--camera-model` is used |
| `--image-topic` | auto-discovered | Image topic to monitor; repeatable |
| `--point-cloud-topic` | first-launch discovery | Required `PointCloud2` topic after every restart; repeatable, supports `{camera}` |
| `--imu-topic` | first-launch discovery | Required `Imu` topic after every restart; repeatable, supports `{camera}` |
| `--save-image-count` | `1` | Artifacts per topic after each restart; image capture does not wait for stability validation; `0` = validation only |
| `--skip-image-frames` | `0` | After each restart, skip the first N messages independently on every image, point cloud, and IMU topic before capture |
| `--launch-arg` | — | Extra launch argument (e.g. `enable_ir=true`); repeatable, format `KEY=VALUE` or `KEY:=VALUE` |
| `--sdk-log-level` | `debug` | Orbbec SDK log level |
| `--duration` | empty | Total run time; supports seconds, `30m`, `2h`, and similar formats |
| `--run-count` | empty | Maximum completed restart cycles |
| `--continue-on-failure` | disabled | Clean up a failed restart and continue with the next one; the final result still fails |
| `--stable-seconds` | `5` | Continuous receive time required for a stream to be considered stable |
| `--stream-timeout` | `20` | Seconds to wait for a stream to become stable per restart |
| `--max-gap-seconds` | `1.5` | Maximum allowed gap between consecutive frames |
| `--restart-delay` | `2` | Seconds to wait between stop and next start |

At least one of `--run-count` and `--duration` is required. Both may be supplied; the first limit
reached stops the test.

The first successful launch fixes the point-cloud and IMU baseline reused by
all later restarts. Each successful restart saves ordinary images, three-view
point-cloud previews, and adaptive IMU plots. Explicit sensor topics are
mandatory from the first launch.

## Result Files

Each run creates:

```text
launch_restart_stream_check/results/YYYYMMDD_HHMMSS_restart_stream_v2.3.1/
├── logs/test_XXXX/<camera>.launch.log      # ROS launch log for each restart
├── logs/test_XXXX/sdk/Log/<camera>/        # SDK debug log for each restart
├── images/<camera>/<stream>/               # Image/IMU PNG and point-cloud PLY evidence
├── summary.md                              # Final result, failed attempts and reasons, monitored streams
├── terminal.log                            # Terminal output
├── events.jsonl                            # Structured lifecycle and progress events
└── result.json                             # Structured per-restart results and log paths
```

Each image-topic variant has its own directory. For example,
`depth/image_raw` and `depth/image_unaligned` are stored under `depth/` and
`depth_unaligned/`; compressed transports use directories such as
`color_compressed/` and `depth_compressed_depth/`.

### Automatic discovery and receive counts

Automatic image, point-cloud and IMU discovery excludes hidden ROS names: any
slash-separated path token starting with `_`, including `_buf_cpu`. Explicit
topic selections remain available and may select hidden topics when the runner
supports that stream. The stream-toggle runner still requires a matching toggle
service. Normal topic names containing underscores remain eligible.

Sensor results distinguish messages received, warm-up messages skipped, parsed
samples and saved files. Point-cloud results include `message_count`,
`skipped_count`, `skip_frames`, `parsed_count` and `saved_count`. Receiving 13
messages with skip30 means reception occurred but parsing/saving has not begun;
it does not prove that the publisher sent no point clouds. The restart runner's
30-message warm-up remains unchanged. Filtering hidden topics reduces extra
subscriptions; publisher DDS capacity still requires a separate driver fix.
