# HDR交替曝光、合并与客户数据链路

先明确客户需要交替曝光原始帧、合并深度，还是两者对照。HDR采集与HDRMerge处理是两层；修改曝光、设置一个属性或显示更亮的伪彩图，都不能证明合并结果满足任务。激光开/关交替走[另一模式](laser-interleave.md)，不能因都有SequenceId就套用相同配置。

## 选择实际支持的路径

**Depth HDR capture and merge in C++ or Python.** The SDK examples try Frame Interleave first. Check the available modes for `Depth from HDR` before loading and enabling it. On the alternative path the device must allow reading and writing `OB_STRUCT_DEPTH_HDR_CONFIG`. The host can process the resulting frames with the HDR merge filter independently of the device-side merge switch.

固定[C++示例](../../upstream/OrbbecSDK_v2/examples/3.advanced.hdr/hdr.cpp)和[Python示例](../../upstream/pyorbbecsdk/examples/advanced/10_hdr.py)优先选择Frame Interleave，再选择`OB_STRUCT_DEPTH_HDR_CONFIG`，没有把`OB_PROP_HDR_MERGE_BOOL`作为前置条件。不能仅因这个布尔属性不支持，就判定公开的软件HDR路径不可用。

| 路径 | 配置与检查 | 不能据此推断 |
| --- | --- | --- |
| Frame Interleave HDR | 查询支持性与实际模式列表，确认`Depth from HDR`存在；加载后设置`OB_PROP_FRAME_INTERLEAVE_ENABLE_BOOL`，按目标版本处理AE和逐index参数。 | 支持其他交替模式不代表支持HDR；交替成功不代表已合并。 |
| HDR结构 | 查询`OB_STRUCT_DEPTH_HDR_CONFIG`读写权限，按当前OBHdrConfig设置两组曝光/增益及相关字段。 | 写入成功不证明有效交替帧和合并输出。 |
| 主机HDRMerge | C++为`ob::HdrMerge`或`FilterFactory::createFilter("HDRMerge")`，Python实际类名为`HDRMergeFilter`；将输入送入process并使用其结果。 | 创建对象或enabled为true不证明客户消费者用了合并结果。 |
| 设备合并属性 | [Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)另有`OB_PROP_HDR_MERGE_BOOL`；仅按该型号/固件的明确用法设置并读回。 | 设备属性、软件滤波器与ROS enable_hdr_merge不是等价入口，不能无依据叠加两次合并。 |

SDK示例在起流前配置模式；客户工程按设备/固件允许的状态操作，并使用已有明确身份的Device，不照搬默认Pipeline选第一台。模式、流配置和软件处理链的原状态分别保存，遵循[参数指南](parameters.md)的查询、最终状态与恢复要求。

## 两组参数与读回

[OBHdrConfig](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)含enable、sequence_name、exposure_1/gain_1、exposure_2/gain_2；启用后两组交替，注释明确会关闭AE。结构名称及整数类型不提供所有型号的范围，曝光单位/范围仍按目标属性核对。7500/100等是示例值，不统一写入客户设备。

330 USB/GMSL部分中文规格书的第二组名称仍写HDR-曝光1，但描述列明确写“对应HDR第二帧”，原页差异见[控制表说明](manual-controls.md)。不能照重复名称把两组参数都写入exposure_1；结合描述列、匹配SDK字段和逐帧序列身份确认实际配置。不要把名称重复扩大为描述列也重复。

Interleave通过`OB_PROP_FRAME_INTERLEAVE_CONFIG_INDEX_INT`选择参数组，再写该组属性。保存当前index及两组原值，读回也选对应组，最后保留约定index。加载模式会加载默认配置，所以先加载实际模式再应用目标值，避免覆盖已写参数。HDR示例中两组保持激光开启的注释仅适用于HDR，不套给Laser On-Off。

固定[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)有`set_hdr_config(config)`，**没有get_hdr_config()**，不能编造对称getter。C/C++可在READ支持下按当前结构大小用getStructuredData读回，并核对返回长度。Python工程需完整读回时，使用版本明确、确实可用的读取适配；没有原配置不能承诺恢复。ROS参数缓存、默认值和新建空结构不等于设备原值。

