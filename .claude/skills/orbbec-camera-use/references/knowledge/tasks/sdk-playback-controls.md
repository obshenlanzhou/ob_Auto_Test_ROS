# SDK回放控制：暂停、跳转、倍速与结束

对应T-C08-002；录制文件、sidecar和ROS录包区别见[录制回放](record-replay.md)。依据SDK `f5d59930ccb9a189f200e58fba4e2ae42664792d`与Python绑定`68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2`；安装库版本还须单独核对。本指南不需要实时相机，示例调用在用户运行回放任务时才执行。

## 接口与输入

| 操作 | C++ `ob::PlaybackDevice` | Python `PlaybackDevice` |
| --- | --- | --- |
| 打开文件，可选预设 | `PlaybackDevice(file, presetPath)` | `PlaybackDevice(file, preset_path="")` |
| 暂停/恢复 | `pause()` / `resume()` | `pause()` / `resume()` |
| 跳转 | `seek(timestamp)` | `seek(timestamp)` |
| 设置速率 | `setPlaybackRate(rate)` | `set_playback_rate(rate)` |
| 读取状态 | `getPlaybackStatus()` | `get_playback_status()` |
| 状态回调 | `setPlaybackStatusChangeCallback(callback)` | `set_playback_status_change_callback(callback)` |
| 位置/总长 | `getPosition()` / `getDuration()` | `get_position()` / `get_duration()` |

精确签名见[C接口](../../upstream/OrbbecSDK_v2/include/libobsensor/h/RecordPlayback.h)、[C++封装](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/RecordPlayback.hpp)和[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/record_playback.cpp)。录制对象也有pause/resume，但它控制写文件，与播放对象的控制对象不同。

