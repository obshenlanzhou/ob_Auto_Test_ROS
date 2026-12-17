# 独立测试脚本

English: [README.md](README.md)

该目录用于存放可单独交付给客户使用的测试脚本。这些脚本不依赖
`orbbec_camera_auto_test` 自动化测试框架，尽量只依赖 ROS、Orbbec 相机驱动工作空间
以及 Python 标准库。

## 压测日志与报告

单独交付时请复制整个脚本目录，保留同目录的 Python 辅助文件。六个按轮次运行的压测脚本
统一使用英文日志。测试结束后，监控区保留运行时间、当前轮次、成功和失败次数，
点击“查看完整报告”可查看详情。界面显示计划总轮数和短时间戳，
完整日期、UI 启动命令和退出码保存在 `ui_stdout.log`。

```text
[INFO] Cycle=7 Start launch
[PASS] Cycle=7 Duration=8.32s
[INFO] Cycle=8 Start launch
[FAIL] Cycle=8 Stage=STREAM_VERIFY Camera=camera Topic=/camera/color/image_raw Error=no frames received
[DATA] DriverFPS=30.00 PublishFPS=0.00 ReceiveFPS=0.00
[CAUSE] ROS_DRIVER | Driver received frames but no publishing activity was detected.
```

`Stage` 指向检测出异常的步骤，`CAUSE` 提示排查方向。零帧超时时，结合对应相机
DEBUG 或 INFO 日志中的帧率和 ROS 2 `device_status` 中目标话题的发布速率判断。
缺少测量值时显示 `N/A`，证据不足时显示 `UNKNOWN`。原本只告警的保存图片异常仍按告警处理。

| 压测 | 常见异常阶段 |
| --- | --- |
| Launch 重启 | 进程退出 `LAUNCH_EXIT`、话题发现 `TOPIC_DISCOVERY`、稳定性 `STREAM_VERIFY`、点云或 IMU 采集 `SENSOR_CAPTURE` |
| Launch 参数 | 启动就绪 `LAUNCH_READY`、参数 `PARAMETER_VERIFY`、话题 `TOPIC_VERIFY`、服务 `SERVICE_VERIFY` |
| 配置导入导出 | 读取配置 `CONFIG_LOAD`、导出服务 `EXPORT_SERVICE`、导出文件 `EXPORT_FILE`、参数比较 `CONFIG_COMPARE` |
| Preset | 升级命令 `PRESET_UPGRADE`、加载确认 `PRESET_VERIFY`、传感器采集 `SENSOR_CAPTURE` |
| 固件升级 | 升级命令异常 `FIRMWARE_UPDATE`、成功标志缺失或数量不符 `FIRMWARE_VERIFY` |
| 开关流 | 详见[开关流压测说明](stream_toggle_stress_test/README.zh-CN.md) |

Preset A、B 共用轮次编号，各自计入 `Total`。控制台输出保存在 `terminal.log`，
阶段统计在 `summary.md` 中，每次失败的详细信息在 `result.json` 的 `failure_details` 中。

## D2C 压测的话题选择

反复启动、Launch 参数加载、配置导入导出、Preset 升级和开关流压测按相机分别选择深度话题。
建议留空图像和点云话题，让脚本自动发现。显式指定的话题始终必检。

- 公版驱动在硬件 D2C 下仍会通过 `depth/image_raw` 发布深度图。脚本保留已发现的
  `depth/points` 和 `depth_registered/points`。若同时发现 `depth/image_unaligned`，
  脚本通过 `get_device_config` 确认仅在软件 D2C 下监控它。
- 对于通过 `get_runtime_config` 确认硬件 D2C 已停发原生深度的驱动，
  同时发现两路深度图时只监控 `depth_registered/image_raw`。自动发现跳过
  `depth/points`，保留已发布的 `depth_registered/points`。
- 软件 D2C 下，启动和配置类压测保留两路深度图。开关流自动发现对同一个
  `toggle_depth` 服务只选一路图像，优先使用 `depth/image_raw`。

驱动未提供相应配置服务时，脚本保留原有的收帧检查。某个话题收不到帧本身不会触发跳过。

