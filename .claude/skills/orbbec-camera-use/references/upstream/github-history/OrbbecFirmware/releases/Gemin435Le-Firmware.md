# OrbbecFirmware · Gemini 435Le · Gemin435Le-Firmware

GitHub Release · 2025-06-27T03:31:19Z · [GitHub Release](https://github.com/orbbec/OrbbecFirmware/releases/tag/Gemin435Le-Firmware)

## Firmware List
| **Firmware Version** | **Minimal SDK Version**| **Firmware change note** |
| --- | ---|--- |
| v1.3.19       | [v2.8.6](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.8.6) |  1、Optimized RGB data stream latency and stabilized frame interval timing.  <br />2、Added support for configuring the gateway IP address of the camera to 0.0.0.0, which designates that the camera and host are on the same subnet, eliminating the need for routing. <br /> 3、 Fixed intermittent timestamp desynchronization between depth and color frames acquired from the same software trigger, which could cause large timestamp offsets.. <br />  |
| v1.3.11       | [v2.5.5](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.5.5) |  1、Fixed the issue where the hardware trigger command was not effective.  <br />2、Solved the anomaly that could cause the device to become unresponsive when enabling the hardware Depth-to-Color alignment function at 1280×800 resolution. <br /> 3、In Dimensioning mode, the default precision unit has been adjusted to 1mm. <br /> 4、Adjusted the frame ID counting logic for the RGB image, with the default initial value now set to 1. <br />5、Added the RGB ROI target brightness setting function, allowing users to specify the target brightness within a region.<br /> 6、Optimized the network IP configuration process and DHCP logic.<br /> |
| v1.3.6       | v2.4.11 |  1、Fixed an occasional issue of timestamp deviation in multi-camera synchronization.  <br />2、Added support for independently adjusting the disparity offset value under different resolutions. Users can flexibly configure different working distances for the cameras by setting different offsets. <br /> 3、Fixed an issue where confidence data was lost when depth data was missing. <br /> 4、Completed the metadata information for the RGB MJPEG stream. <br />5、Optimized the IP configuration process: IP settings now take effect immediately without requiring a restart; added a Force IP feature; enhanced network fault tolerance—automatically switches to static IP mode when DHCP assignment fails.<br />  |
| v1.3.2       | v2.4.8 |  1、First Official Firmware Version.  <br />2、Improve the depth effect of AMR Perception & Dimensioning mode. <br /> 3、Add a new feature to adjust the minimum working distance by configuring an offset. <br /> 4、Add a new feature to support dynamic adjustment of confidence thresholds and enable retrieval of depth confidence maps. <br />5、Enhance firmware stability.<br />【Caution】If the device firmware is older than V1.3.2, you must upgrade to V1.3.2 to ensure design image performance and user experience. <br />  |

## How to upgrade firmware

1、Firmware
<img width="1234" height="305" alt="image" src="https://github.com/user-attachments/assets/16f84ada-45f8-4e21-b092-48eccdf3038d" />

2、Firmware Upgrade doc
https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_Firmware_Upgrade_Guide.pdf

3、Update tool (OrbbecViewer_v2.8.6)
https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.8.6

## 附件 / Release assets

- [Gemini435Le_Firmware_Upgrade_Guide.pdf](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_Firmware_Upgrade_Guide.pdf)
- [Gemini435Le_Firmware_v1.3.2.zip](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_Firmware_v1.3.2.zip)
- [Gemini435Le_V1.3.06_OTA.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_V1.3.06_OTA.bin)
- [Gemini435Le_V1.3.11_OTA.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_V1.3.11_OTA.bin)
- [Gemini435Le_V1.3.19_OTA.bin](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_V1.3.19_OTA.bin)
