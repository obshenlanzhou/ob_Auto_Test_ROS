# 原生 macOS ROS 2 工程适配

本页提供固定源码的候选移植路径：Apple Silicon、RoboStack Jazzy `osx-arm64`、Python 3.12.15、Orbbec SDK 2.10.6、wrapper提交`c153462518ad674650bafa4464fda72c27ab797a`。它不是官方macOS支持声明，也不能外推Intel Mac、其它ROS发行版或任意SDK版本。先确认客户任务需要原生ROS；不能改成Linux虚拟机后计为原生任务完成。

## 固定输入与修改范围

[补丁](../patches/ros2/macos-c153462.patch)保持原四文件修改；[清单](../../manifests/ros2-macos-portability.json)保存原提交、每个文件修改前后SHA256及离线检查。客户完整源码来自[公开固定提交](https://github.com/orbbec/OrbbecSDK_ROS2/tree/c153462518ad674650bafa4464fda72c27ab797a)，本Skill参考快照不是完整构建输入。

| 修改 | 用途与边界 |
| --- | --- |
| Apple平台选择、SDK目录可配置、dylib安装及RPATH列表 | 链接和部署macOS SDK；不复制另一架构的Linux `.so` |
| Apple跳过ELF链接选项，`rt`仅Linux，glibc专属调用加条件 | 保留平台差异；只放宽两个指定unused警告的Werror，不全局关闭错误检查 |
| `yaml-cpp::yaml-cpp`链接目标 | 对应参考环境的导出目标；其它依赖版本先核对目标存在 |
| `start_time_`及耗时运算统一steady clock | 解决时钟类型不一致；不改变ROS消息时间戳语义 |
| Apple用trylock轮询替代timedlock | 保留原CLOCK_REALTIME绝对期限和15秒窗口、1ms休眠；不是所有时序都改成单调时钟，也不证明系统时间跳变时表现相同 |

当前主参考快照`ffba347cadc96d0457a91af59fc06cdf86052728`已增加其它修改，四文件并非全部相同。原补丁在其上只做过上下文应用检查；这不足以推荐客户直接混用。要迁移到该版本，保留其新增功能和修复，重新核对平台编译、链接与任务行为，不用旧文件覆盖新文件。

## 隔离环境与构建入口

参考环境的[explicit清单](../references/macos-ros2/environment-osx-arm64.explicit.txt)与[SHA256目录](../references/macos-ros2/packages.json)含681个`osx-arm64/noarch`包，来自公开conda-forge和robostack-jazzy渠道。它记录了完整环境，并非最小依赖集合；没有把包的二进制收进Skill，也未重新确认所有旧下载地址仍可取得。客户已有锁定环境时先比较实际依赖，避免无关替换；从该环境重建时按确切包URL和SHA256备齐缓存，失败须列出缺包，不静默换版本。原生SDK完整发行包、Xcode Command Line Tools、Conda和Git也需另备，离线文档不等于离线安装依赖齐全。

以下命令用于目标 macOS。将`OB_DOCS_ROOT`设为仓库根目录或独立Skill的`references`目录，另将`OB_WORKSPACE`、`OB_SDK_ROOT`设为本任务独立工程目录和完整macOS SDK根目录，全部使用绝对路径。先核对SDK的`include`、`lib`、extensions/配置与许可完整，`file`/`otool -L`所示架构、依赖可匹配目标；不能混用Rosetta x86_64库和arm64进程。

```bash
: "${OB_DOCS_ROOT:?Set the documentation root}"
: "${OB_WORKSPACE:?Set the isolated workspace path}"
: "${OB_SDK_ROOT:?Set the macOS SDK root}"
: "${OB_MACOS_SYSROOT:?Set an existing SDK path matched to this toolchain}"
conda create --prefix "$OB_WORKSPACE/ros-env" \
  --file "$OB_DOCS_ROOT/knowledge/references/macos-ros2/environment-osx-arm64.explicit.txt"
conda activate "$OB_WORKSPACE/ros-env"
"$CONDA_PREFIX/bin/python3" -c 'import numpy, sys; print(sys.executable, numpy.get_include())' || exit 1
git clone https://github.com/orbbec/OrbbecSDK_ROS2.git "$OB_WORKSPACE/src/OrbbecSDK_ROS2"
git -C "$OB_WORKSPACE/src/OrbbecSDK_ROS2" checkout --detach c153462518ad674650bafa4464fda72c27ab797a
python3 "$OB_DOCS_ROOT/examples/reused/ros2/prepare_macos_overlay.py" "$OB_WORKSPACE/src/OrbbecSDK_ROS2" || exit 1
cd "$OB_WORKSPACE"
colcon build --base-paths src/OrbbecSDK_ROS2/orbbec_camera_msgs src/OrbbecSDK_ROS2/orbbec_camera \
  --packages-select orbbec_camera_msgs orbbec_camera --executor sequential \
  --cmake-args -DBUILD_TESTING=OFF -DINSTALL_UDEV_RULES=OFF \
  -DUSE_NV_HW_DECODER=OFF -DUSE_RK_HW_DECODER=OFF \
  -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python3" \
  -DORBBEC_SDK_DIR="$OB_SDK_ROOT" \
  -DCMAKE_OSX_SYSROOT="$OB_MACOS_SYSROOT" -DCMAKE_BUILD_TYPE=Release
```

[准备命令 / Prepare the pinned overlay](../../examples/reused/ros2/prepare_macos_overlay.py)读取清单，核对 checkout 提交、补丁和四个文件的 SHA256。已打好相同补丁时可以重复执行。`-DORBBEC_SDK_DIR` 在应用该补丁后才是这条构建路径的输入。The helper checks the exact wrapper base and validates the patched files before the build. Run it before configuring with the port's `ORBBEC_SDK_DIR` option.

已有 micromamba 缓存时，可在缓存所属的 `MAMBA_ROOT_PREFIX` 下运行 `micromamba create --offline --prefix "$OB_WORKSPACE/ros-env" --file "$OB_DOCS_ROOT/knowledge/references/macos-ros2/environment-osx-arm64.explicit.txt"`。先按 SHA256 目录核对缓存中的包，再在新前缀里构建驱动。重新安装到目标路径可保留 ROS 脚本和原生库需要的前缀。

With the pinned packages in the micromamba cache, use the explicit lockfile and `--offline` to create a fresh prefix. Activate it before building the driver and the application. Check the installed camera package prefix in that shell.

若已有失败的构建缓存指向另一套 Python，给本次应用的 colcon build 增加 `--cmake-clean-cache`。rosidl 生成 Python 接口时需要所选解释器的 NumPy 头文件。检查 CMake 日志里的解释器及版本。

Pin `Python3_EXECUTABLE` to the Python in the selected ROS environment. If an earlier configure selected a system Python without NumPy headers, clear the affected packages’ CMake cache and configure again.

`BUILD_TESTING=OFF`用于复用此构建路径，不能把它报告成单元测试通过。显式`--base-paths`只扫描两个目标包，避免递归发现Conda前缀里的其它包；macOS没有Linux udev安装步骤。保留各阶段退出码、完整构建日志和实际产物，不靠脚本最后一行判断成功。环境/SDK路径变化后重新配置构建，不能直接移动Conda前缀或复用旧CMake cache。

`OB_MACOS_SYSROOT`按[SDK与链接器核对步骤](platform-installation.md#macos的sdk与链接器不匹配)选择。直接把当前`xcrun`结果带回构建可能重复选择原来不兼容的CLT SDK；显式选择已核对的Xcode SDK不需要改全局`xcode-select`。

构建后核对安装树和原生库链接，在项目shell中加载`install/setup.bash`，再检查`ros2 pkg prefix orbbec_camera`指向本工程。检查`orbbec_camera_msgs`、wrapper与SDK来源一致；加载成功、ROS通信成功与相机取流成功分别验收。撤回先对同一补丁执行`git apply --reverse --check`，再反向应用并重建；退出项目shell撤销本进程环境，不修改系统Python、全局动态库或共享ROS配置。

## 在客户消费者里完成任务

按[启动配置](ros-launch-configuration.md)选择该源码实际存在的型号launch、目标序列号、请求流与profile；不能直接使用另一版新增的参数。原始图像、CameraInfo、TF、IMU和彩色点云按[ROS消费指南](ros2-consumer.md)接入客户已有订阅与算法，不用另一个演示窗口代替原工程结果。

DDS与数据层分开排查：确认发布者/消费者的RMW、QoS、域、用户身份和实际环境。RELIABLE图像/点云、sensor-data IMU或transient-local静态TF等应匹配实际端点，不把一套观察器QoS强加给所有话题。若特定Fast DDS组合需要调整SHM资源，使用[已交付的XML与条件](../troubleshooting/ros-data-diagnostics.md#大消息的fast-dds进程配置)，仅作用于本任务子进程；不能从小包通信通过推断大图像可用，也不将64MiB当成所有任务默认。混合root/普通用户会改变SHM权限条件，先采用同一正常用户；不要通过默认提权来规避问题。

逐路核对消息、原始字节、尺寸/编码、时间戳、深度单位、XYZ/RGB、正常退出与再次使用。虚拟机的构建、加载或合成ROS消息只能证明对应层；没有USB真实负载不能回填相机通过。组件卸载重载、缺失压缩插件、持续性能及其他版本组合也不能由一次开流代替。

2026-11-18 在 macOS 15.3.1 arm64 上，使用上述固定补丁、681 个缓存包和 SDK 2.10.6 在新前缀构建了 Jazzy 驱动。Gemini 305 和 335 分别以 640×480、30 fps 的 MJPG 彩色与 Y16 深度配置取流。原工程在两台设备上均连续消费约 34 秒，正常退出后由新进程继续消费约 13 秒；每段各抽查 3 帧彩色与 3 帧深度。该主机的 USB 采集使用了已有的本机授权。[分设备构建与实机记录](../../manifests/ros2-macos-portability.json)

On this Apple Silicon setup, the pinned port delivered RGB and depth to the original consumer on both Gemini 305 and 335. Both driver and consumer exited cleanly, and each camera streamed again in a fresh process.
