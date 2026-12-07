# 多机取流事件证据检查（离线）

**层级：** 事件计数级证据。只检查“记录的帧事件”，**不证明**相机实际运行、载荷有效、物理曝光同步或空间对齐。

**入口：** `runtime/verify_streams.py`（仅标准库，Python 3.8+）。只读取用户显式给出的合同 JSON 与事件 CSV，只在显式给出的**新**路径写报告；不访问设备、网络、ROS 或采集命令。报告不会覆盖已有文件。

先读 [multi-camera.md](multi-camera.md)。四项（吞吐、物理同步、单机 D2C、跨机空间）分别验收，本工具只覆盖第 1 项的**记录计数**部分，以及可选的**主机时间戳级配对统计**。

## 单机每流吞吐的任务流程 / Measure per-stream throughput and frame timing

`T-C14-001`也使用本页：合同只列一个目标设备及其全部必需流，`pairing`设为`null`。客户要求判断性能是否合格时，采集前确定目标profile、观察窗口、允许的缺失/间隔和重复次数；没有目标值时先取得任务输入，不能把本页示例的30 FPS、比例或时间阈值当成型号保证。若客户只要求测量现状，记录所选窗口与实测值，不输出性能合格结论，也不为运行本检查器虚构验收阈值。

For each stream, record the SDK frame number and device timestamp with its unit, plus the host monotonic arrival time. Count received frames over the observation window. For the rate between the first and last frames, use the number of intervals and keep device and host clock calculations separate.

1. 在客户原采集入口固定设备身份、实际SDK/wrapper/固件及所请求的流组合，记录实际协商profile。保存每流帧号、设备时钟身份/单位及主机单调到达时刻；设备时间先按明确单位换算，不能直接混用毫秒、微秒和纳秒。实际profile与请求不符时保留失败，不能用低档位数据填充原请求。
2. 明确窗口起点是否包含启动等待。窗口包含启动时，首帧等待属于结果；测稳定阶段时另报启动时间，不能通过移动窗口隐藏恢复延迟。每流保存实际首末帧时刻、数量与最大间隔，同时保留独立负载样本；观察器应采用[轻量记录](../troubleshooting/ros-data-diagnostics.md#避免观测程序本身阻塞回调)。
3. 分开计算`N / 观察窗口秒数`与`(N-1) / 首末帧跨度秒数`。后者分别使用同一流的主机时间和设备时间，不跨时钟相减；不足两帧、时钟异常或跨度非正时不能报告有效跨度FPS。窗口吞吐决定约定窗口内是否交付足够数据，跨度FPS只描述首末事件之间的节奏，两者不能互相代替。
4. 用明确的计数器步长判断缺口，分别报告重复、倒退、重置、窗口边界缺失和观察器丢弃。接收端本地计数没有发送端帧号的含义；计数器推算缺失不自动等于设备丢帧。使用本检查器时按下方严格schema生成合同与事件CSV，逐流、逐窗口检查，不能只看合计或工具退出码。
5. 按任务合同完成三次独立采集，保留每次结果并逐流报告最小/平均/最大值。任一必需流或轮次不达标都单列，不能用跨轮均值抵消。优化时保存原失败与修改项，用相同profile、窗口、消费者负载和计数方法复查；不能降低目标或省略失败流来取得通过。

本工具只接受整数profile FPS和指定的计数器/时钟策略；任务需要其它表达或策略时保留原要求，选择相应的独立检查方法，不能偷偷取整或改标签。真实采集、负载正确与退出释放仍按[数据验证](../data-validation.md)完成。上述操作流程可复用，但具体性能目标是每次执行的输入，不是仓库能够预先替所有客户确定的常数。

## 使用前必须固定（采集前写入合同）

合同文件必须在采集前写好；工具用 SHA-256 摘要记录合同内容，但**无法**证明合同确实先于采集。下面schema要求的阈值必须显式给出，没有隐式FPS或时间精度默认值；缺少必填项则报告`invalid`。

这份合同不含属性恢复、原预设、回调生命周期或从物理插回开始的恢复截止时间。此类[热插拔任务](hotplug-recovery.md)要求应保存在任务级配置/事件/收尾记录中，另行判定。工具不会因缺少这些未定义字段自动报错；把它们塞入本schema反而属于未知键。时间线`pass`只说明所给事件满足本工具判据，不代表恢复任务完整通过。

| 必须固定 | 含义 |
| --- | --- |
| 全部目标设备与流 | `devices[]`；CSV 中出现合同未列出的流即失败 |
| 每流 profile | 宽、高、帧率为正整数，格式为字符串标识符；四者合起来必须与事件一致 |
| 采集窗口 | `windows[]` 主机单调时钟纳秒区间；闭区间且端点为整数；各窗口不重叠也不共享端点。窗口外事件使该流失败（不裁剪） |
| 最低吞吐 | `min_rate_ratio`（相对合同 fps 的比例，0–1] |
| 间隔/间隙/丢帧 | `max_interval_ns`、`max_gap_ns`、`max_loss_ratio` |
| 时间戳边界间隙 | `max_boundary_gap_ns`（窗口首/末事件到边界的最大距离） |
| 计数器策略 | `counter_increment`（正整数）与 `counter_reset` |
| 时钟可比性 | `comparability`：`none` 或 `same_host_monotonic` |
| 配对（可选） | `pairing.enabled`；启用时域、容差、未配对上限、步长、两侧流与时钟 |

