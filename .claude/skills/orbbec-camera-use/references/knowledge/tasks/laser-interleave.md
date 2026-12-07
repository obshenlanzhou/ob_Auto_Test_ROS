# 激光投射器交替、帧序号筛选与左右 IR / Laser projector interleave and frame sequence filtering

适用任务`T-C18-002`。依据固定的[C++示例](../../upstream/OrbbecSDK_v2/examples/3.advanced.laser_interleave/laser_interleave.cpp)、[示例说明](../../upstream/OrbbecSDK_v2/examples/3.advanced.laser_interleave/README.md)和[Python示例](../../upstream/pyorbbecsdk/examples/advanced/17_laser_interleave.py)。示例说明的型号范围为Gemini330系列；实际设备是否支持、可用模式与属性权限仍须查询，不能据同系列名称推断所有接口/固件组合均可用。

## 深度采集交替与逐帧识别 / Alternating depth capture and per-frame identification

设备支持帧交替时，可让激光投射器按配置随帧切换。保留各序列的原始帧、时间戳和可用的序列或激光元数据，核对帧身份后再筛选下游输出。

交替模式改变设备产生帧的配置，SequenceIdFilter只筛选已经取得的帧。这是两个独立开关；筛选全部帧并不关闭设备交替。多机同时打开交替，也不自动建立跨机曝光同步或证明干扰已经消除。

The `Laser On-Off` interleave mode configures how the camera exposes successive frames. `SequenceIdFilter` selects from frames already received by the application. Returning the filter to all sequences leaves the device interleave setting in effect. Check the actual mode list, enable state and frame sequence when restoring regular capture.

普通激光功率调节与实际等级读回按[激光等级说明](parameters.md#laser-level-readback)处理；控制项99、实际等级119与本页交替模式分别记录。

## 选择与读回

| 动作 | C++ Device/列表接口 | 固定Python绑定 |
| --- | --- | --- |
| 查询支持性 | `isFrameInterleaveSupported()` | `isFrameInterleaveSupported()` |
| 枚举模式 | `getAvailableFrameInterleaveList()`，列表`getCount()`/`getName(index)` | `get_available_frame_interleave_list()`，列表`get_count()`/`get_name(index)` |
| 读取当前模式 | `getCurrentFrameInterleaveName()` | `get_current_frame_interleave_name()` |
| 加载枚举中的模式 | `loadFrameInterleave(name)` | `loadFrameInterleave(name)` |
| 读写交替开关 | `getBoolProperty`/`setBoolProperty` | `get_bool_property`/`set_bool_property` |

开关使用`OB_PROP_FRAME_INTERLEAVE_ENABLE_BOOL`。大小写不是统一转换规则：Python的支持查询与加载接口在此版本仍为驼峰命名，列表/当前名称则为下划线命名，见[实际绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)及[C++声明](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)。

操作前保存设备身份、原模式名称、交替开关、请求profile及准备修改的属性。先查询模式列表；只有包含目标名称时才加载，例如官方例中的`Laser On-Off`。加载会带入该模式默认参数，应在加载后核对实际设置，不把加载前读数当作仍然有效。头文件允许当前名称为空，表示尚未加载模式；空字符串不是已证明的“卸载模式”命令。

如需自定义子配置，`OB_PROP_FRAME_INTERLEAVE_CONFIG_INDEX_INT`选择正在编辑的配置索引，再按支持性/范围读写该索引的激光、曝光、增益等属性；它不是输出帧序号或滤波器选择值。分别保存各索引的原值及原选择索引，不能只备份一个索引。模式名称、开关和实际改动的属性分开读回。

## 取帧与筛选

按任务选择实际可用的深度、左IR、右IR或单IR profile。示例使用要求已启用类型齐全的聚合模式；不要为了照抄三流组合请求不存在的右IR。每流保留独立的SequenceIdFilter实例和流身份。

- C++示例通过`FilterFactory::createFilter("SequenceIdFilter")`创建过滤器，用`setConfigValue("sequenceid", id)`选择，`process(frame)`取得输出。
- Python使用`SequenceIdFilter()`、`select_sequence_id(id)`和`process(frame)`；可用值与当前选择通过`get_sequence_id_list()`、`get_select_sequence_id()`核对，见[绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/filter.cpp)。示例提供`-1`（全部）、`0`、`1`；其他模式的值不要套用该示例。
- 官方示例选择深度序列0、IR序列1以获取相应子帧。自定义激光/曝光配置后应重新核对索引与实际状态，不能把0/1永久解释为某一物理激光状态。
- `process`可以返回空：所选序列没有输出时不计作新帧，也不填充旧帧。Python示例的深度预览可能回用缓存，IR预览在过滤后直接访问对象；移植时补上过滤结果判空，缓存画面不得计入采集帧率或输出数据。

左右IR通过类型绑定：C++取`frameSet->getFrame(OB_FRAME_IR_LEFT)`和`OB_FRAME_IR_RIGHT`；Python取`get_left_ir_frame()`和`get_right_ir_frame()`，见[FrameSet绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp)。使用通用`get_ir_frame()`时仍须核对返回类型及已启用传感器，不把它猜作缺失右IR的替代。没有该类型帧时保留缺帧状态；曝光、格式和有效位数见[IR数据说明](image-formats.md)。

## ROS 2与结束处理

ROS路线在[固定节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)中以`interleave_ae_mode=laser`和`interleave_frame_enable`控制激光模式；深度`enable_sequence_id_filter`/`sequence_id_filter_id`、左右IR的`enable_left_ir_sequence_id_filter`/`enable_right_ir_sequence_id_filter`及对应ID分别控制筛选。传入参数不等于设备生效，核对启动/最终读回、实际话题及各流样本。JSON入口中的`frame_interleave`是完整结构，优先级和字段保留规则见[配置指南](advanced-configuration.md)。

C++示例在停止Pipeline后关闭交替；Python示例末尾只有`pipeline.stop()`，不能据此断言设备交替开关已经恢复。客户工程应在正常和异常退出路径记录清理结果，停止自己的流/处理线程，再按任务恢复原开关、原模式和已修改属性并读回。原本已启用时，简单写false不等于恢复。若任务要求完整恢复而原模式为空、属性不可读或缺少相应恢复接口证据，写入前明确这项缺口，不承诺可无损恢复。

## 验收

记录切换前后模式、开关、每个配置索引及读回；逐流保存输入帧数、筛选后非空新帧数、原始负载、时间戳和可用的序列/激光metadata。metadata先查支持性，见[元数据指南](frame-metadata.md)。按当前模式配置核对序列与帧身份；分别统计全部/选定序列的实际速率，不能预设恰好减半。激光效果使用受控场景和相同profile比较，帧率/索引正确不等于测距质量或多机抗干扰已经验收。结束后核对原状态恢复；跨机物理同步另按[多机指南](multi-camera.md)取证。
