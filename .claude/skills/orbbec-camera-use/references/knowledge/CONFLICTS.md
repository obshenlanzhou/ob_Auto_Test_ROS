# 已识别的资料差异与未决问题

本页集中导航已核对的差异，详细事实维护在链接的主主题中。不同型号、版本、坐标约定或细分条件不自动构成矛盾；“未解释”表示现有证据不足以选择一个结论。这里不是完整的自动矛盾检测结果。

| ID | 主题与范围 | 当前状态 | 使用时的处理 |
| --- | --- | --- | --- |
| DIFF-001 | 330 USB V1.6的Depth原点与安装孔原点IMU位置表 | 已确定项目采用规则；原表差异仍保留，非官方勘误 | 标称位置取第40页IMU−Depth的符号、第38页数值大小；335/336的X差值为0，保留−0.246；设备标定另取，详见主主题 |
| DIFF-002 | 330 USB 英文文档的旧快照出现版次差异 | 官网更新后已解决 | 当前版本封面、页眉和物理第 3 页修订记录均为 V1.8 |
| DIFF-003 | 官网KC链接标为338Lg，证书设备名335Lg | 链接标签与正文身份差异，型号代码映射仍需核对 | 保留G40055-270与派生G40055-250，不直接用链接标签扩大证书适用范围 |
| DIFF-004 | 330固件1.8.10记录整体SDK列2.8.7，视差/ROI功能要求2.9.0及以上 | 具体功能条件与整体列层次不同，已给出读法 | 按目标功能的明确要求和型号列选择SDK，整体列不能覆盖全部专项条件 |
| DIFF-005 | 固定 SDK 的 timestampReset 前置条件及信号 | C++ 注释同时描述启用条件与禁用建议；固定实现写 `ENABLE`，Pages 的属性路线写 `SIGNAL` | 区分两条调用路径和配置缓存，依目标设备属性与实际帧验证归零及传播条件 |
| DIFF-006 | triggerCapture的适用同步模式注释 | C++一条attention写HARDWARE，正文及转发C接口写SOFTWARE | 当前软触发任务按C接口与公开流程选择，仍核对实际出帧；原注释保留待上游澄清 |
| DIFF-007 | Python的requirements.txt与pyproject依赖定义 | 固定文件约束不等价，av/numpy/pygame等有版本标记差异 | UV流程按pyproject/锁文件解析；示例requirements不当作等价锁定清单，实际wheel依赖另核对 |
| DIFF-008 | 305g中英文V1.0彩色控制表的去噪默认值及范围列 | 原页确认描述写默认自动、默认列为1；英文多项单值Settings与中文最小值列均不足以表示完整范围 | 保留原页及实际列名，查询当前设备范围/默认值，不把文字与列值擅自合并 |
| DIFF-009 | 部分彩色AE ROI表在1280×800条件下写T/B到779 | 原页表述与全图高度不齐，未解释是否为有效ROI限制 | 不自动修正成799或推断全图哨兵，核对当前profile、ROI协议和读回 |
| DIFF-010 | 305中文V1.0彩色表最小/最大列中的AE最大曝光 | 单元格分别为1–1999与156，与列名不齐 | 不把156改解释为默认值，保留原页并查询实际范围 |
| DIFF-011 | 330 USB/GMSL中文深度表重复HDR-曝光1 | 第二组名称仍写曝光1，但描述明确为第二帧 | 保留重复名称并结合描述列；使用匹配SDK的HDR字段和序列身份配置与验收 |
| DIFF-012 | 330 GMSL中文规格书封面V1.2、正文页眉V1.0 | 同一PDF版次标记不一致 | 同时报两处标记及固定PDF哈希，不改写上游正文 |
| DIFF-013 | 330 USB英文V1.6 USB2深度4:3行写640×360 | 分辨率与比例不齐；同页IR行写640×480，未解释 | 保留原文，通过实际SDK profile选配置，不静默修正或外推 |
| DIFF-014 | 330 USB英文V1.6长基线RGB4:3垂直FOV | 规格页写66°±3°，FOV总表写68°；名义值不同 | 保留页/表及公差条件，实际几何使用设备内参；不能据名义差异判定实测异常 |
| DIFF-015 | 330 USB英文V1.6长基线D2C示意图标题 | 16:10/16:9行的右图内标题写Depth ratio4:3，未解释 | 保留两种标签，不从内图标题推导可用profile或修改客户比例 |
| DIFF-016 | 330 USB英文V1.6同步脉冲持续时间 | 正文写100µs，Pin6定义写1ms，适用条件区别未解释 | 保留来源与引脚/模式条件，不自行合成通用脉宽 |
| DIFF-017 | 330 USB英文V1.6储存与背壳温度 | 页11规格表与页54条件表的上下限不同 | 保留型号、环境/背壳、是否上电及帧率脚注，不拼成统一范围 |
| DIFF-018 | 330 USB英文V1.6时间精度图标题与横轴 | 页51标题写vs.Time，图横轴实际为FOV类别且标@2m | 保留原文标签，不把FOV类别解释为时间采样 |
| DIFF-019 | 335Le Ethernet V1.0 depth-zero / mounting-hole-zero IMU positions | Under identical-axis and pure-translation assumptions, Y and Z differ; complete frame relation is not explained | Preserve both tables and their 335Le row scope; use applicable calibrated extrinsics, without choosing one table or changing signs |

