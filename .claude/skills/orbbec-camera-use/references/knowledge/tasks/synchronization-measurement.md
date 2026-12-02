# Synchronization measurement / 同步取证与误差测量

Use with [multi-camera setup](multi-camera.md) and [Action Commands](action-command.md). This is a measurement procedure, not a camera performance specification. Select actual diagnostics, instruments and limits for the camera/firmware/host combination. Answer in the customer's language.

## Define the measurement before collection

| Claim | Required observation | Result scope |
| --- | --- | --- |
| PTP configuration | Supported property and per-device readback | Enable/configuration only |
| Clock synchronization | Identified clocks, actual status/offset evidence, common reference and observation window | Those clocks and their time scale |
| Trigger synchronization | Same identified trigger event measured on the selected pins | Trigger edges at the probe locations |
| Exposure synchronization | Independent observation with a justified relation to sensor exposure | Measured sensor/stream/row and exposure phase |
| Software timestamp pairing | Declared clock domain, association and missing/duplicate counts | Timestamp consistency |

Specify exposure start, midpoint, end, or a defined overlap requirement. For rolling shutter, specify the row/ROI and row timing; a whole-image timestamp does not define every row's exposure. Treat color and depth separately when both are required. Preserve the target profiles, exposure/AE settings and aggregation behavior.

Save `sync-measurement-plan.json` before collection with these fields. This is a task record, **not** the `stream-evidence/1` schema accepted by `verify_streams.py`.

| Fields | Required content |
| --- | --- |
| `devices`, `profiles`, `software`, `topology` | Identities, interfaces, versions, streams, complete configuration |
| `claim`, `event_definition`, `reference` | Clock/trigger/exposure claim; event phase, edge polarity or image feature; reference clock/channel/target identity |
| `clock_evidence_source`, `clock_mapping` | Actual API/tool and meaning; source/sink clocks, units, epoch/time scale, validity interval, offset/drift method and uncertainty |
| `method`, `source_condition`, `instrument` | Electrical/optical method; applicable manual/pin/diagram; instrument/settings, channel/probe calibration and resolution |
| `window`, `association`, `missing_policy` | Warm-up and measured duration, minimum samples, independent event IDs, duplicates/unmatched/missed events and denominators |
| `metric`, `limit`, `uncertainty_rule` | Pairwise/reference-relative error, ns/us units, max/percentile convention, target threshold and decision rule |
| `raw_artifacts`, `configuration_restore` | Original waveforms/images/clock logs, event-to-frame map, scripts/settings and saved configuration |

Unknown event meanings, unavailable diagnostics and unspecified thresholds remain explicit. Preserve available observations without inventing a universal precision limit.

## Clock evidence

The pinned [SDK header](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h) declares `OB_DEVICE_PTP_CLOCK_SYNC_ENABLE_BOOL`; the [Python binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp) exports the same name. ROS [get/set PTP callbacks](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp) read/write this boolean. Success or `true` does not provide lock state, clock identity or offset.

Identify the target's documented diagnostics and record the exact API/tool, version, clock/port identity, domain/profile, reference, sample time and raw response throughout the window. If only the enable property is available, record `clock_status_evidence=unavailable`; host diagnostics cannot fill missing camera state. This is not a claim that every SDK/version lacks other interfaces.

`OB_STRUCT_DEVICE_TIME=1037` and generic C/C++ structured-data accessors exist, but the delivered public headers do not establish this payload's layout, units or PTP relationship. Do not guess an unpacking format or label a single device-time read as PTP offset.

### Camera firmware logs and host setup

For the pinned ROS wrapper, [Gemini330 launch arguments](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_330_series.launch.py) expose `enable_ptp_config`, `enable_heartbeat` and `enable_firmware_log` separately. The [node implementation](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp) applies the firmware-log switch through `enableFirmwareLog`; heartbeat alone is not an explicit request to enable firmware logging. Follow [configuration precedence](ros-launch-configuration.md) and the actual model's support conditions. Add the log switch to the customer's existing launch configuration when collecting diagnostics, preserve the original values, and restore them afterward. Do not start a second camera node just to inspect logs.

Save firmware logs with camera identity, firmware/SDK versions and collection window. If they contain PTP delay/offset fields, retain the raw records and establish their clock/reference, units, sign and filtering semantics before evaluating them. A log-enable acknowledgement is not a lock indication, and an offset field is not automatically a stable, documented clock-status API. Missing fields remain missing evidence; firmware diagnostics do not prove exposure synchronization.

