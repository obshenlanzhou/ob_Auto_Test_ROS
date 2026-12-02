# Official Gemini 330 presets — captured reference

Original page: [https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Depth%20Presets%20for%20Orbbec%20Gemini%20330%20Series%203D%20Cameras](https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Depth%20Presets%20for%20Orbbec%20Gemini%20330%20Series%203D%20Cameras). Captured 2026-11-18T15:06:19.484704+00:00. This page is a substitute for a previously unavailable page; it does not prove the old page has recovered or is identical. Tables retain source HTML rows and merged-cell spans; illustrations link to their original public images.




### **A - Overview**

The Orbbec Viewer tool and Orbbec SDK, as well as wrappers (for instance ROS 1 Wrapper, ROS 2 Wrapper, etc.), supports diverse predefined depth presets which should be selected appropriately according to the dedicated use cases and can provide users with more favorable depth performance in comparison to using a universal depth configuration.
The predefined presets are listed in a table below. The table includes major features for each predefined depth preset, along with recommend use cases.

Users of Gemini 330 series cameras can also modify relevant depth settings and save a customized depth preset. All the settings can be selected via the tool's menu of Orbbec Viewer. We use machine learning algorithms and capture of ground truth datasets to optimize presets for certain conditions, and we may add more presets in the future.
The key to obtain a good depth performance is to start from our recommended depth defaults

- [if !supportLists][endif]Gemini 335: 1280 x 800 @30fps, with auto-exposure enabled, post-processing with default settings.
- [endif]Gemini 330: 1280 x 800 @30fps, with auto-exposure enabled, post-processing with default settings.
- [if !supportLists][endif]Gemini 336: 1280 x 800 @30fps, with auto-exposure enabled, post-processing with default settings.
- [if !supportLists][endif]Gemini 335L: 1280 x 800 @30fps, with auto-exposure enabled, post-processing with default settings.
- [endif]Gemini 330L: 1280 x 800 @30fps, with auto-exposure enabled, post-processing with default setting
- [if !supportLists][endif]Gemini 336L: 1280 x 800 @30fps, with auto-exposure enabled, post-processing with default settings.
- [if !supportLists][endif]Gemini 335Lg:1280 x 800 @30fps, with auto-exposure enabled, post-processing with default settings.
- [if !supportLists][endif]Gemini 335Le: 1280 x 800 @15fps, with auto-exposure enabled, post-processing with default settings.
- Gemini 338Le: 1280 x 800 @15fps, with auto-exposure enabled, post-processing with default settings.
- Gemini 338Lg: 1280 x 800 @30fps, with auto-exposure enabled, post-processing with default settings.
If you have poor depth performance, please try manual exposure first and adjust exposure value of depth sensor. Keep depth sensor gain value as low as possible (preferably 16) and adjust laser power as necessary.


### **B - Supported Devices**

Gemini 330 series, including Gemini 335, Gemini 330, Gemini 336, Gemini 335L, Gemini 330L, Gemini 336L, Gemini 335Lg and Gemini 335Le.


### **C - Table of Predefined Presets**


