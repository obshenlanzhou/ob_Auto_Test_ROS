# 相机数据与产物验收

<a id="cpp-深度图像素的单位换算--depth-frame-values-in-millimeters"></a>

## C++ 深度图像素的单位换算 / Depth frame values in millimeters

从当前有效深度帧取得 `ob::DepthFrame::getValueScale()`。对该帧的有效像素，用原始深度值乘此比例得到毫米值。示例中比例 0.1、像素值 10000 对应 1000 mm；不要把这个示例比例写死在工程里。见[该版本 DepthFrame 的单位定义](../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)。


## 客户任务与工程适配

先按客户指令定义可观察的完成条件，并核对目标型号、接口和软件版本的能力依据。完整能力以Agent能在客户工程中实现受支持的任务为目标；任务说明、API检索和参考程序都是支撑材料。客户提出新的组合或已有工程约束时，Agent应正确组合相机接口，不能因现成示例未覆盖该流程而错误判为不支持。

“调用已有工具”和“在客户工程中完成适配”分别验收。前者检查请求、工具结果与数据；后者还检查实际工程修改、构建/依赖、原有约束、功能集成及独立产物。使用固定SDK样例或专用程序成功，不自动证明客户工程已经完成。

工程适配要覆盖完整数据路径：输入解析、格式/能力校验、过滤与处理、保存/回调、报告和返回状态。扩展一种格式或新流程时，原有白名单、失败标记和总体完成条件也要检查并按需求更新。通过新函数的数值测试后，还须由原工程入口处理正常的新输入并得到预期完成状态，同时复验旧调用；局部数值正确而整体仍拒绝输入，属于适配未完成。

对已确认受支持的任务，分别追踪错误路线/设备选择、错误接口与参数、数据单位/坐标/时间解释、资源与异常处理等使用错误。遇到这些错误应定位修正并复验。产品限制、环境缺失、待实机验证和Agent用法错误分别记录；不通过减少流、降低规格或换掉客户工程来把失败改成成功。

## 原始图像与IMU

按请求区分逐帧计算和原始样本保留。在采集端从保存的原始字节独立解码，交付中列出总处理帧数、保存和读回的样本数，并用样本索引关联对应的结果行。远端操作可就地核验，回传所需的样本、元信息和核对结果；需要完整原始数据时，按约定位置交付全量。为旧消费者增加多流数据时，保留原流序号的起点、递增条件和输出语义。

When processing every frame and saving samples, distinguish processed, retained and independently decoded counts. On a remote capture host verify raw files there, then transfer the requested artifacts. Keep the original consumer's per-stream numbering when adding other streams.

消费路径先核对[帧所有权与字节缓冲](tasks/frame-lifetime.md)：在途回调、Frame引用、像素副本和消费者各自有明确拥有者。保存负载后再释放对应引用，不把悬空地址、未初始化clone或跨步数组被当作连续字节的结果当有效数据。