For Linux host preparation, check `ethtool -T <interface>` for timestamp capabilities. `ethtool -K ... rx on tx on` controls offload features, not PTP hardware timestamp selection. See the ethtool manual (checked 2026-11-13). Use the selected driver/runtime's timestamp configuration path.

LinuxPTP `-H` selects hardware timestamps and `-S` software timestamps; this choice does not establish whether PHC and system clocks share a source. `-2` selects Ethernet transport; it is not a precision setting. Match transport, delay mechanism and domain to the device/network. A configuration file must be selected with `-f`; editing an unused file changes nothing. See [ptp4l options](https://www.linuxptp.org/documentation/ptp4l/) (checked 2026-11-13). Inspect existing clock services and topology before changing them; do not change the system date merely to identify clock relationships or infer universal clock wiring from the host model.

For an **existing LinuxPTP host installation**, inspect its local daemon using GET requests. Set `OB_PTP_SERVER_SOCKET`, `OB_PMC_CLIENT_SOCKET` (a unique writable client socket path) and `OB_PTP_DOMAIN` from the actual environment. Preserve any required authentication and transport-specific configuration.

```bash
pmc -u -b 0 -s "$OB_PTP_SERVER_SOCKET" -i "$OB_PMC_CLIENT_SOCKET" \
  -d "$OB_PTP_DOMAIN" \
  'GET DEFAULT_DATA_SET' 'GET CURRENT_DATA_SET' 'GET PARENT_DATA_SET' \
  'GET PORT_DATA_SET' 'GET TIME_PROPERTIES_DATA_SET'
```

Save response identities, sample times and errors. These requests inspect the addressed **local daemon**, not every camera. Flags and IDs follow the [LinuxPTP pmc manual](https://www.linuxptp.org/documentation/pmc/) (checked 2026-11-12); confirm the installed version. Other OS/time implementations need their own documented diagnostics.

Scheduled Actions based on host `system_clock` additionally require its relationship to device time. LinuxPTP distinguishes NIC PHC and system clocks; `phc2sys` can synchronize them and account for time-scale differences. Read actual existing service configuration/logs to establish direction, offset, discontinuities and epoch handling. Starting a clock-adjusting process is not read-only diagnosis; do not assume a fixed UTC/PTP offset. See [phc2sys](https://www.linuxptp.org/documentation/phc2sys/) (checked 2026-11-12). One close timestamp cannot establish a mapping valid for the whole run.

## Independent physical measurement

### Electrical path

1. Identify probe points using the exact model's wiring diagram, orientation, levels and loading constraints. A sync input measures trigger arrival. An output represents exposure only when its documented or independently calibrated meaning establishes that relation.
2. Acquire relevant channels against a common timebase. Independently establish channel/probe/cable delays; record threshold, slope, sample rate, bandwidth, channel skew and uncertainty. Separate instruments require a justified common reference.
3. Preserve unaveraged waveforms over the declared window, including missed/duplicate/malformed pulses. Assign independent event IDs and fix the edge-detection rule. Do not subtract the measurement set's mean or adjust thresholds afterward merely to pass.
4. Associate events with the requested sensor/frame sequence. If only trigger edges are observed, report trigger skew. Exposure claims require an established input-to-exposure relation and its uncertainty, or a separate optical observation.

### Optical path

1. Put a common independently timed event, such as a coded flashing target, in the required views. Fix exposure, gain, ROI and detection rule. Include illumination timing, detection and row/ROI effects in the uncertainty; avoid saturation or invisible events.
2. Preserve original images, frame IDs and the independent event record. A flash visible in two images shows their exposure windows encountered it; it does **not** determine exposure-start separation. Tight timing claims require a calibrated temporal pattern/model or another observation resolving the chosen phase.
3. For motion targets, independently establish motion timing/geometry and the image-feature-to-time conversion. Otherwise report correspondence only. Repeating optical patterns can match different cycles; record how each physical event was identified.
4. Estimate times or bounds for the same event and sensor/row. If resolution is coarser than the requested precision, report the measurement limitation.

Time-interval measurements need an instrument/signal-path error budget; display resolution alone is insufficient. Background: [NIST, Time delay measurements: estimation of the error budget](https://www.nist.gov/publications/time-delay-measurements-estimation-error-budget). The procedure and decision rules here are task-design guidance, not a claim of traceable calibration.

## Association, statistics and decision

跨机审查触发日志或既有录制时，保留原始事件 ID、设备和流身份、帧号、时钟来源及单位。检查一次请求是否确实对应各机的新帧。缺失、重复或存在多个候选的事件分开标记，不能仅按行号或最近时间硬配。没有可辨识的共同事件时，报告无法判定的范围。

<a id="log-evidence-layers"></a>

### 日志复查分层：请求、帧、事件与候选配对 / Review logs by evidence layer

For trigger logs, recorded frames and optical measurements, use unambiguous event identity and retain unmatched observations. Keep the original timestamps and clock IDs. Flag duplicates, missing events and ambiguous matches before computing timing differences.

复查既有日志时先标层，再比较时间。按序列号和流统计已确认匹配、未匹配、重复和歧义记录，保留原始行。Label each record before comparing timestamps. Count confirmed matches, unmatched records, duplicates, and ambiguous matches per serial and stream, and retain the raw rows.

| Layer | Record examples | Establishes | Does not establish |
| --- | --- | --- | --- |
| Trigger request / status | `triggerCapture()` call or exception; Action Command `success`; sync/property readback; `/dev/camsync` write/read | A request was issued or a setting was read back. For the pinned ROS wrapper, [Action Command `success`](action-command.md) reports dispatch. | Device acceptance/ACK, a new frame, a physical edge, or exposure |
| Delivered frame | Serial + stream + frame number, device timestamp/clock, host arrival, window count | Frames actually delivered for that serial/stream in the window | Which request or event caused them, simultaneous exposure, or image correctness |
| Candidate pairing | Timestamp-window matching in `analyze_sync.py` or `verify_streams.py` | Timestamp proximity in the declared clock domain and tolerance | A verified common event; matched groups remain candidates |
| Verified event | Independent electrical/optical `event_id` mapped to frames | The same identified physical event was observed | Behavior outside the observed events, calibration, or the whole run |
| Electrical / optical evidence | Probe edge on a scope/logic analyzer; calibrated flash or motion target | A trigger edge at that probe, or that exposure encountered the optical event | Exposure start/phase without an established input-to-exposure relation or temporal model |

建议状态标签：`requested`（请求已发出/返回）、`configured`（模式或属性已读回）、`observed`（该序列号/流出现新帧）、`verified_event`（独立事件身份已核实）。后一层不能由前一层凭时间接近升级。Suggested labels are `requested`, `configured`, `observed`, and `verified_event`; a candidate time match does not become a verified event by tolerance alone.

Save observed events, including unmatched rows:

```text
event_id,device_id,stream,event_definition,time_value,time_unit,clock_id,reference_id,correction_value,uncertainty_bound,raw_artifact,raw_location,association_status
```

Preserve large timestamps as integers; subtract before unit conversion. Let `x_i(k)=t_i(k)-c_i` be the time of the **same event** `k` on device `i`, corrected only for independently established delays and expressed in a justified common domain. Record each correction's sign and calibration source.

- Reference-relative signed error: `e_i(k)=x_i(k)-x_ref(k)`. Retain the sign and requested absolute-error statistics.
- All-camera spread: `S(k)=max_i x_i(k)-min_i x_i(k)`. Use for an **any-pair** limit. The same bound relative to one reference does not imply that bound between every pair.
- Report planned/observed/paired counts and unmatched/duplicate events with explicit denominators. A good paired subset cannot erase missing events or throughput failure. Event association must not hide whole-period mispairing.
- State the percentile convention. Nearest-rank `p` uses one-based rank `ceil(p*N)` in the sorted values. Report `N`; a small sample's p99 does not establish long-term behavior. Preserve startup/relock/reset intervals separately, without silently discarding failed intervals.

Choose the decision rule beforehand. One conservative option for absolute limit `L` and a justified bound `U` on the **same metric** is `max_error+U <= L`. Unknown uncertainty, inadequate resolution or a boundary-crossing result is inconclusive under this rule; missing uncertainty is not zero. Other rules require their assumptions and task agreement.

Arithmetic example only: corrected times `[0,-3,2]` us relative to one camera give maximum reference-relative error `3` us but all-camera spread `5` us. A `4` us pairwise limit fails before uncertainty. These are not measured camera values.

## Results and missing evidence

Report configuration, clock relationship, trigger timing, exposure timing, throughput and spatial alignment separately, with event/domain, window, samples, metric, uncertainty, limit and raw evidence. Use `not_measured`, `insufficient_evidence`, `failed` or `passed` for the applicable check. A correct diagnosis of a gap does not complete a task requiring the missing result.

Insufficient examples include: enable=true without clock diagnostics; PHC lock without host-system-clock mapping for scheduled commands; timestamp matching without independent exposure observation; input edges with unknown exposure latency; or an optical method too coarse for the stated limit. The [stream checker](stream-evidence.md) retains its existing event/timestamp scope; it does not consume this plan or certify these additional outcomes.
