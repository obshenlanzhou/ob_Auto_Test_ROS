# 按需检索（任务、API 与手册页）

资料量大（固定快照 + 手册页图）时**不要**加载全部manifest或完整API目录。资料问答与工程任务共用[查询与证据流程](query-workflow.md)：优先通过已可用的文档MCP或本地CLI定位、按需展开；已知目标直接取证，不为调用工具重复搜索。客户工程、未索引资料及已知短文件仍可直接读取。

**入口**：[retrieval/run.py](../retrieval/run.py)（从自身上级目录定位仓库根；标准 CLI 不需要 MCP 依赖）。源码目录：`retrieval/orbbec_retrieval/`。

下面命令以资料根目录为工作目录：源码仓库中是仓库根目录，独立安装包中是`orbbec-camera-use/references/`。从安装包外层引用这些资料时加`references/`；外层的`SKILL.md`仍是唯一技能入口。

只有ZIP或无外网时，按[独立包与离线使用](offline-use.md)准备解释器、可写索引和按需依赖。维护仓库的tools不在客户ZIP中；该指南提供不依赖生成脚本的stdio条目。MCP连接完成与全文索引就绪分别检查。

## Open-ended camera questions

本仓库向Agent提供适配当前客户任务的信息与操作流程：官方文档、参数定义、图表、已有使用经验和已知限制。Agent可按需查询、展开和组合资料；执行时须遵守适用于目标型号、版本、接口和任务的已核实流程。经验保留其适用条件与验证边界，不能把特定环境下的做法套到所有客户，也不能把适用的必要步骤当作任选建议。

客户查询不限于已有任务、主题标签、示例或已知API名称。它们帮助定位，不能用来判断一个问题是否属于相机能力范围。先按问题本身查证；仅查询文档事实时，不要求客户连接设备、选择编程语言或准备工程。

- **按所需证据选入口。** 已知符号用API/属性查询；型号资料用手册目录；未知术语或跨主题问题用全文搜索。任务指南可以帮助理解和组合，但`source_id=knowledge`会排除上游原文，不能作为所有问题的固定搜索范围。未见合适指南时去掉这个来源限制，继续查原始资料；保留客户指定的软件版本等约束。
- **从客户表述得到检索词。** 保留型号、接口、版本、数量、单位及条件，把复合问题拆成需要分别证实的事实。可分别查询英文技术词和中文表达，不能要求客户预先知道SDK名称或目录标签。新增主题也能由正文检索和原文阅读处理，无需先给它增加专用Skill或MCP工具。
- **按证据展开。** 短摘要用于定位，回答依赖的条件、脚注、表头、续页和图示要读到。未找到预置`topic_pages`不代表手册没有相应内容；用全文命中的页/章节继续定位原PDF。比较不同型号或版本时分别取证，表格的一行不能证明另一型号或另一版本。
- **在选定手册内查找。** 从`manuals`取得准确文档ID后，用`search --manual-id <id>`或MCP `search(manual_id="<id>")`搜索该手册各页。`source_id`仍是单条来源的精确ID（或`knowledge`），不能把手册ID作为来源前缀使用。手册筛选与版本、来源、仓库筛选取交集；条件冲突或合法但未知的手册ID返回空结果，不改查相近手册。未知章节可直接全文查找，不要求已有主题页码。
- **有缺口时调整搜索。** 首批结果不足时，按下节规则继续翻页、换关键词或拆分子问题；保留已经确认的事实。不要把`total_matches`、排名、单次空结果或未登记任务解释为全部相机知识、语义置信度或不支持证明。只有明确适用的来源才能支持“不支持”的结论；资料缺失、表述矛盾和设备当前状态未知分别说明。
- **回答可追溯。** 对关键结论给出型号/版本及文件、页码或API声明；区分原文事实、组合推导和仍缺证据的部分。资料能回答规格与用法；客户问当前设备值或实际效果时，说明需要哪项读回或验证，并遵守已有执行授权。