记录device身份、固件、可取得的软件版本、每流profile、帧号和各时间字段来源。版本/库路径记录用于复现和诊断，按[环境指南](tasks/environment.md#sdk-source-selection)决定是否需要进一步检查；通过SDK取得有效帧已证明SDK执行，版本记录缺项不单独判功能失败。按width/height/stride/format检查实际buffer；uint16深度不能用伪彩PNG或有损JPEG替代。有效帧计数不能只检查Frame对象存在：视频逐帧核对数据指针及非零字节数，按格式检查大小或行步长，IMU检查实际数值有限；分别保留收到、有效、无效计数。代表样本解码用于核对数据解释，不能替代持续窗口内的非空负载检查，也不默认要求逐帧完整解码。深度比例从对应设备/API获取，不能一律假设毫米。区分无效深度和零距离，IR与彩色可能有不同尺寸。IMU值必须有限，轴、单位与时钟域有来源，静止数据不能证明运动精度。

<a id="saved-image-readback"></a>

<a id="saved-depth-image"></a>

### 保存与重跑 / Save, verify and rerun

沿用项目已有的可靠图像编码器，避免为保存深度临时手写PNG或把16位深度转为显示用8位。格式由用户要求决定；允许多种无损格式时选择工程已具备的实现，不能因为检查工具偏好PNG而改换交付要求。原始Y16与导出图像分别保留，对照尺寸、位深、字节序和数值；完整解码、容器校验与像素一致性是不同检查。

已有[数据读取器](../runtime/verify_data.py)的`--kind image`使用独立Pillow读取，并对PNG逐块检查CRC及结束结构，再完整解码。只把`Image.load()`当作PNG完整性检查可能漏掉IDAT或IEND校验错误；块校验依据[PNG规范5.3节](https://www.w3.org/TR/2025/REC-png-3-20250624/#5Chunk-layout)，不要求应用自己实现编码器。

```bash
python3 runtime/verify_data.py saved-depth.png --kind image --output new-image-check.json
```

<a id="capture-write-failure"></a>
### 真实帧已到达但保存失败 / A frame arrives but writing fails

SDK 已收到真实帧后，若写文件报 `ENOSPC`、`No space left on device`、`disk full`、写入权限或路径错误，分别记录已收到的帧和失败的写盘步骤。先从**实际输出路径**定位卷或挂载点，并用采集进程的身份核对可用空间、配额和写入权限。Windows 查询输出所在卷的 `Get-PSDrive`，Linux/macOS 对输出父目录执行 `df -Pk`。容器、远程工程及输出目录的链接需要按它们指向的实际文件系统检查。

在任务允许的可写工作盘上新建本轮输出目录，并通过原程序的参数、配置或工作目录把负载和元数据写到同一处。保持已验证的相机、SDK、采集档位与接收条件，只改保存位置后重试，从新版文件独立读回像素并确认所需元数据完整。客户固定了目标路径时，保留实际阻碍并在允许范围内解决该路径的容量或写入权限。清理空间时，执行范围以用户授权和可确认的测试产物归属为准。

If a real frame arrives but saving fails, check the output filesystem, free space or quota and write access as the capture process. Use a permitted writable output path and keep the verified capture settings. Save a new payload and its metadata, then independently read back the file.

<a id="raw-image-parity"></a>

### 从原始图像独立核对像素和深度比例 / Verify saved Y16 depth, decoded pixels, row stride and depth scale

审查网口相机断流重开记录时，逐份关联原始 Y16 深度样本与对应的采集轮次。按该帧记录的宽高、行步长和字节序读保存文件，再按同帧比例换算；有无损导出文件时逐像素独立比对。 For recorded Ethernet stream reopen diagnostics, match each depth payload to its capture run before decoding. Use the saved Y16 dimensions, byte stride, byte order and same-frame depth scale. Check pixel parity against the original bytes when a lossless image is delivered.

安装包中路径为`references/runtime/verify_data.py`；此模式需要检查工具所在环境有Pillow，不需要相机SDK。如需核对原始样本与无损导出的像素，可在同一命令追加 `--source-raw frame.raw --source-format Y16 --width W --height H --stride S --byteorder little`。用同帧元数据替换 W/H/S 和字节序，S 为每行字节数。也支持保持通道顺序的 RGB 和单通道 Y8，这两种格式省略 byteorder。单帧 MJPG 解码为 RGB 并无损保存时，可用 source-format MJPG，省略 stride 和 byteorder；比较的是当前 Pillow JPEG 解码器的 RGB 输出，不同解码实现可能有舍入差异。对非压缩输入，检查器会按行跳过原始填充，将所有像素与解码值比较，并报告首个不同的行。单位和 scale 从同帧元数据另行核对。失败时保留原文件，在新轮次修复并重跑，不能只改CRC、修改读回预期或把原失败文件重写成通过。若用已保存原始字节重新生成导出，明确这是离线修复，不能宣称重新完成现场采集。

报告和机器汇总从最终对应轮次的保存观测生成：设备/流身份、profile、计数、首末时间、样本索引与scale须一致。重跑后核对JSON/CSV和交付正文，不能将旧`capture.json`或失败前统计沿用到新文件，也不能用别轮数据补全本轮缺项。保存文件、核验结果、错误状态和最终返回值一起决定该轮结果。样本侧车中的“已写入/已跳过/失败”应取自实际写入分支，并核对其文件名。即使像素完全一致，误报为“未写入”的侧车也需要修正。

Use the existing encoder, validate the complete saved file with an independent reader, and compare its decoded values with the same saved source. Preserve failed artifacts; bind summaries to the final run rather than copying previous statistics. For a bit-exact comparison, add `--source-raw frame.raw --source-format Y16 --width W --height H --stride S --byteorder little` using the recorded frame layout. RGB and Y8 use a byte stride without byte order. For MJPG decoded to RGB with Pillow, omit stride and byte order. Check the write status and filename against the retained export, and read units and scale from the same frame’s metadata.

保存的数值数据须带足以独立解释的字段说明：数据类型/字节序、物理单位、比例、坐标系及各时间域。可用CSV表头、同目录说明或JSON侧车，不限定工程架构；文件内缺少单位时明确引用对应字段的说明。IMU按[型号与SDK对应的单位和坐标说明](tasks/imu.md)记录，不能让读者根据数值大小猜单位。

交付报告中的数据结论应从最终保存文件逐流核对：同名时间字段在视频与IMU中可能有不同的有效性，记录各自的零值、重复、倒退和首末范围，再按[设备时间戳有效性与主机接收时间](tasks/diagnostics-and-time.md#per-stream-timestamp-validity)判断可报告的时长和速率。报告引用的流、轮次、字段和单位须与读回结果对应，重跑后的正文、表格及限制说明一并核对，不能保留与最终数据矛盾的旧结论。

## 标定、对齐与点云

客户要求保存标定时，先按[标定字段说明](tasks/calibration.md)核对实际profile的导出字段；仅保存畸变系数仍缺少解释它们的畸变模型。IMU完整字段见[IMU标定](tasks/imu.md)。内参对应实际profile，区分原始/矫正/对齐后的图像。记录depth-to-color外参方向；转换时统一单位。对齐后的深度不覆盖原始未对齐语义。点云保存后使用独立读取器检查顶点属性与XYZ/RGB，并与源数据核对。保存成功不等于文件可读，几何可读不等于相机精度标定完成。

DepthFrame的深度scale、PointsFrame的坐标scale与ROS PointCloud2字段单位分别记录，不借某个文件名中的`mm`推断数值。旧样本缺少scale时，不能把后来另一配置或固件的读回值补成当时的事实。有限点/非零深度比例只说明样本内容，不能当测距精度；普通点云导出时填入黑色也不构成真实RGB点云。

源帧中的真实黑色`RGB=(0,0,0)`是有效颜色。修复PLY换行、属性类型等序列化问题时保持源点数组的XYZ/RGB，不为通过检查把黑色改白、补造颜色或修改深度。结构检查只能证明文件可解析；逐项比较导出数据与源数组，才可核对保存是否忠实。约定的单位转换、量化和无效点过滤单独记录，显示增强只作用于另存的预览。

需要独立核对D2C点云时，在采集前确定保存范围：同一输入FrameSet的原始深度、彩色，以及实际送入点云生成器的对齐后深度与对应内参/scale。处理该FrameSet时一并保存这些输入与输出，按客户要求安排样本数量和保存容量；帧释放后不能用后来采集的样本补作原输出的验证输入。原始深度像素与对齐后点云不是同一像素坐标；不能直接按相同数组下标比较其Z值。使用对齐后深度重算XYZ可检查后续生成与保存链路，但不能独立证明D2C算法或光学标定精度。

### Same-source aligned-cloud check

独立核对从保存的源深度、实际比例、投影和顶点与像素映射复算 XYZ，再按对应源图像像素核对 RGB。比较从输出文件读出的各轴及有效点映射。导出程序生成的 XYZ 数组可以用来检查序列化，几何正确性须从源数据复算。对抽降或重排点云，按保存的映射在实际输入上复算。

Recompute XYZ from the saved source depth, effective scale, projection and vertex-to-pixel mapping. Check RGB against the corresponding source pixels. An XYZ array produced by the exporter can check serialization. Use the saved inputs to verify the geometry, including the axes and valid-point mapping after decimation or reordering.

已有工程输出彩色PLY，并保存了同一像素域的对齐深度和彩色原始字节时，可用现有[数据读取器](../runtime/verify_data.py)完成XYZ与真实RGB的逐点核对。此模式按已知针孔投影检查生成和保存的一致性；它不会执行畸变矫正、D2C或外参变换，也不能证明声明的内参、源帧配对或相机精度正确。原始畸变图、抽降/重排/体素化点云、其他无效值约定须按实际模型和映射检查，不能改写输入去迎合本模式。

```bash
python3 -I runtime/verify_data.py result.ply --kind aligned-cloud --reference reference.json --output check.json
```

Windows可用对应环境的`python`。独立安装包中工具路径为`references/runtime/verify_data.py`。新模式只用Python标准库，不导入SDK、不打开相机。原有`--kind ply`只作文件结构检查；通过该模式不代表同源XYZ/RGB已核对。

`reference.json`示例结构如下，尺寸、内参、步长、格式、比例和哈希均须替换为本次保存输入的实测元数据。源文件用相对于JSON的路径，跨平台使用`/`，不使用绝对路径或`..`。示例中的哈希占位符不能直接运行。

```json
{
  "schema_version": 1,
  "geometry_model": "aligned_pinhole",
  "width": 640,
  "height": 480,
  "intrinsics": {"width": 640, "height": 480, "fx": 600.0, "fy": 600.0, "cx": 319.5, "cy": 239.5},
  "depth": {"file": "aligned-depth.bin", "sha256": "<SHA256 of saved depth bytes>", "row_stride_bytes": 1280, "byteorder": "little", "scale_mm": 1.0},
  "color": {"file": "color.bin", "sha256": "<SHA256 of saved color bytes>", "row_stride_bytes": 1920, "format": "RGB"},
  "cloud": {"scale_mm": 1.0, "layout": "valid_depth_only"}
}
```

保存深度为显式字节序的uint16，0表示无效，支持行填充；颜色支持RGB、BGR、RGBA、BGRA的8位通道，按声明转换为RGB比较，忽略alpha。此模式最多检查1000万像素。`depth.scale_mm`是每个深度整数对应的毫米数；`cloud.scale_mm`是PLY中每个XYZ数值对应的毫米数，两者独立。例如PLY已写为米，则后者为1000；已经转换为毫米则为1，不再套用原PointsFrame的scale。

`valid_depth_only`要求PLY按深度逐行顺序，仅保留非零深度点。`all_pixels`要求完整逐行网格，无效深度位置的XYZ为有限的0，该位置的RGB不参加比较并计入排除数量。不能仅因点数相同便认定顺序正确；PLY还须声明`x/y/z/red/green/blue`，支持ASCII和两种字节序的二进制。网格面不在此工具的检查范围内。

工具从保存输入计算`Z=depth×depth.scale_mm`、`X=(u-cx)Z/fx`、`Y=(v-cy)Z/fy`，与按`cloud.scale_mm`换算后的三个坐标分别比较。每分量容许差为`max(0.001 mm, abs(expected)×5e-7)`，用于浮点舍入一致性，不是测距精度指标；RGB必须逐值相同，真实黑色不能改白。报告应同时查看三个坐标的残差、XYZ/RGB不一致点数、首个不一致像素、有效/排除点数和输入哈希。不能在XY失败后改为只验Z，或通过更换内参、猜通道顺序、改源数据消除失败。返回失败时保留原输入和报告，再定位实际生成/保存环节。

需要自行检查重排或过滤后的点云时，应证明输出顶点与源点的对应关系及其重复次数，并逐项核对真实坐标和颜色。量化索引只可用于寻找候选对应，不能当作坐标相等。未匹配顶点须解释为可核实的无效值/过滤策略或记录为错误；“已匹配数等于总数减未匹配数”只是计数恒等式，不能证明这些顶点有效，也不能把任意未匹配点称为零点而跳过。

## ROS 2

topic存在不等于出流；实际订阅Image/IMU/CameraInfo/TF/PointCloud2所需字段。检查frame_id/TF拓扑、时间源、QoS、单位和真实负载。rosbag记录必需话题及配置，回放时原相机不占用同一输出，消费者必须实际取得消息。WSL2与Windows原生ROS分开声明。

Image的行填充按字节处理，不能假定step可被像素元素大小整除；单像素解码与整帧校验要保持一致。具体布局及检查见[ROS消费者](tasks/ros2-consumer.md#image与压缩消息)。

## 生命周期

正常停止后重新打开并检查真实数据。分别记录同对象启停、新进程重启、断线重连；测试次数/持续时间来自任务合同，不能用一次首帧替代长期稳定性。故障后恢复与根因修复分开。

“打开10轮”若包含首次，只代表9次实际重开；要验收10次重开需另计首次。ROS同一节点关闭/开启一条流、整节点重启、组件卸载/加载、只重开RViz窗口属于不同操作。循环前清空观察状态，以新时间戳和新负载确认恢复，不能累计上一轮的数据；原首次长窗口失败后短重试成功，不拼成整轮通过。

## 观察窗口与负载条件

每路分别保存开始观察、首个有效帧、最后有效帧、停止观察的时间及计数。任务要求至少30秒有效数据时，仅从启动命令计时30秒可能不足，彩色/IMU首帧不同步到达会使有效跨度不同；按实际要求完成各路窗口后再收尾。接收计数除整体窗口不能直接当稳定帧率，启动延迟、处理/写盘开销和丢弃另列。原生采完后单次生成点云与ROS连续生成点云的负载不同，不能直接比较吞吐。

速率区分`N/完整观察窗口`与`(N-1)/首末帧跨度`，按同一流、同一时钟计算并标明口径；详见[逐流计数与时间证据](tasks/stream-evidence.md)。

先确定合同使用主机到达时间还是设备时间；两者分别记录，不能用其中一个达到阈值替代另一个。所有必需流（含IMU）都满足窗口才结束，比较未舍入的数值。未约定FPS合格线时报告实际速率，不自行发明“配置帧率的50%”等通过条件。失败重跑使用新目录，保留原失败报告与代表负载；缺失流、有效跨度不足、停止失败必须传递到每轮报告和总体返回状态，不能仅在日志中告警后仍报通过。

保留原profile、流组合、用户权限和依赖起点。Docker用户态共用宿主内核/接口/udev状态，不算多个原生内核通过；虚拟机无真实设备负载时只记录软件阶段。改变分辨率、等待、QoS或RMW后取得数据，说明该条件下可用；多项同时变更的结果不能反推唯一根因。

## 多机

逐设备逐流报告实际采集时间窗、计数、速率和配对。host接收时间、SDK global时间与设备捕获时间分开。没有独立触发/曝光测量，不声明物理同步精度；没有可靠帧号语义，不声明绝对零丢帧。空间对齐必须有真实外参和独立误差检查。
