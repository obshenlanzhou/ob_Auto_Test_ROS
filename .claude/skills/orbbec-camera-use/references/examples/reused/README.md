# 参考起点与验收工具

这些代码按具体用途保留，优先复用官方API和示例，不为每项相机能力新写完整程序。C++/Python提供少量工程起点；ROS订阅与LeRobot验证属于验收工具；RGB-D插件属于特定框架适配。输入设备与运行环境必须明确指定，示例的离线检查不等于硬件验收。文件哈希与技术变更见示例清单。

SDK依赖按[来源选择](../../knowledge/tasks/environment.md#sdk-source-selection)取自客户工程、本地完整源码/安装树或匹配的官方发行物；下面的CMake路径和Python解释器指向该实际依赖，不指向Skill的`upstream/`快照或检索环境。

| 路径 | 用途 | 前置条件 |
|---|---|---|
| [python/sdk_capture.py](python/sdk_capture.py) | Python 枚举→按序列号选设备→原始流采集或独立点云调用，保存负载/比例/内参 | `pyorbbecsdk`、numpy、Pillow |
| [cpp/](cpp/capture_main.cpp)（[CMakeLists](cpp/CMakeLists.txt)） | 同目标 C++17/CMake 工程（四路视频+IMU、RGB 点云） | OrbbecSDK 开发库（须含 `libobsensor/h/Export.h`）、nlohmann-json |
| [usb-sync-primary](usb-sync-primary/main.cpp) | 逐台单发并依据有效深度帧识别 USB 星形 Hub 的 Primary In | C++17、Orbbec SDK、匹配的星形接线及可独占的目标相机，见[主机识别](../../knowledge/tasks/sync-hub.md#identify-primary-in-camera) |
| [ros2/subscribe_evidence.py](ros2/subscribe_evidence.py) | 只订阅显式 `--namespace`/`--topic` 范围内的 Image/IMU/CameraInfo/PointCloud2；`--include-tf` 才记录 TF；保存计数、时间戳、原始 payload、PLY | ROS 2 + rclpy、numpy |
| [lerobot/validate_opencv.py](lerobot/validate_opencv.py) | LeRobot `OpenCVCamera` 原生 RGB 路径：sysfs 序列号核对、同步/异步/latest、断开重连 | LeRobot 0.6.1（已有检查版本；其他版本未验证）、numpy、Pillow（仅 RGB） |

输入要求（每个程序不同）：

- `python/sdk_capture.py`：必须 `--serial` + `--out`；无默认设备。
- `cpp/capture_main.cpp`：命令行 `SERIAL OUT [SECONDS] [group|single|groups|pointcloud]`。
- `ros2/subscribe_evidence.py`：**不**需要设备；必须至少一个 `--namespace /cam1` 或 `--topic /cam1/color/image_raw`，拒绝根命名空间；不会订阅范围外（含共享机器上其他相机）的话题。
- `lerobot/validate_opencv.py`：必须 `--device /dev/videoN`（仅数字 N）+ `--serial` + `--out`；`--width/--height/--fps` 可调，默认 640×480@30 只是示例请求值，**不**代表自动选择了合法 profile。

无参数/`--help`/非法参数在导入相机库或初始化 ROS 之前结束，不访问设备。程序**不做**保存后的独立回读；回读需外部执行（见 [capture](../../knowledge/tasks/capture.md)）。运行任务指南见 [knowledge/tasks](../../knowledge/tasks/README.md)。

C++/Python原始流路径以收到/有效/无效分别计数，`count`与`valid_count`表示已验证负载。紧排RGB、Y16、Y8逐帧检查非空及字节数，IMU逐帧检查XYZ有限；其他格式或带行填充的输入需按实际布局适配，`layout_not_validated`表示参考代码尚未验证该布局。每组从启动完成起最多等待请求秒数加15秒，直到各流有效帧的首末主机单调时间跨度达到请求值；未达标、启动或停止失败不能报成功。`rate_hz`为有效帧间隔数除以该跨度，SDK原始时间戳另存，不因零值或重复值直接丢弃有效负载。Python另需取得第10个有效样本以保存代表文件。

标定按所选profile导出视频畸变模型及全部系数、完整ACCEL/GYRO内参。C++保留旧`distortion`系数数组，新增`distortion_model`和具名`distortion_parameters`；模型为对应SDK枚举数值。Python模型保存枚举名称。字段含义见[标定](../../knowledge/tasks/calibration.md)与[IMU](../../knowledge/tasks/imu.md)，不填造缺失值。

## 离线检查

```bash
python3 -m py_compile examples/reused/python/sdk_capture.py examples/reused/ros2/subscribe_evidence.py examples/reused/lerobot/validate_opencv.py
python3 examples/reused/python/sdk_capture.py --help        # 只打印用法
cmake -S examples/reused/cpp -B /tmp/reused-build -DOrbbecSDK_DIR=/path/to/directory-containing-OrbbecSDKConfig.cmake
cmake --build /tmp/reused-build
/tmp/reused-build/gemini_capture --help # 参数解析后即退出，无设备调用
python3 runtime/verify_data.py --help                     # 包内独立数据读回工具
```

Export.h由上游CMake GenerateExportHeader生成并安装，不在固定commit源码中。主Agent已经用SDK 2.10.6开发安装包完成配置、编译链接和--help；没有执行设备路径。Python使用--pointcloud-only、C++使用pointcloud模式单独做点云，避免默认先采流再新开Pipeline。ROS检查器另有完整假ROS collect正反例，见根目录tests/test_ros_evidence.py。

上述首次构建记录与后续回归分开：当前统计/标定修正已在Ubuntu、SDK 2.10.6的一台Gemini335上分别运行C++/Python短时分组采集，四路视频和两路IMU各取得至少2秒有效负载，保存字节、计数/时长、标定字段及释放状态独立检查通过。这不是完整开发者任务、新版Windows验收或效率对照。仓库源码树中的离线回归命令如下；测试文件不随客户包交付。C++检查依赖实际SDK开发包编译链接，但不创建Context或打开相机。

```bash
python3 -m unittest discover -s tests -p test_reference_capture.py
cmake -S tests/reference_capture -B /tmp/reference-tests -DOrbbecSDK_DIR=/path/to/directory-containing-OrbbecSDKConfig.cmake
cmake --build /tmp/reference-tests
ctest --test-dir /tmp/reference-tests --output-on-failure
```


完整能力按Agent对客户指令的工程适配结果验收，不能用运行本目录程序代替客户工程修改。已有官方实现先按固定版本引用；容易混淆的用法优先写短片段。新增自编程序须说明官方实现的具体缺口、用途、依赖及维护责任，并进入交付清单；目录里新增文件不会自动进入客户包。

LeRobot RGB-D 插件的 `find_cameras()` 只读 `DeviceList` 的序列号、型号和接口元信息，不打开相机；USB 的 `ip_address` 返回空字符串且不调用 IP 查询。连接时先按序列号、型号、接口与以太网 IP 筛选，再仅打开匹配项并重新核对身份，避免发现网口相机时打开共享机器上正在取流的无关 USB 相机。通用 C++/Python 采集例子均直接按显式序列号打开设备。
