# SDK ASCII彩色PLY写出：固定源码摘录

来源：https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/shared/utils/PointCloudSaveUtil.cpp

仓库：`orbbec/OrbbecSDK_v2`；提交：`f5d59930ccb9a189f200e58fba4e2ae42664792d`；读取日期：2026-11-12。

原文件：`src/shared/utils/PointCloudSaveUtil.cpp`；完整原文SHA256：`d4dbf05aed3a7a63f9eea7de7ce8657453c5bd3dec1f4f4c2ff2bf7cabb68b8a`。只保留下列原始行，不是完整实现或SDK构建输入。

// Copyright (c) Orbbec Inc. All Rights Reserved.
// Licensed under the MIT License.

## 原文件第73–84行

```cpp
    plyOut << "element vertex " << meshData.vertices.size() << "\n";
    plyOut << "property float x\n";
    plyOut << "property float y\n";
    plyOut << "property float z\n";
    if(colorPointCloud) {
        plyOut << "property uchar red\n";
        plyOut << "property uchar green\n";
        plyOut << "property uchar blue\n";
    }

    if(useMesh) {
        plyOut << "element face " << meshData.faces.size() << "\n";
```

## 原文件第117–125行

```cpp
    else {
        // write vertices
        for(size_t i = 0; i < meshData.vertices.size(); i++) {
            plyOut << meshData.vertices[i].x << " " << meshData.vertices[i].y << " " << meshData.vertices[i].z << "\n";
            if(colorPointCloud) {
                plyOut << static_cast<int>(meshData.vertices[i].color[0]) << " " << static_cast<int>(meshData.vertices[i].color[1]) << " "
                       << static_cast<int>(meshData.vertices[i].color[2]) << "\n";
            }
        }
```
