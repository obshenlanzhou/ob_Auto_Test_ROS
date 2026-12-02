# 标定参数读取 vs 重新标定

查询光心、XYZ朝向、安装孔参考位置或前盖玻璃与测距零点时，先看[光学坐标与测距基准](optical-coordinate-reference.md)。其中手册的标称中心位置不能直接作为SDK外参平移或ROS TF，须保留型号、接口、版本、原点、单位和页码。

查询 FOV 时，Gemini 330 USB 英文 V1.6 的[物理29页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0029.md)给出随深度 Z 变化的水平 FOV、active FOV、Z0 和垂直 FOV 公式；[物理30页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0030.md)明确要求从 SDK 取得对应相机内参。典型表里的 640×480 行原文为 cy=200，不能按图像中心静默改为240，更不能将整张典型表当作客户设备标定。计算时使用实际 profile 的 fx/fy/cx/cy，B 与 Z 保持同一长度单位，三角函数的角度表示前后一致。

标称值需连同条件读取：[物理31页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0031.md)区分 Depth@2m、IR、RGB 与 D2C FOV@2m；335L/336L RGB 4:3 在此写 H82° V68°，而[物理10页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0010.md)写 H82° V66° ±3°。两处名义值不同，但不能据此判定实测异常；几何任务以实际内参及独立检查为准。[物理33页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0033.md)的部分 D2C 图内标题又写4:3，与所在16:10/16:9行标签不齐，不能只凭示意图标题改客户输出配置。

**入口**：官方示例 [beginner/04_camera_calibration.py](../../upstream/pyorbbecsdk/examples/beginner/04_camera_calibration.py)；C++ `ob::Pipeline::getCameraParam()` / `getCameraParamWithProfile()`，以匹配版本 [Pipeline.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp) 为准。

## 1. 读取现有标定参数（推荐先做）

### 按当前流的分辨率读取相机内参 / Read intrinsics for the active stream profile

从像素换算三维坐标时，几何消费者应从**实际输出帧**取得 `getStreamProfile()` / `get_stream_profile()`，确认非空且为VideoStreamProfile，再读内参、畸变及到目标profile的外参；不要继续使用开流前枚举的profile或先前缓存的参数。[官方说明摘记](../../upstream/official-guides/frame-geometry/profile-after-transform.md)明确区分帧profile与枚举profile。[Frame.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)也说明非采流帧可能没有profile；此时不能用默认参数冒充有效标定。

内参对应**当前激活 profile**；换 resolution/fps 后重新读取，不把其他分辨率的内参直接缩放套用（避免臆造）。外参方向为深度相机→彩色相机。

For pixel-to-3D measurements, start with the frame that supplies the pixels. In C++, check the returned profile with `is<ob::VideoStreamProfile>()` and then use `as<ob::VideoStreamProfile>()`. In Python use `as_video_stream_profile()` on the corresponding video profile. Read its `getIntrinsic()` and `getDistortion()` (Python `get_intrinsic()` and `get_distortion()`). Across two optical frames, read the source profile’s `getExtrinsicTo(target)` / `get_extrinsic_to(target)`. Re-read after a profile or alignment change. [C++ profile](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/StreamProfile.hpp) · [Python profile](../../upstream/pyorbbecsdk/src/pyorbbecsdk/stream_profile.cpp).

### 导出深度和彩色标定 / Export calibration for a depth and color profile pair

- **输入**：目标相机及要读取的深度/彩色 profile 对。
- **执行**：按客户已选profile查询现有标定；官方演示采用启动深度+彩色流、等待帧后调用`pipeline.get_camera_param()`。纯参数查询可走下文的profile接口，不额外开流或改变工作模式。已有采集工程读取实际帧profile后继续原任务，不强制停流。
- **输出**：目标profile对应的深度/彩色内参、畸变及深度→彩色外参，实际API成员见下表。畸变应保存`model`及完整k1–k6、p1/p2；示例只打印其中五项，不代表其他字段不存在。自定义导出JSON可以命名`depth_to_color`，但不能据此推导SDK对象也有同名成员。
- **证据**：保存原始 JSON 与所用 profile；对齐/点云结果用同一组参数交叉核对。
- **失败分支**：某传感器无法启用 → 示例会警告并继续，得到的配对可能缺项，记录缺项。该示例的等待帧流程失败时，不能据其默认输出认定目标profile已经得到验证。

### SDK对象成员与导出字段

