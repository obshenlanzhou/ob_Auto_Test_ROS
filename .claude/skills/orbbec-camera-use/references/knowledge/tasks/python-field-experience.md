# Python 相机现场排查 / Python camera field troubleshooting

适用条件是已经知道相机型号、连接方式和目标输出。先记录型号、PID、序列号、固件、平台、进程架构、Python ABI、wrapper 版本和实际加载位置。以下区分发布说明、固定源码行为和工单中的报告。涉及设备的验收在目标环境执行。 / Record the exact camera, transport, firmware, process architecture, Python ABI, wrapper and loaded module path. Treat release notes, source behavior and customer reports as separate evidence.

<a id="sdk-line-device"></a>

## SDK 代际与设备身份 / SDK line and device identity

- Orbbec SDK v2 的 Python 绑定由 `orbbec/pyorbbecsdk` 的 `v2-main` 分支维护。该分支的 PyPI 发行名是 `pyorbbecsdk2`，Python 模块仍用 `import pyorbbecsdk`。旧 SDK v1 走 `main`。 / The Python wrapper for Orbbec SDK v2 is the `v2-main` branch of `orbbec/pyorbbecsdk`. Its PyPI distribution is `pyorbbecsdk2` and its import name is `pyorbbecsdk`. [SDK v2 #33](https://github.com/orbbec/OrbbecSDK_v2/issues/33) · [Python README](../../upstream/pyorbbecsdk/README.md) · [pyproject.toml](../../upstream/pyorbbecsdk/pyproject.toml)

- Astra Pro（例如 #84 中的 PID 0403）、Astra Pro Plus、Astra Mini Pro 和 Gemini Pro 是不同设备。用设备铭牌、VID/PID、固件协议和目标 SDK 支持表交叉核对。对于 OS 可见而 Context 看不到的情况，先确认产品/协议兼容，再检查 USB 权限和访问路径。历史 Gemini Pro、Gemini 2 XL USB 工单曾指向 `main`，须用该精确型号对应的版本和示例，避免用 v2 网络示例测试 USB 设备。 / Match the physical model, PID and firmware protocol against the SDK matrix. An OS-level device match is the starting point for checking compatibility, access and streaming. [官方 README](../../upstream/pyorbbecsdk/README.md) · [#84](https://github.com/orbbec/pyorbbecsdk/issues/84) · [#133](https://github.com/orbbec/pyorbbecsdk/issues/133) · [#134](https://github.com/orbbec/pyorbbecsdk/issues/134) · [#137](https://github.com/orbbec/pyorbbecsdk/issues/137)
- 源码和 wheel 分别核对 SDK 代际。v1.3.0 的 macOS 与 v1.3.2 的 Gemini 330 变更属于旧版 SDK 1.9.3 和 1.10.5 的发布线。现行 v2 版本另查平台、机型和固件，尤其是在 Apple Silicon 验证 Femto Bolt 深度引擎时。 / Check the SDK line in both source and wheel. For Femto Bolt on Apple Silicon, require actual depth frames from the matched runtime. [v1.3.0](https://github.com/orbbec/pyorbbecsdk/releases/tag/v1.3.0) · [v1.3.2](https://github.com/orbbec/pyorbbecsdk/releases/tag/v1.3.2) · [#17](https://github.com/orbbec/pyorbbecsdk/issues/17) · [平台安装](platform-installation.md)

<a id="wheel-dependencies"></a>

## 官方 Python wheel 安装与应用依赖 / Official Python wheels, pip installation and application dependencies

应用部署时，对照目标 Python、操作系统及 CPU 的 wheel 标签，在同一解释器下执行 `python -m pip install pyorbbecsdk2`，再检查 `import pyorbbecsdk`。早期工单只提出官方 wheel 的需求；当前 v2 的预编译包由 PyPI 和 GitHub Release 分发。For application deployment, install the official SDK v2 wheel from PyPI or the matching release asset for the target interpreter and platform. [早期 wheel 请求](https://github.com/orbbec/pyorbbecsdk/issues/24) · [v2 安装说明](../../upstream/pyorbbecsdk/README.md#getting-started)

1. 同一解释器运行 `python -VV`、`python -m pip show pyorbbecsdk2 pyorbbecsdk numpy av` 和 `python -m pip debug --verbose`。用纯净环境安装选定 wheel，打印 `pyorbbecsdk.__file__`，再跑 `python -m pip check`。发行名 `pyorbbecsdk2`，导入名 `pyorbbecsdk`。对 Windows 解包核对 `.pyd`、PE 架构及依赖，对 Linux 核对 ELF 和 glibc。#194 报告标签为 Windows 的旧 wheel 实际含 Darwin 库。 / Use a single interpreter for package metadata, compatible tags, import and dependency checks. Inspect the archive's native files when the advertised tag and import result disagree. [#170](https://github.com/orbbec/pyorbbecsdk/issues/170) · [#194](https://github.com/orbbec/pyorbbecsdk/issues/194)
2. v2.1.3 发布页列出 cp314 的 Linux x86_64/aarch64（manylinux_2_27）、Windows x64 和 macOS arm64 wheel。macOS cp314 资产使用 `macosx_26_0_arm64`，核对目标 OS 与 pip tag。#217 报告新版安装成功，#219 是关闭未合并的矩阵提案，仍以 release asset 与实际安装为准。若解析落到 `av` 或 `evdev` 源构建，保留第一个失败依赖并检查该解释器的二进制 wheel 与开发头文件。 / Check the asset filename and host tag before retrying builds. Locate the first dependency that falls back to source. [v2.1.3](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.1.3) · [#217](https://github.com/orbbec/pyorbbecsdk/issues/217) · [#208](https://github.com/orbbec/pyorbbecsdk/issues/208) · [#219 diff](https://github.com/orbbec/pyorbbecsdk/pull/219/files)
3. 含 LeRobot 或其他视频组件时一次解析整个客户环境。按已选 wheel 的 METADATA 核对 Python marker 与交集。固定 2.1.3 的 `av==12.3.0` 适用于 3.13 以下，3.13 是 `av==13.0.0`，3.14 另有条件。开放的 #220 修改依赖文件和锁文件。以已发行 wheel 的实际约束为准。以 Python 3.12 为例，如果客户应用要求 `av>=15,<16`，它与固定 2.1.3 的 `av==12.3.0` 没有交集。成功 import 后还要以交付应用跑采集和编码路径。 / Resolve both SDK and application in one environment. Preserve the resolver conflict if the ranges have no intersection and exercise the downstream encode/decode path after resolution. [pyproject.toml](../../upstream/pyorbbecsdk/pyproject.toml) · [#220 diff](https://github.com/orbbec/pyorbbecsdk/pull/220/files)

### PyAV 解码错误分支 / Handle PyAV decoder errors

Linux x64、CPython 3.12 的实测中，`pyorbbecsdk2==2.1.3` 与 `av>=15,<16` 一起解析返回 `ResolutionImpossible`。独立测试用 PyAV 12.3.0、15.1.0 分别运行固定 `08_net_device.py` 的解码函数，使用程序生成的 MJPEG 测试图和彩色坏包。两版均能解码正常图。15.1.0 处理坏包时因旧 `except av.AVError` 把原始解码错误变成 `AttributeError`。在隔离测试中把解码异常改为 `av.error.FFmpegError` 后，两版均返回 `None` 并保留原始错误。创建 decoder 时另外处理未知 codec 触发的 `ValueError`，执行原有的 pipeline 清理路径。依赖提案与例程更改需要共同验证。

A dry-run joint install reproduced the wheel metadata conflict. For a local sample repair, catch `av.error.FFmpegError` around decode and catch `(ValueError, av.error.FFmpegError)` around decoder creation. Both tested PyAV versions decoded a generated JPEG and handled malformed packets with the repair. Live network capture, H.264/H.265, and an officially released dependency change still need their own evidence. [08_net_device.py](../../upstream/pyorbbecsdk/examples/beginner/08_net_device.py) · [#220 diff](https://github.com/orbbec/pyorbbecsdk/pull/220/files)

<a id="native-build-runtime"></a>

## 源码构建与原生依赖 / Native build and runtime dependencies

- 编译前固定解释器及架构，清理独立构建目录的旧 CMake cache，检查 CMake 实际选中的 Executable、Development/Module、pybind11 和 SDK 位置。编译/链接失败时记录首条错误及导入库路径。若报 `-lOrbbecSDK` 或 linker script 错误，对原始归档中 `libOrbbecSDK.so` 链接解析后运行 `file`，核对目标 ELF 和架构，尤其是经 Windows 解压或复制过的 Linux SDK。2.0.9 arm64 的补库提案与维护者给出的实际修订是独立证据。 / Match build discovery, SDK import library and runtime library. Inspect symlink targets and native architecture before rebuilding. [构建指南](python-build.md) · [#64](https://github.com/orbbec/pyorbbecsdk/issues/64) · [#101](https://github.com/orbbec/pyorbbecsdk/issues/101) · [#116](https://github.com/orbbec/pyorbbecsdk/issues/116) · [#121 diff](https://github.com/orbbec/pyorbbecsdk/pull/121/files)
- `ModuleNotFoundError` 先检查发行物和搜索路径。找到模块后若出现 DLL load failed，再核对解释器 ABI、原生依赖树和需要的 SDK 配置/扩展目录。把 cp38/cp39 后缀手动改成 cp310 仅改变定位文件的行为。 / Diagnose import discovery first, then ABI and runtime dependency resolution. [#14](https://github.com/orbbec/pyorbbecsdk/issues/14) · [#42](https://github.com/orbbec/pyorbbecsdk/issues/42) · [#57](https://github.com/orbbec/pyorbbecsdk/issues/57) · [#61](https://github.com/orbbec/pyorbbecsdk/issues/61)
- Femto Bolt 在宿主机出深度，在 Docker 或 PyInstaller 产物只出彩色时，先固定同一 profile、固件和匹配 SDK，检查实际加载的深度引擎及其依赖、设备权限、扩展路径。Windows 旧版工单提到 `depthengine_2_0.dll`，以所用 SDK 归档的版本/架构为准。验收从干净环境采集大于零的有效深度并留帧。#44 安装 NVIDIA toolkit 后仍未恢复。 / Compare the working host and bundle with identical profiles and measure real depth after restoring the matching extension tree. [#38](https://github.com/orbbec/pyorbbecsdk/issues/38) · [#44](https://github.com/orbbec/pyorbbecsdk/issues/44) · [#125](https://github.com/orbbec/pyorbbecsdk/issues/125)

#179 工单使用了 `from pyorbbecsdk2 import Pipeline`。检查 PyPI 的 2.0.15 CPython 3.9 Windows x64 原始 wheel，`top_level.txt` 只有 `pyorbbecsdk`，原生扩展是 x64 PE 的 `pyorbbecsdk.cp39-win_amd64.pyd`。改为 `from pyorbbecsdk import Pipeline`。若正确语句在目标 Windows 环境仍异常退出，用该解释器带 `-X faulthandler` 和非缓冲输出运行，并收集退出码、Windows 事件或 dump、实际加载 DLL。当前检查证明发行物中的导入名，并在 Linux 2.1.3 实测正确导入，Windows 进程退出的原因仍未知。 / The original Windows wheel confirms the proper module name. Capture a Windows runtime failure separately if the corrected import still aborts. [#179](https://github.com/orbbec/pyorbbecsdk/issues/179) · [PyPI 2.0.15 发行记录](https://pypi.org/project/pyorbbecsdk2/2.0.15/#files)

<a id="binding-types-properties"></a>

## 绑定、类型与参数能力 / Binding, types and property capabilities

- 示例或 IDE 看见的方法在运行时报 AttributeError 时，先核对示例 tag、导入路径、对象类型和真实 `hasattr`。检查已安装 wheel 文件清单中的 `.pyi`，以原生绑定检验枚举、`FrameSet` 成员、坐标变换函数和 property-range 类型。固定源码含 `OBBoolPropertyRange`。#192 改动的是 stub。 / Test the installed native API and inspect stubs separately. [types.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp) · [#32](https://github.com/orbbec/pyorbbecsdk/issues/32) · [#185](https://github.com/orbbec/pyorbbecsdk/issues/185) · [#191](https://github.com/orbbec/pyorbbecsdk/issues/191) · [#192 diff](https://github.com/orbbec/pyorbbecsdk/pull/192/files)
- 设置 HDR、软触发、降噪、镜像、曝光或工作模式之前，按设备、固件和当前模式查询支持及读写权限，保存原值，设置后读回并核对帧。对 Gemini E/215 的历史 HDR 回复、Gemini 215 的软触发限制按型号使用。预设版本 API 返回空字符串时保留结果。同名预设记录版本后再切换。镜像或旋转变更时验证坐标/内参与实际交付图一致。 / Query capability and permissions before setting a property. Read back the applied state and measure its effect on real frames. [手动控制](manual-controls.md) · [HDR](hdr.md) · [#100](https://github.com/orbbec/pyorbbecsdk/issues/100) · [#110](https://github.com/orbbec/pyorbbecsdk/issues/110) · [#111](https://github.com/orbbec/pyorbbecsdk/issues/111) · [#122](https://github.com/orbbec/pyorbbecsdk/issues/122)

### Gemini 330 最小和最大深度不可写 / Gemini 330 min/max depth property is not writable

- #107 附图对 Gemini 330 的最小/最大深度指向 `ThresholdFilter`，其他设备则按所用 SDK 枚举是否支持并允许写对应属性。若目标是筛除点云中的范围外数据，在实际深度帧上配置阈值并核对 scale、近远边界与有效率。 / For Gemini 330 range clipping, check `ThresholdFilter` and verify the filtered depth's units and boundaries. On other products, query support and write access on the installed SDK before selecting a property. [#107](https://github.com/orbbec/pyorbbecsdk/issues/107)

<a id="capture-device-selection"></a>

## 采集入口与设备选择 / Capture setup and device selection

- 应用传入空 `Config()` 时，先分别枚举彩色、深度或 IR 的实际 profile，显式启用需求流，再加入 MediaPipe、OpenCV remap 或云推理。先用 `config.get_enabled_stream_profile_list().get_count()` 预检。本地 2.1.3 无设备实测空配置计数为 0，调用 `enable_video_stream` 后为 1。拿匹配设备 profile 采几帧并核对帧索引、格式和数据长度，再按 app 的 RGB/BGR 色序转换。#181/#182 的用户确认空配置导致其故障。旧 Astra S 或深度单流设备先确认是否有彩色传感器。 / Enable the required live profiles explicitly and verify payload before adding inference or remapping. Compare the app with a minimal acquisition script using the same profiles. [#181](https://github.com/orbbec/pyorbbecsdk/issues/181) · [#182](https://github.com/orbbec/pyorbbecsdk/issues/182) · [采集指南](capture.md)
- 多设备对每路绑定序列号、独立 pipeline 和可辨识场景。先单机逐流，再同机组合，最后多机组合。保存开始后及稳态的完整帧数和超时，记录协商 USB 速率和 profile。Viewer 对照必须使用相同输入组合。Windows #49 是针对当次机器的驱动成功案例，Linux #162 是 udev 路径案例。 / Establish a single-device baseline, measure actual profiles and payload, and attribute every multi-camera result to its serial number. [#49](https://github.com/orbbec/pyorbbecsdk/issues/49) · [#160](https://github.com/orbbec/pyorbbecsdk/issues/160) · [#162](https://github.com/orbbec/pyorbbecsdk/issues/162)

- DaBai Pro 旧红外示例只显示左 IR 时，向实际安装的 SDK 查询 `OBSensorType.RIGHT_IR_SENSOR` 的 profile 并启用它，再从收到的帧组读取 `get_right_ir_frame()`。同时启用左右 IR 时分别核对两路类型、帧号和尺寸，空值保留为缺帧。 / Enumerate and enable a right-IR profile before reading `get_right_ir_frame()`. Verify left and right payloads by their frame type when both streams are enabled. [#118](https://github.com/orbbec/pyorbbecsdk/issues/118) · [多流示例](../../upstream/pyorbbecsdk/examples/beginner/06_multi_streams.py)
### 树莓派 5 能识别 Gemini 2，但彩色和深度无法同时启动 / Raspberry Pi 5 detects Gemini 2, but Python cannot start color and depth together

- Verify individual profiles before pairing color and depth. Preserve the first UVC start or unpack error. #211 的两份附加日志内容相同，Gemini 2 在 Pi 5 枚举 USB3 后报彩色 `START_FAILED`，而 `uvc_stream_start failed` 与 `Frame unpack failed` 来自不同运行。#27 的三份旧 Astra S 日志另显示彩色及保存图像在 OpenNI 模式匹配时失败，深度已启动，随后出现传输等待超时。先分别出帧，再使用同一组 profile 启用对齐。 [#27](https://github.com/orbbec/pyorbbecsdk/issues/27) · [#211](https://github.com/orbbec/pyorbbecsdk/issues/211)

<a id="frame-buffer-color"></a>

## 帧缓冲区与颜色解码 / Frame buffers and color decoding

- 打印帧格式/尺寸/序号、`get_data_size()`、数组 dtype、shape、strides、nbytes 和多帧有效值。固定源码的 `get_data()` 以 SDK dataSize 分配 uint8 数组并复制，`get_data_pointer()` 返回 capsule。需要比对时在帧仍存活且大小已知时采少量字节给诊断。以 NumPy 版本、原生绑定、源指针样本和已知正常输入定位 ABI 路径。异常的零 stride、uniform bytes 或 C-contiguous 报错优先在独立环境复验。复制在 #145 中未解决零值。PyPI 2.0.15 声明支持 NumPy 2，#171/#172 中维护者把所述修复归到 2.0.18，具体轮子和异常模式仍要复验。 / Log buffer geometry, payload and release metadata. Validate multiple frames under a known compatible wheel. Keep pointer inspection bounded by frame lifetime and size. [frame.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp) · [v2.0.15](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.0.15) · [v2.0.18](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.0.18) · [#145](https://github.com/orbbec/pyorbbecsdk/issues/145) · [#171](https://github.com/orbbec/pyorbbecsdk/issues/171) · [#204](https://github.com/orbbec/pyorbbecsdk/issues/204)
- 从实际格式分支。MJPG 按压缩字节解码，记录解码失败率与原始样本。对 YUYV 等检查行布局和缓冲长度。对已是 BGR 的视频保持 BGR 交给 OpenCV，另用已知色卡排查换通道。固定 `frame_to_bgr_image` 的 BGR 分支执行了 BGR→RGB。用 Python 2.1.3 创建 2×2 合成 BGR/RGB 帧复验，BGR 的 `[12, 51, 220]` 被交换为 `[220, 51, 12]`。对无填充的 BGR 帧先验证数据字节数等于 `h*w*3`，再 reshape 后直接返回；RGB 分支继续调用 `cv2.COLOR_RGB2BGR`。有行填充时按实际 stride 读行。网络 RGB8 可来自 JPEG 解码，不外推到网络 YUYV。 / Validate encoded and decoded payload separately and use a known-color target to confirm channel ordering. [utils.py](../../upstream/pyorbbecsdk/examples/utils.py) · [#73](https://github.com/orbbec/pyorbbecsdk/issues/73) · [#123](https://github.com/orbbec/pyorbbecsdk/issues/123) · [#156](https://github.com/orbbec/pyorbbecsdk/issues/156)

<a id="raw-depth-display"></a>

## 原始深度与显示 / Raw depth and display

- 固定目标、距离、照明、曝光和后处理，保存故障前后连续原始帧。对实际 Y16 载荷保存 raw、scale、尺寸、帧号和设备时间，从原始值计算有效率和 ROI 中位数。先用固定的物理范围显示，#140 的用户用这个方向定位了逐帧归一化引起的闪动。Viewer 与 Python 的着色、过滤参数单独核对。玻璃反射、遮挡或深度洞用受控靶、启停滤镜和多材质对比复验。 / Compare the physical depth time series and valid-pixel fraction with fixed display limits. Save adjacent raw frames around excursions and measure geometry before judging a colormap. [#89](https://github.com/orbbec/pyorbbecsdk/issues/89) · [#140](https://github.com/orbbec/pyorbbecsdk/issues/140) · [#206](https://github.com/orbbec/pyorbbecsdk/issues/206) · [图像格式](image-formats.md)

- 如果接的是 disparity，核对输出格式和设备端/SDK 端是否已转换成 depth，再选择处理函数。保留当前转换属性读回和实际输出单位。 / Confirm where disparity is converted and record the active conversion settings before interpreting depth. [#114](https://github.com/orbbec/pyorbbecsdk/issues/114)

- #89 的压缩包只含 5 帧 640×576 原始数据。按小端 uint16 读取后，非零比例约 80.10%–80.12%，非零中位数 782–783 原始单位。要定位局部跳变，另抓覆盖故障的 ROI、原始深度和 scale。#159 的货车附件是 394,478 点的无组织 PCD，缺像素网格与原始深度，需另存同组深度帧定位洞是在采集还是投影阶段出现。 / The five raw frames in #89 have a stable global nonzero median. The truck PCD in #159 supplies an unorganized cloud. Preserve raw depth, scale and the affected ROI to distinguish capture holes from projection or filtering. [#89](https://github.com/orbbec/pyorbbecsdk/issues/89) · [#159](https://github.com/orbbec/pyorbbecsdk/issues/159)

<a id="calibration-alignment-cloud"></a>

## 标定、对齐与点云 / Calibration, alignment and point cloud

- 取已协商 profile 的内参、畸变模型及系数，核对实际帧尺寸、裁剪和方向。D2C 输出用目标彩色几何做反投影，C2D 输出用目标深度几何。畸变未消除时采用匹配模型。常见 OpenCV 4/5/8 参数 Brown 路径前 4 项为 `k1,k2,p1,p2`，后续按模型用 `k3,k4,k5,k6`。检查 `OBCameraDistortion.model` 在安装绑定是否存在。#214 的维护者报告自 2.1.2 暴露，固定源码可查。#215 涉及切向参数槽位。 / Match the active output profile and lens model before projecting. Preserve transform direction and depth units and check residuals against a known target. [标定指南](calibration.md) · [#19](https://github.com/orbbec/pyorbbecsdk/issues/19) · [#214](https://github.com/orbbec/pyorbbecsdk/issues/214) · [#215](https://github.com/orbbec/pyorbbecsdk/issues/215)
- 硬件对齐先枚举所选 color profile 对应的 D2C 兼容深度 profile，再启动组合。软件对齐以安装版 `AlignFilter` 指定目标。C2D 的输入格式按实际 profile 和安装版处理链核对。处理后检查返回值与类型，再 `as_frame_set()` 并重新取 child frames，记录输入/输出尺寸和有效深度。部分旧设备对齐失败时相同两路可独立工作。 / Enumerate compatible hardware pairs or use the matched software filter. Check the returned type, dimensions and color decoding before consuming output. [#60](https://github.com/orbbec/pyorbbecsdk/issues/60) · [#63](https://github.com/orbbec/pyorbbecsdk/issues/63) · [#70](https://github.com/orbbec/pyorbbecsdk/issues/70) · [#131](https://github.com/orbbec/pyorbbecsdk/issues/131) · [#166](https://github.com/orbbec/pyorbbecsdk/issues/166)
- 固定版 Python 示例 `03_color_and_depth_aligned.py` 在软件路径用 `AlignFilter(align_to_stream=...)` 选配准方向，并在取到完整帧组后调用 `align_filter.process(frames)`。目标 `COLOR_STREAM` 对应 D2C，`DEPTH_STREAM` 对应 C2D。#63 引用的是旧版 `align_filter_viewer.py`；#70 的 Gemini 335L 反馈中两路单开有帧，旧示例使用的默认组合却没有对齐输出，维护者指向 330 系列的专用示例。 / In the pinned Python sample, the software alignment happens at `align_filter.process(frames)`. Verify stream pairing if color and depth work individually but the aligned viewer shows no image. [Python sample](../../upstream/pyorbbecsdk/examples/beginner/03_color_and_depth_aligned.py) · [#63](https://github.com/orbbec/pyorbbecsdk/issues/63) · [#70](https://github.com/orbbec/pyorbbecsdk/issues/70)

- Gemini 330 软件 C2D 报 `Unsupported format for C2D conversion` 时，先枚举实际彩色 profile 的格式、尺寸和帧率。#131 用户复测发现其 1280×720 应选择 `OBFormat.BGR`，查询 `OBFormat.RGB` 返回无匹配 profile。若所需彩色流只有 MJPG，按 Viewer 的做法在 `AlignFilter` 前将彩色帧解为 RGB，保留彩色帧的标定几何和时间信息，再与对应深度帧组成 FrameSet。验证输出格式、尺寸和有效像素。 / For software C2D, enumerate the delivered color modes. The Gemini 330 reporter found BGR at 1280×720 after the RGB query failed. If capture requires MJPG, convert the color frame to RGB before C2D and keep its geometry and timestamp when pairing with depth. Verify the aligned payload. [#131](https://github.com/orbbec/pyorbbecsdk/issues/131) · [格式转换](image-formats.md)
- 生成 RGB-D 点云时给转换器传兼容 FrameSet。深度单独滤波后用已安装版 `Frame.create_frame_set()` 和 `push_frame` 将处理后深度与匹配彩色组成新集合。查具体 filter 输入，避免把通用 Frame 当作像素数组。检查 XYZ/RGB 记录布局、无效点策略、实际长度、尺度和一段已知距离，输出 PLY 后再读回。固定 `05_point_cloud.py` 非 Open3D 路径会输出一帧文件。循环中的注释写 color→depth，`AlignFilter` 代码使用 `COLOR_STREAM`，以实际选择的目标及输出几何为准。 / Preserve matched color when assembling a filtered RGB-D frameset. Verify cloud layout, invalid points, scale and output even on headless systems. [05_point_cloud.py](../../upstream/pyorbbecsdk/examples/beginner/05_point_cloud.py) · [frame.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp) · [#149](https://github.com/orbbec/pyorbbecsdk/issues/149) · [#178](https://github.com/orbbec/pyorbbecsdk/issues/178)

<a id="timing-sync-queue"></a>

## 时间、同步与队列 / Timestamp, synchronization and queue behavior

- 记录设备、系统、全局时间的值与单位。零设备时间作为观测写入日志，应用需要 host 时钟时用独立标记。逐路查 FPS、序号跳变、每组完整率和时间差。SDK 帧组配对、`FULL_FRAME_REQUIRE` 和硬件曝光同步分别验证。跨相机需明确同步盒、引脚/拓扑、模型、深度/彩色时钟与曝光参考点，用同场景事件验证。#212 报告 435Le 彩色和深度由独立时钟产生，#216 对 Femto Bolt 指向支持的 Hub。/ Measure stream membership, timestamps and physical trigger behavior independently. [时间诊断](diagnostics-and-time.md) · [同步测量](synchronization-measurement.md) · [#212](https://github.com/orbbec/pyorbbecsdk/issues/212) · [#216](https://github.com/orbbec/pyorbbecsdk/issues/216)
- 支持对时的相机可在 Python 用 `Context.enable_multi_device_sync(repeat_interval)` 对齐设备时钟，参数单位毫秒，传 0 表示执行一次。纯软件对时可独立于同步线运行。固定多机示例还按每台设备的序列号读取同步模式配置，若遇 `KeyError` 先核对 JSON 键与枚举的序列号，并逐台确认实际帧组。要求多机同一物理时刻曝光时，另验证相机支持的触发方式及实测曝光差。 / For supported cameras, Python device clock synchronization can run without a sync cable. Verify timestamps and per-camera payload separately from simultaneous exposure. [Python API stub](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi) · [Multi-device example](../../upstream/pyorbbecsdk/examples/advanced/14_two_devices_sync.py) · [#21](https://github.com/orbbec/pyorbbecsdk/issues/21)

- 帧队列 drop-oldest、解码/图形耗时和设备断联分别记时。先量最小采集流程，再逐个打开解码、显示、写盘、推理。记录等待超时、接收与写出帧数、丢弃、积压。调整 `PipelineFrameQueueSize` 前定位真正加载的 XML，并测延迟与丢帧变化。#55 同一工单同时有网络队列溢出和断开，需主机日志定位首故障。#129 的多路同步盒采集仍有 null 帧和 CPU 饱和。 / Isolate the consumer workload, then compare capture and output rates and backlog before tuning queue depth. [#53](https://github.com/orbbec/pyorbbecsdk/issues/53) · [#55](https://github.com/orbbec/pyorbbecsdk/issues/55) · [#87](https://github.com/orbbec/pyorbbecsdk/issues/87) · [#129](https://github.com/orbbec/pyorbbecsdk/issues/129)

#129 的公开配置包含一台 Primary 与三台 Secondary；示例回调按每个设备分别读取彩色和深度。某个子帧已经为空时增加 null 计数；仅在子帧有效且队列已有五项时才移除最旧项。因此排查四台 Femto 同步时，应分别统计回调内缺子帧、有效帧被队列淘汰、已保存帧，不能仅凭 null 计数确定 CPU 或同步盒故障。 / In the published four-camera callback, a missing child increments the null counter while evicting an older valid frame does not. Record null children, queue evictions and writes independently. [采集代码](https://gist.github.com/DudusB/22f9c1454f3ad32a3b12535d35288009/26a8a897594b450fcab6373fc04fabf42cf04d16) · [同步配置](https://gist.github.com/DudusB/83a21c610ec47ce0efddb9be43d1f037/7478fa1778db6a1ce578b7770db230a3972b4224)

- Gemini 335L 在新 Windows 10 环境下深度显示落后、打开 Viewer 后恢复时，先检查目标 Python 进程中帧元数据是否可读，并同时记录两路时间戳和同一运动事件的显示延迟。#127 维护者指出 Viewer v1.x 打开时会注册元数据。按目标版本的 Windows 元数据指南注册后，完全关闭 Viewer，再用同一 Python 取流脚本复验。 / If Gemini 335L depth lags on a fresh Windows 10 host and improves after Viewer starts, check Python frame metadata and measure RGB/depth timestamps and visible event delay. The maintainer attributes the reported Viewer v1.x behavior to automatic metadata registration. After registration using the SDK guide, repeat the Python-only test with Viewer closed. [#127](https://github.com/orbbec/pyorbbecsdk/issues/127) · [Windows 元数据设置](environment.md) · [07_metadata.py](../../upstream/pyorbbecsdk/examples/advanced/07_metadata.py)
- #213 维护者复现了 Femto Bolt 异常退出后写 property 1038 失败，用户确认写同步配置前查询 video profiles 可恢复。按相同机型/固件先枚举并查设置返回、读回 sync config，再验证双方出帧与同步测量。 / For the reported Femto Bolt restart case, query video profiles before writing sync configuration, then verify readback and trigger evidence. [#213](https://github.com/orbbec/pyorbbecsdk/issues/213)

### Femto Bolt 同时采集 RGB-D 和 IMU 超时 / Timeout when streaming video and IMU together on Femto Bolt

Femto Bolt 固件 1.0.9 的现场报告中，开启彩色、深度、加速度计、陀螺仪后，`FULL_FRAME_REQUIRE` 使用更长超时或 callback 仍收不到完整帧组。附件日志记录视频和 IMU 的设备时间戳分别为 16 位与 13 位，并记录了两类流的丢帧。可用两条绑定同一设备的 pipeline，将彩色/深度和 accel/gyro 分开采集，D2C 和点云只处理配对的视频帧；分别测帧率和时间戳，跨组配对前验证时钟和单位。维护者另报告升级固件后可在一个 pipeline 取完整帧组，应记录目标固件版本并逐组验收。 / On the reported Femto Bolt firmware 1.0.9, longer waits and callbacks still failed with `FULL_FRAME_REQUIRE`. The attached SDK log shows dropped frames and 16-digit video versus 13-digit IMU device timestamps. The maintainer suggested separate video and IMU pipelines on the same device. Use the RGB/depth pair for D2C and point clouds and check clocks and units before matching IMU samples. The maintainer reported a firmware fix. Record the installed version and verify complete groups on the target. [#186](https://github.com/orbbec/pyorbbecsdk/issues/186) · [现场 SDK 日志](https://github.com/user-attachments/files/28590161/OrbbecSDK.log.txt) · [06_multi_streams.py](../../upstream/pyorbbecsdk/examples/beginner/06_multi_streams.py) · [Femto Bolt 固件](https://github.com/orbbec/OrbbecFirmware/releases/tag/Femto-Bolt-Firmware)


<a id="recording-playback"></a>

### Python 配置陀螺仪、加速度计的量程、采样率与帧聚合 / Python IMU range, rate and aggregation

分别枚举 GYRO 与 ACCEL 的 profile，使用每个传感器支持的量程与采样率创建配置。需要聚合时，先确认两种传感器的共同采样率及所选 Pipeline 的聚合模式。逐路保存实际样本数、时间戳和采样率，区分独立到达的样本与 FrameSet 的组成。 / Select supported full-scale ranges and rates independently. For aggregation, check a compatible rate and the chosen aggregation mode, then measure the actual samples per sensor. [Python IMU 配置与计数](imu.md) · [量程与聚合案例](https://github.com/orbbec/pyorbbecsdk/issues/161)

## 录制标定与逐帧复核 / Recording calibration and frame-by-frame verification

- 对 bag 逐流记录原录制参数、回放实际帧尺寸、有效数据及 profile 内参。历史 #56/#103 的 pipeline 参数全零，以及 #176 的尺寸异常，需要从 active video profile 校验内参与真实图像尺寸，拒绝无效焦距、尺寸错配或外参未知的投影。回放不能用 live 硬件 D2C 当默认。需要时验证对应软件几何。 / Compare original and replayed stream geometry before deprojection and stop projection when calibration is invalid. [录制回放](record-replay.md#playback-sessions) · [#56](https://github.com/orbbec/pyorbbecsdk/issues/56) · [#103](https://github.com/orbbec/pyorbbecsdk/issues/103) · [#176](https://github.com/orbbec/pyorbbecsdk/issues/176)
- 需要逐帧、无丢失导出时先关自动循环并记录逐流索引、时间、数量、重复/缺口及开始/结束状态。暂停/恢复、定位或 UI 的步进只能根据消费者实际接收验证。旧包缺 indexed access 与播放帧不完整分别评估。录盘目标 30 fps 时同时统计相机有效帧和最终持久化帧。 / Validate a single playback pass against expected count, ordering and payload, and compare capture rate with saved rate. [回放控制](sdk-playback-controls.md) · [#18](https://github.com/orbbec/pyorbbecsdk/issues/18) · [#62](https://github.com/orbbec/pyorbbecsdk/issues/62) · [#71](https://github.com/orbbec/pyorbbecsdk/issues/71)

### 保存并回读 Gemini E Light 原始帧 / Save and read original Gemini E Light frames in Python

- Save each SDK payload with a four-byte little-endian frame length and a sidecar JSON containing stream format, dimensions and depth scale. #94 的示例每次录一路。回读时按配套 JSON 和真实行布局解码，检查前缀与字节数。要逐帧复核，另存帧号、时间与有效负载长度。 [#94](https://github.com/orbbec/pyorbbecsdk/issues/94) · [附件脚本](https://github.com/user-attachments/files/30810741/11_save_and_read_raw_data.py)

<a id="logging-effective-config"></a>

## 日志与生效配置 / Logging and effective configuration

- 在创建 Context/Pipeline 前配置相应日志 sink。文件和控制台分别验证，文件用新的目标目录观察创建/追加，控制台从进程启动捕获。固定绑定支持 Context 的配置路径构造和独立 console/file logger。使用安装版本的枚举和 XML 键。怀疑 XML 未加载时记录实际 SDK 库、传入路径及生效证据，避免同时编辑多份配置。 / Configure logging before any camera objects start, then verify each sink and the actual XML path. Preserve diagnostic logs from before the first failure. [context.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/context.cpp) · [日志配置](../../upstream/pyorbbecsdk/examples/beginner/LOG_CONFIGURATION.md) · [#65](https://github.com/orbbec/pyorbbecsdk/issues/65) · [#86](https://github.com/orbbec/pyorbbecsdk/issues/86) · [#201](https://github.com/orbbec/pyorbbecsdk/issues/201)

### pip 安装后终端一直刷日志，该改哪个配置文件？ / Which configuration file controls terminal logs for the Python wheel?

若 pyorbbecsdk 取流时控制台不断输出 INFO，先确认应用读取了哪份 XML。用应用实际安装的 SDK 对应的 XML，把文件绝对路径传给 `ctx = Context(config_path)`。从这个 `ctx.query_devices()` 选择设备，再创建 `Pipeline(device)`，并让 Context 在取流期间保持存活。编辑 Viewer 或 ROS 的 XML 无法证明 Python 应用读取了它。只想减少终端日志时，按该版本的配置调整控制台等级，重新启动应用，对比同一次启动阶段的控制台与文件日志。旧版示例的文件名为 `OrbbecSDKConfig_v1.0.xml`。

For a pip-installed Python wheel that floods the terminal with logs, pass the absolute path of the matching SDK configuration file to `Context(config_path)`. Select the device from that context and pass it to the pipeline. If pyorbbecsdk still prints INFO after changing the Viewer XML, change the console log level in the application’s XML and check console and file output separately after restarting the script. In the same 335L report, switching the requested width from 1280 to 640 restored Python hardware D2C output. Viewer still showed no data; enumerate compatible profiles on the actual camera. [维护者的完整示例与用户回测 / Upstream discussion](https://github.com/orbbec/pyorbbecsdk/issues/60) · [Context 绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/context.cpp) · [控制台和文件日志](../../upstream/pyorbbecsdk/examples/beginner/LOG_CONFIGURATION.md)

<a id="transport-reconnect-network"></a>

## 断流、热插拔与网络访问 / Stream loss, reconnect and network access

- 记录首个 USB/XU、V4L2、xHCI 或解码错误，保存故障前后内核/SDK 日志、设备号、协商速率、电缆和路由。固定硬件、分开测试持续读流、无人消费、重复启停及线缆移动。用合规已知良好的连接替代临时供电。恢复时释放旧 pipeline/Device，重新以序列号发现、重新枚举并核对新帧。 / Correlate the first transport error with stream timestamps, separate cable and lifecycle tests, and verify fresh frames after reconnecting the same serial. [热插拔恢复](hotplug-recovery.md) · [#119](https://github.com/orbbec/pyorbbecsdk/issues/119) · [#180](https://github.com/orbbec/pyorbbecsdk/issues/180) · [#210](https://github.com/orbbec/pyorbbecsdk/issues/210)
### Linux 上 Femto Bolt 的 Python 进程找不到设备，Viewer 能取流 / Femto Bolt says no device found in Python on Linux

- In the original Python log, libusb I/O (`Input/Output Error`) precedes `No such device`. Linux 下 Femto Bolt 的 `Pipeline()` 报 `No device found` 而 Viewer 能取流时，在 Viewer 启动前先记录 `lsusb -d 2bc5:066b`、内核/SDK 首个错误，以及 `Context.query_devices()` 每次返回的数量和时间。用有上限的重查测出首次按序列号打开和读取有效帧的时间。#209 用户报告 2 秒等待法在 2.1.1 需要先开 Viewer，另一次有上限重试在第三次打开，2.0.18 仍失败，固件 1.1.3 未消除问题。单进程依次对照原生 C++ `enumerate`（2.8.6 对应 2.1.1，2.7.6 对应 2.0.18），再独立记录 Python 打开和首帧。 2.0.18 日志中枚举计数从 1 到 2 后，`openUsbDevice` 仍失败。以目标序列号成功打开并取到有效帧作为成功标准。 / For the Linux Femto Bolt case, capture USB, kernel and SDK discovery evidence before Viewer runs. Bound retries and record time to open the selected serial and receive valid frames. The reporter saw different outcomes with Viewer and retries, and firmware 1.1.3 did not resolve the problem. Compare native C++ enumeration at SDK 2.8.6 and 2.7.6 with the matching Python wheels 2.1.1 and 2.0.18, using one process at a time. The 2.0.18 log changes the device count from one to two and still fails to open the device. [#209](https://github.com/orbbec/pyorbbecsdk/issues/209) · [Linux 设备权限](environment.md)
### 网络发现及访问 / Network discovery and access

- 网络先检查接口、同网段可达性、枚举及实际控制状态。#147 对报告的 335Le 组合修正了直接 IP 打开建议。按安装版用枚举结果绑定序列号/IP，并对需要的功能查设备访问状态。停止流并释放对象用于结束应用连接。 / Match discovery and session access to the installed wrapper, then verify payload and identity after reopening. [网络相机](network-camera.md) · [context.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/context.cpp) · [#43](https://github.com/orbbec/pyorbbecsdk/issues/43) · [#147](https://github.com/orbbec/pyorbbecsdk/issues/147)

<a id="firmware-acceptance"></a>

## 固件维护入口与验收 / Firmware maintenance and acceptance

- 固定自动更新工具优先用 PID，缺匹配时按名称子串回退，枚举后会逐台询问且空回车接受下载/写入。用它前独立核对序列号、准确型号、固件、正式兼容表和包。需要定向更新时使用已确认只操作目标设备的入口。更新后重新发现同一序列号、读回版本、采集至少一组实际目标流。#202 未合并，其更新流程测试使用 mocks。固定发布快照中的工具另有独立出处。 / Confirm target and firmware compatibility before entering an interactive updater. Require post-update identity, version readback and live frames. [固定工具](../../upstream/pyorbbecsdk/scripts/auto_update_firmware.py) · [维护](maintenance.md) · [#202 diff](https://github.com/orbbec/pyorbbecsdk/pull/202/files)

<a id="releases-changes"></a>

## 发行与变更交叉核对 / Cross-check releases and changes

C++ SDK v2 对应 Python 的哪一支？维护者在 SDK #33 和 Astra 2 点云例程 #52 分别指向 Python 的 `v2-main`。使用已装 wheel 时，先核对绑定版本和支持的机型，再从匹配的 tag 取示例；历史文件名可以变化。For Orbbec SDK v2, use the matching pyorbbecsdk v2 binding and examples. Both upstream answers pointed to the v2-main branch; match the release tag to the installed package when reproducing an older case. [SDK #33](https://github.com/orbbec/OrbbecSDK_v2/issues/33) · [SDK #52](https://github.com/orbbec/OrbbecSDK_v2/issues/52)


- 固定 `docs/CHANGELOG.md` 具有两段 2.1.2，其中第一段重复 2.1.3 的 SDK v2.10.6/Action Command/CPython 3.14 内容。正式 v2.1.2 release 公布 SDK v2.9.3、ApplicationConfig 和录放参数导入/导出。v2.1.3 release 公布 v2.10.6、Action Command 与 cp314。核对两个扩展资产清单时，cp314 出现在 v2.1.3。 / Use the tag release and asset filenames to resolve the duplicate 2.1.2 changelog entries. Query support for versioned presets, Action Command and related properties on the actual device. [CHANGELOG](../../upstream/pyorbbecsdk/docs/CHANGELOG.md) · [v2.1.2](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.1.2) · [v2.1.3](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.1.3) · [Action Command](action-command.md)
- v2.1.1 公布 v2.8.6、Gemini 305g 及 Apple Silicon。v2.0.18 公布 v2.7.6、Gemini 305 和录放示例扩展。v2.0.15 公布 v2.5.5 以及 NumPy 2/PyPI。v2.0.6 release 直接关联 #98 的 v2.0.5 property 205，核对实际例程与加载库版本后才考虑回归结论。 / Use release lineage to select a baseline for the exact platform and model. Check the failing operation and captured data after switching versions. [v2.1.1](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.1.1) · [v2.0.18](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.0.18) · [v2.0.15](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.0.15) · [v2.0.6](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.0.6)
- 旧版 #48 实际把 `requirements.txt` 的 NumPy 限在 2 以下并收录于 v1.3.3。当前 Wheel marker 按 Python 版本选择 NumPy。关闭未合并的 #126 除注释外也改示例代码和预览混合比例，不作为当前采集行为。#151 改采集文档编号。#200 添加 1280×720 helper 且走 fallback 选择。#220 提案将 PyAV 统一为 `av>=12.3.0`，当前版本约束仍按发行物读取。 / Check the changed paths and hunks for actual semantics, then use the shipped wheel and matching sample as the runtime reference. [v1.3.3](https://github.com/orbbec/pyorbbecsdk/releases/tag/v1.3.3) · [#48 diff](https://github.com/orbbec/pyorbbecsdk/pull/48/files) · [#126 diff](https://github.com/orbbec/pyorbbecsdk/pull/126/files) · [#151 diff](https://github.com/orbbec/pyorbbecsdk/pull/151/files) · [#200 diff](https://github.com/orbbec/pyorbbecsdk/pull/200/files) · [#220 diff](https://github.com/orbbec/pyorbbecsdk/pull/220/files)
