# C API、Viewer与基础工具

<a id="c-api-工程"></a>

## C API 独立工程、错误和资源释放 / Build a C application and release frame handles

In a C project, check the `ob_error` produced by each call before using the result. Release each owned frame, list, configuration, pipeline and device with its matching API. Record the active depth format and frame scale before releasing the frame when reporting a centre-pixel reading.

SDK的 [C样例索引](../../upstream/OrbbecSDK_v2/examples/README.md)提供枚举、最小取流和深度样例；C/C++共享SDK能力，但错误处理和对象生命周期不同。使用同版本 SDK 的构建入口和公开 include/lib，逐次检查 `ob_error`，按创建/释放接口配对回收 device、pipeline、config、frame及list。不要把C++异常处理直接复制成C代码。

中心像素的轴向深度从实际深度 frame 的宽高、格式、有效位和 scale 计算；需要到光心的空间距离时，按[当前内参与反投影](calibration.md#depth-axis-and-range)计算；无效值不当作0米目标。验收先看编译/链接的实际库，再看目标设备真实帧，保存原始像素和独立换算结果。已有 [深度读回工具](../../runtime/verify_data.py)可检查布局与单位；不以“示例窗口打开”替代负载检查。

<a id="viewer"></a>

## 用 Orbbec Viewer 独立对照采集故障 / Diagnose a capture failure with the public Viewer

根据 [Viewer指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/3_quickstarts/orbbecviewer.md)打开指定设备，记录版本、设备身份、实际流配置、参数读回和动态图像。Viewer成功只能证明该环境下的Viewer路径；SDK工程、Python和ROS仍分别验证。 A successful Viewer capture verifies that Viewer session. Repeat the check through the original application before reporting recovery.

### SDK capture diagnostics on a remote host / SSH 与 GUI 对照采集故障

When a camera application fails to stream, close its capture handle before opening the same serial number and stream profile in Viewer. Save the actual result for each path. An SSH shell without access to a graphical session can collect application and SDK logs; record whether a Viewer comparison was available. Keep the failing command, first error, actual SDK log path and Viewer result together in the diagnostic bundle. Record firmware logs separately when the device exposes them.

固定 [SDK Viewer使用指南](../../upstream/OrbbecSDK_v2/docs/tutorial/orbbecviewer.md)以Viewer2.6.2和Gemini330为例，不把截图菜单当作所有版本/型号的共同能力。Device Control中的预设、同步参考点、软件触发、对时与时间重置分别操作；该教程说明曝光参考点设置仅在触发模式有效，软件触发按钮也要求对应模式。Depth的交替序列先选择并Load Sequence Preset，再启用；Depth from HDR的采集与Advanced中的HDR合并是不同步骤。

### Preview controls

[预览按钮原表](https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/docs/tutorial/images/image_preview_button.jpg)分别列出暂停/继续**渲染显示**与停止当前**数据流**。需要暂时定格画面时使用渲染暂停，恢复显示使用播放按钮；需要停止采集时使用停止数据流入口，并核对流状态。画面不变不能单独说明相机停流，恢复画面也不等于重新启动或重连了设备。

同表的metadata按钮控制显示/隐藏信息，放大及恢复按钮改变预览窗口；这些操作不证明设备metadata能力或输出profile发生变化。相机图标用于获取快照；原表没有承诺快照的编码、数值位深或是否为原始数据。客户要求原始深度/IR或指定保存数量时，检查实际导出文件与[数据语义](../data-validation.md)，需要时使用[采集保存流程](capture.md)，不拿渲染画面代替数值负载。

Advanced中的D2C、Frame Synchronization、Match Target Res和点云抽降分别记录。FrameSet按时间组合不等于物理曝光同步，输出深度尺寸也不能仅从开关名称猜测。日志区域的清空操作不是删除磁盘日志或重置设备；保留本次故障所需日志后再做界面操作。

多个进程争用设备时明确当前占用者，不关闭无关应用。macOS Viewer 日志中的 `uvc_open -3` 先按[原生 USB 打开检查](platform-installation.md#macos-native-camera-open)定位接口占用，可用已授权的同版本 SDK 单流采集程序验证设备访问。固件、重置、标定等菜单进入 [maintenance](maintenance.md)对应流程，普通预览不默认执行维护写入。GUI验收要有真实窗口及持续变化的帧，截图或枚举列表不能单独证明持续取流。

<a id="verify-exported-cloud"></a>

<a id="导出-xyz-或-xyzrgb-点云并读回--validate-exported-ply-coordinates-units-and-color"></a>

## 保存并独立读回 XYZ／XYZRGB 点云 / Save and independently verify a ROS 2 or SDK point cloud file

SDK、ROS 2 及 Viewer 导出后都应确认实际文件路径并用独立读取器检查坐标、单位和颜色。记录顶点数、坐标系和单位，按任务对照源深度及真实彩色帧。

Viewer 中 XYZ/XYZRGB 导出的默认目录为 `OrbbecViewer/output/PointCloud`。SDK 应用按实际保存调用的目标路径读取，ROS 2 的文件位置与写入时机见[点云保存服务](ros2-consumer.md#save-point-cloud)。

Open the saved PLY with an independent reader. Check finite XYZ coordinates, vertex count and units. For an XYZRGB export, compare the colors with the corresponding source samples. The [same-source check](../data-validation.md#same-source-aligned-cloud-check) documents the inputs and pixel correspondence needed to do that comparison.

## 迁移与包结构

[迁移文档](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/7_developer_guide/migration_guide.md)是否适用，以当前驱动分支/发行版为准。不要把主分支和v2-main的默认参数、服务类型或支持型号混用。SDK 类型转换、错误字符串、版本帮助及数据容器是编程辅助接口，不计成独立相机功能。

SDK v1/v2与OpenNI的迁移条件另见 [SDK迁移路径](sdk-migration.md)，不能把ROS wrapper分支迁移当作SDK ABI或设备协议迁移。

## 旧接口的实际效果

固定版本 [Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)、[Filter.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Filter.hpp)和 [Frame.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)中，`Device::loadDepthFilterConfig`、`PointCloudFilter::setFrameAlignState/setCameraParam`、`FrameHelper::setFrameSystemTimestamp/setFrameDeviceTimestamp`仅保留兼容函数体，丢弃参数而不执行设置。目录标为 `deprecated_noop`，对应Python绑定也不能当作有效控制入口。使用当前滤波配置、流标定及对齐接口，并验证结果。

`FrameHelper::setFrameDeviceTimestampUs`确实设置帧对象的时间戳元数据，但不会校准设备时钟，也不能产生曝光同步；参见 [时间域指南](diagnostics-and-time.md)。
