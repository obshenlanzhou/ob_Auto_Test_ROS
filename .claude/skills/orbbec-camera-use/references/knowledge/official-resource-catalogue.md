# 中英文官网资料中心与本地收录状态

查询相机手册、规格书、固件变更记录、CAD结构图、认证资料或SDK下载入口，先确定型号、接口和所需资料类型。本目录使用2026-11-11的页面快照；链接存在不表示正文已本地化，更不表示其中列出的功能已实机验证。

<a id="firmware-download-by-model"></a>

## 按相机型号下载固件 / Download firmware by camera model

在 [Gemini 330 系列官方固件下载表 / official firmware release table](https://www.orbbec.com/docs/g330-firmware-release/) 找到包含目标型号的发布行，核对 SDK 列，再打开同一行的固件下载链接。比如 `Gemini330_Release_1.8.10` 一行列出 Gemini 335Le、SDK 2.8.7 和 [1.8.10 固件 ZIP](https://orbbec-debian-repos-aws.s3.amazonaws.com/product/Gemini330_Release_1.8.10.zip)。[离线发布表 / offline release table](../upstream/official-guides/gemini330-maintenance/pages/firmware-release.md)保留型号、SDK 和下载链接的对应关系。

还要核对同一行的 `Release Method`。常规在线更新选择明确列出 `online update` 的发布行。`1.5.31` 对 Gemini 335Le、`1.3.67` 对 Gemini 335Lg 均为量产配置专用。SDK README 中的最低固件声明用于判断软件兼容性，不能指定升级载荷或替代发布方式。1.8.10 的发布行同时列出在线更新与量产配置。[离线发布表](../upstream/official-guides/gemini330-maintenance/pages/firmware-release.md) · [SDK 版本对照](product-compatibility.md)

Match the exact camera model, SDK and `Release Method` in the same row. The 335Le 1.5.31 and 335Lg 1.3.67 rows are production-configuration only. Choose a row that explicitly lists `online update` for routine online updates.

下载其他型号的固件时，先用本页的型号和类型检索找到厂商发布入口，再对照发布行的适用型号和 SDK。发布表的 ZIP 链接供用户取得所需版本；本地固件变更记录用于查版本差异。型号专用手册按[固件发布附件](tasks/firmware-release-notes.md#firmware-release-attachments)定位。

## 官方入口与目录覆盖

| 入口 | 已核对的导航范围 | 读取方式 |
| --- | --- | --- |
| [中文产品资料](https://www.orbbec.com.cn/index/Download2025/info.html?cate=121&id=1) | 39张产品/平台表、38个SDK及工具弹窗 | 产品筛选只隐藏/显示本页分组；弹窗按页面明确的函数和产品参数加载 |
| [英文Resources](https://www.orbbec.com/resources/) | 主内容链接及4个可点击资源卡片 | 卡片链接存放在HTML属性中，不能只提取a标签 |
| [英文文档中心](https://doc.orbbec.com/) | 首页导航；330系列、305、GMSL部署、相机配件四个目录及其链接正文 | 使用页面实际href，不按内部编号猜接口 |
| [中文330系列文档](https://www.orbbec.com.cn/index/Gemini330/info.html?cate=119&id=74) | 当前目录的120个页面请求 | 保留文档标题、原始URL和页面哈希，按实际中文正文核对 |

本轮共264次不同URL的页面快照，260页解析成功、4页返回HTTP 500。旧英文入口跳转到新文档中心时，原入口与最终地址分别保存。中英文文档独立登记，不假定版本、图表或发布日期一致。该范围不包含其他产品文档集的完整遍历、视频内容、外部托管目录内部文件或搜索引擎能找到的全部页面。

机器清单见[官方资源链接索引](../manifests/official-resource-index.json)和快照输入。其中 `local_url_matches` 只是与本地来源URL关联；`verified_download_match` 才表示本轮实际下载字节与已登记PDF一致。两者都不表示整本文档语义核验或相机功能通过。原始网页采集归档用于维护复核，不是客户Skill运行依赖。

## 数采平台的相机 / Camera in the data collection platform

奥比中光的深度 EGO 搭载 Gemini 335L，可记录 RGB、深度和 IMU。The depth EGO integrates a Gemini 335L. For camera-specific specifications, use the [Gemini 330 USB manual](../upstream/manuals/manual-d8013fc4df34fb98/index.md). [平台产品说明](https://www.orbbec.com.cn/xin/products/robot-free-data-collection/)

平台使用指南目录在 2026-11-19 的匿名浏览中列出双目 EGO 和四目 EGO。双目 EGO 的详细使用说明要求登录。The public folder lists the binocular and four-camera variants. The platform operating manual is not available in the offline snapshot.

## 当前可直接读取的新增资料

本轮从当前型号资料链接补入24份不同PDF、216页，另一个305英文规格书下载地址与既有原PDF哈希相同，只增加来源别名。新增内容包括305与330系列固件变更记录，以及305、335/336、335L/336L、335Le和338Lg相关的公开认证/测试资料。正文实际列出的产品、部件或包装材料范围须分别读取。

- [固件变更记录读法](tasks/firmware-release-notes.md)：保留跨页合并表格、每项功能的SDK条件和型号列，不能只摘“最新版”表头。
- [305系列固件记录](../upstream/manuals/manual-5c588664d74d3761/index.md)：6页；1.1.20条目的版本/SDK/日期单元格在第2页，内容跨页延续。
- [330系列固件记录](../upstream/manuals/manual-b4d4f28e398833fe/index.md)：4页；此快照首条是1.8.10，不代表所有渠道或所有型号当前最新固件。
- [KC登记证书](../upstream/manuals/manual-81cf45df058e2ffa/page-0001.md)：官网链接标签为338Lg，正文设备名称是Gemini 335Lg、基本型号G40055-270、派生型号G40055-250。型号代码与目标产品的对应关系要另行确认，不能用链接标签覆盖正文。

证书身份可直接看[该KC原图](../upstream/manuals/manual-81cf45df058e2ffa/page-0001.md)；[335Le KC原图](../upstream/manuals/manual-2568da986651724e/page-0001.md)则是另一份登记，不能按相近名称合并。

用现有 `list_manuals` 查对应型号，按文档ID调用 `get_manual_page` 和 `render_manual_page`。认证报告可能列出测试样品、部件、包装材料、具体型号代码和日期；收录文件本身不构成对某台设备或当前销售配置的合规结论。

### 规格书 / Gemini 435Le and 210 series datasheets

本地另收录 Gemini 435Le V1.0 的[中文规格书](../upstream/manuals/manual-54fbd5ad90d73431/index.md)与[英文规格书](../upstream/manuals/manual-38fb6587a2374a19/index.md)，以及 [Gemini 210 Series V1.4 英文规格书](../upstream/manuals/manual-35c10140ef8f05d3/index.md)。最后一份官网条目标为 Gemini 215，阅读时按正文区分 210 与 215。三份均可按物理页定位；表格、图示和脚注可打开对应原 PDF 页核对。

### 快速入门与接线 / Setup and wiring guides

| 产品 | 厂商快速入门 |
|---|---|
| Gemini 330 系列 | USB [中文](../upstream/official-guides/product-quickstarts/pages/g330-usb-cn.md) / [English](../upstream/official-guides/product-quickstarts/pages/g330-usb-en.md)，网口 [中文](../upstream/official-guides/product-quickstarts/pages/g330-ethernet-cn.md) / [English](../upstream/official-guides/product-quickstarts/pages/g330-ethernet-en.md)，GMSL [中文](../upstream/official-guides/product-quickstarts/pages/g330-gmsl-cn.md) / [English](../upstream/official-guides/product-quickstarts/pages/g330-gmsl-en.md) |
| Gemini 435Le、215 | [435Le 网口接入](../upstream/official-guides/product-quickstarts/pages/gemini435le.md)、[215 快速入门](../upstream/official-guides/product-quickstarts/pages/gemini215.md) |
| Femto Bolt | [中文](../upstream/official-guides/product-quickstarts/pages/femto-bolt-cn.md) / [English](../upstream/official-guides/product-quickstarts/pages/femto-bolt-en.md) |
| Femto Mega | [中文](../upstream/official-guides/product-quickstarts/pages/femto-mega-cn.md) / [English](../upstream/official-guides/product-quickstarts/pages/femto-mega-en.md) |

官网将部分 338Lg、338Le 入口指向正文标为 335Lg、335Le 的指南。使用其中的参数或接线图前，核对正文列出的型号和接口。官网有些规格书链接打开的是公开飞书目录。按型号和类型查询时，结果中的 `folder_members` 会列出目录内文件名及公开文件页；已按字节核对的 PDF 同时返回本地路径和 SHA-256。两种语言的版次可能不同，同系列共用同一份 PDF 时仍保留各自的来源。

### 产品参数表与同名型号

规格书、快速指南和官网参数页分别检索。官网“英文参数表”的 Gemini 入口实际打开 [Astra Embedded S 页面](../upstream/official-guides/product-specs-en/9498db5623b14c94.md)。查 Gemini 时使用[中文 Gemini 规格书](../upstream/manuals/manual-07b7c32d79bd256e/index.md)。Persee+ 英文页的主标题与 HTML 标题型号不同，使用其数值前核对对应版本的原规格书。

中文 338Le、338Lg 的产品页以对比图提供参数，需沿原图逐列读数。335/336 系列部分中文产品页没有可提取的文字规格表，资料查询会给出同型号 PDF 入口。305 与 305g 的产品页共用一张双型号表，取值时保留型号列。用资料检索返回的 `product_reference` 查看各入口的型号与提取限制。

## 仍需补齐的内容

4个失败页面分别是英文预定义深度预设、深度后处理、SDK架构，以及中文“Gemini 335Le快速使用硬件清单”（id=206）；失败记录保留在清单中，不能改为“没有此功能”。相应任务可查[四个可用入口](../upstream/official-guides/gemini330-source-replacements/pages/replacement-map.md)，包括新的官方预设表、滤镜参数表、SDK 架构概览和含设备清单的 335Le 以太网指南。

CAD/结构图归档、视频教程、外部文档目录、其他产品系列，以及本轮未进行内容核验的网页附件仍是单独导入项。清单中的外部链接不是离线交付保证；若当前任务依赖其中的正文/图纸，先核对本地文件是否已登记并可读。也不能因产品未出现在这一页的表格中，就断言官网没有其资料。

## 按型号和类型查资源链接

使用 MCP `search_resources(model="Gemini 335Le", resource_type="固件")`，或命令 `python retrieval/run.py --root . resources --model "Gemini 335Le" --type firmware`。型号在产品标签或记录本身的明确标题、列名和类别名中按边界匹配（忽略空格、标点和大小写，335L 不匹配 335Le）；类型支持固件/firmware、规格书/datasheet、手册/manual、快速入门/quick start、认证/certificate、结构图/CAD、SDK 和视频/video，也可输入其他原文关键词。结果返回来源页、目标链接和记录的本地关联状态，可用 offset/limit 翻页。`not_recorded` 表示该链接没有登记本地匹配，不证明内容完全不存在；`verified_download_match` 是采集时的字节匹配记录，并非实时可用性检查。`verified_folder_member` 表示文件夹内至少一个文件已有核验原件，`folder_listing_only` 可查文件名和公开入口。型号与类型至少提供一项；只有类型时搜索全部链接，有型号时返回 `match_basis` 标识匹配字段，不依据同页推断型号。检索只覆盖上述快照，未命中不能证明官网没有资料。