For open-ended questions, use task/topic lists as navigation, search original references when guides do not cover the question, and follow the evidence needed by the request. Preserve model/version constraints across reformulations. A search miss or an absent task label is not evidence that a camera feature is unsupported. Explain documented facts, deductions and unknowns in the customer's language.

## Follow applicable procedures

工程任务中，查到API或一段示例后，还要读完相关操作指南与任务合同的条件、步骤、失败处理和验收部分。按需加载决定读哪些资料；适用的必要流程决定如何正确执行。

- **先匹配条件。** 对照型号、固件、SDK/wrapper、系统与接口，确认该流程适用于客户任务。保留客户指定的功能和结果；不能为套用现成示例而换设备、删必需流或更换输出格式。
- **保留步骤依赖。** 按匹配版本的指南遵守配置与调用顺序、允许操作的设备状态、帧/缓冲所有权及停止释放要求。将顺序接入客户现有工程，而不是照搬示例的进程结构或额外启动另一个相机拥有者。
- **组合功能时保留各自约束。** 例如采集、对齐、点云和ROS发布组合后，仍分别核对profile、帧完整性、单位、坐标系及消费者期望；不能因单个API调用成功就跳过组合后的结果检查。具体规则沿所选路线读对应指南。
- **区分必要步骤与可选做法。** 有条件的步骤在条件成立时执行；可选示例、实现方式和与任务无关的支路可不采用。来源要求的前提、顺序、数据处理和收尾不能用未经证实的简化替代。已有工程已经满足某前提时复用它，不重复初始化或占用设备。
- **按结果闭环。** 采用流程给出的错误处理、读回和独立验收，保留客户要求的原始入口与成功条件。资料冲突或必要信息缺失时定向核对来源，暂停受影响的操作，继续不依赖该缺项的工作；不猜调用顺序，也不以降低验收条件换取成功。

For engineering tasks, follow the applicable source-checked procedure, including prerequisites, required ordering, data interpretation, failure handling and cleanup. Read the relevant conditions, steps and acceptance criteria in full. Adapt optional implementations to the existing project while preserving those requirements across combined capabilities. A documented procedure is a basis for execution; it does not prove that the current device or Agent has already passed the task.

没有完全匹配的任务合同时，从已有适用流程、完整API说明和原始资料建立当前任务的步骤及依赖，保留各项依据与未知条件；不要求先新增任务ID，也不凭API名称猜测用法。

## 首次检索准备（由Agent完成）

直接执行当前问题需要的查询，不向用户追加“是否先执行build”的选择题。CLI和MCP的全文`search`默认在需要时准备本地索引；这个过程只写所选缓存，不下载资料、不执行文档中的命令。

1. 精确API、属性、任务和手册查询直接读本地清单；MCP连接及`status`也不建立索引。只需要这些查询时，无需先准备全文索引。
2. 全文`search`复用有效索引。缺失或过期时，工具先核对当前来源，再在同一缓存的构建锁内检查、按需构建一次并继续搜索；其它进程已完成准备时直接复用。`status`用于诊断，无需每次搜索前单独调用。
3. 使用**当前安装包的入口**。不传`--index`时，CLI和MCP都把索引写到当前用户缓存（Linux/Unix：绝对`XDG_CACHE_HOME`或`~/.cache`；macOS：`~/Library/Caches`；Windows：`LOCALAPPDATA`），按规范化资料根路径的哈希隔离，只读安装目录无需额外参数，不同资料安装也不会混用。MCP条目若配置了`--index`，则以该目录为准；`status.index`返回数据库文件，其父目录才是`--index`参数。
4. 资料缺失或哈希不匹配时，自动准备停止并报告`source_diagnostics`；恢复匹配资料后再搜索，不能修改来源锁或忽略错误。损坏索引不会被自动覆盖；确认所选缓存后可用显式`build`修复，再检查诊断。`index_lock_*`返回`cache_unavailable`分类及索引位置；`index_build_failed`返回`index_build_failure`分类，须按`message`区分来源读取与索引写入失败。定位对应目录、来源权限或进程后处理，不反复启动构建。`index_stale`继续沿用索引与资料不匹配的既有诊断。
5. `get_chunk`/CLI `get`（包括`document_path`和`scope=document`）均依赖当前有效索引，不会自动建索引或根据旧ID重建。只需读取一个已知文件时可以直接读原文件；确需发现资料时用当前任务的`search`自动准备索引，无需先做无关搜索或额外`status`。资料已更新时重新搜索取得新ID和偏移，避免把旧块定位当作当前证据。来源哈希失配等完整性错误仍须按诊断处理，不能通过直接读取绕过核验。
6. 需要禁止搜索写缓存时，CLI使用`search ... --no-auto-index`，MCP服务在`--mcp`后使用同名选项；此时由维护流程使用相同目录显式`build`。显式构建仍受同一构建锁保护，返回的排除项/诊断仍需处理。

