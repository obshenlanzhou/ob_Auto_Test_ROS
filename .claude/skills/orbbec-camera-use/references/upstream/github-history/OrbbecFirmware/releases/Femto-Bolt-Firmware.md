# OrbbecFirmware · Femto Bolt · Femto-Bolt-Firmware

GitHub Release · 2023-12-13T09:40:42Z · [GitHub Release](https://github.com/orbbec/OrbbecFirmware/releases/tag/Femto-Bolt-Firmware)

## Firmware List
| **Firmware Version** | **Minimal SDK Version** | **change note** |
| --- |-----| --- |
| v1.1.3       |  v1.10.2/v2.1.1   | <br />1、Added support for displaying the latest PCBA hardware version V1.3<br />2、Added software restart capability for USB re‑enumeration, eliminating the need for physical re‑plugging <br />3、Improved RGB and IMU synchronization<br />**Notes： The firmware version v1.1.3 needs to be used with OrbbecSDK v1.10.2(v2.1.1) or above，K4a Wrapper v1.9.4 or above**|
| v1.1.2     | v1.10.2/v2.1.1  | <br />1、add 1080P/960P YUYV format<br />2、add 2880*2160 MJPG format with D2C support <br />3、fix timestamp overflow issue<br />**Notes： The firmware version v1.1.2 needs to be used with OrbbecSDK v1.10.2(v2.1.1) or above，K4a Wrapper v1.9.4 or above**|
| v1.1.0    | v1.9.5  | <br />1、Optimize the RGB switch streaming time. <br />2、Add a reset function when USB is misidentified as USB 2.0. <br />3、Fix the intermittent watchdog abnormality during the upgrade process. <br /> 4、Change the IMU timestamp unit to microseconds.  <br />  **Notes： The firmware version v1.1.0 needs to be used with OrbbecSDK v1.9.5 or above, K4a Wrapper 1.9.2 or above**|
| v1.0.9    |  v1.8.3   | <br />1、Fix the issue of interference between the synchronization clear signal and the Vsync synchronization signal. <br />2、Fix the timestamp synchronization issue for Femto Bolt. <br />3、Release MCU version V1.0.6.  |

## How to upgrade firmware
### update tool and documentation
*Notes:  Femto Bolt only supports upgrading using the Windows version of OrbbecViewer.

*Please download the firmware, upgrade tool, and upgrade documentation, and then follow the upgrade documentation to perform firmware upgrades.

<img width="1110" height="304" alt="image" src="https://github.com/user-attachments/assets/84735163-c06e-483d-bb53-5bf323f2e3fe" />


*After the upgrade is completed, please click "Reboot".
![image](https://github.com/orbbec/OrbbecFirmware/assets/142879755/98f30212-4af1-44c0-8f33-97e16b5c5996)

## 附件 / Release assets

- [FemtoBolt_v1.0.9_20231109152147_968a209.zip](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Bolt-Firmware/FemtoBolt_v1.0.9_20231109152147_968a209.zip)
- [FemtoBolt_v1.1.0_20240201194026_c448d76.zip](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Bolt-Firmware/FemtoBolt_v1.1.0_20240201194026_c448d76.zip)
- [FemtoBolt_v1.1.2_20240529114256_8d9b352.zip](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Bolt-Firmware/FemtoBolt_v1.1.2_20240529114256_8d9b352.zip)
- [FemtoBolt_v1.1.3.zip](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Bolt-Firmware/FemtoBolt_v1.1.3.zip)
- [OrbbecViewer_v1.10.2_202404292010_win_x64_release.zip](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Bolt-Firmware/OrbbecViewer_v1.10.2_202404292010_win_x64_release.zip)
- [Update.Femto.Bolt.Firmware.pdf](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Bolt-Firmware/Update.Femto.Bolt.Firmware.pdf)
