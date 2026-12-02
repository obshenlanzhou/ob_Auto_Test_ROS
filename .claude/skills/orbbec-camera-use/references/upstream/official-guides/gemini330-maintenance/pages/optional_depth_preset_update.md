# Optional Depth Preset Update (Gemini 330 Series)

> Source: https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Optional%20Depth%20Preset%20Update%20(Gemini%20330%20Series)
> Page update time shown on site: 2026-08-11 03:33:03

## 1. Purpose

The Gemini 330 has been updated to support depth preset updates. Since the camera has limited storage for built-in Presets, we provide three optional depth preset updates. Users can download the appropriate Preset from the Depth Preset Release [LINK:https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Depth%20Preset%20Release%20(Gemini%20330%20Series)] page provided by Orbbec based on their specific application scenarios and update it to the camera for better depth performance in corresponding scenarios.

## 2. Scope

Applies to all Gemini 330 products with firmware version 1.4.60 or later, and requires SDK version 2.3.x or later.

## 3. How to Update Presets

### 3.1 How to Update Presets via Orbbec Viewer

1) After connecting the camera to Orbbec Viewer, click on Device Control, then click the Update button under Optional Depth Preset. Select the preset file you wish to update.

[DOC202504107.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/10115937/DOC202504107.png>)

Successful Update: The updated presets will then be displayed in the optional depth preset list.

[DOC202504108.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/10115930/DOC202504108.png>)

2) The Optional Depth Preset supports a maximum of three presets at a time. Each update will overwrite the previous optional depth presets.

3) Error Handling:

- If a duplicate preset is imported, a prompt will indicate that a duplicate configuration exists, and only one instance will be applied.

[DOC202504105.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/10115455/DOC202504105.png>)

- If the firmware version is unsupported or the imported preset does not match the device, the following error message will appear: “Error! The preset data doesn’t match the device! Please select again.”

[DOC202504106.png](<https://new-orbbec3d-s3.s3.amazonaws.com/wp-content/uploads/2025/03/10115448/DOC202504106.png>)

### 3.2 How to Update Presets via SDK

Refer to the sample code: GitHub Sample Link

### 
