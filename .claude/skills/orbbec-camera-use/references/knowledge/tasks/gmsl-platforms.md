# ADLINK、Thor、Orin 32GB 的 GMSL 板级适配 / GMSL carrier bring-up

先用[通用适配流程](gmsl-adaptation.md)锁定相机、载板型号与 REV、解串器、目标 BSP、运行内核和启动设备树。这些平台实例用于选择检查点。客户现场仍须按各自板卡和已安装版本读回证据。

| 平台实例 | 首先区分 | 验收范围 |
|---|---|---|
| ADLINK RQX-59G | 厂商 BSP、I/O 板、FPGA 与 I²C 控制路径 | R36.4.0 厂商内核有 335Lg 单机取流记录。不同厂商 BSP 分别构建和实测。 |
| Jetson AGX Thor，D331-F8G11 | Thor 载板基线、MAX96712 路由、驱动框架 | R39.2.1 上已有双机四路在对应驱动下的实帧记录。重新构建或换 BSP 后分别复核。 |
| Jetson AGX Orin 32GB，P3737 + FG96-8CH | 当前启动项 FDT、MAX9296 mux、端口到 CSI/VC | R39.2.0 / `6.8.12-1021-tegra` 的 CAM3 有清空重装和普通重启两轮双目验收。其余端口只有布局资料，须逐口实测。 |

<a id="gmsl-adlink-rqx"></a>

## ADLINK RQX-59G

