# OrbbecFirmware · Gemini 2 · Gemini2-Firmware

GitHub Release · 2024-01-17T07:22:16Z · [GitHub Release](https://github.com/orbbec/OrbbecFirmware/releases/tag/Gemini2-Firmware)

## Firmware List
| **Firmware Version** |**Minimal SDK Version**|  **change note** |
| --- | --- | ---|
| v1.4.98       | [v1.10.22](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.10.22)/[v2.3.5](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.3.5) | <br />1、Add Depth AE ROI function. <br />2、Adjust the priority of interrupt services related to RGB data stream. |
| v1.4.92        |v1.10.5/v2.1.1 | <br />1、Fix the abnormal triggering issue of LDP. <br />2、Fix abnormal issues with switch AE and set brightness under Linux or ARM. |
| v1.4.87       |v1.10.5  |<br />1、Added support for Y16 format in depth data stream <br />2、Fixed the issue where AE mode setting for ir, depth, and rgb was ineffective when accessing through V4L2.<br />3、Fixed the issue where timestamp retrieval failed for ir, depth, and rgb when accessing through V4L2. <br />  Notes:  open-source OrbbecSDK version unsupport this firmware |

- Notes
The v1.x.x version is the [closed-source OrbbecSDK version](https://github.com/orbbec/OrbbecSDK/releases).
The v2.x.x version is the [open-source OrbbecSDK version](https://github.com/orbbec/OrbbecSDK_v2/releases).

## How to upgrade firmware

1、Firmware
![image](https://github.com/user-attachments/assets/b439b60e-7c33-4e35-9d96-63b409df11b7)


2、Firmware Upgrade doc
[Gemini2 Series Firmware Upgrade .pdf](https://github.com/orbbec/OrbbecFirmware/files/13960191/Gemini2.Series.Firmware.Upgrade.pdf)

3、update tools
https://github.com/orbbec/OrbbecSDK/releases/tag/v1.10.18

## 附件 / Release assets

- [MFG_Mx6600_Gemini2_1487.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemini2-Firmware/MFG_Mx6600_Gemini2_1487.bin)
- [MFG_Mx6600_Gemini2_1492.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemini2-Firmware/MFG_Mx6600_Gemini2_1492.bin)
- [MFG_Mx6600_Gemini2_1498.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemini2-Firmware/MFG_Mx6600_Gemini2_1498.bin)