| DIFF-020 | Ethernet V1.0 data-cable BOM and numbered pin diagram | BOM says12-pin; diagram/connection table number1–8 | Preserve both; use model-specific keyed connector definition and confirm authoritative cable drawing |


| DIFF-021 | 305g中文V1.0 RGB4:3FOV表与图像配置 | 第25页最后一行写640×840，图像配置表为640×480 | 保留原字样；不新增profile或自动修正；使用实际设备profile与标定 |
| DIFF-022 | 305g中文V1.0概览与存储/运行条件表 | 页9长期存储下限0°C、页38为-10°C；页8后壳下限-10°C、页38上电后壳为0°C | 保留各自是否上电、环境/后壳和视差条件，不拼成无条件扩展范围 |
| DIFF-023 | 305g中文V1.0视差256的预设范围 | 页33脚注仅列Close Range High Accuracy/High Density，页37功耗配置却写Close Range Default+256 | 保留两个上下文，确认目标设备/固件预设条件，不外推全部预设 |

| DIFF-024 | 305英文V1.0双路彩色表标题与帧率 | 第20/21页均印Table4-4-3 USB3.0，21页帧率更低且未明确标USB2.0 | 保留原标题/帧率，不能据此自行改接口身份；查询实际设备profile |

| DIFF-025 | 335Le/338Le Ethernet中英文V1.0电源与存储湿度表 | 两版日期不同；详细电源表及60℃不供电存储湿度的表述有差异，原因未说明 | 保留版次、页/表和条件分别引用；不推定实际设备真值或合并为统一规范 |
| DIFF-026 | FG12-16CH 公版 JetPack 7.2 安装脚本与模块发行字符串 | 脚本要求 `6.8.12-1021-tegra`，归档 v1.2.21 模块携带 `6.8.12-tegra`。在实测 L4T 39.2.0 上，整套模块通过符号 CRC 核对及普通加载 | 对已登记 FG12 组合按目标实况核查 ABI，再分别验收部署和设备 |
| DIFF-027 | 335Lg/338Lg GMSL V1.2 的 AUX 同步电压 | 同步正文描述 3.3 V 外部触发，针脚表给出 Pin 1 VCC 默认 1.8 V 及外供选项 | 分别核对触发输入和 Pin 1 电源。按实际 AUX 线束及两端电平确定 Hub 档位 |
| DIFF-028 | 固定同步分析器的显式 `global` | 跨设备采用全局时间，单机 RGB–D 配对仍使用设备时间。已用合成 CSV 复现 | 固定版本用 `auto` 并核对原始全局列、逐设备日志和帧配对 |
| DIFF-029 | 独立示例中 Gemini 2 系列同步设置掉电保留 | 根 README 按系列概括；型号页明确 2/2L 保留、215/210 需重配 | 按完整型号和对应支持模式配置，重新上电后读回 |
| DIFF-030 | 历史 aarch64 Tracker 的默认时长 | 历史工具 README 称默认运行至手动停止，固定 v2.4.3 ZIP 内实现设 30 分钟 | 先按制品确认选项、默认设备、时长和输出目录 |
| DIFF-031 | Femto Mega v1.3.1 的闭源 SDK 起点 | PCN `20250326001` 写 v1.10.15，官方发布行写 v1.10.16 | 按发布行选 v1.10.16 或以上，同时核对 Nano 批次和固件回退限制 |

