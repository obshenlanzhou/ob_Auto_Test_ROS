# 公开功能逐项导航

本页把官方旧功能表的19行行为/交付项目对应到当前任务指南；预编译包属于软件交付，不是独立相机功能。这里只完成这一输入表的逐行复核，完整产品/API/手册能力盘点仍未完成。

原表的Python列仍写Coming soon，Ethernet行全为No，与当前固定Python和335Le资料冲突。这些历史支持值不作为当前结论，也不从Gemini 300系列标签推导305/335Le等具体型号支持。使用时按任务的型号、接口、固件、平台条件与实际支持性查询执行。

## 按行为找执行路径

| 原表行 | 行为或交付项目 | 任务 | 指南 | 需要保留的条件 |
|---|---|---|---|---|
| 2 | 预编译发行物与环境 | T-C01-001, T-C01-002, T-C01-003, T-C01-004 | [environment](tasks/environment.md) | 交付形式须核对目标发行物，包存在不等于可运行 |
| 3 | 深度流 | T-C03-001, T-C04-001 | [capture](tasks/capture.md) | 按实际格式、depth scale和无效值解释负载 |
| 4 | IR及双IR流 | T-C04-002, T-C03-002 | [image-formats](tasks/image-formats.md)、[capture](tasks/capture.md) | 区分IR亮度、有效位数与左右流身份 |
| 5 | JSON配置导入/导出 | T-C05-007 | [advanced-configuration](tasks/advanced-configuration.md) | 区分缓存内容、配置优先级与设备实际生效 |
| 6 | 预设及工作模式 | T-C05-004, T-C05-008 | [parameters](tasks/parameters.md)、[advanced-configuration](tasks/advanced-configuration.md) | 深度模式和彩色预设分别查询与读回 |
| 7 | 逐帧metadata | T-C18-005 | [frame-metadata](tasks/frame-metadata.md) | 支持状态与原值分开，曝光/时间单位不跨sensor套用 |
| 8 | 深度后处理 | T-C07-002, T-C07-006 | [data-processing](tasks/data-processing.md) | 推荐链与filter schema按设备查询；授权/模型依赖不默认具备 |
| 9 | 点云计算 | T-C07-003, T-C07-004 | [data-processing](tasks/data-processing.md)、[ros2-consumer](tasks/ros2-consumer.md) | 核对单位、坐标系、布局与颜色来源 |
| 10 | Pipeline/设备内D2C | T-C07-005 | [data-processing](tasks/data-processing.md) | 先查询兼容profile；软件回退不算硬件D2C |
| 11 | 后处理Align滤波器 | T-C07-001, T-C06-002 | [data-processing](tasks/data-processing.md)、[calibration](tasks/calibration.md) | 与Pipeline配置分开，目标流决定D2C或C2D方向 |
| 12 | 彩色流 | T-C04-002, T-C03-002 | [capture](tasks/capture.md)、[image-formats](tasks/image-formats.md) | 记录实际编码与通道顺序 |
| 13 | 原表MPEG Decoding行为 | T-C04-002 | [image-formats](tasks/image-formats.md)、[network-camera](tasks/network-camera.md) | 原词没有指明codec；按实际MJPG/H.264等格式选解码器 |
| 14 | ACCEL/GYRO采样 | T-C04-003 | [imu](tasks/imu.md) | 采样率、量程、单位、校正和时间配对分别核对 |
| 15 | 设备帧时间 | T-C14-005 | [diagnostics-and-time](tasks/diagnostics-and-time.md)、[frame-metadata](tasks/frame-metadata.md) | 区分硬件时间、回退时间与曝光参考点 |
| 16 | Global时间 | T-C14-005 | [diagnostics-and-time](tasks/diagnostics-and-time.md) | 先检查支持性及有效值，不直接混减不同主机时钟 |
| 17 | 固件更新 | T-C17-001, T-C17-002 | [maintenance](tasks/maintenance.md) | 正常更新按型号条件执行；正式固件载荷是执行输入，Bootloader或失联任务另需对应恢复条件 |
| 18 | 多机运行 | T-C02-002, T-C14-001, T-C18-003 | [multi-camera](tasks/multi-camera.md)、[stream-evidence](tasks/stream-evidence.md) | 逐机绑定身份、记录真实吞吐；目标指标按组合定义 |
| 19 | 多机同步 | T-C14-002, T-C14-003, T-C14-004, T-C18-007 | [multi-camera](tasks/multi-camera.md)、[stream-evidence](tasks/stream-evidence.md) | 时间戳配对不证明曝光同步；固件条件与物理证据另核对 |
| 20 | Ethernet取流与控制 | T-C02-003, T-C18-004, T-C18-007 | [network-camera](tasks/network-camera.md)、[multi-camera](tasks/multi-camera.md) | 旧表No不用于335Le；按当前型号/固件资料及真实身份查询 |

## 原始证据与范围

原标签、单元格地址和固定指南哈希见[机器记录](../manifests/feature-inventory.json)。[原始工作簿](https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/25125938/Features-matrix.xlsx)和[全部单元格JSON](../upstream/official-guides/sdk-feature-matrix/cells.json)保留四个工作表；其它三个表的旧产品声明不作为当前候选型号的支持矩阵。

工作簿元数据修改时间为2024-04-25；它不是确认的发布版本，公开网页的较新更新时间也不表示附件已更新。官方来源关系见[链接记录](../upstream/official-guides/sdk-feature-matrix/source-page.json)。旧支持单元格不进入默认全文索引；当前使用路径通过本页和任务指南检索。

所有条目仍未实机验证。固件恢复资料、目标性能/同步指标等缺项保留在任务合同；不能把逐行找到文档解释为完整能力实现或验收通过。
