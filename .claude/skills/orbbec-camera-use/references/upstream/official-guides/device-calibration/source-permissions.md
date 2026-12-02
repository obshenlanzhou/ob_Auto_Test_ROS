# Gemini 305/330 标定相关官方固定源码摘录

状态：**固定提交源码摘录，非编译、非导入、非设备实测**。仅用于说明 SDK 在给定提交中的注册与读取实现，不代表任何固件版本的实际行为或支持性。

- 仓库：`orbbec/OrbbecSDK_v2`，固定提交 `f5d59930ccb9a189f200e58fba4e2ae42664792d`（与 `docs/source-import.md` 锁定一致）。
- 许可：仓库 [LICENSE.txt](../../OrbbecSDK_v2/LICENSE.txt) 为 MIT（Copyright 2024-2026 Orbbec Inc），另含第三方库与 extensions 附加条款；源文件头注明 "Licensed under the MIT License"。再分发仍需审查（`review_required`）。
- 摘录规则：以下代码块逐字节复制指定行范围（含缩进与原注释）；不同行范围之间用 `…（省略第 a-b 行，非原文）…` 标注，该标注不是原文件内容。行号指原文件 1 起始行号。

## 来源文件

| 键 | 原路径 | 完整文件 SHA256 | Git blob SHA | 摘录行 |
|---|---|---|---|---|
| `property` | `include/libobsensor/h/Property.h` | `bc3fd80869338c40c10fe0ff33c12ddfe6eacc76c906e20adbd3df1a3e515678` | `02c6a848b076ecd2807b7654eacfaf59a813d0a3` | 500-509 |
| `obtypes` | `include/libobsensor/h/ObTypes.h` | `3527db8bb6500cd3107fc07086c75cc12417e16f20e0b64c48870d6dedca35ee` | `6590efd254e4060ccd068b187dc4156735a0204e` | 868-873, 1681-1693 |
| `internal` | `src/shared/InternalTypes.hpp` | `51ecad5283265b91ba7ab9157e7e478a2d972beca2a9807e16fbaee3db01ff25` | `9514db97003bd565c20817b13a0ddb6a21abbc5e` | 89-97 |
| `baseline` | `src/device/component/property/CommonPropertyAccessors.cpp` | `17f4ba44acac95c4ad4c674a218812361cc3e35fb429b2d79eb5094dc6afe4f6` | `66579337cd0621118677fbf2d59e8ef968b21bdd` | 187-204 |
| `g305param` | `src/device/gemini305/G305AlgParamManager.cpp` | `d3138a7484014041334b225199db0551bb95ca483832f7e21143d986e5415214` | `504cd7893c6feb9ee289d52a0384db4095397b6a` | 86-93 |
| `g330param` | `src/device/gemini330/G330AlgParamManager.cpp` | `22e873bcab475b7823fd8a215548d0f68f519d1300fbe43c656c17cbaba5ddae` | `191bd518e64fdd693eeedf65efece3cd9e3cd4ef` | 73-80 |
| `g305info` | `src/device/gemini305/G305DeviceInfo.cpp` | `4e56b5920aa2cb25490ab6c5f581cd909965feda371dd398c916d9cbf13dd0f0` | `d329c183b8520a2560e7be1e4b3f69b0755a4a8f` | 15-17, 47-49 |
| `products` | `src/shared/environment/DeviceInfoConfig.xml` | `a91809e6b8b566e804d20edd82d7fbd80414e041372bdbc10216e11c2009bf79` | `f159d667773568653101fdc704a83e52eea22f5b` | 22-27, 40-51, 64-75, 88-93 |
| `g330info` | `src/device/gemini330/G330DeviceInfo.cpp` | `9772d4d74aba12ef71cfc1b149ee69621e60bb4bab37e89d47a71277ba21cc31` | `9fd7025b97faa2feefc3449ef9ebcd06f9b2e972` | 78-93 |
| `g305` | `src/device/gemini305/G305Device.cpp` | `1869788bb57fbdf887d8e861a5d7472632ee5bd9e4eea3e332c6954d30afb02f` | `e5ed374a5c6330756a256b0f0e2d5ca37eb36790` | 72-80, 404-407, 424-425 |
| `g330` | `src/device/gemini330/G330Device.cpp` | `26da4e920f11b48dcb47531867f66844affa254f2158b8d2f94872693de311d3` | `079d3e05192dfc37dffbd1cf5b199bed04536659` | 80-89, 1196-1231, 1300-1301, 1333-1334, 2234-2236, 2392-2393 |
| `permissions` | `src/device/component/property/PropertyServer.cpp` | `9220511a59df739a7ada97dd9a2726b51294d4f266d48ab3bc279795f17909a2` | `242f7af233b9994acfbb71d692afbf1c8cd176d1` | 189-213 |

