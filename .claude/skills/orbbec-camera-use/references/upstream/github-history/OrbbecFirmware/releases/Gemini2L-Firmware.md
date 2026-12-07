# OrbbecFirmware · Gemini 2 L · Gemini2L-Firmware

GitHub Release · 2024-01-17T07:26:17Z · [GitHub Release](https://github.com/orbbec/OrbbecFirmware/releases/tag/Gemini2L-Firmware)

## Firmware List
| **Firmware Version** | **Minimal SDK Version**| **change note** |
| --- | ---|--- |
| v1.5.02       | v1.10.5/v2.1.1 |<br />1、Optimized RGB white balance performance.  <br />2、Fixed occasional RGB image anomalies (e.g., screen splitting or purple tint) in single-camera synchronization mode at 60fps. |
| v1.4.53       | v1.10.5/v2.1.1 |<br />1、Optimize the Color ISP effect.  |
| v1.4.48       | v1.10.5 |<br />1、Modify RGB ISP configuration to optimize and resolve image underexposure issues <br />2、Fix occasional image flickering when setting RGB gain<br />3、Resolve occasional first frame anomalies in RGB images when toggling streams in synchronized mode <br />  Notes:  open-source OrbbecSDK version unsupport this firmware |
| v1.4.42       |v1.10.5  |<br />1、Added support for Y16 format in depth data stream <br />2、Fixed the issue where AE mode setting for ir, depth, and rgb was ineffective when accessing through V4L2.<br />3、Fixed the issue where timestamp retrieval failed for ir, depth, and rgb when accessing through V4L2.  <br />  Notes:  open-source OrbbecSDK version unsupport this firmware |

- Notes
The v1.x.x version is the [closed-source OrbbecSDK version](https://github.com/orbbec/OrbbecSDK/releases).
The v2.x.x version is the [open-source OrbbecSDK version](https://github.com/orbbec/OrbbecSDK_v2/releases).

## How to upgrade firmware

1、Firmware
![image](https://github.com/orbbec/OrbbecFirmware/assets/142879755/1604f9f3-df83-4dc6-87ad-ba8542ab3469)


2、Firmware Upgrade doc
[Gemini2 Series Firmware Upgrade .pdf](https://github.com/orbbec/OrbbecFirmware/files/13960191/Gemini2.Series.Firmware.Upgrade.pdf)

3、update tools

## 附件 / Release assets

- [MFG_Mx6600_Gemini2_L_1442.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemini2L-Firmware/MFG_Mx6600_Gemini2_L_1442.bin)
- [MFG_Mx6600_Gemini2_L_1448.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemini2L-Firmware/MFG_Mx6600_Gemini2_L_1448.bin)
- [MFG_MX6600_Gemini2_L_1453.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemini2L-Firmware/MFG_MX6600_Gemini2_L_1453.bin)
- [MFG_MX6600_Gemini2_L_1502.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemini2L-Firmware/MFG_MX6600_Gemini2_L_1502.bin)