## 合同 schema（`stream-evidence/1`）

未知键、缺失键、重复 JSON 键、`null`（除 `caption`、`serial`、禁用的 `pairing.*`）、布尔冒充数字、字符串数字、`NaN`/`Infinity` 一律拒绝。空列表与空对象原样写出也可以拒绝。

```json
{
  "schema_version": "stream-evidence/1",
  "caption": "rig-2cam synthetic example",
  "capture": {
    "windows": [{"start_ns": 1000000000, "end_ns": 2000000000}],
    "min_rate_ratio": 0.9,
    "max_interval_ns": 200000000,
    "max_gap_ns": 200000000,
    "max_loss_ratio": 0.1,
    "counter_increment": 1,
    "counter_reset": "reject",
    "comparability": "same_host_monotonic"
  },
  "timing": {
    "max_duplicate_ratio": 0.0,
    "max_backward_ratio": 0.0,
    "max_boundary_gap_ns": 50000000
  },
  "devices": [
    {"device_id": "camA", "host": "host-x", "serial": "SN-EXAMPLE-A",
     "streams": [{"stream": "color", "width": 640, "height": 480, "format": "RGB", "fps": 30}]},
    {"device_id": "camB", "host": "host-x", "serial": "SN-EXAMPLE-B",
     "streams": [{"stream": "color", "width": 640, "height": 480, "format": "RGB", "fps": 30}]}
  ],
  "pairing": {
    "enabled": true,
    "domain": "host_monotonic_ns",
    "max_abs_error_ns": 2000000,
    "max_unmatched_ratio": 0.02,
    "stride": 4,
    "a": {"device_id": "camA", "stream": "color", "clock": "host_monotonic"},
    "b": {"device_id": "camB", "stream": "color", "clock": "host_monotonic"}
  }
}
```

字段说明：

- `windows[]`：每项 `start_ns`/`end_ns`为整数纳秒，不接受浮点或布尔值，使用主机到达时钟；`end_ns > start_ns`，不得重叠且须升序。
- `min_rate_ratio`：(0, 1]；逐窗口及合计均要求 `count/窗口时长 ≥ min_rate_ratio × fps`。
- `max_interval_ns`：相邻可评估事件的最大主机到达间隔。
- `max_gap_ns`：单个窗口内相邻事件的最大间隙（与 `max_interval_ns` 分开报告，二者都不能被隐式推导）。
- `max_loss_ratio`：[0, 1]；计数器隐含缺失/(计数+缺失) 的上限。
- `counter_increment`：正整数，计数器每次正常递增的量。
- `counter_reset`：V1 只支持 `"reject"`；其它值（如 `"wrap"`）直接 `invalid`，不臆造策略。
- `comparability`：`"none"`（不做主机时钟配对）或 `"same_host_monotonic"`（仅同一 `host` 的主机单调时钟允许配对；合同若声明该值但配对两侧 `host` 不同则 `invalid`）。
- `devices[].device_id`、`host`、`serial`、`stream`、`format`：标识符不得含空白、逗号、`|`、`/`；`device_id` 不得重复；`(device_id, stream)` 不得重复；`serial` 可为 `null`（不核对）。
- `width`/`height`/`fps`：正整数（不允许浮点）。
- `pairing`：必填；显式 `null` 表示不检查配对。也可写 `enabled: false`，此时其余字段必须全部存在且为 `null`。
  - `domain`：仅作说明字符串，**不能**授权比较；是否可比只由时钟身份绑定与 `comparability` 决定。
  - `max_abs_error_ns`：配对容差，正数；`max_unmatched_ratio`：[0, 1]。
  - `stride`：正整数，在排序后对侧时间序列中从插入点向前/后最多各搜索 `stride` 个候选。
  - `a`/`b`：`clock` 取 `"host_monotonic"` 或 `"device"`。`"device"`（设备时间戳跨设备）在 V1 **一律 `unverified`**：没有独立验证的时钟映射，同名 `"monotonic"` 标签或相近数值都不构成可比性。

## 事件 CSV（严格）

UTF-8，首行必须恰为：

```text
device_id,serial,host,stream,width,height,format,fps,monotonic_ns,counter,device_ts_ns,device_clock
```

每行 12 字段，非整数列为非空字符串且无首尾空白；`width/height/fps/monotonic_ns/counter/device_ts_ns` 必须为非负（前三个为正）十进制整数。标识列不得含空白/逗号/`|`/`/`。空行忽略；字段数不符、空字段、未知流均报错。`monotonic_ns` 是**主机到达**单调时钟，`device_ts_ns` 是设备时间戳，`device_clock` 是该设备时间戳所属的时钟身份。同一流内主机身份与设备时钟身份必须各自唯一。