### include/libobsensor/h/Property.h

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/include/libobsensor/h/Property.h)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/include/libobsensor/h/Property.h
- 完整文件 SHA256：`bc3fd80869338c40c10fe0ff33c12ddfe6eacc76c906e20adbd3df1a3e515678`；Git blob SHA：`02c6a848b076ecd2807b7654eacfaf59a813d0a3`

`include/libobsensor/h/Property.h` 第 500-509 行：

```cpp
    OB_PROP_FRAME_INTERLEAVE_LASER_PATTERN_SYNC_DELAY_INT = 206,
    /**
     * @brief Get the health check result from device,range is [0.0f,1.5f]
     */
    OB_PROP_ON_CHIP_CALIBRATION_HEALTH_CHECK_FLOAT = 209,

    /**
     * @brief Enable or disable on-chip calibration
     */
    OB_PROP_ON_CHIP_CALIBRATION_ENABLE_BOOL = 210,
```

### include/libobsensor/h/ObTypes.h

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/include/libobsensor/h/ObTypes.h)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/include/libobsensor/h/ObTypes.h
- 完整文件 SHA256：`3527db8bb6500cd3107fc07086c75cc12417e16f20e0b64c48870d6dedca35ee`；Git blob SHA：`6590efd254e4060ccd068b187dc4156735a0204e`

`include/libobsensor/h/ObTypes.h` 第 868-873 行：

```cpp
    double  zpd;           // the distance to calib plane
    double  zpps;          // zpps=z0/fx
    float   baseline;      // baseline length, for monocular camera,it means the distance of laser to the center of IR-CMOS
    double  fx;            // focus
    uint8_t bitSize;       // disparity bit size (raw disp bit size, for example: MX6000 is 12, MX6600 is 14)
    float   unit;          // reference units: unit=10 denote 1cm; unit=1 denote 1mm; unit=0.5 denote 0.5mm; and so on
```

…（省略第 874-1680 行，非原文）…

`include/libobsensor/h/ObTypes.h` 第 1681-1693 行：

```cpp
/**
 * @brief Baseline calibration parameters
 */
typedef struct {
    /**
     * @brief Baseline length
     */
    float baseline;
    /**
     * @brief Calibration distance
     */
    float zpd;
} BASELINE_CALIBRATION_PARAM, ob_baseline_calibration_param, OBBaselineCalibrationParam;
```

### src/shared/InternalTypes.hpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/shared/InternalTypes.hpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/shared/InternalTypes.hpp
- 完整文件 SHA256：`51ecad5283265b91ba7ab9157e7e478a2d972beca2a9807e16fbaee3db01ff25`；Git blob SHA：`9514db97003bd565c20817b13a0ddb6a21abbc5e`

`src/shared/InternalTypes.hpp` 第 89-97 行：

```cpp
typedef struct {
    uint32_t depthMode;    ///< Monocular/Binocular
    float    baseline;     ///< baseline distance
    float    z0;           ///< Calibration distance
    float    focalPix;     ///< Focal length used for depth calculation or focal length f after rectify
    float    unit;         ///< Unit x1 mm, such as: unit=0.25, means 0.25*1mm=0.25mm
    float    dispOffset;   ///< Parallax offset, real parallax = chip output parallax + disp_offset
    int32_t  invalidDisp;  ///< Invalid parallax, usually 0; when the chip min_disp is not equal to 0 or -128, the invalid parallax is no longer equal to 0
} OBDepthCalibrationParam;
```

