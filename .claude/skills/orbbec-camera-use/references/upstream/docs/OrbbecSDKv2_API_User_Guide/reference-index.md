# Orbbec SDK v2 C++ API user guide — source navigation

This is the public `orbbec/docs` documentation snapshot at commit `69fe5cab24d50ba6198efb053bb4dc3c2335f878`. It is a documentation release, not proof of the version of any installed SDK or device. Its Quick Start examples name SDK 2.4.3 and 2.4.8; match the actual runtime and platform before using them. The published tree has an English user guide; its build README and a few toctree comments contain Chinese, but no separate Chinese guide body was found.

- [Full source navigation](_sources/index.rst.txt)
- [SDK overview and concepts](_sources/source/1_overview/SDKOverview.md.txt) · [Environment setup](_sources/source/1_overview/EnvironmentSetup.md.txt) · [Introduction](_sources/source/1_overview/Introduction.md.txt)
- [Quick start](_sources/source/2_QuickStarts/QuickStart.md.txt)
- [Application guide and API examples](_sources/source/3_Application_Guide/ApplicationGuide.md.txt)
- [FAQ](_sources/source/4_FAQ/FAQ.md.txt) · [License reference](_sources/source/license.md.txt)

The Sphinx source text and navigation are retained locally. Figure links point to fixed-commit official images, which are not locally mirrored; offline illustration closure is not claimed. The network-configuration example is illustrative and must not be used without initializing all required fields and verifying the actual device, version and configuration.

## Published API reference

[Official published Doxygen](https://orbbec.github.io/docs/OrbbecSDKv2/index.html) · [Pinned documentation index](../OrbbecSDKv2/index.html) · [Related pages](../OrbbecSDKv2/pages.html) · [Deprecated list](../OrbbecSDKv2/deprecated.html). The pinned Doxygen tree contains no `group__` pages; its related-pages index points to the deprecated list. Its names include the old and replacement device-change callbacks, legacy synchronization types and an obsolete network property. These names are present in the local API catalogue and corresponding SDK headers. This is a name-level cross-check, not a symbol-by-symbol or version-equivalence audit of every generated API page. Doxygen CSS, search index and generated declaration pages are not mirrored; follow the public reference or local SDK headers for declarations.

## Other guide entry points

The SDK README links the locally retained installation, build, Viewer, timestamp, performance and FAQ guides under `OrbbecSDK_v2/docs/`, and the pinned SDK example sources. The separately linked [LiDAR API user guide](https://orbbec.github.io/docs/OrbbecSDKv2_LiDAR_User_Guide/) has its own published source tree and is not included in this C++ camera guide. The Kinect compatibility wrapper documentation under `OrbbecSDK_K4A_Wrapper/` is a separate integration and is not an SDK v2 camera-user-guide substitute.