以当前固定的 [C/C++声明](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)、[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp)及[类型声明](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)为准。以下`cam`指`getCameraParam()`或`get_camera_param()`返回的`OBCameraParam`；不是自定义JSON或ROS消息。

| 含义 | C/C++成员 | Python成员 |
| --- | --- | --- |
| 深度内参、畸变 | `cam.depthIntrinsic`、`cam.depthDistortion` | `cam.depth_intrinsic`、`cam.depth_distortion` |
| 彩色内参、畸变 | `cam.rgbIntrinsic`、`cam.rgbDistortion` | `cam.rgb_intrinsic`、`cam.rgb_distortion` |
| 深度→彩色外参对象 | `cam.transform` | `cam.transform` |
| 外参旋转 | `cam.transform.rot`：9元素数组，行优先3×3 | `cam.transform.rot`：形状`(3, 3)`的NumPy数组 |
| 外参平移，mm | `cam.transform.trans`：3元素数组 | `cam.transform.transform`：形状`(3,)`的NumPy数组 |
| 对应参数的镜像标志 | `cam.isMirrored` | `cam.is_mirrored` |

Python的两层`transform`含义不同：外层是外参对象，内层是其平移数组。直接取得`get_extrinsic_to()`返回值`ext`时，使用`ext.rot`和`ext.transform`。官方示例把`rot`转成NumPy数组再`reshape(3, 3)`，其注释称形状`(9,)`；固定绑定实际返回`(3, 3)`，reshape两者都可接受，不能从该注释推断运行时是一维数组。C/C++使用`ext.trans`，不套用Python成员名。

`depth_to_color`是下文ROS外参话题名，也可作为应用自选的导出字段；当前两种语言的`OBCameraParam`都没有该成员。生成调用或保存字段前，区分对象类型、所属类和导出格式；版本变化时重新核对声明。

SDK v2还可直接从选定的VideoStreamProfile读取 `getIntrinsic()`、`getDistortion()`，通过深度profile的 `getExtrinsicTo(colorProfile)`获得指定方向外参；Python对应 `get_intrinsic()`、`get_distortion()`、`get_extrinsic_to()`，见 [StreamProfile.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/StreamProfile.hpp)。这些接口声明不要求先取得一帧；必须先确认profile属于目标设备及计划使用的配置。查询成功与实际起流后profile/图像几何一致性分别验证，不能把示例的开流步骤当作全部标定读取API的硬性前提。

[原始/对齐后畸变状态表](../../upstream/OrbbecSDK_v2/docs/tutorial/orbbec_camera_distortion.md)区分原始深度、彩色、硬件D2C、软件D2C/C2D和点云；例如Femto与330列出的状态不同。依设备、流和处理阶段选择模型，不默认所有原始深度都已去畸变，也不对已校正数据重复套畸变。表中`/`不自动当作支持或不支持结论，实际profile与处理链仍须记录。

