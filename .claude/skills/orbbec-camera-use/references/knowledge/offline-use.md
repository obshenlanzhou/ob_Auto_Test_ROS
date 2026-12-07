# 独立技能包与离线使用

手册正文支持离线查询。图表可从公开原件下载后查看，原页渲染也使用该下载。

Manual text is available offline. Use the public download link or render through `render-page`. [Camera guide images / 相机指南配图](../docs/document-images.md)

本页面向只拿到技能ZIP的使用环境，步骤不依赖维护仓库的tools目录。先确定当前需要的是读资料、CLI检索、MCP连接，还是运行相机工程；后者的SDK/驱动/系统依赖另行匹配。Agent及模型的连接方式由客户现有环境决定。

## 保留完整包结构

标准与WorkBuddy包提供同一套相机资料，按客户端选一种。通过客户端导入，或将解压出的完整orbbec-camera-use目录放到该客户端支持的技能位置。避免只复制SKILL.md、移动references中的文件，或在已有同名目录上叠加旧版本。

```text
orbbec-camera-use/
  SKILL.md
  references/
    knowledge/
    manifests/
    upstream/
    retrieval/
      run.py
      requirements.txt
```

Windows 若在解压时报“路径过长”或长文件名处的 `FileNotFoundError`，可用 Python 的 ZIP 模块和扩展长度绝对路径解压。包内保留了原有目录和文件名，个别资料的相对路径已超过传统 Windows 路径长度限制。以下 PowerShell 示例把新目录作为解压目标，替换为实际的解释器、ZIP 和目录：

```powershell
$ObDocsPython = 'C:/path/to/python.exe'
& $ObDocsPython -m zipfile -e 'D:\downloads\OrbbecCameraSkill-v0.1.0.zip' '\\?\D:\ob-skill'
```

解压后运行手册查询时，可使用正常的 `D:/ob-skill/orbbec-camera-use/references/retrieval/run.py` 路径。校验退出码后再使用新目录。

核对交付方提供的包SHA256及所选版本。upstream是用于阅读和索引的固定资料快照，包含按需收录的接口/代码，**不是完整SDK安装或构建目录**。SDK二进制、驱动、内核源树、Python环境不因这个目录存在而就绪。

部分PDF的文字层缺字，包内逐页Markdown已提供标明来源的OCR辅助文字，同页保留物理页码和公开来源，原页渲染使用登记的公开 PDF 下载。读取这些页不需要本机安装OCR引擎；需要核对表格、单位、符号或坐标图时仍须看原页。OCR置信度、可检索文字和选定页面的主题复核都不能证明整本手册转换准确。原文字层备份用于对照，不重复加入全文索引。

