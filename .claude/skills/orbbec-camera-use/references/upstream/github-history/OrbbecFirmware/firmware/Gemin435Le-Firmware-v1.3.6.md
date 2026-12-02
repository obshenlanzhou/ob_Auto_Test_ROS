# Gemini 435Le · 固件版本 / firmware v1.3.6

| **Firmware Version** | **Minimal SDK Version**| **Firmware change note** |
| --- | --- | --- |
| v1.3.6       | v2.4.11 |  1、Fixed an occasional issue of timestamp deviation in multi-camera synchronization.  <br />2、Added support for independently adjusting the disparity offset value under different resolutions. Users can flexibly configure different working distances for the cameras by setting different offsets. <br /> 3、Fixed an issue where confidence data was lost when depth data was missing. <br /> 4、Completed the metadata information for the RGB MJPEG stream. <br />5、Optimized the IP configuration process: IP settings now take effect immediately without requiring a restart; added a Force IP feature; enhanced network fault tolerance—automatically switches to static IP mode when DHCP assignment fails.<br />  |

完整发布说明、升级步骤及附件 / Release notes and files: [GitHub](https://github.com/orbbec/OrbbecFirmware/releases/tag/Gemin435Le-Firmware).
