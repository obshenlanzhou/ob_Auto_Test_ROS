# 从相机手册控制表找到实际用法

本页连接手册中的功能名称、SDK使用路径和客户任务。已核对13份固定规格书的38个控制表原页，覆盖其中逐行条目；这不是全部手册章节、全部型号或全部能力的完成声明。原表范围、默认值和跨页脚注仍按下表的版本读取，当前设备值由SDK查询。部分中文页提供OCR辅助文字，表格结论以原PDF页图为依据，不能把OCR文本直接当作准确的参数表。

## 先选择型号、接口和版本

下列页码均为PDF物理页；同一行表格可能跨页，必须一起读取。完整逐行对应记录保留在维护验收资料中，客户使用本页的功能入口和原始表格即可。

| 规格书 | 相机控制表原页 | 本次已核对的范围 |
| --- | --- | --- |
| Gemini 305 英文V1.0 | [32](../../upstream/manuals/manual-a202253914350914/page-0032.md)、[33](../../upstream/manuals/manual-a202253914350914/page-0033.md) | 深度、彩色控制 |
| Gemini 305 中文V1.1 | [30](../../upstream/manuals/manual-717d9fe5680c2b8b/page-0030.md)、[31](../../upstream/manuals/manual-717d9fe5680c2b8b/page-0031.md)、[32](../../upstream/manuals/manual-717d9fe5680c2b8b/page-0032.md) | 深度、彩色控制及跨页脚注 |
| Gemini 305g 英文V1.0 | [39](../../upstream/manuals/manual-d5fe33370f40678e/page-0039.md)、[40](../../upstream/manuals/manual-d5fe33370f40678e/page-0040.md) | 深度、彩色控制；部分范围/默认值有歧义 |
| Gemini 330 USB 英文 V1.8 | [49](../../upstream/manuals/manual-727c833f226d1449/page-0049.md)、[50](../../upstream/manuals/manual-727c833f226d1449/page-0050.md)、[51](../../upstream/manuals/manual-727c833f226d1449/page-0051.md)、[52](../../upstream/manuals/manual-727c833f226d1449/page-0052.md) | 深度、彩色控制；335/336与335L/336L分别看列内条件 |
| Gemini 330 USB 英文V1.6 | [45](../../upstream/manuals/manual-d8013fc4df34fb98/page-0045.md)、[46](../../upstream/manuals/manual-d8013fc4df34fb98/page-0046.md)、[47](../../upstream/manuals/manual-d8013fc4df34fb98/page-0047.md) | 历史版本独立保留，不能用较新表覆盖 |
| Gemini 335Lg/338Lg GMSL 英文V1.2 | [41](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0041.md)、[42](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0042.md)、[43](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0043.md) | 深度、彩色及Other Settings中的预设/同步/触发输出 |
| Gemini 335Le/338Le Ethernet 英文V1.0 | [38](../../upstream/manuals/manual-249eed01c07b40c3/page-0038.md)、[39](../../upstream/manuals/manual-249eed01c07b40c3/page-0039.md)、[40](../../upstream/manuals/manual-249eed01c07b40c3/page-0040.md) | 深度表点名两型号，彩色段正文只点名335Le；不能仅凭封面扩大该段范围 |
| Gemini 305 中文V1.0 | [31](../../upstream/manuals/manual-e103c9161a966c84/page-0031.md)、[32](../../upstream/manuals/manual-e103c9161a966c84/page-0032.md)、[33](../../upstream/manuals/manual-e103c9161a966c84/page-0033.md) | 深度、彩色；彩色最小/最大列与AE上限一行不齐，保留歧义 |
| Gemini 305g 中文V1.0，版本A | [32](../../upstream/manuals/manual-546c7a68a0d7e1f0/page-0032.md)、[33](../../upstream/manuals/manual-546c7a68a0d7e1f0/page-0033.md)、[34](../../upstream/manuals/manual-546c7a68a0d7e1f0/page-0034.md) | 深度、彩色；彩色表列名为最小值/默认值，不能当完整范围 |
| Gemini 305g 中文V1.0，版本B | [32](../../upstream/manuals/manual-165c465c54f7c377/page-0032.md)、[33](../../upstream/manuals/manual-165c465c54f7c377/page-0033.md)、[34](../../upstream/manuals/manual-165c465c54f7c377/page-0034.md) | 与版本A这些原页的固定渲染逐字节相同；两份PDF仍独立保留，不推断其余页相同 |
| Gemini 330 USB 中文V1.6 | [46](../../upstream/manuals/manual-4d5229f3abc8f9e3/page-0046.md)、[47](../../upstream/manuals/manual-4d5229f3abc8f9e3/page-0047.md)、[48](../../upstream/manuals/manual-4d5229f3abc8f9e3/page-0048.md) | 深度、深度高级、IR、彩色；HDR重复标签及彩色曝光单位缺失需分别处理 |
| Gemini 335Lg/338Lg GMSL 中文，封面V1.2/页眉V1.0 | [36](../../upstream/manuals/manual-92ce28a2221ca1cd/page-0036.md)、[37](../../upstream/manuals/manual-92ce28a2221ca1cd/page-0037.md)、[38](../../upstream/manuals/manual-92ce28a2221ca1cd/page-0038.md) | 深度、深度高级、IR、彩色；同时保留两种版次标记 |
| Gemini 335Le/338Le Ethernet 中文V1.0 | [36](../../upstream/manuals/manual-c62c1888174cbf44/page-0036.md)、[37](../../upstream/manuals/manual-c62c1888174cbf44/page-0037.md)、[38](../../upstream/manuals/manual-c62c1888174cbf44/page-0038.md) | 深度、深度高级、IR、彩色，含防闪烁、去噪和彩色预设；表标题明确两型号 |

