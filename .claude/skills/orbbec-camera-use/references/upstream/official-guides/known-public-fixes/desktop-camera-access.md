# Desktop camera authorization and device restart: source notes

Reviewed 2026-11-13. These are paraphrased source notes and version conditions, not runtime acceptance. Operational steps live in [platform installation](../../../knowledge/tasks/platform-installation.md#macos的相机授权与opencv打开失败) and [USB recovery](../../../knowledge/troubleshooting/usb-connection.md#windows目标设备的pnp软件重启).

## macOS authorization

- [Apple: authorization for media capture](https://developer.apple.com/documentation/bundleresources/requesting-authorization-for-media-capture-on-macos) describes per-app camera consent on macOS10.14+, the usage-description key, four authorization states, and the asynchronous grant callback. It also states that an unscoped `tccutil reset Camera` resets camera authorization for all apps; it is not the normal per-app grant workflow.
- [Apple: camera access settings](https://support.apple.com/en-hk/guide/mac-help/mchlf6d108da/mac) describes the per-app control under Privacy & Security → Camera. Check the target system's UI and the actual responsible app.
- [OpenCV4.13.0 AVFoundation source](https://github.com/opencv/opencv/blob/4.13.0/modules/videoio/src/cap_avfoundation_mac.mm), `CvCaptureCAM::startCaptureDevice`, lines318–358: the denied branch returns failure; another unauthorized branch may issue the asynchronous request and run the main loop for0.1seconds, but still returns failure. `OPENCV_AVFOUNDATION_SKIP_AUTH` changes whether OpenCV asks, not whether the OS authorizes capture. This note does not claim that all historical wheels used these exact bytes.

The examined OpenCV file has Git blob `5ba1c01c60b38e77c1ef3bc7aab91b5029f14446` and SHA256 `e2de8d176f456913b71a967b46eb5fcfe5db8e1804336ded4150e65d0a0f9d85`. No full OpenCV source tree or new camera application is bundled by this note.

## Windows device restart

- [Microsoft: PnPUtil syntax](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/pnputil-command-syntax): `/enum-devices /instanceid ... /relations` is available from Windows10 version1903; `/restart-device <instance ID>` from version2004. Administrator execution is documented. `/deviceid` targets all matching device IDs, while `/reboot` may reboot the system. Target-version help remains authoritative for additional flags.
- [Microsoft: Get-PnpDeviceProperty](https://learn.microsoft.com/en-us/powershell/module/pnpdevice/get-pnpdeviceproperty): query by device instance ID and named property keys. Property readback describes PnP state, not camera payload.
- [Microsoft: DEVPKEY_Device_Parent](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-parent) describes the parent device instance ID. For a non-present device on Windows8+, a missing former parent can instead yield the device-tree root. Recheck current presence and relationships; do not automatically restart the returned parent or treat interfaces, composite devices and hubs as interchangeable.

These OS tools support a scoped recovery attempt; they do not establish the cause of a camera fault, guarantee recovery, or replace application stop/reopen and independent data checks.
