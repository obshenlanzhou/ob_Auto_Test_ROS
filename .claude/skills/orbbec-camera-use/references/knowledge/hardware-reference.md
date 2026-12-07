# 型号手册与关键图表

查找中英文官网规格书、固件记录、结构图和认证资料时，先看[资料中心收录状态](official-resource-catalogue.md)。链接清单、已下载PDF和已看图核对的页面是不同状态。

相机的供电、接口引脚、安装尺寸、视场及触发约束从对应型号/接口/版本手册读取；设备实际支持的流组合与参数仍由匹配SDK查询。不能把相近型号或不同接口的规格合并成一张通用参数表。

先 `manuals --model "Gemini 335Le"` 取得文档ID、版本、`version_notes`和`topic_pages`，再用 `manual-page <id> <物理页>`读取当前主题。接线、尺寸、跨列参数表须同时用 `render-page`看原PDF；表格和脚注跨页时继续读后页。`visual_review_note`记录已看过页面中的注意点，`reviewed_for_topic_routing`只表示关键图表定位与所注明差异已核对，不表示整本手册或电气/实机效果已验收。

不知道章节或主题页码时，用`search "关键词" --manual-id <文档ID>`在所选手册内全文查找，再展开命中的页和原图。MCP使用同一`search`工具的`manual_id`参数；这与按单条来源精确筛选的`source_id`不同。Use `search(manual_id="<id>", query="<keywords>")` to search the selected manual, including topics absent from the navigation table. Keep the selected model, interface and document version when following results.

查询光心和坐标系时，读取所选文档的 `coordinate_system_optical_centers` 全部页码，包含章节起始、续句、坐标图和安装参考表；测距零点及玻璃基准另读 `depth_reference_plane`。同一页可能同时属于两个主题。主题页码用于定位，数值仍按该页的 `structured_review_status` 和原图核对；中英文及不同接口/版本分别选文档，不能仅凭系列名称互换。

For optical-center and coordinate-frame questions, select the exact model/interface/version document and read **all** pages in `coordinate_system_optical_centers`; use `depth_reference_plane` for depth zero and front-glass references. These routes include continuation and figure pages. Page review status remains separate from topic location.

| 主题键 | 查询内容 |
| --- | --- |
| technical_specifications_depth_profiles | 规格总表、分辨率/帧率条件 |
| dimensions_mounting | 外形、孔位、螺纹深度与安装图 |
| coordinate_system_optical_centers | Depth/RGB/IMU原点、XYZ朝向、光心与安装孔参考位置 |
| depth_reference_plane | 测距零点、前盖玻璃和Z′距离 |
| power_consumption | 供电要求、平均/峰值功耗及测试配置 |
| interfaces_pinout | 连接器方向、针脚定义及接口电平 |
| synchronization_trigger_timing | 触发间隔、脉宽、同步信号与模式 |
| working_distance_fov | Minimum-Z、视场、纵横比和距离条件 |
| gmsl_board_topology | 串行器/解串器、CSI/I2C与参考载板网络 |
| poc_power_sequence | PoC电压/供给能力、电感、限流与上电间隔 |
| document_identity | 封面名称、版次、目录和下载名差异 |
| software_configuration | 手册中的配置示例及其SDK版本条件 |
| camera_controls | 深度/彩色控制表、跨页条件与默认值歧义 |

当前主要路由文档：

| 型号/接口 | 文档ID | 版本条件 |
| --- | --- | --- |
| Gemini 305 USB | manual-a202253914350914 | 英文V1.0 |
| Gemini 305 USB | manual-717d9fe5680c2b8b | 中文V1.1，部分参数与英文V1.0不同 |
| Gemini 305g | manual-d5fe33370f40678e | 英文V1.0，USB/GMSL分别看供电及接口 |
| Gemini 335/336/335L/336L USB | manual-727c833f226d1449 | 英文 V1.8，封面、页眉和修订记录一致 |
| Gemini 335/336/335L/336L USB | manual-d8013fc4df34fb98 | 英文V1.6；页38–41为坐标系、光心、安装参考与测距起点 |
| Gemini 335Lg/338Lg | manual-50fb75c4a943d9fd | 英文V1.2 |
| Gemini 345Lg | manual-2c41b6956d71fbdf / manual-35e9d9a8397ed35c | 英文 V2.2、中文 V2.1，§3.3 说明 USB 和 FAKRA 接口 |
| Gemini 335Le/338Le Ethernet | manual-249eed01c07b40c3 | 英文V1.0，M12与M8功能不同 |
| Gemini 335Lg参考硬件设计 | manual-1c6440608bb87ce5 / manual-5096f98d60741e70 | 中英各4页，无独立修订号，以固定源码提交及PDF哈希区分 |
| 多机同步集线器附件 | manual-f475b572a761fbd6 | 下载名含Sync Hub 2，封面/页眉为Dev/Pro v1.0；按正文型号/线缆条件读取 |
| GMSL主机触发多机说明 | manual-9059a0ee83cd45b2 | 页1题名Gemini 305g，页3另列335Lg/338Lg/345Lg；无独立文档版次，示例固件不能跨型号套用 |

