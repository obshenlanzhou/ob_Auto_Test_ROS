# GMSL源码构建与打包脚本：固定来源摘录

来源仓库：`orbbec/MIPI_Camera_Platform_Driver`；提交：`931a2d2414a0ac1afc959c6b125b2208c153d235`；核对日期：2026-11-12。原始文件SHA256与Git blob已逐一核对。

以下仅保存构建产物选择相关的原始行；省略部分不拼接为可执行脚本。三份原打包脚本末尾均包含向固定远端执行文件传输的命令，目标地址不纳入本摘录。完整树未找到统一许可证，单个组件保留各自声明；再分发状态保持review_required。

## 阅读范围

JP6.0/6.2使用固定模块目录，缺少统一的失败即停止设置；JP7.2按文件名字典排序选取最后一个*-tegra目录，并从三个位置依次选择DTB/DTBO。三者都复用已有输出目录，均不自行证明产物与目标内核匹配。原脚本不作为客户默认执行入口；操作方法见[适配指南](../../../knowledge/tasks/gmsl-adaptation.md)。

## JetPack 6.0

原文件：[src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.0/copy_to_jetson_ssh.sh](https://github.com/orbbec/MIPI_Camera_Platform_Driver/blob/931a2d2414a0ac1afc959c6b125b2208c153d235/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.0/copy_to_jetson_ssh.sh)

完整文件SHA256：`c4b7ff35d2c954ead06fc1d95187c0b87e67b714058cad8ee8b07e01c62e19d6`；Git blob：`b4a617cf11c349e03b8117802bce25d44b6cc482`。

原文件第1–5行：

```bash
#!/bin/bash

if [ ! -d "gmsl-driver-jetson" ];then
mkdir gmsl-driver-jetson
fi
```

原文件第24–36行：

```bash
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/media/platform/tegra/camera/tegra-camera.ko gmsl-driver-jetson
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/media/i2c/obc_max9296.ko gmsl-driver-jetson
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/media/i2c/obc_max96712.ko gmsl-driver-jetson
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/media/i2c/g300.ko gmsl-driver-jetson
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/media/i2c/obcam.ko gmsl-driver-jetson
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/misc/obc_cam_sync.ko gmsl-driver-jetson
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/platform/tegra/rtcpu/capture-ivc.ko gmsl-driver-jetson
cp images/6.0/rootfs/lib/modules/5.15.136-tegra/updates/drivers/video/tegra/host/nvcsi/nvhost-nvcsi-t194.ko gmsl-driver-jetson

# metadata patched kernel modules
cp -r images/6.0/rootfs/lib/modules/5.15.136-tegra/kernel/drivers/media/v4l2-core/videodev.ko gmsl-driver-jetson
# Kernel Image with SENSOR_HID support for RealSense USB cameras with IMU
cp -r images/6.0/rootfs/boot/Image gmsl-driver-jetson
```

## JetPack 6.2

原文件：[src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.2/copy_to_jetson_ssh.sh](https://github.com/orbbec/MIPI_Camera_Platform_Driver/blob/931a2d2414a0ac1afc959c6b125b2208c153d235/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.2/copy_to_jetson_ssh.sh)

完整文件SHA256：`8fd876fa76af25489de89b71d135821ba2db1ee3380fe6010010679a88a8472a`；Git blob：`8ffe519f136466c08adf03110c9996de047aec1d`。

原文件第1–5行：

```bash
#!/bin/bash

if [ ! -d "gmsl-driver-jetson" ];then
mkdir gmsl-driver-jetson
fi
```

原文件第16–26行：

```bash
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/media/platform/tegra/camera/tegra-camera.ko gmsl-driver-jetson
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/media/i2c/obc_max9296.ko gmsl-driver-jetson
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/media/i2c/obc_max96712.ko gmsl-driver-jetson
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/media/i2c/g300.ko gmsl-driver-jetson
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/media/i2c/obcam.ko gmsl-driver-jetson
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/misc/obc_cam_sync.ko gmsl-driver-jetson
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/platform/tegra/rtcpu/capture-ivc.ko gmsl-driver-jetson
cp images/6.2/rootfs/lib/modules/5.15.148-tegra/updates/drivers/video/tegra/host/nvcsi/nvhost-nvcsi-t194.ko gmsl-driver-jetson

# metadata patched kernel modules
cp -r images/6.2/rootfs/lib/modules/5.15.148-tegra/kernel/drivers/media/v4l2-core/videodev.ko gmsl-driver-jetson
```

## JetPack 7.2

原文件：[src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/copy_to_jetson_ssh.sh](https://github.com/orbbec/MIPI_Camera_Platform_Driver/blob/931a2d2414a0ac1afc959c6b125b2208c153d235/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/copy_to_jetson_ssh.sh)

完整文件SHA256：`ab29dd1afb5133962b57845c31c97a198fe80a45a486672997a3b448aa46dd76`；Git blob：`8defc2709a81b9520a8916f4247a590464bf8c1e`。

原文件第1–10行：

```bash
#!/bin/bash

set -e

JETPACK_VERSION=${1:-7.2}
ROOTFS="images/${JETPACK_VERSION}/rootfs"
PACKAGE_DIR="gmsl-driver-jetson"
SOURCE_DTBS="Linux_for_Tegra/source/build/nvidia-public/devicetree/generic-dtbs"

mkdir -p "$PACKAGE_DIR"
```

原文件第12–22行：

```bash
copy_required()
{
    local src="$1"

    if [ ! -f "$src" ]; then
        echo "Missing required file: $src"
        exit 1
    fi

    cp -r "$src" "$PACKAGE_DIR"
}
```

原文件第35–49行：

```bash
copy_boot_asset()
{
    local name="$1"

    if [ -f "$SOURCE_DTBS/$name" ]; then
        copy_required "$SOURCE_DTBS/$name"
    elif [ -f "$ROOTFS/boot/dtb/$name" ]; then
        copy_required "$ROOTFS/boot/dtb/$name"
    elif [ -f "$ROOTFS/boot/$name" ]; then
        copy_required "$ROOTFS/boot/$name"
    else
        echo "Missing boot asset: $name"
        exit 1
    fi
}
```

原文件第66–70行：

```bash
MODULE_DIR=$(find "$ROOTFS/lib/modules" -mindepth 1 -maxdepth 1 -type d -name '*-tegra' | sort | tail -n 1)
if [ -z "$MODULE_DIR" ]; then
    echo "Missing module directory under $ROOTFS/lib/modules"
    exit 1
fi
```

原文件第86–95行：

```bash
copy_required "$MODULE_DIR/updates/drivers/media/platform/tegra/camera/tegra-camera.ko"
copy_required "$MODULE_DIR/updates/drivers/media/i2c/obc_max9296.ko"
copy_required "$MODULE_DIR/updates/drivers/media/i2c/obc_max96712.ko"
copy_required "$MODULE_DIR/updates/drivers/media/i2c/g300.ko"
copy_required "$MODULE_DIR/updates/drivers/media/i2c/obcam.ko"
copy_required "$MODULE_DIR/updates/drivers/misc/obc_cam_sync.ko"
copy_optional "$MODULE_DIR/updates/drivers/video/tegra/host/nvcsi/nvhost-nvcsi.ko"

# metadata patched kernel modules
copy_required "$MODULE_DIR/kernel/drivers/media/v4l2-core/videodev.ko"
```

## 构建脚本与部署脚本的共同条件

本地已固定的[JP7.2 build_all.sh](../../MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/build_all.sh)第72行直接设置`LOCALVERSION=-tegra`，第77–78行提示BUILD_NUMBER影响vermagic。外层设置同名环境变量不能覆盖脚本内的赋值；最终release还取决于实际内核源树与配置，不能仅凭此行反推任何二进制的完整来源。

原[快速指南](../../MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md)和部署脚本使用的JP7.2模块路径为`6.8.12-1021-tegra`。已固定ZIP的模块vermagic为`6.8.12-tegra`，属于已记录的包内不一致；本次源码核对没有修复这些二进制或改变其部署资格。