没有MCP配置时，直接用CLI即可。已配置的本地stdio服务由客户端管理，用户无需另开终端常驻；首次全文搜索才触发准备，不在连接时为所有查询预建索引。

## 命令行（实际 `--help` 用法）

```bash
python3 retrieval/run.py status                        # index 状态、stale、文档数
python3 retrieval/run.py search "hardware d2c align" --repository orbbec/pyorbbecsdk --limit 10
python3 retrieval/run.py search "rclcpp QoS" --source-id knowledge --match all --limit 3 --max-chars 1500
python3 retrieval/run.py search "rclcpp QoS" --source-id knowledge --match all --offset <next_offset> --result-set-id <result_set_id>
python3 retrieval/run.py get <chunk_id> --max-chars 3000
python3 retrieval/run.py capabilities --category <分类> --limit 20
python3 retrieval/run.py lookup-api --name get_int_property --limit 20      # 可选 --group/--repository/--commit
python3 retrieval/run.py lookup-api --name __init__ --group python_member --parent PlaybackDevice
python3 retrieval/run.py lookup-api --name enable_stream --group python_member --parent Config
python3 retrieval/run.py lookup-api --name OBColorPoint --group c_type
python3 retrieval/run.py api-entry <entry_id> --max-chars 4000
python3 retrieval/run.py properties --query EXPOSURE --limit 10
python3 retrieval/run.py property OB_PROP_LDP_BOOL --model "Gemini 336"
python3 retrieval/run.py manuals --model <型号> --limit 20
python3 retrieval/run.py search "Camera Start Point" --manual-id manual-727c833f226d1449 --match all
python3 retrieval/run.py manual-page <manual_id> <page> --max-chars 4000
python3 retrieval/run.py render-page <manual_id> <page> --output manual-page.png
python3 retrieval/run.py render-page <manual_id> <page> --region 0.5 0 0.5 0.5 --zoom 2 --output manual-detail.png
python3 retrieval/run.py build                         # 可选：维护时预建/修复缓存，检查返回诊断
```

默认全文搜索会在来源检查通过后刷新过期索引；严格模式可用 `python3 retrieval/run.py search "depth align" --no-auto-index`，索引缺失或过期时明确报错。两种模式都不返回已检测到过期的结果。

`c_type`定位固定C头文件中的typedef，包含结构体、枚举、句柄与回调声明；同名Python类用`python_class`区分。typedef别名及具名tag可定位同一声明，但指针/数组修饰仍以原文为准，不能认为所有名字代表相同内存类型。`api-entry`同时返回该文件的原始packing指令和行号（如存在），不求值宏条件或计算ABI；跨编译器/架构使用时核对目标构建及实际数据。

## MCP（可选，需安装检索服务依赖）

Skill引用与MCP初始化共用[查询与证据流程](query-workflow.md)，保留相关指南、来源条件、图文全貌和推导自检要求。安装缺少或无法读取此文件时，MCP初始化明确提示`QUERY WORKFLOW UNAVAILABLE`，工具仍可查询，不能据此宣称完整流程已加载。服务提供流程不等于客户端一定注入、模型一定遵守；须检查实际调用与答案。

