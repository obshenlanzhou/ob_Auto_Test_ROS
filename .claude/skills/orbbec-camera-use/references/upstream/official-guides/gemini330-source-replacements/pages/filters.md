# Official Gemini 330 filters — captured reference

Original page: [https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Detailed%20Filter%20Reference](https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Detailed%20Filter%20Reference). Captured 2026-11-18T15:06:19.484704+00:00. This page is a substitute for a previously unavailable page; it does not prove the old page has recovered or is identical. Tables retain source HTML rows and merged-cell spans; illustrations link to their original public images.


## 


### **1. Transformation**


#### **1.1 PointCloudFilter**

**Applicable Stream:**Depth (for XYZ point cloud); Depth + Color (for RGBD point cloud, requires Depth and Color to be aligned (D2C) first, otherwise color mapping will be incorrect)

**Function:**Converts depth frames to XYZ point clouds (OB_FORMAT_POINT), or aligned depth+color frames to RGBD point clouds (OB_FORMAT_RGB_POINT, each point contains XYZ coordinates and RGB color)


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>pointFormat</p>
</td>
<td>
<p>OBFormat</p>
</td>
<td>
<p>OB_FORMAT_POINT / OB_FORMAT_RGB_POINT</p>
</td>
<td>
<p>OB_FORMAT_POINT</p>
</td>
<td>
<p>Point cloud format</p>
</td>
</tr>
<tr>
<td>
<p>decimate</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 8</p>
</td>
<td>
<p>1</p>
</td>
<td>
<p>Point cloud decimation factor. Values &gt; 1 downsample the output point cloud.</p>
</td>
</tr>
</tbody>
</table>

**Example 1: XYZ Point Cloud**

auto pointCloudFilter = std::make_shared<ob::PointCloudFilter>();

pointCloudFilter->setCreatePointFormat(OB_FORMAT_POINT);

pointCloudFilter->setCoordinateDataScaled(1.0f);



// Can pass a standalone Depth frame or a FrameSet containing a Depth frame

auto pointCloudFrame = pointCloudFilter->process(depthFrame);

if(pointCloudFrame) {

auto points = pointCloudFrame->as<ob::PointsFrame>();

// Use point cloud data ...

}

**Example 2: RGBD Point Cloud**

To generate an RGBD point cloud, the depth and color frames must be spatially aligned before being passed to PointCloudFilter. There are two alignment methods: prefer hardware D2C (better performance); if the resolution does not support hardware D2C, use the software Align Filter.

**Method 1: Hardware D2C Alignment (recommended, use when resolution supports it)**

auto pointCloudFilter = std::make_shared<ob::PointCloudFilter>();

pointCloudFilter->setCreatePointFormat(OB_FORMAT_RGB_POINT);



// Enable hardware D2C in Config. The FrameSet output by Pipeline is already aligned

std::shared_ptr<ob::Config> config = std::make_shared<ob::Config>();

config->enableVideoStream(OB_STREAM_DEPTH);

config->enableVideoStream(OB_STREAM_COLOR);

config->setAlignMode(ALIGN_D2C_HW_MODE);

pipe.start(config);



auto frameSet = pipe.waitForFrameset(100);

auto rgbdPointCloudFrame = pointCloudFilter->process(frameSet);

if(rgbdPointCloudFrame) {

auto points = rgbdPointCloudFrame->as<ob::PointsFrame>();

// Each point contains XYZ coordinates and RGB color ...

}

**Method 2: Software Align Filter (use when the resolution does not support hardware D2C)**

auto pointCloudFilter = std::make_shared<ob::PointCloudFilter>();

pointCloudFilter->setCreatePointFormat(OB_FORMAT_RGB_POINT);



auto alignFilter = std::make_shared<ob::Align>(OB_STREAM_COLOR);



// frameSet comes from Pipeline (must enable both Depth and Color streams)

auto frameSet = pipe.waitForFrameset(100);

