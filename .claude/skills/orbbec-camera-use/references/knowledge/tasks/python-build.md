# Python wrapper源码构建与wheel验收

适用任务`T-C01-001`、`T-C01-004`。这里依据固定提交`68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2`的原始构建文件说明选择与检查路径；不是已完成的编译或相机运行结果。[UV教程](../../upstream/pyorbbecsdk/docs/_sources/source/2_installation/build_with_uv.md.txt)引用的脚本在该提交中真实存在，已随资料收录。

## 输入与分工

从与项目匹配的完整源码检出开始；本Skill的`upstream/`是参考快照，未提供完整SDK二进制和所有平台依赖，不是可直接构建的完整工作区。

- [CMakeLists.txt](../../upstream/pyorbbecsdk/CMakeLists.txt)编译原生扩展并安装到`install/lib/pyorbbecsdk`，要求Python解释器/开发文件、pybind11、C++14及对应SDK输入。它使用本源码树的`sdk/include`与`sdk/lib/<HOST_PLATFORM>`；不能未经版本核对就拼接另一份SDK头文件和动态库。
- [平台选择](../../upstream/pyorbbecsdk/cmake/DetermineHostPlatform.cmake)决定Linux/Windows SDK目录，macOS使用`sdk/lib/macOS`。库文件、所需extensions、配置和许可必须按目标架构齐备；几份SDK版本/CMake元信息不等于二进制已经交付。
- [setup.py](../../upstream/pyorbbecsdk/setup.py)的`PrebuiltExtension`复制`install/lib`中已有产物，不代替前面的CMake编译。目录非空检查也不能证明里面是本轮、正确架构或正确版本的库；wheel生成不单独证明编译完成。
- [pyproject.toml](../../upstream/pyorbbecsdk/pyproject.toml)声明包名`pyorbbecsdk2`、该源码版本`2.1.3`及分Python版本的依赖；导入名仍为`pyorbbecsdk`。源码版本、PyPI实际发行物与SDK运行时版本分别记录。[uv.lock](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/uv.lock)用于工具解析和哈希核对，不必整份放入模型上下文。

构建前记录完整源码提交、目标Python/ABI/进程架构、编译器、CMake、uv版本和SDK输入哈希；选一个目标组合先验收，不用`all`代替逐组合结果。

## 平台入口与参数

以下命令位于**完整、独立的源码构建副本**中；3.10仅为参数示例，应替换成目标版本。这些脚本会修改环境和清理目录，执行前读下一节。

| 平台 | 固定入口 | 单版本调用示例 |
| --- | --- | --- |
| Linux | [build-whl-uv.sh](../../upstream/pyorbbecsdk/scripts/build_whl/build-whl-uv.sh) | `bash scripts/build_whl/build-whl-uv.sh 3.10` |
| macOS | [build-whl-uv-macos.sh](../../upstream/pyorbbecsdk/scripts/build_whl/build-whl-uv-macos.sh) | `bash scripts/build_whl/build-whl-uv-macos.sh 3.10` |
| Windows PowerShell | [build-whl-uv.ps1](../../upstream/pyorbbecsdk/scripts/build_whl/build-whl-uv.ps1) | `.\scripts\build_whl\build-whl-uv.ps1 -Version 3.10` |

三者未给版本时默认3.10，`all`列表为3.8–3.13，不包含3.14。参数接受显式3.x不等于该组合已成功构建；README的3.8–3.14支持声明也不改变此脚本列表。Linux UV入口只接受`x86_64`和`aarch64`；Windows发现VS生成器时传`-A x64`，不能据另一个win32批处理或通用CMake分支把该入口宣称为任意架构通用。

Linux/macOS使用`--offline`、`--no-clean`、`--no-sync`、`--clean-only`等选项。PowerShell使用原生`-Offline`、`-NoClean`、`-NoSync`、`-CleanOnly`等开关；该脚本部分双横线别名在内部状态初始化后才解析，不能据教程的统一选项表认为完全等价。这里只核对了源码顺序，PowerShell语法/执行仍需目标环境验证。

