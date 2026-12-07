# 跨相机刚体外参的离线解算与验证 / Estimate and verify extrinsics from recorded multi-camera observations

**入口**：`runtime/spatial_alignment.py`（纯 Python + numpy，离线；不 import 相机 SDK，不访问设备、GPU 或网络）。

**范围**：只根据用户已采集的**对应 3D 标志点**估计两个相机**光学坐标系**之间的刚体变换；不读写相机内参或工厂标定，不生成、不持久化“外参文件”给 SDK，**结果不证明物理同步**。真实相机组合的实测外参仍待采集与验收；本工具通过仅表示离线算法与输入校验正确。

<a id="recorded-rigid-transform"></a>

## 跨相机对应点的坐标系与变换方向 / Fit a rigid transform between two camera optical frames

For each recorded point set, identify the camera, optical frame, active profile and length unit. Pair the same physical landmarks across cameras. Fit a rotation and translation from the source optical frame into the target frame using only the fitting pairs. Apply that transform unchanged to the independent holdout pairs and report their 3D residuals. The [offline solver and verifier](../../runtime/spatial_alignment.py) accept separate JSON inputs for these two operations.

<a id="1-约定"></a>

### 从源相机拟合到目标光学坐标系 / Fit a rigid source-to-target transform without scale

Fit a proper rotation and translation in metres. Keep the scale fixed, retain the source and target frame IDs, and apply the same matrix to held-out correspondences.

- 方向：**source → target**，列向量 `y = R·x + t`；`x` 为源相机光学坐标系下坐标（m），`y` 为目标相机光学坐标系下坐标（m）。
- 输出 4×4 齐次矩阵，**统一以米为单位**（`matrix_units: "m"`），即使输入为 mm。
- 只估计**刚体**：`det(R) = +1`，**不估计尺度**（`scale_estimated: false`）。对应关系含镜像/反射时不会被伪装成完美拟合。
- 所有点位输入须显式声明单位（`m` 或 `mm`），未声明或未知单位直接拒绝；不默认单位矩阵，不合成用户数据。

## 2. 数据准备