auto alignedFrameSet = alignFilter->process(frameSet);  // FrameSet after software alignment

auto rgbdPointCloudFrame = pointCloudFilter->process(alignedFrameSet);

if(rgbdPointCloudFrame) {

auto points = rgbdPointCloudFrame->as<ob::PointsFrame>();

// Each point contains XYZ coordinates and RGB color ...

}




#### **1.2 Align**

**Applicable Stream:**Depth + Color. **Function:**Performs software-based spatial alignment between two streams, eliminating parallax offset between depth and color images. Unlike hardware D2C alignment, the Align Filter runs on the CPU, requires no hardware support, and offers more flexibility — but with higher platform resource consumption. If your device supports hardware D2C alignment, prefer it for better performance.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-descr">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>AlignType</p>
</td>
<td>
<p>OBStreamType</p>
</td>
<td>
<p>Alignment target stream type: OB_STREAM_COLOR (depth aligned to color, D2C), OB_STREAM_DEPTH (color aligned to depth, C2D)</p>
</td>
</tr>
</tbody>
</table>

// Specify the alignment target when creating (depth aligned to color)

auto alignFilter = std::make_shared<ob::Align>(OB_STREAM_COLOR);



// Ensure both Depth and Color frames exist in the FrameSet

auto depthFrame = frameSet->getFrame(OB_FRAME_DEPTH);

auto colorFrame = frameSet->getFrame(OB_FRAME_COLOR);

if(!depthFrame || !colorFrame) {

// Depth or Color frame missing, cannot perform alignment

continue;

}



// Process the FrameSet

auto alignedFrameSet = alignFilter->process(frameSet);

if(alignedFrameSet) {

auto alignedDepth = alignedFrameSet->as<ob::FrameSet>()->getFrame(OB_FRAME_DEPTH);

}


#### **1.3 FormatConvertFilter**

**Applicable Stream:**Color (YUYV/MJPG/NV12/NV21 to RGB/BGR, etc.); IR (Y16 to RGB, etc.). **Function:**Converts a frame's pixel format from one type to another. Commonly used to convert the camera's raw output format into a format directly usable by OpenCV.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-enum-value-descripti">
<tbody>
<tr>
<td>
<p><span><strong>Enum Value</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_YUYV_TO_RGB</p>
</td>
<td>
<p>YUYV → RGB</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_MJPG_TO_RGB</p>
</td>
<td>
<p>MJPG → RGB</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_MJPG_TO_BGR</p>
</td>
<td>
<p>MJPG → BGR</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_MJPG_TO_NV21</p>
</td>
<td>
<p>MJPG → NV21</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_MJPG_TO_NV12</p>
</td>
<td>
<p>MJPG → NV12</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_NV12_TO_RGB</p>
</td>
<td>
<p>NV12 → RGB</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_NV21_TO_RGB</p>
</td>
<td>
<p>NV21 → RGB</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_RGB_TO_BGR</p>
</td>
<td>
<p>RGB → BGR</p>
</td>
</tr>
<tr>
<td>
<p>FORMAT_Y16_TO_RGB</p>
</td>
<td>
<p>Y16 (IR) → RGB</p>
</td>
</tr>
</tbody>
</table>

auto formatConvertFilter = std::make_shared<ob::FormatConvertFilter>();

formatConvertFilter->setFormatConvertType(FORMAT_MJPG_TO_RGB);



auto rgbFrame = formatConvertFilter->process(colorFrame);

if(rgbFrame) {

// rgbFrame is now in RGB format, directly usable for OpenCV display

}


#### **1.4 DisparityTransform**

**Applicable Stream:**Depth. **Function:**Converts disparity maps to depth maps. The camera outputs depth data by default. This filter is only needed when you have switched to disparity-format data and need to convert it back to depth format.

**⚠ Note:**(1) Depth filters like ThresholdFilter only work on Depth data (in mm). (2) If the input is in Disparity format, it must first be converted via DisparityTransform, otherwise the filtering result will be invalid.

