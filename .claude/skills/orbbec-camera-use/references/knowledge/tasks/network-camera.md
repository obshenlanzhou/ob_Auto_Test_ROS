# 网口发现、IP配置与编码图像

<a id="身份与可达性"></a>

## 确认网口相机的身份与可达性 / Identify the Ethernet camera and its interface

按 [网络相机指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/net_camera.md)记录目标型号、序列号、MAC、当前IP、主机路由和供电。自动枚举与指定IP连接分开检查；确认实际返回身份，不能连接失败后使用第一台设备。端口来自该型号/版本的公开配置，样例8090不是所有协议的通用值。修改相机IP不隐含修改主机共享网卡、网关或防火墙。

需要实际采集时，按[网络枚举与序列号选机 / Discover and select the Ethernet camera](#ethernet-enumeration)核对打开的设备。使用支持网络枚举的 Python 绑定时，依次走 `context.enable_net_device_enumeration(True)` → `context.query_devices()` → `get_device_by_serial_number(target_serial)`，再核对实际连接类型和序列号。For Python Ethernet discovery, enable network enumeration, query the device list and open the assigned serial from that list. An explicit IP connection uses a separate API and can have different model support.

检查已有网络采集记录时，从原记录恢复设备身份、网口及地址，把每一份图像或录制与其对应。审查 Y16 原始负载和导出图像时，按[源布局与无损像素读回 / Check archived depth pixels against the raw source](../data-validation.md#raw-image-parity)独立核对。

For a saved Ethernet capture, use the recorded serial number, connection type and address to identify its source. Check the saved payload using its own profile, stride and depth scale. Live enumeration describes devices attached now.

网线有链路、ping成功、SDK枚举到设备和实际收到目标流是不同结果。专用相机口没有IPv4时，按该型号手册和客户现有地址规划设置同网段主机地址，先检查冲突及路由；不要直接复制示例IP。没有路由需求时不为相机口添加默认网关/DNS，也不默认关闭承载客户网络的Wi-Fi。软件链路信息不能单独判断相机实际采用PoE还是独立DC供电。

同一主机同时接有 USB 和网口相机时，先从枚举列表读取连接类型、序列号及网口地址，再打开选中的设备。按索引逐台打开来读取身份，会让正在被其他工程使用的 USB 相机提前报忙，后面的网口相机可能根本还没被检查。Python 的 `DeviceList` 提供 `get_device_connection_type_by_index`、`get_device_serial_number_by_index` 和 `get_device_ip_address_by_index`。只对网口条目读取 IP，打开目标后再核对身份并取帧。见 [Python DeviceList 绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp) 和 [C++ DeviceList 接口](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)。

On a host with both USB and Ethernet cameras, read transport and serial from the device list, then open the selected camera. Opening every device during discovery can stop the search at a busy USB camera. Read the IP address from the Ethernet entry and confirm the identity after opening it.

<a id="python-read-network-ip"></a>

### 从 Python DeviceInfo 读取网口相机 IP / Read a network camera IP from Python DeviceInfo

对已按序列号打开的目标网口相机，先调用 `device.get_device_info()`，再用 `device_info.get_device_ip_address()` 读取网络设备的 IP。用同一个 `DeviceInfo` 核对序列号和连接类型。若安装版没有这个方法，核对实际加载的 `pyorbbecsdk` 以及 `pyorbbecsdk2` 发行版本。仅查询已发现设备且不需要打开时，用设备列表按索引读取。早期讨论里的 Viewer 建议针对修改地址，后续答复确认 Python 已支持读取网络地址。

For an already-open Ethernet device, use `device.get_device_info().get_device_ip_address()` and verify the transport and serial from the same object. Use the device list to read a discovered Ethernet address without opening the camera. If the method is missing, check the binding actually loaded by the active Python interpreter. [固定 Python 绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp) · [从 Python 读取网口 IP 的上游讨论](https://github.com/orbbec/pyorbbecsdk/issues/97)

<a id="windows-ethernet-no-frames"></a>
### Windows 能发现 335Le，但取流为零帧 / Ethernet discovery succeeds but no frames arrive

适用于 Windows 上经实际网口连入的相机。当 SDK 已读回目标身份、配置档位并成功启动，但在首帧等待内收到零帧时，按实际数据接收链路排查。验证同一相机的网口 IP、连接类型与路由，确认专口同网段地址处于 `Preferred`，再检查负责收流的程序和该网卡的有效入站 UDP 策略。

1. 保存原程序在同一序列号、档位和等待时长下的收帧结果。确认**实际收包进程的 Windows 映像路径**。从收流进程本身读出 PID 与映像路径，或按实际采集 PID 用 `Get-Process -Id <PID>` 查 `Path`。对 Python 可通过与采集相同的启动路径执行下方探针。虚拟环境的 `Scripts\python.exe` 和 `sys.executable` 可能只指向启动器，规则要绑定 Windows 报告的实际映像。
2. 在已有主机配置授权内，针对当前网卡的有效配置文件创建临时入站 UDP 允许规则，将 `-Program` 绑定到实际映像，`-RemoteAddress` 限定相机 IP，`-InterfaceAlias` 限定专用网卡。可用当前本机相机网段地址进一步限定 `-LocalAddress`。从 `ActiveStore` 读回规则及其程序、接口、地址和协议过滤条件，核对实际生效的配置文件。规则的管理权限和已有域策略仍按工位环境处理。[Windows 防火墙规则参数](https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule)
3. 保持同一 SDK、程序、相机、档位和启动方式，只更改这条规则后重复收帧，保存并读回任务要求的有效负载。结束时按规则名称移除本轮创建的临时规则和临时地址，保留防火墙启用及原默认路由。需要确认因果时，在地址和其他条件仍相同的情况下撤销该规则并对照重试。若仍无帧，先比对规则实际生效范围与接收进程，再检查目标网卡是否收到相机的数据 UDP、SDK 是否收到并交付帧。已收到帧但写盘报错时转到[独立的保存故障流程](../data-validation.md#capture-write-failure)。未做授权对照时，按已核实阶段记录并说明缺失的验证条件。

用项目启动采集时的同一个解释器路径执行，`$capturePython` 是该路径：

```powershell
& $capturePython -c 'import ctypes; b = ctypes.create_unicode_buffer(32768); n = ctypes.windll.kernel32.GetModuleFileNameW(None, b, len(b)); assert 0 < n < len(b); print(b.value)'
```

On Windows, when Ethernet discovery and stream start succeed but the first frame times out, resolve the receiving process's Windows image path. A virtual-environment launcher path can differ from the process image. Under existing authorization, add a temporary inbound UDP rule scoped to that image, the camera IP, interface and active profile. Read it back from ActiveStore, repeat the same capture, and verify the real payload. Remove the temporary rule and address used for diagnosis. If the result is unchanged, verify the firewall match and follow the incoming UDP data from the NIC to the SDK.

<a id="ethernet-enumeration"></a>

### 自动发现网口相机并按序列号打开 / Discover Ethernet cameras and open one by serial number

客户允许按已知设备身份选择时，保留原网络配置，在其现有发现流程中启用网络枚举，再按序列号匹配：

| 路线 | 入口与检查 |
| --- | --- |
| C++ | `Context::enableNetDeviceEnumeration(true)` → `queryDeviceList()` → `DeviceList::getDeviceBySN`，打开后再核对DeviceInfo |
| Python | `context.enable_net_device_enumeration(True)` → `context.query_devices()` → `get_device_by_serial_number(target_serial)`；读取`get_serial_number()`、`get_connection_type()`和`get_device_ip_address()`核对目标 |
| ROS 2固定wrapper | 在实际存在这些参数的型号launch中设置`enumerate_net_device:=true`与目标`serial_number`，让`net_device_ip`保持空值，避免遗留IP选择条件；核对节点实际参数、设备身份和真实消息 |

API依据本地[Context.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Context.hpp)、[Python Context](../../upstream/pyorbbecsdk/src/pyorbbecsdk/context.cpp)、[Device绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)及[ROS选机实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp)。枚举到设备仍可能因不同子网而无法连接；超时、未发现或身份不符时保持失败，不退回第一台。重连后使用新列表重新核对SN/IP/Ethernet身份。若客户要求仅按IP、跨子网或禁止发现广播，这条替代路径并不满足原约束，需匹配版本的明确支持方案。

### 335Le直接IP打开受限时的枚举路径

如果`createNetDevice`/`create_net_device`返回`G335Le device detected but not supported`，先核对实际SDK和调用入口。固定[SDK实现85e94c4的queryNetDevice](https://github.com/orbbec/OrbbecSDK_v2/blob/85e94c4ee4032817df2e33228dbd7f51517d3d4e/src/device/devicemanager/NetDeviceEnumerator.cpp)明确在这个直接IP分支拒绝G335Le设备族；这不等于同一设备不能通过Ethernet枚举使用，也不由此推断所有新版本仍有该限制。不要靠改端口、刷固件或换网线反复试探这个已识别分支。

若任务允许自动发现，按[网络枚举步骤](#ethernet-enumeration)打开并核对同一设备。If discovery is permitted, enumerate again and verify the opened device by serial.

## DHCP、持久IP与Force IP

多机部署只使用既有地址时不需要先执行本节的改IP操作，直接按下文核对身份、命名空间和数据。

使用独立 [ip_config_tool](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/network_config_tools.md)，先读 `ros2 run orbbec_camera ip_config_tool -- --help`；它不要求相机节点正在运行。

- `set_ip --current_ip ...`配合 `--enable_dhcp`和 `--enable_persistent_ip`写入设备配置。静态地址还需 `--new_ip`、`--mask`、`--gateway`；先保存原值、核对地址冲突及更改后的管理路径。DHCP和持久IP同时开启要求支持IP配置V2，不能在未知固件上假设可用。
- `force_ip --force_ip_mac ...`按目标MAC临时设置地址；重启/断电后不保证保留，不能称作持久配置完成。
- `set_dhcp_timeout --current_ip ... --timeout ...`以秒为单位；超时不等于设备坏，记录DHCP服务器/链路条件。

每步后用目标身份重新连接、读取实际地址/开关和真实流；持久配置需在明确允许的重启后再次读回，Force IP则记录其临时性。主机侧可达但身份不匹配时停止，不继续写入。固定教程把LLA开关限定到335Le固件1.7.05及435Le固件1.3.17以上，其他型号/版本按其公开支持性确认。

## 多机命名空间与客户消费者

先建立本次目标的逻辑名称、序列号/UID及适用的MAC/IP对应表，再按[ROS启动配置](ros-launch-configuration.md)或SDK明确身份接口逐台配置。逻辑名称与地址都来自任务输入，不能把官方多机示例的固定地址直接用于客户网络；没有改址需求时保持相机及共享网卡配置。

每个实例打开后读取实际身份，确认逻辑名称没有指向同一台错误设备。分别核对图像/CameraInfo/IMU/点云所需话题、frame_id和TF；命名空间隔离了话题并不保证帧名或物理相机也不同。记录实际发布端与连接映射，不能用“两组topic存在”代替两台设备已取到数据。

让客户各自的数据消费者获得正确相机的完整所需流，按任务要求记录配置、有效负载和时间。新相机加入或重连后复核映射，旧缓存不当作新设备数据。吞吐、物理同步与跨机空间外参仍按[多机合同](multi-camera.md)单独处理，不从网络可达或同时收到消息推导。

## H.264/MJPG解码

[Python网络样例](../../upstream/pyorbbecsdk/examples/beginner/08_net_device.py)依赖PyAV、OpenCV、pygame及随例程的utils；独立工程须交付所需辅助函数或改为公开API。按实际profile选择对应解码器，并核对解码后宽高、颜色顺序和时间信息，压缩字节数不能用width×height计算。

样例的profile查找失败会退回默认值，且未知编码分支会选hevc；这些不能直接作为明确请求的验收逻辑。应用应拒绝未约定的profile/编码，或明确报告回退后的实际结果。335Le/435Le示例选择MJPG不证明这些设备支持任意H.264配置。对于帧间编码，不能以覆盖latest压缩数据的策略保证完整解码；先保持解码所需的输入顺序，再决定是否丢弃显示帧，并分别记录压缩输入、解码输出和显示丢弃数量。