1. 查实际料号、I/O 板及厂商 BSP 版本。比对 `/etc/nv_tegra_release`、`uname -r`、`/lib/modules/$(uname -r)/build` 与设备树 `compatible`。按厂商内核配置、Kbuild 和符号表选择[模块构建基线](gmsl-adaptation.md#gmsl-port-overlay)。在记录的 R36.4.0 / `5.15.148-rqx590.rel-1v4.1.2` 实例中，以 Orbbec 6.2 的 1.2.16 源码作为参考，再对厂商媒体接口和依赖做移植。将厂商发布页上的安装包与现场料号逐一对应。 [ADLINK BSP 下载](https://www.adlinktech.com/Products/DownloadSoftware.aspx?MainCategory=ROS2-Solution.aspx&kind=BS&lang=en&pdNo=2027)
2. 用厂商发布的板型识别工具或载板资料确认 I/O 板和 FPGA 控制路径。根据实际 `/sys/bus/i2c/devices` 反查逻辑总线、mux 和控制者，核对 PoC、reset 与 sync 的所有者和极性。对共用解串器的每条链路分别记录 serializer、相机本地地址和主机侧 alias、CSI datatype 和 VC。混接不同相机时，先分别验证每路，再验证其他已工作的链路。公开 DTS 生成器可以帮助定位控制和路由字段，参数按客户板卡资料填。 [ADLINK 已发布软件](https://github.com/Adlink-ROS/rqx-release-sw) · [ADLINK 固定版 DTS 参考](https://github.com/Adlink-ROS/tier4_automotive_hdr_camera/blob/d17498778c7bf0993358583929450a289a6b6d9c/drivers/src/make_overlay_dts_roscube-orin-r364.py) · [Linux I²C sysfs](https://docs.kernel.org/i2c/i2c-sysfs.html)
3. 保持原厂可回退启动项，重启后确认实际 DT 节点、SerDes 绑定和链路。逐台取真实帧，再验证停流和重开。如果重开时出现 VI/SMMU 错误，记录首个错误、受影响链路和缓冲区分配、映射、释放顺序。将普通停流重开与内核模块热卸载分开验收。 [GMSL 运行故障定位](gmsl-adaptation.md)

Match the RQX part number, I/O board and vendor kernel. Resolve FPGA-controlled power, reset and bus ownership from the vendor inputs. Build against the vendor configuration and check ABI before installing. Verify each link and an ordinary stop/start cycle separately.

<a id="gmsl-thor-carrier"></a>

## Jetson AGX Thor

1. 锁定模块、载板、外接解串器和完整 L4T 修订。已有 Tegra V4L2 驱动时核对该驱动和 Tegra264 设备树。已交付 SIPL/UDDF 驱动时用对应版本的拓扑和驱动发现机制。SIPL JSON、驱动接口与旧版 V4L2 overlay 分别针对各自运行路径。 [NVIDIA 相机开发支持矩阵](https://docs.nvidia.com/jetson/archives/r39.2.2/DeveloperGuide/SD/CameraDevelopment/CameraDevelopmentSupportMatrix.html) · [Thor GMSL 参考拓扑](https://docs.nvidia.com/jetson/archives/r39.2.1/DeveloperGuide/SD/CameraDevelopment/ArgusFramework/JetsonVirtualChannelWithGmslCameraFramework.html) · [R39.2.1 SIPL 拓扑说明](https://docs.nvidia.com/jetson/archives/r39.2.1/DeveloperGuide/SD/CameraDevelopment/SIPLFramework/Introduction-to-SIPL.html)
2. D331-F8G11 / MAX96712 实例中，从对应板级输入核对 MIPI 速率与 lane 数、每路 CSI brick、源和输出 VC、I²C 地址与电源/复位。用目标 BSP 的设备树合并结果与重启后的 live DT 比对。端点互相引用而仍然无帧时，检查运行驱动实际选择的解串器输出是否接到设备树指定的 Thor CSI 口，并把 CSI/VI 错误端口与本轮测试链路对应。确认单路通后，再验证同一解串器或共享 PHY 的 peer 链路。在一个端口停流或重开时，观察另一端口持续出帧、序列连续性和错误计数。
3. 有节点后仍要用每路真实载荷确认工作状态。记录请求及实际 data type、尺寸、步长、`bytesused` 与错误缓冲。R39.2.1 的双机四路结果适用于当次 D331 配置、相机及驱动版本。变更载板或合并驱动修订后重新验证。

Keep the Thor carrier routing and choose the framework actually used by the installed driver. Compare the active DT or SIPL topology with the carrier wiring. Check frames on each mapped link and verify that stopping a link leaves its shared-PHY peer running.

<a id="gmsl-orin32-carrier"></a>

## Jetson AGX Orin 32GB

1. 从 live DT 和实际硬件识别模块、载板与外接板。32GB 容量只用于描述模块。P3737 + FG96-8CH 实例中，通过 sysfs 确认 TCA9546 的实际 mux 分支和各 MAX9296 的连接，再按连接器确定 CAM 口与 CSI/VC 映射。相机节点按本轮设备及链路绑定定位。 [NVIDIA Orin GMSL/VC 参考](https://docs.nvidia.com/jetson/archives/r36.4.3/DeveloperGuide/SD/CameraDevelopment/JetsonVirtualChannelWithGmslCameraFramework.html) · [Linux I²C sysfs](https://docs.kernel.org/i2c/i2c-sysfs.html)
2. 预检活动启动项、基础 DTB 和兼容字符串。如果厂商使用 extlinux 且原项没有 `FDT`，先查本机 BSP 的实际启动树，再在独立的可回退启动项引用已验证的 DTB 和 overlay。预演合并并核对目标 compatible。重启后读回实际加载模块、live DT 的节点和解串器绑定，核对驱动和 overlay 是否共同生效。 [本地候选部署、启动和恢复](gmsl-deployment.md#local-candidate)
3. 先确认每个物理口的相机身份，再做真实帧、停止重开和普通重启后的验收。保存每路帧与读回结果。CAM3 实机证据与 CAM0–CAM7 的离线布局检查分别记录，部署需求中的其他端口以现场逐口实测为准。 [逐台身份与取流](gmsl-capture.md#gmsl-select-by-serial)

<a id="fg96-8ch-port-map"></a>

### FG96-8CH 的设备树路由 / FG96-8CH device-tree routes

下表来自公版 G300 v1.2.21 的 JetPack 7.2 标准 FG96 overlay，MIPI 仓库固定提交 `931a2d2414a0ac1afc959c6b125b2208c153d235`。CAM0–CAM7 在表中指 DTS 的 `orbbec_cam_num` 0–7。用实际载板丝印、线束和生效的设备树确认物理连接器与逻辑编号的关系。四颗 MAX9296 都使用 7 位地址 `0x48`，经 `tca9546@70` 分支区分。Linux 分配的 I²C 总线和视频节点编号以目标读回为准。VC 列依次为深度、RGB、左 IR、右 IR 的目的虚拟通道。[标准 overlay 起点](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch#L9279) · [MAX9296A 参考接线](gmsl-hardware.md)

| 逻辑相机 / Logical camera | TCA9546 分支 / Mux | MAX9296 / Link | Sensor 与 NVCSI 的 `port-index` | VI 的 `port-index` | 深度 / RGB / 左 IR / 右 IR VC |
| --- | --- | --- | --- | --- | --- |
| CAM0 | `i2c@0` | `dser0` / A | 0 | 0 | 0 / 1 / 2 / 3 |
| CAM1 | `i2c@0` | `dser0` / B | 0 | 0 | 3 / 2 / 1 / 0 |
| CAM2 | `i2c@1` | `dser1` / A | 2 | 2 | 0 / 1 / 2 / 3 |
| CAM3 | `i2c@1` | `dser1` / B | 2 | 2 | 3 / 2 / 1 / 0 |
| CAM4 | `i2c@2` | `dser2` / A | 4 | 4 | 0 / 1 / 2 / 3 |
| CAM5 | `i2c@2` | `dser2` / B | 4 | 4 | 3 / 2 / 1 / 0 |
| CAM6 | `i2c@3` | `dser3` / A | 6 | 5 | 0 / 1 / 2 / 3 |
| CAM7 | `i2c@3` | `dser3` / B | 6 | 5 | 3 / 2 / 1 / 0 |

固定补丁中 CAM6/7 的 Sensor、NVCSI 与 VI 字段如表所示。检查目标 live DT 的端点引用及生效值，再用实际帧确认链路。P3737 + FG96-8CH / R39.2.0 / `6.8.12-1021-tegra` 的既有实机回执只覆盖 CAM3 的双目实帧、重装与普通重启。其余物理端口和并发组合分别记录测试结果。[VI 源字段](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch#L9597) · [NVCSI 源字段](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch#L10677)

The table describes the pinned device tree. Match a physical connector to the live mux branch, MAX9296 link and CSI/VI endpoints on the actual carrier, then verify payload from the requested streams. The prior reinstall and reboot checks captured real frames on CAM3. For GMSL timestamp analysis, first identify which SDK tool is in use. [Historical MIPI Tracker and current SDK tool](sdk-tools.md#mipi-aarch64-timestamp-tracker)

Identify the actual carrier and adapter from the board markings and the live device tree. The memory size identifies only one module characteristic. Resolve mux buses dynamically. Check the active boot entry and the applied device tree after reboot. Validate the ports actually requested on the installed carrier.