位置、总长和seek的单位都是**毫秒**。固定[读取器](../../upstream/OrbbecSDK_v2/src/media/ros/RosbagReader.cpp)以录制传感器数据的最早消息时间为文件起点，seek是在该起点上加相对偏移；帧内设备/system/global时间戳仍由录制字段恢复。`seek(5000)`是文件内5秒，不是设备时间5000微秒、Unix时间或帧序号。C 函数 [ob_playback_device_seek 的 timestamp 参数单位 / seek timestamp parameter in milliseconds](../../upstream/OrbbecSDK_v2/include/libobsensor/h/RecordPlayback.h#L84)明确规定了输入单位。

`get_position()`读取的是reader下一条消息的位置，整数毫秒会截断；它不是应用已经收到的最后一帧时间。到EOF时reader曾可返回总长，但随后stop会把迭代器复位到文件开头，不能要求停止后的position永久等于duration。记录逐帧身份、媒体位置和主机单调时钟三列，分别解释。

毫秒截断也**不保证position落在seek目标的±1 ms**。例如文件内相邻记录为4990 ms和5040 ms，定位5000 ms后的首条可用消息可在5040 ms；播放线程继续读取后，position还可能指向更后面的消息。截断误差作用于选中消息本身的时间数值，不限制文件消息间隔或控制线程与播放线程的进度差。[Python帧绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp)的帧号接口为`Frame.get_index()`，不能把C++内部`getNumber()`写成不存在的Python `get_number()`。

调用前要求目标为非负整数，普通跳转使用`0 <= target_ms < duration_ms`；等于末端另测边界。C++/Python入口接收有符号整数，而C接口使用`uint64_t`，负数不能作为倒放或从尾部偏移。速率仅接收应用允许的正有限数，例如1.0、2.0；零、负数、NaN/Inf和倒放不应传入。固定内部setter只赋值，公共接口也未给出完整有效范围，不能靠“未抛错”推导任意速率受支持。

## 控制顺序

1. 在独立文件副本上记录版本、哈希、流/profile和完整一轮的基准清单；禁用原例的自动循环。先确认文件可正常读取，目标位置存在，再测试控制。
2. 从PlaybackDevice查询并启用录制流，注册轻量状态回调后启动Pipeline。状态包含UNKNOWN、PLAYING、PAUSED、STOPPED；回调只向应用队列提交状态，主控制线程负责seek/停启和退出。
3. 调用pause，等待PAUSED并记录调用前后全部帧；已在SDK或应用队列中的帧可能继续到达。把过渡区间与稳定暂停观察区间分开，事先规定最长稳定等待时间。稳定暂停、没有seek操作时仍持续新帧推进，则该项失败。
4. 在暂停状态seek到指定位置，保存position和全部预览帧身份，再resume并继续独立计数。每次seek增加阶段编号，清理或标记旧应用队列，重置时域滤波器；不能把缓存旧帧或滤波历史混入新片段。
5. 选择不包含暂停/seek/循环/EOF的连续片段设置速率，记录媒体增量、主机单调时间、逐流帧数及丢失。1x和2x使用同一片段、配置和消费者负载；修改速率后重新开始测量窗口。
6. 单次任务到达EOF后由控制线程正常stop和释放；记录最后实际消费帧、停止原因、队列排空与退出时间。STOPPED也可能来自主动停止，不能仅凭枚举状态断言整文件已读完。

固定实现的状态回调经过异步队列，并在回调执行时读取当前状态；连续快速操作不能假定回调逐项、无延迟地复述每个命令。保存调用时序、状态轮询与帧证据，不在回调里等待另一个回调，也不让回调异常丢失到无日志状态。

## 暂停跳转会输出预览帧

固定[播放端口](../../upstream/OrbbecSDK_v2/src/media/playback/PlaybackDevicePort.cpp)在PAUSED状态seek时，读取目标之前最多500毫秒窗口内每个流的最后一帧并送入队列；seek还唤醒播放线程，seek分支会直接尝试输出下一帧。因此**暂停时seek可以产生帧，预览帧可以早于目标**，不能套用“暂停期间永远0帧”或“跳转后第一帧必须晚于目标”。没有相应历史帧的流不保证有预览。

原实现把预览窗口下限写为`nanoseconds(1)`，旁边注释却是1ms；应按实际1ns记录这一差异，不能把注释作为已验证实现。seek内部还会捕获部分SDK异常、只写警告并返回；调用没有异常不证明跳转成功。越界测试应在应用层拒绝输入，实际SDK错误及日志仍保留，不能静默换成另一个目标。

seek触发的“下一帧”可能在调用resume之前已被播放线程读取并投递，resume后的首帧不保证仍是文件中第一条不早于目标的记录。验收应对照同文件基准清单，记录seek期间和resume后的全部消息身份与阶段；不能把已在seek阶段交付的记录再要求为resume首帧。

固定播放循环在定时等待前已经`readNextData()`并推进迭代器；若pause/seek使等待中断，分支会`continue`，该帧可能没有送给消费者。因此“暂停后恢复一定逐帧无跳过”也不是已证明的SDK保证。如果任务要求严格不丢帧，就以独立清单检测并判定是否满足要求，保留差异与实现限制，不能把容差临时放宽来通过。

## 比较 SDK 录制文件的时间戳 / Compare timestamps across SDK bag recordings

固定 SDK [图像回放读取器](../../upstream/OrbbecSDK_v2/src/media/ros/RosbagReader.cpp#L399)从文件恢复帧、主机接收和全局三种时间戳。跨两个录制文件配对深度帧时，先按[厂商时间戳指南](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md#timestamp-types)核对录制时的时钟域、时间单位和曝光参考点。只有确认同一时钟域或有可验证的跨时钟映射时，才在容差内配对最近帧，并记录时间差和未配对帧。全局时间戳为零时该字段不可用。文件中记录的主机接收时间和应用回放时读到帧的时刻要分别保留。

The pinned reader restores the recorded frame, system and global timestamps for each image. Pair the nearest depth frames only after establishing a common clock domain or a verified mapping. Use an explicit tolerance and report time differences and unmatched frames. A zero global timestamp is unavailable. Recorded host receive time measures arrival during capture, separate from arrival during playback.

## 独立验收

| 项目 | 必需证据与判定 |
| --- | --- |
| 文件完整性 | 完整一轮、逐流原始帧身份与文件清单一致；帧号、原时间戳、负载摘要联合检查，预览/循环重复不重复计为新记录。允许丢失及误差须预先固定。 |
| 稳定暂停 | 记录过渡中的在途帧；限定时间内进入PAUSED并稳定后，无seek的观察窗口内无新媒体帧持续推进。过渡超限或持续推进均失败，不能删除异常记录来通过。 |
| seek | 原始帧时间先按已确认的文件起点转换为媒体位置；预览与resume后的正常播放分开，与同文件基准清单对应。不能把device微秒与seek毫秒直接比较，也不能用单次position代替输出内容。 |
| 倍速 | `observed_rate = delta_media_ms / (delta_monotonic_ns / 1e6)`；预先固定允许偏差、时长与逐流丢失上限。吞吐不足必须失败或记录限制，不能以降低分辨率后的速度代替原目标。 |
| 结束/循环 | 一轮数据清单、停止原因和有界收尾一致；循环另记轮次、滤波重置、缓存清理及每轮计数，不当作实时相机重连。 |

严格帧精确跳转、所有输入范围、各文件格式版本与跨平台行为尚未完成运行验收。源码可定位的行为与当前安装库实测分开；没有匹配bag基准清单、时钟映射或预先约定容差时，保留未验证状态。

## 失败处理

先核对文件/sidecar哈希、SDK版本和预设加载结果；检查是没有录入目标流、reader拒绝文件、seek未生效、应用队列旧帧，还是过滤/解码失败。原始数据保留，只在副本上恢复或转换。回放任务不得用在线相机新采数据替代缺失记录；构造PlaybackDevice失败时不要回退成默认Pipeline去打开真实设备。
