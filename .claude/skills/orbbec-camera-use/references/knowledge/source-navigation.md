# 离线阅读官方网页、正文与图片

从检索结果的`provenance.path`确定本地文件，并保留同条记录的repository、commit与SHA256。相对链接以该文件所在目录为基准，不能以当前终端目录、Skill外层目录或搜索摘要为基准。独立包的资料根是`orbbec-camera-use/references/`；其中`knowledge/`、`upstream/`与`manifests/`保持同一关系。

## 先判断链接类型

| 遇到的情况 | 阅读方式 |
| --- | --- |
| 已有本地Markdown、HTML或图片 | 读取对应文件；HTML的导航、页脚与正文分开，图片中的表格/尺寸仍须看图。 |
| Sphinx的`View page source` | 按发布HTML明确给出的`_sources/...md.txt`或`.rst.txt`读取正文；文件扩展名不是缺失证据。 |
| 正文相对图片失效，但发布HTML引用本地`_images/`资源 | 以同版本HTML的真实`src`定位图片；不能只按同名文件认定图片对应。 |
| 旧目录或旧API页面不存在 | 使用本页已注明性质的入口，或[任务导航](public-topics.md)/[精确API查询](retrieval.md)。主题替代入口不等同于原页面副本。 |
| 手册PDF的图、表和机械尺寸 | 从[手册导航](hardware-reference.md)定位文档与物理页，读取页文并按需渲染原图；网页缩略图不能替代原手册版本。 |
| 只有外部URL、登录页或错误响应 | 保留缺项及实际错误；离线环境不能把外链当已交付正文，也不能用另一个型号/版本悄悄填补。 |

官方快照原文保持不变。本页提供经核对的本地阅读入口，检索服务不会自动重写原始HTML/Markdown链接。链接可打开只证明资源可达，不代表图表已经解释正确，更不代表相机功能通过。

## Python文档的版本与使用边界

下面的Python网页、Sphinx正文及图片均来自`orbbec/pyorbbecsdk@68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2`。保持发布HTML与它明确引用的资源之间的关系；另一提交或新版网站必须重新核对，不能沿用路径相似性推断内容相同。

旧文档示例不自动等于当前接口的完整用法。准备客户代码时继续核对[Python工程路线](workflows/python.md)、实际类及重载、[参数](tasks/parameters.md)、[帧所有权](tasks/frame-lifetime.md)和任务所需的数据语义；官方示例的设备索引、默认profile与错误处理不能代替客户约束。

## 对应发布图片

以下旧图片路径位于`docs/_sources/source/image/`。已逐项核对：引用该图的正文，与发布HTML的`View page source`相连，且HTML明确以`img src`引用表中的本地图片。这里只证明引用对应，未重新核验图中技术内容。

