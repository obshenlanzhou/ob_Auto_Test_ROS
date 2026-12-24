# 开关流压测

English: [README.md](README.md)

## 工具介绍

启动指定 ROS launch，循环执行关流、开流、出流验证和存图。

| 功能 | 支持情况 |
| --- | --- |
| ROS 版本 | ROS 1、ROS 2 |
| 相机数量 | 单相机、预配置的多相机 launch |
| 开关方式 | 逐路开关；ROS 2 还支持整体开关 |
| 目标流 | 自动发现，或通过 `--image-topic` 指定 |
| 流配置切换 | A/B 两组分辨率、帧率和出流格式交替切换 |
| 开关时间 | 关流和开流+预览时间可独立配置，默认均为 4 秒 |
| 存图 | raw 彩色/IR 保存无损 PNG，raw 深度仅保存彩色渲染 PNG；`CompressedImage.data` 原样保存为 JPG |

逐路模式的典型流程：

```text
关闭一路流 → 确认该流无图像且其他流稳定
重新开启 → 收到新帧立即保存该路图像 → 确认所有流持续稳定
切换到下一路 → 完成所有目标流后进入下一循环
```

整体模式会关闭全部目标流，确认停流后整体恢复；

ROS 2 默认使用 `all` 整体模式，ROS 1 默认使用且仅支持 `individual` 逐路模式。

## 使用方法

### 单相机

```bash
cd standalone_test_scripts

python3 ./stream_toggle_stress_test/stream_toggle_stress_test.py \
  --ros-version 2 \
  --ros-setup /opt/ros/humble/setup.bash \
  --driver-setup /path/to/camera_ws/install/setup.bash \
  --launch-file gemini_330_series.launch.py \
  --camera name=camera,usb-port=2-1 \
  --run-count 10
```

`--camera` 最多传入一次。未传入时，launch 使用自身默认相机参数。

### 多相机

多相机使用已配置好相机参数的 launch，不传 `--camera`：

```bash
python3 ./stream_toggle_stress_test/stream_toggle_stress_test.py \
  --ros-version 2 \
  --driver-setup /path/to/camera_ws/install/setup.bash \
  --launch-file /path/to/multi_camera.launch.py \
  --image-topic /camera_01/color/image_raw \
  --image-topic /camera_01/depth/image_raw \
  --image-topic /camera_02/color/image_raw \
  --image-topic /camera_02/depth/image_raw \
  --duration 1h
```

不传 `--image-topic` 时，工具自动选择存在对应 `toggle_<stream>` 服务的原始图像流。

### 可选功能

向 ROS launch 追加参数时可重复传入 `--launch-arg`，支持 `KEY=VALUE` 和
`KEY:=VALUE` 两种写法：

```bash
--launch-arg enable_point_cloud=false \
--launch-arg enable_colored_point_cloud=false
```

如果参数名称与脚本默认参数或 `--camera` 生成的参数相同，`--launch-arg` 的值优先。

ROS 2 整体开关：

```bash
--toggle-mode all
```

切换两组分辨率、帧率和出流格式：

```bash
--switch-stream-profile 1 \
--stream-profile-a /camera/color/image_raw=1280x720@30:MJPG \
--stream-profile-a /camera/depth/image_raw=640x480@30:Y16 \
--stream-profile-b /camera/color/image_raw=640x480@15:RGB888 \
--stream-profile-b /camera/depth/image_raw=320x240@15:Y16
```

A、B 两组必须配置相同的话题，且配置内容必须不同。

ROS 2 在基线、切换成功后和重新开流后分别校验配置。支持同步回读的公版驱动使用 ROS 参数，
提供 `get_runtime_config` 的驱动使用该服务。工具校验宽高、配置帧率及明确指定的格式，
并单独检查图像出流。D2C 对齐图的尺寸可以与深度流配置不同。软件 D2C 下，如果驱动发布
`depth/image_unaligned`，工具还会监控它与深度图一起停止和恢复。

旧驱动未开启 D2C 时可按图像尺寸校验。深度流开启 D2C，或仅切换帧率、格式时，
若无法可靠回读，工具会在预检中报告 `PROFILE_READBACK`。

同时保存 raw PNG 和压缩图原始数据：

```bash
--image-topic /camera/color/image_raw \
--save-image-topic /camera/color/image_raw \
--save-image-topic /camera/color/image_raw/compressed
```

压缩话题必须是目标 `image_raw` 追加 `/compressed`。工具不解码或检查压缩数据，直接将
`CompressedImage.data` 保存为 `.jpg`。