未在某张表出现的功能不自动解释为该设备不支持；同样，另一版本出现的功能也不能自动移植过来。资料中的默认值不是运行时当前值，更不能当作失败恢复时保存过的原值。

## 按手册名称进入任务

下面按功能分组，包含上述表格中的所有控制名称；名称相近但阶段不同的控制仍须分开。使用精确属性目录核对候选符号、数据类型、权限和运行范围，再按相应指南接入客户已有工程，不按表格顺序批量写入所有控制项。

| 手册中的功能 | 使用路径与任务 | 操作条件 |
| --- | --- | --- |
| Auto Exposure、Manual Exposure、Gain、AE Max Exposure、Auto Exposure Priority、Mean Intensity Set Point | [参数配置](parameters.md)，T-C05-001/002 | 深度/IR和彩色分别取单位与自动控制状态；上限、目标亮度和当前曝光不是同一个量 |
| Auto White Balance、White Balance/K | [参数配置](parameters.md)，T-C05-002；需要稳定状态锁定时走[AE/AWB流程](ae-awb-action.md)，T-C05-008 | 手动白平衡需要对应AWB关闭；开关、锁定和预设切换分别验证 |
| Brightness、Sharpness、Gamma、Saturation、Contrast、Hue、Backlight Compensation、Powerline Frequency | [参数配置](parameters.md)，T-C05-002 | 保留目标图像效果和范围；模式名称不直接等于SDK整数编码，背光补偿不统一当bool |
| 防闪烁（Ethernet中文表行名写“放闪烁”） | 本页下节与[参数配置](parameters.md)，T-C05-002 | 防闪烁开关与电力线路频率分别查询支持性，不能把bool当50/60Hz枚举 |
| Denoising Level / 去噪等级 | 本页下节与[参数配置](parameters.md)，T-C05-002 | 彩色CCI去噪与深度硬件降噪、主机后处理是不同入口；AE条件须保留 |
| AE ROI | [ROI与像素方向](advanced-configuration.md)，T-C05-009 | 使用当前传感器/profile的坐标；不拿手册最大尺寸或默认矩形直接写入另一profile |
| Mirror、Flip、Rotate | [ROI与像素方向](advanced-configuration.md)，T-C05-009 | 分清设备属性与主机变换；源表的MJPEG例外、实际宽高/像素关系及标定一起核对 |
| Laser Control、Laser Power Level、Laser Status | [激光及交替](laser-interleave.md)，T-C05-003、T-C18-002 | 开关、功率等级和帧间模式分别处理；旧表Laser Status合并的名称不能当一个通用bool |
| Depth Unit | [数据语义](../data-validation.md)、[参数配置](parameters.md)，T-C04-001、T-C05-001 | 配置单位/精度与帧内实际scale分别记录；不能把手册默认1或0.1固定写进消费者 |
| HDR、HDR曝光/增益、Alternating Sequence、Sequence index | [HDR流程](hdr.md)，T-C05-005/006；[帧交替](laser-interleave.md)，T-C18-002 | 交替采集、各组参数和合并输出分别验证，不等价于一个滤波开关；原表重复标签见下节 |
| Disparity to Depth | [数据处理](data-processing.md)、[图像格式](image-formats.md)，T-C04-001、T-C07-006 | 区分设备转换与SDK转换，实际结果必须是可解释的深度；这不是Depth to Color对齐 |
| Disparity Range Mode、Disparity Search Offset | [视差配置](advanced-configuration.md)，T-C05-009 | 手册像素搜索宽度与API模式编码分开；流状态、预设和分辨率限制按具体版本核对 |
| Hardware Noise Removal、Post Processing | [处理链](data-processing.md)，T-C07-002/006 | 设备硬件处理、推荐主机链和动态schema分别查询；开关存在不能代替真实输出比较 |
| Depth Preset、Preset | [预设与模式](parameters.md)，T-C05-004 | 读设备实际列表、名称和版本，不凭示例名称猜支持 |
| 彩色预设模式（Default / Warm biased AWB） | [彩色预设](advanced-configuration.md)，T-C05-008 | 按彩色预设支持性、名称列表与切换接口操作；不将手册0/1直接写为深度预设或优先级属性 |
| Optional Depth Preset | [维护](maintenance.md)，T-C17-003 | 安装预设与切换已有预设不同；容量、覆盖集合及正式文件条件分别核对 |
| Metadata | [逐帧元数据](frame-metadata.md)，T-C18-005 | 检查当前字段支持性和逐帧值；开启状态或默认值不证明所有字段都可用 |
| Synchronization、Trigger Out Enable | [多机同步](multi-camera.md)、[GMSL同步](gmsl-synchronization.md)，T-C14-002/003 | 模式设置、输出信号和物理曝光效果分别验证；表中默认Standalone不替代本次任务请求 |

