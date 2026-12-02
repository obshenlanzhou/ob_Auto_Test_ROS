# Femto Mega quick start (en)

Source: https://www.orbbec.com/documentation-mega/setup-mega/

Capture 2026-11-18; extracted text and image references, layout and tables require verification. Original: [HTML](https://www.orbbec.com/documentation-mega/setup-mega/).

This quickstart provides guidance on how to set up your Femto Mega, including how to test 3D camera stream visualization and use associated capabilities.
1. System Requirements
Review the
Hardware Specifications
to verify your host computer configuration meets all minimum requirements for Femto Mega.
2. Set up Hardware
Note: Make sure to remove the protective film from the camera prior to use.
Insert the power connector into the power jack on the back of the device. Connect the USB power adapter to the other end of the cable, then plug the adapter into a power outlet.
Connect one end of the USB data cable to the device and the other end to a USB 3.0 port on your PC.
Note: For best results, connect cables directly to the device and computer. Avoid extenders or additional adapters in connections.
Verify the power indicator LED (next to the USB cable) is solid white.
It takes a few seconds for the device to power on. The device is ready for use when the streaming LED indicator on the front goes out.
For details on the power indicator LED, see
Hardware Specifications
.
[Image 1](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2024/01/05015211/image-2.png>)
3. Download the SDK
Go to the
Orbbec SDK and K4A Wrapper
download link.
Install the SDK on your PC.
4. Update Firmware
The latest firmware version is required for the SDK to function properly. To check and update the firmware version, follow the steps in
Update Femto Mega Firmware
.
5. Verify Device Streams Data
Launch the
K4A Viewer Tool
, either from the command line or by double clicking.
In the Femto Mega Viewer, select “Open Device” > “Start”.
[Image 2](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2023/12/04083718/202312041-e1701679272579.png>)
Verify the tool visualizes each sensor stream:
Depth camera
Color camera
Infrared camera
IMU
[Image 3](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2023/12/04083723/202312042.png>)
Femto Mega setup is now complete. You can now start developing applications.
If you encounter any issues, check out
Femto Mega Troubleshooting
.
6. Next Steps
With your Femto Mega up and running, you can also learn how to:
Record data to file

## Official linked resources

- [Hardware Specifications](https://doc.orbbec.com/documentation/Orbbec%20Femto%20Mega%20Documentation/Femto%20Mega%20Hardware%20Specifications)
- [Orbbec SDK and K4A Wrapper](https://doc.orbbec.com/documentation/Orbbec%20Femto%20Mega%20Documentation/Orbbec%20SDK%20and%20K4A%20Wrapper%20Download%20(Femto%20Mega))
- [Update Femto Mega Firmware](https://doc.orbbec.com/documentation/Orbbec%20Femto%20Mega%20Documentation/Femto%20Mega%20Firmware%20Upgrade%20Instructions)
- [K4A Viewer Tool](https://doc.orbbec.com/documentation/Orbbec%20Femto%20Mega%20Documentation/K4A%20Viewer%20for%20Femto%20Mega)
- [Femto Mega Troubleshooting](https://doc.orbbec.com/documentation/Orbbec%20Femto%20Mega%20Documentation/Known%20Issues%20and%20Troubleshooting%20for%20Femto%20Mega)
- [Record data to file](https://doc.orbbec.com/documentation/Orbbec%20Femto%20Mega%20Documentation/K4A%20Wrapper%20Recording%20File%20Format%20(Femto%20Mega))