运行SDK按[来源选择](tasks/environment.md#sdk-source-selection)优先沿用客户工程的实际依赖，其次检查适用的本地完整源码/安装目录，缺少时再准备匹配的官方发行物。资料根目录与SDK运行路径分别指定；不从`references/upstream/`构建或导入SDK，也不将其作为动态库搜索目录。离线缺少运行资产时报告缺项，不在资料快照里补库凑齐。

<a id="offline-packages"></a>

## 核对离线依赖与相机运行 / Verify cached dependencies and a working camera environment

检查交付包是否备齐时，工位可保持联网并通过 SSH 操作。先用随附资料和依赖从空构建目录或空虚拟环境执行；若需在线补包，保留最先缺失的组件、取得的版本和来源，再记录补齐后的构建与相机数据。后续可把该组件纳入缓存重测。

The station can stay online while you check whether a delivery is self-contained. Try the supplied inputs in a fresh build directory or virtual environment. If a component is missing, record its version and source, then report the build and camera results after adding it.

Python 相机 SDK 的离线交付可直接在目标版本的空虚拟环境中检查 wheel 缓存。用该环境的解释器执行 `python -m pip install --no-index --find-links <wheel目录> <项目固定的SDK包及版本>`，再运行 `python -m pip check`。已有工程可能只用到 SDK 的部分依赖，能出流时仍可能缺少新环境正常安装所需的 wheel。按 pip 实际报告的包名、版本和平台补缓存，随后用空环境复核。

For an offline Python SDK handoff, test the wheel cache in a fresh environment with the target interpreter. Install the project's pinned SDK using `--no-index --find-links`, then run `python -m pip check`. A working prepared capture can use only part of the declared dependency set. Use the resolver's first missing package and platform tag to repair the cache.

已有 Windows wheel 缓存出现版本冲突时，先核对客户工程的 Python 小版本，再查 SDK wheel 的 `.dist-info/METADATA` 中生效的 `Requires-Dist`。例如 pyorbbecsdk2 2.1.3 在 CPython 3.11 要求 NumPy < 2 和 Open3D 0.18.0，在 3.12 要求 NumPy ≥ 2.1。还要核对所选 OpenCV wheel 对同一解释器的 NumPy 要求。为现有工程选择版本范围有交集的 wheel，保留已能采集的环境，在新目录验证。版本条件见[该版依赖声明](../upstream/pyorbbecsdk/pyproject.toml)。

On Windows, resolve the SDK and OpenCV wheels together for the project's Python minor version. Check the active `Requires-Dist` entries in both wheels if their NumPy requirements conflict. Keep the working capture environment intact while testing the repaired cache in a new environment.

## 按需要准备依赖

| 用法 | 所需条件 | 不自动具备的能力 |
| --- | --- | --- |
| 直接阅读指南和原PDF | Agent能读本地文件，或有相应阅读器 | 图中文字/几何需要实际看图，文字层为空不表示该页无内容 |
| CLI文字、API、任务与手册页查询 | Python 3.10+及标准库sqlite3，完整references | 不需相机SDK、MCP或向量模型；不读取设备当前值 |
| 手册页PNG渲染 | 另有同一 Poppler 安装中的 `pdftoppm`、`pdfinfo` 及本机依赖，两个命令均在 PATH 中 | 也可用 PDF 阅读器打开从公开直链下载的原件 |
| MCP stdio服务 | 同一Python环境安装[requirements.txt](../retrieval/requirements.txt)及完整传递依赖，客户端支持本地stdio | 只装mcp主wheel不等于依赖完整；能列工具不等于索引已建立 |
| 跨机3D点离线刚体解算/验证 | 所用Python环境另装NumPy，入口[spatial_alignment.py](../runtime/spatial_alignment.py) | `--help`不加载NumPy，帮助成功不能证明可计算；不包含相机采集或标志检测 |
| 保存数据的独立检查 | [verify_data.py](../runtime/verify_data.py)的Y16/PLY及同源aligned-cloud路径使用标准库；图像解码路径另需Pillow（导入名PIL） | MCP依赖不保证带NumPy或Pillow；读回文件不等于实时流验收 |
| GMSL部署工具 | 匹配Jetson/Linux目标、系统工具和具体任务前提，见[部署指南](tasks/gmsl-deployment.md) | 包可在三系统阅读，不表示Linux部署代码能在Windows/macOS主机直接执行 |
| 相机工程运行 | 匹配目标OS/架构、型号/固件/接口的SDK、wrapper、驱动与工程依赖 | 文档包和检索成功都不能代替真实取流或干净系统离线安装 |

检索Python可独立于客户相机工程的Python，避免为了检索替换业务依赖。当前MCP主依赖固定为mcp==1.30.0，包元信息要求Python>=3.10；传递依赖存在系统/Python版本条件，requirements.txt没有锁定整棵依赖树。

若任务需要上述离线计算/图像检查，在目标匹配的准备环境中另列实际选定并验证的NumPy/Pillow版本，与MCP依赖一起按下节方法下载wheel、记录哈希并离线安装。它们没有列在MCP的requirements.txt中，不应把该文件当成全部工具的统一依赖清单。仅阅读资料或运行纯文字检索时无需安装它们。记录版本的依据应为目标环境检查，不能把维护机版本当作所有平台的兼容承诺。


## Windows PDF rendering

For Windows native CLI/MCP, prepare `pdftoppm.exe`, `pdfinfo.exe` and their DLL dependencies in the same installation. Reuse a working installation when available. One option is the [conda-forge Poppler package](https://anaconda.org/conda-forge/poppler); this stage checked version 26.11.0 on Windows 10. The following PowerShell example uses a separate prefix and assumes Conda is available. Replace the paths with actual local paths:

```powershell
$ObRenderEnv = 'C:/path/to/orbbec-pdf-tools'
conda create --prefix $ObRenderEnv --override-channels -c conda-forge 'poppler=26.11.0' --yes
$env:PATH = "$ObRenderEnv/Library/bin;$env:PATH"
```

Use this environment for the subsequent `render-page` command or for the client that starts the MCP server. An already running desktop client does not inherit a different terminal's updated PATH; configure its server environment with the fully expanded PATH or start the client from the prepared environment. Other Python/MCP and camera SDK environments remain separate.

Verify by rendering the requested manual page and reading the returned PNG, including every required tile. `pdftoppm -v` normally writes version information to stderr; a PowerShell error-stream record alone does not prove the renderer failed. Check the native exit code and actual image output. For an offline Windows target, prepare the matching native packages and complete dependencies beforehand; copying only the EXE or the Python MCP wheels is insufficient.

## CLI与索引位置

纯结构化API/任务/手册查询直接读取本地清单。首次全文search按[检索准备流程](retrieval.md#首次检索准备由agent完成)自动准备所需缓存，再返回搜索结果；下面的命令供部署及维护参考，不要求用户手工执行。不传`--index`时索引自动写入当前用户缓存，按资料根路径哈希隔离，只读技能目录可保留原样；需要自行管理缓存位置时再传独立、可写的索引目录，且不传缓存位置不会被旧目录自动接管。升级资料后重新搜索，工具在来源检查通过后刷新索引，并返回当前chunk ID；不复用旧偏移。下面为Bash示例，三个路径都须替换为本机真实绝对路径：

```bash
OB_DOCS_PYTHON="/path/to/python3"
OB_SKILL_DIR="/path/to/orbbec-camera-use"
OB_INDEX_DIR="/path/to/writable/orbbec-doc-index"
"$OB_DOCS_PYTHON" "$OB_SKILL_DIR/references/retrieval/run.py" --index "$OB_INDEX_DIR" search "光学 坐标" --source-id knowledge --match all --max-chars 1500
"$OB_DOCS_PYTHON" "$OB_SKILL_DIR/references/retrieval/run.py" --index "$OB_INDEX_DIR" status
"$OB_DOCS_PYTHON" "$OB_SKILL_DIR/references/retrieval/run.py" lookup-api --name get_intrinsic --group python_member
```

Windows PowerShell使用自己的路径及调用运算符，例如下列首次搜索；其余子命令使用相同参数顺序：

```powershell
$ObDocsPython = 'C:/path/to/python.exe'
$ObSkillDir = 'C:/path/to/orbbec-camera-use'
$ObIndexDir = 'C:/path/to/writable/orbbec-doc-index'
& $ObDocsPython "$ObSkillDir/references/retrieval/run.py" --index $ObIndexDir search "optical coordinates" --source-id knowledge
```

CLI的全局`--index`放在build/search等子命令前。入口自行定位references，无需切换cwd或设置PYTHONPATH。build写入所选索引，不修改相机设置，也不下载资料。默认search会按需准备缺失或过期缓存；get遇到旧索引时应重新search取得当前ID。损坏缓存、来源诊断或写入权限错误仍需定位。需要搜索保持纯读取时，在`search`参数中加`--no-auto-index`，由维护流程显式build。不能通过删来源校验或换成另一版本结果掩盖问题。

## MCP依赖在联网侧准备

先在与目标OS、CPU架构和Python版本匹配的准备环境中取得全部wheel，使用实际交付包的requirements.txt。下面仅示范准备和离线安装流程，路径换为该环境的真实路径；不要加no-deps而漏掉传递依赖。

```bash
# 联网准备环境；OB_DOCS_PYTHON、OB_SKILL_DIR按上一节设置
OB_WHEELHOUSE="/path/to/target-wheelhouse"
"$OB_DOCS_PYTHON" -m pip download --only-binary=:all: --dest "$OB_WHEELHOUSE" \
  -r "$OB_SKILL_DIR/references/retrieval/requirements.txt"
```

没有目标wheel时先解决该平台依赖，不能把源码包或联网现装当作已准备好离线运行。跨平台下载还须核对ABI、平台标签和环境条件，不能把某个Linux wheel目录用于所有系统。记录实际wheel文件名、版本、SHA256、目标平台和解释器；将完整wheel目录及清单送到目标环境，校验后安装到独立检索虚拟环境。虚拟环境本身不跨平台复制；目标侧的Python、venv/pip能力须已准备。

```bash
# 离线目标环境；两个路径为已经准备好的本机环境和wheel目录
OB_MCP_PYTHON="/path/to/docs-venv/bin/python"
OB_WHEELHOUSE="/path/to/transferred-wheelhouse"
"$OB_MCP_PYTHON" -m pip install --no-index --only-binary=:all: \
  --find-links "$OB_WHEELHOUSE" -r "$OB_SKILL_DIR/references/retrieval/requirements.txt"
"$OB_MCP_PYTHON" -m pip check
```

安装失败保留缺少的具体包/标签及错误，不自动撤掉no-index。pip check只核对依赖声明，不证明服务、图像渲染或相机工程已经运行；真正离线可用还需在目标无网条件下另行验证。上面的准备与安装未由当前文档建设检查代替执行。

## 不依赖配置生成脚本的stdio条目

MCP配置完成后由客户端启动本地stdio服务，无需用户另开终端常驻。首次全文search会在来源检查通过后按需准备或刷新缓存；其它查询和连接本身不构建索引。MCP的args中可在`--mcp`后加入`--no-auto-index`改为显式维护索引。以下是通用mcpServers包装示例，替换三个绝对路径；若客户端使用其他外层结构，按其配置格式填写相同command和args，保留已有服务。

```json
{
  "mcpServers": {
    "orbbec-camera-docs": {
      "command": "/absolute/path/to/docs-venv/bin/python",
      "args": [
        "/absolute/path/to/orbbec-camera-use/references/retrieval/run.py",
        "--mcp",
        "--index",
        "/absolute/path/to/writable/orbbec-doc-index"
      ]
    }
  }
}
```

Windows的command可写`C:/path/to/docs-venv/Scripts/python.exe`，JSON中使用正斜线或正确转义反斜线。args每项为独立参数，含空格的路径保持为一个JSON字符串。**--mcp必须是run.py后的第一个参数**，其后才放--index；这与CLI子命令的位置不同。使用客户端可执行的Python路径，不把整条shell命令塞进command，也不依赖交互终端的激活环境。

这是本地stdio服务，无需HTTP地址或额外端口。MCP主环境缺依赖时仍可按前述条件使用纯CLI；索引或资料错误应按原错误处理，不能回退到过期来源。13个工具的含义、分页和错误字段见[检索说明](retrieval.md)。

## 相机运行依赖另行交付

只准备任务实际需要的发行物，保留完整版本和哈希，不把资料离线、依赖离线与干净系统离线安装混为一项通过结果：

- C/C++：目标发行包的头文件、库、CMake配置、运行时扩展及真正需要的系统依赖，见[环境指南](tasks/environment.md)。
- Python：匹配解释器/ABI/OS/架构的wrapper wheel及依赖；源码构建还需对应SDK输入、工具链和缓存，见[构建指南](tasks/python-build.md)。
- ROS 2：匹配ROS发行版的包或源码工作区、消息/描述包、SDK和系统依赖，见[ROS接入](ros2.md)。
- GMSL：精确主控/载板/BSP/内核与相机组合的驱动、启动配置及恢复输入，见[GMSL指南](tasks/gmsl.md)。
- LeRobot、增强深度或升级任务：另外核对框架/后端、模型授权资源或对应固件载荷，按各任务的具名条件准备，不因技能包已安装而推断这些资产可用。

目标环境的原工程入口、相机身份、请求profile和数据检查仍按[任务合同与指南](tasks/README.md)执行。先确认资料可读和依赖齐备，再分别记录Agent加载、查询、工程运行及真实数据结果。
