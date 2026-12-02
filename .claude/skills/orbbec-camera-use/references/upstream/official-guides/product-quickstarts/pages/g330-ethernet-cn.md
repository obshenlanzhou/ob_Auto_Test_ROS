# Gemini 330 Ethernet (zh)

Source: https://www.orbbec.com.cn/index/Gemini330/info.html?cate=119&id=203

Captured 2026-11-18; extracted text and diagrams, layout and tables require original verification. [Captured HTML](https://www.orbbec.com.cn/index/Gemini330/info.html?cate=119&id=203).

Gemini 335Le快速入门指南
Gemini 335Le包装清单
[Image 1](<https://www.orbbec.com.cn/uploads/20250320/e691b49d02a8db0e3f3aaa4766f89a3e.png>)
连接ORBBEC相机
A.使用PoE (以太网供电) 连接摄像机。
将相机固定在三脚架上，如下面的步骤1所示。
准备一个带PoE供电的交换机或在PoE电源，通过以太网（M12）数据线给相机供电。
取下相机的M12接口保护盖，并将数据线M12 X-coded接口连接到相机上的M12接口。
将数据线的RJ45端插入PoE交换机。
使用标准RJ45以太网线（CAT6A）将主机连接到PoE交换机 (用于PC端连接可以使用不支持PoE的端口)。
[Image 2](<https://www.orbbec.com.cn/uploads/20250320/67dbadc481f59.png>)
配置方案
硬件要求 -
产品盒装自带
硬件要求 -
需用户自行准备
PoE供电 + Host自带网口
1. Gemini 335Le相机
2. Gemini 335Le数据线（2米）
1. PoE Switch或PoE Injector （需满足IEEE 802.3af/at），参考购买链接：
千兆单口 PoE供电器模块
请注意：根据您选择的PoE Switch/PoE Injector，可能需要为其配备电源线。请确保所选的线缆符合您所在地区的电源标准。
2. 千兆网线
2.1 10m及以内连接建议满足Cat5e及以上T568B to T568B标准或T568A to T568A标准；
2.2 10m及以上连接建议满足Cat6及以上T568B to T568B标准或T568A to T568A标准
PoE供电 + Host无网口
在“自带网口”的配置基础上，增加USB转千兆以太网适配器，需用户自行准备
B.使用直流电源连接相机。
将相机固定在三脚架上，如下面的步骤1所示。
取下相机的M12接口保护盖，并将数据线M12 X-coded接口连接到相机上的M12接口。
取下相机的M8接口保护盖，并将电源线连接到相机上的M8接口。
使用红色标记的 “POWER IN 9-24V” 引脚和黑色标记的 “POWER GND” 引脚连接9-24V直流电源。
将数据线的RJ45端插入主机或主机所连接的网关设备。
[Image 3](<https://www.orbbec.com.cn/uploads/20250320/67dbadc50007e.png>)
配置方案
硬件要求 -
产品盒装自带
硬件要求 -
需用户自行准备
DC供电 + Host自带网口
1. Gemini 335Le相机
2. Gemini 335Le数据线（2米）
3. Gemini 335Le电源线（2米）
1. DC电源（需满足输出电压：9~24V且输出电流：≥1A）
2. 如需使用电源延长线，保证相机原装电源线线束部分接收的电流电压符合规格书供电要求即可
DC供电 + Host无网口
在“自带网口”的配置基础上，增加USB转千兆以太网适配器，需用户自行准备
获取ORBBEC VIEWER 工具
根据您的系统和版本选择并下载相应的Orbbec Viewer。
https://www.orbbec.com/developers/ orbbec-sdk/
[Image 4](<https://www.orbbec.com.cn/uploads/20250320/67dbadc55d82a.png>)
Linux平台网络环境配置
1. 环境准备
(1) Linux x86_64 /Arm64 ubuntu20.04;
(2) ⽹⼝直连线或者USB转⽹⼝线。
2. 环境配置
Gemini 335Le设备出⼚⽹段默认为192.168.1.10，它通过直连或交换机等⽅式接⼊host 端，host端需要将接⼊到本地网络接⼝的⽹段改成与Gemini 335Le设备同⼀个⽹段才可以识别设备，然后就可以通过OrbbecViewer⼯具或者SDK访问Gemini 335Le⽹络设备了。
[Image 5](<https://www.orbbec.com.cn/uploads/20250320/67dbadc5d44ce.png>)
图2-1 修改接⼊的本地⽹络⽹段与Gemini 335Le为同⼀个⽹段
3. 推荐配置
(1) 如果按照“2.2”⽅式配置好⽹络环境打开OrbbecViewer⼯具⽆法识别到G335Le
⽹络设备，那么就需要检查是否开启了wifi连接，如果开启了wifi连接试着先关闭wifi，
重新使能本地⽹络或重新上电⽹络设备即可识别到。
[Image 6](<https://www.orbbec.com.cn/uploads/20250320/67dbadc64144c.png>)
图3-1  网络环境确认
(2)由于不同平台，系统⽹络和电源环境的差异会导致上位机应⽤获取流过程中出现不同程度丢包，导致帧率达不到预期，所以不同平台使⽤G335le设备前需要对平台和系统做相应的配置和确认，以免出现丢帧的问题。
[Image 7](<https://www.orbbec.com.cn/uploads/20250320/67dbadc6a386b.png>)
图3-2 电脑电源配置
[Image 8](<https://www.orbbec.com.cn/uploads/20250320/67dbadc72208d.png>)
图3-3 电脑网卡配置
防火墙配置:
ubuntu防⽕墙默认关闭，Ubuntu默认使⽤Uncomplicated Firewall（UFW）作为防⽕墙管理⼯具，在默认情况下UFW是禁⽤的，如果是开启的，就需要⽤户⼿动配置关闭。使⽤orbbecviewer体验前需确认防⽕墙处于关闭状态。
使用多台设备推荐配置修改：
通过USB转⽹卡或者集线器等其它⽅式同时接⼊两个以上的Gemini 335Le设备时，可能
遇到达不到⽬标分辨率的情况，原因可能是接收缓冲区⼤⼩、接收队列⻓度等参数可
能设置不当，导致数据包丢失或处理延迟。试着针对平台内核⽹络栈⾼吞吐量的流量
进⾏优化，确保系统有⾜够的内存来处理⽹络数据， 如下图所示：
[Image 9](<https://www.orbbec.com.cn/uploads/20250320/67dbadc798859.png>)
[Image 10](<https://www.orbbec.com.cn/uploads/20250320/67dbadc82ba71.png>)
4. 开始使用Orbbec Viewer 体验
在以上环境及配置都准备好的情况下，通过打开提供的Linux/Arm平台⼯具Orbbec Viewer就可以体验Gemini 335LE⽹络设备了，如下图所示：
打开Orbbec Viewer⼯具，选择要打开的Gemini 335Le⽹络设备点击打开：
[Image 11](<https://www.orbbec.com.cn/uploads/20250320/67dbadc8979f1.png>)
出流展示：
[Image 12](<https://www.orbbec.com.cn/uploads/20250320/67dbadc94963b.png>)
Windows平台
1
.
环境准备
1.
Windows 10
或以上平台，
x64
操作系统，
8/16GB
或以上内存；
2.
使用上位机
/
交换机上的以太网端口或通过
USB
转以太网适配器直接连接。
2
.
网络配置
Gemini 335Le设备的默认IP地址为192.168.1.10。该设备可以直接连接到上位机或通过网络交换机连接上位机。请将上位机的本地IP修改为与Gemini 335Le在同一网段，以便正确识别。主机位于同一网段后，可以使用Orbbec Viewer工具或SDK访问Gemini 335Le设备。
将
ip
地址修改为同一网段
:
[Image 13](<https://www.orbbec.com.cn/uploads/20250711/8d98590d52d3200459d38fba1293e470.jpg>)
3
.
推荐配置
由于不同平台的系统网络和电源管理的差异，相机在出流的过程中可能会出现不同程度的丢包，这可能导致帧速率不符合预期。因此，在不同平台上使用
Gemini 335Le
设备之前，必须配置和验证平台和系统设置，以避免出现丢帧等问题。
(1)
计算机电源配置
:
[Image 14](<https://www.orbbec.com.cn/uploads/20250711/f73189d5781feec187847157f29c5a3c.jpg>)
(2)  计算机网卡配置:
[Image 15](<https://www.orbbec.com.cn/uploads/20250711/c9dc12f46709a94435bae81ef396cb6d.jpg>)
(3) 计算机防火墙配置:
若要允许Orbbec查看器通过Windows Defender防火墙进行通信，请遵循以下路径: 控制面板 \ 系统和安全 \ Windows Defender防火墙
[Image 16](<https://www.orbbec.com.cn/uploads/20250711/c7eea5c9929fe9ff6f2ac996cf175c03.jpg>)
[Image 17](<https://www.orbbec.com.cn/uploads/20250711/d19c368a1261f28444d6a6616e950f06.jpg>)
4
.
启动Orbbec Viewer体验
一旦环境和配置正确设置如前面部分所述，您能开始体验Gemini 335Le，通过在Windows平台上启动提供的Orbbec Viewer工具，如下图所示:
打开Orbbec Viewer工具，选择要打开的Gemini 335Le设备，单击打开:
[Image 18](<https://www.orbbec.com.cn/uploads/20250711/3c44e0a33cb7fcce9608b9a61ea374d3.jpg>)
成功加载设备后，将出现详细功能窗口
[Image 19](<https://www.orbbec.com.cn/uploads/20250711/9075b4f391ea57fa995d7bad9f5a031c.jpg>)
ORBBEC Viewer的详细使用说明
有关详细说明，请参阅下面的Orbbec Viewer教程视频。
https://www.youtube.com/@ Orbbec3d
[Image 20](<https://www.orbbec.com.cn/uploads/20250711/efc24eef268c49176f5568d2113ee15a.png>)

## Official linked resources

- [千兆单口 PoE供电器模块](https://item.jd.com/3017543.html)
- [https://www.orbbec.com/developers/ orbbec-sdk/](https://www.orbbec.com/developers/orbbec-sdk/)
- [https://www.youtube.com/@ Orbbec3d](https://www.youtube.com/@Orbbec3d)