### src/device/component/property/CommonPropertyAccessors.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/component/property/CommonPropertyAccessors.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/component/property/CommonPropertyAccessors.cpp
- 完整文件 SHA256：`17f4ba44acac95c4ad4c674a218812361cc3e35fb429b2d79eb5094dc6afe4f6`；Git blob SHA：`66579337cd0621118677fbf2d59e8ef968b21bdd`

`src/device/component/property/CommonPropertyAccessors.cpp` 第 187-204 行：

```cpp
BaselinePropertyAccessor::BaselinePropertyAccessor(IDevice *owner) : owner_(owner) {}

void BaselinePropertyAccessor::setStructureData(uint32_t propertyId, const std::vector<uint8_t> &data) {
    utils::unusedVar(propertyId);
    utils::unusedVar(data);
    THROW_UNSUPPORTED_OPERATION_EXCEPTION("Baseline params readonly!");
}

std::vector<uint8_t> BaselinePropertyAccessor::getStructureData(uint32_t propertyId) {
    utils::unusedVar(propertyId);
    std::vector<uint8_t>        baselineData(sizeof(OBBaselineCalibrationParam));
    OBBaselineCalibrationParam *param = (OBBaselineCalibrationParam *)baselineData.data();

    auto        algParamManager = owner_->getComponentT<IDisparityAlgParamManager>(OB_DEV_COMPONENT_ALG_PARAM_MANAGER);
    const auto &disparityParam  = algParamManager->getDisparityParam();
    param->baseline             = disparityParam.baseline * disparityParam.unit;
    param->zpd                  = static_cast<float>(disparityParam.zpd);
    return baselineData;
```

### src/device/gemini305/G305AlgParamManager.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini305/G305AlgParamManager.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini305/G305AlgParamManager.cpp
- 完整文件 SHA256：`d3138a7484014041334b225199db0551bb95ca483832f7e21143d986e5415214`；Git blob SHA：`504cd7893c6feb9ee289d52a0384db4095397b6a`

`src/device/gemini305/G305AlgParamManager.cpp` 第 86-93 行：

```cpp
        const auto &depthCalib       = depthCalibParamList_.front();
        disparityParam_.baseline     = depthCalib.baseline;
        disparityParam_.zpd          = depthCalib.z0;
        disparityParam_.fx           = depthCalib.focalPix;
        disparityParam_.zpps         = depthCalib.z0 / depthCalib.focalPix;
        disparityParam_.bitSize      = 14;  // low 14 bit
        disparityParam_.dispIntPlace = 8;
        disparityParam_.unit         = depthCalib.unit;
```

### src/device/gemini330/G330AlgParamManager.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini330/G330AlgParamManager.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini330/G330AlgParamManager.cpp
- 完整文件 SHA256：`22e873bcab475b7823fd8a215548d0f68f519d1300fbe43c656c17cbaba5ddae`；Git blob SHA：`191bd518e64fdd693eeedf65efece3cd9e3cd4ef`

`src/device/gemini330/G330AlgParamManager.cpp` 第 73-80 行：

```cpp
        const auto &depthCalib       = depthCalibParamList_.front();
        disparityParam_.baseline     = depthCalib.baseline;
        disparityParam_.zpd          = depthCalib.z0;
        disparityParam_.fx           = depthCalib.focalPix;
        disparityParam_.zpps         = depthCalib.z0 / depthCalib.focalPix;
        disparityParam_.bitSize      = 14;  // low 14 bit
        disparityParam_.dispIntPlace = 8;
        disparityParam_.unit         = depthCalib.unit;
```