数字开头的字母数字标识符保留后缀，例如`335`、`335Le`和`335Lg`是不同检索词；不再将后两者算作`335`的精确词命中。`match=any`仍允许其它关键词命中其它型号，须按结果的型号/接口核对；需要限定资料时使用显式来源或手册过滤。

搜索结果中的`document_context.documents`按命中文档去重，列出其导读及导读中实际指向的已索引本地资料（每个文档按本次搜索的 limit 返回，超出时标记）。引用目标不是新增搜索命中，可能来自其它型号、版本或来源，必须核对它自己的元信息；这里只解析Markdown首节内的内联链接，不代表完整的引用图。导航信息不计入摘要字符预算。

需要完整指南时，沿返回的ID使用`get_chunk(chunk_id="…", scope="document")`，或按路径读取；CLI对应`get <chunk_id> --scope document`。此模式默认最多返回8000字符的原始UTF-8文档，可用`next_offset`续读，保留`scope=document`；不会把检索块的重复标题拼成正文。`offset`此时针对原文，而非某个片段，两种范围的偏移不能混用。链接文件和图片仍需另读；HTML返回原始标记，需提取后的正文时使用默认chunk范围。无论用哪种入口，截断摘要仅用于定位，不能据摘要缺少某个条件就判定原文没有该条件。

高倍率图像不会作为超大整图返回：超过2000像素的选区先按原倍率切成最大1600×1600的小图块；任何PNG超过500000字节时再递归细分，保留重叠边缘。小尺寸但高信息密度的图同样受字节预算保护，不通过有损编码或降低细节倍率来达标。当前每次先确定完整分块布局再返回所需分页，高信息密度页可能需要更多渲染与续查。按`tiles`中的像素边界理解其在原页的位置；`next_tile_offset`非空时仍有未读图块，使用相同manual_id/page/region/zoom续查。CLI/MCP均支持`tile_offset`、`tile_limit`（CLI使用连字符），每次默认返回 4 个细节图，可用正整数指定批量。优先用region限定需要核对的图表；不能将首批图块当作整页，也不要将图块边缘当作原图边界。

`complete_view_returned`说明本次响应的细节图是否包含整个请求区域；它不代表跨调用累计阅读状态。分块图的首批自动附带一张整页概览，后续批次不重复；概览必要时降低整页渲染长边以满足字节预算，`overview.rendered_long_edge`与`scale`明确实际尺度；概览不替代原倍率细节，也不会使未读细节变成完整。MCP先返回元数据，再返回概览和细节图，`overview.image_index`及`tiles[].image_index`对应从0开始的图像序号。CLI的`output`及`outputs`仍是细节图，额外的`overview_output`指向`<输出名>-overview.png`（保留指定扩展名），无概览时为null；两端图像字节和业务元数据相同。`next_request`给出下一批图块的完整参数，`overview_request`仍可单独请求整页，CLI使用相同字段对应的命令行选项。最后一批`next_request=null`只表示没有后续图块，不能证明前面的图块已经读过。

CLI 和 MCP 的查询语义相同。MCP `search` 的 `excerpt_chars` 对应 CLI `--excerpt-chars`，不必切到 CLI 才能扩大摘要。沿文内链接继续阅读时，先相对于该文档解析链接路径，再用 `get_chunk(document_path="根目录相对路径")` 或 CLI `get --document-path <路径>` 定位已索引文档首片段；不用重新猜搜索词。`document_path` 与 `chunk_id` 二选一，章节锚点不属于路径；首片段之后按返回的导航读取所需章节。短指南可用`scope=document`/`--scope document`按原文分页读取，保持同一scope并沿`next_offset`续读；无需为局部问题展开整份大型资料。未索引资料仍需通过 API/手册入口或原文件核对，不能把查询错误当作资料不存在。

```bash
python3 retrieval/run.py --mcp    # 启动 stdio MCP 服务；需要 requirements 中的 MCP 依赖
```

