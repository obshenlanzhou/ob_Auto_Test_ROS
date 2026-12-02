# OpenCV 4.13.0 DirectShow source notes

Reviewed 2026-11-13 against the public 4.13.0 tag. These are paraphrased source observations, not a complete build tree or a claim about other releases or installed wheels.

- [modules/videoio/src/cap.cpp](https://github.com/opencv/opencv/blob/4.13.0/modules/videoio/src/cap.cpp): complete original SHA256 `6246cfd08e64e240da748fd5e3fd16afc6fbb2aa1207a51f45b59039d0c3d411`.
- [modules/videoio/src/cap_dshow.cpp](https://github.com/opencv/opencv/blob/4.13.0/modules/videoio/src/cap_dshow.cpp): complete original SHA256 `f99b47c8ae95207c2999014f72c8914372b88d7ae210e74d135265becb87d27c`.

In cap.cpp lines 554–564, `VideoCapture::read` calls `grab` and then `retrieve`, but returns output non-emptiness instead of propagating the retrieval boolean. In cap_dshow.cpp lines 3633–3656, `retrieveFrame` allocates the output before asking `getPixels` for data. An allocated output is therefore not sufficient evidence of retrieval success; the caller can check both operations explicitly. Pixel darkness is not a failure predicate.

In cap_dshow.cpp lines 3498–3508, CAP_PROP_FPS rounds the request to an integer but compares it to an unrounded measured rate, potentially triggering stop/reconfigure for the same integer request. In lines 3551–3570, the width/height setup compares the stored FOURCC sentinel -1 (no request) as if it were explicit. Gating this comparison on a specified FOURCC avoids unnecessary reconfiguration. Neither change removes a required transition to a genuinely different mode.

The accompanying two-line patch changes only those comparisons. It is not the separate initial-graph/FPS setup candidate or a device recovery fix. See [the task guide](../../../knowledge/tasks/lerobot.md). Source files retain their original OpenCV licensing; obtain matching complete source and licenses for a native build. No native binaries are delivered here.

In cap_dshow.cpp lines 2976–2991, graph saving reads `OPENCV_DSHOW_SAVEGRAPH_FILENAME` after graph setup. The narrow-to-wide filename conversion checks length; a graph-save failure or a stale graph cannot establish the current source interface. Use a unique diagnostic destination and archive each target stage. The identity workflow is in the linked task guide.
