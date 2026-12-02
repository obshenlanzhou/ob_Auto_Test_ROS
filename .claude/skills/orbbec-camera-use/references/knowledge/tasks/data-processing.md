# 数据处理：对齐与点云

**入口**：官方示例 [beginner/03_color_and_depth_aligned.py](../../upstream/pyorbbecsdk/examples/beginner/03_color_and_depth_aligned.py)、[05_point_cloud.py](../../upstream/pyorbbecsdk/examples/beginner/05_point_cloud.py)、[advanced/16_coordinate_transform.py](../../upstream/pyorbbecsdk/examples/advanced/16_coordinate_transform.py)、[08_custom_filter_chain.py](../../upstream/pyorbbecsdk/examples/advanced/08_custom_filter_chain.py)；复用程序 [examples/reused/python/sdk_capture.py](../../examples/reused/python/sdk_capture.py)（Align→PointCloudFilter→npy/PLY）。

## 先区分视差转深度与D2C

手册的Disparity to Depth是把视差转换为深度；Depth to Color则将深度与彩色像素几何对齐。前者处理数值含义，后者处理坐标对应，不能互换配置。

固定[Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)定义两项：`OB_PROP_DISPARITY_TO_DEPTH_BOOL`为true选择设备转换、false切到软件转换路线；`OB_PROP_SDK_DISPARITY_TO_DEPTH_BOOL`控制SDK软件转换。只把前者设为false不等于禁用全部转换。先按当前设备查询两项权限、原值和适用流状态，再明确客户要求硬件转换、软件转换还是保留视差；不要靠帧被命名为Depth或使用16位格式推断它已是物理深度。

固定[ROS节点](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)的`disparity_to_depth_mode`在有depth传感器且两项属性均可读写时，使用以下组合：`HW`先关SDK转换再开设备转换；`SW`先关设备转换再开SDK转换；`disable`将两项都关闭，然后分别读回核对。无效模式保留默认并告警，条件不满足也不能把launch参数值当作已经生效。多个setter不是事务，部分失败时记录实际两项状态，不宣称已经切换完整路线。

客户需要距离、D2C或点云时，验证本次输出确为对应profile的有效深度及scale，再送入原消费者；客户明确要视差时按匹配算法/格式定义消费，不把视差像素乘一个深度scale当毫米。`DisparityTransform`是另一个可选滤波器入口，固定[Filter.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Filter.hpp)通过私有滤波器工厂创建；须核对发行扩展、实际schema和转换方向，不能因类名存在就假定所有版本/设备可直接使用。

<a id="先确定客户需要的数据"></a>

## XYZ 与 XYZRGB 的输入和对齐方向 / Select the source streams for a true colored point cloud

A colored XYZ/RGB point cloud requires both depth and corresponding color samples. Align to the specified camera frame and preserve the original depth before alignment. Compare the output colors with the source image at corresponding points.

对齐图像、深度点云、彩色点云是不同输出。原始深度光学系下的XYZ可直接由有效DepthFrame生成`POINT`，不必为了复用示例而启动彩色或先做D2C；要求彩色相机坐标系时则明确转换方向。将结果接入客户原消费者，参考程序仅作起点。