这些是已收录的明确文档版本，不是对“最新固件”或所有硬件修订的保证。其余手册仍可通过完整列表和文本检索访问。

USB 与 GMSL 换接时，按[双接口型号的接线与拨档](tasks/gmsl.md#gmsl-transport-mode)核对对应规格书。

[手册控制表与任务对应](tasks/manual-controls.md)覆盖已核对原页的13份规格书、38个控制表页面，连接曝光、去噪、ROI、背光、视差、HDR和彩色预设等使用路径；其中305g两份中文PDF的选定页通过相同渲染内容核对。控制表的数字不直接替代当前设备范围；其他手册章节与版本仍需分别盘点。

[V1.6光学坐标与测距基准](tasks/optical-coordinate-reference.md)保留四页原图、原始结构化表及IMU两表的差异，并给出项目采用规则：第40页IMU−Depth的符号与第38页数值大小组合，零差值保留第38页符号。项目采用值单独记录，不作为官方勘误。查询坐标对齐时先确认参考原点与方向，再读取实际SDK标定；不能从安装尺寸直接生成跨相机外参。

GMSL参考板框图的连接关系另整理为 [硬件条件与参考连接](tasks/gmsl-hardware.md)：区分串行器/解串器MFP、连接器物理Pin与Linux GPIO编号，并分别保留PoC供给能力、电感带载能力和限流条件。

## 已识别的版本差异与歧义

- 305英文V1.0物理页30的30fps被动触发行给出0–15Hz；中文V1.1物理页29给出0–30Hz。Minimum-Z和60fps分辨率总表也有版本差异。报告具体来源，不合并数值；目标固件/模式适用性需核对。
- 305英文V1.0页15、中文V1.1页13及305g英文V1.0页16的Type-C B10/B11，名称负/正与功能说明正/负相反。保留原表冲突，不能依据其中一列自行决定接线。
- 当前官方 330 USB 英文文档的封面、页眉和物理第 3 页修订记录均为 V1.8（2026-10-13）。第 2 页的 V1.7 是历史版本条目。
- 330 USB物理页32的脚注依赖红/蓝分辨率标记，本次原页渲染未见对应彩色标记。不得据此推导某型号完整profile集合，应查询目标设备。
- Sync Hub Dev/Pro v1.0物理页6的相机8针与RJ45母座针序不同；页7的Dev扩展线还有交叉端。详见[同步附件指南](tasks/sync-hub.md)，不能只按线色或RJ45外形替代针序核对。
- 从Physis产品入口发现的37页合集，其PDF封面为“智能机器人视觉产品手册”。发现入口与文档适用型号分开记录，不能将自动标题或链接来源当作独立Physis手册证据。
- GMSL同步说明物理页2的MFP8名称为RESTART、描述却重复SYNC_OUT；页7的10fps行同时写间隔≥133.4ms和0–10Hz，不能直接互换。完整条件和跨版本差异见[GMSL同步指南](tasks/gmsl-synchronization.md)，不静默修正原表或据此操作引脚。

## 使用数值时保留条件

同步连接器VCC与主供电不是同一项。330 USB/GMSL的同步口与335Le/338Le的M8电平/针序不同；依据连接器公母、观察方向和完整针脚图接线。平均功耗、峰值功耗、电源输出能力和推荐供电配置分开记录。例如GMSL手册页48分别列默认和性能供电要求，不能只引用概览中的默认值。

profile帧率与被动触发最高频率分别读取。深度/IR/RGB和对齐前后的FOV各有条件；Minimum-Z受视差范围、预设、分辨率及场景影响。测距精度还受距离、ROI等条件约束，不将规格总表的一项数值外推至全部配置。

330 USB英文V1.6的完整机械图见[335物理65页](../upstream/manuals/manual-d8013fc4df34fb98/page-0065.md)、[336物理66页](../upstream/manuals/manual-d8013fc4df34fb98/page-0066.md)、[335L物理67页](../upstream/manuals/manual-d8013fc4df34fb98/page-0067.md)、[336L物理68页](../upstream/manuals/manual-d8013fc4df34fb98/page-0068.md)。底部1/4-20UNC的最大插入深度分别为小基线5mm、长基线8mm；背部安装点分别为M3最大3mm、M4最大4mm。其它孔位、扭矩和公差沿原图各自的标注读取；336L的`2-M2-H3.5`不改写成最大插入深度。

功耗/温度/IP查询读取[物理53页配置和平均功耗](../upstream/manuals/manual-d8013fc4df34fb98/page-0053.md)、[54页条件及脚注](../upstream/manuals/manual-d8013fc4df34fb98/page-0054.md)、[55页防护条件](../upstream/manuals/manual-d8013fc4df34fb98/page-0055.md)。Max Power Configuration表的输出仍是平均功耗，不替代峰值规格；IP67标的是USB Type-C连接器，长基线相机行是IP65且带接口使用条件。页11与页54的储存/背壳温度范围不同，保留原页与条件，不能拼成一个无条件工作范围。

## Ethernet V1.0 coordinate reference

For Gemini 335Le/338Le, use the separate [Ethernet V1.0 manual](<https://orbbec-debian-repos-aws.s3.amazonaws.com/product/Orbbec%20Gemini%20330%20Serise%20Datasheet%20for%20Ethernet%20Devices_V1.0.pdf>). [Physical page 31](../upstream/manuals/manual-249eed01c07b40c3/page-0031.md) defines the default depth origin at the left IR optical center, color at the RGB optical center, and IMU at its physical sensor center. The optical axes point right, down and forward; the [front-view schematic](../upstream/manuals/manual-249eed01c07b40c3/page-0032.md) consequently draws X+ to the viewer’s left. The source states that D2C changes the depth origin and intrinsics to the color geometry.

The numerical camera rows on [page 31](../upstream/manuals/manual-249eed01c07b40c3/page-0031.md) and [page 33](../upstream/manuals/manual-249eed01c07b40c3/page-0033.md) explicitly name **Gemini 335Le**, although the captions name both Ethernet models. Keep that narrower numerical scope. The depth-zero and mounting-hole-zero tables do not define a usable rigid transform by themselves. Under the additional assumption of identical axes and pure origin translation, subtracting the page-33 rows gives an IMU position relative to Depth of `(7.87, -1.07, -13.85) mm`; page 31 instead lists `(7.866, +1.068, -14.248) mm`. The manual does not resolve this difference; see [DIFF-019](CONFLICTS.md). Preserve both tables and use matching device/profile calibration for projection, D2C and ROS TF. A nominal optical-center position is also different from the source-to-target translation in `p_target = R*p_source + t`.

Page 33 separately lists the front-glass zero-point distances: Depth/RGB `4.080 mm`, LRM `0 mm`. Its paragraph names 335Le; retain that scope and the original LRM label without inferring an available sensor/API. These zero-point distances, mounting references and calibrated extrinsics answer different questions; none should replace the others.

For an explicit LRM capability statement, [Ethernet physical pages18–19](../upstream/manuals/manual-249eed01c07b40c3/page-0018.md) describe a built-in single-point dToF ranging module in both335Le and338Le, its wavelength/FOV and distance-dependent accuracy. This is separate evidence from the page33 zero-point label. For the already documented ROS2 distance topic/service, property support checks and the LDP configuration side effect, follow the [LRM section of the ROS2 consumer guide](tasks/ros2-consumer.md). Device support and actual data still require the stated SDK/property checks.

Ethernet V1.0 has a cable-reference inconsistency: the data-cable BOM on [physical page58](../upstream/manuals/manual-249eed01c07b40c3/page-0058.md) literally says“ M12 X coded12-pin, Female”, while the same drawing and connection table number pins1–8. The [device M12 definition on page14](../upstream/manuals/manual-249eed01c07b40c3/page-0014.md) also lists eight pins. Both original descriptions are preserved as [DIFF-020](CONFLICTS.md); confirm the actual connector, keyed view and authoritative cable drawing before selecting or wiring a cable. The source BOM text cannot establish a12pin device interface.

## Ethernet V1.0 power and storage conditions

The English [revision table on physical page2](../upstream/manuals/manual-249eed01c07b40c3/page-0002.md) records V1.0 initial release on2026-08-10; the Chinese [revision table on page2](../upstream/manuals/manual-c62c1888174cbf44/page-0002.md) records V1.0首次发行 on2026-07-13. The shared version label does not establish identical contents or a hardware-revision mapping.

| Source condition | English edition | Chinese edition |
| --- | --- | --- |
| Table5-2-1 PoE supply requirement | `IEEE802.3af`, [page45](../upstream/manuals/manual-249eed01c07b40c3/page-0045.md) | `IEEE802.3af/at`, [page42](../upstream/manuals/manual-c62c1888174cbf44/page-0042.md) |
| Unpowered-storage humidity entry | `Temperature/RH:60℃/95%`, Table5-2-3, [page46](../upstream/manuals/manual-249eed01c07b40c3/page-0046.md) | `温度/RH:60℃/90%`, Table5-2-4, [page44](../upstream/manuals/manual-c62c1888174cbf44/page-0044.md) |

Both power tables give DC`≥1A@9–24V`. The overview supply rows say only802.3af in both editions ([English9](../upstream/manuals/manual-249eed01c07b40c3/page-0009.md), [Chinese10](../upstream/manuals/manual-c62c1888174cbf44/page-0010.md)). Supply requirements and measured/peak power draw are different quantities. The overview storage rows use5–90%RH(non-condensing); preserve that statement separately from the detailed tables'60℃ humidity entries.

These differences are not resolved by the cited revision records. Cite the edition, physical page and row conditions; neither a language preference nor a later document date establishes the current unit's capability or closes the other edition's difference ([DIFF-025](CONFLICTS.md)).

## Gemini 305g Chinese V1.0 reference

Use the source-specific [Chinese V1.0 manual](<https://orbbec-debian-repos-aws.s3.amazonaws.com/product/Orbbec_Gemini%20305g%E4%BA%A7%E5%93%81%E8%A7%84%E6%A0%BC%E4%B9%A6%20V1.0%20.pdf>); its separately retained [site copy](<https://www.orbbec.com.cn/xin/wp-content/uploads/2026/11/Orbbec-Gemini-305g%E4%BA%A7%E5%93%81%E8%A7%84%E6%A0%BC%E4%B9%A6-V1.0.pdf>) has identical corresponding rendered pages and native content. The revision table is dated2026.05.10; the two mechanical drawings carry their own2026/06/02 creation dates. Both complete47-page conversions preserve original figures and source qualifications.

[Physical pages28–29](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0028.md) define the default depth and color origin at the **left RGB optical center**, with +Xright,+Ydown,+Zforward; the table labels the depth center“left IR”instead. Both default-origin rows are zero. The manual does not provide a complete right-color or mounting-hole transform here. Keep the left/default scope, read matching device/profile extrinsics for other frames, and preserve the [original axis schematic and3.95mm front-glass reference](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0029.md). The3.95mm reference applies before and afterD2C in this manual; it is separate from calibrated extrinsics and from330-series nominal offsets.

[Pages18–22](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0018.md) separate USB3,USB2 andGMSL profiles and Depth+Color versus DualColor presets. Continue across each page boundary before using a format/FPS cell. Preserve the literal source spellingMJEG and the USB high-resolution60fps qualification. [Page25](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0025.md) prints640×840 in its final RGB4:3FOV row; this differs from the640×480 stream configurations and does not establish another supported profile ([DIFF-021](CONFLICTS.md)). Typical intrinsics/FOV tables do not replace per-device calibration.

The [typical depth-performance notes on page36](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0036.md) explicitly require rich texture or clear features for passiveRGBstereo. Range, accuracy, spatial precision, temporal precision and fill rate retain their own test conditions. [Trigger timing on page30](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0030.md) and [synchronization on page31](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0031.md) must be read for this model: the30fps trigger row permits0–30Hz, and the≤5ms synchronization statement specifies auto exposure enabled. Neither is a measured timing result.

Keep the [temperature/IP conditions on page38](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0038.md) separate from the shorter specifications on8–9: long-storage and powered-case lower limits differ between those contexts ([DIFF-022](CONFLICTS.md));IP65 requires the supplied USBinterface cover and an inserted GMSLcable. The [page33 disparity footnote](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0033.md) and [page37 maximum-power preset](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0037.md) name different CloseRange presets for256; preserve both rather than assuming all presets support it ([DIFF-023](CONFLICTS.md)).

For wiring and installation, retain the [USB name/description polarity discrepancy on page13](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0013.md), the complete [17MFP rows on14–15](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0014.md), and both distinct original drawings: [G305G-FAKRA/110000182 on45](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0045.md), [G305G-SMB/110000181 on46](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0046.md). Pin names, signal directions, opticalFOV, mechanicalFOV, mounting depth and screw torque answer different questions; use the corresponding source labels and complete drawings.

The Gemini305 EnglishV1.0 [physical page21](../upstream/manuals/manual-a202253914350914/page-0021.md) repeats the page20 DualColorUSB3.0 table number/title while listing lower frame rates; it does not explicitly identify those rows asUSB2.0 ([DIFF-024](CONFLICTS.md)). Preserve the caption and values, then select from the actual device profiles. In both original20/21 right-color format cells, RGBA8 occurs once and the list ends with a slash; an extra repeatedRGBA8 in converted text is a transcription defect. The original right-color list omitsMJPEG, whereas the left-color list includes it.
