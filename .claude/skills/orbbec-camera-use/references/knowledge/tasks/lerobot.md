# LeRobot 相机后端

<a id="接入客户已有工程"></a>

## 在现有 LeRobot 工程中选择相机后端 / Choose a camera backend for an existing LeRobot project

Identify the installed LeRobot version, the backend it constructs and what the existing consumer reads. The pinned upstream OpenCV backend supplies RGB. For depth, check the [backend and version table](#backend-versions) before calling depth-specific methods.

先读取客户实际使用的LeRobot版本、配置类、相机工厂和消费相机数据的位置，明确要求RGB还是RGB-D、相机名称键、输出尺寸/类型及时间配对。保持已有工程入口和数据结构；不能只运行另一个采集小程序就宣称原工程已接入。

已有后端满足目标时复用该版本公开接口。需要适配时，把选机、profile、格式转换、必要深度字段和生命周期接到客户实际Camera路径；是否采用下方候选适配器由版本与功能缺口决定，不强制另装一套实现。构造Camera、依赖检查和辅助验证工具均是步骤，最终要求原消费者取得并正确使用所需数据。

保留客户的相机配置键与接口约定，记录请求与实际profile；不要因后端自动选到默认profile就丢掉原请求。RGB路线不能提供深度，RGB-D后端提供深度也不代表当前上层消费者会读取它。0.6.1的Camera接口没有DepthCamera协议，需要在客户消费端明确使用深度扩展；不要仅增加配置项就宣称标准数据链路已自动包含深度。

涉及重连时，原工程须保持请求语义并清理旧缓存/线程，恢复后重新检查身份、profile和新负载。返回`is_connected=true`或取到旧缓冲不证明本轮成功；RGB与深度分开读取时，配对条件也要在真实消费者中处理。

## 核对已有后端

可用[后端检查工具](../../runtime/lerobot_backend.py)核对接口版本：

```bash
python3 runtime/lerobot_backend.py list
python3 runtime/lerobot_backend.py inspect --backend upstream_opencv
```

安装到独立 Skill 后，脚本路径为 `references/runtime/lerobot_backend.py`。工具只读取发行版元信息和文件哈希，不导入相机 SDK。`matched_camera_api` 只证明所检查的 Camera、配置、工厂及后端代码对应固定参考，不等于完整依赖、相机连接或取流通过。同名版本但文件不同会判为 mismatch。

<a id="路线与版本"></a>
<a id="backend-versions"></a>

## 各版本的 RGB 和深度接口 / RGB and depth interfaces by LeRobot version

| 路线 | 固定来源 | 输出与边界 |
|---|---|---|
| `upstream_opencv` | Hugging Face LeRobot v0.6.1，`7e241bd630a3719a56157a497ce5d08f244784f1` | OpenCVCamera，RGB；无 SDK 深度 |
| `vendor_orbbec` | Orbbec 功能分支，`b14a63341f83b7f462faf28e3b8866d874ec9333`；pyproject 声明 0.5.2 | 内置 OrbbecCamera，RGB/深度；不能当成 PyPI 0.6.1 的内置后端 |
| `example_rgbd_061` | 随仓库示例适配器 + LeRobot v0.6.1 | 真实 Camera 接口与自定义深度读取；此框架没有 DepthCamera 协议 |
| `example_rgbd_snapshot` | 同一示例 + `297774fca4e3ad0aa34e7425fbf937111637e77b` | 该开发快照声明 0.6.2，提供结构化 DepthCamera 协议；不称为 v0.6.2 发布标签 |

详细机器可读记录：[lerobot-backends.json](../../manifests/lerobot-backends.json)。其他版本先核对代码与依赖，不能根据 `>=0.6` 推断兼容。

## OpenCV RGB

依据 [公开相机指南](../../upstream/LeRobot-v0.6.1/docs/source/cameras.mdx)和 [配置源码](../../upstream/LeRobot-v0.6.1/src/lerobot/cameras/opencv/configuration_opencv.py)。Linux 示例：

```bash
python3 examples/reused/lerobot/validate_opencv.py --device /dev/video3 --serial <SERIAL> --out OUTPUT_DIR --seconds 10
```

上述脚本是可选独立检查入口，核对视频节点的实际序列号，通过Camera读取、断开和重连，输出报告与PNG；客户已有工程仍从其原工厂/消费者接入。节点、分辨率、格式和帧率须来自目标相机；默认请求值不保证合法，实际生效值必须读回。此路线不提供深度。重连后要再次比较请求与实际配置，不能只检查`is_connected`。

macOS实际使用AVFoundation而返回未授权/发现为空时，按[相机授权流程](platform-installation.md#macos的相机授权与opencv打开失败)处理；不能把系统授权等待当作设备不支持，也不能通过增大LeRobot预热时间授予权限。Windows与Linux仍按各自后端、身份和profile处理。

### Linux视频节点与可用档位

先把客户指定相机对应到本轮视频接口，再填写LeRobot的`index_or_path`。`/dev/videoN`编号可能变化，同一个USB相机也可能导出彩色、IR及metadata等多个节点；SDK能够采集不保证其彩色UVC节点已由内核绑定。缺少节点时先按[UVC绑定指导](../troubleshooting/usb-connection.md#sdk释放后uvc或hid接口未恢复绑定)处理，不能换到另一台可用摄像头。

在Linux安装相应的`v4l-utils`及udev工具后，可按以下顺序查询。这些查询不启动图像流，但V4L2工具会打开设备节点，应先协调目标接口占用；不要同时运行会逐个试开/取流的发现程序。

```bash
v4l2-ctl --list-devices
# 从当次枚举选择候选节点，再核对身份；此变量不能沿用历史示例编号。
: "${CAMERA_VIDEO_NODE:?请先设置候选视频节点的绝对路径}"
udevadm info --query=property --name="$CAMERA_VIDEO_NODE"
udevadm info --attribute-walk --name="$CAMERA_VIDEO_NODE"
v4l2-ctl --device "$CAMERA_VIDEO_NODE" --info
v4l2-ctl --device "$CAMERA_VIDEO_NODE" --list-formats-ext
```

将udev中的USB父设备身份、可用序列号、接口号与客户目标对应，检查当前节点的`Device Caps`是否为可用视频采集接口；`capabilities`可能包含同一物理设备其他节点的能力，不能据此把metadata节点当作图像节点。缺少序列号或映射仍有歧义时保留“身份未确认”，友好名称和相同VID/PID不足以选择多台同型号中的一台。可用的`/dev/v4l/by-id/`链接仍须解析到本轮节点并核对接口，重新插拔后重新确认。

从目标视频节点的枚举结果选择FOURCC、宽高和帧间隔的**完整组合**，传到客户已有OpenCVCamera配置；不要拿SDK的depth/IR profile替代UVC彩色档位，也不要只因一个1920宽度示例失败就判定型号不可用。已知RK3588的335Lg USB RGB路径曾通过改为支持的640×480请求继续使用，但640×480并非所有相机的通用默认值；客户明确要求1920宽度时，较小档位只可作诊断对照。

设置后由实际持有capture的应用读回后端、宽高、FOURCC和FPS，并核对新负载、颜色及实际交付速率；枚举帧间隔和设置读回都不等于实际FPS。不要为读回另开一个capture抢占接口。同对象重连后重复身份/实际配置核对，沿用客户允许的等待预算。节点能力与格式的原始定义见Linux的[QUERYCAP](https://www.kernel.org/doc/html/latest/userspace-api/media/v4l/vidioc-querycap.html)和[ENUM_FMT](https://www.kernel.org/doc/html/latest/userspace-api/media/v4l/vidioc-enum-fmt.html)；上述步骤已在本地文档给全，使用时无需在线查阅才能理解流程。

### 首帧等待与预热时长

先测量当前目标配置从实际`connect()`调用到首个成功硬件读取的时间，并与预热窗口、稳态读取超时分别比较。某些固定后端把`warmup_s`同时用于预热持续时间和等待预算；首帧稍晚于默认窗口时，按客户允许的启动延迟调整该参数可以作为有条件的适配。它会改变原任务时序，不能拿加长后的成功覆盖默认参数的失败，也不证明重连底层原因已修复。

保留显式profile、目标身份、首次和重连结果、实际等待与失败清理记录，不能无限增加等待以隐藏错误状态或旧缓冲。若客户要求预热时长保持不变但允许独立首帧预算，需要在所用后端明确实现两种时间语义；下述Windows DSHOW配对候选提供该可选接口，原版LeRobot及其他后端不能直接使用它。超时和延迟数字必须属于目标型号/固件/接口/环境，不能默认所有相机都需3秒预热。

在LeRobot0.6.1的部分RK3588/Jetson USB组合中，另有同时把`warmup_s`设为5、在下一次连接前等待2秒后重连可用的有限结果。这是两个变量共同变化，不能将它解释为已确定最小间隔或唯一根因；335也曾出现，不能只按335Lg型号筛选。客户允许该启动成本时保留原参数和实际新帧结果，后续仍按目标平台/profile重复使用；不要自动覆盖客户指定的延迟预算。下节150ms路径有另一组更明确的条件，两者不能混成同一试验。

### Linux V4L2同对象重连的有条件等待

另一条有明确范围的规避是：RK3588、内核`6.1.0-1025-rockchip`、335Lg FW1.8.10、USB3，LeRobot0.6.1/OpenCV5.0.0的V4L2路线，MJPG640×480@30。在该组合中，把等待放在同一Camera对象的`disconnect()`返回之后、下次`connect()`调用之前，约150ms可作为适配参考，`warmup_s=1`保持不变。这里的API间隔与[直接V4L2停开间隔](../troubleshooting/sdk-stream-diagnostics.md)不是同一个测量点；OpenCV重新打开的开销仍在其后。

等待规避与[目标xHCI代码修复](../troubleshooting/usb-connection.md)分别处理：仅增加等待即使读到了帧，也可能仍有`-71`和ERROR缓冲。核对目标正式内核是否含对应修复，再分别观察重连成功、新帧时间/负载和内核错误；不让成功帧掩盖协议错误。保留首次采集与实际重连次数，不能把一次不等待组通过当作立即重连稳定。此范围不外推到其它型号、后端或平台，也不将临时内核诊断干预当作已交付内核。

### Windows发现遗漏与实际相机身份

OpenCV索引属于当次枚举和所选后端，MSMF、DSHOW与ANY最终选中的后端不能共用历史编号。分别保存OS中的物理设备枚举、扫描每个索引的open结果/耗时/错误及成功打开后的`getBackendName()`。物理设备存在而一次open失败属于“本轮未打开”，不能据此宣称设备不存在；也不能为补齐列表无限扫描或重开。

对客户指定相机，建立实际打开接口到PnP身份的对应关系。固定OpenCV4.13.0的DSHOW实现可在建图时读取`OPENCV_DSHOW_SAVEGRAPH_FILENAME`并保存graph；在进程启动/首次加载OpenCV之前设置本任务独有的输出路径，给每次目标打开留存独立文件、时间和哈希。该实现用`mbstowcs`并校验长度，诊断文件可用短ASCII路径；不是整个Skill只能使用ASCII路径。多个设备或后续重新配置可能覆盖同一文件，必须在相应阶段归档，缺失/过期graph不能作为当前身份凭据。

从当次graph取得实际视频源接口DevicePath，用Windows [SetupAPI接口查询](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/accessing-the-properties-of-installed-device-interface-classes)关联PnP：`SetupDiOpenDeviceInterface`打开指定接口，`SetupDiGetDeviceInterfaceDetail`返回关联的`SP_DEVINFO_DATA`，再取得Device Instance ID并沿父设备核对USB身份/可用序列号。结构大小和缓冲区按目标Windows SDK定义处理，检查返回值，不直接猜注册表布局或字符串偏移。复合相机的彩色/左右彩色接口要分别标明；友好名称、VID/PID或一个看起来像序列号的实例后缀不能单独证明是客户目标。

客户已有SetupAPI/设备管理工具时复用它；不依赖未交付的诊断DLL。SDK设备清单可用于事先建立目标身份，但不要为了查询身份同时抢占正在由OpenCV采集的同一接口。无法将实际打开的图绑定到指定目标时明确身份未确认，不回退第一个可用摄像头。确认身份后仍须核对实际尺寸/格式/FPS与有效负载；图保存和枚举增加的停开间隔应记录，不把附加诊断的成功当作读取或重连修复。这里给出的是可实现的定位流程，当前候选未在Windows执行该身份链路。

### Windows DirectShow 的状态与重复配置

先区分OpenCV的实际videoio后端和SDK原生WMF路线；Windows上运行不代表选中了DSHOW。记录 `cv2.__version__`、`cv2.__file__`、构建信息和已打开capture的 `getBackendName()`，不能用环境中的包名推断实际加载的本地库。SDK WMF首帧问题另见[专用指导](windows-wmf-startup.md)。

**失败缓冲区不能交付为新帧。** [OpenCV 4.13.0固定源码说明](../../upstream/official-guides/known-public-fixes/opencv-dshow.md)表明，DSHOW读取失败时仍可能留下非空输出，而`read()`以输出是否为空作为返回判定。固定LeRobot v0.6.1的`_read_from_hardware()`直接使用`read()`，仅检查其返回值不足以识别这一情况。可使用[DSHOW状态补丁](../patches/lerobot-opencv/dshow-read-status.patch)：仅在Windows且实际后端为DSHOW时，先检查`grab()`，成功后再检查`retrieve()`；任一失败就沿现有异常路径处理，不更新时间戳或缓存。其他后端保留原读取路径。不按全黑像素判错，合法黑场必须仍可读取。

该补丁针对本页固定LeRobot v0.6.1源码，原`src/lerobot/cameras/opencv/camera_opencv.py` SHA256为`5a89d7e04438b441900a11b7ff5a4fb654d5a81504cb9b42464ec012c56d1046`。在客户独立源码副本根目录核对哈希，先对本地补丁执行`git apply --check`，再`git apply`；通过该源码安装到隔离环境后核对实际导入文件，不能改一份未被解释器加载的源码。文件已经改过（如前述重连适配）时逐个核对补丁上下文与完整差异，不强行覆盖。撤回先`git apply --reverse --check`再反向应用。离线状态测试覆盖失败非空缓冲、合法黑场、grab失败、其他后端及撤回；没有运行相机。错误正确上报不代表底层无帧或重连已经修好。

**相同设置不应产生无谓停开。** OpenCV 4.13.0的[两处比较补丁](../patches/lerobot-opencv/opencv-4.13.0-idempotent-config.patch)使请求和实际FPS按同一`cvRound`整数语义比较，并仅在FOURCC明确指定（不是`-1`）时参与格式变化判定。它只适用于已经核对的`modules/videoio/src/cap_dshow.cpp`，原文件哈希见上述源码说明；从OpenCV源码根目录进行相同的哈希、应用、差异与撤回检查。此处整数比较沿用该后端的设置语义，不是把29.97和30等实际数据率视为性能等价；交付FPS仍须按任务实测。

此为C++源码修改，必须在独立构建/安装前缀重建匹配的OpenCV及Python绑定，核对架构、Python ABI、依赖库和运行时实际加载路径；不能只复制一个未知版本DLL到现有`cv2`目录。离线Skill包提供修正依据和补丁，不附完整OpenCV源码、编译器或native wheel，离线部署前需按目标平台备齐。真实改变分辨率、格式或帧率仍可能触发停开：两处比较修正不等于完整初始化或设备恢复方案，不能添加任意等待后声称所有模式可用，也不能将外部两次connect之间的等待误作内部每次graph停开之间的等待。

验收分开比较默认自动配置与明确请求模式，并分别检查新进程/同对象重连、实际profile、新负载及正常清理。明确模式失败不能用默认模式成功替代；重复设置正确也不能替代B09的请求状态恢复或RGB-D档位匹配。需要首次graph配置和首帧期限/清理重试时，使用[配对源码与适配指南](lerobot-dshow-startup.md)；该组合另有精确输入哈希、补丁冲突和残留线程限制，不能与本节小补丁直接叠加，也不代表所有型号恢复已通过。

### 默认请求与重连

固定 v0.6.1 的 [OpenCVCamera 实现](../../upstream/LeRobot-v0.6.1/src/lerobot/cameras/opencv/camera_opencv.py)将请求保存在 `self.config`，将实际协商结果写入 `self.fps/width/height`。`_reset_connection_settings()`会从配置恢复这些字段及旋转后的采集尺寸；构造时和配置/预热异常处理时会调用。正常 `disconnect()`只清理资源，不恢复请求；下一次 `connect()`也没有在打开设备前恢复。因而第一次自动探测得到的值可能在正常重连时变成显式设置值。不要将失败连接的恢复逻辑当作所有重连路径已修复。

客户要求每次连接仍按原来的自动请求（如 `fps=None`）协商时，在其采用的固定版本后端适配中，于 `connect()`通过已连接检查后、创建 `cv2.VideoCapture`之前调用已有的 `self._reset_connection_settings()`。这一短改动复用该版本对旋转尺寸的处理，不另外猜测尺寸交换规则。该方法属于版本相关内部实现，应在后端源码适配处使用，不能要求客户消费者跨版本调用私有方法。若原工厂允许更换对象，也可在完整清理后用保留的请求配置重新构造；需要保持同对象的任务不能用重建对象代替。

`self.config`是配置对象，不是不可变快照。客户请求及其中的 `None`应单独保留；不要把首轮实际值写回请求配置。客户确实更改配置时，新一轮采用变更后的请求，并重新确认支持的profile。显式FPS/尺寸请求不能在失败后偷偷变成默认值。

验证须分别覆盖正常断开后同对象重连、配置/预热失败后重试、显式请求和自动请求，并包含90°旋转的尺寸关系。每轮记录请求和实际profile，确认旧线程已结束、缓存已清理且新负载来自本轮；失败连接的清理不等于无残留线程。以上是固定源码核对及适配指导，当前候选尚未做设备重连复验，也不代表其他LeRobot/OpenCV版本具有相同实现。

## 厂商功能分支 RGB-D

参考 [配置](../../upstream/LeRobot-orbbec/src/lerobot/cameras/orbbec/configuration_orbbec.py)、[实现](../../upstream/LeRobot-orbbec/src/lerobot/cameras/orbbec/camera_orbbec.py)和 [依赖](../../upstream/LeRobot-orbbec/pyproject.toml)。在单独环境中从固定提交安装对应源码，保留依赖锁；不要将其文件覆盖到另一个 LeRobot 版本里。完整依赖下载与目标平台 wheel 需另备，参考快照不是完整的 LeRobot 安装源。

```python
from lerobot.cameras.orbbec import OrbbecCameraConfig
from lerobot.cameras.utils import make_cameras_from_configs

# 用实际序列号和已核对的 profile 替换这些示例值。
config = OrbbecCameraConfig(index_or_serial_number="SAMPLE_SERIAL", fps=30,
                           width=640, height=480, use_depth=True,
                           align_depth=True, d2c_mode="software")
camera = make_cameras_from_configs({"front": config})["front"]
try:
    camera.connect()
    rgb = camera.async_read(timeout_ms=2000)
    depth_mm = camera.async_read_depth(timeout_ms=2000)
finally:
    if camera.is_connected:
        camera.disconnect()
```

该固定实现会在请求 profile 不可用时选择默认项，必须记录实际尺寸、格式和帧率，失配不计原请求通过。RGB 与深度的两个读取调用不提供原子配对保证；框架输出没有相应帧号时，不能据此宣称同一 FrameSet。软件 D2C 未在此实现中显式设置 `TargetDistortion=1`，输出与原始彩色网格的对应关系仍需独立验证。源码静态支持读取深度不代表本仓库已验收其深度有效值范围、时序或重连。

### RGB-D 档位选择的适配点

在上述固定厂商分支中，彩色回退后仅在 `self.fps is None` 时更新FPS字段。因此，显式请求不可用时，`self.fps`可能仍是请求值，而实际彩色已经采用其他FPS；深度则在软件D2C和不对齐路径选择默认profile，在硬件D2C路径直接选兼容列表第一项。这些选择不能证明RGB与深度满足客户要求的帧率组合。

在客户后端中分开保存请求与实际值。选定彩色profile后，以 `color_profile.get_fps()`取得实际FPS；若任务要求RGB/深度同帧率，在对应深度候选集合中筛选同FPS且满足所需尺寸/格式的profile。硬件D2C必须从该彩色profile的 `get_d2c_depth_profile_list(..., HW_MODE)`结果筛选，不能从普通深度列表随意取代；软件D2C或不对齐使用深度传感器的实际候选集合，并分别验证对齐或原始数据契约。没有满足条件的组合时返回具体请求、实际彩色和可用候选，不能静默降档继续计为成功。

如果原请求是严格指定FPS或尺寸，彩色回退本身已经违反请求，应先拒绝或由客户明确改目标；“让深度跟随实际彩色”不能掩盖彩色降档。任务允许自动选择时，才在允许范围内配成合法组合。选择相同标称FPS、启用帧同步或要求完整FrameSet均不单独证明时间配对正确，还须由实际消费者核对帧号/时间戳、丢帧及RGB/深度配对。此处给出固定源码的工程适配位置与判定条件，未执行新的SDK或设备验证。


## 随仓库 RGB-D 示例适配器

[示例源码与构建入口](../../examples/reused/lerobot/rgbd_plugin/pyproject.toml)是本仓库维护的候选示例，不标为厂商发布插件。参考使用 Python 3.12、LeRobot 0.6.1、pyorbbecsdk2 2.1.2；冻结 0.6.2 源码另按固定提交验证。用隔离环境安装明确版本：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install 'lerobot==0.6.1' 'pyorbbecsdk2==2.1.2'
.venv/bin/python -m pip install ./examples/reused/lerobot/rgbd_plugin
.venv/bin/python -m pip check
.venv/bin/python runtime/lerobot_backend.py inspect --backend example_rgbd_061
```

`pyorbbecsdk2` 是发行包名，`pyorbbecsdk` 是导入名；没有目标 OS/架构/Python 的 wheel 时保留依赖缺口。离线环境先准备这些精确依赖及其传递依赖，再用本地 wheelhouse 安装，不能只复制示例 wheel 就宣称干净系统可离线安装。

```python
from lerobot_camera_orbbec_rgbd import OrbbecRGBDCameraConfig
from lerobot.cameras.utils import make_cameras_from_configs

config = OrbbecRGBDCameraConfig(
    transport="usb", serial="SAMPLE_SERIAL", expected_model="Gemini 335L",
    width=640, height=480, fps=30, color_format="RGB", enable_d2c=True,
)
camera = make_cameras_from_configs({"front": config})["front"]
try:
    camera.connect()
    rgb = camera.async_read(timeout_ms=2000)
    pair = camera.snapshot(max_age_ms=500)
    # 要消费同一对数据，统一使用 pair 中的字段。
    paired_rgb = pair["rgb"]
    depth_mm = pair["depth_mm"]
    native_depth = pair["raw_depth"]
    metadata = pair["metadata"]
finally:
    camera.disconnect()
```

Ethernet 改为 `transport="ethernet"`，提供实际 `ip_address`、精确型号和序列号；工具在有界时间内等待网络枚举并核对四项身份，不自动修改网卡。USB 显式关闭网络枚举。`width/height/fps` 无自动 profile 默认；`color_format` 指定查询到的原生传输格式，输出始终 RGB。支持 RGB、BGR，以及 SDK 提供转换的 MJPG/YUYV/UYVY/I420/NV12/NV21；某个版本缺转换或 profile 时直接失败，不换分辨率或帧率。

`enable_d2c=True` 使用 SDK AlignFilter 投影到原始彩色坐标，显式设置目标分辨率匹配及 TargetDistortion=1；关闭时深度保留原生坐标，不能按像素与 RGB 配对。

输出约定：

- `rgb`：HxWx3 uint8 RGB。`depth_mm`：HxWx1 uint16 毫米，0 为无效；超过 65535 毫米置 0 并计数，不饱和成有效距离。
- `raw_depth` 保留原始 uint16 SDK 深度，乘 `depth_scale_mm` 得毫米；D2C 输出原始值另外放在 `aligned_depth_raw`，其比例在 metadata 单独记录。
- `snapshot` 在一个锁内取得同一 FrameSet 的 RGB、深度、帧号、设备时间戳及标定信息副本；后续回调或调用者修改不改变该副本。两个独立读取调用可能跨帧，要求配对时必须用 snapshot。
- 回调错误、缺流、错误布局/比例、转换或标定读取失败会阻止旧数据被当成新数据返回。断开唤醒等待者，重连清空旧状态和旧回调。

## 验收

分别检查依赖/接口身份、真实 Camera 工厂构造、每种读取方法、RGB/深度实际负载、D2C 独立误差、超时与失败清理、断开重连。需要设备帧号的指标不能用宿主计数代替。当前示例的 SDK 替身测试只证明控制逻辑和数据检查，不能证明真实 SDK、型号、接口和固件组合已通过。

本阶段不包含训练、遥操作、机械臂控制或完整 episode。OpenCV、厂商分支和示例适配器分别记录结果，任何一路成功均不回填另外两路。
