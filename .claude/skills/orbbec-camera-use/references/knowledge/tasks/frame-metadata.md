# 逐帧元数据：支持性、原值与单位

适用任务 `T-C18-005`。读取同一帧的曝光、增益、帧号或时间字段时使用；它们不等于另一时刻查询的设备当前属性。入口见 [Frame.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)、[OBFrameMetadataType](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)及[Python声明](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)。

## 读取并验证相机帧的 metadata 字段

固定目标设备和流profile，收到帧后先保留帧号、流类型、设备身份和时间域。按任务需要选择metadata枚举，每个字段先调用 `hasMetadata(type)` / `has_metadata(type)`，成功后才调用 `getMetadataValue(type)` / `get_metadata_value(type)`；C接口为 `ob_frame_has_metadata` 与 `ob_frame_get_metadata_value`。`COUNT`是枚举边界，不是可以读取的字段。

Astra 2 在 Windows 注册 metadata 后仍见 `hasMetadata()` 全为 false：上游维护者说明 Astra 2 不支持帧 metadata。对于该机型，可单独读取帧号、帧时间戳，逐项核对当前帧实际提供的信息。For Astra 2, registering metadata on Windows does not add camera-side metadata fields. Check timestamps through the frame API. [维护者答复](https://github.com/orbbec/OrbbecSDK_v2/issues/172)

Python片段仅用于已经取得的 `frame`，`ob`为当前已加载的wrapper：

```python
field = ob.OBFrameMetadataType.EXPOSURE
supported = frame.has_metadata(field)
raw_exposure = int(frame.get_metadata_value(field)) if supported else None
```

输出逐帧JSONL/CSV：流身份、profile、帧号、字段名、supported、raw_value、unit、单位依据及解析后的值。原始整数保留，不用0代替不支持/读取失败；0也可能是有效枚举值或计数初值。字段不可用与API抛错分别记录。跨回调处理时保留Frame对象或复制所需字段，避免引用已释放的原始buffer。

## 字段语义

| 字段 | 固定头文件的说明 | 使用方式 |
|---|---|---|
| EXPOSURE | 通常彩色100µs、深度/IR 1µs，但明确提示不同sensor可能不同 | 保存原值，按该型号/sensor说明转换；不能与设备曝光属性或另一流共用未经确认的倍率 |
| GAIN | 部分型号表示档位而非倍率 | 不直接解释成“几倍增益” |
| TIMESTAMP / SENSOR_TIMESTAMP | 单位可能随设备不同；后者通常表示曝光中间时刻 | 不能沿用 `get_timestamp_us()` 的微秒单位；时间参考点、单位均需来源 |
| FRAME_NUMBER | 当前帧号 | 按流统计，保留重启/重置边界，不由文件名推断 |
| AUTO_EXPOSURE / AUTO_WHITE_BALANCE | 0关闭、非0开启 | 不能单凭开启状态判定算法已经收敛 |

HDR序列等其他字段按该版本枚举注释与设备资料解释，不从字段名猜单位。设备不支持某字段时仍可使用可用图像，但依赖此字段的验收保持未满足。Windows元数据注册条件见[安装指南](environment.md)，注册成功不替代实际帧字段读取。

## 检查结果

保留一段原始帧及对应metadata，独立读取字段类型、支持状态、单位转换与帧号/时间对应。曝光或AE/AWB任务需要观察设置前后多个真实帧：配置读回、帧metadata和图像效果分别核对，不能把一次set成功当作所有后续帧已采用新值。时间比较仍遵守[时间域指南](diagnostics-and-time.md)。