若任务同时采集IMU并要求保存其标定，按[IMU标定字段](imu.md#保存所选profile的标定)读取所选ACCEL/GYRO profile；视频内参或深度→彩色外参不能代替它们。导出后将文件字段与匹配版本的结构声明逐项核对，包括畸变`model`与数组元素数，不能把示例终端打印的字段子集当作完整参数集。

<a id="active-capture-calibration"></a>

### 采集时绑定帧、标定与外参 / Bind frames to calibration during capture

- 保存用于独立复算的深度样本时，一并保存实际输入帧的尺寸、profile、帧号或时间戳、内参、畸变模型及参数和本帧比例或已核实的发布单位。点云使用对齐或其他几何变换后的深度时，另取该输出的标定及比例。标定在同一配置内可共用一条记录，每份样本应引用该记录。配置或处理路径改变时重新核对。
- ROS 2 保存实际图像路径对应的 [CameraInfo](#ros-camera-calibration)，并保留两条消息的 `header.stamp`、`frame_id` 及尺寸。发布者为配对消息使用同一采集时间时按 stamp 配对。其他情况记录发布者和标定适用的配置及关联依据。
- 综合采集若要求活动传感器外参，按参与的深度、彩色、左右 IR、ACCEL/GYRO 和任务约定的目标坐标系列出所需变换。对同设备用实际源/目标 profile 查询接口可提供的外参；可用一个共同参考系表示各所需变换。保存源、目标、方向、旋转、平移单位及关联的 profile。缺失或读取失败时列出具体变换并保留错误。

Save the calibration with the depth sample used for independent reprojection. Include the actual supplying frame's profile, dimensions, frame number or timestamp, intrinsics, distortion model and coefficients, and depth scale or verified publisher units. Obtain the calibration and scale of the transformed depth if it supplies the point-cloud pixels. A stable configuration can share one saved calibration record across samples when each sample identifies that record. Recheck it after configuration or processing changes.

For ROS 2, preserve the CameraInfo for the actual image path, including both messages' stamps, frame IDs and dimensions. Match stamps when the publisher sets the same acquisition time for the pair. Otherwise identify the publisher and record why that CameraInfo applies to the frame's configuration. When the task requires active-sensor extrinsics, list the required transforms for the participating video and IMU profiles and the task reference frame. Record source and target profiles, transform direction, rotation, translation units and any unavailable reads.

### 图像几何改变后的参数与像素

SDK 更改输出图像几何后，按上文的[活动视频流标定](#按当前流的分辨率读取相机内参--read-intrinsics-for-the-active-stream-profile)读取处理后的帧参数。记录输出宽高、处理顺序和坐标系，并用独立对应点验证。

若客户是在NumPy/OpenCV或显示层自行改变像素，SDK并不知道这次变换，重新查询原Frame不会自动得到新数组的标定。一个直接可用的方案是保留原始图像、原标定与变换链，将检测/点击位置逆映射到原图，再取得对应有效深度并投影。下表为客户侧纯像素重排的数学关系：原图宽W、高H，原图和显示图都以左上角为原点，整数像素索引从0开始；`(ud,vd)`为显示位置。

| 客户侧操作 | 显示尺寸 | 逆映射到原像素 `(u,v)` |
| --- | --- | --- |
| 水平镜像 | W×H | `(W−1−ud, vd)` |
| 上下翻转 | W×H | `(ud, H−1−vd)` |
| 顺时针90°旋转 | H×W | `(vd, H−1−ud)` |
| 180°旋转 | W×H | `(W−1−ud, H−1−vd)` |
| 顺时针270°旋转 | H×W | `(W−1−vd, ud)` |

这些公式不规定设备属性的旋转方向，也不适用于含缩放、裁剪、去畸变或透视变换的整个处理链。组合操作按相反顺序逐步求逆，每一步使用该步输入尺寸；SDK已处理的图像不得再次逆映射同一次变换。RGB位置仍须通过对应深度的对齐/投影关系取值，不因完成显示逆映射便直接索引原始深度。

逆映射后使用原标定得到的XYZ仍属于原光学坐标系，不能因显示旋转而额外旋转XYZ或改TF。若客户要求新的虚拟相机坐标系，则需同时定义其像素模型、内外参和坐标变换；单独交换宽高、fx/fy或主点不足以证明模型正确。验收选择非方形图像、非中心点和边界点，比较显示前后同一物理点的XYZ，并检查组合变换与无效像素；只看显示朝向正确不算几何验证。

## 2. “重新标定”

重新标定指**重新估计**内参/外参（例如出厂标定损坏、装配变化、需要更高精度）：

- 先用上述读取接口导出当前参数与设备信息，作为基线。
- 标定算法（棋盘格/Charuco + OpenCV `calibrateCamera`、`stereoCalibrate`）属于用户侧或官方工具能力；官方示例只提供读取，不提供完整重标定流程。
- 存根中的 `OB_PROP_ON_CHIP_CALIBRATION_*`、`OB_STRUCT_BASELINE_CALIBRATION_PARAM` 是三类不同入口，不能合并成“片上/基线标定会改设备状态”。按固定 SDK 源码摘录（[source-permissions](../../upstream/official-guides/device-calibration/source-permissions.md)）：
  - **1002 基线参数是只读读取**：结构 `{float baseline; float zpd;}`，写入直接抛 `Baseline params readonly!`；305、330 非网口/网口均 `r/r`。Python `get_baseline()` 返回该结构对象（pybind 属性），不是浮点或 tuple。baseline 为 `baseline*unit`，按其单位注释推导为毫米；zpd 单位未明确。
  - **209 健康值（`r/r`）**：注释范围 0.0–1.5 只是接口定义，不是合格阈值。
  - **210 启用（`rw/rw`）**：设为 true 不等于一次标定完成；完成状态、持久化、开流要求与恢复方法缺已核证据。
  - 335Le 的 Ethernet 路径（`G330NetDevice`）只注册 1002 只读，未注册 209/210；仅说明该固定 SDK 网络路径未暴露，不推断硬件无此功能。
- **区别**：1002 读取与 209 查询是只读操作；210 启用及任何参数写回才可能改变设备状态，按任务已有明确授权执行，记录恢复方法，并在之后独立用深度量测验证。
- 客户需要正式片上标定流程而缺场景、时序、阈值与恢复条件时，记录具体资料/输入缺口，不猜参数；读取/存储成功不能替代设备端标定。ROS 用户29数的存储与 CameraInfo 细节见下文，与本节的设备端标定分开。
- 标定写入系统后应重新读取并与目标值核对，再做几何验证（如已知距离平面的深度误差）。
- **证据**：基线参数、标定过程原始图、新旧参数差异、验证误差。不能仅凭“写入成功”称标定精度合格。

## 深度单位、光轴深度与空间距离 / Depth units and optical coordinates

### 深度图与点云的单位 / Depth image and point cloud units

SDK 深度原值乘本帧的 depth scale 得到毫米；SDK 点云坐标使用点帧自己的位置比例。固定 ROS 2 驱动发布数值深度图时已应用深度比例，发布的 PointCloud2 XYZ 以米表示。接入现有测量模块时，先核对发布者、编码和实际使用的流配置。彩色化的深度预览用于显示。

For SDK raw depth, multiply the pixel value by the frame’s depth scale to obtain millimetres. SDK point clouds carry a separate coordinate scale. The pinned ROS 2 wrapper applies depth scale before publishing its numeric depth image and publishes PointCloud2 coordinates in metres. Check the image encoding and publisher before converting. [SDK frame API](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Frame.h) · [Python depth frame binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp) · [ROS 2 wrapper](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)

Axial depth Z equals the distance from the optical centre only on the optical axis. 完成单位转换后，按[光轴深度与空间距离 / axial depth and Euclidean range](#depth-axis-and-range)确定测量模块需要的是深度坐标还是光心到目标点的距离。

<a id="depth-axis-and-range"></a>

### 中心像素与光轴深度 / Optical-axis depth at the centre pixel and Euclidean range

Axial depth Z equals the distance from the optical centre only on the optical axis. The centre pixel can differ from the calibrated principal point. For range, deproject the pixel with the matching camera model and take the norm of XYZ. After a resolution change, check the active profile, intrinsics, distortion and optical frame. For aligned data also check the source and target profiles and their transform. [Projection API](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Utils.h) · [CameraInfo fields](../../upstream/common_interfaces/sensor_msgs/msg/CameraInfo.msg)

中心像素与标定主点可能有偏差；沿光轴的深度 Z 与点到相机的欧氏距离仅在光轴上相等。切换分辨率后，重新确认当前内参、畸变及坐标系，对齐图还须核对源与目标 profile。要得到该像素到相机光心的距离，使用对应相机模型把有效像素和深度反投影为 XYZ，再求向量长度。

<a id="3-像素投影与两点测距"></a>

## 3. 深度图测距、畸变与反投影 / Measure distance from depth pixels with lens distortion

ROS 2 图像的像素测距使用与当前图像配对的标定消息。For ROS 2 pixel measurements, obtain the matching image geometry and frame transform from [CameraInfo and depth-to-color extrinsics](#5-ros-camerainfo外参消息与tf).

For the 3D distance between two pixels, use the intrinsics of the video frame being measured. Deproject both valid depth samples into the same optical frame before taking their Euclidean distance. See [active stream calibration](#按当前流的分辨率读取相机内参--read-intrinsics-for-the-active-stream-profile).

输入两个有效深度像素、对应帧的depth scale、内参/畸变和profile。先把原始深度转为明确单位，拒绝无效值、越界像素及深度边缘混合点。通过匹配的投影流程把两个点放在同一坐标系；固定SDK [Utils.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Utils.h)的二维到三维接口只接收内参和外参，**没有畸变参数**，不能假定自动校正任意畸变图。畸变像素需先按对应模型校正到所用内参的针孔坐标，并保留正确的源深度关系；已去畸变针孔输入可独立按 `X=(u-cx)*Z/fx`、`Y=(v-cy)*Z/fy`核对。

距离为 `sqrt((X1-X2)^2+(Y1-Y2)^2+(Z1-Z2)^2)`，保持XYZ统一单位。RGB点击位置必须先使用正确D2C/投影关系取得对应深度，不能把RGB坐标直接索引未对齐深度。保存像素、原始数值、scale、参数与两个XYZ；用已知长度/距离的目标在约定工作范围独立核验，报告无效点和误差，不把输出数字当作精度达标。

ROI轴向深度统计与ROI空间距离统计分别定义：轴向深度可对有效Z取中位数；空间距离应逐个保留有效像素的`(u,v,Z)`，用匹配模型转为XYZ并计算距离，再按需求汇总。不能把整个ROI的中位Z与未指定或随意选择的像素坐标组合，冒充该区域每点距离的中位数。如果使用中心射线与ROI中位Z作为估计，应明确这是近似量，并单独验证该场景下的误差。

## 4. 四类坐标转换的独立检查

[Utils.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Utils.h)提供2D→3D、3D→2D、2D→2D和3D→3D；2D输入带深度的接口明确要求毫米，先用实际depth scale换算。外参方向是source→target；源/目标profile与畸变模型分别记录。在源相机自身坐标系反投影时使用身份变换；传入depth→color外参得到的是彩色坐标系XYZ，不得再重复变换一次。

固定[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/utils.cpp)的模块函数采用下列位置参数；C++为`ob::CoordinateTransformHelper`的同名方法，并多一个输出点指针，见[Utils.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Utils.hpp)。`p2`是像素坐标，`p3`是物理XYZ，`z_mm`是源像素的轴向深度；3D坐标与外参平移保持毫米单位。

| 转换 | Python参数顺序 | 条件 |
| --- | --- | --- |
| 2D→3D | `transformation2dto3d(p2, z_mm, source_intrinsic, extrinsic)` | 无畸变参数，先满足针孔输入条件 |
| 3D→3D | `transformation3dto3d(p3, extrinsic)` | 输入必须是真实XYZ，不能把像素u/v当X/Y |
| 3D→2D | `transformation3dto2d(p3, target_intrinsic, target_distortion, extrinsic)` | 投影到目标相机，核对正向深度、畸变与图像范围 |
| 2D→2D | `transformation2dto2d(p2, z_mm, source_intrinsic, source_distortion, target_intrinsic, target_distortion, extrinsic)` | 有源深度和两相机模型；不等同于resize |

**失败返回按语言区分**：C接口检查bool与`ob_error`，C++检查bool及异常；false时不消费输出点。该固定Python绑定调用C++方法后丢弃bool，直接返回点对象，不能写成`success, point = ...`，也不能将“有对象且未抛异常”当作转换成功。先检查输入有效性，并做有限值、正向深度、边界与独立几何核对；这些检查也不能恢复已经丢失的底层状态。客户要求可靠区分所有转换失败时，须在工程适配中保留并暴露底层成功标记，或采用经过核对且明确返回状态的计算路径，不能只套异常捕获宣称闭环。

3D→3D可按 `p_target=R*p_source+t`独立核对，反向用 `R^T*(p_target-t)`且单位一致。3D→2D检查目标相机前方、图像边界及目标畸变；2D→2D必须有对应源深度，不能退化成宽高比缩放。用有效中心点、边界点、无效深度及目标视野外点分别检查，保留输入/输出和适用阈值。往返接近原点只能验证计算一致性，不能单独证明真实标定准确。

官方`16_coordinate_transform.py`用于演示接口调用：它直接将uint16深度值传入毫米参数，未乘`get_depth_scale()`；3D分支又把像素`(u,v)`与深度拼为`OBPoint3f`，没有先反投影。客户实际测距不能原样复用这些输入；仅在单位比例恰为1时省略比例才不会改变数值，仍应记录实际值。其紧密uint16 reshape也须由实际格式、长度和行布局确认。先从本帧获得正确XYZ，再作3D变换和投影，不能把该示例打印出的数字当准确测量。

### Positions, displacement and extrinsic translation

For camera centers, mounting references and multi-camera frames, label the physical point, the expressing frame and the length unit before combining values. The following relations follow from rigid-coordinate definitions; they do not supply missing calibration or mechanical axis definitions.

Let `c_A_M` and `c_B_M` be the positions of origins A and B expressed in the same mechanical frame M. Let `R_A_from_M` rotate vector coordinates from M into A.

| Requested quantity | Relation | Required information |
| --- | --- | --- |
| Displacement from A to B, expressed in M | `d_AB_M = c_B_M - c_A_M` | Both positions use the same origin, axes and units |
| Position of B's origin expressed in A | `C = R_A_from_M * d_AB_M` | The M→A axis rotation; use `C=d_AB_M` when axes are explicitly taken as identical |
| Coordinates of any physical point P in A | `p_A = R_A_from_M * (p_M - c_A_M)` | P's M coordinates and A's origin/axes in M |
| Translation in `p_B = R_B_from_A*p_A + t_B_from_A` | `t_B_from_A = -R_B_from_A*C` | C expressed in A and the A→B rotation |
| Inverse map / pose of B in A | `p_A = R_B_from_A^T*p_B + C` | The translation is C for this direction, even when the rotation is not identity |

Changing the origin subtracts the **new origin's position from every point**, then applies the axis rotation when required. Negating every table row instead reverses its position vector about the old origin. The negative sign in the translation formula follows from the specified source→target equation; it is not a rule for changing an entire position table.

Check the same physical points in both frames: B's origin has `p_A=C` and `p_B=0`, so `R_B_from_A*C+t_B_from_A=0`; A's origin has `p_A=0` and `p_B=t_B_from_A`. For a rotation matrix, the inverse is `p_A=R_B_from_A^T*(p_B-t_B_from_A)`. Test a non-origin point as well. These algebraic checks do not establish the accuracy of a real calibration.

Keep the source and target in every rotation label: `R_B_from_A` maps A coordinates into B; `R_A_from_B` is its transpose. A position vector can be a translation column in the appropriate direction; it is not universally forbidden. If evaluating a wrong candidate translation `t_wrong`, compute the residual `R_B_from_A*C+t_wrong` directly. The camera-origin baseline `||C||`, the translation error `||t_wrong-t_B_from_A||`, and the distance between other points are different quantities; do not substitute one for another.

Documented nominal axes may justify an identity rotation **within that nominal model**; the corresponding measured device rotation can still differ. Keep nominal geometry, confirmed mechanical definitions and device/profile calibration separate. Interpret a signed Z relative to its declared origin and positive axis; relating it to a glass or mounting plane additionally needs that plane's position in the same frame.

<a id="ros-camera-calibration"></a>

<a id="5-ros-camerainfo外参消息与tf"></a>

## 5. ROS CameraInfo、外参消息与TF / ROS 2 CameraInfo, depth-to-color extrinsics and optical frames

读取与当前图像配对的CameraInfo，保存`width/height`、`distortion_model/D/K/R/P`、ROI、binning及光学`frame_id`。同一 raw `Image` 核对 `len(data) == height * step`（`step` 含行填充 / includes row padding）。[CameraInfo定义](../../upstream/common_interfaces/sensor_msgs/msg/CameraInfo.msg)分别定义原始图像内参K、畸变D、校正旋转R和校正图像投影P。对齐、去畸变、裁剪和外部CameraInfo覆盖都可能影响数据路径，比较SDK参数前先确认处理阶段和profile。光学轴X向右、Y向下、Z向前，与机械安装坐标及普通机器人坐标分别处理。

**按实际图像核对投影 / Validate the projection for the received image.** `K` 属于原始图像，`P` 左上 3×3 属于校正图像，两者的焦距和主点可以不同。固定 wrapper 的 [convertToCameraInfo](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp#L91) 生成默认内参时复制 `K` 到 `P` 左上 3×3。检查客户实际话题时，按原始或校正图像使用对应投影，并核对所用外部标定、ROI 与 binning。 The default conversion copies `K` into `P` for that path. The [message definition](../../upstream/common_interfaces/sensor_msgs/msg/CameraInfo.msg) allows rectified focal lengths and principal points to differ from the raw intrinsics.

固定wrapper在启用depth、color及`enable_publish_extrinsic`时发布当前命名空间下的`depth_to_color`。通过[消息定义](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/msg/Extrinsics.msg)及[转换实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp)核对：rotation按SDK数组顺序复制（行优先3×3），translation将SDK毫米除1000后发布为米。该消息不是TransformStamped，只有一个描述性`header.frame_id`，不能从它猜TF的父子帧，也不能把其header时间当图像曝光时间；该转换函数未设置stamp。

[节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)在外参查询抛错时会记录错误，并继续使用单位旋转和零平移发布。因此外参消息存在、数值有限甚至为身份矩阵，都不足以证明读取了有效标定。核对同次启动日志、实际depth/color profile与SDK查询；真正的身份外参需有直接依据，不能把所有零平移都判为坏值，也不能忽略错误回退。将坐标用于客户TF时明确source→target及其逆变换，核对`/tf_static`中的真实光学帧链，避免重复套用光学轴转换。

<a id="ros-image-and-calibration-checks"></a>

### 同一发布分支的图像和标定检查 / Check the matched ROS image payload and calibration message

先在同一相机命名空间和同一流中按采集时间配对原始 `Image` 与 `CameraInfo`。对固定 wrapper 同一次发布的消息，检查分支、光学帧、尺寸以及实际收到的原始负载。`step` 包含行填充。For an Image and CameraInfo emitted together by the wrapper, check the received payload as well as metadata. [固定版 Image 原文](../../upstream/common_interfaces/sensor_msgs/msg/Image.msg#L21-L26)

```python
# Match a stream's Image and CameraInfo with TimeSynchronizer or ExactTime.
# The pinned publisher uses the same stamp. A frame-period tolerance does not prove identity.
checks = {
    "acquisition_stamp": image.header.stamp == camera_info.header.stamp,
    "optical_frame": image.header.frame_id == camera_info.header.frame_id,
    "published_size": (image.width, image.height) == (camera_info.width, camera_info.height),
    "raw_payload": min(image.width, image.height, image.step) > 0
    and len(image.data) == image.height * image.step,
}
```

检查通过后，再根据当前编码和实际处理阶段核对畸变模型与投影。转码、裁剪或压缩后使用对应分支的几何和负载定义。Compare the actual calibration and projection after the pairing and payload checks.

**同帧配对 / Same-frame pairing.** 固定 wrapper 给同一帧的两条消息填写相同时间戳。Use `TimeSynchronizer` or `ExactTime` for one stream’s `Image` and `CameraInfo`. A frame-period tolerance alone does not prove identity. Use approximate timing only for independently stamped streams after checking the clocks and correspondence. [同帧赋值 / Same-frame publisher](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L7455-L7585)

**双流重投影 / Depth-to-color reprojection.** 先核对发布者和编码。固定 wrapper 的数值 `16UC1` 深度按 `Z_m = sample / 1000.0` 由毫米换算为米；发布单位已经是米时直接用原值。用深度标定反投影出以米表示的 `p_depth`，再按 `p_color = R * p_depth + t` 转到彩色光学帧。For the pinned wrapper's numeric `16UC1` depth in millimetres, divide the sample by 1000 before deprojecting. The published `depth_to_color` translation is already in metres. 随后用该彩色图对应的标定投影；已配准图像以实际输出几何为准。 [深度图单位 / Depth units](ros2-consumer.md#cloud-units) · [固定外参转换 / Extrinsic conversion](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp#L296-L307)

<a id="ros-tf-direction-frame-conventions-and-static-transforms"></a>

### ROS 2 TF 父子坐标系和静态变换 / TF direction, parent and child frames

给定从 A 点坐标变换为 B 点坐标的外参，父帧 B、子帧 A 的平移是 A 原点在 B 中的位置。交换父子时旋转和平移都要求逆。SDK 若用毫米，发布 ROS TF 前先换算为米。

For `p_B = R_B_from_A*p_A + t_B_from_A`, a TF with **parent B / child A** stores `(R_B_from_A, t_B_from_A)`. **Parent A / child B** stores the inverse `(R_B_from_A^T, C)`, where `C=-R_B_from_A^T*t_B_from_A`. Translation is the child origin expressed in the parent frame. Convert SDK/table millimetres to ROS metres; derive the quaternion from the rotation for that same parent/child pair. Publishing a matrix with swapped frame names does not invert it.

固定[驱动的发布实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)在 `publish_tf=false` 时直接返回。启用后，`tf_publish_rate` 为正则周期性发布到动态 TF，否则发送静态 TF。按本次节点配置检查对应话题及实际父子帧，留意其他发布者和已有监听器缓存。
With `publish_tf` disabled the driver skips its transform broadcasts. When enabled, check the requested edge on static TF at the default rate of zero, or on dynamic TF at a positive rate. A fresh listener helps distinguish current broadcasts from transforms cached before restart.

The [ROS reference note](../../upstream/official-guides/ros-tf/conventions.md) records the checked interface and conventions. In the Humble `tf2_ros static_transform_publisher` CLI, frame options are **`--frame-id` and `--child-frame-id`**; the underscores in message members `header.frame_id` and `child_frame_id` are not the command-line spellings. Use the installed distribution's `--help` before constructing a command; pass translation in metres and the quaternion as `--qx`, `--qy`, `--qz`, `--qw`.

REP 103 optical axes are relative to the camera (right, down, forward); they do not fix the camera's mounting orientation in a mechanical or world frame. An optical axis may point upward in that frame. Axis alignment with M alone does not classify a frame as a body frame. When changing from optical frames to link frames, use the full chain `T_Blink_from_Alink = T_Blink_from_Bopt * T_Bopt_from_Aopt * T_Aopt_from_Alink`; even with coincident origins, rotating the parent basis changes the translation's components. A rigid camera-to-rig edge remains static when the entire rig moves; only relationships that vary relative to each other require dynamic transforms.

## 6. 把标定结果接入客户工程

先区分客户要求的是读取已有参数、保存一组参数、替换某个算法的输入，还是重新估计参数并改善几何结果。工厂标定、主机文件、ROS CameraInfo和设备用户区有不同消费路径，写入其中一个位置不代表其他位置会自动更新。

- **已有C++/Python处理程序**：在实际投影、去畸变或配准调用处确认参数来源、profile、模型和单位；将经过核对的结果接到该消费点。保存文件或打印矩阵还没有改变算法输入。若继续使用SDK内部处理器，必须核对它是否提供并实际使用该参数入口，不能假设修改主机JSON即可替换设备或处理器的标定。
- **ROS外部CameraInfo**：固定wrapper的公开[参数说明](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/launch_parameters.md)给出`color_info_url`和`ir_info_url`。先准备匹配实际图像profile的CameraInfo文件，再在客户启动配置中设置对应入口，检查加载错误和发布消息；流程沿用[参数生效指南](ros-launch-configuration.md)。不能用另一设备、另一分辨率或演示数字生成一个看似有效的文件。
- **设备用户区**：435Le的公开服务仅提供存储路径，使用范围、共享存储覆盖及读回条件见[维护指南](maintenance.md#ros用户标定存储的型号边界)。从用户区读取后，由客户消费者明确采用；写入不自动替换工厂参数。
- **设备端重新标定**：仍须取得该型号和版本的正式场景、步骤、合格标准及恢复方法，不能用上述存储或消息覆盖路线冒充设备标定完成。

固定`ob_camera_node.cpp`的`setupCameraInfo()`只在相应URL非空时创建管理器；发布图像时仅在管理器报告已标定后采用外部CameraInfo，否则走当前profile参数转换。此处`color_info_url`用于`COLOR`，`ir_info_url`同时用于`INFRA1`、`INFRA2`及`DEPTH`分支，不能当成每个传感器可独立提供一份标定的入口。该覆盖分支会把消息宽高改为当前图像宽高，却没有按新尺寸缩放所加载的K/P；宽高看起来匹配也不证明矩阵正确。启用左右IR时，右IR分支还会按左右profile外参改写P中的平移项。多流工程须逐话题核对最终K/D/R/P及其几何含义，不能只检查配置文件已被读取。

验收按原请求进行：参数读取核对设备身份和profile；存储核对完整读回、精度和请求的持久性；接入核对实际消费点及修改前后的输出；重标定/精度改进还需独立目标与预先确定的误差要求。保留原工程的发布、保存和退出行为。资料缺失或输入无法满足条件时记录具体未完成项，不能把“发现限制”记为功能适配成功。

### Gemini 305 双目彩色参数 / Gemini 305 dual-colour calibration

使用 `Dual Color Streams` preset 时，分别打开左右彩色 profile，各取内参，再取指定方向的双目外参。旧版本曾返回相同内参并且取外参失败；SDK v2.8.6 的发行说明明确加入这个 preset 的双彩标定参数读取。报告中写明实际版本、preset、左右流和变换方向。For the Gemini 305 dual-colour preset, query the two active colour profiles separately on a release that supports this calibration. Identical numbers alone cannot validate a stereo transform. [Issue 137](https://github.com/orbbec/OrbbecSDK_v2/issues/137) · [v2.8.6 发行记录](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.8.6)

若用多台相机并发生成点云，v2.8.6 的发行记录也列出 `PointCloudFilter` 的线程安全修正。旧版出现并发异常时，用同一份输入做串行对照；升级后逐机核对帧来源、点云形状和坐标系。For concurrent point-cloud processing, compare serial and parallel output on the same input and identify the loaded SDK version. [Issue 142](https://github.com/orbbec/OrbbecSDK_v2/issues/142) · [v2.8.6 发行记录](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.8.6)