### src/device/gemini305/G305DeviceInfo.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini305/G305DeviceInfo.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini305/G305DeviceInfo.cpp
- 完整文件 SHA256：`4e56b5920aa2cb25490ab6c5f581cd909965feda371dd398c916d9cbf13dd0f0`；Git blob SHA：`d329c183b8520a2560e7be1e4b3f69b0755a4a8f`

`src/device/gemini305/G305DeviceInfo.cpp` 第 15-17 行：

```cpp
const std::map<int, std::string> G305DeviceNameMap = {
    { 0x0840, "Gemini 305" }, { 0x0841, "Gemini 305" }, { 0x0842, "Gemini 305g" }, { 0x0843, "Gemini 301g" }, { 0x0845, "Gemini 309g" },
};
```

…（省略第 18-46 行，非原文）…

`src/device/gemini305/G305DeviceInfo.cpp` 第 47-49 行：

```cpp
std::shared_ptr<IDevice> G305DeviceInfo::createDevice(OBDeviceAccessMode accessMode) const {
    (void)accessMode;  // access control is unsupported
    return std::make_shared<G305Device>(shared_from_this());
```

### src/shared/environment/DeviceInfoConfig.xml

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/shared/environment/DeviceInfoConfig.xml)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/shared/environment/DeviceInfoConfig.xml
- 完整文件 SHA256：`a91809e6b8b566e804d20edd82d7fbd80414e041372bdbc10216e11c2009bf79`；Git blob SHA：`f159d667773568653101fdc704a83e52eea22f5b`

`src/shared/environment/DeviceInfoConfig.xml` 第 22-27 行：

```xml
        <Gemini335>
            <VID>0x2BC5</VID>
            <PID>0x0800</PID>
            <Name>Gemini 335</Name>
            <Manufacturer>Orbbec</Manufacturer>
        </Gemini335>
```

…（省略第 28-39 行，非原文）…

`src/shared/environment/DeviceInfoConfig.xml` 第 40-51 行：

```xml
        <Gemini336>
            <VID>0x2BC5</VID>
            <PID>0x0803</PID>
            <Name>Gemini 336</Name>
            <Manufacturer>Orbbec</Manufacturer>
        </Gemini336>
        <Gemini335L>
            <VID>0x2BC5</VID>
            <PID>0x0804</PID>
            <Name>Gemini 335L</Name>
            <Manufacturer>Orbbec</Manufacturer>
        </Gemini335L>
```

…（省略第 52-63 行，非原文）…

`src/shared/environment/DeviceInfoConfig.xml` 第 64-75 行：

```xml
        <Gemini336L>
            <VID>0x2BC5</VID>
            <PID>0x0807</PID>
            <Name>Gemini 336L</Name>
            <Manufacturer>Orbbec</Manufacturer>
        </Gemini336L>
        <Gemini335Lg>
            <VID>0x2BC5</VID>
            <PID>0x080B</PID>
            <Name>Gemini 335Lg</Name>
            <Manufacturer>Orbbec</Manufacturer>
        </Gemini335Lg>
```

…（省略第 76-87 行，非原文）…

`src/shared/environment/DeviceInfoConfig.xml` 第 88-93 行：

```xml
        <Gemini335Le>
            <VID>0x2BC5</VID>
            <PID>0x080E</PID>
            <Name>Gemini 335Le</Name>
            <Manufacturer>Orbbec</Manufacturer>
        </Gemini335Le>
```

### src/device/gemini330/G330DeviceInfo.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini330/G330DeviceInfo.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini330/G330DeviceInfo.cpp
- 完整文件 SHA256：`9772d4d74aba12ef71cfc1b149ee69621e60bb4bab37e89d47a71277ba21cc31`；Git blob SHA：`9fd7025b97faa2feefc3449ef9ebcd06f9b2e972`

`src/device/gemini330/G330DeviceInfo.cpp` 第 78-93 行：