### 可配置参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--ros-version` | `$ROS_VERSION` 或 `2` | ROS 版本，可选 `1` 或 `2` |
| `--ros-setup` | `$ORBBEC_ROS_SETUP` 或空 | ROS 环境 setup 脚本路径 |
| `--driver-setup` | `$ORBBEC_DRIVER_SETUP` 或空 | 驱动环境 setup 脚本路径 |
| `--launch-file` | 必填 | launch 文件名或路径 |
| `--launch-arg` | 空 | 额外 launch 参数，格式为 `KEY=VALUE` 或 `KEY:=VALUE`；可重复传入，同名参数覆盖默认值 |
| `--camera` | 空 | 单相机 launch 参数，最多一个 |
| `--image-topic` | 自动发现 | 需要测试的原始图像流，可重复传入 |
| `--save-image-topic` | 目标 raw 话题 | 存图来源，可重复传入 |
| `--point-cloud-topic` | 循环前自动发现 | 每次开流后必检的 `PointCloud2` topic，可重复传入并支持 `{camera}` |
| `--imu-first` | 关闭 | ROS 2 专用，先关 IMU 再关图像，先开 IMU 再开图像 |
| `--imu-topic` | 循环前自动发现 | 每次开流后必检的 `Imu` topic，可重复传入并支持 `{camera}` |
| `--toggle-mode` | ROS 2：`all`；ROS 1：`individual` | `individual` 逐路；`all` 整体开关 |
| `--switch-stream-profile` | `0` | 设为 `1` 时在 A/B 流配置间切换 |
| `--stream-off-seconds` | `4` | 关流保持和验证时间，单位秒 |
| `--stream-on-preview-seconds` | `4` | 开流后的预览和验证时间，单位秒 |
| `--save-image-count` | `1` | 每个 topic 的产物数；恢复出流后立即开始图像采集，不等待稳定验证完成；`0` 仅检测 |
| `--skip-image-frames` | `0` | 每次恢复出流后对每个图像、点云和 IMU topic 分别跳过前 N 条消息，再开始采集 |
| `--run-count` | 空 | 最大完整循环数 |
| `--continue-on-failure` | 关闭 | 失败后不执行清理恢复并继续后续循环；最终结果仍为失败 |
| `--duration` | 空 | 最长运行时间，支持 `15m`、`2h` |

`--run-count` 和 `--duration` 至少传入一个，也可以同时传入；同时传入时，任一条件先达到即结束。

在 Web 界面勾选“IMU 优先开关流”或传入 `--imu-first`。每台参与相机都需要提供
`/<相机命名空间>/set_imu_enable`（`std_srvs/srv/SetBool`）和 IMU 话题，缺少任一项时预检失败。
若启动参数未启用加速度计或陀螺仪，本次测试自动传入 `enable_sync_output_accel_gyro:=true`。
整体模式控制所有目标相机的 IMU，逐路模式只控制当前图像所属相机的 IMU。

同时启用 A/B 切换时，先暂停参与切换的 IMU，调用 `set_stream_profile`，恢复 IMU 并校验新配置。
校验通过后，同一轮继续执行常规开关流，按关流时间等待，恢复后再次校验配置。

点云和 IMU 在循环开始前发现并固定为基线，每次重新开流后都必须恢复。
关流阶段不统一断言它们是否静默：点云通常依赖深度流，IMU 可能独立运行。
点云生成 XY/XZ/YZ 三视图，IMU 根据 accel、gyro 或同步话题生成曲线。

## 运行日志与故障定位

启动时显示开关模式、存图和跳帧数量、结果目录、完整 launch 命令及实际图像话题。
ROS 2 会显示中间件，整体开关模式还会显示服务名。启用规格切换时，每个配置话题显示一行 A/B 目标值，例如
`[INFO] Profile=/camera/color/image_raw A=1280x720@15 B=1280x720@30`。
基线通过后显示点云和 IMU 话题数量。

UI 实时日志只显示时分秒。完整日期、UI 启动命令、运行 ID 和退出码保存在结果目录的
`ui_stdout.log`。结束时的 `Total` 是实际尝试的轮次，`Recovered` 是重建订阅后恢复成功的次数。

脚本在调用服务前打印 `[INFO]`。如果测试卡住，可以从最后一条动作日志确认执行位置。
终端只显示当前轮次，UI 进度仍保留总轮次。以下为整体开关流示例。

```text
[INFO] Cycle=156 Disable all streams
[INFO] Cycle=156 Enable all streams
[PASS] Cycle=156 Duration=8.32s
```

若图像验证窗口内没有有效帧，开流或规格切换验证会重建订阅并重试一次。恢复后打印
`[RECOVERED]`。以下为重试仍然失败的模拟输出。