工具包括 `research`、`search_resources`、`search`、`get_chunk`、`status`、`list_capabilities`、`lookup_api`、`get_api_entry`、`list_manuals`、`get_manual_page`、`render_manual_page`、`list_tasks`、`get_task`、`list_properties`、`get_property`。

## 使用规则

- `lookup_api`/`lookup-api`的`catalogue_groups`给出当前固定目录中的声明类别及条数，可用返回的键填写精确`group`过滤。计数覆盖筛选和分页前的整个目录，不是设备支持数量；未知类别仍返回空结果，不自动换组。先核对类别、所属类和版本，再展开完整声明。

- For multiple `search` excerpts or `research` passages, `provenance_mode="shared"` (CLI `--provenance-mode shared`) can reduce repeated source metadata. Resolve each `provenance_ref` through this response's `sources`, then combine it with the item's `provenance` to obtain the complete source. Items without a reference keep their full inline provenance. References are response-local; retain their source mapping when citing or saving results. Ranking, text, filters and pagination are unchanged, and default `inline` remains compatible.

- 搜索按相关性分页，单次最多10条；`total_matches`仅为当前词法条件下的命中数。需要更多证据时，保持同一query、repository/source_id/version/manual_id与match，传回返回的`next_offset`和`result_set_id`；`next_offset=null`表示该结果集已到末尾，不表示所有相关事实都已找到。`offset`按结果条数计，和`get`的字符偏移不同；字符预算提前截断时必须用实际返回的`next_offset`，不能自行加limit。可以调整每页条数或摘要预算，无需遍历不相关命中。
- `result_set_id`用于确认续查仍是同一排序结果集，不是相机能力或回答准确性标识。查询、过滤或相关资料变化导致不匹配时返回`search_changed`，从offset0重新检索取得新标识；不得合并新旧页后声称完整。省略该标识仍可指定offset，但无法得到同一结果集的续查保护。自动索引准备不会忽略此错误。
- 操作流程先以空格分隔的任务关键词搜索`source_id=knowledge`，再展开命中块。`match=all`要求整个块及标题包含所有分析后的检索词，不会在无结果时自动降为部分匹配；CLI为`--match all`，默认`any`保留较宽的召回。长句会生成跨词中文n-gram，宜拆为关键词或多个子问题。需要特定仓库/版本时再添加相应过滤，已有API符号则直接用结构化查询。
- `all`是文字交集，不理解同义词、否定或适用条件，也不保证短摘要显示全部匹配词；用`get_chunk`展开后判断。无命中时核对词语、别名、来源与版本，不能据此断言功能不存在或静默换版本。
- `get_chunk`的`next_offset`续读当前片段；`previous_chunk_id`/`next_chunk_id`只连接同一节的各部分。同名标题再次出现时仍是另一节。`context_navigation`只覆盖同一文档快照（相同source id、路径与版本，不跨文档、路径或版本）：给出`document_first_chunk_id`（该文档首chunk）、当前节首片段`section_first_chunk_id`及前后章节的标题/首片段ID。从任意章节都可用`document_first_chunk_id`直接读回文档开头的导读，再按`next_section`跳转，无需逐节遍历；相邻顺序不是语义相关性，也不要求读取全书。
- **完整度字段。** 默认自然语言查询用该页剩余字符补全命中的 Markdown 原章节。完整章节放不下时，可补上同节的互补证据或已引用的脚注。`excerpt_scope="section"` 表示完整章节，`section_range` 和 `section_ranges` 表示只展示部分原文，具体行号见 `excerpt_ranges`。中间省略的原文以 `[…]` 标记。用同一 ID 与 `scope="section"` 可读完整章节。显式传入摘要或总字符预算时按索引块截取。
- `context_complete` 表示返回的章节或源 chunk 完整；`get`传非零`offset`或`max_chars`不足、`search`摘要被截断时为`false`。`chunk_context_complete`（搜索结果同在`provenance`内）单独表示该chunk本身是否一节的完整块，还是被拆分的节片段之一（表格/代码片段会重复表头/围栏）。`completeness_note`说明本次返回的是当前片段、分段章节还是未包含整份文档。完整chunk也不证明已取得回答所需全部证据；需要时按`next_offset`续读、读取相邻节或继续搜索并核对原文。
- API 名称、参数、枚举以 `lookup-api`/`api-entry` 返回的**精确声明**为准；查不到表示本地资料未覆盖，不是接口不存在，也不据相邻版本补写。
- `search` 与 `lookup_api` 支持唯一的仓库短名。同名时按 `ambiguous_repository` 返回的候选填写 `owner/repo`。`api-entry`／`get_api_entry` 的 `source.citation_url` 在存在时可直接引用已核对的 GitHub 提交和原文行。
- `parent`是类/枚举的精确名称，与名称、group、repository、commit共同过滤，再分页；不会跨类或跨版本回退。MCP为`lookup_api(parent="Config", name="enable_stream", group="python_member")`，CLI为`--parent Config`。返回多项时逐项选择所需重载；构造函数用`__init__`，类注册条目不是构造签名。`get_api_entry`有`next_offset`时继续读取，参数名、默认值和调用约定可能在后半段。
- 手册中的接线、供电、触发引脚、时序图先用 `manual-page` 读文本，需要图时 `render-page`；缺页或图无法渲染时保留阻塞。
- **原图局部查看。** 小字或线条难以辨认时，复用`render-page`/MCP `render_manual_page`，传`region=[x,y,width,height]`和`zoom`。区域是旋转后整页的归一化坐标：左上角为`(0,0)`，右下角为`(1,1)`；示例选择右上四分之一页。`zoom`为1–4的整数，基准整页长边为2000像素，局部内容从原PDF按该倍率重渲染。缩放不会恢复原扫描件中不存在的细节；裁剪也不能证明区域外没有脚注或续表。先定位整页，再选择需要核对的区域，必要时回看相邻内容。整页和局部渲染均需要同一 Poppler 安装中的 `pdfinfo` 和 `pdftoppm`。
- For fine details, use the existing page renderer with a normalized `[x, y, width, height]` region and integer zoom from 1 to 4. Coordinates refer to the displayed, rotated full page, with the origin at its top left. Keep the manual ID and physical page with each view; inspect surrounding labels and notes before interpreting a crop. Rendering evidence does not approve the transcription or establish device behavior.
- 手册页返回`extraction_method`、`structured_review_status`及`original_pdf_path`（相对资料根目录）。`reviewed`表示该页转换经过来源校核；`pending`时把文字当检索线索，核对任务实际用到的原页图表/单位/条件后采用。`visual_status=reviewed_for_topic_routing`只说明主题定位，不能替代转换准确性。使用随包原页或登记的官方来源核对。遇到 `visual_evidence`，按其中的版次和页码查看原图裁片及对应图。资料状态描述证据来源，设备支持按对应型号和版本确认。
- 全文搜索和`get_chunk`中的手册来源也返回对应页的提取方式与校核状态。只有登记路径及正文哈希与命中页一致，才采用登记的`reviewed`状态；缺失或不一致时不作已校核声明，应通过手册页和原PDF核对。校核状态描述资料转换，不能代替当前设备验证。
- 检索结果是资料证据，不是设备当前支持或当前读数；仍需设备读回确认。
- 结果要标记来源（repository/commit/路径）与验证状态。
- **HTML正文与原文定位。** 检索返回主区域的可读正文，保留代码、脚注、上下标与图片链接；复杂表格/公式可能保留原HTML。`provenance.retrieval_transform.extracted=false`表示原文回退，应查看警告和原页。行号是包含这些内容的原HTML块范围，SHA对应原文件；不是转换后Markdown的行号或哈希。标题/表头可能作为上下文重复，不能把重复部分误认为新的来源证据。
- 原资料中的相对网页/图片链接按`provenance.path`解析；遇到Sphinx源文件或旧目录断链，读[离线资料入口](source-navigation.md)。本地替代入口有明确证据和适用版本，服务不会自动改写上游链接，不能猜目录或把相近主题当原页副本。