最小完整示例（这就是上例合同下的两行事件；实际使用需要完整窗口覆盖）：

```csv
device_id,serial,host,stream,width,height,format,fps,monotonic_ns,counter,device_ts_ns,device_clock
camA,SN-EXAMPLE-A,host-x,color,640,480,RGB,30,1001000000,0,5000000000,camA-clock
camB,SN-EXAMPLE-B,host-x,color,640,480,RGB,30,1001400000,0,70000000,camB-clock
```

## CLI 与退出码

```sh
python3 runtime/verify_streams.py --contract contract.json --events events.csv --report report.json
python3 runtime/verify_streams.py --help   # 不需要硬件
```

| 退出码 | 报告 `status` | 含义 |
| --- | --- | --- |
| 0 | `pass` | 已请求的全部检查满足合同阈值 |
| 1 | `fail` | 至少一项已请求检查不满足 |
| 2 | `invalid` | 合同或 CSV 不满足 schema；报告写明首个错误，不计算结果 |
| 3 | `unverified` | 已请求的检查无法在可比条件下给出结论（如时钟不可比、无配对），且无 `fail` |
| 4 | — | 报告路径已存在（拒绝覆盖）或无法写入；不产生新报告 |

总体状态是 `fail` > `unverified` > `pass` 的最高级别；合同未请求的检查不参与（例如配对未请求时，流计数通过即 `pass`）。

## 报告内容

- 每流：事件总数、可评估数、窗口外/不可信任数（含行号）、重复主机时间/计数器、主机时钟与计数器相对时间序的倒退、输入顺序敏感指标（不排序掩盖异常）、`counter_reset_lines`。
- `count_over_window_fps`（计数/窗口时长）与 `span_fps`（(N-1)/首末跨度）**分别**给出；后者在跨度 ≤ 0 时为空。
- 主机与设备时间戳的跨度与间隔统计（设备统计仅在同一设备时钟身份内）。设备时间戳只用于同一流内部报告，不做跨设备比较。
- 每窗口：计数、期望计数、两种 FPS、跨度、覆盖率、首/末边界间隙、计数器隐含缺失。
- `estimated_missing_by_counter`：仅对能被 `counter_increment` 整除的正计数器差估计缺失；不能整除则失败；会低估最后一个可评估事件之后的丢失，且仅在 `counter_reset=reject` 下有意义。`estimated_loss_ratio` 与 `max_loss_ratio` 比较。
- `counter_reset=reject`：出现计数器倒退/复位时，从该 CSV 行起后续事件标记为不可信任并排除出评估，报告行号、前一计数器值与重启值；该流一定 `fail`。这些行同时以行号列在 `out_of_window_lines`、以数量计入 `events_outside_window`，含义是“未评估/不可信任”，并非时间上落在窗口外。
- 配对（仅在可比时）：`matched`、`unmatched_a`、`unmatched_b`、`unmatched_ratio`、有符号与绝对值误差统计、逐对列表。算法：按 A 时间升序逐个处理，在未使用候选（排序后 B 在插入点前后 `stride` 内、误差绝对值 ≤ 容差）中取绝对误差最小者，平局取较小索引；每帧至多使用一次，`frame_reuse` 恒为 0。
- `evidence_scope`：明确列出已验证与未验证项；配对结果含 `physical_exposure_sync: "not inferred from timestamp matching"`。

## 限制与失败分支

- 本工具**不采集**数据，只检查已记录的事件；CSV 可以伪造，因此“计数”不是“相机运行”证据。
- 主机到达时间受调度与传输延迟影响；`span_fps` 高不代表相机输出稳定。
- **不同主机**的 `monotonic_ns` 即使都叫 monotonic 也不可比；V1 不支持任何跨时钟映射（映射合同直接 `unverified`/`invalid`）。
- 设备时间戳跨设备不可比，除非有独立验证的共同时间域；V1 不提供该映射。
- 时间戳接近**不**等于物理曝光同步；物理同步须用电气测量、闪光靶或运动靶另验。
- 不检查图像内容、D2C、标定或空间误差。
- 计数器复位/回绕的自动检测与解释不受支持；只能 `reject`。
- 报告格式可能随 schema 版本变化；本版本固定为 `stream-evidence/1`。

## 已知未覆盖

- 跨时钟映射（PTP 锁定证据、设备间时钟漂移估计）未实现。
- 多窗口之间的间隙不按 `max_gap_ns` 判定（合同只约束窗口内间隙与边界间隙）。
- 没有实机数据验收；所有合成用例仅证明离线计算逻辑。

同一设备时钟内时间戳倒退或重复、重复计数器及主机时间倒退会判为异常。配对保留每个事件，重复时间戳不会被集合去重；同一 host 的到达时间可以比较，即使两台设备各自的 device_clock 名称不同。该约定依赖真实 host 身份与同一启动时钟，不能伪造标签使不同主机可比。