<table border="1" cellspacing="0" class="17">
<tbody>
<tr>
<td>
<p><span><strong>Preset</strong></span></p>
</td>
<td>
<p><span><strong>Features</strong></span></p>
</td>
<td>
<p><span><strong>Recommended use cases</strong></span></p>
</td>
<td>
<p><span><strong>Supported Devices</strong></span></p>
</td>
</tr>
<tr>
<td>
<p><strong>Default</strong></p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Best visual perception</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Overall good performance in accuracy, fill rate, tiny objects, etc.</p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Generic</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Robotics</p>
</td>
<td>
<p>Gemini 335/336/330</p>
<p>Gemini 335L/336L/330L</p>
<p>Gemini 335Lg/338Lg</p>
<p>Gemini 335Le/338Le</p>
</td>
</tr>
<tr>
<td>
<p><strong>Hand</strong></p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Clear hand and finger edges</p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Gesture recognition</p>
</td>
<td>
<p>Gemini 335/330</p>
<p>Gemini 335L/330L</p>
<p>Gemini 335Lg</p>
</td>
</tr>
<tr>
<td>
<p><strong>High</strong></p>
<p><strong>Accuracy</strong></p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Depth of high confidence</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Barely noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Lower fill rate</p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Collision avoidance</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Object scanning</p>
</td>
<td>
<p>Gemini 335/336/330</p>
<p>Gemini 35L/336L/330L</p>
<p>Gemini 335Lg/338Lg</p>
<p>Gemini 335Le/338Le</p>
</td>
</tr>
<tr>
<td>
<p><strong>High</strong></p>
<p><strong>Density</strong></p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Higher fill rate</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->More tiny objects</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->May suffer from noise depth values</p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Object recognition</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Pick &amp; place</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Foreground &amp; background manipulation</p>
</td>
<td>
<p>Gemini 335/330</p>
<p>Gemini 335L/330L  </p>
<p>Gemini 335Lg</p>
</td>
</tr>
<tr>
<td>
<p><strong>Medium</strong></p>
<p><strong>Density</strong></p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Balanced performance in fill rate and accuracy</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->In comparison to Default: lower fill rate, better edge quality</p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Generic and alternative to Default</p>
</td>
<td>
<p>Gemini 335/330</p>
<p>Gemini 335L/330L  </p>
<p>Gemini 335Lg</p>
</td>
</tr>
<tr>
<td>
<p><strong>Custom</strong></p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->User defined Preset</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Dervied from Presets above, with customized modifications, e.g. a new configuration for the post-processing pipeline, modified mean intensity set point of depth AE function, etc.</p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Better depth performance achieved using customized configurations in comparison to using predefined presets</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->For well-established custom configurations</p>
</td>
<td>
<p>Gemini 335/336/330</p>
<p>Gemini 335L/336L/330L</p>
<p>Gemini 335Lg</p>
<p>Gemini 335Le</p>
</td>
</tr>
<tr>
<td>
<p><strong>AMR with IR-Pass</strong></p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Reduce the impact of strong light and improve the depth issues caused by high visible light reflection</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Overall good performance in accuracy, fill rate, tiny objects, etc.</p>
</td>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Autonomous Mobile Robot</p>
</td>
<td>
<p>Gemini 336</p>
<p>Gemini 336L</p>
</td>
</tr>
</tbody>
</table>

**Optional depth presets**