普通模式会重建`venv<版本>`、准备Python和pybind11 2.12.0，再配置/编译CMake、复制运行资料、`uv sync --no-install-project`、`uv build --wheel`，最终将wheel放到`wheel/`。固定脚本复制既有`stubs/*.pyi`；文档中的重新生成stub是另一项操作，`pybind11-stubgen`需要加载目标模块，不作为纯资料检查执行。

## 清理与离线边界

`--no-clean`/`-NoClean`只跳过指定的前置清理，不是“不删除任何文件”：普通模式仍会删除并重建目标版本的venv，末尾仍清理`build*`、`dist`等目录。默认交互清理还会询问`wheel/`、`install/`等已有产物，确认/跳过一次并不覆盖后续所有清理。使用独立构建副本，提前保留所需产物与环境；不能直接在客户正在使用的环境中照搬自动确认参数。

`--no-sync`/`-NoSync`使用已激活的`VIRTUAL_ENV`，跳过venv重建与项目依赖同步；编译/打包使用该环境解释器，不能靠版本参数让它自动切换成另一版本。先核对实际解释器与请求一致，只使用对应单版本。该模式仍有构建、打包和辅助工具调用，不等于完全不写环境、不联网或不清理。

离线选项设置`UV_OFFLINE=1`，它控制uv的网络访问，不创建缺失的Python、wheel缓存、构建依赖、SDK库或系统开发包，也不是进程级断网隔离。该环境变量在uv 0.5.9引入，其他命令需按实际uv版本核对，见[官方变量说明](https://docs.astral.sh/uv/reference/environment/#uv_offline)（2026-11-12核对）。提前准备所有输入，再在受控无网环境复验；缺缓存应报告缺项，不能偷偷改为在线构建。

脚本未显式采用`uv sync --locked/--frozen`；保存并核对构建前后的锁文件。Linux的`uv run --no-project --with auditwheel`及`--with wheel`独立解析辅助工具，不由项目锁文件自动完整固定；离线准备也要包含这些工具及其依赖，并记录实际版本。

## 平台标签与依赖

Linux的`auditwheel repair`还需要实际可执行的`patchelf`。在原构建shell先检查`command -v patchelf`与`patchelf --version`，按所用auditwheel版本准备该工具并核对PATH；仅安装auditwheel Python包不证明外部工具齐备。缺项应停留在打包阶段，补齐后重跑对应阶段并检查新wheel，不把此前原生扩展已经编译成功写成wheel已完成。[官方依赖说明](https://github.com/pypa/auditwheel#requirements)当前列出的要求属于所查工具版本，不能据此升级客户整套环境或外推旧版本。

Linux脚本调用auditwheel后，还用`wheel tags --platform-tag`强制改写manylinux标签，默认目标为2.27；Python3.8分支跳过auditwheel repair。**改标签不是ABI兼容性证明**。检查原生库的架构、依赖与版本化符号，并在目标环境验证；被排除的库和运行时动态加载的extensions不能仅凭一次repair视为闭合。依据：[wheel tags](https://wheel.readthedocs.io/en/stable/reference/wheel_tags.html)、[auditwheel的检查范围与限制](https://github.com/pypa/auditwheel#limitations)。macOS脚本设置`MACOSX_DEPLOYMENT_TARGET=11.0`也不能证明全部SDK dylib及目标系统组合已兼容。

[requirements.txt](../../upstream/pyorbbecsdk/requirements.txt)虽标注来自pyproject，实际约束不同：例如它保留宽泛av/numpy和pygame，而pyproject按Python版本选择av、numpy及3.14的pygame-ce。UV流程以pyproject/锁文件解析，不把示例requirements当作等价锁定清单；差异见[DIFF-007](../CONFLICTS.md)。

### OpenCV发行包覆盖同一个cv2模块

SDK示例与LeRobot依赖组合若同时引入`opencv-python`、`opencv-python-headless`或contrib变体，先记录各发行包的METADATA/RECORD和实际`cv2`文件归属。[OpenCV打包说明](https://github.com/opencv/opencv-python#installation-and-usage)要求四种变体选一种，因为它们共享`cv2`命名空间。统一版本号或调整安装先后并不能消除文件覆盖关系；`pip check`也不等于原生模块归属和GUI功能正确。

在独立环境按客户是否需要`cv2.imshow`等GUI功能选择一种变体，再核对SDK/框架依赖约束及锁文件。约束无法同时满足时，保留具体冲突并选择兼容版本或审查依赖声明，不能用`--no-deps`或忽略冲突冒充环境完成。已混装的环境先保留记录，优先重建；若在隔离副本清理，则移除冲突变体后重新安装唯一选定项，避免卸载其中一个包时删除另一个仍依赖的共享文件。最终分别验证实际导入路径/构建信息、所需GUI和客户采集路径；当前仅整理依赖处理流程，未执行导入或设备操作。

## 安装后环境工具与验收

[setup_env.py](../../upstream/pyorbbecsdk/scripts/env_setup/setup_env.py)默认会进入安装/注册流程：Windows请求管理员权限并使用`install_all`，Linux复制udev规则并执行reload/trigger。它不是默认只读探针。其`--check`在Windows只查PowerShell脚本文件存在，Linux只查目标规则文件存在，macOS直接报告无需此设置；这些结果不证明注册内容正确、当前用户能取流或metadata有效。权限与注册范围见[环境指南](environment.md)。

保存构建日志、输入/输出哈希、wheel文件列表和METADATA/WHEEL标签；独立核对本轮扩展及SDK库、许可/配置/必要运行资料，排除旧`install/lib`残留被重新打包。随后按[平台安装](platform-installation.md)分别验证元信息/依赖、原生扩展加载、实际相机数据与正常退出。文档或语法检查通过只能计入对应层；本阶段未执行这些SDK构建脚本、uv安装、原生导入或设备操作。

## 定时诊断线程中的解释器崩溃

只有发生相应崩溃且启用了`faulthandler.dump_traceback_later`等附加诊断时，才进入本分支；不默认关闭客户诊断。Windows事件只显示`python313.dll`和访问违规时，不能直接归因为SDK生命周期错误。保存故障进程、解释器精确版本/架构、实际扩展/SDK路径及哈希、诊断开关和dump，用匹配符号确认崩溃线程与调用栈。`dump_traceback → _Py_DumpTracebackThreads → faulthandler_thread`是核对解释器定时转储路径的依据；dump应留在客户受控环境，不作为普通相机资料分发。

[CPython来源核对](../../upstream/official-guides/known-public-fixes/cpython-timed-traceback.md)记录了无效/已释放frame相关修复及3.13分支回移。固定3.13.9/3.13.10源码在该保护逻辑上存在差异，但不能据此推断所有崩溃同因，也不把3.13.10作为现在的新安装默认版本。

隔离对照分两步：先保持相机程序、SDK和依赖不变，仅取消已登记的定时转储（保留致命异常处理），判断触发关系；再另建包含对应修复且满足wrapper/原生扩展兼容要求的Python环境，恢复原来的定时诊断。第二步必须运行到定时转储实际触发并有输出，提前结束且未崩溃不算验证了该路径。取消定时转储只是诊断变量，不作为最终修复交付。

用选定解释器的绝对路径建立独立环境，在各阶段记录`sys.executable`、`sys.version`和`sys.prefix`；使用该解释器的`-m pip`安装锁定依赖，不覆盖系统Python或共享环境，不复制另一ABI的扩展凑齐依赖。Windows PowerShell执行含空格解释器路径时用`& '<python.exe绝对路径>'`。离线场景先备齐匹配解释器、依赖wheel和SDK，按构建/安装章节核对，不让更换解释器顺带改变其他变量。

验收分别报告解释器崩溃、定时诊断是否真实触发、相机首帧/连续数据、退出和重连结果。解释器不再崩溃仍可能存在正常上报的SDK首帧超时；后者按[Windows WMF路径](windows-wmf-startup.md)或实际后端继续处理，不合并为一个修复结论。本节是可复用的诊断与环境适配步骤，当前候选未重新执行这些对照。