以下是公共视场对应点的采集路线，不是所有跨机标定方法的必要前提。已知共同参考系位姿的变换链或CAD标称计算见[多机指南](multi-camera.md#4-跨机空间标定)；本解算器仍要求真实的3D对应点，不能用待求变换合成拟合或验证数据。

1. 两个相机观察同一组物理标志点（如靶点/棋盘角点，需能在两个相机的**点云或标志跟踪**中定位 3D 坐标）。相机装置与目标保持固定时可以分次采集；任一侧发生相对运动时，须建立满足误差要求的时间对应关系，不能把不同位置当作同一点。
2. 为每个标志分配**唯一且两相机一致**的 `point_id`（字符串）。
3. 拆分两批点：
   - **拟合点（fit）**：至少 3 个且不共线（平面非共线可以解算，见 §6）。用于求 R,t。
   - **独立验证点（verification）**：ID 与拟合点**完全不重叠**，采集时未参与拟合并独立测量目标坐标。用于评估，**不能**用于重拟合。
4. 记录：两个相机的**逻辑 ID**（如序列号或部署名）与光学 frame 名称；采集所用的 profile、时间戳与标志定位方法。
5. 标志在三维空间中尽量**非共面**分布、分散占满重叠视野；共面点虽然可解，但对垂直平面方向的约束弱。

验收容差（`rmse_tolerance_m`、`max_tolerance_m`）必须由调用者**在运行前**给出，单位米、非负有限；工具不内置任何验收阈值。

### 从客户图像取得对应点

先接入客户已有的采集与标志检测流程，保留其图像格式、发布/保存接口和退出行为。下面是工程适配步骤；离线解算器本身不检测标志、不采集深度，也不替客户生成测量值。

1. **固定每侧的坐标系。** 记录实际设备、流/profile、光学frame、内参、畸变与图像处理阶段。原始深度图、D2C后的图和彩色图不能共用一个未经确认的内参。按[标定与反投影指南](calibration.md)和[光学坐标基准](optical-coordinate-reference.md)核对，机械安装尺寸不直接作为实测外参。
2. **找到同一个物理点。** 两侧检测结果用靶标身份及其固定点编号关联，不能按各自检测数组的先后顺序配对。遮挡、错误编号、重复检测或缺少深度的点保留拒绝原因；不能用另一侧经待求变换生成的点补齐。静止目标允许在固定装置下分次采集；运动目标须记录并满足所需同步条件。
3. **把检测像素关联到正确深度。** 在彩色图上检测的角点不能直接索引未对齐深度。使用已核对的D2C/投影关系，或在实际匹配的深度像素系定位；保留原图、处理后图、像素位置、深度来源及关联方法。检查边界、遮挡和目标边缘的深度混合；亚像素检测并不自动提供亚像素深度。邻域选点/插值规则和无效值处理应在拟合前固定，不能为降低残差而临时换规则。
4. **各自独立反投影。** 确认帧格式和行布局，按本帧比例把原始深度转换为所用API要求的单位；深度是轴向Z，不是到光心的欧氏距离。先满足所用畸变模型/针孔输入条件，再按[坐标转换接口与失败语义](calibration.md)得到XYZ。不要将像素(u,v)和深度拼成三维坐标，也不要对已经以米或毫米表达的ROS深度重复乘SDK比例。
5. **留下可追查的测量记录。** 每个点保存设备与frame、采集帧/时间、标志ID、检测像素、实际深度、比例/单位、参数来源、XYZ和拒绝原因。两侧独立记录，只有真实共同观测才进入对应集合。解算JSON只包含所需字段；原图与测量记录作为旁路证据保留，不因工具schema未要求就丢弃。
6. **预先留出验证数据。** 验证点不得用于求解、选择参数或筛选最优变换。若依据验证误差调整了检测/深度规则或变换，应重新采集独立验证集。覆盖实际重叠工作范围，分别检查采集/对应点失败和几何残差，不能只报告留下来的好点。

### 将变换用于原工程

在客户实际消费XYZ的代码处应用 `p_target = R * p_source + t`，单位与输出矩阵一致；方向相反时使用 `R.T` 和 `-R.T * t`。保留每个输出的frame语义。将原始深度光学坐标变换到另一个相机后，不能再次套用同一D2C外参；若消费者要求彩色光学系或机器人基座系，明确每一段不同的变换和乘法顺序。

ROS工程先读取已有TF链，再决定发布或消费哪一段静态变换，避免一个child存在冲突父帧或重复发布。这里的矩阵把source坐标转换为target坐标；若使用对应的父target、子source表示，平移为source原点在target中的位置，旋转也须按这一方向转换。核对实际TF查询方向及转换后的独立点，不能只看RViz中点云大致重合。

最后检查原消费者实际使用了新变换、帧名与单位正确，且未破坏原工程取流、保存和正常释放。保存矩阵文件、发布一个TF或调用解算工具只完成了其中一步。若用户要求实时融合，还需按原帧率和同步条件检查持续输出；不能用静态标志点的离线误差替代整项任务验收。

## 3. solve 输入 schema（JSON object）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `direction` | string | 是 | 必须为 `"source_to_target"` |
| `source_unit` | string | 是 | `"m"` 或 `"mm"` |
| `target_unit` | string | 是 | `"m"` 或 `"mm"` |
| `frames.source_logical_id` | string | 是 | 源相机逻辑 ID |
| `frames.target_logical_id` | string | 是 | 目标相机逻辑 ID |
| `frames.optical_frame` | string | 是 | 光学坐标系名称（如 `camera_optical`） |
| `fit_unit` | string | 是 | 拟合点坐标单位（`m`/`mm`） |
| `fit_point_ids` | string[] | 是 | 唯一 ID，≥3，无重复，对应坐标无重复；两端 ID 必须逐项一致 |
| `fit_source_points` | number[][3] | 是 | 源相机下拟合点坐标 |
| `fit_target_points` | number[][3] | 是 | 目标相机下同一批点坐标，数量与 ID 一致 |
| `rmse_tolerance_m` / `max_tolerance_m` | number | 否 | 验收阈值（m，≥0，有限）；二者需同时给出才能得出 `verified` |
| `verification` | object | 否 | 独立验证数据（见下表），没有则为 `not_verified` |

`verification` 对象：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `verification_unit` | string | 是 | `m`/`mm` |
| `verification_point_ids` | string[] | 是 | ≥3，唯一，**不得与 `fit_point_ids` 重叠** |
| `verification_source_points` | number[][3] | 是 | 源相机下验证点 |
| `verification_target_points` | number[][3] | 是 | 目标相机下验证点 |
| `source_logical_id` / `target_logical_id` | string | 是 | 必须与顶层 `frames` 一致 |

所有坐标须为有限数值（禁止 NaN/Inf、布尔、字符串）；ID 数与点数须一致。

## 4. verify 输入 schema

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `transform.matrix` | number[4][4] | 是 | 有限数值；底行须为 `[0,0,0,1]` |
| `transform.matrix_units` | string | 是 | 必须为 `"m"`（矩阵须以米表示） |
| `transform.direction` | string | 是 | 必须为 `"source_to_target"`；不从矩阵推断 |
| `transform.frames.source_logical_id` / `target_logical_id` / `optical_frame` | string | 是 | 与 `frames` 逐项比较 |
| `transform.fit_point_ids` | string[] | 是 | 非空拟合点 ID 列表，用于检查与验证点不重叠 |
| `frames` | object | 是 | 数据对应的逻辑 ID 与光学 frame |
| `rmse_tolerance_m` / `max_tolerance_m` | number | 是 | 验收阈值（m，≥0，有限） |
| `verification_source_point_ids` / `verification_source_points` / `verification_source_unit` | — | 是 | 独立对应数据源侧 |
| `verification_target_point_ids`（可选）/ `verification_target_points` / `verification_target_unit` | — | 是 | 目标侧；ID 缺省时与源侧同名 |

verify 检查项（任一失败 → `status: "failed"`，退出码 4）：

- 矩阵有限且底行为 `[0,0,0,1]`（不满足按无效输入处理，退出码 2）；
- `R` 正交：`max|R·Rᵀ − I| ≤ 1e-6`；
- `det(R) = +1`（容差 1e-6）；`det = −1` 直接拒绝；
- `direction`、`matrix_units`、三处 frame/逻辑 ID 与数据一致；
- 验证点 ID 与 `transform.fit_point_ids` 不重叠（重叠按无效输入处理）；无训练出处不视为独立验收；
- 验证残差 RMSE 与 max 均 ≤ 调用者容差。

## 5. 运行

```bash
# --help 无需 numpy
python3 runtime/spatial_alignment.py --help

python3 runtime/spatial_alignment.py solve  --input solve.json  --output transform.json
python3 runtime/spatial_alignment.py verify --input verify.json --output verify-result.json
```

`--output` 省略时结果 JSON 打印到 stdout。stdout 不含 NaN/Infinity。

退出码：

| 码 | 含义 |
|---|---|
| 0 | solve：解算成功（无论是否 `accepted`）；verify：全部检查通过 |
| 2 | 输入无效（JSON 非法、字段缺失、几何退化等），stderr 输出机器可读错误对象，无 traceback |
| 3 | 当前解释器缺少 numpy（`--help` 不需要） |
| 4 | solve：独立验证超出容差；verify：某项检查失败（结果 JSON 在 stdout，含 `failed_checks`） |

## 6. 输出字段（solve）

| 字段 | 说明 |
|---|---|
| `status` / `command` / `schema_version` | `"ok"` 等 |
| `accepted` / `verification_status` | 仅当有独立验证点且给出容差并通过时为 `true` / `"verified"`；无独立数据为 `"not_verified"`（`accepted: false`）；超出容差为 `"failed"` |
| `transform.matrix` | 4×4，`y = R·x + t`，单位米 |
| `transform.matrix_units` / `direction` / `frames` | 方向、光学 frame 与逻辑 ID 元数据 |
| `transform.det_rotation` | `R` 行列式（应为 +1） |
| `transform.fit_point_ids` | 拟合点 ID 出处（verify 复用） |
| `fit.fit_residuals` | 拟合数据上的 `point_count`、`mean_m`、`rmse_m`、`p95_m`、`max_m`、逐点残差；给出容差时附 `pass`；无容差时 `pass: null` |
| `verification.verification_residuals` | 独立数据上的同项；另含 `train_point_ids`、`source_point_ids` |
| `degeneracy` | `rank`、`planarity_rms_ratio`、`condition_number`、`coplanar`、`hints`（精度/近退化提示） |

**残差含义**：残差为 `‖R·x + t − y‖`（米），针对**给定对应点**。它反映标志定位误差、对应错误（错误点只会抬高残差，不会被“吸收”成尺度，因为尺度固定为 1）及模型失配，**不**等于全视野任意像素的几何误差，也不代表时间同步正确。

**验收指标含义**：`rmse_tolerance_m` 约束独立验证点的均方根误差；`max_tolerance_m` 约束最大单点误差。阈值由使用者按应用需求设定；工具不判定“外参可发布”。

交付要求指定平均三维距离时，用独立验证集的 `mean_m` 与约定上限比较。P95 使用排序后位置 `(n−1)×0.95` 的线性插值。以上距离单位都是米，报告毫米时乘 1000。工具的 `verified` 使用 RMSE 和最大值；客户按均值验收时应使用其约定的指标另行判定。

For a mean-distance acceptance limit, compare the holdout set’s `mean_m` to that limit. The tool also reports the linearly interpolated `p95_m`. Its built-in verification gate uses RMSE and maximum distance.

## 7. 最小样例（含实际输出）

拟合点为非共面三维点；目标坐标为绕 Z 旋转 90°、平移 `(0.1, −0.2, 0.3) m` 后手算得到（`(x,y,z) → (0.1−y, −0.2+x, 0.3+z)`）。独立验证点为另外三个 ID。源侧以 mm 给出，目标侧以 m 给出。

`solve.json`：

```json
{
  "direction": "source_to_target",
  "source_unit": "mm", "target_unit": "m",
  "frames": {"source_logical_id": "depth-front", "target_logical_id": "color-top",
             "optical_frame": "camera_optical"},
  "fit_unit": "mm",
  "fit_point_ids": ["p0", "p1", "p2", "p3", "p4"],
  "fit_source_points": [[1000, 0, 0], [0, 2000, 0], [0, 0, 3000],
                        [1000, 2000, 3000], [-10, 20, 30]],
  "fit_target_points": [[0.1, 0.8, 0.3], [-1.9, -0.2, 0.3], [0.1, -0.2, 3.3],
                        [-1.9, 0.8, 3.3], [0.08, -0.21, 0.33]],
  "rmse_tolerance_m": 0.001, "max_tolerance_m": 0.002,
  "verification": {
    "verification_unit": "mm",
    "verification_point_ids": ["v0", "v1", "v2"],
    "verification_source_points": [[200, 700, 1100], [1300, -400, 600], [-600, 1200, -800]],
    "verification_target_points": [[-0.6, 0.0, 1.4], [0.5, 1.1, 0.9], [-1.1, -0.8, -0.5]],
    "source_logical_id": "depth-front", "target_logical_id": "color-top"
  }
}
```

输出节选（矩阵与残差为便于阅读的舍入值，实际浮点尾差以运行结果为准）：

```json
{
  "accepted": true,
  "verification_status": "verified",
  "transform": {
    "matrix": [[0.0, -1.0, 0.0, 0.1],
               [1.0, 0.0, 0.0, -0.2],
               [0.0, 0.0, 1.0, 0.3],
               [0.0, 0.0, 0.0, 1.0]],
    "matrix_units": "m", "direction": "source_to_target",
    "frames": {"source_logical_id": "depth-front", "target_logical_id": "color-top",
               "optical_frame": "camera_optical"},
    "det_rotation": 1.0, "scale_estimated": false,
    "fit_point_ids": ["p0", "p1", "p2", "p3", "p4"]
  },
  "fit": {"fit_residuals": {"point_count": 5, "rmse_m": 0.0, "max_m": 0.0, "pass": true}},
  "verification": {"status": "verified", "accepted": true,
    "verification_residuals": {"point_count": 3, "rmse_m": 0.0, "max_m": 0.0,
                               "rmse_tolerance_m": 0.001, "max_tolerance_m": 0.002, "pass": true,
                               "point_ids": ["v0", "v1", "v2"]}},
  "degeneracy": {"rank": 3, "coplanar": false, "hints": []}
}
```

`verify.json`：把上面 `transform` 块与独立数据一起提交：

```json
{
  "transform": {"matrix": [[0.0, -1.0, 0.0, 0.1], [1.0, 0.0, 0.0, -0.2],
                           [0.0, 0.0, 1.0, 0.3], [0.0, 0.0, 0.0, 1.0]],
                "matrix_units": "m", "direction": "source_to_target",
                "frames": {"source_logical_id": "depth-front", "target_logical_id": "color-top",
                           "optical_frame": "camera_optical"},
                "fit_point_ids": ["p0", "p1", "p2", "p3", "p4"]},
  "frames": {"source_logical_id": "depth-front", "target_logical_id": "color-top",
             "optical_frame": "camera_optical"},
  "rmse_tolerance_m": 0.001, "max_tolerance_m": 0.002,
  "verification_source_point_ids": ["v0", "v1", "v2"],
  "verification_source_unit": "mm",
  "verification_source_points": [[200, 700, 1100], [1300, -400, 600], [-600, 1200, -800]],
  "verification_target_point_ids": ["v0", "v1", "v2"],
  "verification_target_unit": "m",
  "verification_target_points": [[-0.6, 0.0, 1.4], [0.5, 1.1, 0.9], [-1.1, -0.8, -0.5]]
}
```

输出包含逐项 `checks`（`direction`、`rotation_orthonormal`、`rotation_det_plus1`、`matrix_units_m`、`frames_*`、`residual_within_tolerance`）、`failed_checks`、`train_point_ids` 与 `verification_residuals`。

## 8. 平面点精度

- 三点或全部点共面时，算法仍有唯一的最小二乘刚体解（只要求秩 ≥ 2），**不会错误地要求 rank = 3**。
- 已知对应关系且点不共线的平面三维点可以约束刚体变换，不能仅凭第三个奇异值为零判定解不唯一。`coplanar` 是几何描述；有效条件数取前两个奇异方向。
- 点过于集中或接近共线会放大噪声；独立验证点应覆盖目标工作范围。非共面点有助于验证超出平面后的误差。

## 9. 失败处理

| 现象 | 过程与处理 |
|---|---|
| 退出码 2，`target_unit is required` 等 | 补齐单位/字段；单位从不推断 |
| `collinear` | 拟合点共线或重合；增加分散点 |
| `duplicate coordinates` | 两个 ID 坐标相同（常见于重复检测或 ID 错配）；核对对应 |
| `overlap fit IDs` | 验证点与拟合点重叠；独立验证必须来自从未参与拟合的点 |
| `verification_status: "failed"`（退出 4） | 独立残差超容差：检查对应错误、单位、方向与采集条件；**不要**把验证点并回拟合集凑通过 |
| solve 目标为镜像对应 | 拟合残差大但不为零，`det(R)` 仍为 +1；不得据此声称刚体完美拟合，排查是否为坐标系手性/方向错误 |
| verify `det(R) = -1` / 非正交 / 底行错误 / 方向或 frame 不符 | 退出 4（底行无法解析的按 2）；按 `failed_checks` 修正 |
| verify 无训练出处或不重叠证据 | 无法证明独立性；不宣称验收通过 |

## 10. 本轮状态与边界

- 状态：离线算法与输入校验已由独立单元测试覆盖（std 库 unittest，预期值来自手写公式）；**尚无真实相机组合的外参实测**，能力状态仍为未验证。
- 误差报告只针对给定对应点；不证明曝光/触发同步、不覆盖时间戳对齐、不代表整幅图像或全工作距离的误差。
- 不读取/写入相机内参、D2C 参数或工厂标定；结果不自动写回 SDK 或 ROS 配置。
- 参考：[多机与跨机空间标定](multi-camera.md)、[标定参数读取](calibration.md)。
