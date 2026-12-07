# C++ 与 Python 工程路径

先按[SDK来源选择](tasks/environment.md#sdk-source-selection)确定客户工程实际依赖，再查匹配版本的官方README/安装和使用说明。当前快照用于查证接口和用法，未固定所有平台正式交付版本，不是默认运行SDK。

按所选 SDK 发行版或 Python wrapper 分支的**型号与固件表**决定依赖。Use the model and firmware row for the selected SDK release or Python wrapper branch. [型号表与协议迁移条件 / Model tables and migration scope](tasks/environment.md#sdk-firmware-compatibility)

## C++

公版英文 [C++ 开发指南 / C++ API user guide](../upstream/docs/OrbbecSDKv2_API_User_Guide/reference-index.md) 可按问题直达[环境安装 / environment setup](../upstream/docs/OrbbecSDKv2_API_User_Guide/_sources/source/1_overview/EnvironmentSetup.md.txt)、[首帧 / quick start](../upstream/docs/OrbbecSDKv2_API_User_Guide/_sources/source/2_QuickStarts/QuickStart.md.txt)、[功能用法与代码 / application guide](../upstream/docs/OrbbecSDKv2_API_User_Guide/_sources/source/3_Application_Guide/ApplicationGuide.md.txt)及[常见问题 / FAQ](../upstream/docs/OrbbecSDKv2_API_User_Guide/_sources/source/4_FAQ/FAQ.md.txt)。示例中出现的版本用于复核该示例，实际集成以工程选用的 SDK 为准。 Match guide examples to the SDK release used by the project.

### 深度阈值过滤 / Depth threshold filter

[SDK v2 C++ 深度帧阈值过滤与超出范围值 / Depth threshold filter and out-of-range values](../upstream/docs/OrbbecSDKv2_API_User_Guide/_sources/source/3_Application_Guide/ApplicationGuide.md.txt#set-the-minimum-and-maximum-values-of-depth)给出 `FilterFactory::createFilter("ThresholdFilter")`、`setValueRange` 与过滤后超出范围深度置零的同一示例。

### Linux 文件日志与设备心跳 / Linux file logging and device heartbeat

[Linux SDK v2 应用 Debug 文件日志和 Gemini 335Le 固件日志 / SDK v2 application file logging on Linux](../upstream/docs/OrbbecSDKv2_API_User_Guide/_sources/source/4_FAQ/FAQ.md.txt#how-to-save-logs-in-an-orbbec-sdk-v2-application--linux-x64arm64) 给出 `OrbbecSDKConfig.xml` 的放置位置、Debug 日志级别和设备心跳开关。分别查看应用与 Viewer 的步骤。

### 工程接入 / Application integration

- 沿用工程选定的SDK；尚无适用依赖时再选择完整本地源码/安装树或官方发行包，保留选择依据与实际文件树。教程提到的安装脚本/目录若不在包中，记录发布物不一致，不猜路径。
- 独立CMake项目应只依赖已交付的公开头文件、库和明确第三方依赖；复制例子后需要utils.hpp等私有示例辅助文件时，要一并交付或替换成公开API。
- 按该版本官方示例建立context/device/pipeline和profile，保持对象生命周期与buffer所有权；退出后验证设备可再打开。
- 动态库/DLL搜索路径指向工程所选依赖；编译后验证实际相机任务，指定版本或库冲突时再按[环境指南](tasks/environment.md#sdk-source-selection)核对实际加载库。
- C/C++帧引用、像素地址、跨回调持有和clone语义按[帧所有权](tasks/frame-lifetime.md)处理；保留shared_ptr与复制像素是不同操作。

<a id="在客户工程中链接公开sdk"></a>

<a id="在独立-c-工程中链接公开-sdk--build-and-link-an-out-of-tree-cmake-application"></a>
<a id="cpp-sdk-linking"></a>

### 在现有 C++ 工程中接入实时图像并用 CMake 链接 SDK / Add live camera input and link the SDK with CMake

For an out-of-tree build, use the existing application target and link the public SDK through CMake. Feed live color and depth frames into the existing consumer and keep the offline file input available. When the project needs an explicit SDK location, set `OrbbecSDK_DIR` to the directory containing `OrbbecSDKConfig.cmake` from the selected SDK. Quote the entire `-D` argument if its path contains spaces.

先读取客户现有`CMakeLists.txt`和目标名，保留它的构建系统、接口、依赖和C++标准。将SDK依赖加到需要相机的既有目标；以下仅展示必要关系，`customer_camera`替换为实际目标，不要额外复制一套示例应用：

```cmake
find_package(OrbbecSDK CONFIG REQUIRED)
target_link_libraries(customer_camera PRIVATE ob::OrbbecSDK)
```

先检查工程已有的SDK定位方式；需要显式选择时，用`-DOrbbecSDK_DIR=/所选SDK中配置文件所在目录`指向真实的`OrbbecSDKConfig.cmake`所在目录，路径带空格时引用完整参数。目标可能来自客户已有安装、本地源码构建后的安装树或官方发行包，不能指向本Skill的参考快照。配置文件导出名称见[SDK安装规则](../upstream/OrbbecSDK_v2/src/CMakeLists.txt)；其他产品库名或版本须使用该发行物实际导出项。无需在所有源码中硬编码include路径，且不要同时从系统目录链接另一份同名SDK。

使用独立构建目录，保存configure与build各自的结果。Visual Studio等多配置生成器使用`--config Release`选择实际配置，单配置生成器在configure阶段设置`CMAKE_BUILD_TYPE`；生成器、架构或SDK来源改变时新建构建目录，避免沿用旧cache。Windows Build Tools与生成器匹配见[平台安装](tasks/platform-installation.md#windows-原生)。

### QuickStart缺少utils.hpp或OpenCV

固定[QuickStart](../upstream/OrbbecSDK_v2/examples/0.basic.quick_start/quick_start.cpp)同时依赖`utils.hpp`、`utils_opencv.hpp`和`ob_smpl::CVWindow`。[示例CMake](../upstream/OrbbecSDK_v2/examples/0.basic.quick_start/CMakeLists.txt)还链接`ob::examples::utils`；它由[utils/CMakeLists.txt](../upstream/OrbbecSDK_v2/examples/utils/CMakeLists.txt)构建，包含实现文件、线程依赖及可选OpenCV源文件。只复制一个头文件会把缺include变成缺符号，不能完成依赖闭合。

- 客户需要官方示例窗口：使用对应版本完整示例树及辅助库，安装并配置OpenCV，确认生成了该GUI目标。已有预编译`ob_color`只能用来检查官方程序，不能代替客户工程构建。
- 客户已有界面或只需数据：沿用公开`Context`/`Device`/`Pipeline`、profile与帧接口，将帧交给原有消费者；移除复制过来的`CVWindow`、键盘等待等示例辅助调用及对应头文件，不把它们误认为SDK公共接口。保留错误处理、停止与资源释放，图像格式转换按实际消费者需要添加。
- 客户明确要求OpenCV数据或GUI时，保留该功能与依赖；不能为了编译通过把它改成仅输出日志。

可从[独立采集工程的构建与 SDK 依赖检查 / Build an independent capture project](tasks/capture.md#cpp-capture-build)核对运行条件。已有[最小工程起点](../examples/reused/cpp/CMakeLists.txt)供需要独立起点时复用；它额外依赖`nlohmann_json`和Threads，这不是所有SDK应用的强制依赖。不为同一功能再生成一份长期维护的完整示例。

### 运行文件与加载路径

部署使用同一发行物的SDK库、必要extensions、配置及许可文件。Windows区分链接用`.lib`和运行用`.dll`；Linux/macOS保留共享库依赖、文件名/链接及RPATH或加载路径。extensions的目录以目标发行物和SDK加载规则为准，教程中的固定复制路径不是跨平台通用约定。Windows发行包的[示例脚本](../upstream/OrbbecSDK_v2/examples/publish_files/build_examples.ps1)会从`tools/extensions`复制到`bin`，应检查是否确实存在及客户程序实际位置。

构建结果、实际相机任务和按需进行的版本诊断分开记录。程序必须保持客户要求的选机、配置、负载处理及完整返回状态；SDK示例能打开相机不能证明新增客户功能完成。更换依赖后需要检查实际加载库和原有功能；普通出流不以另行取得库路径记录为前提，具体数据要求见[数据验收](data-validation.md)。

## Python

客户已有工程时，先确认它的入口、依赖管理、线程/回调模型及数据消费者，再把所需SDK流程接入对应模块；不能交付一个旁路枚举脚本就宣称适配完成。枚举、profile检查和版本查询是前置步骤，最终按客户要求处理、交付数据并保持原有功能。没有工程起点时才选择必要的最小参考。

- 先核对项目解释器、已锁定wrapper、Python版本/ABI和架构；只有需要新安装时才选择匹配wheel并建立相应隔离环境。系统pip限制不是相机SDK故障，不用Skill检索环境替代客户相机环境。
- 核对安装分发名、import模块名及实际底层SDK版本；包装器版本与C++库版本独立记录。
- 安装命令中的导入输出可能含额外日志，不能直接拼成文件路径或shell命令。
- 缺evdev头文件、wheel标签不匹配和设置脚本定位分别按[平台安装](tasks/platform-installation.md)的对应分支处理，不因缺一项依赖更换整个应用路线。
- 从真实枚举选择流；保留buffer的生命周期，数组dtype/shape/stride按格式处理。
- 固定绑定的`get_data()`会复制像素，`get_data_pointer()`不自动保留Frame；`update_data`只传连续一维字节缓冲。回调模式和`stop()`错误处理见[帧所有权](tasks/frame-lifetime.md)，不要只凭返回None推断已释放相机。
- 向用户交付可独立运行的程序、依赖与检查命令，不能把同一工作区已有环境当干净安装证据。

共同检查见 [数据验收](data-validation.md)。参数精确名称、枚举值和签名应从已锁定的官方资料查取，不根据相邻版本补写。

### Python 相机集成中的常见故障 / Python camera integration troubleshooting

- **有枚举、无帧 / Device found, no frames.** 传入 `Pipeline.start(config)` 前，先从当前设备枚举并启用应用所需的流。分开检查 Pipeline 启动、收到 FrameSet、必需子帧、实际 profile 和有效负载。若示例正常而应用失败，先比较传入的配置和读取逻辑；在 MediaPipe 集成案例中，补齐空 `Config` 的流配置后，报告者确认恢复取帧。 Before passing a `Config` to the pipeline, enable the required stream profiles. Compare configuration and frame consumption with a working example and validate each required payload. [Python QuickStart](../upstream/pyorbbecsdk/examples/quick_start.py) · [#181](https://github.com/orbbec/pyorbbecsdk/issues/181) · [#182](https://github.com/orbbec/pyorbbecsdk/issues/182)
- **`ndarray is not C-contiguous`、均匀灰图或复制后数据全零 / Non-contiguous arrays, uniform gray or zero-filled pixels.** 先用工程实际解释器核对 wheel、NumPy 及其依赖声明，再比较 `get_data()` 的长度、dtype、stride、原始样本和解码结果。老版绑定配 NumPy 2 曾表现为连续性报错或异常像素；`.copy(order="C")` 能改变数组布局，已有坏值会原样复制。固定 2.1.3 源码声明 Python 3.8–3.11 使用 NumPy <2，3.12 及以上使用 NumPy ≥2.1，构建依赖为 pybind11 2.12.0。以所选发行物的元数据和应用依赖交集为准。 Check the wheel's NumPy requirement and the returned byte array before changing the conversion. A C-order copy preserves corrupted values. Check for real image content after resolving the package versions. [Dependency declaration](../upstream/pyorbbecsdk/pyproject.toml) · [`get_data()` binding](../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp) · [#124](https://github.com/orbbec/pyorbbecsdk/issues/124) · [#145](https://github.com/orbbec/pyorbbecsdk/issues/145) · [#171](https://github.com/orbbec/pyorbbecsdk/issues/171)
- **MJPG 解码与深度显示 / MJPG decode and depth display.** 按实际帧格式解码 MJPG 并检查返回图像和尺寸。多机采集若出现 `Corrupt JPEG data`，保留异常原始帧，按相机统计解码失败和有效帧率，再比较单机与多机的同 profile 数据。深度或 IR 画面闪动时先对照原始像素，同时用固定范围显示。逐帧归一化会随极值变化而改变同一像素的显示颜色。 Decode the actual encoded payload and count decode failures per camera. Compare original samples and a fixed display range when investigating flicker. [Color conversion](../upstream/pyorbbecsdk/examples/utils.py) · [Depth visualization](../upstream/pyorbbecsdk/examples/beginner/02_depth_visualization.py) · [#123](https://github.com/orbbec/pyorbbecsdk/issues/123) · [#140](https://github.com/orbbec/pyorbbecsdk/issues/140)
- **彩深对齐和滤波点云 / Alignment and filtered RGB-D point clouds.** 硬件 D2C 从选定彩色 profile 查询兼容深度 profile。软件 `AlignFilter` 按目标流选择对齐方向，并确认输入色彩格式可用。检查 `process()` 非空并用 `as_frame_set()` 取实际对齐后的子帧。做深度后处理生成彩色点云时，交给 `PointCloudFilter.process()` 的 FrameSet 必须包含处理后的深度与同组匹配彩色。每步记录前后尺寸、单位和实际负载。 For hardware D2C, choose depth from the compatible profiles for the selected color profile. For software alignment, check the target stream, input format, and output FrameSet. A filtered RGB-D cloud requires the processed depth together with its matching color. [Alignment example](../upstream/pyorbbecsdk/examples/beginner/03_color_and_depth_aligned.py) · [Point-cloud example](../upstream/pyorbbecsdk/examples/beginner/05_point_cloud.py) · [#60](https://github.com/orbbec/pyorbbecsdk/issues/60) · [#131](https://github.com/orbbec/pyorbbecsdk/issues/131) · [#149](https://github.com/orbbec/pyorbbecsdk/issues/149)
- **标定参数与 ArUco / Calibration for projection and ArUco.** 从实际收到的帧取视频 profile，并用该 profile 的内参和畸变，验证尺寸及焦距。回放也做同样检查。用于 OpenCV 兼容的五系数 Brown–Conrady 模型时，系数顺序是 `[k1, k2, p1, p2, k3]`。固定绑定暴露 `OBCameraDistortion.model`，其他模型按实际定义处理。若图像缩放、裁剪或已去畸变，对应调整模型及内参后再测量 ArUco 位姿。 Read calibration from the delivered frame's video profile and check it against the image actually used. Match OpenCV's coefficient order to the reported model, and update the camera model for any image transforms. [Coordinate-transform example](../upstream/pyorbbecsdk/examples/advanced/16_coordinate_transform.py) · [Distortion binding](../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp) · [#103](https://github.com/orbbec/pyorbbecsdk/issues/103) · [#176](https://github.com/orbbec/pyorbbecsdk/issues/176) · [#214](https://github.com/orbbec/pyorbbecsdk/issues/214) · [#215](https://github.com/orbbec/pyorbbecsdk/issues/215)
- **回放耗时处理 / Slow processing during playback.** 启用暂停与恢复前先检查选用版本的 Playback API 和录制格式兼容性。需要离线处理每一帧时，按流核对帧号、时间戳、配对和总数。暂停再恢复一次的操作没有固定推进一帧的保证。 Check the selected playback API and recording format. For frame-complete processing, verify per-stream counts, order and pairing independently. [Playback example](../upstream/pyorbbecsdk/examples/advanced/02_playback.py) · [#62](https://github.com/orbbec/pyorbbecsdk/issues/62) · [#71](https://github.com/orbbec/pyorbbecsdk/issues/71)
- **Femto Bolt 打包后只有彩色 / Femto Bolt color works but depth fails in a frozen application.** 若解释器环境有深度，PyInstaller 应用却出现 `DeviceComponentPtr is nullptr`，检查其实际加载的 SDK 与发行包中对应的 extensions，尤其是运行平台的深度引擎。在独立目录运行打包物，确认彩色和深度都能输出有效帧。 Inspect the loaded SDK and its matching extension tree, including the platform depth engine. Run the frozen package independently and validate both streams. [Python package entry](../upstream/pyorbbecsdk/src/pyorbbecsdk/__init__.py) · [#125](https://github.com/orbbec/pyorbbecsdk/issues/125)
- **日志设置未生效 / Log settings have no effect.** 在构造 Context 或 Pipeline 前设置所需 sink。固定版本分别提供 `Context.set_logger_to_console(OBLogLevel.NONE)` 和 `Context.set_logger_to_file(OBLogLevel.NONE, file_path)`。走配置文件时核对 SDK 实际读取的路径，再查控制台与文件各自的结果。 Configure the relevant log sink before constructing the Context or Pipeline. When editing a configuration file, verify which file the application loaded. [Logger example](../upstream/pyorbbecsdk/examples/beginner/10_logger.py) · [Context binding](../upstream/pyorbbecsdk/src/pyorbbecsdk/context.cpp) · [#65](https://github.com/orbbec/pyorbbecsdk/issues/65) · [#86](https://github.com/orbbec/pyorbbecsdk/issues/86) · [#201](https://github.com/orbbec/pyorbbecsdk/issues/201)
- **Femto Bolt 异常退出后无法写同步配置 / Sync configuration rejected after an unclean exit.** 若重新打开设备后，`set_multi_device_sync_config()` 返回 property 1038 错误，维护者和报告者在该案例验证了一个恢复顺序。绑定目标设备的 Pipeline，先调用 `get_stream_profile_list(OBSensorType.COLOR_SENSOR)` 初始化视频传感器，再设置并读回同步配置，最后启动所需流并验证帧与同步。应用正常结束时仍应显式停止 Pipeline。 For this reported Femto Bolt failure, query the color stream profiles to initialize the sensor before retrying the sync configuration. Read it back before starting capture and verify synchronization with fresh frames. [Pipeline binding](../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp) · [Device binding](../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp) · [#213](https://github.com/orbbec/pyorbbecsdk/issues/213)
- **Python 3.14 和 PyAV 依赖 / Python 3.14 and PyAV dependencies.** 官方 2.1.3 release 提供 cp314 的 manylinux x86_64/aarch64、Windows x86_64 和 macOS 26.0 arm64 wheel；按解释器、系统版本和架构匹配资产。2.1.3 在 Python <3.13 固定 PyAV 12.3.0，在 Python 3.13 固定 13.0.0，Python 3.14 起无此精确版本限制。与现有项目集成时，用同一解释器核对整个环境的依赖约束及 `pip check`，然后测试相机采集和项目实际使用的解码。 Match the release wheel tag to the target interpreter and platform, and resolve the PyAV requirement together with the application dependencies. [Release assets](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.1.3) · [Pinned dependencies](../upstream/pyorbbecsdk/pyproject.toml) · [#217](https://github.com/orbbec/pyorbbecsdk/issues/217) · [未合并提案 / open PR #220](https://github.com/orbbec/pyorbbecsdk/pull/220)

更多按症状组织的中英文排障流程，见 [C++ SDK field experience](tasks/sdk-field-experience.md) 和 [Python field experience](tasks/python-field-experience.md)。