## 任务合同

使用 `list_tasks(capability_id, offset, limit)` 列任务ID，再用 `get_task(task_id, offset, max_chars)` 分页读取版本条件、步骤、输出和验收；CLI对应 `tasks --capability-id C03` 与 `task T-C03-001`。合同是待执行流程，不是已有实机结果。

返回的`section_offsets`给出条件、步骤、验收和来源等字段在同一JSON文本中的精确字符位置。可把`section_offsets.acceptance`作为下一次`offset`直接跳到验收，CLI使用`task <ID> --offset <位置>`；按`next_offset`续读未完部分。每次按当前返回的位置读取，不跨任务或更新后的合同复用旧偏移。需要实施任务时，分别读完相关条件、步骤和验收，不能只看第一页的版本/来源就认为流程已完整。

每项任务都有`guides`列表，按顺序给出当前使用流程及相关补充页。取得合同后可用`section_offsets.guides`直接读取该列表，再按所需路径加载指南；无需为找用法先读完所有源码引用。指南路由只表示有对应说明，任务中的型号条件、具名缺项与未验证状态仍须分别核对。

检索入口按自身路径导入模块，普通Python与`python -I`均不需要设置PYTHONPATH；可从任意工作目录用入口绝对路径启动。

## 查某版修了什么 / Search releases and change lists