| 旧图片文件名 | 本地图片 | 对应发布页 |
| --- | --- | --- |
| `python_principle.png` | [打开图片](<https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/python_principle.png>) | [Introduction.html](../upstream/pyorbbecsdk/docs/source/1_overview/Introduction.html) |
| `Soft_Architecture.png` | [打开图片](<https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Soft_Architecture.png>) | [OrbbecSDK_Overview.html](../upstream/pyorbbecsdk/docs/source/1_overview/OrbbecSDK_Overview.html) |
| `Standard_Flowchart.png` | [打开图片](<https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Standard_Flowchart.png>) | [OrbbecSDK_Overview.html](../upstream/pyorbbecsdk/docs/source/1_overview/OrbbecSDK_Overview.html) |
| `Default_Flowchart.png` | [打开图片](<https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Default_Flowchart.png>) | [OrbbecSDK_Overview.html](../upstream/pyorbbecsdk/docs/source/1_overview/OrbbecSDK_Overview.html) |
| `Win_Config_image1.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image1.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image2.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image2.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image3.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image3.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image4.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image4.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image5.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image5.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image6.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image6.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image7.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image7.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image8.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image8.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image9.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image9.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image10.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image10.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `Win_Config_image11.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/Win_Config_image11.png) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `quick_start_result.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/quick_start_result.png) | [QuickStart.html](../upstream/pyorbbecsdk/docs/source/3_QuickStarts/QuickStart.html) |
| `multi_sync.png` | [打开图片](https://raw.githubusercontent.com/orbbec/pyorbbecsdk/68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2/docs/_images/multi_sync.png) | [ApplicationGuide.html](../upstream/pyorbbecsdk/docs/source/5_Application_Guide/ApplicationGuide.html) |

## Sphinx正文的真实文件名

下面旧链接均以`docs/_sources/source/`为起点。发布HTML的`View page source`给出真实正文文件；不要为了保留旧链接而复制一份改名文件。API的rst源可能只有生成指令，完整生成内容仍读发布HTML，精确可调用接口继续核对绑定/存根目录。

| 旧相对路径 | 明确发布的正文 | 发布HTML |
| --- | --- | --- |
| `2_installation/virtual_environment_guide.md` | [virtual_environment_guide.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/2_installation/virtual_environment_guide.md.txt) | [virtual_environment_guide.html](../upstream/pyorbbecsdk/docs/source/2_installation/virtual_environment_guide.html) |
| `2_installation/registration_script.md` | [registration_script.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/2_installation/registration_script.md.txt) | [registration_script.html](../upstream/pyorbbecsdk/docs/source/2_installation/registration_script.html) |
| `2_installation/install_the_package.md` | [install_the_package.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/2_installation/install_the_package.md.txt) | [install_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/install_the_package.html) |
| `2_installation/build_the_package.md` | [build_the_package.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/2_installation/build_the_package.md.txt) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/build_the_package.html) |
| `4_Package/build_with_uv.md` | [build_with_uv.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/4_Package/build_with_uv.md.txt) | [build_with_uv.html](../upstream/pyorbbecsdk/docs/source/4_Package/build_with_uv.html) |
| `7_FAQ/FAQ.md` | [FAQ.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/7_FAQ/FAQ.md.txt) | [FAQ.html](../upstream/pyorbbecsdk/docs/source/7_FAQ/FAQ.html) |
| `2_installation/install_the_package.html` | [install_the_package.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/2_installation/install_the_package.md.txt) | [install_the_package.html](../upstream/pyorbbecsdk/docs/source/2_installation/install_the_package.html) |
| `6_API_Reference/index.html` | [index.rst.txt](../upstream/pyorbbecsdk/docs/_sources/source/6_API_Reference/index.rst.txt) | [index.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/index.html) |
| `4_Package/build_the_package.md` | [build_the_package.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/4_Package/build_the_package.md.txt) | [build_the_package.html](../upstream/pyorbbecsdk/docs/source/4_Package/build_the_package.html) |
| `3_QuickStarts/QuickStart.md` | [QuickStart.md.txt](../upstream/pyorbbecsdk/docs/_sources/source/3_QuickStarts/QuickStart.md.txt) | [QuickStart.html](../upstream/pyorbbecsdk/docs/source/3_QuickStarts/QuickStart.html) |

## 旧栏目与API链接的任务阅读入口

以下旧路径以`docs/source/`为起点。表内文件确实包含相应模块或任务内容，但未证明与缺失旧页逐字一致、存在官方重定向或完整覆盖旧页。这里只提供继续任务的入口，原来源缺项仍保留。

| 旧相对路径 | 可继续阅读的本地入口 |
| --- | --- |
| `4_Application_Guide/Application_Guide.html` | [5_Application_Guide/ApplicationGuide.html](../upstream/pyorbbecsdk/docs/source/5_Application_Guide/ApplicationGuide.html) |
| `4_Application_Guide/Data_Stream_acquisition.html` | [stream-configuration.md](../knowledge/tasks/stream-configuration.md) |
| `4_Application_Guide/Camera_configuration.html` | [parameters.md](../knowledge/tasks/parameters.md) |
| `4_Application_Guide/Multi_camera_synchronization.html` | [multi-camera.md](../knowledge/tasks/multi-camera.md) |
| `4_Application_Guide/Post-processing_Filter.html` | [data-processing.md](../knowledge/tasks/data-processing.md) |
| `5_FAQ/FAQ.html` | [7_FAQ/FAQ.html](../upstream/pyorbbecsdk/docs/source/7_FAQ/FAQ.html) |
| `4_Application_Guide/ApplicationGuide.html` | [5_Application_Guide/ApplicationGuide.html](../upstream/pyorbbecsdk/docs/source/5_Application_Guide/ApplicationGuide.html) |
| `5_API_Reference/index.html` | [6_API_Reference/index.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/index.html) |
| `5_API_Reference/core.html` | [6_API_Reference/core.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/core.html) |
| `5_API_Reference/device.html` | [6_API_Reference/core.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/core.html) |
| `5_API_Reference/pipeline.html` | [6_API_Reference/pipeline.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/pipeline.html) |
| `5_API_Reference/frame.html` | [6_API_Reference/frames.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/frames.html) |
| `5_API_Reference/stream_profile.html` | [6_API_Reference/stream_profile.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/stream_profile.html) |
| `5_API_Reference/filter.html` | [6_API_Reference/filters.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/filters.html) |
| `5_API_Reference/utils.html` | [6_API_Reference/utilities.html](../upstream/pyorbbecsdk/docs/source/6_API_Reference/utilities.html) |
| `6_FAQ/FAQ.html` | [7_FAQ/FAQ.html](../upstream/pyorbbecsdk/docs/source/7_FAQ/FAQ.html) |

`docs/guide/README.md`仍未找到有证据的同页入口；不能把任意README复制过来。上表也不覆盖第三方许可附件缺失、全部外部网页或其他仓库的断链。

## 没有原页时继续完成任务

若需要的是操作步骤，优先读对应任务指南及其固定来源；若需要的是方法签名、属性类型或权限，用`lookup-api`或`property`精确查询。无命中时分别确认符号、所属类、版本及本地收录范围，不能直接宣称设备不支持。

涉及原文特有信息（例如某张引脚图、某型号固件恢复步骤或特定版本参数）时，相关主题文章不能证明缺失内容。报告具体缺什么资料，保留已经核对的部分；不能因为有一篇相近指南便关闭原来源缺项。
