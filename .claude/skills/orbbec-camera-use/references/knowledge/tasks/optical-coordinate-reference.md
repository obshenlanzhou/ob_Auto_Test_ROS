# Gemini 330 USB V1.6 光学坐标系、光心与测距起点

本页回答光心在哪里、XYZ 朝向、安装孔到光心的位置、玻璃面到测距零点的距离，以及这些数值能否直接用于 SDK 外参或 ROS TF。适用 **Gemini 335、336、335L、336L USB**，来源为 [Datasheet V1.6 原 PDF](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/04/22062452/Gemini-330-series-Datasheet-V1.6.pdf>)，修订记录日期 2025-04-10。不能套用到 335Lg/338Lg、335Le/338Le 或其他版本；仓库另存的 V1.8 是独立资料。

For Gemini 335, 336, 335L and 336L USB, this V1.6 guide explains the Depth, Color and IMU coordinate system origins and axes, mounting references, optical-center positions versus calibrated extrinsics, and the front-glass depth reference. For nominal IMU positions, this project adopts page-38 magnitudes with signs from page-40 IMU-minus-Depth positions; a zero difference retains the page-38 sign. Original tables remain separately available. Verify other interfaces and document revisions separately.

原文物理页 38–41 的页脚也标为 38–41，已逐页看图核对。下列分别列出手册原表和本项目采用的标称参考值，不是某台相机的实测标定。[coordinates.json](../tables/gemini-330-usb-v1.6-coordinates.json) 的 `tables` 保留原表，`project_adopted_nominal_reference` 单独记录项目采用规则与结果；各组保留自己的参考原点。

## 光心、原点与 XYZ 方向

[第 38 页正文和表 4-8-1](../../upstream/manuals/manual-d8013fc4df34fb98/page-0038.md)定义：Depth 原点是左 IR 光心，Color 原点是 RGB 光心，IMU 原点是传感器物理中心、位于左 IR 后方；默认 3D 相机原点是 Depth。XYZ 正方向为向右、向下、向前。原文明确 Depth/Color 的标称坐标轴方向相同；按该标称模型推导时可取 R=I，这不证明每台设备的实测旋转严格为单位矩阵。底面按 1/4 螺孔所在平面定义，正面为玻璃盖板面。

[第 39 页坐标轴原图](../../upstream/manuals/manual-d8013fc4df34fb98/page-0039.md)分别画出两个型号组的 IMU、Depth、RGB 坐标系。图为从相机前方看向机身，X+ 箭头在观察者左侧；不要把页面左右当成相机坐标方向。前向 Z+ 指向被测场景；机械底视图/侧视图需各自核对观察方向。