**输入**：实际目标profile、帧数据及标定；双流处理还需明确时间配对与对齐目标。FrameSet是容器，可能缺流；[聚合模式与帧同步](stream-configuration.md#默认配置帧聚合与同步)分别设置和记录，ALL_TYPE要求全部已启用类型，不能据同一FrameSet宣称物理曝光同步。检查各流非空、实际格式/尺寸、时间域及本次配对条件，不重复使用上一轮缓存补缺帧。

<a id="point-cloud-source-evidence"></a>

### 采集前确定点云输入和取证范围 / Plan point cloud inputs and evidence before capture

XYZRGB需要完整彩色/深度及正确几何对应，缺彩色不能静默改成交付无色点云。先按输出要求确定 XYZ 或 XYZRGB，并保留对应的原始输入。交付彩色 PLY 时，先按[写出兼容性](#colored-ply-writer)选定写出路径，再用独立读取器检查最终文件的坐标、单位和颜色，并对照同次采集的输入。[点云文件读回](developer-tools.md#verify-exported-cloud)

1. **确定并交付投影依据。** 从实际提供像素的深度帧或配对的 ROS CameraInfo 取得当前 profile 的标定。自行按针孔模型计算 XYZ 前，确认该输入已校正、该流无畸变，或已按匹配模型处理畸变。在产物元数据或交付说明中记录投影模型和适用依据，例如 profile 的读回或匹配型号与流处理路径的[官方说明](calibration.md#按当前流的分辨率读取相机内参--read-intrinsics-for-the-active-stream-profile)。随包的[畸变状态表](../../upstream/OrbbecSDK_v2/docs/tutorial/orbbec_camera_distortion.md#L8)列出 Gemini 336 的原始深度无畸变，彩色流的条件另查。使用 SDK 点云接口时，记录输入 profile、处理路径和输出坐标系。
2. **在采集时保存同源证据。** XYZ 保留同次深度样本、实际尺度、内参、投影依据和顶点到源像素的映射或重建规则。XYZRGB 再保留原始深度、实际送入点云生成器的对齐深度及其标定、profile 和尺度，以及对应彩色帧。按[采集时的标定绑定](calibration.md#active-capture-calibration)保存证据，包括任务要求的活动传感器外参。用[同源核对](../data-validation.md#same-source-aligned-cloud-check)或与实际点序及几何相符的读取器检查 XYZ 和 RGB。
3. **按输出路径确定单位。** 自行反投影时，用已核实的深度单位生成所需单位的 XYZ。SDK 点帧则[单独读取点坐标比例](#点格式单位与颜色)，与输入深度帧比例分别记录。ROS 2 点云按[实际发布者及 frame_id](ros2-consumer.md#pointcloud2-units-and-order)核对。

Plan the evidence before capture, then confirm the projection for the actual depth profile before processing. If computing pinhole XYZ yourself, establish that the input is rectified or distortion-free, or use its matching lens model. Record the projection basis in the handoff or metadata, citing the profile readback or official documentation for the matching model and stream path. [Bind the depth sample to its actual calibration and scale during capture](calibration.md#active-capture-calibration) and preserve the vertex-to-pixel mapping or reconstruction rule. For XYZRGB, also preserve the aligned depth actually passed to the point-cloud generator with its calibration, profile and scale, plus the matching color. Read coordinate scale from the SDK points frame separately from depth scale, or verify the units of the actual ROS publisher. Choose a [compatible writer for colored PLY](#colored-ply-writer) and use an independent reader to compare the saved result with the matching capture inputs.

### Python 软件对齐后生成 RGB 点云 / Generate a colored point cloud from an SDK frameset

下面是软件D2C后生成RGB点云的局部调用，使用已导入的`pyorbbecsdk as ob`和客户已取得的FrameSet；按固定[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/filter.cpp)调用。创建与配置放在处理循环外，明确本例要求输出匹配目标分辨率、颜色不归一化：

```python
align = ob.AlignFilter(align_to_stream=ob.OBStreamType.COLOR_STREAM)
align.set_match_target_resolution(True)
pc = ob.PointCloudFilter()
pc.set_create_point_format(ob.OBFormat.RGB_POINT)
pc.set_color_data_normalization(False)
```

每次处理前确认本次color/depth均存在且满足上面的输入条件；缺失时按客户应用的有界等待/错误流程处理。关键输出检查为：

```python
aligned = align.process(frameset)
if aligned is None:
    raise RuntimeError("D2C produced no output")
aligned_frames = aligned.as_frame_set()
if aligned_frames.get_depth_frame() is None or aligned_frames.get_color_frame() is None:
    raise RuntimeError("D2C output is missing a required stream")
points = pc.process(aligned_frames)
if points is None or points.get_format() != ob.OBFormat.RGB_POINT:
    raise RuntimeError("Expected RGB point cloud was not produced")
mm_per_coordinate = points.as_points_frame().get_position_value_scale()
aligned_depth = aligned_frames.get_depth_frame().as_depth_frame()
aligned_profile = aligned_depth.get_stream_profile().as_video_stream_profile()
aligned_intrinsics = aligned_profile.get_intrinsic()
aligned_mm_per_depth_unit = aligned_depth.get_depth_scale()
```

这段不是完整采集程序，也不单凭非空判定几何正确。使用[既有Frame所有权和退出流程](frame-lifetime.md)，在客户异常路径收尾。

独立`AlignFilter`返回的输出帧有自己的profile语义。复核对齐后点云时，从该输出帧读取内参和深度scale；原Pipeline的`get_camera_param().depth_intrinsic`不能直接充当颜色坐标系下对齐深度的内参。出现XY残差时先核对输入像素域、对应内参、点坐标系和比例，不把残差未经验证地解释为视差修正，也不能改为只检查Z来宣称XYZ一致。

已有工程保留同源对齐深度、彩色字节和完整元数据后，可按[同源点云检查](../data-validation.md#same-source-aligned-cloud-check)调用现有读取器，返回逐轴XYZ及真实RGB差异。先确认其针孔模型和逐行点序适用于当前输出；其他投影、抽降或重排须使用对应映射，结构检查成功不能代替这一步。

**输出**：对齐后的深度（语义已改变，不是原始深度）、XYZ 或 XYZRGB 点云。

**证据要求**

- 记录对齐方向（depth→color）、点坐标单位（按当前 PointsFrame 的坐标比例换算，深度帧比例另记，不默认 mm；ROS PointCloud2 为 m，见 [ros2-consumer.md](ros2-consumer.md)）、无效点表示。
- 独立读取器检查：有限坐标比例、`z>0` 点数、Z 范围合理；与源帧对应对照。颜色种数/非灰度只反映场景内容，不是有效颜色的通用判据；要证明颜色链路，应比对同一帧的源 RGB（颜色值一致）或在已知多色目标前采集。
- 保存后打开实际写出的文件独立检查 XYZ 坐标和单位；彩色点云还要将 RGB 与对应源像素对照。操作见[点云文件读回](developer-tools.md#verify-exported-cloud)。几何精度另以独立参照验收。
- 保留原始未对齐深度，不覆盖。

**失败分支**

- SDK原生ASCII PLY通用读取器读不出：客户允许binary时可切换该输出；明确要求ASCII时按公开PLY格式修正写出，不能以binary替代原任务。用独立读取器核对所需XYZ/RGB。
- 点云颜色全为常量/默认值：检查 FrameSet 是否同时含 color/depth，并比对同帧源 RGB。若源图本就为常量或黑色，不能据此认定颜色链路错误；也不能改色来通过检查。
- 坐标为 0 或极大：深度无有效值或单位错误；分别核对 PointsFrame 坐标比例和 DepthFrame 深度比例。
- 时间配对不符：检查帧同步设置、聚合模式、时间域和各流实际时间；启用`enable_frame_sync()`本身不证明达到配对阈值，更不能消除物理曝光差异。
- 设备不支持硬件对齐：客户允许软件路线时可改用SW并注明；明确要求HW时仍未完成，不能自行改变目标。

<a id="colored-ply-writer"></a>

## ASCII彩色PLY的写出兼容性

在选择彩色 PLY 写出器时，先确认客户下游接受的编码。客户允许且读取器支持二进制时，优先用二进制并严格读回。使用受影响的 SDK 路径时，C++ [`PointCloudHelper::savePointcloudToPly`](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Utils.hpp) 的 `saveBinary=false` 会选择有缺陷的 ASCII 彩色分支。客户明确要求 ASCII 时，使用下游兼容、每行写出一个完整顶点的写出器，并用[严格结构检查](capture.md#独立检查命令)读回包含 XYZ 和 RGB 的代表样本。

Choose the colored PLY writer before capture when the delivery format is known. Prefer binary if the customer and downstream reader accept it. On the affected SDK path, `saveBinary=false` in C++ `PointCloudHelper::savePointcloudToPly` selects the broken ASCII RGB writer. If ASCII is required, use a writer that keeps all properties of each vertex on one line. Reopen a representative colored export with a strict reader before relying on the writer for delivery.

固定SDK提交`f5d59930ccb9a189f200e58fba4e2ae42664792d`的`src/shared/utils/PointCloudSaveUtil.cpp`存在格式问题：头部声明每个顶点包含XYZ和RGB共6个属性，但ASCII分支在XYZ后提前换行，RGB另占一行。[原文摘录](../../upstream/official-guides/known-public-fixes/sdk-ascii-ply.md)保留原行号，[完整上游文件](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/shared/utils/PointCloudSaveUtil.cpp)可核对实现。SDK 2.10.6 的 Ubuntu x86-64 实机导出也复现了分行。其他发行物按实际加载的库及写出结果核对。

若客户要求ASCII，保留此格式，在其现有保存流程中修正顶点序列化，或改用已核对的PLY写出器。标准头部按顺序声明`x y z red green blue`时，每个顶点以空格分隔写完整6个值，**最后才换行**；不要先写一行XYZ再写一行RGB。若维护匹配源码，改动落在该ASCII顶点循环，不必改相机采集、点云算法或二进制格式分支。[PLY格式说明](https://sites.cc.gatech.edu/projects/large_models/ply.html)解释头部元素、属性顺序与正文的对应关系。

接入时同时保持下列条件：

- 头部`format`与实际ASCII/二进制编码一致，`element vertex N`等于真正写出的顶点数量；仅XYZ时不声明RGB。若原任务含网格，保留face列表及其索引关系，不能只修顶点便丢掉面。
- XYZ按本页的点格式和scale规则取得并记录单位；RGB按当前归一化设置转换为头部声明的`uchar`整数，不能直接把SDK中的float RGB字节当作3个uchar，也不凭裁剪越界颜色掩盖上游错误。
- ASCII 写出坐标时为源类型保留足够有效数字。C++ 使用 `std::defaultfloat` 和 `std::setprecision(std::numeric_limits<float>::max_digits10)` 可往返保存 SDK float 坐标。如果在 double 中换算并交付 double 属性，使用相应的 double 精度。Read the final ASCII PLY back against the source points. Six significant digits can lose XYZ precision even when every vertex has six fields.
- 从源点数组写出完整顶点，保留约定的无效点/过滤策略；不靠给坏文件每两行机械拼接来修复任意PLY，文件可能还含其他属性、面或截断数据。
- 保留真实黑色及其他颜色值。修复格式不改变相机数据；按[同源数据核对](../data-validation.md#标定对齐与点云)检查导出值，不能以颜色非零或颜色种数替代一致性比较。
- 关闭并重读最终文件，检查属性顺序、点数、坐标与颜色和源数组一致，再让客户实际读取器消费。对于该分行问题，要验证读取器能够识别不完整顶点记录；某个宽容读取器能读、返回布尔成功或文件非空均不能单独证明输出契约正确。

二进制输出仍须按实际文件布局读回。用[文件结构检查](developer-tools.md#verify-exported-cloud)和[同源复算](../data-validation.md#same-source-aligned-cloud-check)分别核对最终产物。

<a id="点格式单位与颜色"></a>

## 导出并检查 XYZ 或 XYZRGB 点云的坐标、单位与颜色 / Export and verify a colored point cloud

点云比例与输入DepthFrame比例分别读取，不能把原始depth scale重复乘到已生成的XYZ。需要保存时调用匹配版本的`save_point_cloud_to_ply`并独立读回；不默认覆盖已有文件。
C++ 使用匹配版本的 [PointCloudHelper::savePointcloudToPly](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Utils.hpp)，Python 的[公开示例](../../upstream/pyorbbecsdk/examples/beginner/05_point_cloud.py)向 `save_point_cloud_to_ply` 传入目标路径和实际点云帧。

Keep the original unaligned depth. For a colored cloud, preserve the aligned depth and the matching color image as well. Decode the saved PLY with an [independent point cloud reader](developer-tools.md#verify-exported-cloud). Check the XYZ scale and coordinate frame against the source depth, then compare RGB with corresponding source pixels. Use the point frame's coordinate scale for XYZ and the depth frame's scale for depth samples.

ROS 2 点云读回用实际的 `header.frame_id`、[PointCloud2 布局](../../upstream/common_interfaces/sensor_msgs/msg/PointCloud2.msg#L9-L23) 和 [PointField 类型](../../upstream/common_interfaces/sensor_msgs/msg/PointField.msg#L3-L16)。只有当实际坐标系为光学坐标系时，才按 [REP 103 光学轴向](../../upstream/official-guides/ros-tf/rep-0103.rst#L127-L132) 的 X 右、Y 下、Z 前核对；其他坐标系按实际 TF 换算。

固定[PointsFrame](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)定义：`XYZ_mm = XYZ_stored × coordinate_value_scale`，转米再除1000。C++读取`getCoordinateValueScale()`；此固定Python绑定只暴露`get_position_value_scale()`，不能按C++新名字猜Python方法。记录坐标系选择；左右手枚举本身不能替代XYZ轴向定义。

[OBPoint/OBColorPoint](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)分别是3个和6个float字段，RGB字段也是float。按实际`POINT/RGB_POINT`类型与字节长度解析，不能当作XYZ三个float后紧跟三个uint8，也不能把ROS的packed rgb字段布局照搬过来。点云抽降、无效点过滤和有序/无序输出影响点数与像素对应，须保存映射或用同帧标定重建，不硬性要求顶点数等于原图全部像素。

使用 [PointCloudFilter.set_coordinate_system](../../upstream/pyorbbecsdk/src/pyorbbecsdk/filter.cpp) 时，记录实际设置和交付点云各轴方向。从保存的点云选一个偏离主点的有效顶点，找到同帧源像素，用该深度 profile 的标定反投影，再按交付坐标约定比较 X、Y、Z 的数值及符号。深度和 Z 相等时，Y 轴仍可能写反。保留源像素映射及所用内参，便于他人独立复算。

When selecting a point-cloud coordinate system, record the filter setting and exported axis directions. Pick a valid vertex away from the principal point. Deproject its corresponding source pixel with the same frame's scale and active profile calibration, transform into the declared frame, and compare all three signed coordinates. A matching Z alone cannot detect a flipped Y axis.

`set_color_data_normalization(True)`输出颜色范围为[0,1]；关闭时按该版本的未归一化颜色约定处理。官方Python样例将RGB除255用于显示，复用前先确认自己的开关，不能重复除255或在原始证据检查前用clip掩盖越界。固定绑定的`PointCloudFilter.calculate(points)`把已生成的POINT/RGB_POINT复制为N×3/N×6数组，它不会对DepthFrame执行点云生成，也不会替调用方完成坐标单位转换。

固定[Filter.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Filter.hpp)中的旧`setCameraParam`和`setFrameAlignState`函数体不执行设置；Python同名封装也不能代替对齐或更新标定。旧示例中的“参数设置成功”不能修复实际profile不匹配。官方`05_point_cloud.py`构造的目标为COLOR，循环中“Align colour → depth”注释方向相反，移植以实际构造参数为准；示例默认profile、毫米网格和首设备选择也不替代客户约定。

<a id="滤波链接入客户处理流程"></a>
<a id="filter-comparison"></a>

## 在现有工程核对深度滤波结果 / Compare depth filter output with the original sample

HDR采集参数、合并历史、设备开关与ROS分组见[HDR指南](hdr.md)，不要仅创建HDRMerge对象便假定输入已按两组曝光交替。

列出实际传感器的推荐滤波器、顺序、enabled状态和schema；每次配置记录名称、类型、范围与值。将要求启用的滤波器实际接入客户处理路径，每级检查输出类型、profile、时间信息与深度scale；只有开关读回不能证明`process()`已经执行。空输出、跳过或异常要单独报告，不能把未处理输入包装成目标滤波结果。

对于从文件读取的深度数据，先[核对 Y16 行步长、字节序与原始像素](../data-validation.md#raw-image-parity)，再比较处理前后的有效像素和边缘。缺少可选滤波器时，注明实际运行的公开算法及参数。

When using a public fallback filter on a saved depth image, decode the original frame once using its recorded layout, scale and invalid-value rules. Run the selected algorithm on that input and retain both outputs for comparison.

保留原始输入，与同一输入的处理结果比较。时域滤波器需要连续历史，切换相机/profile、文件跳转或重新播放时重建或按接口reset；[reset说明](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Filter.hpp)包含清缓存和异步处理线程，不是重置设备参数或恢复滤波配置。异步模式保留有界队列、回调归属与收尾，见[Frame生命周期](frame-lifetime.md)。临时对照后按约定恢复；客户要求滤波持续生效时保留目标配置。有效率、噪声、偏差、边缘损失与时延按客户指标分别判断，图像更平滑不自动等于深度更准确。

<a id="硬件d2c与滤波配置"></a>

## 验证彩色与深度配置能否硬件对齐 / Select a compatible hardware depth-to-color alignment profile

[C++ Pipeline](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp) 的查询有两个参数，传入 `getD2CDepthProfileList(colorProfile, ALIGN_D2C_HW_MODE)`。固定[Python 示例](../../upstream/pyorbbecsdk/examples/beginner/03_color_and_depth_aligned.py)调用 `pipeline.get_d2c_depth_profile_list(color_profile, OBAlignMode.HW_MODE)`。先选择客户需要的彩色配置，再从返回列表中选匹配的深度配置。For software depth-to-color alignment use the color stream as the AlignFilter target. For hardware alignment, query compatible depth profiles with the actual color profile and the hardware mode before enabling that stream combination.

硬件D2C先以实际color profile调用getD2CDepthProfileList，选择返回的兼容depth profile，再明确设置HW模式；空列表和软件回退均不能记为硬件D2C成功。软/硬路径分别核对实际尺寸、标定、边缘与独立几何误差，参见 [硬件样例](../../upstream/OrbbecSDK_v2/examples/3.advanced.hw_d2c_align/README.md)。

Gemini 330 USB 英文 V1.6 的参考矩阵分开列出[335/336软件D2C](../../upstream/manuals/manual-d8013fc4df34fb98/page-0034.md)、[335/336硬件及335L/336L软件D2C](../../upstream/manuals/manual-d8013fc4df34fb98/page-0035.md)、[335L/336L硬件D2C](../../upstream/manuals/manual-d8013fc4df34fb98/page-0036.md)。硬件矩阵的输入深度 **640×400、424×266 限30fps或以下**；335L/336L 另有 **848×480 限60fps或以下**。不能用普通数据流表中的更高帧率覆盖这些对齐条件。335L/336L 软件矩阵包含320×180目标，但同版[RGB采流表](../../upstream/manuals/manual-d8013fc4df34fb98/page-0027.md)未列这一尺寸；该目标条目不能证明设备支持直接采集同尺寸RGB，仍需实际 profile 与目标处理路径的依据。

固定Python对齐样例的`--hw`使用`Config.set_align_mode(HW_MODE)`；`OB_PROP_DEPTH_ALIGN_HARDWARE_BOOL`是另一属性入口，不能未经支持性及版本核对就替换。样例取首个RGB候选及首个兼容深度profile，客户工程仍须匹配请求的尺寸/FPS/格式。

按传感器推荐filter list保留顺序，对每个滤波器读取schema并按类型/范围设置，不共用未经核对的字符串参数。异步filter使用push_frame/callback并管理帧所有者；reset后检查状态与输出。增强深度需要该版本对应的公开模型文件和依赖，缺模型不能写成相机无帧；评估同时记录有效率、误差与延迟。私有滤波器进入 [maintenance](maintenance.md)的授权/发行物检查。

### SDK与Viewer的增强深度输入

[SDK增强深度指南](../../upstream/OrbbecSDK_v2/docs/tutorial/enhanced_depth_filter.md)明确列出JetPack 6.2、CUDA Runtime 12、TensorRT 10.3 Runtime、有效LingBot-Depth授权及同一发行版的SDK/Viewer、扩展与`model.sm4`。教程中的固定下载链接指向v2.9.3，不能给其他版本无条件复用该模型。文档的支持范围是有授权的330设备；样例中出现其他型号判断分支，不足以证明其正式支持。

输入必须有经过D2C的Color+Depth FrameSet，软件或硬件D2C分别按支持组合设置。目标分辨率为640×480、1280×720或1280×800；Color为RGB，Depth列出Y10/Y11/Y12/Y14/Y16/Z16。固定 [Filter.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Filter.hpp)的支持列表描述滤波器输入约束，不是相机profile列表。`isSupportedResolution`对非目标流会直接返回true，因此必须核对完整对齐目标配置，不能用这一返回值宣称任意分辨率都能增强。

Viewer默认从可执行文件目录下的`extensions/filters/enhanced_depth_filter/model.sm4`加载，`config.ini`中`[EnhancedDepthFilter] ModelPath`的相对路径也基于可执行文件目录；SDK默认从滤波器共享库所在目录找模型，C++构造器可显式传modelPath。先用支持性查询取得合法流配置，开启全部所需帧聚合，创建Align和EnhancedDepthFilter，每级检查返回帧及实际color/depth/confidence，再保存原始与增强结果作同场景对照。

Viewer入口为Advanced→Point Cloud→Enhanced Depth Filter，等待初始化；SDK入口见 [C++样例](../../upstream/OrbbecSDK_v2/examples/3.advanced.enhanced_depth_filter/README.md)。初始化、授权写入或窗口开关成功不等于质量改善；分别验证输出profile、深度scale、有效率、几何误差和处理时延，缺模型/依赖/授权时报告具体缺项。

<a id="software-c2d"></a>

## C2D与D2C方向

[同步对齐示例](../../upstream/OrbbecSDK_v2/examples/3.advanced.sync_align/README.md)分别构造 `ob::Align(OB_STREAM_COLOR)`（深度到彩色）和 `ob::Align(OB_STREAM_DEPTH)`（彩色到深度）。选择目标坐标系后，核对输出profile、实际尺寸、标定与对应点；改变窗口叠加透明度或只resize图像不构成对齐。目标流未启动时，只有该版本明确支持并提供正确目标profile，才使用 `setAlignToStreamProfile`。

C++ [公版软件 C2D §3.8](https://orbbec.github.io/docs/OrbbecSDKv2_API_User_Guide/source/3_Application_Guide/ApplicationGuide.html#software-c2d) 创建 `color2depthAlign`，后续却对 `depth2colorAlign` 注册回调和提交帧，还从原始帧集合取数据。按[固定独立例程](../../upstream/OrbbecSDK_v2/examples/3.advanced.sync_align/sync_align.cpp#L71-L104) 在同一个以 `OB_STREAM_DEPTH` 为目标的对象上注册回调并 `pushFrame(input)`。回调将自己的 `frame` 参数转成 `FrameSet`，随后从这个对齐输出检查深度和彩色帧，保留各自的实际 profile、尺寸和标定。回调与帧引用的收尾遵循[队列与帧生命周期指引](stream-configuration.md#callback-capture)。

保留未对齐数据，分别检查遮挡边界、无效区域和独立对应点误差；C2D结果不能沿用D2C的CameraInfo或frame_id。ROS固定文档的SW支持两方向，HW仅支持对齐到COLOR；不能请求硬件C2D后把软件回退当成功。

软件Align的`setMatchTargetResolution(true)`才明确要求匹配目标尺寸；关闭时接口说明保留原分辨率并匹配目标宽高比，不能无条件要求输出尺寸或内参等于原始彩色profile。按实际输出profile及[畸变状态](calibration.md)选择参数，并检查客户像素网格需求；若客户明确要求同尺寸，必须配置并验证该条件。几何对齐不产生时间同步，也不会补回遮挡区域缺少的真实深度。

<a id="ros增强深度与滤波状态"></a>

## ROS增强深度与滤波状态 / Original and filtered ROS depth images

[EnhancedDepthFilter指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/enhanced_depth_filter.md)明确其环境为Jetson/Linux ARM64、CUDA Runtime 12、TensorRT 10、有效LingBot-Depth授权及同发行版扩展和model.sm4；模型不在GitHub自动Source Code归档中。`enhanced_depth_model_path`需显式指定，运行时不能改模型路径。先取得包含color/depth的对齐FrameSet，再检查filter状态和真实输出。

查看实际命名空间下的 `depth_filters/status`；正常depth话题仍有数据不证明增强成功，因为运行时失败会回退为未增强的对齐深度。结合日志、enabled、confidence_threshold及成功时的confidence图核对；`image_unaligned`仅在SW D2C条件发布，不期待它在C2D/HW D2C总存在。修改参数后读回状态，重新比较有效率/误差/延迟。

[FalsePositiveFilter指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/false_positive_filter.md)要求按实际schema使用区分大小写的参数名。launch请求为true但状态为false时，检查当前设备/SDK是否提供该filter及初始化日志；运行时调节不自动写回launch/YAML，重启后应重新核对。

同时核对实际启动命令、当前YAML值、加载的参数文件路径以及修改后是否重启。完整 `gemini_330_series.launch.py` 的默认 `enable_false_positive_filter=false` 会覆盖SDK JSON中的开启状态，而专用SDK JSON launch不传此参数；按 [配置优先级](advanced-configuration.md)选择路径并查看 `depth_filters/status` 的 `enabled` 和 `params`。开关只控制启用状态，详细参数通过当前schema的 `filter_config` 命名项设置；不要把另一版本的参数名或一次服务成功当作最终状态。


<a id="decode-recorded-rgbd"></a>

## 解码原始 RGB-D 样本 / Decode RGB-D samples from messages and recordings

用消息编码或采集报告中的彩色格式选择解码器。MJPG 等压缩数据先解码，再核对图像尺寸与颜色顺序。Y16 深度按记录的宽、高、行步长和字节序解读，保留无效值 0，用同一帧的比例换算有效深度。将计算结果和预览另存，保留原始样本。Check the stored buffer length against the reported size. For uncompressed depth, account for row padding; compressed color length varies by image. [原始像素与比例的独立核对 / check decoded values against the raw sample](../data-validation.md#raw-image-parity)。
