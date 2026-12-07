# Update Firmware (Gemini 330 Series)

> Source: https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Update%20Firmware%20(Gemini%20330%20Series)
> Page update time shown on site: 2025-09-15 02:27:00

## 1. Device Firmware Mode Introduction

The Gemini 330 series cameras have two modes. The first is normal mode, where the camera operates normally. The second is recovery mode, where the camera cannot function but can only perform a firmware update. By default, the device will enter normal mode. It will only enter recovery mode when it is unable to enter normal mode.

### 1.1 How to Identify the Device Mode

#### 1.1.1 Windows System

In normal mode, the device manager displays the device as follows:

[image001-8.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110142/image001-8.png>)

In normal mode, the device is displayed as follows when connected to Orbbec Viewer:

[image003-8-1024x239.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110147/image003-8-1024x239.png>)

In recovery mode, the device manager displays the device as follows:

[image005-7.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110152/image005-7.png>)

In recovery mode, the device is displayed as follows when connected to Orbbec Viewer:

[image007-6.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110157/image007-6.png>)

#### 1.1.2 Ubuntu System

In normal mode, the device information is displayed as follows when using the `lsusb` command:

[image009-6.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110202/image009-6.png>)

In normal mode, the device is displayed as follows when connected to the Orbbec Viewer:

[image011.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110208/image011.gif>)

In recovery mode, the device information is displayed as follows when using the `lsusb` command:

[image013.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110213/image013.gif>)

In recovery mode, the device is displayed as follows when connected to the Orbbec Viewer:

[image015.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110219/image015.gif>)

### 1.2 Notes

- Ensure the device has a stable power supply and stable communication during the update process.

- The camera firmware includes ISP firmware. ISP firmware will not be updated in recovery mode; it needs to be updated again after entering normal mode.

- If any failure occurs during the update process, you can repeat the update until it is successful.

## 2. Update Firmware

### 2.1 Online Update via Orbbec Viewer

1) Open Orbbec Viewer. If firmware updates are available, a notification will appear in the top right corner of the screen, indicating that new firmware is available for update.

[image017.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110225/image017.gif>)

2) Click the notification in the red box as shown above, and the following dialog box will appear.

[image019.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110231/image019.gif>)

3) Select “New Firmware Upgrade”.

[image021.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110236/image021.gif>)

4) Click “Upgrade,” and the following dialog box will appear.

[image023.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110242/image023.gif>)

5) Click “Yes.”

[image025.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110249/image025.gif>)

6) Reboot the device.

[image027.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110256/image027.gif>)

7) Confirm the firmware version number after the update.

[image029.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110302/image029.gif>)

**Notes:**

If the update process fails, you can repeat the update until it is successful.

### 2.2 Offline Update via Orbbec Viewer

The difference between offline and online updates is as follows: With online updates, the firmware is automatically downloaded from the server (downloaded to the “output/firmwareFile” directory in Orbbec Viewer), and then the device is updated. However, with offline updates, you manually select the firmware path and then proceed with the update. The interface is as follows:

[image031.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110308/image031.gif>)

After clicking “Upgrade,” the subsequent update steps are the same as the online update.

### 2.3 Code Sample

1. The firmware update reference for Orbbec SDK V1.x.x version is available in the sample at the following link: https://github.com/orbbec/OrbbecSDK/tree/main/examples/cpp/Sample-FirmwareUpgrade

2. The firmware update reference for Orbbec SDK V2.x.x version is available in the sample at the following link: https://github.com/orbbec/OrbbecSDK_v2/tree/main/examples/2.device.firmware_update

## 3. Handle Update Exception

If there is a power failure or the USB cable is unplugged during the online update process, the device may enter Recovery mode. In this case, you will need to perform an offline update using the firmware downloaded online. The path to the online firmware download is in the “output/firmwareFile” directory of Orbbec Viewer, for example, on the Windows platform, as shown in the following figure.

[image033.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110315/image033.gif>)

If the device enters Recovery mode but there is no firmware available, please download the firmware from the product’s firmware download page first. Then, follow the offline update method to perform the update.

**Notes：(Very Important)**

In Recovery mode, ISP firmware update is not supported. You need to enter Normal mode and perform the firmware update again to ensure ISP firmware matches the current system. (In Recovery mode, firmware needs to be updated twice.)

## 4. Update Orbbec Viewer

If there is a new version of Orbbec Viewer available for update, when opening Orbbec Viewer, there will be a prompt in the top right corner: “A new version of the tool can be updated.” Click on this prompt, and it will link to the download directory of Orbbec Viewer on GitHub. Please download the corresponding platform’s Orbbec Viewer.

[image035.gif](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/04/31110320/image035.gif>)

**Notes:**

Each firmware has a corresponding minimum version number of supported Orbbec Viewer. If the current Orbbec Viewer version is too low, you need to update Orbbec Viewer first to detect the prompt for the latest firmware update.
