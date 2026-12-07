# GMSL安装器调用的Jetson-IO辅助程序

适用于支持包实际调用`/opt/nvidia/jetson-io/config-by-hardware.py`的路径。它会更改下一次启动配置；`-l`也会构造Board对象，不能把它当成纯文件读取检查。先核对目标机安装的包版本、脚本哈希、活动rootfs槽位和实际启动文件所在分区，再按[GMSL部署任务](gmsl.md)安排修改。

## 固定来源与目标版本

本地参考包含NVIDIA官方仓库四个精确DEB中的Python源码，保留原始许可注释；没有安装DEB或执行辅助程序。[来源与调用位置](../../manifests/platform-helpers.json)记录包大小、SHA256、官方Packages索引和文件范围。`nvidia/nvidia-l4t-jetson-io`是发行者/包的索引标识，不表示存在同名GitHub仓库。源码文件哈希与归档哈希分开，行号指提取后的成员文件。

| L4T | 已固定的包版本 | 配置入口与主要写入路径源码 |
|---|---|---|
| 36.3.0 | 36.3.0-20240424200557、36.3.0-20240506102626 | [配置入口](../../upstream/nvidia-jetson-io/36.3.0-20240506102626/config-by-hardware.py)、[Board](../../upstream/nvidia-jetson-io/36.3.0-20240506102626/Jetson/board.py) |
| 36.4.3 | 36.4.3-20250107174145 | [配置入口](../../upstream/nvidia-jetson-io/36.4.3-20250107174145/config-by-hardware.py)、[Board](../../upstream/nvidia-jetson-io/36.4.3-20250107174145/Jetson/board.py) |
| 39.2.0 | 39.2.0-20260601141651 | [配置入口](../../upstream/nvidia-jetson-io/39.2.0-20260601141651/config-by-hardware.py)、[Board](../../upstream/nvidia-jetson-io/39.2.0-20260601141651/Jetson/board.py) |

同为36.3.0也存在不同构建版本，不能仅凭JetPack名代替包身份。39.2.0包的存在不解除Orbbec支持归档已有的内核版本冲突。目标机若使用不同构建或修改版，先比较实际文件；这些快照不证明目标已安装相同代码。

## 输入、选择与调用

`-n 2="Jetson Orbbec Camera G335Lg"`中的2是工具枚举的header序号，不是相机序列号、连接器引脚或`/dev/video2`。模块名称必须能在与实际设备树compatible匹配的overlay中找到，不能凭文件名推断。不同支持脚本使用的名字可能为G335Lg或G300，应保留其精确参数。

入口依次创建Board、查询header、按名字选overlay、调用`configure_dt_for_next_boot`，后者在这四个包中转到`configure_overlays`。它写入extlinux的`FDT`和`OVERLAYS`引用；这条硬件选择路径不等于把overlay合并成一个新DTB，也不等于当前运行中的设备树已改变。

初始化会读取设备树的model/compatible、pinmux/debugfs等信息，查询`nvbootctrl -t rootfs get-current-slot`、`mountpoint`和`lsblk`。`Utils/dtc.py`导入时还会检查dtc/fdtoverlay/fdtget/fdtput工具是否存在。因此源码静态解析与在普通PC执行该脚本是两回事；查看源码不需要运行它。

## 实际改动范围

下表描述固定原厂源码自身的行为。通过仓库部署器指定已挂载活动分区时，分区函数由后述适配层接管。

| 条件或阶段 | 可能发生的改动 | 对部署/恢复的要求 |
|---|---|---|
| 当前根分区就是活动APP或APP_b | 修改`/boot/extlinux/extlinux.conf`，首次创建`.jetson-io-backup`；存在`.sig`时重命名为`.sig.jetson-io-backup` | 保存真实修改前字节，不能把可能陈旧的固定名backup当成本次备份 |
| 当前根分区不是活动分区，例如某些NFS布局 | 创建`/mnt/APP`或`/mnt/APP_b`并挂载对应PARTLABEL，修改该分区下的extlinux，复制overlay到该分区的boot，再将extlinux复制回当前根目录 | 当前`/boot`的备份不覆盖另一个活动启动分区；必须明确两处文件归属和恢复方案 |
| 解析header pinmap | 在进程工作目录生成固定名`jetson-io-overlay.dts`，解析后删除 | 从独占且可丢弃的准备目录运行，事先确认同名文件不存在；失败时检查残留 |
| 结束与异常 | 析构尝试卸载活动分区并删除挂载目录；不同阶段可留下已写内容或挂载点 | 错误不能被解释为“没有修改”；保留阶段、实际文件和挂载状态 |

这些范围来自四个固定包的调用链，并非对目标机的测量。辅助程序使用的`nvbootctrl`调用是查询当前rootfs槽位；本次静态审阅没有在这条调用链看到固件变量写入，不能据此替其他版本作保证。

`extlinux.add_entry`直接以写模式重写配置文件，不是多文件事务。它设置/替换`JetsonIO`启动项，并尝试从原默认项保留LINUX、INITRD、APPEND；检查结果时必须确认默认项、原有启动项、内核/DTB/overlay路径及参数实际内容。固定`.jetson-io-backup`存在时不会刷新；`.sig`重命名路径没有同样的“备份已存在则跳过”检查。参考[extlinux实现](../../upstream/nvidia-jetson-io/36.4.3-20250107174145/Linux/extlinux.py)与[临时文件实现](../../upstream/nvidia-jetson-io/36.4.3-20250107174145/Jetson/header.py)。

## 可接受的结果

保存精确辅助程序身份、工作目录、活动槽位及分区关系、安装前后文件清单和哈希。只有确认全部实际写入位置均有备份，才把文件备份条件记为满足；仅有当前根目录的`/boot`和模块树时，不能声称覆盖活动分区另挂载的路径。

文件事务可用`--active-boot-root`显式保护已挂载且核对身份的另一boot树，用`--include-usr-modules`补充独立模块树，见[文件保护范围](gmsl.md)。这些参数不会挂载APP分区、执行Jetson-IO或改变启动槽位。`--relocated-root`只放宽已记录范围的根路径/设备号；附加范围仍须重复原选项，并保留目录inode、machine-id及完整after状态核对，不能单凭迁移模式就认为另一分区已被覆盖。完成配置后仍需重启、读取实际启动与驱动身份，并验证各相机负载；文本“Reboot system to reconfigure”只是操作提示。

## 仓库部署器的现有挂载适配

`gmsl_deploy.py --active-boot-root`与上面的独立文件事务参数用途不同：执行部署时会在专用进程内使用[适配程序](../../runtime/gmsl_jetson_io.py)，重新核对精确源码哈希并将三个分区函数替换为现有目录绑定。挂载目录由调用方提供并保留，辅助程序取得的是进程持有目录句柄的`/proc/<pid>/fd/<fd>`路径；原厂Python源码不修改。替代卸载函数保留至进程结束，防止Board延迟析构时误卸载现有目录。

原辅助程序只负责overlay与extlinux，不能据此认为Image已复制到另一启动分区。仓库部署器会显式镜像归档启动载荷、分别备份两处原文件，并核对活动默认启动项及两处配置；具体条件见[部署说明](gmsl-deployment.md)。尚未挂载的分区仍不自动处理。合成辅助程序的离线检查不能证明原生工具或重启已经通过。
