# 高级配置、预设与视差

基础属性支持性/范围/读回见 [parameters](parameters.md)。常量名称存在不证明该型号可写，属性名后缀也不能替代运行时 `OBPropertyItem.type` 和 permission。

ROS普通型号launch的`config_file_path`平面YAML与标准`--params-file`格式、命令行覆盖顺序不同，先读[启动配置](ros-launch-configuration.md)。下文SDK JSON又是另一层设备配置，不能将这些入口互换。

## ApplicationConfig 与 SDK JSON

[ApplicationConfig.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ApplicationConfig.h)定义的对象是应用运行配置缓存。通过 `isApplicationConfigSupported` 检查支持性；`ApplicationConfig::get(device)` 在没有缓存时可创建默认项，对返回对象的修改更新缓存。它不能单凭 set 成功就证明硬件已改变。外部预设携带的配置可按预设名称查询；内置预设或不含应用配置时可能返回空。

用 SDK 定义的 key、数组 index 和数据类型访问 sensors、point cloud、HDR 和抽降配置，不手工猜数字 key。C 的返回 handle 要按声明释放，返回字符串指针属于配置对象；结构体长度用当前 SDK 类型大小。把配置应用到所选任务后，重新核对实际流、滤波输出及设备属性。

<a id="save-restore-settings"></a>

### 保存与恢复设备预设、核对最终配置 / Save and restore a camera preset

从[目标设备枚举预设和深度模式](parameters.md#预设与深度工作模式)并读取当前值，再保存设备预设 JSON 和应用自己的流选择文件。固定 [C++ Device](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp) 以 `exportSettingsAsPresetJsonFile` 导出当前设备设置，以 `loadPresetFromJsonFile` 载入适用于目标设备的文件。固定 [Python Device](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp) 对应 `export_settings_as_preset_json_file` 与 `load_preset_from_json_file`。载入会立即应用设置，并用文件名将自定义项追加到可用预设列表。重新读取设备设置，取得新帧，随后验证应用重新打开时的最终配置。

Save the original device settings before switching presets. Loading a compatible custom JSON preset applies its settings immediately. Reread the active device settings and verify a fresh frame. Save the application's requested stream profiles separately and check the effective settings again after reopening. [Python JSON import](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp#L490-L495) · [Python JSON export](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp#L506-L512)

ROS 路线按 [SDK JSON 指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/sdk_json_config.md)使用 `gemini_330_series_sdk_json.launch.py`。导入前保存原配置；导入后导出最终配置并比较。已传入节点的 launch/YAML 参数优先于同项 JSON，**包含 launch 默认值**。ROI、交替帧和视差搜索结构是原子配置，保留时必须给齐所需字段；删除普通字段不代表将设备该项清零。

验收记录输入 JSON 哈希、实际启动参数、最终导出 JSON 的逐项差异、实际 profile/负载和恢复结果。导入成功、缓存值和硬件生效分别记录。

激光交替的模式查询、设备开关、SequenceId筛选、左右IR和恢复步骤见[激光交替指南](laser-interleave.md)；设备交替与输出帧筛选是两个独立设置。

HDR两组曝光、主机合并、设备合并属性与ROS参数走[HDR指南](hdr.md)。这些不是同一个开关，先选择实际支持的采集路径，再接入客户处理与数据检查。

## 彩色预设与 AE/AWB

通过 [Advanced.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Advanced.h)的 color-preset 支持性、列表、切换及当前名称接口操作；深度预设、彩色预设和颜色曝光参数不是同一个配置。保留切换前值，比较切换后当前预设、曝光/增益/白平衡读回及彩色负载。

AE/AWB 锁定遵循 [公开锁定样例](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/ae_awb_lock/README.md)：核对目标固件与状态/metadata支持，等待策略达到规定状态后执行锁定；通过后续帧 metadata 和受控场景检查实际变化。不把自动开关为 false 或一次属性读回当作已稳定锁定。

样例的Action字段、取消、缓存metadata与恢复边界见[AE/AWB测试Action](ae-awb-action.md)。其成功结果允许部分参数差异仅作警告；失败恢复尝试开启自动模式，不等同于恢复原始配置。

## 视差、ROI、裁剪与视场

[视差搜索指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/disparity_search_offset.md)给出范围、偏移及分辨率限制。设置前查询目标 profile 和属性范围；记录请求值、当前实际值、原始深度和独立测距结果。指南的近距表是参考条件，不是当前场景的测量结果。交替偏移需整组配置并结合帧 sequence/metadata判断各子帧。

ROI 坐标系、单位和尺寸来自当前流与类型定义；镜像、翻转、旋转和裁剪后重新核对尺寸、CameraInfo与像素位置。不能只交换宽高而继续使用旧内参。

固定[节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)把launch的`disparity_range_mode`像素宽度64/128/256转换为`OB_PROP_DISP_SEARCH_RANGE_MODE_INT`的0/1/2，再查询实际值。不能把手册里的128直接写入这个SDK模式属性；`OB_PROP_CURRENT_DISP_SEARCH_RANGE_MODE_INT`与`OB_PROP_CURRENT_DISP_SEARCH_OFFSET_INT`在头文件中又明确只读。按所用入口区分物理含义、编码和读写权限。

固定[服务实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp)还检查写权限、depth启用状态及目标分辨率，435Le有独立条件。固件已增加某种起流前能力，不代表这个wrapper服务自动取消了自己的前置检查；[手册控制表](manual-controls.md)保留相关文档时机差异，需结合实际调用入口判断。

[NFOV/WFOV 文档](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/configuration_of_depth_NFOV_and_WFOV_modes.md)针对其列出的 Femto 型号，不外推到 Gemini。若用户使用这些型号，按该文档的深度/IR联合 profile 与实际枚举选择；当前 Gemini 范围不能据此宣称具备同名模式。
