# Platform and language guidance / 平台与多语言导航

Use this page for English or other non-Chinese requests and for choosing Ubuntu, macOS, or Windows instructions. The same Skill, task contracts, APIs, and pinned sources apply across user languages. Reply in the user's language; preserve exact identifiers, numeric values, units, and model/version conditions.

## Select the execution environment

Record the native OS/version, CPU and process architecture, active shell, Python executable, integration route, and camera interface. Distinguish the host, WSL2 guest, container, and remote machine. Local file access and camera access belong to the machine running the tools. Read [platform installation](tasks/platform-installation.md) and [version compatibility](product-compatibility.md) for the selected combination.

| Environment | Use the matching route | Conditions to retain |
| --- | --- | --- |
| Ubuntu | Linux SDK/Python instructions; ROS 2 instructions for the selected distribution | The pinned SDK README lists x64 tests on Ubuntu 20.04/22.04/24.04. Confirm actual dependencies, permissions, packages, model, and architecture. |
| macOS | macOS SDK/Python artifacts and the selected compiler/runtime | Pinned SDK/Python references describe M2 and macOS 13.2. Confirm the target architecture and package. The pinned ROS wrapper instructions do not establish a native macOS installation path. |
| Windows native | Windows SDK/Python artifacts; PowerShell commands | SDK and Python platform/architecture declarations differ. Match the executable, DLLs, Python ABI, toolchain, and runtime. Linux shell/apt instructions do not apply to native Windows. |
| Windows with WSL2 | A separate Linux installation inside the selected guest | Match Linux packages and USB forwarding or guest network access. A working native Windows installation does not establish guest operation or performance. |
| Jetson/GMSL | The exact board, BSP/L4T, kernel, driver and port combination | Match the [GMSL support route](tasks/gmsl.md). General Ubuntu or ARM64 support does not establish a supported GMSL installation. |

These are pinned documentation conditions, not new OS/device acceptance results. See the original [SDK platform list](../upstream/OrbbecSDK_v2/README.md) and [Python installation reference](../upstream/pyorbbecsdk/docs/_sources/source/2_installation/install_the_package.md.txt). Client installation and camera software support are separate: choose a client actually available on the target OS, then use its documented Skill location and terminal/MCP configuration. Existing Linux client checks do not establish Windows or macOS checks.

## Use local files and retrieval

Keep the complete installed directory, including `references/`. Retrieval requires Python 3.10+ with `sqlite3`; the camera application's Python requirements are separate. The text CLI needs no camera SDK or model. Optional MCP dependencies and Poppler page rendering must match the target OS. For offline assets, writable indexes, and stdio configuration, see [offline use](offline-use.md).

For an installed package, replace the example paths with actual absolute paths. Bash/zsh on Ubuntu or macOS:

```bash
OB_DOCS_PYTHON="/path/to/python3"
OB_SKILL_DIR="/path/to/orbbec-camera-use"
"$OB_DOCS_PYTHON" "$OB_SKILL_DIR/references/retrieval/run.py" lookup-api --name get_intrinsic --group python_member
```

Windows PowerShell:

```powershell
$ObDocsPython = 'C:/path/to/python.exe'
$ObSkillDir = 'C:/path/to/orbbec-camera-use'
& $ObDocsPython "$ObSkillDir/references/retrieval/run.py" lookup-api --name get_intrinsic --group python_member
```

Paths containing spaces stay quoted. MCP `command` is the actual Python executable and each `args` element is one argument; use `Scripts/python.exe` for a Windows virtual environment and `bin/python` for a POSIX virtual environment. Keep existing client settings. MCP launch order is `run.py --mcp [--index <writable-directory>]`; CLI order is `run.py [--index <writable-directory>] <subcommand>`. Omitting `--index` uses the current user's cache (`XDG_CACHE_HOME`/`~/.cache` on Linux, `~/Library/Caches` on macOS, `LOCALAPPDATA` on Windows), separate per documentation root, so a read-only installation needs no extra flag. Full-text search prepares a missing or stale index automatically when source checks pass, then reuses it; exact API/task/manual lookups read local manifests directly. Do not ask the user to run an initialization command first.

### Windows path length