auto disparityTransform = std::make_shared<ob::DisparityTransform>();

auto depthFrame = disparityTransform->process(disparityFrame);


### **2. Flow Control**


#### **2.1 SequenceIdFilter**

**Applicable Stream:** Depth / IR. **Function:**Filters frames from a FrameSet by the specified sequence ID. Used with HDR. Only takes effect when the HDR Merge Filter is disabled. selectSequenceId(0) passes all frames through; selectSequenceId(1) only keeps frames with sequence ID 1.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-1">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>sequenceid</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>-1 ~ 1</p>
</td>
<td>
<p>0</p>
</td>
<td>
<p>Frame sequence ID to retain. 0 passes all frames through.</p>
</td>
</tr>
</tbody>
</table>

auto seqFilter = std::make_shared<ob::SequenceIdFilter>();

seqFilter->selectSequenceId(1);  // Only keep frames with sequence ID 1



auto filteredFrame = seqFilter->process(frameSet);


### **3. Sampling / Threshold**


#### **3.1 DecimationFilter**

**Applicable Stream:**Depth / IR / Color. **Function:**Downsamples the image by a specified factor, reducing resolution and lowering computational load for downstream processing. However, higher sampling rates result in more detail loss.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-2">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>decimate</p>
</td>
<td>
<p>uint8</p>
</td>
<td>
<p>1 ~ 8</p>
</td>
<td>
<p>2</p>
</td>
<td>
<p>Downsampling factor. For example, 2 reduces the resolution to 1/2 of the original.</p>
</td>
</tr>
</tbody>
</table>

auto decimationFilter = std::make_shared<ob::DecimationFilter>();



// Query the supported scale range

auto scaleRange = decimationFilter->getScaleRange();

std::cout << "scale range: " << (int)scaleRange.min << " ~ "

<< (int)scaleRange.max << std::endl;



decimationFilter->setScaleValue(2);  // Reduce resolution to 1/2 of original



auto outFrame = decimationFilter->process(depthFrame);

**⚠ Note:**The frame resolution changes after downsampling. Subsequent Filters or algorithms must adapt to the new resolution.

Depth effect before and after 1/2 downsampling:

[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/image.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/image.png)


#### **3.2 ThresholdFilter**

**Applicable Stream:**Depth. **Function:**Zeroes out pixels whose depth values fall outside the specified range [min, max] (in mm). Used to filter out invalid depth values that are too close or too far. Only effective on Depth data (mm), not on Disparity data.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-3">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>min</p>
</td>
<td>
<p>uint32</p>
</td>
<td>
<p>0 ~ 16000</p>
</td>
<td>
<p>0</p>
</td>
<td>
<p>Minimum valid depth value (mm)</p>
</td>
</tr>
<tr>
<td>
<p>max</p>
</td>
<td>
<p>uint32</p>
</td>
<td>
<p>0 ~ 16000</p>
</td>
<td>
<p>16000</p>
</td>
<td>
<p>Maximum valid depth value (mm)</p>
</td>
</tr>
</tbody>
</table>

auto thresholdFilter = std::make_shared<ob::ThresholdFilter>();



// Query the supported range

auto minRange = thresholdFilter->getMinRange();

auto maxRange = thresholdFilter->getMaxRange();



// Only keep depth values in the 300mm~3000mm range

thresholdFilter->setValueRange(300, 3000);



auto outFrame = thresholdFilter->process(depthFrame);




### **4. Noise Reduction**


#### **4.1 NoiseRemovalFilter**

