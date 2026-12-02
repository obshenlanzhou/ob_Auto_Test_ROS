# Frame profiles after image geometry changes

Source: [Orbbec SDK v2 application guide, section 3.17.11](https://orbbec.github.io/docs/OrbbecSDKv2_API_User_Guide/source/3_Application_Guide/ApplicationGuide.html#obtain-streamprofile).
Retrieved: 2026-11-13. This public page does not identify a pinned SDK commit.

The guide distinguishes profiles selected through Pipeline from profiles obtained from captured frames. After mirror, flip or rotation, it directs applications to obtain the profile from the frame so that intrinsics match the changed image geometry.

This is a paraphrased source note, not runtime verification. It does not establish automatic metadata updates for arrays transformed outside the SDK. Check the installed SDK version, actual output frame and processing chain.

Retrieved HTML SHA256: `a43976279bac2690e46ac55f349ecaddf797eae3b2bb08532385531b254bbc8b`.