## 彩色成像控制的几个实际条件

固定[Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)的`OB_PROP_COLOR_DENOISING_LEVEL_INT`定义0为Auto、1–8为手动等级，并明确**AE关闭时该设置无效**。因此不能先无条件关闭AE，再声称手动去噪已生效。客户要求固定曝光且同时使用这一入口时，先检查条件是否兼容；只有客户允许时才选择其他处理路径，不能暗中改变曝光目标。比较去噪效果时保留实际曝光/增益、场景、输入格式和锐度变化，不能把曝光变化造成的噪声变化都归于去噪等级。

该属性不是`OB_PROP_HW_NOISE_REMOVE_FILTER_ENABLE_BOOL`，也不是主机SpatialFilter。彩色表里的去噪描述不能证明深度处理链已经配置；设备不支持或wrapper未暴露时，按实际接口差异处理，不通过猜属性ID尝试。

Brightness在已核对控制表中描述为AE开启时应用的亮度调整；White Balance的手动设置条件则是AWB关闭。分别处理这些依赖，不用“调整参数前全部关闭自动控制”的通用步骤。曝光优先可能通过降低实际帧率来满足曝光要求；指定帧率任务要一起核对真实数据速率，不能只读回曝光值。

Ethernet中文页38把电力线路频率和防闪烁开关分成两行。固定Property.h也分别定义`OB_PROP_COLOR_POWER_LINE_FREQUENCY_INT`与`OB_PROP_COLOR_ANTI_FLICKER_BOOL`；先查各自类型、权限和范围，再按任务设置与读回。不能从频率选择推断另一开关已经开启。彩色预设使用[Advanced.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Advanced.h)的支持性、可用名称、切换和当前名称接口，不从表中0–1推断API整数编码；`OB_PROP_COLOR_PRESET_PRIORITY_INT`的名称也不能作为预设切换接口的替代依据。

