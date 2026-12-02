# 参数读写、读回、预设与深度模式

**入口**：官方示例 [pyorbbecsdk advanced/06_control.py](../../upstream/pyorbbecsdk/examples/advanced/06_control.py)、[11_preset.py](../../upstream/pyorbbecsdk/examples/advanced/11_preset.py)、[12_depth_work_mode.py](../../upstream/pyorbbecsdk/examples/advanced/12_depth_work_mode.py)、[beginner/01_hello_camera.py](../../upstream/pyorbbecsdk/examples/beginner/01_hello_camera.py)；API 存根 [stubs/pyorbbecsdk.pyi](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)。ROS 2 参数先看实际版本 [launch 源码](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_330_series.launch.py) 与 [README](../../upstream/OrbbecSDK_ROS2/README.MD)。

**输入**：目标设备身份、当前SDK/wrapper/固件、客户要查询或配置的功能、期望值及单位、任务完成后应保留目标状态还是恢复原状态。客户已经要求配置时，在既有授权范围内执行；只查询信息时不写设备，也不额外切换预设来尝试。

从规格书的Camera Functions/相机控制表查找曝光、白平衡、去噪、背光、ROI等用法时，先看[手册控制表对应关系](manual-controls.md)。其中保留型号/版本的原页、逐类任务入口，以及彩色去噪依赖AE、默认值冲突和不完整范围；不把手册行名直接当可写属性。

<a id="exposure-range"></a>

## 从相机查询曝光范围 / Query exposure limits

For color exposure, first check read support for `OB_PROP_COLOR_EXPOSURE_INT`, then use `getIntPropertyRange` in C++ or `get_int_property_range` in Python. Record the device, firmware, mode, minimum, maximum, step and default; check write permission and auto-exposure state separately before changing a value.

先确定要调的是彩色曝光还是深度曝光。以彩色为例，确认设备支持读取整数属性 `OB_PROP_COLOR_EXPOSURE_INT` 后，用 C++ 的 `getIntPropertyRange` 或 Python 的 `get_int_property_range` 读取该设备的最小值、最大值、步长和默认值。记录型号、固件及当前模式。设置曝光时另查写权限和自动曝光状态，按对应属性说明解释单位。

<a id="read-device-firmware-version"></a>

## Python 读取相机型号、序列号及固件版本 / Read the connected camera's firmware version in Python