The Gemini 330 series supports optional depth presets. For details on the available depth presets, please refer to [《Depth Preset Release》](https://alidocs.dingtalk.com/i/nodes/2Amq4vjg89gqoa55Tjr3qdpZV3kdP0wQ?doc_type=wiki_doc&iframeQuery=utm_medium=portal_team_home2_trends&utm_source=portal)


### **D - Example Captures****under Diverse Presets**

Please refer to the example captures below using the diverse presets. The depth presets are evaluated and compared based on a 3D scene including a variety of object types, materials, textures, reflectivities and distances.

All images were acquired with following settings/conditions:


<table border="1" cellspacing="0" class="17">
<tbody>
<tr>
<td colspan="3">
<p><span><strong>Ambient fluorescent lighting: 150 - 200 Lux, approximately</strong></span></p>
</td>
</tr>
<tr>
<td>
<p><span> </span></p>
</td>
<td>
<p><span><strong>Depth</strong></span></p>
</td>
<td>
<p><span><strong>RGB</strong></span></p>
</td>
</tr>
<tr>
<td>
<p><strong>Resolution</strong></p>
</td>
<td>
<p>1280 x 800</p>
</td>
<td>
<p>1280 x 720</p>
</td>
</tr>
<tr>
<td>
<p><strong>Frame Rate</strong></p>
</td>
<td>
<p>30fps</p>
</td>
<td>
<p>30fps</p>
</td>
</tr>
<tr>
<td>
<p><strong>Auto Exposure</strong></p>
</td>
<td>
<p>enabled</p>
</td>
<td>
<p>enabled</p>
</td>
</tr>
</tbody>
</table>


### **D1 - Gemini 335 & 330 & 336**


<table border="1" cellspacing="0" class="17">
<tbody>
<tr>
<td colspan="2">
<p><strong>Gemini 335 &amp; 330 &amp; 336 3D Camera</strong></p>
</td>
</tr>
<tr>
<td>
<p><strong>Scene RGB Image</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/image.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/image.png"/></a></p>
<br/>
<p> </p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- Default</strong></p>
<p><strong><br/></strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/sJ3image.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/sJ3image.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good fill rate, most objects visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Barely noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Edges of acceptable quality</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Missing a significant part of the glass bottle</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Merged fingers</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- Hand</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/M9Nimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/M9Nimage.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Outstanding edge quality for fingers and squares</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->No noise depth value</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Significantly lower fill rate</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Hardly visible glass bottle</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- High Accuracy</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/oolimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/oolimage.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good edge quality for fingers and squares</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->No noise depth value</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Slightly lower fill rate</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Hardly visible glass bottle</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- High Density</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/VNtimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/VNtimage.png"/></a></p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Clearly visible glass bottle</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Full body of the tripod</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Poor dege quality for fingers</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Few noise depth values</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- Medium Density</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/qYOimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/qYOimage.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good fill rate, most objects visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Barely noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good edge quality for fingers</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Missing a significant part of the glass bottle</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- </strong><strong>AMR with IR-Pass</strong></p>
<p><strong><br/></strong></p>
</td>
<td>
<p> </p>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/lD8image.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/lD8image.png"/></a></p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good fill rate, most objects visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Barely noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good edge quality for fingers</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Missing a significant part of the glass bottle</p>
</td>
</tr>
</tbody>
</table>


### **D2 - Gemini 335L & 330L & 336L & 335Lg &****335Le**


<table border="1" cellspacing="0" class="17">
<tbody>
<tr>
<td colspan="2">
<p><strong>Gemini 335L &amp; 330L &amp; 336L 3D Camera</strong></p>
</td>
</tr>
<tr>
<td>
<p><strong>Scene RGB Image</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/RVIimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/RVIimage.png"/></a></p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- Default</strong></p>
<p><strong><br/></strong></p>
</td>
<td>
<p> </p>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/KbUimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/KbUimage.png"/></a></p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Acceptable fill rate, most objects visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Barely noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Edges of acceptable quality</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Missing a significant part of the glass bottle</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Merged fingers</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- Hand</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/HC1image.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/HC1image.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Outstanding edge quality for fingers</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->No noise depth value</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Significantly lower fill rate</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Hardly visible glass bottle</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- High Accuracy</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/aT6image.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/aT6image.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good edge quality for fingers</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->No noise depth value</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Slightly lower fill rate</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Hardly visible glass bottle</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- High Density</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/5pbimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/5pbimage.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good fill rate, most objects visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Few noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->A significant part of the glass bottle visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Poor dege quality for fingers</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- Medium Density</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/SVnimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/SVnimage.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good fill rate, most objects visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Less noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Hardly visible glass bottle</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good edge quality for fingers</p>
</td>
</tr>
<tr>
<td rowspan="2">
<p><strong>Scene Depth Image</strong></p>
<p><strong>@ Preset:</strong></p>
<p><strong>- </strong><strong>AMR with IR-Pass</strong></p>
<p><strong><br/></strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/WG0image.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/WG0image.png"/></a></p>
<p> </p>
</td>
</tr>
<tr>
<td>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good fill rate, most objects visible</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Less noise depth values</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Hardly visible glass bottle</p>
<p><!-- [if !supportLists]--><span>●<span> </span></span><!--[endif]-->Good edge quality for fingers</p>
</td>
</tr>
</tbody>
</table>


### **E - Use Presets**


#### **E1 - Orbbec Viewer**


<table border="1" cellspacing="0" class="17">
<tbody>
<tr>
<td>
<p><strong>Preset</strong></p>
</td>
<td>
<p>Default</p>
</td>
<td>
<p>Default =&gt; High Accuracy</p>
</td>
<td>
<p>High Accuracy</p>
</td>
</tr>
<tr>
<td>
<p><strong>Orbbec</strong></p>
<p><strong>Viewer</strong></p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/NnPimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/NnPimage.png"/></a></p>
<p> </p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/jmYimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/jmYimage.png"/></a></p>
<p> </p>
</td>
<td>
<p><a href="https://doc.orbbec.com/uploads/images/gallery/2026-11/0Wtimage.png"><img alt="image.png" src="https://doc.orbbec.com/uploads/images/gallery/2026-11/scaled-1680-/0Wtimage.png"/></a></p>
<p> </p>
</td>
</tr>
</tbody>
</table>

In the table above, we illustrate how to switch the Depth Preset option from Default to High Accuracy. The drop box for the Depth Preset option is located at tof left of Orbbec Viewer under Device Control settings group. All depth presets available for selection are listed in the drop box and an arbitrary selection is valid if streams are all disabled. A switch between different depth presets while depth or ir streaming will lead to unexpected depth performance. This must be avoided under any conditions.


### **E2 - Orbbec SDK**


#### **E2A - C/C++ APIs**

**C++ APIs:**


```
// header file: libobsensor\hpp\Device.hpp

/**
 * @brief Get current preset name
 * @brief The preset mean a set of parameters or configurations that can be applied to the device to achieve a specific effect or function.
 * @return const char* return the current preset name, it should be one of the preset names returned by @ref getAvailablePresetList.
 */
const char *getCurrentPresetName();

/**
 * @brief load the preset according to the preset name.
 * @attention After loading the preset, the settings in the preset will set to the device immediately. Therefore, it is recommended to re-read the device
 * settings to update the user program temporarily.
 * @param presetName The preset name to set. The name should be one of the preset names returned by @ref getAvailablePresetList.
 */
void loadPreset(const char *presetName);
```

**C APIs:**


```
// header file: libobsensor\Ddevice.h

/**
 * @breif Get the current preset name.
 * @brief The preset mean a set of parameters or configurations that can be applied to the device to achieve a specific effect or function.
 *
 * @param device The device object.
 * @param error  Log error messages.
 * @return  The current preset name, it should be one of the preset names returned by @ref ob_device_get_available_preset_list.
 */
const char *ob_device_get_current_preset_name(ob_device *device, ob_error **error);

/**
 * @brief Get the available preset list.
 * @attention After loading the preset, the settings in the preset will set to the device immediately. Therefore, it is recommended to re-read the device
 * settings to update the user program temporarily.
 *
 * @param device The device object.
 * @param preset_name  Log error messages. The name should be one of the preset names returned by @ref ob_device_get_available_preset_list.
 * @param error  Log error messages.
 */
void ob_device_load_preset(ob_device *device, const char *preset_name, ob_error **error);
```




### **E2B - C++****Code Sample:**


```
// Create a Context.
ob::Context ctx;

// Query the list of connected devices
auto devList = ctx.queryDeviceList();

// Create a device, 0 means the index of the first device
auto dev = devList->getDevice(0);

// Get the current preset name
auto devicePreset     = dev->getCurrentPresetName();

// Switch the preset to "High Accuracy"
auto newPreset = "High Accuracy";
dev->loadPreset(newPreset);
```


### **E3 - ROS  Wrapper**


#### **E3A - ROS 1**

To configure the depth preset for Orbbec cameras in ROS 1, update your launch file as demonstrated below. For detailed information about the available depth presets, refer to the Preset Table provided above. It is crucial to avoid switching depth presets online while streaming.


```
<launch>
    <!-- Additional pre-existing configurations -->

    <!-- Setting the depth preset for the camera -->
    <arg name="device_preset" default="Default"/>

    <!-- Additional subsequent configurations -->
</launch>
```


#### **E3B - ROS 2**

For ROS 2 users, the procedure to set the depth preset involves using the DeclareLaunchArgument function within the launch file. Ensure to select the preset prior to streaming as online switches between depth presets are not recommended.


```
# Other pre-existing configurations...

# Setting the depth preset for the camera
DeclareLaunchArgument('device_preset', default_value='Default'),

# Additional subsequent configurations...
```



