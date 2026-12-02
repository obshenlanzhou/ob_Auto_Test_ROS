# 彩色和IR格式、解码与通道顺序

适用任务 `T-C04-002`，ROS压缩消息另见[传输指南](ros-advanced.md)。先读取实际profile、frame format、宽高、payload长度和可用行步长，再选择解码路径。历史功能表的“MPEG Decoding”不是具体codec名称，也不证明设备支持MPEG-1/2、H.264或H.265。

<a id="未压缩彩色与ir"></a>
<a id="color-infrared-layout"></a>

<a id="未压缩彩色与-ir-的像素布局--decode-raw-color-and-infrared-image-samples"></a>

## 原始彩色与红外图像的编码、行步长和字节序 / Read encoding, row stride and byte order in raw color and infrared images

RGB/BGR每像素3字节，RGBA/BGRA每像素4字节，Y8每像素1字节；Y16按容器宽度和字节序读取，IR亮度不是距离，不应用depth scale。紧排数据按宽×高×每像素字节数检查，有padding则按实际行步长读取；YUV平面/交错布局按其格式处理，不能全部reshape成三通道RGB。

For a raw RGB or BGR image, decode three bytes per pixel in the declared channel order. A Y16 infrared sample represents intensity. Read the byte order and row stride from the buffer description and keep its left or right sensor identity with the sample.

RGBA/BGRA是四个8位通道，不能因为每像素4字节就标成两个uint16通道。核对RGB点云或RGB消费者时，先按源帧声明的通道顺序得到RGB再比较；BGRA的前三个字节是BGR。不能因为点云值与这三个字节相等，就把它们重新命名为RGB，也不能靠“哪种顺序误差更小”决定真实颜色语义。需要RGB输入的处理路径应显式选择RGB profile或完成正确转换。

IR左/右流分别保存身份、格式、有效位数、profile、曝光/增益和时间。Y16容器不表示所有16位都有效，packed格式也不能直接当uint16数组；按 `VideoFrame::getPixelAvailableBitSize` 及该格式说明读取。没有IR专用内参时不能借用彩色内参；双IR同组出现也不代替时间/曝光配对检查。

双IR按类型取帧：C++使用`FrameSet::getFrame(OB_FRAME_IR_LEFT/OB_FRAME_IR_RIGHT)`；固定Python绑定使用`get_left_ir_frame()`/`get_right_ir_frame()`，缺少对应帧时返回空，见[绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp)。通用`get_ir_frame()`的返回类型仍须核对，不能用它填充缺失的左/右IR。按实际传感器枚举启用流，再核对取帧类型；交替与序列筛选另见[激光交替](laser-interleave.md)。

## MJPG及格式转换

[固定枚举](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)将MJPEG称为 `OB_FORMAT_MJPG`，`OB_FORMAT_MJPEG`为兼容别名。原始压缩payload长度不按宽×高推算。可使用对应JPEG解码器，或公开 `FormatConvertFilter`；Python的RGB输出方向包括 `MJPG_TO_RGB888`、`YUYV_TO_RGB888`、`UYVY_TO_RGB888`、`I420_TO_RGB888`、`NV12_TO_RGB888`、`NV21_TO_RGB888`，名称以[当前声明](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)为准。

设置转换方向后调用filter.process(frame)，检查返回非空、输出format/尺寸/字节数，再按声明通道顺序交给消费者。先选定输出RGB或BGR：Pillow/RGB消费者与OpenCV常用BGR路径不能混用。异步消费需保留输出Frame或复制数据；转换耗时与队列丢弃单独记录。H.264/H.265不是上述MJPG转换枚举的同义词；帧间码流按[网络解码指南](network-camera.md)保持输入顺序与解码状态。

## 固定示例中需要修正的两点

[Python utils.py](../../upstream/pyorbbecsdk/examples/utils.py)的 `frame_to_bgr_image` 在BGR分支调用 `COLOR_BGR2RGB`，会把已是BGR的输入交换成RGB；同一函数在RGB分支却转换成BGR。固定[C++预览辅助函数](../../upstream/OrbbecSDK_v2/examples/utils/utils_opencv.cpp)也有类似分支。因此移植时按自己声明的输出顺序核对每种输入，不能把示例函数名当作所有分支一致的保证；上游快照原文保留。

Python辅助函数还使用 `np.resize` 整形成图。该操作可能重复不足的数据或截断多余数据，不能用于验证frame长度。先检查合法字节数与行步长，再做正确的视图/reshape；长度不符应报告格式或payload问题，不补齐成看似正常的图像。

## 独立验收

保存压缩原件或未压缩payload、原profile、格式/通道顺序、时间及解码结果，分别核对输入帧数和解码输出数。用独立读取器验证尺寸与像素；用已知红/蓝区域检查通道交换，不能仅看平均亮度或文件能打开。JPEG是有损编码，不要求与压缩前逐字节相同；未压缩通道交换则应与已知像素精确对应。IR检查黑电平/有效范围和实际场景响应，深度有效性由[数据指南](../data-validation.md)另行验证。
