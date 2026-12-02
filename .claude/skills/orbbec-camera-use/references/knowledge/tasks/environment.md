# 环境、版本与安装核对

**查证入口**：本地固定快照 [OrbbecSDK_v2 README](../../upstream/OrbbecSDK_v2/README.md)、[pyorbbecsdk README](../../upstream/pyorbbecsdk/README.md) 与 [examples README](../../upstream/pyorbbecsdk/examples/README.md)、[ROS 2 README](../../upstream/OrbbecSDK_ROS2/README.MD)。这些链接定位接口和用法依据，不选择客户工程的运行SDK。

**输入**：OS 与架构、ROS 发行版（如用）、Python 版本、可用 wheel/发行包、相机型号与固件。

<a id="sdk-source-selection"></a>

## 先确定客户实际使用的SDK

仅查询资料时无需查找或安装运行 SDK。工程任务先核对实际构建和运行的主机与工作空间。工程已有明确版本时以其锁定依赖为准。空工程先根据型号、固件、系统和架构确定适用的官方版本范围，再检查本地是否有可用的同版本发行物。

1. **现有工程与环境**：读取项目构建配置、依赖锁及实际启动入口。C++核对CMake配置/cache和链接目标；Python核对项目解释器、依赖元信息和模块位置；ROS 2核对所选underlay/overlay、包前缀及wrapper使用的SDK。系统发现另一份SDK，不代表该工程使用它。
2. **本地完整源码或安装目录**：将系统预装 SDK、全局环境和工程外的源码分别列为候选，比较其版本与工程约束、目标版本的型号/固件说明及平台支持，再显式绑定。工程与 SDK 可以在不同目录，实际选择以项目配置和进程运行时加载为准。源码须按自身版本完成构建/安装，CMake 配置入口取自所选构建或安装树。
3. **匹配的官方发行物**：本地版本不符合工程约束，或本地候选兼容性无法确认且已经在枚举或打开阶段失败时，按[型号和固件表](#sdk-firmware-compatibility)选择有明确支持证据的官方发行版。获准准备依赖时，在项目内下载、解压或安装对应架构、Python ABI 或 ROS 发行版的包，再显式绑定。Python v2 发行名是 `pyorbbecsdk2`，导入名是 `pyorbbecsdk`。Recheck the target project dependency after switching versions. If the compatible package is unavailable offline, record the missing artifact.

启动安装、大范围编译或系统变更之前，确认客户要求的结果、必须遵守的约束和可选手段。先确定缺少或不兼容的组件，再按来源、目标版本、架构、ABI 和必要依赖核对现有候选。获准选择实现方式时，优先验证已有候选并在实际入口复验。候选缺失或不兼容时，只构建所缺组件和受影响的必要依赖。客户明确要求完整构建，或目标依赖确实需要该范围时，采用完整构建入口。

Before an install, broad build, or system change, identify the required outcome, constraints and allowed methods. Identify the missing or incompatible component. Check available candidates against provenance, target versions, architecture, ABI and required dependencies. When the method is flexible, verify a suitable candidate at the actual entry point first. Build the missing component and its necessary dependencies when candidates are unavailable or incompatible. Use a full build when the customer requires it or the dependency graph requires that scope.

| 路径 | 用途 |
| --- | --- |
| 仓库根目录，或独立包的`references/` | 资料根目录；其中`upstream/`用于查证声明、示例、版本及来源 |
| 客户选定的SDK源码、构建/安装树、Python环境或ROS工作区 | 实际编译、安装与执行输入；记录真实绝对路径和版本 |
| `OrbbecSDK_DIR` | 所选实际SDK中`OrbbecSDKConfig.cmake`所在目录，不是资料根目录或任意头文件目录 |

已有工程环境先做不打开相机的依赖检查，再决定是否安装：Python使用工程解释器核对包元信息与原生模块导入，C++沿用原构建配置检查所需目标，ROS检查所选包前缀和overlay。依赖已匹配时继续相机任务；缺哪个组件补哪个，避免为CLI资料检索或可选预览工具重新下载一整套SDK。资料检索的Python 3.10+要求与相机wrapper的解释器/ABI分开，见[平台与语言](../language-platform.md)。包导入通过仍不证明设备访问成功。

不把参考快照加入`add_subdirectory`、include/link路径、`PYTHONPATH`、动态库搜索路径或colcon源码扫描范围，也不在其中执行安装/构建脚本来补齐依赖。需要复用示例时，在客户工程中按其目标版本适配；SDK头文件、库、extensions及生成文件仍取自选定的完整输入，不能跨版本混搭。

跨平台移植时，检查原工程写出的运行摘要。SDK 版本可直接来自本次进程的版本接口；静态样例中的系统名、库文件名和安装路径只能作示例，无法取得的字段可省略。

资料版本和运行版本分别记录。快照的API声明与客户依赖不同时，先查客户版本的公开头文件、绑定或配套官方文档；不能用快照证明旧版本已有接口，也不能为了使用快照中的接口自动升级。常规采集先完成所选依赖的构建、运行和实际数据验证，顺手记录包版本或SDK版本API返回值即可。通过SDK取得有效相机帧已证明它被加载并执行；缺少动态库路径或精确运行版本记录不单独构成功能失败。客户明确要求特定版本、迁移依赖或出现同名库冲突/ABI不匹配时，再检查实际加载路径及版本；未取得的具体版本保持未知。

<a id="sdk-version-conflict"></a>

### 工程与实际加载的 SDK 版本不一致 / SDK version or path differs from the project

- C++ 查看 `OrbbecSDK_DIR`、CMake cache 和链接目标，再核对程序实际加载的库路径及版本。换 SDK 后用独立构建目录重新配置，并通过同一采集入口确认新库生效。Python 用工程解释器核对实际导入的模块路径和配套原生版本。ROS 2 用选定的工作区和 wrapper 依赖核对，避免混用不同版本的库。
- 空工程用本地 SDK 时，若系统能读到目标序列号、SDK 却在枚举或打开阶段报错，记录实际版本和失败阶段。若现有候选的兼容性未经验证，用项目内的兼容官方发行包重新定位同一序列号，保持相机、程序和配置一致。权限对照使用同一份 SDK 和同一采集命令。
- For an empty project, distinguish a system-wide installation from the dependency selected and loaded in the project. A version conflict, or failed SDK enumeration/opening with unverified compatibility, calls for selecting a compatible official package and verifying that the project actually loads it. Preserve a customer-pinned version and scope any authorized compatibility test to the project.

安装新环境时先按下方[下载源与依赖范围](#dependency-downloads)选择可达来源，再按[平台安装指引](platform-installation.md)选择 Windows 原生、WSL2、macOS 或 Jetson 的步骤。它是统一 Skill 内部按需读取的资料，不是需要用户另选或安装的入口。

按[型号与软件版本对照](../product-compatibility.md)分别查询SDK、Python和ROS 2的文档声明。最低固件、推荐固件与固件发布页的SDK版本要求不能互换；305的推荐值存在跨文档差异，保留出处后按目标发行版本核对。

<a id="sdk-firmware-compatibility"></a>

### SDK 主版本按型号和协议选择 / Select the SDK version by camera model and protocol

**先按型号和固件选，再查平台。** Gemini 330 系列的受支持 `1.8.x` 固件用 SDK v2。Astra Mini Pro／S Pro 属于 OpenNI 转 UVC 机型，UVC 固件 `2.0.03` 支持 SDK v2 和 Python v2-main。型号或固件未知时，给出条件化选型。

**Start with the model and firmware.** SDK v2 supports Gemini 330 series with the applicable `1.8.x` firmware. Astra Mini Pro and S Pro are OpenNI-to-UVC migration models. Their UVC firmware `2.0.03` is listed for SDK v2 and Python v2-main. If identity or firmware is unknown, keep the package choice conditional.

C++ 查目标发行版的 [SDK v2 支持型号与固件表](../../upstream/OrbbecSDK_v2/README.md#14-supported-devices)。Python 查所选 wrapper 分支的[型号比较](../../upstream/pyorbbecsdk/docs/_sources/source/1_overview/Introduction.md.txt#device-support-comparison)和 [v2-main 固件表](../../upstream/pyorbbecsdk/docs/_sources/source/1_overview/Introduction.md.txt#v2-main-branch)。资料有差异时核对各自分支、版本及固件条件。 An older branch's comparison may predate support added after a firmware migration.

| 适用范围 / Scope | 选型 / Decision |
| --- | --- |
| Gemini 330 系列的受支持固件 / Supported Gemini 330 series firmware | 例如 `Gemini 335 + 1.8.10 → SDK v2.10.6`。见 [v2.10.6 发行说明 / release notes](../../upstream/github-history/OrbbecSDK_v2/releases/v2.10.6.md)。 |
| [OpenNI 转 UVC 指南已列为完成迁移的机型 / Models already migrated in the OpenNI-to-UVC guide](../../upstream/OrbbecSDK_v2/README.md#timeline-and-scope) | 固件主版本 `1.x`／`2.x` 的区分限于该迁移范围。Astra Mini Pro／S Pro 的 OpenNI 固件走旧版入口。 The major-version rule applies only within that migration scope. Astra Mini Pro and S Pro use the legacy path with OpenNI firmware. |

发行版或分支中的型号支持声明仍需与主机系统、架构及所需接口匹配。 [跨软件入口对照 / Compare SDK, Python and ROS 2](../product-compatibility.md#firmware-by-interface)

<a id="python-binding"></a>

### Python 绑定的发行名与导入名 / Python distribution and import name

先核对[对应分支的型号和固件](#sdk-firmware-compatibility)。在 v2 路线中，`pyorbbecsdk2`的发行名与`import pyorbbecsdk`模块名不同，二者都记录。Select the wrapper branch by its supported model and firmware. For v2, record the `pyorbbecsdk2` distribution and run `import pyorbbecsdk` with the project interpreter. Check the [official platform list](../../upstream/pyorbbecsdk/README.md#supported-platforms) and [wheel tag checks](platform-installation.md#python-wheel-compatibility) for the selected version.

- 已有工程沿用其解释器和锁定依赖；确需安装时用选定解释器的`-m pip`安装匹配版本，新建隔离环境用于新部署或独立安装验证。精简Linux的新环境先检查[依赖构建头文件](platform-installation.md#linux-evdev-build-prerequisites)：若依赖解析包含evdev源码，需要Linux输入头文件、编译器和匹配Python开发头文件，先补齐再安装，避免整轮pip下载后才遇到已知缺项。不覆盖原环境，也不用已装环境当干净安装证据。

<a id="python-virtual-environment"></a>

### Python 相机虚拟环境与安装 / Python camera virtual environment installation

已有工程使用其锁定的解释器和依赖。新工程用匹配该 wheel 的解释器执行 `python -m venv .venv`，随后用该环境的 Python 执行 `-m pip install` 并核对 `import pyorbbecsdk`。Linux/macOS 的解释器为 `.venv/bin/python`，Windows 为 `.venv\Scripts\python.exe`。发行包名、wheel 标签和安装后验证见[绑定与依赖](#python-binding)。

Use the project's existing interpreter and dependency lock, or create a `venv` for a new project. Install the compatible package using the environment's Python, then check `sys.executable` and `import pyorbbecsdk` with that interpreter. [Upstream virtual environment installation guide](../../upstream/pyorbbecsdk/docs/source/2_installation/virtual_environment_guide.html#quick-start) · [Same guide source / 同版指南源码](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/virtual_environment_guide.md.txt#quick-start)

### 系统与构建依赖 / System and build dependencies

- Linux 上 USB 相机可见但 SDK 打不开，按[设备节点与官方 udev 规则](#linux-usb-permissions)检查实际运行用户的权限。
- C++：`find_package(OrbbecSDK REQUIRED)`（见复用 [C++ CMakeLists](../../examples/reused/cpp/CMakeLists.txt)），`OrbbecSDK_DIR` 指向目标版本；编译后执行目标相机任务，运行时库路径按上述版本诊断条件核对。
- ROS 2：apt deb 与源码可能是不同版本，不混用默认参数表；源码构建入口见 [ros2.md](../ros2.md)。

Python源码构建的固定脚本、CMake到wheel的分工、清理范围与离线条件见[Python构建指引](python-build.md)。`setup_env.py`默认会进行系统设置；其`--check`只检查部分文件存在，不能替代规则/注册内容和相机数据验证。

**输出**：环境记录（OS/架构/所选依赖及可取得的版本）+ 安装日志；需要版本诊断时附实际库路径。

**证据要求**：资料与包检查只读取版本清单、元信息和构建产物；运行程序可直接查询 `pyorbbecsdk.get_version()`（C++ 为 `ob::Version`）。导入原生扩展属于 SDK 执行，但相机功能仍以任务实际数据为准。wrapper 版本与 C++ 库版本分开记录；安装包版本不能冒充运行时版本，缺少这项记录也不要求为普通出流任务另做专项调查。

固定[C++版本接口](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Version.hpp)的`getVersion()`返回整数，规则为`major*10000 + minor*100 + patch`；例如2.10.6对应21006。可分别读取`getMajor()/getMinor()/getPatch()`，不要把整数误作点分字符串。SDK版本号、二进制来源、源码提交和工作树补丁分别记录；版本号相同不证明二进制来自同一提交。

**失败分支**（按实际平台与版本核对，不因现象相似就沿用结论）

- 无匹配 wheel：检查目标发行版本、解释器/ABI、OS/CPU 架构及索引中实际资产，再选择有对应资产的解释器或核对源码构建条件。固定 Python README 声明 3.8–3.14，不代表每个历史发行物都提供所有平台组合；不能把一次缺包写成 Python 3.14 全面不支持。
- 精简系统缺开发头文件/evdev 头文件：安装系统依赖。
- 发行包缺教程 `scripts/env_setup` 目录：使用下方源码/发行包路径对照，检查包根目录及`shared/`中的实际入口。
- macOS：同时检查 CMake 配置、编译日志与最终二进制；退出码不能单独证明构建完成，采集效果另行验证。
- 系统 pip 限制、网络超时与 SDK 问题分开归因。

ROS 2 Pages 的对应正文已补入 [固定安装目录](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/installation.rst)、[构建步骤](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/build_the_package.md) 和 [快速入门](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/3_quickstarts/quickstart.md)。文档提交与驱动提交独立记录，构建时仍核对选定驱动版本。

<a id="dependency-downloads"></a>

## 下载源与依赖范围

新建环境或下载超时时，先区分源码、SDK发行资产、系统包、ROS包和Python包；GitHub/Gitee切换只解决相应源码获取，不会改变APT/PyPI的下载地址。沿用客户有效的源配置和版本约束；根据实际网络选择，不能由用户语言推断网络所在地。中国网络可优先尝试下表的可信国内入口，其他地区优先官方源；目标版本可取得且下载正常时不反复测速或换源。

| 下载对象 | 来源与处理 |
| --- | --- |
| Orbbec ROS 2完整源码 | 官方README明确向中国用户推荐 [Gitee](https://gitee.com/orbbecdeveloper/OrbbecSDK_ROS2)；官方 [GitHub](https://github.com/orbbec/OrbbecSDK_ROS2) 为另一入口。先核对目标branch/tag/commit在所选源存在，再下载；`v2-main`是移动分支。镜像缺少目标提交时回到官方源，不静默降级。此对应关系不自动适用于其他SDK仓库。 |
| SDK二进制、wheel与附加资产 | 使用所选版本的官方发行渠道或官方明确列出的镜像。源码镜像不保证同步Release附件、Git LFS或子模块；检查实际资产，不能仅将GitHub域名替换成Gitee。 |
| Ubuntu与ROS 2的APT包 | 二者是独立软件源，按实际慢速/失败的主机分别处理。国内可按TUNA的 [Ubuntu说明](https://mirrors.tuna.tsinghua.edu.cn/help/ubuntu/) 和 [ROS 2说明](https://mirrors.tuna.tsinghua.edu.cn/help/ros2/)选源。保留目标系统代号、架构和签名配置，Ubuntu与ubuntu-ports按架构选择；Ubuntu 24.04还需检查DEB822的`ubuntu.sources`，不能只改`sources.list`。备份实际修改项，不批量覆盖无关源或关闭签名校验。 |
| Python依赖 | 在项目解释器下按需使用临时索引，例如`python -m pip install -i https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple 'pyorbbecsdk2==<目标版本>'`；先替换版本占位符。默认PyPI可达时沿用；镜像缺版本/wheel时核对原索引与ABI，不自动换版本或改源码构建。优先单次`-i`，避免改用户全局配置。 |

上述Gitee入口见[固定ROS README](../../upstream/OrbbecSDK_ROS2/README_CN.MD)；区域镜像配置依据各镜像站的维护说明（2026-11-17核对），PyPI临时索引见 [TUNA说明](https://mirrors.tuna.tsinghua.edu.cn/help/pypi/)。镜像同步可能滞后，实际版本/资产仍以本次查询为准。

安装前先确认需要哪些包：ROS deb路线查看`apt-cache policy`的候选，并用`apt-get -s install <目标包...>`查看依赖范围；源码路线按所选工作区用rosdep解析。只需相机节点时不默认安装ROS桌面全集；需要RViz、URDF或对应launch依赖时仍安装所需描述/显示包。可比较`--no-install-recommends`的计划，确认任务需要的运行依赖保留后再选用；不能用`--no-deps`掩盖缺项。

长下载保留日志并等待进程完成，不让Agent频繁轮询。只有报错或长时间无进展时，检查一次下载字节/日志变化与进程状态，区分慢速下载、网络中断、包管理锁和解包配置。网络失败时保留错误，使用工具的连接/读超时及有限重试，再按同版本可信备用源恢复；不要重复启动并行APT，也不要在dpkg配置阶段强杀进程。最终用安装退出状态、包状态及原任务运行验证结果；记录来源、安装耗时和失败原因，下载成功不等于相机任务成功。

## Linux Viewer固件文件选择器

Viewer已启动但固件文件选择窗口不出现时，先检查当前桌面会话和该功能所需工具。[固定SDK README的Viewer说明](../../upstream/OrbbecSDK_v2/README.md#32-the-orbbec-viewer)给出Zenity依赖：退出本任务Viewer，在目标Ubuntu环境安装`zenity`（例如`sudo apt-get install zenity`），再从原桌面会话启动Viewer。离线环境需事先备齐对应系统包及其依赖。

验证选择器真实出现、能选择目标文件且正确路径返回Viewer；手输路径只是一种替代输入，不能算选择器已经修复。此检查不执行固件更新，也不证明固件匹配、更新成功或故障恢复；真正维护流程仍按[型号维护指南](maintenance.md)。若工具已存在仍失败，保留启动日志并检查桌面/会话，不能一律归为相机或固件故障。

## SDK源码与发行包的安装入口

[源码构建指南](../../upstream/OrbbecSDK_v2/docs/tutorial/building_orbbec_sdk.md)与[发行包开发指南](../../upstream/OrbbecSDK_v2/docs/tutorial/installation_and_development_guide.md)描述不同目录树。后者链接仍指向`OrbbecSDK-dev/releases`，下载时应先按固定README与所需正式版本核对发布仓库、OS/CPU架构和完整资产名，不能仅凭旧链接或文件名前缀替应用选择版本。记录SDK源提交和发行版本，两者不自动相等。

源码路线先准备该版本工具链、实际构建选项与依赖，再用独立build目录配置/编译。固定教程的Windows条件为Windows 10+、VS2017+/MSVC v141、CMake3.15+；Linux原生列Ubuntu18.04+/GCC7.4/CMake3.15+，另提供Docker路线。这些是该教程的条件，不能直接推导WSL2设备透传或任意macOS/Jetson发行包可用。输出目录以实际CMake配置和产物为准。

发行包的`setup.sh`可能联网安装依赖并修改系统；先读实际脚本及目录，不在源码树或不同包中猜同名入口。树外工程用包提供的CMake配置定位 `ob::OrbbecSDK`，核对实际导入库与运行时扩展目录；Windows DLL、Linux共享库和对应extensions应来自同一发行物。独立编译、`--help`与真实采集是三类证据，编译成功不自动计为采流通过。

### 源码目录与发行包目录对照

固定SDK提交`f5d59930ccb9a189f200e58fba4e2ae42664792d`的[安装规则](../../upstream/OrbbecSDK_v2/scripts/CMakeLists.txt)与[根CMake](../../upstream/OrbbecSDK_v2/CMakeLists.txt)会重新布置文件。以下为这些规则生成的布局，实际下载包仍须逐项检查，不能因版本号相近就假定齐备。

| 用途 | SDK源码树 | 对应安装/发行树 |
| --- | --- | --- |
| Linux/macOS总设置脚本 | `scripts/env_setup/setup.sh` | 根目录`setup.sh` |
| Linux USB权限规则与脚本 | `scripts/env_setup/99-obsensor-libusb.rules`、`install_udev_rules.sh` | `shared/`下的同名文件 |
| Windows元数据说明与脚本 | `scripts/env_setup/obsensor_metadata_win10.*` | `shared/`下的同名文件 |
| 示例源文件 | `examples/` | `examples/src/`，仅安装示例源码的构建提供 |
| 发行包示例构建入口 | `examples/publish_files/build_examples.ps1`或对应shell文件 | 根目录`build_examples.ps1`或`build_examples.sh` |
| SDK CMake配置及公开头文件 | 构建/安装时导出和生成 | `lib/OrbbecSDKConfig.cmake`、`include/libobsensor/`，含生成的`h/Export.h` |

因此，发行包没有`<SDK_ROOT>/scripts/env_setup`时，不必重新下载源码或创建空目录。先检查根目录`setup.sh`和`shared/`；需要USB权限设置时，选择该包真实存在的`shared/install_udev_rules.sh`。完整源码树则选`scripts/env_setup/install_udev_rules.sh`。两者都要求同目录的规则文件；[脚本](../../upstream/OrbbecSDK_v2/scripts/env_setup/install_udev_rules.sh)会复制到系统udev目录并reload/trigger，按目标主机与权限范围执行。容器内没有udev服务时不能用容器脚本退出码代替宿主权限配置。

总入口[setup.sh](../../upstream/OrbbecSDK_v2/scripts/env_setup/setup.sh)按自身所在目录寻找`examples/`和`shared/`。直接在源码的`scripts/env_setup`中执行它，可能跳过这两项而最终正常退出；脚本存在不等于其所需布局成立。只需USB权限时，直接使用上面的规则安装入口；确需编译示例再选择完整发行树的构建入口。macOS总入口还会移除所匹配文件的quarantine属性，不将它当作默认只读检查。

<a id="linux-usb-permissions"></a>
### Linux USB 设备权限与官方 udev 规则 / Linux USB access denied and udev rules

适用于 Ubuntu、Jetson 等 Linux 上通过 USB 访问 Orbbec 设备的 SDK、Python、Viewer 和 ROS 工程。OS 已枚举设备，同时 SDK 报 `LIBUSB_ERROR_ACCESS`、`OB_USB_STATUS_ACCESS` 或 `Access denied` 时，先查 udev。若只有 `usbEnumerator openUsbDevice failed`、序列号为空或 SDK 找不到设备，用同次 SDK 日志和节点权限确认是否属于这一分支。

1. 用 `lsusb` 或 USB sysfs 将目标的 VID/PID、序列号对应到当前 `/dev/bus/usb/BBB/DDD`。在实际采集程序的用户与运行环境中，用 `id`、`stat` 和 `test -r "$node" && test -w "$node"` 检查节点权限。服务、容器或远程启动时以真实进程的身份及设备映射为准。容器同时核对管理实体设备的宿主规则和容器里的设备透传。WSL2 在 USB 透传后的 Linux 来宾内核对。
2. 节点权限不足时，检查系统 udev 规则目录（如 `/etc/udev/rules.d`）、规则是否匹配当前 VID/PID、应用后节点权限是否正确。先读仓库随附的[官方安装教程](../../upstream/OrbbecSDK_v2/README.md)、[规则](../../upstream/OrbbecSDK_v2/scripts/env_setup/99-obsensor-libusb.rules)和[脚本](../../upstream/OrbbecSDK_v2/scripts/env_setup/install_udev_rules.sh)，用项目选用的官方包中实际存在且匹配设备的规则。源码树与发行包入口见[目录对照](#源码目录与发行包目录对照)。ROS 包也可查仓库随附的对应 wrapper README。
3. 在已有的主机配置授权内安装或修正规则，重新加载并让目标设备重新触发事件或重新枚举。先阅读所用脚本并核对重触发范围。然后按序列号重新找当前节点，核对原用户的读写权限，用同一程序、SDK、相机与采集配置重试，保存并读回实际帧。缺少系统授权时，报告具体节点、实际权限、匹配的官方脚本及管理员操作后需重跑的命令。若节点已有读写权限但 SDK 仍打不开，继续根据实际报错核对占用、运行环境或 SDK 兼容性。

On Linux, map the camera to its current USB device node and check access as the capture process. On an access error, use the bundled official installation guide to find the matching udev rule. Verify the rule on the Linux system that owns the node and apply or refresh it within the authorized host scope. Rerun the same capture as the original user and read back a real frame. For a container, also check device passthrough and the runtime identity.

### 编译示例与依赖安装分开

固定[Linux脚本](../../upstream/OrbbecSDK_v2/examples/publish_files/build_examples.sh)和[macOS脚本](../../upstream/OrbbecSDK_v2/examples/publish_files/build_examples_macos.sh)会尝试安装依赖、执行CMake/make、删除`build`目录，最后打印成功；中间构建错误没有逐步中止处理。需要保留诊断或依赖已经就绪时，直接在独立新目录配置完整发行包的`examples/`，按每一步的返回结果继续：

```bash
# SDK_ROOT为完整发行包根目录；APP_BUILD为本任务独占的新目录。
cmake -S "$SDK_ROOT/examples" -B "$APP_BUILD" \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$SDK_ROOT"
# 仅在配置成功后执行；并行度按目标主机剩余资源选择。
cmake --build "$APP_BUILD" --config Release --parallel 2
# 仅在编译成功且确认安装目录属于本任务后执行。
cmake --install "$APP_BUILD" --config Release
```

安装步骤会写入选定SDK目录，原SDK有其他使用者时采用完整独立副本。依赖按实际目标选择：只链接公开SDK接口不自动需要OpenCV；复制带GUI的QuickStart则需要完整示例辅助库及OpenCV，见[树外工程](../cpp-python.md#cpp-sdk-linking)。发行包示例总CMake与客户应用的输出目录可不同，检查实际目标产物，不假定所有程序都在`build/bin/`。

若遇CMake未找到`OrbbecSDKConfig.cmake`，定位当前发行包内真实配置文件，令`OrbbecSDK_DIR`指向**文件所在目录**，而不是头文件、DLL或任意`lib`目录。SDK安装规则通常导出到`lib/`，但实际解压或二次打包可能改变根路径。配置引用的库、公开头文件和生成的`Export.h`需一并保留；不能用手写空头文件或其他SDK版本的库补齐。

## Windows帧元数据注册

固定SDK包含 [obsensor_metadata_win10.ps1](../../upstream/OrbbecSDK_v2/scripts/env_setup/obsensor_metadata_win10.ps1)。脚本需要管理员身份；`-op install`处理当前已连接的Orbbec设备，`install_all`涉及曾连接设备，`remove/remove_all`分别对应移除范围。仅在目标系统确实需要帧元数据注册且任务已明确授权时执行对应范围，记录变更与恢复方法；不默认选择all。注册键存在不证明帧已经含所需metadata，仍须在目标SDK帧中查询字段支持性并读取实际值。