```cpp
std::shared_ptr<IDevice> G330DeviceInfo::createDevice(OBDeviceAccessMode accessMode) const {
    if(connectionType_ == "Ethernet") {
#if defined(BUILD_NET_PAL)
        return std::make_shared<G330NetDevice>(shared_from_this(), accessMode);
#else
        utils::unusedVar(accessMode);
        LOG_ERROR("Ethernet pal not supported, please rebuild with BUILD_NET_PAL=ON");
        return nullptr;
#endif
    }
    else {
        if(isDeviceInContainer(DaBaiADevPids, vid_, pid_)) {
            return std::make_shared<DabaiADevice>(shared_from_this());
        }
        return std::make_shared<G330Device>(shared_from_this());
    }
```

### src/device/gemini305/G305Device.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini305/G305Device.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini305/G305Device.cpp
- 完整文件 SHA256：`1869788bb57fbdf887d8e861a5d7472632ee5bd9e4eea3e332c6954d30afb02f`；Git blob SHA：`e5ed374a5c6330756a256b0f0e2d5ca37eb36790`

`src/device/gemini305/G305Device.cpp` 第 72-80 行：

```cpp
void G305Device::init() {
    if(isGmslDevice_) {
        LOG_DEBUG("G305Device::init() for GMSL2 device");
        initSensorListGMSL();
    }
    else {
        initSensorList();
    }
    initProperties();
```

…（省略第 81-403 行，非原文）…

`src/device/gemini305/G305Device.cpp` 第 404-407 行：

```cpp
            propertyServer->registerProperty(OB_PROP_STOP_COLOR_STREAM_BOOL, "", "rw", vendorPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_STOP_DEPTH_STREAM_BOOL, "", "rw", vendorPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_ON_CHIP_CALIBRATION_HEALTH_CHECK_FLOAT, "r", "r", vendorPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_ON_CHIP_CALIBRATION_ENABLE_BOOL, "rw", "rw", vendorPropertyAccessor);
```

…（省略第 408-423 行，非原文）…

`src/device/gemini305/G305Device.cpp` 第 424-425 行：

```cpp
    auto baseLinePropertyAccessor = std::make_shared<BaselinePropertyAccessor>(this);
    propertyServer->registerProperty(OB_STRUCT_BASELINE_CALIBRATION_PARAM, "r", "r", baseLinePropertyAccessor);
```

### src/device/gemini330/G330Device.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini330/G330Device.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/gemini330/G330Device.cpp
- 完整文件 SHA256：`26da4e920f11b48dcb47531867f66844affa254f2158b8d2f94872693de311d3`；Git blob SHA：`079d3e05192dfc37dffbd1cf5b199bed04536659`

`src/device/gemini330/G330Device.cpp` 第 80-89 行：

```cpp
G330Device::G330Device(const std::shared_ptr<const IDeviceEnumInfo> &info) : DeviceBase(info), isGmslDevice_(info->getConnectionType() == "GMSL2") {
    init();

    // check and start heartbeat after initialization is complete
    checkAndStartHeartbeat();
}

G330Device::~G330Device() noexcept {}

void G330Device::init() {
```

…（省略第 90-1195 行，非原文）…

`src/device/gemini330/G330Device.cpp` 第 1196-1231 行：

```cpp
    auto sensors = getSensorTypeList();
    for(auto &sensor: sensors) {
        auto &sourcePortInfo = getSensorPortInfo(sensor);
        if(sensor == OB_SENSOR_COLOR) {
            auto uvcPropertyAccessor = std::make_shared<LazyPropertyAccessor>([this, &sourcePortInfo]() {
                auto port     = getSourcePort(sourcePortInfo);
                auto accessor = std::make_shared<UvcPropertyAccessor>(port);
                return accessor;
            });

            propertyServer->registerProperty(OB_PROP_COLOR_AUTO_EXPOSURE_BOOL, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_GAIN_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_SATURATION_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_AUTO_WHITE_BALANCE_BOOL, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_WHITE_BALANCE_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_BRIGHTNESS_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_SHARPNESS_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_CONTRAST_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_HUE_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_GAMMA_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_POWER_LINE_FREQUENCY_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_BACKLIGHT_COMPENSATION_INT, "rw", "rw", uvcPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_COLOR_AUTO_EXPOSURE_PRIORITY_INT, "rw", "rw", uvcPropertyAccessor);
        }
        else if(sensor == OB_SENSOR_DEPTH) {
            auto uvcPropertyAccessor = std::make_shared<LazyPropertyAccessor>([this, &sourcePortInfo]() {
                auto port     = getSourcePort(sourcePortInfo);
                auto accessor = std::make_shared<UvcPropertyAccessor>(port);
                return accessor;
            });
            propertyServer->registerProperty(OB_PROP_DEPTH_GAIN_INT, "rw", "rw", uvcPropertyAccessor);

            auto vendorPropertyAccessor = std::make_shared<LazySuperPropertyAccessor>([this, &sourcePortInfo]() {
                auto accessor = getComponentT<IPropertyAccessor>(OB_DEV_COMPONENT_MAIN_PROPERTY_ACCESSOR);
                return accessor.get();
            });
```

