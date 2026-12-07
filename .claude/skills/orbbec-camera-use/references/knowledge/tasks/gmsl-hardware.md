# Gemini 335Lg：GMSL 硬件条件与参考连接

用于确认相机、解串板和载板的连接条件，再进入 [驱动匹配与部署](gmsl.md)。本文依据固定提交 `931a2d2414a0ac1afc959c6b125b2208c153d235` 中的 [英文指南](<https://raw.githubusercontent.com/orbbec/MIPI_Camera_Platform_Driver/931a2d2414a0ac1afc959c6b125b2208c153d235/doc/GMSL%20Camera%20Board%20Hardware%20Design%20Guide.pdf>) 与 [中文指南](<https://raw.githubusercontent.com/orbbec/MIPI_Camera_Platform_Driver/931a2d2414a0ac1afc959c6b125b2208c153d235/doc/%E8%A7%A3%E4%B8%B2%E6%9D%BF%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%8C%87%E5%8D%97.pdf>)，两份各4个物理页；未标注独立修订号。正文明确的模组为 Gemini 335Lg，不据此推导其他 GMSL 型号的引脚和供电要求。

两份指南的原页图已查看，以下表格补充文字提取遗漏的连接关系。它们是参考设计，实际使用仍需目标载板、解串板的原理图/修订号、BSP设备树和相机固件。连接器的物理 Pin 编号不是 Linux GPIO line offset；相机串行器与主机解串器的 MFP 编号也不是同一组引脚。这里不提供猜测的寄存器写入或通用 GPIO 切换命令。

## 模组接口与串行器 MFP（中英文物理页1）

Gemini 335Lg 使用 MAX9295D、同轴 GMSL2，参考链路速率6Gbps，控制接口为 I2C。指南将 I2C 地址写为 `0x80`，未说明7位或含读写位的8位表示法；应用前要核对目标驱动和芯片资料，不能直接把它传给只接收7位地址的接口，也不能未经核对就右移。

下表 I/O 均从 **MAX9295D 串行器** 看；例如 `SYNC_IN` 的 O 表示串行器输出到模组 ASIC，名称中的 IN 是 ASIC 的输入。

| MFP | I/O | 信号 | 条件/方向 |
| --- | --- | --- | --- |
| 0 | O | SPI_CLK | 串行器为主，ASIC为从 |
| 1 | O | SPI_MOSI | 串行器到ASIC |
| 2 | I | SPI_MISO | ASIC到串行器 |
| 3 | O | WAKE | 高电平有效 |
| 4、5 | I | CFG0、CFG1 | 中文版注明纯硬件工作模式配置，无需软件操作 |
| 6 | O | SYNC_IN | 串行器到ASIC，高脉冲有效，脉宽≥1ms |
| 7 | O | PPS | 高脉冲有效，脉宽≥1ms |
| 8 | O | RESTART | 模组电源控制：低电平打开、高电平关闭；上电默认打开 |
| 9 | I | SYNC_OUT | ASIC到串行器，高脉冲有效，脉宽≥1ms |
| 10 | O | SPI_CS | 串行器为主，ASIC为从 |
| 11 | I | Timer_OUT | ASIC到串行器；中文版注明信号类型取决于项目需求 |
| 12 | O | Timer_IN | 串行器到ASIC；不能从信号名称自行推导电平/时序 |
| 13、14 | / | / | 未指定用途，不当作可自由使用的GPIO |
| 15 | O/I | I2C_SDA | 串行器为主 |
| 16 | O | I2C_SCL | 串行器为主 |

## MAX9296A 八通道参考板（中英文物理页2）

图中主控连接器为 Jetson AGX Orin Camera Connector（120 Pin）。四颗 MAX9296A 各有 SIOA/SIOB；以下按原图从上到下编号0–3，只用于描述图中的连接关系，不指定设备枚举顺序。

| 参考解串器 | 主控连接器信号 | 解串器控制端 | CSI连接 | I2C分支 |
| --- | --- | --- | --- | --- |
| 0 | UART4_CTS，Pin93，CAM0_PWDN | PWDNB | Port A ↔ MIPI CSI [0:1] | I2C_0 |
| 1 | UART4_TX，Pin95，CAM1_PWDN | PWDNB | Port A ↔ MIPI CSI [2:3] | I2C_1 |
| 2 | GPIO15，Pin90，CAM2_PWDN | PWDNB | Port A ↔ MIPI CSI [4:5] | I2C_2 |
| 3 | GPIO16，Pin92，CAM3_PWDN | PWDNB | Port A ↔ MIPI CSI [6:7] | I2C_3 |

主控 I2C3（Pin75/Pin77）经过 I2C Switch 分到 I2C_0–3。SPI2_CLK（Pin117）连到四颗**解串器 MFP6**的公共网络，图中 External SYNC 的 CAM_SYNC 也接此网络；原图没有给出两个信号源同时驱动的仲裁与电气条件，不能据连接线推导允许并行驱动。GPIO12（Pin119）的 POC_EN 统一控制图示8路PoC。

## MAX96712 八通道参考板（中英文物理页3）

两颗解串器 A/B 各有 SIOA–SIOD，共8路；同样使用上述120 Pin参考连接器。

| 参考解串器 | 控制网络 | CSI连接 | I2C连接 |
| --- | --- | --- | --- |
| MAX96712_A | UART4_CTS Pin93 → CAM_PWDN_A，同时分到 PWDNB 和 A组4路 POC_EN | Port A ↔ [0:1]，Port B ↔ [2:3] | I2C5 Pin105/Pin107 → I2C_A |
| MAX96712_B | GPIO15 Pin90 → CAM_PWDN_B，同时分到 PWDNB 和 B组4路 POC_EN | Port A ↔ [4:5]，Port B ↔ [6:7] | I2C3 Pin75/Pin77 → I2C_B |

GPIO10（Pin85）的 TSC 网络连到两颗**解串器 MFP2**。这与 MAX9296A 图中的 Pin117/MFP6 不同，也不等于直接切换相机串行器的同号 MFP。同步最终是否到达相机及曝光是否同步仍需驱动映射、信号和真实数据证据。

两种参考设计的说明均给出4 lane、1.5Gbps/lane、D0–D3顺序不调换、差分极性不翻转；2 lane可能带宽不足。这是所示参考驱动配置，不证明任意载板、相机流组合都能达到相应吞吐。

## PoC 供电与启动条件

以下数值是不同设计量，不能合并为一项“相机工作电流”。

| 设计量 | 指南条件 | 物理页 |
| --- | --- | --- |
| 模组PoC输入供电 | 12±1V，电源供给能力≥750mA | 中/英1 |
| 集中上电的缓启动 | GMSL端口大于2个时，建议缓启动时间≥5ms | 中/英3 |
| 每路限流 | 建议限流IC，参考值1A；须按PoC电感选型调整，不是无条件设置值 | 中3；英3–4 |
| 独立PoC控制 | 各端口分时上电，间隔>20ms | 中3；英4 |
| PoC各电感带载能力 | 12±1V条件下，每个均≥800mA；多电感组合不能只检查其中一个 | 中/英4 |

设计指南页4另外引用 ADI 的 `gmsl2-hardware-design-guide`（电感推荐页49–50）与 `gmsl2-channel-specification-user-guide`。这两份外部规范尚未包含在当前手册归档中，不能把本指南的引用当作已完成完整通道设计审查。FAKRA线材要求还要查对应相机 Datasheet 的 Cable Design Guide；已归档 [335Lg/338Lg V1.2手册](../../upstream/manuals/manual-50fb75c4a943d9fd/index.md)，仍应核对实际型号/硬件版本。

公开入口现已核对：[ADI通道规范](https://www.analog.com/media/en/technical-documentation/user-guides/gmsl2-channel-specification-user-guide.pdf)为Rev1、10/23、22页；[Public GMSL2 Hardware Design and Validation Guide](https://www.analog.com/media/en/technical-documentation/user-guides/public-gmsl2-hardware-design-and-validation-guide.pdf)为UG-2212、Rev3、8/25、71页。后者标题及页49–50内容与上述引用不对应，不能当作原硬件指南同版。它们尚未随本包分发；目标离线环境若需完整硬件设计规范，仍须准备经版本与使用条件核对的原文。本文的普通软件使用路径不依赖这两个在线链接。

## 使用结果与验收边界

输出一份具体连接记录：相机型号/固件、载板/解串板及修订、串行器/解串器、端口拓扑、实际PoC控制方式、CSI lane/速率、I2C地址表示法、同步源及对应网络。每项保留图纸页码或实际配置依据，未确认项明确列出，再由 [GMSL匹配工具](../../runtime/gmsl.py)检查软件支持组合。

文档核对只能确认参考条件。目标机还要分别验证供电/时序、正确加载的驱动与设备树、每台相机真实帧负载、要求的吞吐和同步指标；本页未提供这些实机结果。不要从参考板名称、节点存在或配置值相同推断验收通过。
