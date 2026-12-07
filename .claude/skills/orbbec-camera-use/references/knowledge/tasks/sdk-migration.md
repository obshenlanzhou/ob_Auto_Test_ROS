# SDK版本迁移与旧接口核对

固定来源：[v1→v2指南](../../upstream/OrbbecSDK_v2/docs/tutorial/orbbecsdkv1_to_openorbbecsdkv2.md)、[早期API变更表](../../upstream/OrbbecSDK_v2/docs/api/api_changes_at_v2.x.x.md)、[OpenNI→UVC指南](../../upstream/OrbbecSDK_v2/docs/tutorial/opennisdk_to_orbbecsdkv2.md)。原文与当前固定头文件可能反映不同阶段；用匹配版本的声明、实际实现和发行支持表确认，不把旧移除清单当作所有v2版本的最终接口清单。

先固定原/目标SDK版本、设备型号/协议/固件、应用使用的API、文件格式和依赖。保留原应用及数据，在独立工程/依赖目录迁移；不要在共享安装中原地混换头文件和库。源码可编译只说明接口形状匹配，实际加载的DLL/SO、extensions和相机行为仍分别取证。

按实际使用的功能选行，不必加载所有任务。表中的任务ID指向现有合同；Python和ROS仍须核对各自wrapper是否暴露目标接口，C++迁移代码不直接作为另外两条路线的实现。

| 迁移点 | 任务 | 目标路径与检查 |
| --- | --- | --- |
| 录制 | T-C08-004 | `RecordDevice`绑定目标device和输出文件，用`resume/pause`控制；旧Pipeline startRecord不能直接照搬。保存副本并用目标版本读回，见[录制回放](record-replay.md)。 |
| 回放 | T-C08-002、T-C08-004 | 从`PlaybackDevice`读取流与播放状态，再接匹配Pipeline/消费者；扩展名相同不证明旧文件schema兼容，控制与退出见[回放指南](sdk-playback-controls.md)。 |
| UVC后端 | T-C02-004 | 当前`setUvcBackendType(OBUvcBackendType)`与旧名称不同；实际OS支持和选择时机看当前Context声明，保存后端及数据对照，见[设备连接](capture.md)。 |
| 扩展目录 | T-C01-004 | `Context::setExtensionsDirectory`在创建Context/Pipeline之前设置，目录和架构必须属于目标发行包，见[环境与部署](environment.md)。 |
| Global时间 | T-C14-005 | 检查支持性及当前方法；global映射不等于曝光触发，见[时间域](diagnostics-and-time.md)。 |
| Heartbeat | T-C12-004 | 使用当前设备方法并检查支持性，保留原值；启用heartbeat改变设备监控行为，见[状态诊断](diagnostics-and-time.md)。 |
| 内外参 | T-C06-001 | 优先从选定StreamProfile读取，记录方向、单位和完整畸变模型，见[标定参数](calibration.md)。 |
| 软件D2C | T-C07-001 | v2的`Align(OB_STREAM_COLOR)`处理返回帧；不能只保留旧的SW align配置就假设已执行处理，见[对齐](data-processing.md)。 |
| HDR | T-C05-005 | 查询Frame Interleave及实际HDR模式；该入口不可用时，单独检查HDR结构路径，不把交替接口不支持当作HDR不可用。采集与合并分别接入客户处理链，见[HDR指南](hdr.md)。 |
| 激光帧交替 | T-C18-002 | 按支持的模式列表选择Laser On-Off，设备交替、SequenceId筛选及恢复分别处理，见[激光交替](laser-interleave.md)。 |
| 固件 | T-C17-002 | 当前updateFirmware/updateFirmwareFromData的参数、回调、设备身份和恢复条件逐项迁移，见[维护](maintenance.md)。 |
| 可选深度预设更新 | T-C17-003 | updateOptionalDepthPresets更新预设文件，不等同于切换已有预设；匹配文件、版本、回调和更新后读回见[维护](maintenance.md)。 |
| 硬件降噪 | T-C07-002 | 通过当前布尔/浮点属性API操作；迁移教程中`Device.SetBoolProperty(PropertyId...)`使用另一语言风格，不能当作已编译通过的C++源码。启用硬件滤波后的软件滤波组合需对照质量/性能，见[处理链](data-processing.md)。 |

早期变更表包含当时移除的raw-data、用户数据和授权接口名称；当前版本须逐项查[API目录](../../manifests/api-catalogue.json)。有声明也不必然有操作效果，固定版本的兼容空实现见[旧接口说明](developer-tools.md)。禁止仅做字符串替换后声称行为等价。

## OpenNI协议设备

该指南针对列明的旧协议型号及其适用固件，不是305/335系列的通用升级步骤。先核实目标型号是否已有正式UVC固件；原文中的“未来支持”不是当前支持证据。教程区分OpenNI固件1.x.xx与UVC固件2.x.xx，但选包仍必须核对正式型号/版本说明，不能只凭主版本号。

协议转换本身是设备固件升级，只有明确请求且具备匹配文件、备份和恢复流程时执行；普通应用迁移不隐含协议升级。Windows的旧SensorDriver处理只限目标设备及该流程，不卸载其他设备驱动。升级后按新协议重新核对身份、固件、SDK、profile和真实数据，原OpenNI应用不可直接继续作为UVC验证入口。接口映射示例仅供逐项迁移参考，不能外推到未列型号。