图的观察方向不说明采集图像是否镜像，也不能据此将像素u轴反向。作为数学核对，在未镜像/翻转的针孔像素模型中`u=fx*X/Z+cx`；`fx>0、Z>0`时，X增加对应u增加。实际图像仍须根据输出profile及[图像几何变换](calibration.md#图像几何改变后的参数与像素)核对处理状态。这是像素模型关系，不是对当前相机镜像配置的读回。

表 4-8-1：各中心在 **Depth 原点参考系**中的位置，单位 **mm**：

| 型号 | 中心 | X | Y | Z |
| --- | --- | ---: | ---: | ---: |
| 335/336 | Depth | 0 | 0 | 0 |
| 335/336 | Color | 14.00 | 0 | 2.02 |
| 335/336 | IMU | -0.246 | -0.065 | -16.948 |
| 335L/336L | Depth | 0 | 0 | 0 |
| 335L/336L | Color | 23.75 | 0 | 0 |
| 335L/336L | IMU | 7.866 | 1.068 | -14.248 |

原图：[第 38 页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0038.md)。查询时同时给出型号、V1.6、表号和单位。

## 安装孔参考位置与项目采用规则

[第 40 页表 4-8-3、4-8-4](../../upstream/manuals/manual-d8013fc4df34fb98/page-0040.md)把 **安装孔中心**列为零点。下表逐项保留原值，单位 mm；下方投影图和脚注注明各参考点为部件或位置的中心。

参考孔须按该表配图识别：标记位于带鳍片的背面视图；同版[机械图物理65页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0065.md)另画出底部1/4螺孔。前文“1/4螺孔所在平面定义为底面”不等于表内原点就是该底孔。中文USB V1.6的[物理37页](../../upstream/manuals/manual-4d5229f3abc8f9e3/page-0037.md)明确建议参考背部左侧安装孔中心，但没有在该句指定螺纹类型。实际安装使用其他孔、孔间中点或支架基准时，必须先建立其与表参考孔的关系，不能直接改表中原点名称。

The table's illustrated rear mounting reference is distinct from the bottom 1/4 screw hole. A definition of the bottom face does not identify the table origin. Match the marked feature and view before using its coordinates; do not infer a thread type from the coordinate table alone.

| 型号 | 中心 | X | Y | Z |
| --- | --- | ---: | ---: | ---: |
| 335/336 | Mounting hole | 0 | 0 | 0 |
| 335/336 | Depth | -2.5 | 0 | 25.77 |
| 335/336 | Color | 11.5 | 0 | 27.79 |
| 335/336 | IMU | -2.5 | 0.07 | 8.82 |
| 335L/336L | Mounting hole | 0 | 0 | 0 |
| 335L/336L | Depth | 0 | 0 | 22.92 |
| 335L/336L | Color | 23.75 | 0 | 22.92 |
| 335L/336L | IMU | 7.87 | -1.07 | 8.67 |

两张原表仍有差异：假设坐标轴相同、仅原点平移，第 40 页的 IMU 位置减 Depth 位置，335/336 得到 (0, +0.07, -16.95)，335L/336L 得到 (+7.87, -1.07, -14.25) mm。与第 38 页相比，两个型号组的 Y 符号相反，335/336 的 X 也不同；这些差异不能全部归为舍入。两表及[第 40 页原图](../../upstream/manuals/manual-d8013fc4df34fb98/page-0040.md)保留原值。

### 本项目采用的 IMU 标称位置

2026-11-17 明确采用：**以第 40 页的符号为准，以第 38 页的数值大小为准。** 符号取第 40 页 **IMU − Depth** 的结果，数值大小取第 38 页各分量的绝对值；不能直接使用安装孔参考表的 Z 正号。335/336 的 X 相减为 0，不能提供正负信息，因此保留第 38 页的 X=-0.246 mm。

下表是 **IMU 物理中心在 Depth 光心参考系中的位置**，XYZ 正方向为右、下、前，单位 **mm**：

| 型号 | X | Y | Z |
| --- | ---: | ---: | ---: |
| Gemini 335 / Gemini 336 | -0.246 | +0.065 | -16.948 |
| Gemini 335L / Gemini 336L | +7.866 | -1.068 | -14.248 |

这是本项目明确指定的标称机械参考规则，不是原表逐字转录、官方勘误或设备实测标定。查询项目采用值时使用本表；查询手册原文时返回对应原表并说明两者区别。SDK/ROS 变换仍须区分位置向量、旋转和变换方向，不能把本表直接冒充设备标定外参。

Project convention adopted on 2026-11-17: use the absolute component values from page 38 and the signs of IMU minus Depth from page 40. For Gemini 335/336, the page-40 X difference is zero, so retain the page-38 X sign. The adopted IMU positions in the Depth optical frame are **(-0.246, +0.065, -16.948) mm** for 335/336 and **(+7.866, -1.068, -14.248) mm** for 335L/336L. This is a project nominal reference, not an official erratum or device calibration; original source tables are preserved.

## 测距起点、前盖玻璃与 Z′

[第 41 页 §4.9、表 4-9-1](../../upstream/manuals/manual-d8013fc4df34fb98/page-0041.md)定义深度为零的起点/平面，列出各零点到前盖玻璃的距离 Z′。单位 mm，LRM 保留原表名称：

| 型号 | Depth Z′ | RGB Z′ | LRM Z′ |
| --- | ---: | ---: | ---: |
| Gemini 335 | 4.230 | 2.210 | 0 |
| Gemini 336 | 4.930 | 2.910 | 0.7 |
| Gemini 335L | 4.080 | 4.080 | 0 |
| Gemini 336L | 4.780 | 4.780 | 0.7 |

[原图](../../upstream/manuals/manual-d8013fc4df34fb98/page-0041.md)把起点画在玻璃面后方。由图作几何推导：在沿光轴、相同平行基准面的测量条件下，若 L 为从玻璃到目标的轴向距离，则 Z=L+Z′，反向 L=Z−Z′。例如 335L 的 Depth 标称 Z′=4.080 mm。这是基准面换算，不能把它作为任意离轴点的欧氏距离修正，也不能替代深度比例、畸变、精度标定或实际装配公差。

对本版Gemini 335，在上述同轴、同基准假设下，`25.77+4.230=30.00 mm`与`27.79+2.210=30.00 mm`表示安装孔参考面到玻璃的距离一致；Depth与Color零点分别在玻璃后4.230和2.210 mm，并不共面。这是两表的条件性几何核对，不能外推为所有型号的共同尺寸。已有SDK深度若已从Depth零点计量，反投影只按该帧的单位/比例和匹配模型处理，不再额外加Z′；Z′只用于玻璃基准与零点基准之间的量测换算。

## 光心位置不能直接当外参平移

手册表列出“目标原点在源参考系中的位置” C；通用的[位置、位移与外参平移](calibration.md#positions-displacement-and-extrinsic-translation)区分同参考系的位置差、轴向变换和source→target平移。对`p_target=R*p_source+t`，把目标原点代入得到`0=R*C+t`，所以`t=-R*C`；目标原点只有在目标坐标系中才是零。按本节Depth/Color轴同向的标称模型，R=I、t=−C；实际设备旋转仍须读取匹配profile的外参。

因此，335L 的 RGB 光心标称位于 Depth 的 +23.75 mm，不代表 depth→color 平移 t 是 +23.75 mm。实际投影、D2C 和点云必须读取目标相机、目标 profile 的 `getExtrinsicTo` / `get_extrinsic_to`，记录旋转、平移方向和单位。不能用手册标称中心间距替代每台设备标定。

ROS 集成还需核对 `frame_id`、父子坐标系和 wrapper 的变换方向；`camera_link` 与光学 frame 不能仅凭名称判为同一坐标系。SDK 毫米到 ROS 米只换算一次。跨相机外参必须来自对应安装组合的标定，以上单台结构尺寸不足以生成跨机 TF。

## MCP 查询与回答验收

沿用现有服务：`search` 找主题，`list_manuals(model="Gemini 335L")` 选择明确的 V1.6 文档 ID `manual-d8013fc4df34fb98`，`get_manual_page` 读 38–41 页，`render_manual_page` 看原图；无需增加工具。纯文字 Agent 可读本页和结构化表，公开版的原页渲染从该版的公开 PDF 直链下载并校验后打开。

回答“335L 光心在哪里”“坐标系如何对齐”“测距从玻璃还是光心开始”时，至少保留型号/接口/版本、参考原点、轴方向、单位、页码/表号及原图位置。涉及 IMU 时区分原表值与项目采用值：本项目的标称位置使用上述采用表，说明第 40 页符号、第 38 页数值大小及零差值保留原符号的规则；逐字查询原手册仍返回原值。涉及 SDK/ROS 时区分标称位置与实际标定、位置向量与变换平移。指定 V1.6 却只检索到其他版本，或查询 335Lg 却套用此表，均不通过。资料查询通过不表示实际坐标对齐精度通过。

转换页中标为“Editorial note / 编者说明”的内容是仓库整理补充，不是原PDF原句或脚注。可以引用其解释并说明性质；逐字引用手册时须核对未标为编者说明的正文及原页，不能把整理者句子加引号归给原作者。

For Ethernet models, use the separate [Ethernet V1.0 reference](../hardware-reference.md#ethernet-v10-coordinate-reference). The USB V1.6 tables above are not substitutes for the Ethernet optical-center, mounting or zero-point references.