## 证据与主主题

- DIFF-001：[光学坐标主题](tasks/optical-coordinate-reference.md)；[V1.6物理页38](../upstream/manuals/manual-d8013fc4df34fb98/page-0038.md)与[页40](../upstream/manuals/manual-d8013fc4df34fb98/page-0040.md)，两页原图随主题交付。
- DIFF-002：[手册导航的版本说明](hardware-reference.md)；[V1.8原始文档](<https://orbbec-debian-repos-aws.s3.amazonaws.com/product/Gemini%20330%20series%20Datasheet-V1.8.pdf>)。官网当前 PDF 的封面、页眉和修订记录均为 V1.8。
- DIFF-003：[资料中心收录状态](official-resource-catalogue.md)；[KC证书第1页](../upstream/manuals/manual-81cf45df058e2ffa/page-0001.md)，主题内提供原图。
- DIFF-004：[固件变更记录读法](tasks/firmware-release-notes.md)；[330变更表物理页1](../upstream/manuals/manual-b4d4f28e398833fe/page-0001.md)，同时读取逐项产品栏。
- DIFF-005：[时间戳重置主主题](tasks/diagnostics-and-time.md)；[Device.hpp](../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)的`timestampReset()`注释与[MultipleDevices.h](../upstream/OrbbecSDK_v2/include/libobsensor/h/MultipleDevices.h)的`ob_device_timestamp_reset`注释，固定提交`f5d59930ccb9a189f200e58fba4e2ae42664792d`。
- DIFF-006：[软触发主题](tasks/multi-camera.md)；同一固定提交的[Device.hpp](../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp) `triggerCapture()`与[MultipleDevices.h](../upstream/OrbbecSDK_v2/include/libobsensor/h/MultipleDevices.h) `ob_device_trigger_capture`。
- DIFF-007：[Python构建主主题](tasks/python-build.md)；固定提交`68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2`的[pyproject.toml](../upstream/pyorbbecsdk/pyproject.toml)与[requirements.txt](../upstream/pyorbbecsdk/requirements.txt)。
- DIFF-008：[手册控制表读法](tasks/manual-controls.md)；[305g英文V1.0物理页40](../upstream/manuals/manual-d5fe33370f40678e/page-0040.md)与[中文V1.0物理页34](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0034.md)。
- DIFF-009：[手册控制表读法](tasks/manual-controls.md)；[305英文V1.0物理页33](../upstream/manuals/manual-a202253914350914/page-0033.md)、[330 USB较新文档页51](../upstream/manuals/manual-727c833f226d1449/page-0051.md)；范围列与默认profile列分别保留。
- DIFF-010：[手册控制表读法](tasks/manual-controls.md)；[305中文V1.0物理页32](../upstream/manuals/manual-e103c9161a966c84/page-0032.md)，列名与数值以原PDF页图核对，OCR不作为修正依据。
- DIFF-011：[HDR流程](tasks/hdr.md)及[手册控制表读法](tasks/manual-controls.md)；[330 USB中文页46](../upstream/manuals/manual-4d5229f3abc8f9e3/page-0046.md)、[GMSL中文页36](../upstream/manuals/manual-92ce28a2221ca1cd/page-0036.md)。
- DIFF-012：[GMSL中文封面](../upstream/manuals/manual-92ce28a2221ca1cd/page-0001.md)与[控制表页36](../upstream/manuals/manual-92ce28a2221ca1cd/page-0036.md)，由原页复核两种版次。

- DIFF-013：[流配置主题](tasks/stream-configuration.md)；[USB2数据流原页26](../upstream/manuals/manual-d8013fc4df34fb98/page-0026.md)。
- DIFF-014：[FOV与内参主题](tasks/calibration.md)；[规格页10](../upstream/manuals/manual-d8013fc4df34fb98/page-0010.md)与[FOV总表页31](../upstream/manuals/manual-d8013fc4df34fb98/page-0031.md)。
- DIFF-015：[FOV与内参主题](tasks/calibration.md)；[原图页33](../upstream/manuals/manual-d8013fc4df34fb98/page-0033.md)。
- DIFF-016：[多机主主题](tasks/multi-camera.md)；[同步正文页43](../upstream/manuals/manual-d8013fc4df34fb98/page-0043.md)与[引脚定义页44](../upstream/manuals/manual-d8013fc4df34fb98/page-0044.md)。
- DIFF-017：[硬件参考](hardware-reference.md)；[规格页11](../upstream/manuals/manual-d8013fc4df34fb98/page-0011.md)与[条件表页54](../upstream/manuals/manual-d8013fc4df34fb98/page-0054.md)。
- DIFF-018：[原图页51](../upstream/manuals/manual-d8013fc4df34fb98/page-0051.md)。

- DIFF-019：[Ethernet coordinate reference](hardware-reference.md#ethernet-v10-coordinate-reference)；[physical page31](../upstream/manuals/manual-249eed01c07b40c3/page-0031.md)与[page33](../upstream/manuals/manual-249eed01c07b40c3/page-0033.md)，原图和两个参考原点分别保留。

- DIFF-020：[Ethernet hardware reference](hardware-reference.md)；[cable drawing physical58](../upstream/manuals/manual-249eed01c07b40c3/page-0058.md)与[device M12 pinout physical14](../upstream/manuals/manual-249eed01c07b40c3/page-0014.md)。


- DIFF-021：[305g硬件参考](hardware-reference.md#gemini-305g-chinese-v10-reference)；[中文V1.0物理页25](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0025.md)与[配置起始页18](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0018.md)。
- DIFF-022：[305g硬件参考](hardware-reference.md#gemini-305g-chinese-v10-reference)；[概览8](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0008.md)、[续页9](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0009.md)与[条件页38](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0038.md)。
- DIFF-023：[305g硬件参考](hardware-reference.md#gemini-305g-chinese-v10-reference)；[视差条件页33](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0033.md)与[功耗配置页37](../upstream/manuals/manual-546c7a68a0d7e1f0/page-0037.md)。

- DIFF-024：[硬件参考](hardware-reference.md)；[305英文物理20](../upstream/manuals/manual-a202253914350914/page-0020.md)与[21](../upstream/manuals/manual-a202253914350914/page-0021.md)，均保留完整原表。
- DIFF-025：[Ethernet电源与存储湿度](hardware-reference.md#ethernet-v10-power-and-storage-conditions)；英文[物理45](../upstream/manuals/manual-249eed01c07b40c3/page-0045.md)、[46](../upstream/manuals/manual-249eed01c07b40c3/page-0046.md)，中文[物理42](../upstream/manuals/manual-c62c1888174cbf44/page-0042.md)、[44](../upstream/manuals/manual-c62c1888174cbf44/page-0044.md)。

- DIFF-026：[FG12 目标 ABI 核查](tasks/gmsl.md#gmsl-module-abi)；[公版安装脚本](../upstream/MIPI_Camera_Platform_Driver/package-scripts/7.2/copy_to_target_agx_orin_fg12.sh)、[固定归档和模块清单](../manifests/gmsl-support.json)。

- DIFF-027：[AUX 同步电压](tasks/sync-hub.md#gmsl-aux-sync-voltage)；[外部触发说明，物理页 39](../upstream/manuals/manual-50fb75c4a943d9fd/page-0039.md)与[AUX 针脚表，物理页 40](../upstream/manuals/manual-50fb75c4a943d9fd/page-0040.md)。
- DIFF-028：[分析器时间域](tasks/multi-camera.md#sync-analyzer-time-base)保留固定实现的路径、SHA-256 和适用办法。
- DIFF-029：[同步模式与掉电保留](tasks/multi-camera.md#sync-model-modes-persistence)并列根 README 与型号页。
- DIFF-030：[历史 aarch64 Tracker 和现行工具](tasks/sdk-tools.md#mipi-aarch64-timestamp-tracker)按具体版本分别注明。
- DIFF-031：[Femto Mega 的批次与 SDK 条件](tasks/firmware-release-notes.md#femto-mega-nano-compatibility)引用厂商 PCN 和相应发行行。

发现新的直接证据后，在主主题说明解决依据与适用条件，再更新本目录并追加维护日志。旧版本上的未决问题不能因另一个版本存在不同数值而自动关闭。