**Applicable Stream:**Depth. **Function:**Applies clustering to the depth map to identify and filter out noisy regions. As a basic noise reduction filter that runs inside the SDK, it is enabled by default on most devices and does not need to be created manually. Use the "Recommended Filter List" to toggle its state and adjust parameters.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-4">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>min_diff</p>
</td>
<td>
<p>uint16</p>
</td>
<td>
<p>1 ~ 51200</p>
</td>
<td>
<p>256</p>
</td>
<td>
<p><span>Depth spatial filtering range. Larger values weaken the denoising effect (retaining more detail); smaller values strengthen denoising.</span></p>
</td>
</tr>
<tr>
<td>
<p>max_size</p>
</td>
<td>
<p>uint16</p>
</td>
<td>
<p>1 ~ 1000</p>
</td>
<td>
<p>80</p>
</td>
<td>
<p><span>Maximum pixel area of noise clusters. Larger values make denoising more aggressive (filtering larger noise clusters), but may reduce depth fill rate.</span></p>
</td>
</tr>
</tbody>
</table>

Depth effect before and after enabling NoiseRemovalFilter:

[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/cc1image.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/cc1image.png)[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/oL5image.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/oL5image.png)




#### **4.2 FalsePositiveFilter**

**Applicable Stream:**Depth. **Function:** Filters out erroneous depth values (ghost noise) from the depth map. This filter functionally supersedes NoiseRemovalFilter and consumes more platform resources. It is recommended to disable NoiseRemovalFilter when enabling FalsePositiveFilter.

Because this filter has too many parameters to pass individually when creating it directly, it only supports enable/disable via filter->enable(bool). No additional parameter configuration is needed. **It is strongly recommended to use the "Recommended Filter List" approach.**

auto fpFilter = std::make_shared<ob::FalsePositiveFilter>();



// Enable the filter

fpFilter->enable(true);



auto outFrame = fpFilter->process(depthFrame);

This filter consists of three sub-filters, each targeting noise in a specific scenario. Since the filtering process may misclassify and remove valid depth data, each sub-filter exposes ROI parameters to precisely control the filter's region of influence, avoiding damage to valid depth. Adjust the ROI range as needed.


#### **4.3 FalsePositiveFilter::EdgeBleedFilter**