```text
[WARN] Cycle=156 Camera=camera_01 Stream=depth No frames received. Resubscribing.
[FAIL] Cycle=156 Camera=camera_01 Stream=depth Stage=STREAM_ON_VERIFY Resubscribe=FAIL
[DATA] DriverFPS=30.01 PublishFPS=0.00 ReceiveFPS=0.00 LastFrame=24.2s
[CAUSE] ROS_DRIVER | Driver received frames but no publishing activity was detected.
```

`Stage` 标明检测到异常的位置，如 `STREAM_OFF_SERVICE` 表示关流服务调用失败，
`STREAM_ON_VERIFY` 表示开流后的数据验证失败。逐路测试中，若故障话题与开关对象不同，
`Toggled` 单独指出所操作的话题。服务异常和规格不符等能直接解释的错误省略帧率行。

| 指标 | 数据来源 |
|---|---|
| `DriverFPS` | 从 `logs/camera.launch.log` 匹配同一相机、同一物理流的 DEBUG 或 INFO 帧率。深度流计数点在驱动深度滤波之后。 |
| `PublishFPS` | ROS 2 的 `/<相机命名空间>/device_status` 中，与完整话题名匹配的 `publish_rate_hz`。计数发生在交给发布器之前。 |
| `ReceiveFPS` | 压测脚本现有图像订阅实际收到的有效帧数除以观察时长。 |

统计范围为本次验证最后至多 5 秒。重试会重置窗口，驱动与状态采样跳过跨越切换边界的首个区间。
`0.00` 表示测得零帧率，`N/A` 表示数据不可用或已过期。只有基线有有效 FPS、当前验证覆盖完整
5 秒且这 5 秒没有对应日志时，才会标记 `NO_OUTPUT`。每次最多读取 8 MiB 日志，截断时不推断停帧。
多相机 launch 可能覆盖默认的 `debug`，请确认基线期间能看到每台相机的 FPS。

`[CAUSE]` 是排查线索。设备在线且存在订阅者时，可结合以下提示定位断流。

- `DEVICE_OR_SDK` 提示驱动帧率输出停止，优先检查设备、SDK 和驱动输入回调。
- `ROS_DRIVER` 提示驱动仍在处理帧，目标话题发布前计数为零。检查滤波、D2C 和发布条件。
- `TRANSPORT_OR_RECEIVER` 提示发布前有帧，压测端未收到。检查发布器、DDS、QoS 和接收端负载。
- `UNKNOWN` 表示证据不足。ROS 1 或旧驱动缺少状态数据时，原有校验和通过标准不变。

同轮多路异常只计一个失败轮次。报告按阶段和原因分别统计，每轮在同一分类内只计一次。
`result.json` 的 `failure_details` 中保留故障码、阶段、疑似模块和可用的采样数据。

## 结果文件

每次运行会创建结果目录：

```text
stream_toggle_stress_test/results/YYYYMMDD_HHMMSS_stream_toggle_v2.3.1/
├── logs/camera.launch.log     # ROS launch 日志
├── logs/sdk/                  # SDK 日志
├── images/                    # raw 彩色/IR、彩色深度、点云和 IMU 证据
├── summary.md                 # 测试摘要
├── terminal.log               # 英文终端日志
├── events.jsonl               # 结构化运行事件
└── result.json                # 每轮、每路流及存图结果
```

raw 与压缩图像 topic 使用不同的产物目录，例如 `depth/` 和 `depth_compressed/`。

`summary.md` 会分别统计执行、通过、失败轮次和订阅恢复成功、失败次数，并列出失败轮次；
`result.json` 保留对应轮次的完整验证快照和订阅恢复结果。

### 自动发现与接收统计

图像、点云和 IMU 的自动发现排除 ROS 隐藏名称：任一由 `/` 分隔的路径段以 `_`
开头均视为隐藏，包括 `_buf_cpu`。显式话题选择仍可订阅工具支持的隐藏话题；
开关流工具仍要求存在匹配的开关服务。名称中间包含下划线的正常话题不受影响。

传感器结果区分已接收消息、启动跳过消息、解析成功数量及保存文件数量。点云结果包含
`message_count`、`skipped_count`、`skip_frames`、`parsed_count`、`saved_count`。
例如 skip30 时收到 13 帧，表示已接收但尚未进入解析保存阶段，不能据此判断发布端没有
发布点云。反复 launch 工具的跳过 30 帧条件保持不变。隐藏话题过滤用于减少额外订阅，
发布端 DDS 容量仍需由驱动单独修复。