## 目录结构

```text
standalone_test_scripts/
├── README.md
├── README.zh-CN.md
├── export_load_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── export_load_stress_test.py
│   ├── config/
│   └── results/                  # 运行时生成
├── preset_upgrade_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── preset_upgrade_stress_test.py
│   ├── config/
│   └── results/                  # 运行时生成
├── firmware_update_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── firmware_update_stress_test.py
│   └── results/                  # 运行时生成
├── launch_restart_stream_check/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── launch_restart_stream_check.py
│   └── results/                  # 运行时生成
├── stream_toggle_stress_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── stream_toggle_stress_test.py
│   └── results/                  # 运行时生成
├── launch_param_load_stress/
│   ├── README.md
│   ├── README.zh-CN.md
│   ├── launch_param_load_stress.py
│   ├── config/
│   └── results/                  # 运行时生成
├── image_receive_stats_test/
│   ├── README.md
│   ├── README.zh-CN.md
│   └── image_topic_receive_stats.py
```

多数压测脚本目录下的 `results/` 是测试运行时生成的结果目录，用于保存日志和结果文件。`image_receive_stats_test` 按启动参数写入指定输出目录。

## 精简打包压测结果

压测结束后，可以将一个独立压测结果目录打包为精简的 `.tar.gz`：

```bash
python3 ./package_stress_results.py \
  ./stream_toggle_stress_test/results/20260824_150213_stream_toggle_v2.3.1
```

默认在结果目录同级生成 `<结果目录名>.tar.gz`。指定输出路径：

```bash
python3 ./package_stress_results.py /path/to/result \
  --output /path/to/camera_stress_result.tar.gz
```

支持参数导入导出、固件升级、Launch 参数加载、Launch 重启出流检查、Preset 升级和开关流这 6 个独立压测脚本，均支持结束后打包和运行中失败快照；图像接收统计不支持此类轮次打包。Preset 按实际测试序号 `test_index` 选择前后各 2 次测试，与日志目录对应，不使用可能包含多个 Preset 的外层循环编号。运行中快照也兼容旧版 Preset 事件中的 `test_XXXX` 标识。Launch 参数加载同时兼容当前 `logs/test_XXXX` 和旧版 `test_XXXX` 日志目录。

打包时若有失败轮次，会收集每个失败轮次及其前后各 2 个已完成轮次，重叠窗口合并去重；没有失败时保留最后 5 轮。

UI 中运行中的独立压测也可以点击“打包”，生成单独的 `_snapshot.tar.gz`，测试继续运行。也可以在命令行生成运行中快照：

```bash
python3 ./package_stress_results.py /path/to/result \
  --snapshot --test-id stream_toggle_stress_test
```

运行中快照根据 `events.jsonl` 识别已完成轮次，不需要等待最终的 `result.json`。失败轮次需等下一轮开始后才纳入；后续不足 2 轮时仅收集已有的已完成轮次，无已结束失败轮次时会提示稍后重试。`packaging_snapshot.json` 记录实际选中的轮次。再次点击会更新快照包，不会覆盖最终结果包。

按轮次存放的日志只收集选中轮次。`events.jsonl`、终端输出以及开关流脚本的连续相机/SDK 日志属于共享日志，保留快照时已有的完整前缀，并非精确裁剪到这几个轮次。日志新增内容不会持续扩充正在生成的压缩包。

## 环境

多数会启动相机驱动的脚本支持通过命令行参数加载 ROS 和相机驱动环境：

```bash
--ros-setup /opt/ros/humble/setup.bash
--driver-setup /path/to/orbbec_camera_ws/install/setup.bash
```

`image_receive_stats_test` 是订阅端监测工具，但同样支持上述环境参数，方便统一启动。

## 通用参数与结果契约

所有公开长参数统一使用 kebab-case。循环上限统一使用 `--run-count`，运行时间上限统一
使用 `--duration`；两者同时设置时，任一上限先达到即结束。相机使用可重复的 launch
参数风格配置：

```bash
--camera name=camera_01,serial-number=SN001,usb-port=2-1
```

