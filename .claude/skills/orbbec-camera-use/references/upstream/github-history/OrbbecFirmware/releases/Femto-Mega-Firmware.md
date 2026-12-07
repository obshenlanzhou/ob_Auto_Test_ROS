# OrbbecFirmware · Femto Mega · Femto-Mega-Firmware

GitHub Release · 2023-12-20T08:08:36Z · [GitHub Release](https://github.com/orbbec/OrbbecFirmware/releases/tag/Femto-Mega-Firmware)

## Firmware List
| **Firmware Version** |**Minimal SDK Version**|  **change note** |
| --- | --- | ---|
| [v1.3.2](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/FemtoMega_20261019154935_v1.3.2_cbdecb6-543c526.tbz2)      | [v2.1.1](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.1.1)/[v1.10.16](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.10.16)  | <br />1、Fixed an issue where timestamp baselines differed between USB and Ethernet modes after timestamp reset was enabled.<br />2、Fixed an issue where previously set exposure and gain did not take effect after disabling AE for Color.<br />  Notes: Firmware version v1.3.2 requires OrbbecSDK version v1.10.16/v2.1.1 or above.<br/>|
| v1.3.1      | [v2.1.1](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.1.1)/[v1.10.16](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.10.16)  | <br />1、Due to the upgrade of NVIDIA Jetson Nano core board, upgrade to firmware V1.3.1 for new hardware support (fully backward compatible with older hardware), [DownLoad PCN](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/PCN_Firmware.update.enables.integration.with.Updated.NVIDIA.Jetson.Nano.pdf) .<br />  Notes: Firmware version v1.3.1 requires OrbbecSDK version v1.10.16/v2.1.1 or above.<br/>|
| v1.3.0       | [v2.1.1](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.1.1)/[v1.10.16](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.10.16)    | <br />1、Add soft trigger mode <br />2、Modify MJPG streaming to Orbbec’s proprietary protocol and add support for 4K and 1440p resolutions <br />  Notes: Firmware version v1.3.0 requires OrbbecSDK version v1.10.16/v2.1.1 or above.<br/>|
| v1.2.9      | [v1.10.8](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.10.8) | <br />1、Change the timestamp unit to microseconds <br />2、Enhance the MCU Vsync IN by adding a 1us filter. <br />  Notes: Firmware version v1.2.9 requires OrbbecSDK version v1.10.8 or above. K4a Wrapper v1.10.2 or above<br/>|
| v1.2.8      | [v1.9.3](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.9.3) | <br />1、Update IMU timestamp unit to microseconds. <br />2、Fix IMU timestamp duplication issue. <br />3、Fix gateway retrieval issue under certain mask configurations. <br />  Notes: Firmware version v1.2.8 requires OrbbecSDK version v1.9.3 or above. <br/>|
| v1.2.7     | [v1.8.3](https://github.com/orbbec/OrbbecSDK/releases/tag/v1.8.3) | <br />1、Fixed some computer USB recognition issues and resolved the problem of no streaming on USB 2.0. <br />2、Fixed memory leak issue in D2C (Depth-to-Color) alignment. <br />3、Added timestamp reset functionality. <br />4、Fixed timestamp overflow issue. <br />5、Other bug fixes. <br/>|

- Notes
The v1.x.x version is the [closed-source OrbbecSDK version](https://github.com/orbbec/OrbbecSDK/releases).
The v2.x.x version is the [open-source OrbbecSDK version](https://github.com/orbbec/OrbbecSDK_v2/releases).

## How to upgrade firmware
### update tool and documentation
Notes:  Femto Mega only supports upgrading using the Linux version (ubuntu 16.04 or above)of OrbbecViewer.

Please download the firmware, upgrade tool, and upgrade documentation, and then follow the upgrade documentation to perform firmware upgrades.

<img width="1229" height="448" alt="image" src="https://github.com/user-attachments/assets/0e7bc583-9efa-4c2d-9cfd-f54260b92c42" />

## 附件 / Release assets

- [Femto.Mega.Firmware.Upgrade.Instructions.pdf](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/Femto.Mega.Firmware.Upgrade.Instructions.pdf)
- [FemtoMega_20231030091621_v1.2.7_fcf3fdf-489cbcd.tbz2](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/FemtoMega_20231030091621_v1.2.7_fcf3fdf-489cbcd.tbz2)
- [FemtoMega_20240103153450_v1.2.8_2b5db3b-489cbcd.tbz2](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/FemtoMega_20240103153450_v1.2.8_2b5db3b-489cbcd.tbz2)
- [FemtoMega_20240322175935_v1.2.9_eadb441-543c526.tbz2](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/FemtoMega_20240322175935_v1.2.9_eadb441-543c526.tbz2)
- [FemtoMega_20240920152018_v1.3.0_c9006d4-543c526.tbz2](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/FemtoMega_20240920152018_v1.3.0_c9006d4-543c526.tbz2)
- [FemtoMega_20250321140536_v1.3.1_e80bcce-543c526.tbz2](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/FemtoMega_20250321140536_v1.3.1_e80bcce-543c526.tbz2)
- [FemtoMega_20261019154935_v1.3.2_cbdecb6-543c526.tbz2](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/FemtoMega_20261019154935_v1.3.2_cbdecb6-543c526.tbz2)
- [OrbbecViewer_v1.9.3_202401121537_linux_x64_release.zip](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/OrbbecViewer_v1.9.3_202401121537_linux_x64_release.zip)
- [PCN_Firmware.update.enables.integration.with.Updated.NVIDIA.Jetson.Nano.pdf](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/PCN_Firmware.update.enables.integration.with.Updated.NVIDIA.Jetson.Nano.pdf)