Python示例在Interleave分支尝试关闭AE，捕获异常后继续；客户任务不能吞掉错误再宣称手动曝光生效。其退出只禁用交替/HDR，未完整恢复AE和两组参数。临时对照应恢复保存值；客户要求持续HDR时保留目标配置及后续启动设置。

## 合并输入与实际输出

For host-side merging, keep both exposure groups. The [C++ example](../../upstream/OrbbecSDK_v2/examples/3.advanced.hdr/hdr.cpp) passes the FrameSet to the HDR merge filter and selects depth from the returned FrameSet when processing produces a result. Compare the raw input groups with this output, preserving the active profile, depth scale and available sequence metadata.

官方示例启用Depth、左IR、右IR并要求完整FrameSet；按目标滤波器和任务取得所需输入，逐帧核对成员，不将该示例推广为所有型号唯一组合。请求IR却缺IR时仍未完成该请求。

保存未合并输入、实际profile、depth scale、帧号/时间域及可取得的`OB_FRAME_METADATA_TYPE_HDR_SEQUENCE_INDEX`。metadata先查支持，缺失不填0；按实际序列关联两组，不能把所有奇偶帧当曝光组。合并前不要误用SequenceIdFilter删掉一组，也不要用缺少对应历史的一张帧判定功能失败。

[HdrMerge](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Filter.hpp)合并不同子预设序列的深度帧。持续送入客户处理链，检查返回非空、类型及目标DepthFrame，再交给真实消费者。输入、输出计数和时间分别记录，不预设输出帧率必等于输入或必减半；按任务窗口测量。换设备/profile或回放跳转后按[滤波生命周期](data-processing.md)处理旧历史与缓存。

现有合同保留关闭/开启两种状态各50帧的对照窗口，不当通用稳定性时长。用原始数值深度及匹配scale比较有效率、无效区域、偏差、边缘与延迟，保留场景/运动条件。Python演示的截断、归一化、伪彩、CLAHE和显示缩放不能代替深度质量证据。指标在比较前确定，只有统计记录还不算改善通过。

## ROS参数与请求分支

[交替曝光教程](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/interleave_ae_mode.md)注明Gemini330系列最低固件1.4.00；仍须核对目标型号/接口、SDK和具体功能。采用实际型号launch、[YAML优先级](ros-launch-configuration.md)及[SDK JSON规则](advanced-configuration.md)。以下按固定[节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)解释：

| 参数组 | 实际行为与检查 |
| --- | --- |
| interleave_ae_mode=hdr与interleave_frame_enable=true | 加载Depth from HDR并初始化交替参数，随后写交替开关；不自动证明HDRMerge已执行。 |
| hdr_index0_*、hdr_index1_* | 先index1后index0，只写非-1项；depth_exposure同时写Depth/IR曝光。手动曝光/增益与AE上限不同，-1表示此分支不写，不是设备值。 |
| enable_hdr_merge及hdr_merge_exposure_1/gain_1/exposure_2/gain_2 | 在实际推荐链中找到HDRMerge；初始化仅在四值都非-1时写HDR结构并读回，只填两个exposure不能按四值已生效解释。 |

hdr_index*写选中组属性，hdr_merge_*写完整HDR结构，不无条件混填两套参数。核对最终设备值、日志、depth_filters/status与真实输出；参数dump只证明节点值。默认launch值也可能覆盖SDK JSON。

运行时服务禁止同时给filter_config和filter_param；有命名配置或没有位置参数走通用配置路径。旧HDRMerge位置参数分支先切换滤波开关，再要求至少四值，顺序为曝光1、增益1、曝光2、增益2，并把设备HDR结构enable设为true。因此少参数失败也可能已改变滤波开关；带四值请求禁用软件滤波，也不等于禁用设备交替曝光。按实际分支与最终读回判断，不能把服务当原子操作或只看success。

收尾分别确认模式/两组配置、AE、处理链及流状态，只管理本任务对象。恢复失败、缺组、合并为空或实际数据未达到请求均保持未完成，不能用另一路线的成功掩盖。