The current package retains upstream sample assets with relative paths longer than the historical Windows 260-character limit; a shorter installation root alone does not resolve every path. Before extracting, confirm long-path support for the exact Windows environment, Python runtime, archive extractor, and Agent file tools. Python documents the Windows long-path policy requirement; other applications also need compatible behavior. See [Python on Windows](https://docs.python.org/3.14/using/windows.html#removing-the-max-path-limitation) and [Microsoft's path-length requirements](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation) (checked 2026-11-12).

Record an unmet path requirement as a deployment gap rather than silently omitting assets. Changes to system policy follow the customer's existing authorization. The package's static filename checks do not establish that a particular Windows client or extractor can read all files; verify that combination after construction.

## Find tasks across languages

The local search engine is lexical: it matches ASCII technical words/identifiers and Chinese character groups. It has no automatic translation, semantic equivalence, or general multilingual tokenizer. Model language understanding alone does not make an English query match a Chinese-only explanation.

Translate the task into concise English technical terms, retaining the original model, version, API names, units, and constraints. Use the routes below to read the relevant guide directly. For search, use a few technical terms; the Chinese aliases give an additional explicit query when needed. Run each query separately and keep the same source/model/version filters. Do not combine both languages under `match=all`, silently relax a version filter, or treat one language's empty result as proof that a capability is unavailable. Read the complete matching context and original source before answering.

For other user languages, normalize technical query terms to English or a listed Chinese alias and return the answer in the user's language. If the selected model cannot reliably interpret a source passage or diagram, preserve the specific uncertainty; source language does not change the technical acceptance criteria.

| English task terms | Chinese search aliases | Read on demand |
| --- | --- | --- |
| installation, dependencies, Python wheel, runtime library | 安装 依赖 环境 | [Platform installation](tasks/platform-installation.md), [Python build](tasks/python-build.md) |
| discover device, serial number, Ethernet IP address | 设备 发现 序列号 网口 | [Capture](tasks/capture.md), [Network camera](tasks/network-camera.md) |
| stream profile, resolution, frame rate, callbacks | 分辨率 帧率 流配置 回调 | [Stream configuration](tasks/stream-configuration.md) |
| RGB depth infrared frames, stride, depth scale, invalid pixels | 深度 单位 步长 无效值 | [Capture](tasks/capture.md), [Frame lifetime](tasks/frame-lifetime.md) |
| IMU accelerometer gyroscope samples, timestamps | 加速度 角速度 采样 | [IMU](tasks/imu.md) |
| exposure gain laser projector preset ROI | 曝光 增益 激光 预设 | [Parameters](tasks/parameters.md), [Advanced configuration](tasks/advanced-configuration.md) |
| intrinsics extrinsics distortion projection calibration | 内参 外参 畸变 标定 | [Calibration](tasks/calibration.md) |
| optical center, coordinate axes, optical origin, mounting datum | 光心 坐标 原点 安装基准 | [Optical coordinates](tasks/optical-coordinate-reference.md), [Hardware](hardware-reference.md) |
| depth to color alignment D2C, colored point cloud PLY, filters | 对齐 点云 滤波 | [Data processing](tasks/data-processing.md) |
| recording playback SDK bag ROS bag | 录制 回放 录包 | [Record and replay](tasks/record-replay.md) |
| standalone C++ CMake or Python customer project | 树外 工程 集成 | [C++](workflows/cpp.md), [Python](workflows/python.md) |
| ROS 2 topics services TF CameraInfo QoS | 话题 服务 坐标 时间 | [ROS 2 consumer](tasks/ros2-consumer.md), [ROS tools](tasks/ros-tools.md) |
| hotplug disconnect reconnect clean shutdown, Windows WMF first image | 热插拔 重连 释放 首帧 | [Hotplug recovery](tasks/hotplug-recovery.md), [Windows WMF startup](tasks/windows-wmf-startup.md) |
| GMSL board BSP driver installation readback rollback | 载板 驱动 部署 恢复 | [GMSL deployment](tasks/gmsl-deployment.md) |
| throughput dropped frames trigger PTP synchronization | 吞吐 丢帧 触发 同步 | [Multiple cameras](tasks/multi-camera.md), [Measurement procedure](tasks/synchronization-measurement.md), [Stream evidence](tasks/stream-evidence.md) |
| multi-camera extrinsic calibration spatial alignment | 外参 空间 对齐 | [Spatial alignment](tasks/spatial-alignment.md) |
| LeRobot Camera RGB-D backend reconfiguration | 相机 后端 重配置 | [LeRobot](tasks/lerobot.md) |
| firmware upgrade recovery version user calibration storage | 固件 升级 恢复 标定 | [Maintenance](tasks/maintenance.md), [Release notes](tasks/firmware-release-notes.md) |

Guides may contain Chinese text and link to English or Chinese originals. Maintain a single technical fact and source trail; translate the explanation without changing scope or filling source gaps. This navigation improves discovery but does not establish that an Agent/model has passed multilingual customer tasks.