用[当前枚举的设备身份](capture.md#discover-connected-devices)选定并打开目标后，从它的 `DeviceInfo` 读取版本。若任务要求核查全部已接入设备，逐台记录读数和对应身份。

Read the installed firmware version from the selected camera and retain its model and serial with the result.

查适用条件时，用实测型号和版本核对[发布记录的型号与 SDK 条件 / model and SDK conditions in the release notes](firmware-release-notes.md#firmware-applicability)。 To check whether it suits the application, compare that reading with the [firmware recommendation for the chosen interface](../product-compatibility.md#firmware-by-interface).

```python
info = device.get_device_info()
print(info.get_name(), info.get_serial_number(), info.get_firmware_version())
```

<a id="先查询实际设备的属性"></a>

## 查询设备属性和权限 / Query supported properties and permissions

离线属性目录回答“这个版本定义了什么”，设备查询回答“当前对象暴露了什么”。两者都不能单独替代功能效果。固定Python绑定中，设备名称来自`DeviceInfo`，属性数量方法拼写为`get_support_property_count`，没有额外的`ed`；逐项方法则是`get_supported_property`。

以下示例以已选定的 `device` 及已导入的 `pyorbbecsdk as ob` 查询属性。

```python
for index in range(device.get_support_property_count()):
    item = device.get_supported_property(index)
    can_read = device.is_property_supported(item.id, ob.OBPermissionType.PERMISSION_READ)
    can_write = device.is_property_supported(item.id, ob.OBPermissionType.PERMISSION_WRITE)
    print(item.id, item.name, item.type, item.permission, can_read, can_write)
```

依据固定[Device/DeviceInfo绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)和[属性类型绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp)。`OBPropertyItem`包含id、name、type、permission；修改这个返回对象的字段不等于改变硬件，更不能通过修改permission获得设备写权限。

各语言入口按所属对象查询，不混用拼写：

| 操作 | Python Device | C++ Device | C接口 |
| --- | --- | --- | --- |
| 属性数量 | `get_support_property_count()` | `getSupportedPropertyCount()` | `ob_device_get_supported_property_count` |
| 按索引读取描述 | `get_supported_property(index)` | `getSupportedProperty(index)` | `ob_device_get_supported_property_item` |
| 检查所需权限 | `is_property_supported(id, permission)` | `isPropertySupported(id, permission)` | `ob_device_is_property_supported` |

C/C++依据[Device.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h)与[Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)。读取与写入分别检查权限，不能用READ通过或“非DENY”证明可写；只写项没有原值读回时，不编造current或默认值作为原状态。

官方`06_control.py`只筛选bool/int/float及非DENY项目，布尔范围显示还是固定字符串；因此它的菜单不是完整能力目录，也不能当作所有操作已检查权限的通用配置器。结构化属性、预设、流profile及专用方法另查相应API/指南。一次查询不支持只说明本次设备/版本/状态下该入口不可用，不据此断言所有型号或其它正式入口都缺少此功能。

<a id="按实际类型和范围使用"></a>

## Python 查询曝光、增益及其他属性的范围 / Query supported property ranges and read back actual values

Use the getter that matches the enumerated property type. The pinned Python integer and float range objects expose `current`, `min`, `max`, `step` and `default_value`. For the boolean range, the current-value field is `cur`. The field names come from [the binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp).

| `item.type` | Python读/写/范围 | 范围对象字段 |
| --- | --- | --- |
| `OB_BOOL_PROPERTY` | `get_bool_property` / `set_bool_property` / `get_bool_property_range` | `cur`、`min`、`max`、`step`、`default_value` |
| `OB_INT_PROPERTY` | `get_int_property` / `set_int_property` / `get_int_property_range` | `current`、`min`、`max`、`step`、`default_value` |
| `OB_FLOAT_PROPERTY` | `get_float_property` / `set_float_property` / `get_float_property_range` | 同上 |
| `OB_STRUCT_PROPERTY` | 查对应专用方法、结构定义或已暴露的结构读写接口 | 不用整数getter或标量范围假装解释结构体 |

范围字段依据[types.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp)。C/C++结构体的`cur`/`def`字段与Python的`current`/`default_value`不直接同名，布尔绑定又保留`cur`，不要生成一个未经检查的通用字段访问器。默认值不是当前值；range中的current/cur只是查询时的值，不代表变化中的AE输出会一直保持它。

设备支持但当前wrapper未暴露某个结构读写入口时，记录具体接口差异，查同版本公开专用方法或已有适配路径；缺一个Python方法不能直接推导为硬件不支持。客户指定的语言/框架接口仍须保留，需要额外适配时明确依赖与数据边界，不悄悄更换客户工程。

写入值同时满足类型、单位、允许范围和步长。整数还需区分真正连续范围与枚举/等级含义；不能把0到max的所有整数都当作合法模式。正step可用于检查相对min的步长位置，float按该属性精度处理舍入；step为0、缺失或含义不明确时不做除法/取模猜测。不能无提示夹紧到边界、截断float为int或用`bool("false")`转换布尔请求。

曝光等单位按当前型号/版本资料核对，SDK属性、ROS服务、帧metadata和上层算法单位分别记录，不能看到同名字段就直接比较。需要换算时保留原值、原单位与换算依据。切换预设、深度模式、流配置或重连后重新查询受影响范围和支持性，避免继续使用旧缓存。

### Python结构定义与可调用接口分别核对

固定Python 2.1.3的[发布说明](../../upstream/pyorbbecsdk/docs/CHANGELOG.md)列出`OBAwbGainParams`和`OB_STRUCT_COLOR_AWB_GAIN`（1097）；[类型绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp)确实导出`r_gain`、`b_gain`、`g_gain`。但所固定的[Device绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)和[存根](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)未提供AWB三通道增益的专用读写方法，也没有通用结构属性读写入口。创建或修改这个Python对象不会把值写入相机；不能据结构类或属性ID存在而生成`device.set_structured_data(...)`之类未暴露的方法。

整数状态 `OB_PROP_COLOR_AE_AWB_STATUS_INT`（287，别名 `OB_PROP_COLOR_AE_AWB_STAT_INT`）按整数属性流程确认支持性与实际值。固定 2.1.3 的三通道增益任务可核对 C/C++ 结构读写，或使用客户已有的原生适配层及 [ROS 服务与锁定流程](ae-awb-action.md)。

<a id="python-structured-data-214"></a>

#### Python 2.1.4 通用结构读写 / Structured property read and write

[公开 v2.1.4 源码标签](https://github.com/orbbec/pyorbbecsdk/tree/v2.1.4) 的 [Device 源码](https://github.com/orbbec/pyorbbecsdk/blob/a6d804c504093ff994c5f5fb1123e3a8028af1ce/src/pyorbbecsdk/device.cpp#L497-L539) 提供 `get_structured_data(property_id)` 和 `set_structured_data(property_id, data)`。从客户实际解释器核对发行物、导入模块路径、构建提交、所加载 SDK 和 Device 成员。2026-11-24 核对时 [PyPI pyorbbecsdk2](https://pypi.org/project/pyorbbecsdk2/) 最新为 2.1.3，2.1.4 是另行公开的源代码标签。在目标索引没有兼容 wheel 时，需要该标签的功能可按[源码构建指南](python-build.md)核对完整输入，单独构建并验证来源。

优先用公开专用方法。通用结构接口仅用于已确认实际加载 SDK、目标型号和固件与该绑定登记的固定布局匹配的属性。绑定先按登记大小分配缓冲区，再调用 SDK，返回后才核对长度。此时发现长度不符已经无法防止底层写入超出缓冲区。布局未知、变长或与当前组合不匹配时，选用有明确契约的专用方法。没有合适的方法时停止该属性操作，保留待核对的版本与布局。[官方结构接口 §5.19](https://orbbec.github.io/pyorbbecsdk/en/source/5_Application_Guide/structured_data.html) · [绑定的读取路径](https://github.com/orbbec/pyorbbecsdk/blob/a6d804c504093ff994c5f5fb1123e3a8028af1ce/src/pyorbbecsdk/device.cpp#L115-L125)

确认布局后，分别检查读写权限，并使用配对的 `from_bytes()`／`to_bytes()`。结构负载采用 SDK 的原生字节序和打包布局，调用者需确保结构与属性对应。修改前保留原值，按适用条件验证读回、实际帧效果及恢复。若是 AE ROI，使用当前对应流首帧尺寸，在 AE 开启时验证曝光效果，并按该类型的边界坐标解释四个字段。客户存储、原始协议和固件字节另见[设备二进制入口](maintenance.md#python-binary-data-214)。

<a id="laser-level-readback"></a>

## 投射器开关、能量设置与硬件实际等级 / Projector enable and laser power level readback

激光功率等级的控制值与硬件实际等级是两个属性。[控制等级 99](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h#L256) 与 [硬件实际等级 119](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h#L322) 都要按设备能力查询。

两组名称均见固定[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp)。先按上述流程核对各自支持性、权限和等级范围；任务要求调整时写控制项，再分别记录控制项读回、实际等级及图像效果。119不可读时保留缺项，不能把99的设置成功当作已读取硬件实际状态。原注释说明99会影响119，没有给出通用的两值恒等关系或等级到mW的换算；不要用等级直接报告物理光功率。激光开关、LDP状态与[帧间交替](laser-interleave.md)仍分别核对，不从功率等级推断开关或序列身份。

Read the projector enable state and power level separately. If the task changes laser power, check the writable control range, read back the requested level and, where supported, query the actual hardware level. Keep the corresponding image when verifying the effect.

| 含义 | 正式属性 | 兼容名称 |
| --- | --- | --- |
| 设置激光功率等级 | `OB_PROP_LASER_POWER_LEVEL_CONTROL_INT`（99） | `OB_PROP_LASER_ENERGY_LEVEL_INT` |
| 读取硬件实际激光等级 | `OB_PROP_LASER_POWER_ACTUAL_LEVEL_INT`（119） | `OB_PROP_LASER_HW_ENERGY_LEVEL_INT` |

## LDP distance and polling

固定[Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)和[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp)分别定义`OB_PROP_LDP_BOOL`（2，开关）、`OB_PROP_LDP_STATUS_BOOL`（32，状态）和`OB_PROP_LDP_MEASURE_DISTANCE_INT`（100，测距值，毫米）。开关、状态与距离是三个不同读数；启用开关不等于取得测量值，也不能用深度图中心像素替代该辅助距离。

按上述属性流程检查目标设备的权限。单次查询使用C++ `getIntProperty`或Python `get_int_property`读取100，保留返回值、单位、设备身份及主机读取时刻；接口未提供采样时间戳，读取时刻不能作为曝光时间。连续查询在客户程序中按需求周期读取，记录成功/失败、实际间隔与数值。应用轮询频率不证明硬件每次产生新测量；原注释没有规定强制刷新命令、有效值范围或无效哨兵，不能把错误或未知填成0，也不把定时查询写成新的测量触发。

投射器开关要核对目标设备的具体属性。一次 Gemini 335 USB 查询中，`OB_PROP_LASER_BOOL` 不可读写，同一设备支持整数 `OB_PROP_LASER_CONTROL_INT`，其当前值为 1、默认值为 0。按当前 SDK 的枚举语义查询和读回模式（0 关、1 开、2 自动），并单独查询功率级别。其它型号按实际权限、范围和手册操作。[SDK 属性定义](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)

For projector control, check the device's typed properties. A device can expose the integer laser mode even when it lacks the boolean switch. Save the current mode and power level separately before a temporary change.

只查询现状时不附带改写激光或LDP开关。需要按目标型号流程启用测量时，先保存相关配置，再执行支持的写入并读回；按任务要求保留最终配置或恢复原值。固定SDK [Timestamp Tracker](sdk-tools.md)的LDP选项会改变LDP/激光配置，且其轮询丢弃距离返回值，不能拿该工具生成的时间戳CSV充当距离数据。ROS使用对应[LRM距离话题](ros2-consumer.md#lrm辅助距离话题)，另行检查发布条件、消息类型和实际数值。

## 配置、效果与最终状态

Before a requested change, save the readable original values and check each property’s type, permission, range and units. Read back every write and verify new data when the task requires an image effect. Restore the original state only when that is the agreed final state; a successful set call alone does not establish persistence.

1. 明确客户最终要求。临时试调/对照按约定恢复原值；客户要求保持手动曝光或指定预设时，完成后保留该目标状态，并交付重启时所需配置。不要在无条件finally中把正确目标设置又恢复掉。
2. 写入前取得可验证原值及关联状态，逐项确认读写权限、[当前曝光范围与步长 / Query the current exposure range and step](#exposure-range)和允许操作时机。任务要求失败恢复而无法取得原状态时，先解决恢复输入；默认项、列表第一项和缓存旧值不能替代当前原值。只写操作需要专门的任务条件和结果观察方式。
3. 按功能关系处理自动/手动控制。手动曝光/增益前核对对应AE状态，手动白平衡前核对AWB；在目标文档允许的状态下按任务需要关闭自动控制，再设置并读回。AE/AWB锁定或交替曝光另走[锁定指南](ae-awb-action.md)及[高级配置](advanced-configuration.md)，不把普通手动设置当成同一功能。
4. 顺序执行必要写入并记录每项结果，遇到部分失败保留已修改项和原始错误。除明确提供的原子配置接口外，不假定多项写入是事务；不反复写一整组属性来掩盖单项错误。
5. 读回值是配置证据；客户要求成像效果或功能以数据表现定义时，还需在运行阶段检查相关新数据，保存写入前后及所需窗口的实际帧/metadata。不要用旧显示缓存或自然场景亮度恰好变化代替效果证据。只读回配置时不扩大宣称图像、同步或持久化效果已验证。
6. 按约定保留目标配置或恢复原配置，逐项核对最终状态与数据。持久化行为以该型号/属性说明为准；一次set成功不证明重启后仍保持，恢复成功也不能仅靠函数没抛异常。

临时手动试调结束时，若还需恢复原数值及自动模式，先在对应自动控制关闭时恢复并读回原数值，再恢复 AE／AWB 并读回开关。自动模式恢复后，曝光、增益或白平衡可随场景继续变化。若原本就是手动模式，则最终读数也应符合原设置。

When restoring both manual values and an automatic mode, read back the restored values while manual control is active, then restore and read back the original AE or AWB state. Later readings can change as automatic control responds to the scene.

**输出**：设备与版本、属性名称/ID/类型/权限、范围和单位、原值、请求值、读回值、数据侧观察及最终状态；未知、只写、未执行分别记录，不能填0或false。

### 手动曝光或属性写入失败 / Diagnose a failed manual exposure or property write

If a color exposure write fails, retain its SDK error. Check which camera and property the application selected, write permission, valid range and step, then the current preset, auto-exposure setting and streaming state. Read back a supported setting before comparing the next frames.

不支持/读写异常保留具体错误，先核对版本、类型、权限、当前预设/自动控制及流状态。读回一致但效果未观察到时如实记录，不猜测重启必能解决；需重启流的操作只管理本任务对象。恢复出厂、固件、设备端标定等走[维护](maintenance.md)或[标定](calibration.md)的专用条件，不作为一般参数排障步骤。

<a id="预设与深度工作模式"></a>

## 枚举预设、读取及切换当前深度模式 / Enumerate camera presets and read back the active depth mode

C++ 从目标设备分别读取[当前深度工作模式](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L531)和[当前预设名](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L864)。预设与深度模式有各自的当前值；切换后重新枚举流配置，用新帧确认设备的实际输出。
In C++, call `getCurrentDepthWorkMode()` for the active depth mode and `getCurrentPresetName()` for the preset. Reread the two values and the active stream profiles after the requested change. Preserve the original values when testing restoration.

固定Python入口为`get_available_preset_list()`、`get_current_preset_name()`和`load_preset(name[, version])`；深度模式则是`get_depth_work_mode_list()`、`get_depth_work_mode()`、`set_depth_work_mode(name或OBDepthWorkMode)`。这些是不同对象/入口，枚举名称来自当前设备，不猜Default、High Accuracy等字符串在所有型号均存在。[Python preset name and mode version](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp#L434-L445) · [Python depth mode getter, list and setters](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp#L292-L308)

`11_preset.py`标明Gemini 330系列，其实现加载预设并等待名称确认，没有启动图像流；头部关于运行期切换的描述不能代替目标组合下的取流/效果证明。`12_depth_work_mode.py`先检查`OB_STRUCT_CURRENT_DEPTH_ALG_MODE`的读写权限；只查询当前模式的任务不应为了满足示例菜单而写入另一模式。

切换会影响哪些参数/profile必须按目标型号及预设内容核对。先保存受影响状态与客户最终目标，按允许的流状态切换，重新枚举profile，读取对应标定/scale并检查所需数据。名称确认不代表全部流已恢复或几何已更新。带版本的预设与更新操作见[维护指南](maintenance.md)，不要把选择已有预设和安装新预设文件混为一次普通set。

### 特殊模式下的profile与恢复判定

`Factory Calib`、`Dual Color Streams`等名称只有在当前设备枚举到时才使用。进入后重新枚举该模式允许的传感器与profile；不能把Default下缓存的深度profile带入只提供标定IR的模式。模式内有IR图像不代表已经执行或完成设备端标定，双彩色也不代表同时保留默认RGB-D流组合。

当预设名称读回Default，但开流仍失败或流能力未恢复时，同时读取**实际深度工作模式**，记录两个返回值及各自来源。二者不一致时，不能只重复加载同一预设、仅看名称就宣称恢复，也不将未知状态码直接命名为固件故障。按目标设备允许的流程停止本任务流，经工作模式专用接口选择已枚举的目标模式，再刷新profile/标定并检查新数据；需要新进程确认时仍按原设备身份选择。恢复到客户请求的最终模式，不擅自把所有任务改成Default。

已知macOS、Gemini305固件1.0.70、Python wrapper 2.1.2实验替换SDK 2.10.6的组合曾出现这种名称/模式不一致。经工作模式接口切回后，独立C++采集恢复仅证明该设备状态可恢复；不证明Python原路径或ABI问题已修复。该混合库组合不作为正式wheel的替代安装方案。

### 停流后恢复默认模式的顺序

目标版本需要停流后恢复预设时，将“停止完成 → 等待该型号/版本要求的恢复窗口 → 切回默认模式 → 重新枚举合法profile并启动 → 核对新深度负载”作为一条完整状态转换，不能将等待移到已切换后的任意位置。保存切换前与切换后的参数、profile、标定和深度scale；恢复名称不等于恢复数据。

没有精确等待时长或完成状态依据时，将该条件保持为未知，不能套用另一型号的150ms停开规避或将反复sleep当作正式恢复流程。成功的软件恢复、重建进程以及用户物理重插分别记账，不能把后者写成无需干预恢复。此处不给出所有Gemini305版本通用的等待数字，也不将有限恢复结果外推为ROS/LeRobot完整回归。

## 运行时参数对照表

[固定参数表](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/_static/files/runtime_modifiable_parameters.md)包含202条原始记录，保留SDK属性名、权限、范围和ROS服务列；每行带Excel行号，原XLSX与结构化JSON并列保存。表头权限特指336/336L，空单元格表示未说明，不能外推其他型号或解释为不支持。实际设备仍查询支持性/范围并做读回；SDK可写不等于ROS已有对应服务。

## 精确属性与别名查询

`python3 retrieval/run.py properties --query EXPOSURE` 列出匹配项；`python3 retrieval/run.py property OB_PROP_DEVICE_USB3_REPEAT_IDENTIFY_BOOL --model "Gemini 335L"` 读取正式名称、数值ID及实际Python导出名。MCP等价工具为list_properties/get_property；结果不读设备，current_value为空表示尚未采集，不是零值。未知版本不回退，其他型号不会继承336/336L表格权限。

完整属性ID枚举现包含220项，含RAW数据与不以OB_PROP_开头的控制项；OB_STRUCT_PROPERTY是属性类型而非设备属性。原参数表Excel第59行把名称写为OB_PROP_LASER_POWER_LEVEL_CONTROL_INT99；该项保留在不匹配清单，不自动当作正式符号或把其范围套到其他项。

## 型号参数范围与单位

[SDK型号参数表](../../upstream/OrbbecSDK_v2/docs/tutorial/orbbec_camera_params.md)从固定原始HTML转换，37项参数各自保留10个型号列、描述、单位与原HTML行号，结构化JSON同名存放。检索时可指定来源 `sdk-camera-parameters.md`，先找到参数，再读目标型号所在行；组合表头仍按原样保留，不能把一列的范围套到其他列。

这是文档参考值，原文没有为每行冻结固件版本。`None`保留原字符串，不转成0、false或设备不支持结论；当前设备的属性类型、权限、范围和读回另查。表内可见彩色曝光的100us与深度/IR曝光的1us等不同单位，不共用一个倍率。Color Auto Exposure Priority描述限定Free Run，并可能以降低帧率满足曝光；这不能充当目标实际FPS已达标的证据。人类参数名称也不直接等于SDK属性ID，写入前必须查精确枚举及接口。