支持字段为 `name`、`serial-number`、`usb-port`、`device-ip`、`device-port` 和
`config-file-path`。每个字段都可以填写或不填，兼容的字段可以组合。无需显式相机配置
的脚本会使用自己的默认值。

所有脚本都支持 `--continue-on-failure`。该参数默认关闭，因此首次失败即停止测试；
开启后会记录失败，并按脚本类型继续下一轮、下一个 Preset、下一次升级或后续帧，
但最终结果和退出码仍会报告失败。

每次运行都会生成 `terminal.log`，实时保存脚本自身的标准输出和标准错误，同时保持终端正常输出。
未指定 `--results-dir` 时，默认结果目录名采用
`YYYYMMDD_HHMMSS_<测试名称>_v<工具版本>` 格式。
每次完成的运行还会生成 `result.json`、`summary.md` 和 `events.jsonl`。
`result.json` 的 `invocation` 字段记录可复现的完整命令字符串、原始参数数组和运行工作目录。
`result.json` 的状态统一为 `passed`、`failed`、`interrupted`，对应退出码分别为
`0`、`1`、`130`；命令行参数错误返回 `2`。脚本特有的日志、图片、CSV 和导出文件
统一在 `result.json` 的 `artifacts` 中列出。

## 本地 Web UI 集成

每个脚本目录包含一份由开发者维护的 `ui_manifest.json`。本地 Web UI 会发现这些清单，
自动生成基础/高级结构化表单，不提供原始参数输入框：

```text
http://127.0.0.1:8000/?workspace=standalone
```

UI 运行目录位于 `auto_test_ws/results/ui_runs/`，目录名采用
`YYYYMMDD_HHMMSS_standalone_<测试 ID>_v<工具版本>` 格式。

清单声明字段类型、默认值、风险等级和停止策略。脚本仍须保持独立：清单可以描述脚本的
CLI，但脚本本身不能导入 Web UI 包。

## 脚本索引

| 脚本目录 | 用途 | 说明 |
| --- | --- | --- |
| [launch_restart_stream_check](launch_restart_stream_check/README.zh-CN.md) | 反复重启 launch 并检查出流恢复 | 每次重启保存图像、点云和 IMU 证据 |
| [stream_toggle_stress_test](stream_toggle_stress_test/README.zh-CN.md) | 逐路或整体开关图像流并验证恢复 | on 阶段同时验证点云和 IMU，支持 ROS1/ROS2 |
| [launch_param_load_stress](launch_param_load_stress/README.zh-CN.md) | 通过 `config_file_path` 压测 launch 参数加载 | 验证参数、服务、图像、点云和 IMU |
| [export_load_stress_test](export_load_stress_test/README.zh-CN.md) | 交替导入/导出 JSON 并比较参数 | 同时固定并验证点云/IMU 基线 |
| [preset_upgrade_stress_test](preset_upgrade_stress_test/README.zh-CN.md) | 交替升级 preset 并验证出流 | 每次 preset 测试保存图像、点云和 IMU 证据 |
| [firmware_update_stress_test](firmware_update_stress_test/README.zh-CN.md) | 反复调用 `firmware_update_tool --firmware_path` 并检查成功日志 | 适合固件升级命令压测，支持按 SN 批量升级 |
| [image_receive_stats_test](image_receive_stats_test/README.zh-CN.md) | 订阅图像话题并统计接收间隔 | 适合 ROS1/ROS2 订阅端停流、卡顿和时间戳监测 |

## 新增独立脚本规范

后续新增脚本时建议遵循：

```text
每个测试脚本放在独立目录中
脚本目录内放置 README.md 和 README.zh-CN.md
需要出现在本地 Web UI 时提供 ui_manifest.json
脚本名清晰表达测试场景
不要依赖 orbbec_camera_auto_test 框架模块
需要 ROS 时支持 --ros-version、--ros-setup、--driver-setup
适用时支持统一的相机、生命周期和环境参数
支持 --continue-on-failure，且默认关闭
按统一契约写入 result.json、summary.md 和 events.jsonl
通过返回 0，失败返回 1，中断返回 130，参数错误返回 2
```
