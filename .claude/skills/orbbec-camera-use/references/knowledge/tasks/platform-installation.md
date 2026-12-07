# 按平台安装与核对

本指南由[环境指引](environment.md)按需加载。先沿用项目选定的 C++ SDK、Python wrapper 或 ROS 2 wrapper，再选平台；C++/Python 写的 ROS 节点仍按 ROS 2 集成。这里只完成环境和安装核对，相机数据验收另走[采集任务](capture.md)。

需要下载依赖时先按[下载源与依赖范围](environment.md#dependency-downloads)区分源码、APT和PyPI；区域镜像只改变来源，保留目标版本、架构、ABI与完整性检查。

## 先固定目标组合

记录 OS 版本、CPU 架构、进程架构、SDK/wrapper 目标版本、实际发行包名与校验值；ROS 项目补发行版和工作区，Jetson 补板型、BSP/L4T、内核及连接方式。已有环境与新建环境分开，源提交与发行版本分别记录。固件和型号支持见[版本对照](../product-compatibility.md)。

| 平台 | 固定公开资料提供的路线 | 需要单独核对 |
|---|---|---|
| Windows 原生 | SDK README 列 Windows 10+ x86/x64；Python 安装页列 Windows 10+ x64 | Python 的声明不能由 SDK 的 x86 支持推导；预编译包、编译工具链、DLL 与扩展架构一致 |
| WSL2 Linux | 在来宾 Linux 中采用匹配发行版的 SDK/Python/ROS 2 安装步骤；USB 先完成透传 | Windows 与来宾是两个环境，Windows DLL/wheel 不可作为 Linux 包；透传不是原生 USB 性能证明 |
| macOS | SDK/Python 资料列 M2、macOS 13.2 测试条件 | 核对目标系统、解释器和 dylib 架构；固定 ROS 教程面向 Ubuntu，不能据此承诺 macOS 原生 wrapper 可直接安装 |
| Jetson Linux ARM64 | SDK/Python 资料列指定 Jetson 平台；SDK 有 ARM64 发行包路线 | BSP、内核、用户态依赖和相机接口分别匹配；CPU 同为 ARM64 不能证明任意载板、容器或 GMSL 驱动可用 |

平台声明来源：[SDK README](../../upstream/OrbbecSDK_v2/README.md)、[Python 安装页](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/install_the_package.md.txt)、[ROS 安装正文](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/build_the_package.md)。这些是固定来源声明，不是本包在每个平台的安装通过记录。

<a id="python-wheel-compatibility"></a>
<a id="python-包与解释器"></a>

## Python 包与解释器 / Python interpreter and wheel compatibility

先按[型号、固件和 wrapper 分支](environment.md#sdk-firmware-compatibility)选发行包。适用 v2 的相机使用 `pyorbbecsdk2`，导入名为 `pyorbbecsdk`。Only select the v2 distribution once the selected branch supports the camera and firmware. Match the wheel to the host and interpreter next.

1. 已有工程先核对并沿用其解释器和锁定依赖，无需为使用Skill重装SDK。以下安装步骤用于确需新建或迁移环境时：确认解释器实际存在及路径，按目标版本创建项目隔离环境。Windows 可用 `python -m venv .venv`，Linux/macOS 用选定的 `python3 -m venv .venv`；创建前检查同名目录，保留已有环境。后续使用该环境解释器的绝对路径或明确激活环境，调用 `python -m pip`，避免裸 `pip` 指向另一个解释器。
2. 在该解释器下查看 `python --version`、`python -m pip --version` 和 `python -m pip debug --verbose`，核对 wheel 的 Python/ABI/平台标签与发行版本。pip debug 用于人工诊断，输出不是稳定机器接口。[pip debug 官方说明](https://pip.pypa.io/en/stable/cli/pip_debug/)（核对日期 2026-11-11）。
3. 记录选定发行包及版本、安装命令、资产和依赖解析结果。缺 wheel 时先区分索引/网络不可达、版本不存在和标签不匹配，不自动切换到源码编译或更换项目解释器。
4. 安装后用 `python -m pip show -f <发行名>`（v2 为 `pyorbbecsdk2`）和 `python -m pip check` 核对元信息和依赖；这两项不证明原生扩展能加载。Use the project interpreter to capture the actual import error separately. SDK执行已获准时，通过项目实际导入和相机数据验证安装，记录可直接取得的SDK版本；加载路径只在[版本/库冲突诊断](environment.md#sdk-source-selection)需要时专项核对。运行时失败保留原错误，分别记录发行包和SDK版本。

固定安装页和 README 声明 Python 3.8–3.14；同快照的[旧 Environment 页](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/Environment.md.txt)仍写 3.6.9+。具体版本以目标发行物和实际构建要求核对，不据旧页选 3.6，也不据新页断言历史版本提供 3.14 wheel。

新建项目时，先用目标机已有的解释器匹配同一发行版的 wheel 文件名，同时核对 Python、ABI、CPU 架构和最低系统版本。macOS 用 `sw_vers -productVersion` 查系统版本，用候选解释器运行 `python -c "import platform; print(platform.machine())"` 查解释器架构。例如 `macosx_26_0_arm64` 要求 macOS 26 或以上，即使 CPU 和 Python 版本匹配也一样。若当前解释器没有匹配 wheel，先核对其他已安装解释器，再选定项目环境。可用候选解释器[仅下载 wheel](#下载失败与哈希不匹配)来确认兼容性并复用下载结果。

For a new project, match the release wheel against the target interpreter's Python and ABI tags, CPU architecture and OS version. On macOS, read the OS with `sw_vers -productVersion` and the interpreter architecture with `python -c "import platform; print(platform.machine())"`. A `macosx_26_0_arm64` wheel requires macOS 26 or later. If the current interpreter has no compatible wheel, check the other interpreters already installed before creating the venv. Use a [binary-only download](#下载失败与哈希不匹配) from the selected interpreter to confirm compatibility and reuse the wheel.

源码构建分别参考[传统 CMake 指南](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/build_the_package.md.txt)和[UV 指南](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/build_with_uv.md.txt)。本包保留了同一固定提交的教程和对应构建脚本。入口、实际参数、清理/离线边界及wheel检查见[Python构建指引](python-build.md)。仍需匹配的完整源码、SDK二进制和依赖，不直接把参考快照当作完整构建工作区。教程中的示例解释器路径也应替换为实际环境。

固定版本优先查对应 Release 的资产表，并和工程解释器的 wheel 标签匹配。以 [pyorbbecsdk2 2.1.3 发行文件](../../upstream/github-history/pyorbbecsdk/releases/v2.1.3.md#附件--release-assets)为例，macOS 的 CPython 3.10 资产为 `arm64`，3.11 和 3.12 有 `universal2`。再单独核对相机型号支持。只有需要确认某个在线索引当前可下载时，才查询该索引的对应版本与文件。

For a pinned version, match the captured release assets against the project interpreter's wheel tags. The listed 2.1.3 macOS wheel for CPython 3.10 uses `arm64`, while the 3.11 and 3.12 wheels use `universal2`. On an Intel Mac, check which `universal2` assets match the interpreter, then verify native import. The README's M2 test baseline describes the release's documented test coverage. Confirm camera model support separately. Check the package index when current availability matters.

例如 Intel Mac 上，先核对所选解释器与该版本是否有匹配的 `universal2` 文件，再验证实际导入。README 的 M2 测试记录只描述该测试组合。wheel 标签兼容仍需核对原生扩展及相机型号支持。

<a id="native-windows-python-bootstrap"></a>

### Windows 找不到 Python / Python is missing on native Windows

在相机所在的 Windows PowerShell 中用 `Get-Command python,py -ErrorAction SilentlyContinue` 检查入口，再用实际解释器的 `-VV` 核对能否启动。`PATH` 中没有命令时，查客户工程配置的解释器或已有虚拟环境。全新项目缺解释器且允许准备依赖时，先按 SDK wheel 的 CPython 与架构标签准备匹配的解释器。只允许工程内安装的 SSH 或 CI 会话可直接用下面的项目内路径。允许用户安装的桌面环境也可使用用户提供的安装包或 Python 官方安装器。

On native Windows, check the command and the project's configured interpreter by full path. If the target still needs Python and the task allows dependency setup, choose a version and architecture matching the wrapper wheel. For SSH/CI, use a compatible local package or project-local runtime. Create the project venv, install the wrapper with the selected environment, and verify with a real frame. [Wrapper virtual-environment instructions](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/virtual_environment_guide.md.txt)

<a id="windows-python-install-storage"></a>

#### 安装目标与临时目录 / Install destination and temporary directories

下载或解压前用 `Get-PSDrive -PSProvider FileSystem` 查看可用空间，核对项目和 `$env:TEMP`、`$env:TMP` 实际所在的盘。需要更换工作盘时，先选有空间且已获授权的目录。把解释器、虚拟环境、下载和产物放在那里。在同一个 PowerShell 安装进程中，将 `TEMP`、`TMP` 和所用工具的下载缓存（例如 `PIP_CACHE_DIR`、`UV_CACHE_DIR`）也指向该目录下已创建的子目录，再启动下载、解压和 pip。出现写入失败时，核对失败文件的实际路径，确认原下载或输出完整后再复用。

Before downloading or extracting files, check the free space for the project destination and the drives holding `TEMP` and `TMP`. When moving a project-local setup to another authorized drive, put its runtime, venv, downloads and outputs there. In the PowerShell installation process, set `TEMP`, `TMP` and the active package tool's cache to existing subdirectories on that drive before starting child processes. After a write failure, check the reported path and verify any partial download or output before reusing it.

使用 **uv** 时，选用用户提供或 Astral 发布的独立可执行文件，匹配目标 Windows 架构。 在当前 PowerShell 进程中把 `UV_PYTHON_INSTALL_DIR` 和 `UV_CACHE_DIR` 指向项目内目录。用 `uv python install <版本> --no-bin --no-registry` 准备 Python，用相同版本的 `uv python find --managed-python <版本>` 取得完整路径，再用 `uv venv --python <完整路径> .venv` 建环境。Install the matching wheel into that venv with `uv pip install --python .venv/Scripts/python.exe` and use the venv interpreter for capture. 用 `.venv/Scripts/python.exe -VV` 和实际导入检查环境。[独立 uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/) · [uv Python installation](https://docs.astral.sh/uv/reference/cli/#uv-python-install)

若是无人值守 Windows 工位，系统没有可用解释器，且用户安装器在当前会话中无法完成，可用 Python 官方提供的 NuGet 包，在工程工具目录展开匹配架构、匹配 wheel 的 CPython。已有 NuGet CLI 时，64 位标准 CPython 可用 `nuget install python -Version <已发布的匹配版本> -ExcludeVersion -OutputDirectory .tools`。用 `.tools\python\tools\python.exe -VV` 验证，再以该解释器建立项目环境。使用 NuGet 公共源列出的版本与包地址。[Python 官方 Windows 安装说明](https://docs.python.org/3/using/windows.html#the-nuget-org-packages)

For unattended Windows setup when the standard installer cannot finish, CPython publishes project-local NuGet packages for build systems. Select the published version and architecture that match the wrapper wheel, then run the extracted interpreter by full path. The capture and readback steps stay the same. [NuGet package discovery and download](https://learn.microsoft.com/en-us/nuget/api/package-base-address-resource)

在只允许项目内安装的 SSH／CI 会话，可以直接选这个方式。MSI 报 1314 或回滚后先确认目标目录是否实际产生可执行的 Python。没有 NuGet CLI 时，也可从官方源取得普通 x64 CPython 的 `.nupkg` 并以 ZIP 解压。在项目根目录执行，`$version` 采用公开版本列表中与所选 wheel 匹配的版本。If NuGet CLI is absent, download the published package as a ZIP and extract its interpreter locally. A company-provided copy of the same package can be extracted directly. [CPython x64 package versions](https://api.nuget.org/v3-flatcontainer/python/index.json)

```powershell
$packageUri = "https://api.nuget.org/v3-flatcontainer/python/$version/python.$version.nupkg"
Invoke-WebRequest -UseBasicParsing -Uri $packageUri -OutFile cpython.zip
Expand-Archive -LiteralPath cpython.zip -DestinationPath .tools/cpython
& ./.tools/cpython/tools/python.exe -VV
& ./.tools/cpython/tools/python.exe -m venv .venv
```

### 下载失败与哈希不匹配

先记录失败的是哪个依赖、精确版本/文件名、实际索引、预期与收到的哈希，以及下载、解析或构建中的具体阶段。日志用于交付时去掉账号及令牌。下载OpenCV失败而后续报缺NumPy，首先说明依赖安装未完成，不能直接归为相机SDK或设备故障；安装命令失败后先修复安装，再从原工程入口继续。

镜像缺少可选校验文件时，先核对官方版本元数据或直接采用已确认的公版来源。记录下载来源和本地摘要。项目若已要求特定摘要或签名，仍按该要求验证。 / If a mirror omits an optional checksum file, check the official release metadata or download from the verified distribution source. Record the origin and local digest. Apply any checksum or signature required by the project.

哈希不匹配时保留原文件与错误，核对预期哈希对应的版本、平台及具体资产。对已确认的同一来源、同一文件，在新任务目录单次重新下载，可用pip的`--no-cache-dir`避开本次缓存；它不禁用哈希检查，也不应变成全局默认。重新下载后按可信发布记录或项目锁定文件核对，仍不匹配则停止使用该文件，不把收到的哈希直接写回预期值、不关闭校验来继续安装。不同平台wheel通常是不同资产，不能共用另一个文件的哈希。

只需排查目标wheel下载时，可对精确包版本使用`pip download`的`--only-binary=:all:`与`--no-deps`，将产物保存到新目录；这一步不安装依赖、不证明完整环境可用，无匹配wheel时也不悄悄改为源码构建。原项目要求的全量安装随后单独完成，并用`pip check`及原任务检查；下载成功不能替代它。若使用`--require-hashes`，直接与传递依赖都要固定版本并提供匹配资产哈希。工具语义见[离线来源说明](../../upstream/official-guides/known-public-fixes/python-download-integrity.md)。

### 图形依赖与无界面消费

`import cv2`报`libGL.so.1`缺失属于当前OpenCV发行物的系统动态库依赖，还没进入相机开流。按目标发行版包索引确认提供该库的包，再在客户项目的安装说明中明确依赖；`pip check`不检查所有系统共享库。需要窗口显示时，还需核对实际桌面/显示会话；SSH下无窗口不能用“代码跑着”替代显示成功。

客户只需保存/处理数据时可选择与其依赖约束一致的无界面路线，遵守[单一cv2提供者](python-build.md#opencv发行包覆盖同一个cv2模块)。不要直接混装desktop/headless包或用`--no-deps`掩盖冲突。最小SDK core/相机接口环境只证明这一范围，不宣称完整GUI、LeRobot训练依赖或所有extras均已安装。

<a id="linux-evdev-build-prerequisites"></a>

### Linux的evdev开发头文件与依赖

精简Linux安装新Python环境时，如果目标版本的依赖解析包含evdev源码，安装前先检查`linux/input.h`、`linux/input-event-codes.h`、编译器及匹配解释器的Python开发头文件；缺项先补齐。无需等整轮pip下载/构建失败才查这些已知前提。已有安装日志报上述文件缺失时，也按同一路径处理；不要误判为`pyorbbecsdk`原生绑定缺包。evdev默认在`/usr/include/linux`查找两个Linux输入头文件。Ubuntu 24.04 arm64的`linux-libc-dev`文件清单包含它们。来源：[evdev安装说明](https://python-evdev.readthedocs.io/en/stable/install.html)、[Ubuntu包文件清单](https://packages.ubuntu.com/noble/arm64/linux-libc-dev/filelist)（2026-11-12核对）。

Ubuntu 24.04默认Python 3.12路线可准备以下系统开发与运行依赖；这是一组依赖组合，不是每个任务的最小依赖集。先核对目标系统的软件源、安装权限和已有包，再执行：

```bash
sudo apt-get install -y --no-install-recommends \
  build-essential python3-dev linux-libc-dev \
  libgl1 libglib2.0-0 libgomp1 libusb-1.0-0 libudev1
```

安装后用`dpkg-query -L linux-libc-dev`核对头文件，并在原项目虚拟环境用`python -m pip`重试**原选定版本**的安装和`pip check`。采用非系统默认解释器时，`python3-dev`未必匹配它；检查该解释器的开发文件来源，不随意混接另一版本的`Python.h`。其他发行版和架构按实际包名与ABI准备，不能照搬整个清单。

需要验证首次安装是否改善时，将原顺序和预检顺序分别放在同一基础镜像的独立初始环境，使用相同的解释器、wheel、依赖约束及索引条件。保留依赖解析是否选中 evdev 源码、首次 pip 命令结果、失败日志与是否重试；头文件和 `pip check` 只核对安装。若后续获准复验原采集任务，另按原任务口径记录首次有效帧时间和真实数据，沿用其余验收条件。

容器内的`uname -r`来自宿主，盲目安装`linux-headers-$(uname -r)`可能在容器软件源中找不到包。先依据实际缺失文件及目标编译环境处理；交叉编译使用目标sysroot，不把宿主头文件混入目标产物。没有wheel与缺evdev头文件是两个分支，安装成功也不能代替随后单独检查原生库与相机数据。

### setup_env.py路径被导入日志干扰

不要把`import pyorbbecsdk`的整段stdout直接拼进shell路径。原生导入可能输出`load extensions from ...`等日志，未引用的命令替换会将它拆成多个参数，甚至尝试执行名为`load`的文件；导入还会加载SDK，查安装位置并不需要这一步。

1. 使用同一虚拟环境的`python -m pip show -f pyorbbecsdk2`查看安装位置与文件清单，查找`pyorbbecsdk/shared/setup_env.py`，核对实际绝对路径及同目录规则/PowerShell文件。需要程序化定位时，可用标准库`importlib.metadata.distribution("pyorbbecsdk2").files`及`locate_file()`读取发行元信息，不导入原生模块，见[Python说明](https://docs.python.org/3.12/library/importlib.metadata.html)。
2. 已安装包确有脚本时，将核对后的绝对路径作为单个、带引号的参数传给目标解释器。不要用最后一行日志、“load”后面的字符串或全局Python路径猜测它。
3. 包内没有该文件时，检查匹配版本的完整官方源码；[安装页](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/install_the_package.md.txt)另提供仓库根目录的`python scripts/env_setup/setup_env.py`路径。需要同目录支持文件，不单独从另一个版本复制脚本。

默认调用会更改系统配置并可能请求权限；Windows还涉及注册范围，按[环境指引](environment.md#windows帧元数据注册)选择。`--check`只检查脚本实现中指定的文件存在，不能当成权限、注册内容或数据已经有效。路径定位、执行配置和运行SDK分别记录。

## Windows 原生

先看客户工程要运行在哪里。只要求在 Windows 电脑上使用 ROS 2、且现有工程允许 Linux 环境时，可走 [WSL2 与 USB](#wsl2-与-usb)。工程要求 Windows 原生进程时，按其接口选择依赖。已有 launch 明确调用 `orbbec_camera` 时需要兼容的 ROS 2 节点；从空工程用公版 SDK 接入并向 ROS 2 发布图像时，可以在应用中实现发布。两条路线都要在实际订阅端验帧。使用客户已有的匹配版本或下载对应公版发行物，Skill 中的源码摘录用于查阅。

For a Windows host, use WSL2 when the project permits a Linux runtime. For a native process, follow the application's interface. A launch file that calls `orbbec_camera` needs that node. A new application can publish SDK frames through ROS 2 directly. Check the images received by the subscriber.

1. C++ 优先按目标发行物选择官方安装包或源码构建。安装包先检查真实目录和公开头文件/CMake 配置；源码路线核对 VS/MSVC、Windows SDK、CMake 和所选架构，详见[SDK 源码构建说明](../../upstream/OrbbecSDK_v2/docs/tutorial/building_orbbec_sdk.md)。工具链已安装而包装脚本未找到时，检查脚本发现结果和 CMake 生成器，不把它直接归为缺少编译器。
2. 用独立构建目录编译应用，核对实际 `.exe`、所需 DLL 与 extensions。确认加载的是选定发行物，避免从其他 SDK 目录或全局 PATH 拼出混合版本。依赖缺失与系统阻止运行分别保留具体错误，不默认关闭系统保护或替换底层库。
3. Python 用上面的解释器/wheel 流程，核对匹配的 Visual C++ 运行时。设备元数据确有需要时按[注册范围说明](environment.md#windows帧元数据注册)处理；注册与实际帧字段读取分别验收。
4. 交互预览在目标桌面会话中检查可见窗口和更新画面；构建退出 0、后台进程存在、文件生成分别只是对应阶段证据。ROS 2 的 Linux apt 步骤不在 Windows PowerShell 中执行；项目选择 WSL2 时见下文的 USB 透传步骤。
5. 原生 ROS 2 项目先在同一 PowerShell 加载其 underlay 和 overlay，执行 `ros2 pkg prefix orbbec_camera` 与 `ros2 pkg prefix orbbec_camera_msgs`。若缺包，先定位适用于该版本的 Windows 驱动包或已有移植工作区。固定版本的构建脚本用 `uname/getconf` 选择 SDK，驱动源码使用 POSIX 共享内存及进程间互斥；直接对该源码运行 MSVC 构建需要处理这些依赖。来源见 [wrapper CMake](../../upstream/OrbbecSDK_ROS2/orbbec_camera/CMakeLists.txt) 和 [驱动实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp)。

已有 Windows ROS 2 underlay 时，可以在已加载 MSVC x64 工具链和 ROS 环境的终端，先对完整 wrapper 工作区运行 `colcon build --merge-install --packages-select orbbec_camera_msgs orbbec_description --cmake-args -DBUILD_TESTING=OFF`。加载生成的 overlay 后，检查 `DeviceInfo` 能否序列化并读回，再单独配置 `orbbec_camera`。若 CMake 首个必需组件报错为 `cv_bridge`，核对与本机 ROS 发行版和架构匹配的开发包及其 CMake 前缀。若 ament 调用解释器推导安装目录时报告 `Access violation`，先用同一解释器检查 `sysconfig.get_path("purelib")`。本机前缀下的相对路径确认是 `Lib/site-packages` 时，可给该次构建传 `-DPYTHON_INSTALL_DIR=Lib/site-packages`。

For native Windows ROS 2, build the message and description packages in the loaded MSVC/ROS environment, source the resulting overlay, then configure the camera driver separately. A successful message round trip validates generated types. Camera acceptance requires fresh frames from the actual driver.

对公版 wrapper 2.10.7，若 CMake 已找到 ROS 和 OpenCV 依赖，接着输出空的 `ORRBEC Machine`、`ORRBEC Machine Bits` 并在 `elseif` 报 `Unknown arguments specified`，故障位于 wrapper 的平台选择。其 x64 SDK 目录随附 Linux 的 `libOrbbecSDK.so`。此时先查项目是否已有匹配 Jazzy/MSVC 的 Windows 驱动包或移植工程，再安排相机试流。仅填入 x64 仍会选到 Linux 库，驱动还使用 POSIX 进程间同步。[平台选择及 SDK 链接](../../upstream/OrbbecSDK_ROS2/orbbec_camera/CMakeLists.txt) · [驱动同步实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp)

With wrapper 2.10.7, empty machine fields followed by a CMake `elseif` error identify the platform-selection step. The bundled x64 SDK is a Linux shared library. For a native Windows application, locate a driver build that uses the Windows SDK and supports the driver's process synchronization before testing capture.

### 启动阶段加载了错误的 Visual C++ 运行库

程序尚未打开设备便崩溃或提示入口点/运行库问题时，先核对实际加载模块，不直接归因相机无数据。安装了兼容VC++运行时，也不能证明进程实际用了它：应用目录中的旧`MSVCP140*.dll`/`VCRUNTIME140*.dll`可能先被选中；具体搜索还受加载方式、manifest和已加载模块影响，见[Windows DLL查找规则](../../upstream/official-guides/known-public-fixes/windows-dll-selection.md)。

1. 保存目标EXE、相关DLL和报错，记录进程位数、编译工具链、文件版本/哈希与故障阶段。仅有同名文件或PATH中存在目录不是加载证据。对本任务存活进程，可在匹配位数的PowerShell用`(Get-Process -Id <本任务PID>).Modules`查看模块完整路径和版本；进程已退出时查看其崩溃记录或已保存的模块信息，不凭另一个程序的模块表推断。
2. 对比应用目录实际选中的CRT与该程序/SDK所需运行时。如果确认是本地旧副本覆盖兼容运行库，在应用的独立副本中备份原文件及哈希，只将已确认冲突的本地CRT移出该副本的搜索目录；不要批量删除所有DLL、替换系统目录DLL或改变全局搜索策略。副本仍需携带正确SDK、配置与extensions。
3. 用相同入口和参数重新启动，核对进程实际加载的CRT、SDK及其依赖路径/版本；仍然加载旧副本时检查进程启动目录、旁置依赖与显式加载路径，不能仅重装运行时后报修复。若确实缺少兼容运行时，按该程序工具链与架构准备官方可再发行组件，不从另一台机器随意拷贝DLL。
4. 通过启动后继续执行客户原任务，核对所需流、独立数据读回、退出与再次启动。仅消除启动崩溃不算采集完成。保留副本改动清单，撤回时恢复原文件及路径并再次核对哈希；原安装与系统运行库不因诊断副本试验而改变。

该分支处理本地部署选择，不改变SDK功能或扩大平台支持。应用控制阻止EXE/DLL加载时另查对应策略记录和该发行物的签名/信任；不把它当作CRT不兼容，也不默认关闭客户安全策略。

### EXE或DLL被Windows应用控制阻止

程序尚未启动或原生模块尚未加载时，先核对失败时刻、精确文件路径/SHA、签名和策略事件。可只读查询`Microsoft-Windows-CodeIntegrity/Operational`日志，将事件关联到本次失败文件；例如PowerShell的`Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-CodeIntegrity/Operational'; Id=3033,3076,3077,3089} -MaxEvents 30`。读取权限不足时保留该限制，不凭“没有日志”判定没有拦截。

按[微软事件定义](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/operations/event-id-explanations)，3077表示执行策略实际阻止，3076是审计模式下本会阻止，3089提供可关联的签名信息；3033单独出现不能确认是App Control策略。结合ActivityID、文件与时间判断，不把加载拦截计为相机无帧。优先取得满足客户信任策略的发行物，或在允许的独立开发环境构建并核对实际加载；不把全局关闭SAC当成相机安装默认步骤。源码构建能用也不证明原EXE已修好，发布物信任与后续取流分别验收。

### 已装Build Tools但脚本仍找不到编译器

先区分“查询漏掉已安装产品”和“实际缺C++工具/Windows SDK”。微软说明`vswhere`的默认产品范围不包含独立Build Tools，查询应包含`-products '*'`；再用`-requires`检查所需C++组件。下面以**VS 2022/x64**为例，其他已安装版本使用对应范围，不能只改生成器名字：

```powershell
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path -LiteralPath $vswhere)) { throw '未找到 Visual Studio Installer 的 vswhere.exe' }
& $vswhere -products '*' -version '[17.0,18.0)' `
  -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -format json
```

检查返回的安装路径、版本及所需Windows SDK组件；空结果时先处理缺失组件或版本范围。VS 2022生成器要求CMake至少3.21，`cmake --help`列出生成器只说明CMake认识该生成器，不证明本机已装对应编译工具。来源：[微软FAQ](https://github.com/microsoft/vswhere/wiki/FAQ)、[微软VC查询说明](https://github.com/microsoft/vswhere/wiki/Find-VC)、[CMake VS 2022说明](https://cmake.org/cmake/help/v3.28/generator/Visual%20Studio%2017%202022.html)（2026-11-12核对）。

固定SDK的[build_examples.ps1](../../upstream/OrbbecSDK_v2/examples/publish_files/build_examples.ps1)自动查询仍未带`-products`。若上述查询确认VS 2022工具链齐备，可在**完整发行包根目录**显式选择其已有入口：

```powershell
.\build_examples.ps1 -Generator 'Visual Studio 17 2022' -Architecture x64 -Configuration Release
```

该脚本仅接受x64，会删除并重建`examples/build`、安装到SDK目录并清理构建目录，使用本任务独立副本；不在客户已有构建目录中重复运行。客户自己的工程直接使用其CMake入口及同一生成器，详见[树外工程](../cpp-python.md#cpp-sdk-linking)，无需先构建整套官方示例。源码维护者可在版本明确的脚本中补`-products '*'`，但查询修正本身不等于Windows SDK、运行库和应用依赖已经完整。

Python wrapper的[UV PowerShell脚本](../../upstream/pyorbbecsdk/scripts/build_whl/build-whl-uv.ps1)已经带`-products '*'`，不要将SDK示例脚本的问题套到它上面。多个VS实例需要进一步核对所选实例与CMake cache；生成器、目标架构或实例改变时使用新的构建目录。

若客户要求保留默认自动发现流程，可复用[最小查询补丁](../patches/windows-build-tools/include-build-tools.patch)。它仅给SDK示例脚本的`vswhere`查询增加`-products '*'`，保留版本范围、C++组件要求、排序及显式Generator分支。补丁以固定SDK提交`f5d59930ccb9a189f200e58fba4e2ae42664792d`的脚本为基线，原文件SHA256为`d1f9484ead7a096c508b6d320f72638b1f0823bbc1555a7b722ff3102b21fc47`；原源码及许可保留在包内，不依赖另外索取修补文件。

先在本任务独立发行包副本中用`Get-FileHash .\build_examples.ps1 -Algorithm SHA256`核对原文件，再从该副本根目录对本地补丁执行`git apply --check`，通过后执行`git apply`。随后省略`-Generator`运行脚本，核对打印的Generator、所选实例、CMake配置/构建/安装结果；最后通过客户实际工程入口验证。没有Git时可按补丁只改这一处查询，不替换整个脚本。文件哈希不同或已经含`-products`时先核对版本与现有改动，不强制套用补丁；撤回时对同一补丁先执行`git apply --reverse --check`再执行`git apply --reverse`。

此补丁已做离线应用、重复应用拒绝、撤回字节一致及失配上下文拒绝检查；当前候选未在Windows执行，不代表修复已进入正式发行版，也不证明依赖完整或相机采集成功。显式Generator路径仍适用于客户已明确选择工具链的情况。

## WSL2 与 USB

以下 USB 操作依据 [Microsoft WSL USB 指南](https://learn.microsoft.com/en-us/windows/wsl/connect-usb)（2026-11-11 核对，命令适用 usbipd-win 5.0.0+）。它建立设备通道，不是 Orbbec 在 WSL2 的支持或性能承诺；Ethernet 相机改核对来宾网络可达性，不套 USB 命令。

1. Windows 记录 `wsl --version`、`wsl -l -v`、`usbipd --version`；确认目标发行版为 WSL2。通过 SSH 操作时，若 attach 报发行版不存在，在拥有该发行版的 Windows 用户会话中核对列表并执行 attach。来宾记录 `/etc/os-release`、`uname -r`、`uname -m`。Microsoft 要求 USB/IP 内核至少 5.10.60.1；需要升级时安排影响范围，不在共享任务运行中直接关闭所有 WSL。
2. 安装 usbipd-win 后保持目标 WSL 会话打开。PowerShell 用 `usbipd list` 确认本次目标设备的 BUSID；设备变更后重新枚举，不能硬编码旧 BUSID。
3. 管理员 PowerShell 执行 `usbipd bind --busid <BUSID>`；普通 PowerShell 执行 `usbipd attach --wsl --busid <BUSID>`，再用 `usbipd list` 核对状态。绑定前确认目标设备当前使用归属；附加期间 Windows 无法使用它。
4. 来宾用 `lsusb` 核对设备并按[Linux USB 权限流程](environment.md#linux-usb-permissions)验证官方 udev 规则，再安装匹配的 Linux 软件栈。若 ROS 报按序列号找不到设备，核对同次 SDK 日志，出现 `Access denied` 时沿该流程检查运行节点的用户。枚举成功不代表 RGB-D 已取得，也不代表带宽满足要求。
5. 任务结束先释放自己的采集进程，再在 PowerShell 执行 `usbipd detach --busid <BUSID>` 并复核归属。GUI/WSLg、USB 数据与 ROS 消息消费分别验收。

### WSL有ROS数据但RViz窗口没有出现

把USB数据、ROS消息和图形会话分开检查。[微软WSLg说明](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)要求WSL2及相应Windows/图形支持，Linux GUI依赖Windows桌面。先确认目标登录用户的桌面、WSL版本和发行版，再核对Windows侧`msrdc`/`wslhost`进程所属Session，以及来宾实际显示环境和日志；环境变量有值、RViz进程存活均不证明窗口可见。

通过SSH、服务或计划任务启动时，要检查首次启动WSL虚拟机是否发生在非交互Session0。若出现该条件，不能只改`DISPLAY`或只终止一个发行版就宣称已经重建桌面会话：WSLg可能仍属于存活的整个VM。仅在确认专用VM已无其他工作时，使它完整退出，再从当前登录用户的交互桌面首次启动目标发行版；交互Session ID不固定为1。共享WSL仍有任务时保留会话条件，不能为诊断直接`wsl --shutdown`影响所有用户任务。

等待VM退出阶段从Windows侧观察状态，不向来宾执行探测命令而重新拉起VM。重新启动后确认图形进程归属正确会话、日志已有实际显示尺寸协商，并在目标桌面看见持续更新的窗口；Weston初始化的一行`0x0`不代表后续协商一定失败。最后独立检查所需RGB/深度/点云和退出状态；修复窗口启动不等于修复[RViz订阅销毁问题](ros-advanced.md)，同一相机节点下重开GUI也不等于相机重新开流。该分支用于核对具体会话条件，不把所有WSLg失败归为同一原因。

## macOS

固定版本的[build_examples_macos.sh](../../upstream/OrbbecSDK_v2/examples/publish_files/build_examples_macos.sh)没有检查CMake配置、编译和`make install`的返回值：失败后仍会删除`build`目录并打印成功，最终退出码也可能为0。在完整发行包的独立副本中使用该脚本时，可用`bash -e ./build_examples_macos.sh`让这些独立命令失败时立即退出，保留失败构建目录；先确认依赖和交互输入，`read`遇到EOF也会使该调用退出。这只修正失败传播，不补齐缺失依赖或保证示例构建成功。客户工程优先使用自身明确的CMake构建入口，分别检查配置、构建、安装结果及真实产物。Linux隔离假工具已验证上述三个失败分支，尚非macOS原生构建结果；上游快照保持原样。

1. 记录 `sw_vers`、`uname -m`、实际 Python 路径；核对解释器与 SDK 动态库的架构，避免 Apple Silicon 原生进程与 x86_64 发行物混装。固定 M2/macOS 13.2 的文档记录不能外推所有 Intel Mac 或所有新版系统。
2. 使用目标 macOS 发行物；源码构建先核对 Xcode Command Line Tools、CMake、编译器及所选 SDK。保留 CMake 配置、编译日志及最终产物路径，不能只读包装脚本最后一句“成功”。树外工程及运行时库检查见[SDK 安装指南](environment.md#sdk源码与发行包的安装入口)。
3. Python 先核对目标版本是否有对应 wheel；不把 SDK 能构建理解为 Python wheel 必然可用。安装后分别检查包元信息、原生扩展加载、目标普通用户权限以及实际数据。管理员进程可用不代表普通用户问题已关闭。
4. 固定 ROS 教程仍不能作为macOS原生支持承诺。项目明确要求该路线时，按[原生macOS ROS工程适配](ros2-macos.md)取得固定源码补丁、隔离依赖清单、构建入口和DDS/真实订阅检查；它是有版本边界的候选移植，不等于安装通用ROS环境后wrapper自然可用。

遇到`uvc_open -3`等打开失败时，保留**实际用户身份、OS枚举、SDK版本、精确错误及设备占用**，区分“能发现”与“能打开”。系统读得到目标序列号，但 SDK 枚举无匹配或读描述符报 I/O 时，按[工程与实际 SDK 版本核对](environment.md#sdk-version-conflict)检查当前库。经项目内官方兼容包重试后，若能枚举但仍打不开，再在该版本下做已授权的权限对照。管理员采集成功只能缩小权限相关调查范围，不能填成客户要求的普通用户运行成功。不要默认关闭SIP或把所有相机程序改为管理员运行。虚拟机中的编译、导入和零设备枚举只能证明软件阶段；没有真实USB负载时不计相机通过。

<a id="macos-native-camera-open"></a>
<a id="macos-python-camera-open"></a>

### macOS 原生 USB 取流：能枚举但打不开 / Native USB camera access on macOS

用项目的实际采集入口复现，记录目标序列号、运行身份、实际加载的 SDK、设备占用和原始错误。系统和 SDK 已经识别同一目标、却报 `uvc_open failed (-3)` 时，可用 `ioreg` 读取目标 USB 接口的 `UsbExclusiveOwner`，核查 `UVCAssistant` 等持有者，然后做权限对照。系统可见但 SDK 未找到目标时，先按[版本失配流程](environment.md#sdk-version-conflict)核对工程实际所用的 SDK。

**执行已授权的原采集命令。** 采集目标、流参数、二进制或解释器、SDK 路径保持一致，只改变运行身份。macOS C/C++ 工程执行已构建的程序，Python 使用项目虚拟环境。根据项目入口传入原有参数。SSH 可用 `sudo -n` 试一次实际采集；如果该命令被策略拒绝或需要交互密码，记录具体前置条件。凭据检查只能说明对应的凭据命令结果，实际采集命令才提供打开设备的证据。

```bash
# C/C++：使用当前工程中已编译的采集程序
sudo -n "$PWD/build/orbbec_depth_capture"

# Python：使用当前工程解释器和采集脚本
sudo -n "$PWD/.venv/bin/python" "$PWD/capture.py"
```

核对提权进程实际加载的动态库路径与版本，保留采集身份及首帧日志，逐台独立读回保存的数据。要求普通用户交付时，用指定的普通用户入口验收。记录已观察到的打开或取帧失败及缺项。AVFoundation 的相机授权见下节。

For a macOS native USB device that the SDK enumerates but cannot open, check interface ownership and the loaded SDK. With authorization, retry the actual C/C++ executable or Python venv command with `sudo -n`, keeping the original SDK, camera, and stream arguments. Check the loaded library and validate a saved frame under the identity that captured it. If the command itself needs a password or is denied, report that result. Use the requested ordinary-user identity for ordinary-user acceptance.

历史wrapper2.1.2搭配SDK2.9.3与实验替换SDK2.10.6应分开：局部重开/采集改善不建立ABI长期兼容性，也不产生正式修复wheel。客户优先选择匹配发行物；需要特定SDK时，按[源码构建](python-build.md)固定绑定、SDK和依赖，另行完成目标平台验证。

### macOS的相机授权与OpenCV打开失败

先区分实际采集后端。AVFoundation/OpenCV的相机授权与SDK原生USB打开错误不是同一个检查；SDK能枚举不证明AVFoundation已经获准，`uvc_open -3`也不能仅凭数值归因为macOS相机隐私设置。记录实际应用/启动入口、用户、OpenCV版本及后端、完整stderr和本次授权状态。一次发现结果为0，尤其同时出现`not authorized to capture video`时，不应直接判为设备不支持。

1. 在目标Mac的图形会话中确认实际使用相机的应用。终端、IDE与独立App的运行入口可能不同，按系统实际显示的应用处理，不能假定给其中一个入口授权就覆盖所有运行方式。在“系统设置 → 隐私与安全性 → 相机”核对该应用；旧系统菜单名称可能不同。由用户处理系统授权提示，Agent不能通过提权、修改TCC数据库或关闭SIP代替授权。
2. 客户已有AVFoundation应用先调用`authorizationStatus(for: .video)`。`notDetermined`时发起`requestAccess`并等待异步结果，只有获准后才建立采集会话；`denied`与`restricted`分别说明用户选择和限制，不无限重试。应用包需要真实用途对应的`NSCameraUsageDescription`；打包、签名及适用的sandbox/hardened-runtime权限也须按客户应用核对，不随意改第三方签名包。数字状态按实际SDK枚举定义解释，不把日志中的所有“未授权”都写成“用户拒绝”。
3. 固定OpenCV4.13.0的AVFoundation实现，在未授权分支发起请求后仍返回打开失败；主线程仅短暂运行事件循环，不等待用户决定。用户完成授权后，清理失败的capture，再从原应用入口重新打开并检查实际后端与帧。`OPENCV_AVFOUNDATION_SKIP_AUTH=1`只跳过OpenCV发起请求，不能授予权限；设置后该未授权分支仍返回失败。其它OpenCV版本先查其实现。
4. 无图形会话或无法对应到实际负责应用时，先恢复可观察的授权流程；不靠SSH里的无限重开或管理员取流覆盖普通用户目标。也不默认运行会重置所有应用摄像头授权的`tccutil reset Camera`。授权完成后仍要按客户指定相机核对身份、profile、新负载及退出/再次打开；权限已获准不证明链路或SDK数据正常。

原始接口和固定实现见[桌面访问来源说明](../../upstream/official-guides/known-public-fixes/desktop-camera-access.md)。这里提供处理流程，不声明当前候选已在Mac完成授权或采集。

### macOS的SDK与链接器不匹配

`xcrun --show-sdk-path`只报告当前选择，不能证明这个SDK与实际编译器、链接器及CMake组合兼容。若配置或链接错误指向SDK格式/版本，保存失败日志，核对`xcode-select -p`、`xcrun --find clang`、CMake识别的编译器和实际SDK路径。在已安装的Xcode中确认有匹配SDK后，可只为本工程显式设置`CMAKE_OSX_SYSROOT`；使用新的构建目录，避免旧cache保留另一套工具链。不要为单个相机工程默认修改全局`xcode-select`、SIP或系统Python。

例如把`OB_MACOS_SYSROOT`设为客户已安装且核对过的SDK绝对路径，再传`-DCMAKE_OSX_SYSROOT="$OB_MACOS_SYSROOT"`；完整Xcode常见路径为`/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk`，但必须检查实际存在和版本，不把这个路径硬编码为所有Mac的保证。该参数选择SDK，不会自动安装Xcode或替换编译器。配置、构建、动态库加载和真实采集仍分开检查。原生ROS候选工程使用同一选择方式，见[macOS ROS 2](ros2-macos.md)。

## Jetson 与其他 ARM64 主机

1. 在目标系统记录 `/etc/os-release`、`uname -m`、`uname -r` 和存在时的 `/etc/nv_tegra_release`；宿主与容器分开。按相机接口及载板核对支持条件，不仅匹配“ARM64”这个标签。
2. USB/Ethernet 的 C++ 安装使用对应 ARM64 发行物或固定源码；检查真实安装目录、头文件、共享库和需要的系统开发包。Python 再核对解释器、ABI 与目标系统依赖；ARM64 wheel 的存在不是任意 Linux 用户态均兼容的证明。
   USB 相机能枚举但打不开时，先检查[当前 USB 节点和官方 udev 规则](environment.md#linux-usb-permissions)。
3. ROS 2 先选择目标系统对应发行版并加载环境，再检查该发行版是否实际有 Orbbec deb。源码工作区与已装 deb 分开，记录实际 package prefix、构建日志和加载 SDK，不能把 stable/testing 或不同版本的结果混用。具体依赖及构建步骤见[固定 ROS README](../../upstream/OrbbecSDK_ROS2/README.MD)。
4. GMSL 另走[适配与部署](gmsl.md)，精确匹配 BSP/内核/载板/驱动；SDK、ROS 包或容器安装成功均不能代替主机驱动部署与重启后的验收。RK3588 等主机也需要自己的支持证据，不继承 Jetson 结论。

<a id="jetson-nano-cv2-sigill"></a>

### Jetson Nano 的 OpenCV 非法指令 / Diagnose a Jetson Nano cv2 SIGILL

对旧 Jetson Nano 上深度可视化启动即报 `Illegal instruction (core dumped)` 的情形，先用客户项目的同一个解释器，在两个独立进程复查只导入 OpenCV 的结果。记录 Nano/JetPack、解释器、OpenCV/NumPy/OpenBLAS 来源及两个进程的退出状态。以下在该项目的虚拟环境内执行。[固定 Python FAQ](../../upstream/pyorbbecsdk/docs/_sources/source/7_FAQ/FAQ.md.txt#L384-L418)

```bash
env -u OPENBLAS_CORETYPE python -c 'import cv2; print(cv2.__version__)'
OPENBLAS_CORETYPE=ARMV8 python -c 'import cv2; print(cv2.__version__)'
```

如果只有默认配置在独立导入时收到 SIGILL，将 `OPENBLAS_CORETYPE=ARMV8` 限定给该客户进程，对照原示例的导入、首帧和显示；无需先改 shell 启动文件或相机权限。两组都能导入时，继续检查原程序的 SDK 导入、设备打开、取流和显示阶段。两组均失败时保留崩溃信息与依赖组合，先定位实际加载库；这项旧 Nano 的缓解措施没有跨 Jetson 平台的验证。

## 离线安装与验收记录

本 Skill 提供本地资料，不包含全部平台 SDK 二进制、驱动、Python wheels、ROS deb 和系统依赖。离线安装前准备目标组合的完整资产和依赖清单；所有包都能在本地解析后再执行安装。pip 可用 `--no-index --find-links <本地目录>` 选择本地资产；它不保证完整断网，要求文件中的直接 URL 等仍须检查。核对哈希并在新环境复验，不能用开发机缓存命中代替客户离线安装。[pip install 官方说明](https://pip.pypa.io/en/stable/cli/pip_install/)（核对日期 2026-11-11）。

安装任务输出 `environment.json` 与安装/构建日志，至少记录：平台及宿主/来宾关系、解释器/工具链、源提交与包版本、资产校验、实际安装路径、依赖检查、安装状态。未用到的组件标为不适用，未运行的检查标为未运行。

分别报告资料可读、依赖齐备、安装完成、编译产物、原生库加载、设备数据与正常退出；后一阶段未测不能补填“通过”。缺资产、文档矛盾或构建失败时保留明确缺项及错误，不从别的平台历史成功推断当前组合通过。