**Function:**Filters out laterally extended erroneous depth at object edges. **Typical scenarios:**semi-outdoor window edges, overexposed outdoor sky, etc. **Rule:**Within the depth map ROI, when more than fpebfMinBleedLength consecutive pixels have identical depth values in the horizontal direction, the region is classified as edge bleed noise and filtered out. For example, setting fpebfMinBleedLength = 40 triggers filtering when more than 40 consecutive pixels have the same depth value.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-5">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>fpEdgeBleedFilterEnable</p>
</td>
<td>
<p>bool</p>
</td>
<td>
<p>0 ~ 1</p>
</td>
<td>
<p>0</p>
</td>
<td>
<p>Edge bleed filter toggle</p>
</td>
</tr>
<tr>
<td>
<p>fpebfROIMinXRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.0</p>
</td>
<td>
<p>ROI left boundary (proportion of image width, 0.0 = left <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fpebfROIMaxXRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>1.0</p>
</td>
<td>
<p>ROI right boundary (proportion of image width, 1.0 = right <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fpebfROIMinYRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.0</p>
</td>
<td>
<p>ROI top boundary (proportion of image height, 0.0 = top <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fpebfROIMaxYRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.6</p>
</td>
<td>
<p>ROI bottom boundary (proportion of image height, 1.0 = bottom <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fpebfMinBleedLength</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 256</p>
</td>
<td>
<p>40</p>
</td>
<td>
<p>Minimum consecutive bleed length (pixels). Filtering is triggered when the number of consecutive identical-depth pixels exceeds this threshold.</p>
</td>
</tr>
</tbody>
</table>

Depth effect before and after enabling EdgeBleedFilter (laterally extended noise has been filtered):

[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/ZT6image.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/ZT6image.png)

At close range, depth values are more similar. When capturing flat surfaces, false positives may cause lateral depth loss.

[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/9v4image.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/9v4image.png)




#### **4.4 FalsePositiveFilter::****TextureSparsityFilter**

**Function:**Filters out erroneous depth in low-texture scenes. **Typical scenarios:**outdoor white walls, non-overexposed sky, etc. **Rule:**Within the depth map ROI, noise regions that satisfy both of the following conditions will be filtered out:

[if !supportLists]l [endif]Average depth value of noise region < fptsfMaxNoiseLevel

[if !supportLists]l [endif]Pixel area of noise cluster < fptsfMaxSpeckleSize


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-6">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>fpTextureSparsityFilterEnable</p>
</td>
<td>
<p>bool</p>
</td>
<td>
<p>0 ~ 1</p>
</td>
<td>
<p>0</p>
</td>
<td>
<p>Low-texture filter toggle</p>
</td>
</tr>
<tr>
<td>
<p>fptsfROIMinXRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.0</p>
</td>
<td>
<p>ROI left boundary (proportion of image width, 0.0 = left <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fptsfROIMaxXRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>1.0</p>
</td>
<td>
<p>ROI right boundary (proportion of image width, 1.0 = right <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fptsfROIMinYRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.0</p>
</td>
<td>
<p>ROI top boundary (proportion of image height, 0.0 = top <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fptsfROIMaxYRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.45</p>
</td>
<td>
<p>ROI bottom boundary (proportion of image height, 1.0 = bottom <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fptsfMaxNoiseLevel</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 65535</p>
</td>
<td>
<p>6000</p>
</td>
<td>
<p>Maximum noise depth value (mm). Only removes noise with depth values below this threshold.</p>
</td>
</tr>
<tr>
<td>
<p>fptsfMaxSpeckleSize</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 65535</p>
</td>
<td>
<p>1300</p>
</td>
<td>
<p>Maximum pixel area of noise clusters. Only removes clusters smaller than this value.</p>
</td>
</tr>
</tbody>
</table>

Depth effect before and after enabling TextureSparsityFilter (noise in the sky has been filtered):

[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/h6himage.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/h6himage.png)


#### **4.5 FalsePositiveFilter::****PatternAmbiguityFilter**

**Function:**Filters out erroneous depth in repetitive texture scenes. **Typical scenarios:**fences, building windows, etc. **Rule:******Within the depth map ROI, noise regions that satisfy ALL of the following conditions will be filtered out:

[if !supportLists]l [endif]Average depth value of noise region < fppafMaxNoiseLevel

[if !supportLists]l [endif]Pixel area of noise cluster < fppafMaxSpeckleSize

[if !supportLists]l [endif]Noise cluster width < image width × fppafMaxWidthRatio

[if !supportLists]l [endif]Noise cluster height < image height × fppafMaxHeightRatio

[if !supportLists]l [endif]Noise Tolerance feature > fppafTolerance

[if !supportLists]l [endif]Noise Score feature > fppafScore


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-7">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>fpPatternAmbiguityFilterEnable</p>
</td>
<td>
<p>bool</p>
</td>
<td>
<p>0 ~ 1</p>
</td>
<td>
<p>0</p>
</td>
<td>
<p>Repetitive texture filter toggle</p>
</td>
</tr>
<tr>
<td>
<p>fppafROIMinXRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.0</p>
</td>
<td>
<p>ROI left boundary (proportion of image width, 0.0 = left <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fppafROIMaxXRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.99</p>
</td>
<td>
<p>ROI right boundary (proportion of image width, 1.0 = right <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fppafROIMinYRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.0</p>
</td>
<td>
<p>ROI top boundary (proportion of image height, 0.0 = top <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fppafROIMaxYRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.9</p>
</td>
<td>
<p>ROI bottom boundary (proportion of image height, 1.0 = bottom <span>edge</span>)</p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxNoiseLevel</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 65535</p>
</td>
<td>
<p>6000</p>
</td>
<td>
<p>Maximum noise depth value (mm). Only removes noise with depth values below this threshold.</p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxSpeckleSize</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 65535</p>
</td>
<td>
<p>4000</p>
</td>
<td>
<p>Maximum pixel area of noise clusters. Only removes clusters smaller than this value.</p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxWidthRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.3</p>
</td>
<td>
<p>Maximum noise cluster width as a proportion of image width</p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxHeightRatio</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.3</p>
</td>
<td>
<p>Maximum noise cluster height as a proportion of image height</p>
</td>
</tr>
<tr>
<td>
<p>fppafTolerance</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.0 ~ 1.0</p>
</td>
<td>
<p>0.15</p>
</td>
<td>
<p>Noise tolerance feature threshold. Only removes noise when Tolerance &gt; this value.</p>
</td>
</tr>
<tr>
<td>
<p>fppafScore</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 65535</p>
</td>
<td>
<p>50</p>
</td>
<td>
<p>Noise score threshold. Only removes noise when Score &gt; this value.</p>
</td>
</tr>
</tbody>
</table>

Depth effect before and after enabling PatternAmbiguityFilter (noise on building facades from repetitive textures has been filtered)

[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/WC9image.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/WC9image.png)


#### **4.6 FalsePositiveFilter Tuning Guide:**


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-sub-filter">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Sub-Filter</strong></span></p>
</td>
<td>
<p><span><strong>Adjustment Direction for Noise Suppression</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>fpebfMinBleedLength</p>
</td>
<td>
<p>EdgeBleedFilter</p>
</td>
<td>
<p><span>↓ Decrease for more aggressive filtering</span></p>
</td>
</tr>
<tr>
<td>
<p>fptsfMaxNoiseLevel</p>
</td>
<td>
<p>TextureSparsityFilter</p>
</td>
<td>
<p><span>↑ Increase to cover farther noise</span></p>
</td>
</tr>
<tr>
<td>
<p>fptsfMaxSpeckleSize</p>
</td>
<td>
<p>TextureSparsityFilter</p>
</td>
<td>
<p><span>↑ Increase to filter larger noise clusters</span></p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxNoiseLevel</p>
</td>
<td>
<p>PatternAmbiguityFilter</p>
</td>
<td>
<p><span>↑ Increase to cover farther noise</span></p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxSpeckleSize</p>
</td>
<td>
<p>PatternAmbiguityFilter</p>
</td>
<td>
<p><span>↑ Increase to filter larger noise clusters</span></p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxWidthRatio</p>
</td>
<td>
<p>PatternAmbiguityFilter</p>
</td>
<td>
<p><span>↑ Increase to filter wider noise clusters</span></p>
</td>
</tr>
<tr>
<td>
<p>fppafMaxHeightRatio</p>
</td>
<td>
<p>PatternAmbiguityFilter</p>
</td>
<td>
<p><span>↑ Increase to filter taller noise clusters</span></p>
</td>
</tr>
<tr>
<td>
<p>fppafTolerance</p>
</td>
<td>
<p>PatternAmbiguityFilter</p>
</td>
<td>
<p><span>↓ Decrease for more aggressive filtering</span></p>
</td>
</tr>
<tr>
<td>
<p>fppafScore</p>
</td>
<td>
<p>PatternAmbiguityFilter</p>
</td>
<td>
<p><span>↓ Decrease for more aggressive filtering</span></p>
</td>
</tr>
</tbody>
</table>




### **5. Spatial Smoothing**


#### **5.1 SpatialAdvancedFilter**

**Applicable Stream:**Depth. **Function:**Edge-preserving spatial smoothing. Controls smoothing strength and edge preservation through alpha and disp_diff parameters. Smooths depth values in flat areas while preserving object edges. This is the recommended choice for depth map spatial smoothing, but also has the highest resource usage.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-8">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>alpha</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.1 ~ 1</p>
</td>
<td>
<p>0.5</p>
</td>
<td>
<p>Current pixel weight. Larger values reduce smoothing (preserving original values). Step size: 0.01.</p>
</td>
</tr>
<tr>
<td>
<p>disp_diff</p>
</td>
<td>
<p>uint16</p>
</td>
<td>
<p>1 ~ 10000</p>
</td>
<td>
<p>160</p>
</td>
<td>
<p>Depth gradient threshold. Pixels exceeding this value are excluded from smoothing (edge protection).</p>
</td>
</tr>
<tr>
<td>
<p>radius</p>
</td>
<td>
<p>uint16</p>
</td>
<td>
<p>0 ~ 8</p>
</td>
<td>
<p>1</p>
</td>
<td>
<p>Smoothing radius. Affects the smoothing range.</p>
</td>
</tr>
<tr>
<td>
<p>magnitude</p>
</td>
<td>
<p>int</p>
</td>
<td>
<p>1 ~ 5</p>
</td>
<td>
<p>1</p>
</td>
<td>
<p>Number of iterations. More iterations produce stronger smoothing.</p>
</td>
</tr>
</tbody>
</table>

auto spatialFilter = std::make_shared<ob::SpatialAdvancedFilter>();



// Get current parameters (including defaults)

auto params = spatialFilter->getFilterParams();



// Modify parameters as needed

params.alpha     = 0.5f;

params.disp_diff = 160;

params.radius    = 2;

params.magnitude = 1;

spatialFilter->setFilterParams(params);



auto outFrame = spatialFilter->process(depthFrame);


#### **5.2 SpatialFastFilter**

**Applicable Stream:**Depth. **Function:**Fast spatial filtering based on an enhanced median smoothing algorithm. Low CPU usage, suitable for performance-sensitive scenarios.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-9">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>radius</p>
</td>
<td>
<p>uint8</p>
</td>
<td>
<p>3 ~ 5</p>
</td>
<td>
<p>3</p>
</td>
<td>
<p>Smoothing radius. Larger values increase the smoothing range. Step size: 2, so valid values are 3 or 5.</p>
</td>
</tr>
</tbody>
</table>

auto spatialFastFilter = std::make_shared<ob::SpatialFastFilter>();



// Get current parameters (including defaults)

auto params = spatialFastFilter->getFilterParams();



// Modify parameters as needed

params.radius = 2;

spatialFastFilter->setFilterParams(params);



auto outFrame = spatialFastFilter->process(depthFrame);

****


#### **5.3 SpatialModerateFilter**

**Applicable Stream:**Depth. **Function:**Based on an optimized mean smoothing algorithm, balancing processing speed and smoothing quality.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-10">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>magnitude</p>
</td>
<td>
<p>uint8</p>
</td>
<td>
<p>1 ~ 3</p>
</td>
<td>
<p>1</p>
</td>
<td>
<p>Number of iterations. More iterations produce stronger smoothing.</p>
</td>
</tr>
<tr>
<td>
<p>radius</p>
</td>
<td>
<p>uint8</p>
</td>
<td>
<p>3 ~ 7</p>
</td>
<td>
<p>5</p>
</td>
<td>
<p>Smoothing radius. Step size: 2, so valid values are 3, 5, or 7.</p>
</td>
</tr>
<tr>
<td>
<p>disp_diff</p>
</td>
<td>
<p>uint16</p>
</td>
<td>
<p>1 ~ 10000</p>
</td>
<td>
<p>160</p>
</td>
<td>
<p>Depth gradient threshold. Pixels exceeding this value are excluded from smoothing (edge protection).</p>
</td>
</tr>
</tbody>
</table>

auto spatialModFilter = std::make_shared<ob::SpatialModerateFilter>();



// Get current parameters (including defaults)

auto params = spatialModFilter->getFilterParams();



// Modify parameters as needed

params.magnitude = 2;

params.radius    = 2;

params.disp_diff = 64;

spatialModFilter->setFilterParams(params);



auto outFrame = spatialModFilter->process(depthFrame);


#### **5.4 HoleFillingFilter**

**Applicable Stream:**Depth. **Function:**Fills zero-valued hole pixels in the depth map. The fill value source depends on the selected mode.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-11">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td colspan="2">
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>hole_filling_mode</p>
</td>
<td colspan="2">
<p>OBHoleFillingMode</p>
</td>
<td>
<p>0 ~ 2</p>
</td>
<td>
<p>0 (TOP)</p>
</td>
<td>
<p>Fill mode (see table below)</p>
</td>
</tr>
<tr>
<td colspan="2">
<p><strong>Enum Value</strong></p>
</td>
<td colspan="4">
<p><strong>Description</strong></p>
</td>
</tr>
<tr>
<td colspan="2">
<p>OB_HOLE_FILL_TOP</p>
</td>
<td colspan="4">
<p>Fill with the nearest valid depth value directly above the hole</p>
</td>
</tr>
<tr>
<td colspan="2">
<p>OB_HOLE_FILL_NEAREST</p>
</td>
<td colspan="4">
<p>Fill with the nearest valid depth value from the surrounding area</p>
</td>
</tr>
<tr>
<td colspan="2">
<p>OB_HOLE_FILL_FAREST</p>
</td>
<td colspan="4">
<p>Fill with the farthest valid depth value from the surrounding area</p>
</td>
</tr>
</tbody>
</table>

auto holeFillingFilter = std::make_shared<ob::HoleFillingFilter>();

holeFillingFilter->setFilterMode(OB_HOLE_FILL_TOP);



auto outFrame = holeFillingFilter->process(depthFrame);

This filter fills all holes, which may introduce false data and is generally not recommended. However, in special scenarios where complete depth is required, you can enable it with the recommended OB_HOLE_FILL_FAREST mode.

Depth effect before and after enabling HoleFillingFilter (zero-depth regions have been filled):

[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/GWhimage.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/GWhimage.png)[![image.png](https://doc.orbbec.com/uploads/images/gallery/2026-08/scaled-1680-/jvHimage.png)](https://doc.orbbec.com/uploads/images/gallery/2026-08/jvHimage.png)


### **6. Temporal Smoothing**


#### **6.1 TemporalFilter**

**Applicable Stream:**Depth. **Function:**Fuses depth data from the current frame with historical frames for temporal smoothing, effectively suppressing inter-frame jitter noise.


<table border="1" cellspacing="0" class="MsoNormalTable" id="bkmrk-parameter-type-range-12">
<tbody>
<tr>
<td>
<p><span><strong>Parameter</strong></span></p>
</td>
<td>
<p><span><strong>Type</strong></span></p>
</td>
<td>
<p><span><strong>Range</strong></span></p>
</td>
<td>
<p><span><strong>Default</strong></span></p>
</td>
<td>
<p><span><strong>Description</strong></span></p>
</td>
</tr>
<tr>
<td>
<p>diff_scale</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.1 ~ 1</p>
</td>
<td>
<p>0.1</p>
</td>
<td>
<p>Allowed depth change ratio threshold. Pixels exceeding this ratio are excluded from fusion. Step size: 0.01.</p>
</td>
</tr>
<tr>
<td>
<p>weight</p>
</td>
<td>
<p>float</p>
</td>
<td>
<p>0.1 ~ 1</p>
</td>
<td>
<p>0.4</p>
</td>
<td>
<p>Fusion weight for the current frame. Larger values favor the original data (weaker smoothing), smaller values produce stronger smoothing. Step size: 0.01.</p>
</td>
</tr>
</tbody>
</table>

auto temporalFilter = std::make_shared<ob::TemporalFilter>();



// Query the allowed parameter range

auto diffScaleRange = temporalFilter->getDiffScaleRange();

auto weightRange    = temporalFilter->getWeightRange();



// Set parameters as needed (within the allowed range)

temporalFilter->setDiffScale(0.1f);  // Range: [diffScaleRange.min, diffScaleRange.max]

temporalFilter->setWeight(0.4f);     // Range: [weightRange.min, weightRange.max]



auto outFrame = temporalFilter->process(depthFrame);

// Note: process() may return nullptr when there is insufficient historical data in the first few frames

if(outFrame) {

// Use the processed frame

}

