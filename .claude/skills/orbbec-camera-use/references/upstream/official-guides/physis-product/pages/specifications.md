# Physis 257g / 157g 公开规格摘录

来源：[官方产品页](https://www.orbbec.com.cn/index/Product/info.html?cate=38&id=84)，2026-11-11 抓取。保留[原始 HTML](https://www.orbbec.com.cn/index/Product/info.html?cate=38&id=84)和下列原图；发布提交与文档修订号未知，不从图片 URL 的日期目录推断版次。本页是原图的人工核对转写，只覆盖规格、接口和 AI 深度引擎条件，不是完整操作手册。

主表：[双型号规格原图](<https://www.orbbec.com.cn/uploads/20260818/08eaed22680fa658348c226450fc321e.jpg>)。交叉核对：[257g 单型号原图](https://www.orbbec.com.cn/uploads/20260818/dc576f9640c4844987ff286d60682421.jpg)、[157g 单型号原图](https://www.orbbec.com.cn/uploads/20260818/c2b6c78cf0cc56f37bffa0c221913cd6.jpg)。两份单型号图所列数值与主表一致。

| 字段 | Physis 257g | Physis 157g |
|---|---|---|
| RGB 图像 FOV | H120° × V90° ± 3° | H120° × V90° ± 3° |
| 曝光方式 | Global Shutter | Global Shutter |
| 最大 RGB 分辨率 @ 帧率 | 1920 × 1200 @ 60 fps | 1920 × 1200 @ 60 fps |
| 基线 | 63 mm | 此表未列出 |
| 工作环境 | Indoor & Outdoor | Indoor & Outdoor |
| 深度 FOV | H120° × V90° ± 3° | 此表未列出 |
| 深度工作范围 | 0.1–10 m+ | 此表未列出 |
| 深度精度 | 1.6% @ 2 m，3% @ 4 m | 此表未列出 |
| 数据接口 | GMSL2 | GMSL2 |
| 平台支持 | NVIDIA Jetson Orin Nano/NX/AGX，Jetson Thor | NVIDIA Jetson Orin Nano/NX/AGX，Jetson Thor |
| IMU | 6-axis IMU，acc & gyro | 此表未列出 |
| 工作温度 | −30～65 °C | −30～65 °C |
| 尺寸 | 103 × 33 × 41.15 mm | 33 × 33 × 41.56 mm |
| IP 等级 | IP67 | IP67 |
| 功耗 | Average < 2 W | Average < 1.2 W |
| 供电要求 | DC 12 V | DC 12 V |
| 重量 | < 230 g | < 65 g |

这是 257g 的 17 个、157g 的 12 个已列规格字段；“此表未列出”不是确认没有该功能。保留原图对 FOV 公差和深度范围的写法，不拆出未经说明的水平/垂直独立公差或精确最大距离。最大 RGB 帧率、平均功耗、规格精度与应用验收指标是不同条件。

[连接原图](<https://www.orbbec.com.cn/uploads/20260818/cf491a379f87cc306a9ce6f81afef704.jpg>)明确两款产品均采用 GMSL2 与 FAKRA-Z；它没有提供可直接用于载板布线的针序、电气时序或供电连接步骤。

[AI 深度引擎原图](<https://www.orbbec.com.cn/uploads/20260818/32d780ca02e5b321f5ef58b686a1f18b.jpg>)说明 257g 的 AI 深度引擎依赖外部算力，并集成于 Orbbec SDK v2。图中效果不是本包实测；页面没有给出可执行的 SDK/固件/BSP/算法包版本组合、部署命令或计算资源要求。