中文IR表里的“亮度”描述为自动曝光的目标亮度，应按IR/深度AE控制路径核对；不要因行名相同便写彩色Brightness属性。旋转表虽然以0和270列最小/最大值，描述明确只列0°、90°、180°、270°，不能据此接受区间内任意角度。

## 表格差异与不能直接执行的数值

- **单位和列内型号条件**：已核对英文表的深度曝光采用us、彩色曝光采用100us；中文330 USB页48及GMSL页37的彩色曝光行没有明确单位，不能从英文同名行补填。305中文V1.0页33明确写100us、最大10000，与其他表并不一致；不据此推导所有版本都接受该值。手册数值、SDK属性、ROS参数和metadata分别确认单位与列内型号条件。
- **背光补偿不是统一bool**：330 USB V1.6页47列Disable/Enable、默认Disable；V1.8修订文档页52列0–6、默认3。305中文V1.1页32也列0–6、默认3，305英文V1.0页33仍为Disable/Enable。保留版本差异，使用当前设备范围和模式含义，不把0–6硬编码成所有型号范围。
- **305g英文V1.0的单值单元格**：页39–40多项Settings只给0、-64、2800等单值，而默认列可能为1、0、4600。它们不足以构成完整合法范围，不能解释为只允许该单值。去噪描述写默认自动，Default Setting却写1；保留此歧义，不自动选择一方作为运行时默认值。
- **ROI表述不齐**：305英文页33、330部分长基线彩色表把1280×800的T/B范围写到779；305g页40的四边又全写0。原页已核对，不把这些数字静默改成799或“全图”哨兵。确认具体ROI协议、当前profile及读回；尤其不能把最大尺寸列和默认尺寸列拼成一个矩形。
- **时机需具体到版本/接口**：305中文V1.1页31、330 USB较新表页50写开深度流后配置视差搜索范围；[固件变更记录](firmware-release-notes.md)又列出特定版本新增的起流前配置能力。不能压成所有版本统一的“只能起流前”或“只能起流后”，也不能把只读CURRENT属性当作设置入口。
- **图像变换的格式例外**：330 USB V1.6页46、GMSL页42和Ethernet页39将彩色Mirror/Flip/Rotate标为Except MJPEG。需要对MJPEG图像变换时，不能把这些设备表直接当支持证明；若采用主机解码后处理，应明确实际路线，并同步处理像素、尺寸和CameraInfo。
- **中文表的列名不能套用英文表**：305中文V1.0页32彩色表头为最小值/最大值，但AE最大曝光一行分别填1–1999与156；不能擅自将156解释为默认值。305g中文页33–34则明确为最小值/默认值，多项缺少最大值，去噪描述默认自动但默认列为1；保留两处依据，不合成一个完整范围。
- **HDR重复标签**：330 USB中文页46与GMSL中文页36两组名称均写HDR-曝光1，但第二组描述列明确为“对应HDR第二帧”；重复的是名称，不能说描述也写第一帧。按描述列、匹配SDK的HDR配置字段与序列身份区分两组曝光/增益，不静默把第二组原名称改成曝光2。Ethernet中文页36明确列曝光2。可对照[USB原页HDR区域](../../upstream/manuals/manual-4d5229f3abc8f9e3/page-0046.md)。
- **接口文字不等于完整支持条件**：USB和Ethernet中文深度表的metadata描述也出现“MIPI元数据”。不能据此认定metadata只支持MIPI，或宣称表中所有字段都能在当前接口读取；按[逐帧元数据](frame-metadata.md)查询具体字段支持性。
- **版本差异独立保留**：305中文V1.0深度单位默认1、曝光优先默认开启，V1.1相应表分别为0.1和关闭；GMSL中文封面V1.2与正文页眉V1.0也未统一。读取时同时报告PDF哈希和正文条件，不能仅选数值更合理的一版覆盖另一版。

查到资料差异时仍可继续完成已有明确依据的部分，但未解决的范围、默认值、编码或操作时机必须保留在结果中。查询任务给出原页与差异即可；配置任务还须取得适用接口条件、设备读回和客户需要的实际效果，不能把解释限制当成功完成配置。
