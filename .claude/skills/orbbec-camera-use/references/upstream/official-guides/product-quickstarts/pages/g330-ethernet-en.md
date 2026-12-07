# Gemini 330 Ethernet (en)

Source: https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Gemini%20330%20Series%20Quickstart%20Guide%20(Ethernet)

Captured 2026-11-18; extracted text and diagrams, layout and tables require original verification. [Captured HTML](https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Gemini%20330%20Series%20Quickstart%20Guide%20(Ethernet)).

1. What's in The Box for Gemini 335Le?
[Image 1](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085605/image202503161.png>)
[Image 2](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085613/image202503162.png>)
2. Connect the Orbbec Camera
A. Connect the camera using PoE (Power over Ethernet) for power supply.
Secure the camera onto the tripod, as illustrated in Step 1 below.
If a PoE switch is available, the camera can be powered via the same Ethernet (M12) data cable for data transfer.
Remove the camera’s M12 interface protective cover and connect the Data cable to the M12 interface on the camera.Use an appropriate mounting tool to achieve the specified torque：
M12 torque wrench
[Image 3](<https://doc.orbbec.com/uploads/images/gallery/2026-04/scaled-1680-/G5Cimage.png>)
Plug the RJ45 end of the data cable into the PoE Switch.
Connect the host to the PoE switch using a standard RJ45 Ethernet cable (the port used for
the PC connection does not need to be PoE capable).
[Image 4](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085620/image202503163.png>)
Configuration
Hardware Requirement
In the product retail package
Hardware Requirement
To be provided by the user
PoE-powered,
Host with Ethernet Port
Gemini 335Le camera
Gemini 335Le
data cable (2m)
PoE switch or PoE injector
(
IEEE 802.3af/at compliant
), reference product:
PD-3501G/AC-US Microchip Technology | Power Supplies – External/Internal (Off-Board) | DigiKey
POE150S | Omada PoE Injector | TP-Link
Note: depending on your selected PoE switch/PoE injector, a power cable for it may be required. Please ensure the selected cable complies with your regional power supply standards.
Gigabit Ethernet cable
<10m,
Cat5e or higher
T568B-to-T568B or T568A-to-T568A standard compliant
10m+,
Cat6 or higher
T568B-to-T568B or T568A-to-T568A standard compliant
PoE-powered,
Host without Ethernet Port
In addition to the ‘PoE-powered, Host with Ethernet port’ configuration, a USB-to-Gigabit Ethernet adapter is required and to be provided by the user.
B. Connect the camera using a DC power supply.
Secure the camera onto the tripod, as illustrated in Step 1 below.
Remove the camera’s M12 interface protective cover and connect the Data cable to the M12 interface on the camera.
Remove the camera’s M8 interface protective cover and connect the Power cable to the M8 interface on the camera. Use an appropriate mounting tool to achieve the specified torque：
M8 torque wrench
[Image 5](<https://doc.orbbec.com/uploads/images/gallery/2026-04/scaled-1680-/M21image.png>)
Use the red-labeled “POWER IN 9- 24V” pin and the black-labeled “POWER GND” pin to connect a 9- 24V DC power source.
Plug the RJ45 end of the data cable into the host or the network gateway to which the host is connected.
[Image 6](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085626/image202503164.png>)
Configuration
Hardware Requirement
In the product retail package
Hardware Requirement
To be provided by the user
DC-powered,
Host with Ethernet Port
Gemini 335Le camera
Gemini 335Le data cable
(2m)
Gemini 335Le power cable
(2m)
DC power supply (output: 9-24V
,
current: ≥1A)
If a power extension cord is required, make sure the current and voltage received by the camera’s original power cord harness meet the power supply requirements in its datasheet.
DC-powered,
Host without Ethernet Port
In addition to the ‘DC-powered, Host with Ethernet port’ configuration, a USB-to-Gigabit Ethernet adapter is required and to be provided by the user.
3. Get Orbbec Viewer
Select and download the corresponding Orbbec Viewer based on your system and version.
https://www.orbbec.com/developers/orbbec-sdk/
[Image 7](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085631/image202503165.png>)
4. Environment Preparation Instructions
For detailed network environment configuration instructions, please refer to https://www.orbbec.com/docs/gemini-335le-quick-start/
5. Launch Orbbec Viewer
For detailed instructions, please refer to the Orbbec Viewer tutorial video below .
https://www.youtube.com/@Orbbec3d
[Image 8](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085635/image202503166.png>)
6. Network Environment Configuration on the Host
A. Linux Platform
1. Environment Preparation
1.1 Linux x86_64 /Arm64 Ubuntu 20.04+;
1.2 Connect directly using either the Ethernet port on the host/switch or through a USB-to-Ethernet adapter.
2. Environment Configuration
The default IP address for the Gemini 335Le device is 192.168.1.10. The device can be directly connected to the host or via a network switch. Please adjust the host’s local network interface to be on the same network segment as the Gemini 335Le device for proper recognition. Once the sub-net is adjusted, you can access the Gemini 335Le network device using the Orbbec Viewer tool or SDK.
Modify the local network segment to match the same sub-net as the Gemini 335Le device.
[Image 9](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085727/image2025031614.png>)
3. Recommend Configuration
(1) If, after configuring the network environment as described in section “2.2”, the Orbbec Viewer tool fails to recognize the Gemini 335Le network device, you should check whether the Wi-Fi connection is enabled. If Wi-Fi is enabled, it needs to be turned off first. Then, re-enable the local network connection or power cycle the network device, and it should be recognized.
[Image 10](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085731/image2025031615.png>)
(2) Due to differences in system networks and power management across platforms, packet loss may occur to varying degrees during the process of stream capture on the host machine, which can result in the frame rate not meeting expectations. Therefore, before using the Gemini 335Le device on different platforms, it is essential to configure and verify the platform and system settings to avoid issues like frame loss.
Computer Power Configuration:
[Image 11](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085737/image2025031616.png>)
Computer Network Card Configuration:
[Image 12](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085742/image2025031617.png>)
Firewall Configuration:
The firewall on Ubuntu is disabled by default. Ubuntu uses Uncomplicated Firewall (UFW) as the default firewall management tool, and UFW is disabled by default. If it is enabled, the user needs to manually configure it to be turned off. Before using Orbbec Viewer, make sure that the firewall is disabled.
4. Start Orbbec Viewer for Experiencing
Once the environment and configurations are properly set up as described in the previous sections, you can start experiencing the Gemini 335Le by launching the provided Orbbec Viewer tool for Linux/Arm platforms, as shown in the image below:
Open the Orbbec Viewer tool, select the Gemini 335Le network device you want to open, and click Open:
[Image 13](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/16085750/image2025031618.png>)
Once the device is successfully loaded, the detailed functionality window will appear, allowing you to start the experience:
[Image 14](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/17111741/G335Le1.png>)
B. Windows Platform
1. Environment Preparation
1.1 Windows 10 or above platforms, x64 operating system, 8/16GB or above memory;
1.2 Connect directly using either the Ethernet port on the host/switch or through a USB-to-Ethernet adapter.
2. Network Configuration
The default IP address for the G335Le device is
192.168.1.10
.
The device can be directly connected to the host or via a network switch.
Please adjust the host’s local network interface to be on the same network segment as the G335Le device for proper recognition.
Once the host is in the same network segment, the G335Le device can be accessed using either the
Orbbec
Viewer
tool or the SDK.
Modify the IP address to be in the same network segment:
[Image 15](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/18022913/CD15D553-E5B3-4197-ADF5-8FA52D7FB974.png>)
3. Recommend
Configuration
Due to differences in system networks and power management across platforms, packet loss may occur to varying degrees during the process of stream capture on the host machine, which can result in the frame rate not meeting expectations. Therefore, before using the G335Le device on different platforms, it is essential to configure and verify the platform and system settings to avoid issues like frame loss.
Computer power configuration:
[Image 16](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/18023024/727e135c532cdd728d7cd610a511454b.png>)
(2) Computer network card configuration:
[Image 17](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/18023051/image.png>)
(3) Computer firewall configuration:
To allow
Orbbec Viewer
to communicate through
Windows Defender Firewall
, follow the path below: Control Panel\System and Security\Windows Defender Firewall
[Image 18](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/18023126/image20250618.png>)
[Image 19](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/18023202/670DBE52-D267-426a-B3BA-D9B188746225.png>)
4. Start
Orbbec Viewer for
Experiencing
Once the environment and configurations are properly set up as described in the previous sections, you can start experiencing the G335Le by launching the provided Orbbec
Viewer tool on Windows platforms, as shown in the image below:
Open the Orbbec
Viewer tool, select the G335Le network device you want to open, and click Open:
[Image 20](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/18023229/image202506182.png>)
Once the device is successfully loaded, the detailed functionality window will appear, allowing you to start the experience:
[Image 21](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/18023251/image202506183.png>)

## Official linked resources

- [M12 torque wrench](https://us.rs-online.com/catalogsearch/result/?q=M12+torque+wrench+set+AF+13)
- [PD-3501G/AC-US Microchip Technology | Power Supplies – External/Internal (Off-Board) | DigiKey](https://www.digikey.com/en/products/detail/microchip-technology/PD-3501G-AC-US/3992860)
- [POE150S | Omada PoE Injector | TP-Link](https://www.omadanetworks.com/us/business-networking/omada-accessory-poe-adapter/poe150s/)
- [M8 torque wrench](https://us.rs-online.com/catalogsearch/result/?q=M8+torque+wrench)
- [https://www.orbbec.com/developers/orbbec-sdk/](https://www.orbbec.com/developers/orbbec-sdk/)
- [https://www.youtube.com/@Orbbec3d](https://www.youtube.com/@Orbbec3d)