…（省略第 1232-1299 行，非原文）…

`src/device/gemini330/G330Device.cpp` 第 1300-1301 行：

```cpp
            propertyServer->registerProperty(OB_PROP_ON_CHIP_CALIBRATION_HEALTH_CHECK_FLOAT, "r", "r", vendorPropertyAccessor);
            propertyServer->registerProperty(OB_PROP_ON_CHIP_CALIBRATION_ENABLE_BOOL, "rw", "rw", vendorPropertyAccessor);
```

…（省略第 1302-1332 行，非原文）…

`src/device/gemini330/G330Device.cpp` 第 1333-1334 行：

```cpp
    auto baseLinePropertyAccessor = std::make_shared<BaselinePropertyAccessor>(this);
    propertyServer->registerProperty(OB_STRUCT_BASELINE_CALIBRATION_PARAM, "r", "r", baseLinePropertyAccessor);
```

…（省略第 1335-2233 行，非原文）…

`src/device/gemini330/G330Device.cpp` 第 2234-2236 行：

```cpp
void G330NetDevice::initProperties() {
    auto propertyServer = std::make_shared<PropertyServer>(this);

```

…（省略第 2237-2391 行，非原文）…

`src/device/gemini330/G330Device.cpp` 第 2392-2393 行：

```cpp
    auto baseLinePropertyAccessor = std::make_shared<BaselinePropertyAccessor>(this);
    propertyServer->registerProperty(OB_STRUCT_BASELINE_CALIBRATION_PARAM, "r", "r", baseLinePropertyAccessor);
```

### src/device/component/property/PropertyServer.cpp

- 公开地址：[GitHub blob](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/component/property/PropertyServer.cpp)；原始内容：https://raw.githubusercontent.com/orbbec/OrbbecSDK_v2/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/component/property/PropertyServer.cpp
- 完整文件 SHA256：`9220511a59df739a7ada97dd9a2726b51294d4f266d48ab3bc279795f17909a2`；Git blob SHA：`242f7af233b9994acfbb71d692afbf1c8cd176d1`

`src/device/component/property/PropertyServer.cpp` 第 189-213 行：

```cpp
bool PropertyServer::isPropertySupported(uint32_t propertyId, PropertyOperationType operationType, PropertyAccessType accessType) const {
    std::lock_guard<std::recursive_mutex> lock(mutex_);
    auto                                  it = properties_.find(propertyId);
    if(it == properties_.end()) {
        return false;
    }

    OBPermissionType permission = OB_PERMISSION_DENY;
    if(accessType == PROP_ACCESS_USER) {
        permission = it->second.userPermission;
    }
    else if(accessType == PROP_ACCESS_INTERNAL) {
        permission = it->second.InternalPermission;
    }

    if(operationType == PROP_OP_READ) {
        return permission & OB_PERMISSION_READ;
    }
    else if(operationType == PROP_OP_WRITE) {
        return permission & OB_PERMISSION_WRITE;
    }
    else if(operationType == PROP_OP_READ_WRITE) {
        return permission == OB_PERMISSION_READ_WRITE;
    }

```