先选仓库和版本域：C++ SDK、ROS wrapper、Python wrapper、MIPI 驱动、同步示例和相机固件分别发布。离线索引含 GitHub Release 正文与附件名称、默认分支提交说明、Python/ROS 仓库内的 CHANGELOG。MIPI 或同步例程没有 GitHub Release 条目时，按板卡/JetPack/接口名查提交说明，再核对实际支持包。只查使用方法可指定 `--source-id knowledge`；查发布记录时去掉此条件。

```bash
python3 retrieval/run.py search 'FalsePositiveFilter' --repository orbbec/OrbbecSDK_v2 --version v2.10.6
python3 retrieval/run.py search 'CameraInfo distortion model' --repository OrbbecSDK_ROS1 --version v2.10.6
python3 retrieval/run.py search 'software trigger' --repository orbbec/OrbbecFirmware --version v1.3.19
python3 retrieval/run.py search 'metadata buffer release order' --repository orbbec/MIPI_Camera_Platform_Driver
```

ROS 1 的 Release 和 `v2-main`、`main` 两条分支历史均可检索。Release 条目返回标签提交及 GitHub 目标字段，变更记录返回历史分支与固定快照提交。部署时以标签实物和发布说明核对修复及 launch 文件。 / ROS 1 release records identify the tag commit. Change records identify the branch snapshot. Check both the actual release files and the notes before changing deployment. [ROS 1 版本指南](tasks/ros1-field-experience.md#ros1-versions)

固件按完整型号核对。同一产品的 Release 标签可能包含多行固件版本；版本筛选值保留上游表格中的 `v`。结果的 `release_published_at` 属于 GitHub 标签页，未必是该行固件的发布日期。305 和 330 系列另有[305 官网固件表](../upstream/official-guides/gemini305-maintenance/pages/firmware-release.md)与[330 官网固件表](../upstream/official-guides/gemini330-maintenance/pages/firmware-release.md)。驱动提交列表可按季度或快照 SHA 筛选；从结果内的具体提交链接核对变更，再查对应发行说明。RC 标签保留上游拼写和 GitHub prerelease 标记。

Use the exact repository and version strings shown in provenance. Read the [firmware directory](../upstream/github-history/OrbbecFirmware/firmware-products.md) for the relevant model. Check the minimum SDK and model columns of the selected firmware row, then verify the running camera's version. A commit can predate a tagged release. A result from a release page carries that page's status, tag and publication date.
