const state = {
  config: {},
  logOffset: 0,
  polling: null,
  statusPollPending: false,
  selectedRunId: null,
  selectedRunIds: new Set(),
  workspace: "framework",
  standaloneTests: [],
  standaloneTest: null,
  setupDefaults: {},
  resultSummaryRunId: null,
  currentSnapshot: null,
  deviceQueryPending: false,
  activeMode: "functional",
  modeConfigs: {},
  transportMultiCamera: false,
  transportCameraConfigPath: "",
  transportCameraPlan: null,
  transportCameraDialogRequest: null,
  transportLaunchKey: "",
  transportLaunchRequest: null,
  transportLaunchArguments: null,
  transportGpuCapability: null,
};

const $ = (id) => document.getElementById(id);
const MAX_VISIBLE_LOG_LINES = 100;
const TRANSPORT_MODE = "transport_latency";
const TRANSPORT_COMMUNICATION = {
  cross_process: "跨进程",
  intra_process: "同进程 IPC",
};
const TRANSPORT_RELIABILITY = {
  best_effort: "Best Effort",
  reliable: "Reliable",
};
const IMU_CONTROLS = new Set(["streamAccel", "streamGyro", "streamSyncImu"]);
const SIDE_COLOR_CONTROLS = new Set(["streamLeftColor", "streamRightColor"]);
const GPU_UNSUPPORTED_CONTROLS = new Set(["streamIr", ...SIDE_COLOR_CONTROLS]);
const PRESET_IMAGE_STREAMS = {
  dual_color: ["left_color", "right_color"],
  dual_ir: ["left_ir", "right_ir"],
};
const THEME_STORAGE_KEY = "orbbec-ui-theme";
const THEME_COLORS = {
  light: "#f4f7fb",
  dark: "#07101d",
};
const ACTIVE_RUN_STATUSES = new Set(["starting", "running", "stopping"]);
const TERMINAL_RUN_STATUSES = new Set(["passed", "failed", "interrupted", "warning"]);
const STATUS_LABELS = {
  idle: "空闲",
  starting: "启动中",
  running: "运行中",
  stopping: "停止中",
  passed: "已通过",
  failed: "失败",
  interrupted: "已中断",
  warning: "警告",
};
const RESULT_SUMMARY_LABELS = {
  rounds: "运行轮次",
  successes: "成功次数",
  successful_restarts: "成功重启",
  launch_attempts: "启动轮次",
  passed_runs: "通过轮次",
  completed_runs: "完成轮次",
  passed_tests: "通过测试",
  completed_tests: "完成测试",
  attempted_cycles: "执行轮次",
  passed_cycles: "通过轮次",
  failed_cycles: "失败轮次",
  completed_cycles: "完成轮次",
  recovery_successes: "恢复成功",
  recovery_failures: "恢复失败",
  failed_runs: "失败轮次",
  failed_tests: "失败测试",
  failed_restarts: "失败重启",
  failure_count: "失败次数",
  topic_count: "Topic 数量",
  warning_count: "警告数量",
};
const STANDALONE_SUMMARY_ALIASES = {
  successes: ["successes", "successful_restarts", "passed_runs", "passed_tests", "passed_cycles"],
  failures: ["failures", "failed_restarts", "failed_runs", "failed_tests", "failed_cycles"],
  completed: ["rounds", "completed_runs", "completed_tests", "completed_cycles", "launch_attempts"],
  warnings: ["warning_count"],
};
const STANDALONE_NORMALIZED_SUMMARY_KEYS = new Set(
  Object.values(STANDALONE_SUMMARY_ALIASES).flat()
);
const DEFAULT_SETUPS = {
  "2": {
    ros: "/opt/ros/humble/setup.bash",
    camera: "",
    cameraPlaceholder: "/path/to/orbbecsdk_ros2/install/setup.bash",
  },
  "1": {
    ros: "/opt/ros/one/setup.bash",
    camera: "",
    cameraPlaceholder: "/path/to/orbbecsdk_ros1/devel/setup.bash",
  },
};
const SINGLE_CAMERA_LAUNCH_FILES = {
  "2": [
    "astra.launch.py",
    "astra2.launch.py",
    "dabai_a.launch.py",
    "dabai_al.launch.py",
    "dabai_dcw2.launch.py",
    "dabai_max_pro.launch.py",
    "femto.launch.py",
    "femto_bolt.launch.py",
    "femto_mega.launch.py",
    "gemini2.launch.py",
    "gemini210.launch.py",
    "gemini2L.launch.py",
    "gemini345.launch.py",
    "gemini345_lg.launch.py",
    "gemini435_le.launch.py",
    "gemini_301_series.launch.py",
    "gemini_330_series.launch.py",
    "gemini_330_series_low_cpu.launch.py",
    "gemini_330_series_sdk_json.launch.py",
  ],
  "1": [
    "astra.launch",
    "astra2.launch",
    "dabai_a.launch",
    "dabai_al.launch",
    "dabai_dcw2.launch",
    "dabai_max_pro.launch",
    "femto.launch",
    "femto_bolt.launch",
    "femto_mega.launch",
    "gemini2.launch",
    "gemini210.launch",
    "gemini2L.launch",
    "gemini345.launch",
    "gemini345_lg.launch",
    "gemini435_le.launch",
    "gemini_301_series.launch",
    "gemini_330_series.launch",
    "gemini_330_series_low_cpu.launch",
    "gemini_330_series_nodelet.launch",
    "gemini_330_series_nodelet_low_cpu.launch",
    "gemini_330_series_sdk_json.launch",
  ],
};
const MULTI_CAMERA_LAUNCH_FILES = {
  "2": ["multi_camera.launch.py", "multi_camera_synced.launch.py"],
  "1": ["multi_camera.launch", "multi_camera_nodelet.launch", "multi_camera_synced.launch"],
};
const CUSTOM_STANDALONE_LAUNCH = ":custom";
const SPECIAL_LAUNCH_CONFIGS = {
  "gemini_301_series.launch.py": [{ value: "dual_color", label: "Dual Color · 双彩色" }],
  "gemini_301_series.launch": [{ value: "dual_color", label: "Dual Color · 双彩色" }],
  "gemini2L.launch.py": [{ value: "dual_ir", label: "Dual IR · 双红外" }],
  "gemini2L.launch": [{ value: "dual_ir", label: "Dual IR · 双红外" }],
};
const STREAM_CONTROLS = {
  enable_color: "streamColor",
  enable_left_color: "streamLeftColor",
  enable_right_color: "streamRightColor",
  enable_depth: "streamDepth",
  enable_ir: "streamIr",
  enable_left_ir: "streamLeftIr",
  enable_right_ir: "streamRightIr",
  enable_point_cloud: "streamPointCloud",
  enable_colored_point_cloud: "streamColoredPointCloud",
  enable_accel: "streamAccel",
  enable_gyro: "streamGyro",
  enable_sync_output_accel_gyro: "streamSyncImu",
};
const STREAM_PROFILE_INPUTS = [...document.querySelectorAll("#streamOptions .stream-profile input")];
const DEFAULT_MODE_CONFIG = {
  performance_scenario: "",
  transport_mode: "cross_process",
  transport_receiver: "standard",
  transport_camera_config: "",
  transport_reliability: "best_effort",
  transport_warmup_frames: "",
  transport_warmup_timeout_sec: "",
  launch_file: "",
  launch_config: "generic",
  stream_options: {},
  run_count: "1",
  continue_on_error: false,
  duration: "",
  stable_seconds: "10",
  stream_timeout: "60",
  max_gap_seconds: "1.5",
  restart_delay: "2",
  image_topics: "",
  warning_interval_sec: "1.0",
  warmup_sec: "2.0",
  save_csv: "true",
  queue_size: "10",
  camera_name: "",
  serial_number: "",
  usb_port: "",
  config_file_path: "",
  launch_args: "",
};

function applyTheme(theme, persist = true) {
  const nextTheme = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = nextTheme;
  document.querySelector('meta[name="theme-color"]').content = THEME_COLORS[nextTheme];
  for (const button of document.querySelectorAll("[data-theme-value]")) {
    button.setAttribute("aria-pressed", String(button.dataset.themeValue === nextTheme));
  }
  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch (_) {}
  }
}

function initTheme() {
  applyTheme(document.documentElement.dataset.theme, false);
  for (const button of document.querySelectorAll("[data-theme-value]")) {
    button.addEventListener("click", () => applyTheme(button.dataset.themeValue));
  }
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const payload = await response.json();
  if (!response.ok) {
    const message = payload.errors ? payload.errors.join("\n") : payload.error || response.statusText;
    const error = new Error(message);
    error.details = payload.errors || [payload.error || response.statusText];
    error.payload = payload;
    error.output = payload.output || "";
    throw error;
  }
  return payload;
}

let toolUpdateInfo = {};
let toolUpdateBusy = false;

function renderToolUpdate(message = toolUpdateInfo.message || "") {
  const { remote, ref, current, latest, enabled, state: updateState } = toolUpdateInfo;
  $("toolUpdateUpstream").textContent = remote && ref ? `${remote}/${ref.replace(/^refs\/heads\//, "")}` : "—";
  for (const [id, revision] of [["toolUpdateCurrent", current], ["toolUpdateLatest", latest]]) {
    $(id).textContent = revision?.slice(0, 12) || "—";
    $(id).title = revision || "";
  }
  $("toolUpdateStatus").textContent = message;
  $("checkToolUpdate").disabled = toolUpdateBusy || !(enabled || toolUpdateInfo.retry_initialization);
  $("applyToolUpdate").disabled = toolUpdateBusy || updateState !== "available";
  $("closeToolUpdate").disabled = toolUpdateBusy && updateState !== "initializing";
}

async function waitForUpdatedUI(previousInstance, latest) {
  for (let attempt = 0; attempt < 120; attempt++) {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    try {
      const info = await api("/api/update");
      if (info.instance !== previousInstance && info.current === latest) {
        window.location.reload();
        return;
      }
    } catch (_) {
      // The listening socket is temporarily closed during restart.
    }
  }
  throw new Error("代码已更新，等待 Web UI 重启超时。请重新打开测试工具页面。");
}

async function toolUpdate(action) {
  if (toolUpdateBusy) return;
  toolUpdateBusy = true;
  let message = "";
  try {
    if (action === "apply") {
      renderToolUpdate("正在更新代码…");
      const { current, latest } = toolUpdateInfo;
      const result = await api("/api/update/apply", {
        method: "POST", body: JSON.stringify({ current, latest }),
      });
      toolUpdateInfo = { ...toolUpdateInfo, state: "restarting", current: result.latest };
      renderToolUpdate("代码已更新，正在重启 Web UI…");
      await waitForUpdatedUI(result.instance, result.latest);
    } else if (action === "check") {
      renderToolUpdate("正在检查远端提交…");
      toolUpdateInfo = await api("/api/update/check", { method: "POST", body: "{}" });
    } else {
      toolUpdateInfo = {};
      renderToolUpdate("正在读取当前版本…");
      toolUpdateInfo = await api("/api/update");
      while (toolUpdateInfo.state === "initializing" && $("toolUpdateDialog").open) {
        renderToolUpdate();
        await new Promise((resolve) => setTimeout(resolve, 1000));
        toolUpdateInfo = await api("/api/update");
      }
    }
  } catch (error) {
    toolUpdateInfo = { ...toolUpdateInfo, state: "unchecked" };
    message = error.message;
  } finally {
    toolUpdateBusy = false;
    renderToolUpdate(message || toolUpdateInfo.message);
  }
}

function deviceQueryPayload() {
  if (state.workspace === "standalone") {
    const values = standaloneCurrentValues();
    const rosVersion = String(values.ros_version || "2");
    const defaults = state.setupDefaults[rosVersion] || {};
    return {
      ros_version: rosVersion,
      ros_domain_id: $("standaloneRosDomainId").value.trim(),
      ros_localhost_only: $("standaloneRosLocalhostOnly").checked,
      ros_setup: values.ros_setup || defaults.ros_setup || "",
      camera_setup: values.driver_setup || defaults.driver_setup || "",
    };
  }
  return {
    ros_version: $("rosVersion").value,
    ros_domain_id: $("rosVersion").value === "2" ? $("rosDomainId").value.trim() : "",
    ros_localhost_only: $("rosLocalhostOnly").checked,
    ros_setup: $("rosSetup").value.trim(),
    camera_setup: $("cameraSetup").value.trim(),
  };
}

function deviceFact(label, value) {
  const fact = document.createElement("div");
  const name = document.createElement("span");
  const content = document.createElement("strong");
  name.textContent = label;
  content.textContent = value || "—";
  fact.append(name, content);
  return fact;
}

function devicePresetGroup(label, presets = []) {
  const group = document.createElement("div");
  group.className = "device-presets";
  const title = document.createElement("span");
  title.textContent = `${label} (${presets.length})`;
  const values = document.createElement("div");
  values.className = "device-preset-values";
  if (presets.length) {
    for (const preset of presets) {
      const chip = document.createElement("code");
      chip.textContent = preset;
      values.appendChild(chip);
    }
  } else {
    values.textContent = "—";
  }
  group.append(title, values);
  return group;
}

function renderDevices(payload) {
  const devices = payload.devices || [];
  const content = $("deviceInfoContent");
  content.replaceChildren();
  $("deviceInfoSummary").textContent = devices.length
    ? `检测到 ${devices.length} 台相机 · 查询耗时 ${payload.elapsed_seconds ?? "—"} 秒`
    : "未检测到相机，请检查连接、权限和 Camera ROS Setup。";

  if (!devices.length) {
    const empty = document.createElement("div");
    empty.className = "device-info-state";
    empty.innerHTML = "<span>◎</span><strong>未发现设备</strong><p>可点击刷新重新查询。</p>";
    content.appendChild(empty);
  }
  devices.forEach((device, index) => {
    const card = document.createElement("article");
    card.className = "device-card";
    const header = document.createElement("header");
    const order = document.createElement("span");
    const title = document.createElement("div");
    order.textContent = String(index + 1).padStart(2, "0");
    title.innerHTML = "<small>ORBBEC CAMERA</small><h3></h3>";
    title.querySelector("h3").textContent = device.name || `相机 ${index + 1}`;
    header.append(order, title);

    const facts = document.createElement("div");
    facts.className = "device-facts";
    facts.append(
      deviceFact("PID", device.pid),
      deviceFact("Serial", device.serial),
      deviceFact("Connection", device.connection),
      deviceFact("Firmware", device.firmware_version),
      deviceFact("USB Port", device.usb_port),
      deviceFact("Preset Version", device.preset_version)
    );
    card.append(
      header,
      facts,
      devicePresetGroup("Device Presets", device.device_presets),
      devicePresetGroup("Color Presets", device.color_presets)
    );
    content.appendChild(card);
  });

  const raw = $("deviceRawOutput");
  raw.classList.toggle("is-hidden", !payload.output);
  raw.querySelector("pre").textContent = payload.output || "";
}

async function refreshDevices() {
  if (state.deviceQueryPending) return;
  state.deviceQueryPending = true;
  const button = $("refreshDevices");
  const content = $("deviceInfoContent");
  button.disabled = true;
  button.textContent = "查询中…";
  $("deviceInfoSummary").textContent = "正在运行 list_devices_node，请稍候…";
  content.innerHTML = '<div class="device-info-state loading"><span>◌</span><strong>正在查询相机</strong></div>';
  $("deviceRawOutput").classList.add("is-hidden");
  try {
    const payload = await api("/api/devices", {
      method: "POST",
      body: JSON.stringify(deviceQueryPayload()),
    });
    renderDevices(payload);
  } catch (error) {
    $("deviceInfoSummary").textContent = "相机信息查询失败";
    content.replaceChildren();
    const failure = document.createElement("div");
    failure.className = "device-info-state error";
    const mark = document.createElement("span");
    const title = document.createElement("strong");
    const detail = document.createElement("p");
    mark.textContent = "×";
    title.textContent = "无法获取设备信息";
    detail.textContent = error.message;
    failure.append(mark, title, detail);
    content.appendChild(failure);
    const raw = $("deviceRawOutput");
    raw.classList.toggle("is-hidden", !error.output);
    raw.querySelector("pre").textContent = error.output || "";
  } finally {
    state.deviceQueryPending = false;
    button.disabled = false;
    button.innerHTML = '<span aria-hidden="true">↻</span> 刷新';
  }
}

function showDeviceInfo() {
  const dialog = $("deviceInfoDialog");
  if (typeof dialog.showModal === "function") {
    dialog.showModal();
  } else {
    dialog.setAttribute("open", "");
  }
  refreshDevices();
}

function readStreamOptions(activeOnly = false) {
  const options = {};
  for (const [name, id] of Object.entries(STREAM_CONTROLS)) {
    const input = $(id);
    if (!activeOnly || !input.disabled) {
      options[name] = input.value;
    }
  }
  for (const input of STREAM_PROFILE_INPUTS) {
    if ((!activeOnly || !input.disabled) && input.value.trim()) {
      options[input.name] = input.value.trim();
    }
  }
  return options;
}

function formPayload() {
  const mode = $("mode").value;
  const transport = mode === TRANSPORT_MODE;
  const gpu = isGpuSelection();
  const cameraPlan = transportCameraConfig();
  const usesPerformanceScenario = mode === "performance" || mode === "all";
  const restart = mode === "restart";
  const streamStall = mode === "stream_stall";
  return {
    ros_version: $("rosVersion").value,
    ros_domain_id: $("rosDomainId").value.trim(),
    ros_localhost_only: $("rosLocalhostOnly").checked,
    ros_setup: $("rosSetup").value.trim(),
    camera_setup: $("cameraSetup").value.trim(),
    mode,
    ...(usesPerformanceScenario ? { performance_scenario: $("performanceScenario").value } : {}),
    ...(transport ? {
      transport_receiver: gpu ? "gpu" : "standard",
      transport_camera_config: cameraPlan,
      ...(!gpu ? {
        transport_mode: $("transportMode").value,
        transport_reliability: $("transportReliability").value,
        transport_warmup_timeout_sec: $("transportWarmupTimeout").value.trim(),
      } : {}),
      transport_warmup_frames: $("transportWarmupFrames").value
        ? String($("transportWarmupFrames").valueAsNumber) : "",
    } : {
      run_count: $("runCount").value.trim(),
      continue_on_error: $("continueOnError").checked,
    }),
    launch_config: $("launchConfig").value,
    stream_options: readStreamOptions(!cameraPlan),
    ...(mode !== "functional" ? { duration: frameworkDurationValue(mode) } : {}),
    ...(restart || streamStall ? { image_topics: $("imageTopics").value } : {}),
    ...(restart ? {
      stable_seconds: $("stableSeconds").value.trim(),
      stream_timeout: $("streamTimeout").value.trim(),
      max_gap_seconds: $("maxGapSeconds").value.trim(),
      restart_delay: $("restartDelay").value.trim(),
    } : {}),
    ...(streamStall ? {
      warning_interval_sec: $("warningIntervalSec").value.trim(),
      warmup_sec: $("warmupSec").value.trim(),
      save_csv: $("saveCsv").value,
      queue_size: $("queueSize").value.trim(),
    } : {}),
    camera_name: $("cameraName").value.trim(),
    serial_number: $("serialNumber").value.trim(),
    usb_port: $("usbPort").value.trim(),
    config_file_path: $("configFilePath").value.trim(),
    launch_file: $("launchFile").value.trim(),
    launch_args: $("launchArgs").value,
  };
}

const CAMERA_FIELD_LABELS = {
  name: ["相机名称", "Camera Name"],
  "serial-number": ["序列号", "Serial Number"],
  "usb-port": ["USB 端口", "USB Port"],
  "device-ip": ["设备 IP", "Device IP"],
  "device-port": ["设备端口", "Device Port"],
  "config-file-path": ["参数配置 YAML", "Config YAML"],
};
const DEFAULT_NETWORK_DEVICE_PORT = "8090";
const CAMERA_FIELD_PLACEHOLDERS = {
  name: "camera_01",
  "serial-number": "CV2R1610002F",
  "usb-port": "2-1",
  "device-ip": "192.168.1.10",
  "device-port": DEFAULT_NETWORK_DEVICE_PORT,
  "config-file-path": "/path/to/camera_config.yaml",
};
const CAMERA_FIELDS_BY_KIND = {
  usb: ["name", "serial-number", "usb-port"],
  network: ["name", "device-ip", "device-port"],
};
const STANDALONE_GROUPS = [
  { id: "environment", number: "02", title: "运行环境", subtitle: "Runtime environment" },
  { id: "configuration", number: "03", title: "测试配置", subtitle: "Test configuration" },
  { id: "cameras", number: "04", title: "目标相机", subtitle: "Target cameras" },
  { id: "limits", number: "05", title: "结束条件", subtitle: "Stop conditions" },
  { id: "advanced", number: "06", title: "高级参数", subtitle: "Advanced options", collapsible: true },
];

function createFieldLabel(primaryText, secondaryText = "", required = false) {
  const label = document.createElement("span");
  label.className = "field-label";
  if (required) label.classList.add("required-label");
  const primary = document.createElement("b");
  primary.textContent = primaryText;
  label.appendChild(primary);
  if (secondaryText) {
    const secondary = document.createElement("small");
    secondary.textContent = secondaryText;
    label.appendChild(secondary);
  }
  return label;
}

function choiceParts(choice) {
  if (typeof choice === "object") {
    return [String(choice.value ?? ""), String(choice.label ?? choice.value ?? "")];
  }
  return [String(choice), String(choice)];
}

function cameraKind(camera = {}) {
  if (camera["device-ip"] || camera["device-port"]) return "network";
  if (camera["serial-number"] || camera["usb-port"]) return "usb";
  const hasNetworkFields =
    Object.hasOwn(camera, "device-ip") || Object.hasOwn(camera, "device-port");
  const hasUsbFields =
    Object.hasOwn(camera, "serial-number") || Object.hasOwn(camera, "usb-port");
  return hasNetworkFields && !hasUsbFields ? "network" : "usb";
}

function cameraHasValues(camera = {}) {
  return Object.values(camera).some((value) => String(value || "").trim());
}

function addCameraRow(container, kind, camera = {}, field = {}, onRemove = () => {}) {
  const row = document.createElement("section");
  row.className = "camera-row";
  row.dataset.cameraKind = kind;
  const rowHeader = document.createElement("div");
  rowHeader.className = "camera-row-header";
  const heading = document.createElement("div");
  heading.className = "camera-row-heading";
  const headingTitle = document.createElement("strong");
  headingTitle.textContent = kind === "usb" ? "USB 相机" : "网络相机";
  const headingHint = document.createElement("small");
  headingHint.textContent = kind === "usb"
    ? "Serial Number / USB Port"
    : "Device IP / Device Port";
  heading.append(headingTitle, headingHint);
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "camera-remove";
  remove.textContent = "移除";
  remove.addEventListener("click", () => {
    row.remove();
    onRemove();
    updateFormReadiness();
  });
  rowHeader.append(heading, remove);
  row.appendChild(rowHeader);
  const cameraFields = [...CAMERA_FIELDS_BY_KIND[kind]];
  if (field.config_file_required) cameraFields.push("config-file-path");
  for (const name of cameraFields) {
    const label = document.createElement("label");
    label.dataset.cameraFieldName = name;
    const [primary, secondary] = CAMERA_FIELD_LABELS[name];
    const title = createFieldLabel(primary, secondary, name === "config-file-path");
    const input = document.createElement("input");
    input.type = "text";
    input.dataset.cameraField = name;
    input.value = camera[name]
      || (kind === "network" && name === "device-port" ? DEFAULT_NETWORK_DEVICE_PORT : "");
    input.placeholder = CAMERA_FIELD_PLACEHOLDERS[name] || "";
    if (name === "config-file-path") {
      input.classList.add("path-input");
      input.title = input.value;
      input.addEventListener("input", () => { input.title = input.value; });
    }
    label.append(title, input);
    row.appendChild(label);
  }
  container.appendChild(row);
}

function standaloneValueControl(control) {
  if (control?.dataset.standaloneInput === "launch_file" && control.value === CUSTOM_STANDALONE_LAUNCH) {
    return control.closest(".standalone-field").querySelector("[data-standalone-launch-path]") || control;
  }
  return control;
}

function updateStandaloneLaunchPath(select) {
  const path = select.closest(".standalone-field").querySelector("[data-standalone-launch-path]");
  const custom = select.value === CUSTOM_STANDALONE_LAUNCH;
  path.disabled = !custom;
  path.required = custom && select.required;
  path.closest("label").classList.toggle("is-hidden", !custom);
}

function renderStandaloneLaunchOptions(select, rosVersion, preferred) {
  const path = select.closest(".standalone-field").querySelector("[data-standalone-launch-path]");
  const value = launchFileForRosVersion(preferred, rosVersion);
  const keepCustom = select.value === CUSTOM_STANDALONE_LAUNCH;
  const files = [...(SINGLE_CAMERA_LAUNCH_FILES[rosVersion] || []), ...(MULTI_CAMERA_LAUNCH_FILES[rosVersion] || [])];
  const requiredText = select.dataset.launchFilenameContains;
  if (requiredText) {
    const matches = file => file.split("/").pop().toLowerCase().includes(requiredText);
    const fallback = launchFileForRosVersion(select.dataset.launchDefault, rosVersion);
    const allowed = [...new Set([...files, fallback, value].filter(matches))];
    select.replaceChildren(...allowed.map(file => new Option(file, file)));
    select.value = matches(value) ? value : fallback;
    updateStandaloneLaunchPath(select);
    return;
  }
  const placeholder = select.required ? "请选择 Launch 文件" : "使用脚本默认 Launch";
  select.replaceChildren(new Option(placeholder, ""), ...files.map(file => new Option(file, file)),
    new Option("自定义 Launch 文件…", CUSTOM_STANDALONE_LAUNCH));
  if ((value && !files.includes(value)) || (keepCustom && !value)) {
    select.value = CUSTOM_STANDALONE_LAUNCH;
    path.value = value;
  } else {
    select.value = value;
    path.value = launchFileForRosVersion(path.value, rosVersion);
  }
  path.placeholder = launchFileForRosVersion(path.dataset.placeholder, rosVersion);
  path.title = path.value;
  updateStandaloneLaunchPath(select);
}

function createStandaloneLaunchField(wrapper, field, value, rosVersion) {
  const label = document.createElement("label");
  const select = document.createElement("select");
  select.dataset.standaloneInput = field.name;
  select.dataset.standaloneLaunchPicker = "";
  if (field.launch_filename_contains) {
    select.dataset.launchFilenameContains = field.launch_filename_contains.toLowerCase();
    select.dataset.launchDefault = field.default;
  }
  select.required = Boolean(field.required);
  select.className = "path-input";
  label.append(createFieldLabel(field.label, field.label_en, field.required), select);

  const customLabel = document.createElement("label");
  customLabel.className = "standalone-launch-path";
  const path = document.createElement("input");
  path.type = "text";
  path.className = "path-input";
  path.dataset.standaloneLaunchPath = "";
  path.dataset.placeholder = field.placeholder || "/path/to/camera.launch.py";
  customLabel.append(createFieldLabel("自定义路径"), path);
  wrapper.append(label, customLabel);
  renderStandaloneLaunchOptions(select, rosVersion, value);
  select.addEventListener("input", () => updateStandaloneLaunchPath(select));
  select.addEventListener("change", () => {
    updateStandaloneLaunchPath(select);
    if (!path.disabled) path.focus();
  });
  path.addEventListener("input", () => { path.title = path.value; });
  path.addEventListener("change", updateStandaloneConditions);
  return wrapper;
}

function createStandaloneField(field, value, rosVersion) {
  const wrapper = document.createElement("div");
  wrapper.className = "standalone-field";
  wrapper.dataset.fieldName = field.name;
  wrapper.dataset.fieldType = field.type;
  wrapper.dataset.fieldGroup = field.group;
  if (field.when) wrapper.dataset.when = JSON.stringify(field.when);
  if (field.type === "path") wrapper.classList.add("standalone-path-field", "grid-span-2");
  if (field.name === "launch_file" && field.type === "path") {
    return createStandaloneLaunchField(wrapper, field, value, rosVersion);
  }

  if (field.type === "camera-list") {
    wrapper.classList.add("grid-span-2");
    const header = document.createElement("div");
    header.className = "camera-editor-header";
    const addSelect = document.createElement("select");
    addSelect.className = "camera-add-select";
    addSelect.setAttribute("aria-label", "添加相机");
    for (const [value, text] of [
      ["", "＋ 添加相机"],
      ["usb", "USB 相机"],
      ["network", "网络相机"],
    ]) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = text;
      addSelect.appendChild(option);
    }
    header.appendChild(addSelect);
    const editor = document.createElement("div");
    editor.className = "camera-editor";
    const examples = document.createElement("p");
    examples.className = "field-note camera-examples";
    examples.textContent = field.max_items === 1
      ? "可按相机名称、序列号、USB 端口或网络地址定位一台相机。"
      : "USB 相机使用序列号或 USB 端口定位；网络相机使用设备 IP 和端口定位。";
    wrapper.append(header);
    if (field.note) {
      const note = document.createElement("p");
      note.className = "field-note camera-limit-note";
      note.textContent = field.note;
      wrapper.appendChild(note);
    }
    wrapper.append(examples, editor);
    const maximum = Number(field.max_items);
    const hasMaximum = Number.isFinite(maximum);
    const syncCameraAddActions = () => {
      const reachedMaximum = hasMaximum
        && editor.querySelectorAll(".camera-row").length >= maximum;
      header.classList.toggle("is-hidden", reachedMaximum);
      addSelect.disabled = reachedMaximum;
    };
    const appendCamera = (kind, camera = {}) => {
      if (hasMaximum && editor.querySelectorAll(".camera-row").length >= maximum) return;
      addCameraRow(editor, kind, camera, field, syncCameraAddActions);
      syncCameraAddActions();
    };
    const cameras = Array.isArray(value) ? value.filter(cameraHasValues) : [];
    cameras.forEach((camera) => appendCamera(cameraKind(camera), camera));
    addSelect.addEventListener("change", () => {
      if (addSelect.value) appendCamera(addSelect.value);
      addSelect.value = "";
      updateFormReadiness();
    });
    syncCameraAddActions();
    return wrapper;
  }

  const label = document.createElement("label");
  const title = createFieldLabel(field.label || field.name, field.label_en, field.required);
  let control;
  if (field.type === "select") {
    control = document.createElement("select");
    for (const choice of field.choices || []) {
      const [choiceValue, choiceLabel] = choiceParts(choice);
      const option = document.createElement("option");
      option.value = choiceValue;
      option.textContent = choiceLabel;
      control.appendChild(option);
    }
    control.value = String(value ?? "");
  } else if (field.type === "list") {
    control = document.createElement("textarea");
    control.rows = 3;
    control.value = Array.isArray(value) ? value.join("\n") : String(value || "");
    control.placeholder = field.placeholder || "示例值 1\n示例值 2";
  } else if (field.type === "flag" || field.type === "boolean") {
    label.classList.add("checkbox-field", "standalone-checkbox");
    control = document.createElement("input");
    control.type = "checkbox";
    control.checked = Boolean(value);
  } else {
    control = document.createElement("input");
    control.type = field.type === "integer" || field.type === "number" ? "number" : "text";
    if (field.type === "number") control.step = "any";
    if (field.type === "integer") control.step = "1";
    if (field.min !== undefined) control.min = String(field.min);
    if (field.max !== undefined) control.max = String(field.max);
    control.value = String(value ?? "");
    if (field.name === "ros_setup") {
      control.placeholder = "自动识别 ROS 环境；未识别时请填写 setup.bash 路径";
    } else if (field.placeholder) {
      control.placeholder = field.placeholder;
    } else if (field.type === "duration") {
      control.placeholder = "300 / 15m / 2h";
    }
  }
  if (field.type === "path") {
    control.classList.add("path-input");
    control.title = control.value;
    control.addEventListener("input", () => { control.title = control.value; });
  }
  control.dataset.standaloneInput = field.name;
  if (field.required) control.required = true;
  label.append(title, control);
  wrapper.appendChild(label);
  return wrapper;
}

function createStandaloneGroup(definition) {
  const element = document.createElement(definition.collapsible ? "details" : "section");
  element.className = definition.collapsible
    ? "form-section compact-section standalone-group"
    : "form-section standalone-group";
  element.dataset.standaloneGroup = definition.id;
  const heading = document.createElement(definition.collapsible ? "summary" : "div");
  heading.className = "section-title";
  const number = document.createElement("span");
  number.textContent = definition.number;
  const copy = document.createElement("div");
  const title = document.createElement("b");
  title.textContent = definition.title;
  const subtitle = document.createElement("small");
  subtitle.textContent = definition.subtitle;
  copy.append(title, subtitle);
  const status = document.createElement("em");
  status.className = "section-status";
  status.textContent = "检查中";
  heading.append(number, copy, status);
  if (definition.collapsible) {
    const arrow = document.createElement("i");
    arrow.setAttribute("aria-hidden", "true");
    arrow.textContent = "⌄";
    heading.appendChild(arrow);
  }
  const fields = document.createElement("div");
  fields.className = "dynamic-fields standalone-group-fields";
  fields.id = `standalone-${definition.id}-fields`;
  if (definition.id === "limits") {
    const note = document.createElement("p");
    note.className = "field-note limits-note grid-span-2";
    note.textContent = "满足任一条件即结束；留空表示不限制。";
    fields.appendChild(note);
  }
  if (definition.collapsible) {
    const content = document.createElement("div");
    content.className = "section-content";
    content.appendChild(fields);
    element.append(heading, content);
  } else {
    element.append(heading, fields);
  }
  return { element, fields, status };
}

function standaloneCurrentValues() {
  const values = {};
  if (!state.standaloneTest) return values;
  for (const field of state.standaloneTest.fields || []) {
    const wrapper = document.querySelector(`.standalone-field[data-field-name="${field.name}"]`);
    if (!wrapper || wrapper.classList.contains("is-hidden")) continue;
    if (field.type === "camera-list") {
      values[field.name] = [...wrapper.querySelectorAll(".camera-row")].map((row) =>
        Object.fromEntries(
          [...row.querySelectorAll("[data-camera-field]")].map((input) => [
            input.dataset.cameraField,
            input.value.trim(),
          ])
        )
      );
      continue;
    }
    const control = standaloneValueControl(wrapper.querySelector("[data-standalone-input]"));
    if (field.type === "flag" || field.type === "boolean") {
      values[field.name] = control.checked;
    } else if (field.type === "list") {
      values[field.name] = control.value.split("\n").map((item) => item.trim()).filter(Boolean);
    } else {
      values[field.name] = control.value.trim();
    }
  }
  return values;
}

function updateStandaloneConditions() {
  const values = {};
  for (const control of document.querySelectorAll("[data-standalone-input]")) {
    const input = standaloneValueControl(control);
    values[control.dataset.standaloneInput] = input.type === "checkbox" ? input.checked : input.value;
  }
  for (const wrapper of document.querySelectorAll(".standalone-field[data-when]")) {
    const condition = JSON.parse(wrapper.dataset.when);
    const visible = Object.entries(condition).every(
      ([name, expected]) => String(values[name] ?? "") === String(expected)
    );
    wrapper.classList.toggle("is-hidden", !visible);
  }
  updateFormReadiness();
}

function setupDefaultsForVersion(rosVersion) {
  const fallback = DEFAULT_SETUPS[rosVersion] || DEFAULT_SETUPS["2"];
  const configured = state.setupDefaults?.[rosVersion] || {};
  return {
    ros: configured.ros_setup ?? fallback.ros,
    camera: configured.driver_setup || fallback.camera,
    cameraPlaceholder: fallback.cameraPlaceholder,
  };
}

function initializeRosSetupVersions(control, rosVersion) {
  control.rosSetupVersion = String(rosVersion);
  control.rosSetupsByVersion = {[String(rosVersion)]: control.value.trim()};
}

function applyRosSetupDefault(control, defaults, rosVersion) {
  const nextVersion = String(rosVersion);
  const paths = control.rosSetupsByVersion || {};
  if (control.rosSetupVersion) paths[control.rosSetupVersion] = control.value.trim();
  control.value = paths[nextVersion] ?? defaults.ros;
  control.rosSetupsByVersion = paths;
  control.rosSetupVersion = nextVersion;
  control.placeholder = defaults.ros || "未识别到唯一 ROS 环境，请填写 setup.bash 路径";
}

function launchFileForRosVersion(launchFile, rosVersion) {
  const value = String(launchFile || "").trim();
  if (rosVersion === "1" && value.endsWith(".launch.py")) {
    return value.slice(0, -3);
  }
  if (rosVersion === "2" && value.endsWith(".launch")) {
    return `${value}.py`;
  }
  return value;
}

function updateStandaloneRosVersion(rosVersion) {
  const defaults = setupDefaultsForVersion(rosVersion);
  const rosSetup = document.querySelector(
    '[data-standalone-input="ros_setup"]'
  );
  const driverSetup = document.querySelector(
    '[data-standalone-input="driver_setup"]'
  );
  const launchFile = document.querySelector(
    '[data-standalone-input="launch_file"]'
  );
  if (rosSetup) {
    applyRosSetupDefault(rosSetup, defaults, rosVersion);
  }
  if (driverSetup) {
    driverSetup.value = defaults.camera;
    driverSetup.placeholder = defaults.cameraPlaceholder || defaults.camera;
  }
  if (launchFile) {
    if (launchFile.hasAttribute("data-standalone-launch-picker")) {
      renderStandaloneLaunchOptions(launchFile, rosVersion, standaloneValueControl(launchFile).value);
    } else {
      launchFile.value = launchFileForRosVersion(launchFile.value, rosVersion);
      launchFile.placeholder = launchFileForRosVersion(launchFile.placeholder, rosVersion);
    }
  }
  for (const field of state.standaloneTest?.fields || []) {
    if (field.launch_filename_contains) continue;
    const versionDefaults = field.defaults_by_ros_version;
    if (!versionDefaults || versionDefaults[rosVersion] === undefined) continue;
    const control = document.querySelector(
      `[data-standalone-input="${field.name}"]`
    );
    if (control) control.value = String(versionDefaults[rosVersion]);
  }
  updateStandaloneDomainControl(rosVersion);
}

function updateStandaloneDomainControl(rosVersion) {
  const control = $("standaloneRosDomainId");
  const localhostControl = $("standaloneRosLocalhostOnly");
  const enabled = String(rosVersion) === "2";
  control.disabled = !enabled;
  control.title = enabled
    ? "ROS 2 Domain ID，留空表示不设置"
    : "ROS 1 不使用 Domain ID";
  localhostControl.disabled = !enabled;
  localhostControl.title = enabled
    ? "按 ROS 2 发行版限制节点只能通过本机接口发现和通信"
    : "ROS 1 不使用 ROS 2 discovery range 配置";
}

function renderStandaloneForm(testId = "") {
  const test =
    state.standaloneTests.find((item) => item.id === testId) || state.standaloneTests[0];
  state.standaloneTest = test || null;
  const groupRoot = $("standaloneFieldGroups");
  const domainField = $("standaloneRosDomainId").closest(".standalone-field");
  const localhostField = $("standaloneRosLocalhostOnly").closest(".standalone-field");
  const rosEnvironmentFields = [domainField, localhostField];
  groupRoot.replaceChildren();
  if (!test) {
    $("standaloneFieldStaging").append(...rosEnvironmentFields);
    $("standaloneDescription").textContent = "没有找到可用的独立脚本清单。";
    $("standaloneVersion").textContent = "TOOL v—";
    return;
  }
  $("standaloneTest").value = test.id;
  $("standaloneDescription").textContent = test.description || "";
  $("standaloneVersion").textContent = `TOOL v${test.version || "—"}`;
  $("standaloneVersion").title = `${test.title || test.id} 当前版本`;
  $("standaloneRisk").textContent = test.confirmation || "";
  $("standaloneRisk").classList.toggle("is-hidden", test.risk !== "high");
  const groups = Object.fromEntries(
    STANDALONE_GROUPS.map((definition) => {
      const group = createStandaloneGroup(definition);
      groupRoot.appendChild(group.element);
      return [definition.id, group];
    })
  );
  let domainAttached = false;
  for (const field of test.fields || []) {
    const group = groups[field.group] || groups.configuration;
    const fieldNode = createStandaloneField(field, test.values?.[field.name], test.values?.ros_version || "2");
    if (field.name === "ros_setup") {
      initializeRosSetupVersions(fieldNode.querySelector("[data-standalone-input]"), test.values?.ros_version || "2");
    }
    group.fields.appendChild(fieldNode);
    if (field.type === "camera-list") {
      const cameraActions = fieldNode.querySelector(".camera-editor-header");
      const groupHeading = group.element.querySelector(".section-title");
      groupHeading.insertBefore(cameraActions, group.status);
    }
    if (field.name === "ros_version") {
      group.fields.append(...rosEnvironmentFields);
      domainAttached = true;
    }
  }
  const multiCameraLaunchWarning = document.createElement("p");
  multiCameraLaunchWarning.className = "risk-banner multi-camera-launch-warning grid-span-2";
  multiCameraLaunchWarning.setAttribute("role", "note");
  const multiCameraLaunchWarningTitle = document.createElement("strong");
  multiCameraLaunchWarningTitle.textContent = "多相机 Launch 提示：";
  multiCameraLaunchWarning.append(
    multiCameraLaunchWarningTitle,
    "页面设置的日志级别和 Launch 参数不会生效，请直接在 Launch 文件中配置。"
  );
  groups.advanced.fields.prepend(multiCameraLaunchWarning);
  if (!domainAttached) groups.environment.fields.prepend(...rosEnvironmentFields);
  const limitFieldCount = groups.limits.fields.querySelectorAll(".standalone-field").length;
  groups.limits.fields.querySelector(".limits-note")
    ?.classList.toggle("is-hidden", limitFieldCount < 2);
  for (const group of Object.values(groups)) {
    const hasFields = Boolean(group.fields.querySelector(".standalone-field"));
    group.element.classList.toggle("is-hidden", !hasFields);
  }
  for (const control of document.querySelectorAll("[data-standalone-input]")) {
    control.addEventListener("change", () => {
      if (control.dataset.standaloneInput === "ros_version") {
        updateStandaloneRosVersion(control.value);
      }
      updateStandaloneConditions();
    });
  }
  updateStandaloneDomainControl(
    document.querySelector('[data-standalone-input="ros_version"]')?.value || "2"
  );
  updateStandaloneConditions();
  clearValidation("standaloneForm", "standaloneValidation");
}

async function loadStandaloneTests() {
  const payload = await api("/api/standalone/tests");
  state.setupDefaults = {
    ...state.setupDefaults,
    ...(payload.setup_defaults || {}),
  };
  state.standaloneTests = payload.tests || [];
  const select = $("standaloneTest");
  select.replaceChildren();
  for (const test of state.standaloneTests) {
    const option = document.createElement("option");
    option.value = test.id;
    option.textContent = `${test.title} · v${test.version || "—"}`;
    select.appendChild(option);
  }
  renderStandaloneForm(select.value);
  if (state.workspace === "standalone") switchWorkspace("standalone");
}

function truthy(value) {
  if (value === true) return true;
  return ["1", "true", "yes", "on"].includes(String(value || "").toLowerCase());
}

const DURATION_PATTERN = /^(\d+(?:\.\d+)?)([smh])?$/i;
const FRAMEWORK_ERROR_FIELDS = [
  ["domain id", "rosDomainId"],
  ["camera ros setup", "cameraSetup"],
  ["ros setup", "rosSetup"],
  ["launch_file", "launchFile"],
  ["launch config", "launchConfig"],
  ["launch arg", "launchArgs"],
  ["run_count", "runCount"],
  ["stable_seconds", "stableSeconds"],
  ["stream_timeout", "streamTimeout"],
  ["max_gap_seconds", "maxGapSeconds"],
  ["restart_delay", "restartDelay"],
  ["warning_interval_sec", "warningIntervalSec"],
  ["warmup_sec", "warmupSec"],
  ["queue_size", "queueSize"],
  ["transport_warmup_frames", "transportWarmupFrames"],
  ["transport_reliability", "transportReliability"],
  ["transport_receiver", "transportStandard"],
  ["transport_camera_config", "openTransportCameraConfig"],
  ["transport_warmup_timeout_sec", "transportWarmupTimeout"],
  ["duration", "duration"],
];

function validationIssue(target, message) {
  return { target, message };
}

function controlLabel(control, fallback = "字段") {
  return control.closest("label")?.querySelector(".field-label b")?.textContent
    || control.closest("label")?.querySelector("span")?.textContent
    || control.labels?.[0]?.textContent.trim()
    || fallback;
}

function validateDurationControl(control, { required = false } = {}) {
  const value = control.value.trim();
  if (!value) {
    return required ? validationIssue(control, `${controlLabel(control, "运行时长")}为必填项`) : null;
  }
  if (!DURATION_PATTERN.test(value)) {
    return validationIssue(control, "请输入秒数，或使用 s / m / h 后缀，例如 300、15m");
  }
  return null;
}

function validateNumberControl(
  control,
  { integer = false, min = null, max = null, strictMin = false } = {}
) {
  const value = control.value.trim();
  if (!value) return null;
  const number = Number(value);
  const label = controlLabel(control, "数值");
  if (!Number.isFinite(number) || (integer && !Number.isInteger(number))) {
    return validationIssue(control, `${label}必须是${integer ? "整数" : "数字"}`);
  }
  if (min !== null && (strictMin ? number <= min : number < min)) {
    return validationIssue(control, `${label}必须${strictMin ? "大于" : "大于或等于"} ${min}`);
  }
  if (max !== null && number > max) {
    return validationIssue(control, `${label}必须小于或等于 ${max}`);
  }
  return null;
}

function validateFrameworkForm() {
  const errors = [];
  const mode = $("mode").value;
  const gpu = isGpuSelection();
  if (!$("rosSetup").value.trim()) {
    errors.push(validationIssue($("rosSetup"), "ROS Setup 为必填项"));
  }
  const multiCamera = isMultiCameraTransport();
  const missingPlan = multiCamera && !transportCameraConfig();
  if (missingPlan) {
    errors.push(validationIssue($("openTransportCameraConfig"), "请先配置多相机"));
  } else if (!multiCamera && !$("launchFile").value.trim()) {
    errors.push(validationIssue($("launchFile"), "请选择 Launch 文件"));
  }
  if ($("rosVersion").value === "2") {
    const domainError = validateNumberControl($("rosDomainId"), { integer: true, min: 0, max: 232 });
    if (domainError) errors.push(domainError);
  } else if (mode === TRANSPORT_MODE) {
    errors.push(validationIssue($("rosVersion"), "传输延迟测试需要 ROS 2"));
  }
  if (mode !== TRANSPORT_MODE) {
    const runCountError = validateNumberControl($("runCount"), { integer: true, min: 0, strictMin: true });
    if (runCountError) errors.push(runCountError);
  }
  const gpuProblem = gpu && !missingPlan && gpuReceiverProblem();
  if (gpuProblem) {
    errors.push(validationIssue($("transportStandard"), gpuProblem));
  }
  if (gpu && !multiCamera && $("launchConfig").value === "dual_color") {
    errors.push(validationIssue($("launchConfig"), "当前 GPU 示例不支持双彩色预设"));
  }
  if (mode !== "functional") {
    const durationError = validateDurationControl($("duration"), {
      required: mode === "restart" || mode === "stream_stall",
    });
    if (durationError) {
      errors.push(durationError);
    } else if (mode === TRANSPORT_MODE) {
      const seconds = transportDurationSeconds();
      if (gpu && !validGpuDuration(seconds)) {
        errors.push(validationIssue($("duration"), "每阶段须为 1 秒至 1 小时，精确到整秒"));
      } else if (!Number.isFinite(seconds) || seconds <= 0) {
        errors.push(validationIssue($("duration"), "采样时长须大于 0"));
      }
    }
  }
  for (const id of ["stableSeconds", "streamTimeout", "maxGapSeconds", "warmupSec"]) {
    if (!$(id).closest(".is-hidden")) {
      const error = validateDurationControl($(id));
      if (error) errors.push(error);
    }
  }
  for (const [id, options] of [
    ["restartDelay", { min: 0 }],
    ["warningIntervalSec", { min: 0, strictMin: true }],
    ["queueSize", { integer: true, min: 0, strictMin: true }],
    ["transportWarmupFrames", { integer: true, min: gpu ? 0 : 1, max: gpu ? 100000 : Number.MAX_SAFE_INTEGER }],
    ["transportWarmupTimeout", { min: 0, strictMin: true }],
  ]) {
    if (!$(id).closest(".is-hidden")) {
      const error = validateNumberControl($(id), options);
      if (error) errors.push(error);
    }
  }
  for (const input of STREAM_PROFILE_INPUTS) {
    const value = input.value.trim();
    if (input.disabled || !value) continue;
    const format = input.name.endsWith("_format");
    const valid = format ? /^[A-Za-z0-9_]+$/.test(value) : /^[0-9]*[1-9][0-9]*$/.test(value);
    if (!valid) {
      const label = input.getAttribute("aria-label");
      errors.push(validationIssue(input, format ? `${label}须为格式名，例如 MJPG 或 Y16` : `${label}须为正整数`));
    }
  }

  const invalidLaunchArg = !multiCamera && $("launchArgs").value
    .split("\n")
    .map((item) => item.trim())
    .find((item) => item && (!item.includes("=") || !item.split("=", 1)[0].trim()));
  if (invalidLaunchArg) {
    errors.push(validationIssue($("launchArgs"), `Launch 参数必须使用 KEY=VALUE：${invalidLaunchArg}`));
  }
  return errors;
}

function meaningfulCameraRows(wrapper) {
  return [...wrapper.querySelectorAll(".camera-row")].filter((row) =>
    [...row.querySelectorAll("[data-camera-field]")].some((input) => input.value.trim())
  );
}

function validateStandaloneForm() {
  const errors = [];
  if (!state.standaloneTest) {
    return [validationIssue($("standaloneTest"), "请选择一个独立脚本")];
  }
  const domainError = validateNumberControl($("standaloneRosDomainId"), {
    integer: true,
    min: 0,
    max: 232,
  });
  if (domainError) errors.push(domainError);
  for (const field of state.standaloneTest.fields || []) {
    const wrapper = document.querySelector(`.standalone-field[data-field-name="${field.name}"]`);
    if (!wrapper || wrapper.classList.contains("is-hidden")) continue;
    if (field.type === "camera-list") {
      const rows = meaningfulCameraRows(wrapper);
      if (field.required && !rows.length) {
        errors.push(validationIssue(wrapper, `${field.label || field.name}至少需要添加一台相机`));
      }
      if (field.max_items !== undefined && rows.length > Number(field.max_items)) {
        errors.push(validationIssue(wrapper, `${field.label || field.name}最多允许 ${field.max_items} 台相机`));
      }
      if (field.config_file_required) {
        rows.forEach((row, index) => {
          const configInput = row.querySelector('[data-camera-field="config-file-path"]');
          if (configInput && !configInput.value.trim()) {
            errors.push(validationIssue(configInput, `相机 ${index + 1} 必须填写参数配置 YAML`));
          }
        });
      }
      continue;
    }

    const control = standaloneValueControl(wrapper.querySelector("[data-standalone-input]"));
    const label = field.label || field.name;
    const value = field.type === "list"
      ? control.value.split("\n").map((item) => item.trim()).filter(Boolean)
      : field.type === "flag" || field.type === "boolean"
        ? control.checked
        : control.value.trim();
    const empty = value === "" || value === false || (Array.isArray(value) && !value.length);
    if ((field.required || field.name === "ros_setup") && empty) {
      errors.push(validationIssue(control, `${label}为必填项`));
      continue;
    }
    if (empty) continue;
    if (field.type === "duration") {
      const error = validateDurationControl(control);
      if (error) errors.push(error);
    } else if (field.type === "integer" || field.type === "number") {
      const error = validateNumberControl(control, {
        integer: field.type === "integer",
        min: field.min ?? null,
      });
      if (error) errors.push(error);
      const number = Number(control.value);
      if (field.max !== undefined && Number.isFinite(number) && number > Number(field.max)) {
        errors.push(validationIssue(control, `${label}必须小于或等于 ${field.max}`));
      }
    }
  }
  const currentValues = standaloneCurrentValues();
  for (const requirement of state.standaloneTest.required_any || []) {
    const names = Array.isArray(requirement.fields) ? requirement.fields : [];
    const complete = names.some((name) => {
      const value = currentValues[name];
      return value !== "" && value !== null && value !== undefined && value !== false
        && (!Array.isArray(value) || value.length > 0);
    });
    if (!complete) {
      const firstField = document.querySelector(
        `.standalone-field[data-field-name="${names[0] || ""}"]`
      );
      errors.push(validationIssue(firstField, requirement.message || "请至少填写一项限制条件"));
    }
  }
  return errors;
}

function clearValidation(formId, summaryId) {
  const form = $(formId);
  form.querySelectorAll("[aria-invalid='true']").forEach((node) => node.removeAttribute("aria-invalid"));
  form.querySelectorAll(".field-invalid").forEach((node) => node.classList.remove("field-invalid"));
  form.querySelectorAll(".field-error").forEach((node) => node.remove());
  const summary = $(summaryId);
  summary.replaceChildren();
  summary.classList.add("is-hidden");
}

function presentValidationErrors(formId, summaryId, errors, { focus = true } = {}) {
  clearValidation(formId, summaryId);
  if (!errors.length) return true;
  const unique = errors.filter(
    (error, index) => errors.findIndex((item) => item.message === error.message) === index
  );
  const summary = $(summaryId);
  const title = document.createElement("strong");
  title.textContent = `还有 ${unique.length} 项需要检查`;
  const list = document.createElement("ul");
  for (const error of unique) {
    const item = document.createElement("li");
    item.textContent = error.message;
    list.appendChild(item);
    const target = error.target;
    if (!target) continue;
    target.closest("details")?.setAttribute("open", "");
    const control = target.matches?.("input, select, textarea")
      ? target
      : target.querySelector?.("input, select, textarea");
    const host = control?.closest("label, [data-validation-field]") || target;
    host.classList.add("field-invalid");
    if (control) control.setAttribute("aria-invalid", "true");
    const note = document.createElement("small");
    note.className = "field-error";
    note.textContent = error.message;
    host.appendChild(note);
  }
  summary.append(title, list);
  summary.classList.remove("is-hidden");
  if (focus) {
    const target = unique[0]?.target;
    const control = target?.matches?.("input, select, textarea")
      ? target
      : target?.querySelector?.("input, select, textarea");
    (control || target)?.scrollIntoView?.({ behavior: "smooth", block: "center" });
    (control || target)?.focus?.({ preventScroll: true });
  }
  return false;
}

function serverValidationIssues(error, standalone = false) {
  const messages = Array.isArray(error.details) ? error.details : [error.message];
  return messages.filter(Boolean).map((message) => {
    const normalized = String(message).toLowerCase();
    let target = null;
    if (standalone) {
      if (normalized.includes("domain id")) {
        target = $("standaloneRosDomainId");
      }
      const field = (state.standaloneTest?.fields || []).find((item) =>
        normalized.includes(String(item.label || item.name).toLowerCase()) ||
        normalized.includes(String(item.name).toLowerCase())
      );
      const wrapper = field
        ? document.querySelector(`.standalone-field[data-field-name="${field.name}"]`)
        : null;
      target = target || standaloneValueControl(wrapper?.querySelector("[data-standalone-input]"))
        || wrapper?.querySelector("input, select, textarea") || wrapper;
    } else {
      const match = FRAMEWORK_ERROR_FIELDS.find(([hint]) => normalized.includes(hint));
      target = STREAM_PROFILE_INPUTS.find((input) => normalized.includes(input.name))
        || (match ? $(match[1]) : null);
    }
    return validationIssue(target, String(message));
  });
}

function updateFormReadiness() {
  const standaloneErrors = validateStandaloneForm();
  updateStandaloneGroupStatuses(standaloneErrors);
  for (const [workspace, errors, node] of [
    ["framework", validateFrameworkForm(), $("frameworkReadiness")],
    ["standalone", standaloneErrors, $("standaloneReadiness")],
  ]) {
    const ready = errors.length === 0;
    node.classList.toggle("ready", ready);
    node.classList.toggle("needs-attention", !ready);
    node.querySelector("span").textContent = ready
      ? "必填项已完整"
      : `还需完善 ${errors.length} 项`;
    node.title = workspace === "framework" ? "测试框架配置检查" : "独立脚本配置检查";
  }
}

function updateStandaloneGroupStatuses(errors) {
  for (const group of document.querySelectorAll("[data-standalone-group]")) {
    const visibleFields = [...group.querySelectorAll(".standalone-field")]
      .filter((field) => !field.classList.contains("is-hidden"));
    group.classList.toggle("is-hidden", !visibleFields.length);
    if (!visibleFields.length) continue;
    const messages = new Set(
      errors
        .filter((error) => error.target?.closest?.("[data-standalone-group]") === group)
        .map((error) => error.message)
    );
    const status = group.querySelector(".section-status");
    const complete = messages.size === 0;
    status.textContent = complete ? "已完成" : `缺少 ${messages.size} 项`;
    status.classList.toggle("complete", complete);
    status.classList.toggle("incomplete", !complete);
  }
}

function setStatus(status) {
  const node = $("runStatus");
  const value = status || "idle";
  const dot = document.createElement("i");
  dot.setAttribute("aria-hidden", "true");
  const label = document.createElement("span");
  label.textContent = STATUS_LABELS[value] || value;
  node.replaceChildren(dot, label);
  node.className = `status-pill ${value}`;
  const running = ACTIVE_RUN_STATUSES.has(value);
  $("startButton").disabled = running;
  $("stopButton").disabled = !running;
  $("stopButton").classList.toggle("is-hidden", !running);
  $("standaloneStartButton").disabled = running;
  $("standaloneStopButton").disabled = !running;
  $("standaloneStopButton").classList.toggle("is-hidden", !running);
  $("showDevices").disabled = running;
  $("queryTransportCameraDevices").disabled = running || state.deviceQueryPending;
  $("showDevices").title = running ? "测试运行期间暂停设备枚举" : "查看已连接的 ROS 2 相机";

  const monitor = $("monitorEmpty").closest(".monitor");
  monitor.dataset.state = value;
  monitor.dataset.terminal = String(TERMINAL_RUN_STATUSES.has(value));
  updateMonitorVisibility();
  if (!TERMINAL_RUN_STATUSES.has(value)) {
    $("runResultSummary").classList.add("is-hidden");
  }
}

function updateMonitorVisibility() {
  const idle = $("monitorEmpty").closest(".monitor").dataset.state === "idle";
  const preview = state.workspace === "framework" && $("mode").value === TRANSPORT_MODE;
  const showMonitor = !idle || preview;
  $("monitorEmpty").classList.toggle("is-hidden", showMonitor);
  $("monitorContent").classList.toggle("is-hidden", !showMonitor);
  if (idle) renderMonitor({ status: "idle" });
}

function updateMonitorEmptyCopy() {
  const standalone = state.workspace === "standalone";
  $("monitorEmptyTitle").textContent = standalone ? "等待独立脚本" : "等待测试任务";
  $("monitorEmptyDescription").textContent = standalone
    ? "选择一个独立工具并检查必要参数，启动指令、运行进度与日志会显示在这里。"
    : "在左侧完成环境与测试策略配置，运行指标、数据流与实时日志会显示在这里。";
}

function switchWorkspace(workspace, updateUrl = true) {
  state.workspace = workspace === "standalone" ? "standalone" : "framework";
  $("frameworkWorkspaceButton").classList.toggle("active", state.workspace === "framework");
  $("standaloneWorkspaceButton").classList.toggle("active", state.workspace === "standalone");
  $("frameworkWorkspaceButton").setAttribute(
    "aria-pressed",
    String(state.workspace === "framework")
  );
  $("standaloneWorkspaceButton").setAttribute(
    "aria-pressed",
    String(state.workspace === "standalone")
  );
  for (const panel of document.querySelectorAll("[data-workspace-panel]")) {
    panel.classList.toggle("is-hidden", panel.dataset.workspacePanel !== state.workspace);
  }
  $("launchCount").textContent =
    state.workspace === "standalone"
      ? `${state.standaloneTests.length} 个脚本`
      : $("launchFile").options.length
        ? `${$("launchFile").options.length} 个 · ROS ${$("rosVersion").value}`
        : "—";
  $("resourceCountLabel").textContent =
    state.workspace === "standalone" ? "可用脚本" : "可用 Launch";
  $("currentModeLabel").textContent =
    state.workspace === "standalone" ? "任务类型" : "测试模式";
  updateMonitorEmptyCopy();
  updateMonitorVisibility();
  if (updateUrl) {
    const url = new URL(window.location.href);
    if (state.workspace === "standalone") {
      url.searchParams.set("workspace", "standalone");
    } else {
      url.searchParams.delete("workspace");
    }
    window.history.replaceState({}, "", url);
  }
}

function renderCommands(commands = []) {
  const box = $("commandBox");
  const signature = JSON.stringify(commands);
  if (box.dataset.commands === signature) return;
  box.dataset.commands = signature;
  box.replaceChildren();
  box.open = false;
  if (!commands.length) return;

  const summary = document.createElement("summary");
  const label = document.createElement("span");
  label.className = "command-label";
  label.textContent = "启动命令";
  const preview = document.createElement("code");
  preview.className = "command-preview";
  preview.textContent = commands[0];
  const toggle = document.createElement("span");
  toggle.className = "command-toggle";
  summary.append(label, preview, toggle);

  const lines = document.createElement("div");
  lines.className = "command-lines";
  for (const command of commands) {
    const line = document.createElement("div");
    line.className = "command-line";
    line.textContent = command;
    lines.appendChild(line);
  }
  box.append(summary, lines);
}

function appendLogs(lines = []) {
  if (!lines.length) return;
  const log = $("logOutput");
  const atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
  log.textContent += `${lines.join("\n")}\n`;
  const visibleLines = log.textContent.split("\n");
  if (visibleLines.length > MAX_VISIBLE_LOG_LINES + 1) {
    log.textContent = `${visibleLines.slice(-(MAX_VISIBLE_LOG_LINES + 1)).join("\n")}`;
  }
  const shouldFollow = $("followLogs")?.checked ?? true;
  if (shouldFollow && atBottom) {
    log.scrollTop = log.scrollHeight;
  }
}

async function copyLogs() {
  const button = $("copyLogs");
  const logs = $("logOutput").textContent;
  if (!logs) return;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(logs);
    } else {
      const fallback = document.createElement("textarea");
      fallback.value = logs;
      fallback.style.position = "fixed";
      fallback.style.opacity = "0";
      document.body.appendChild(fallback);
      fallback.select();
      document.execCommand("copy");
      fallback.remove();
    }
    button.textContent = "已复制";
  } catch (error) {
    appendLogs([`[UI] copy failed: ${error.message}`]);
    button.textContent = "复制失败";
  }
  window.setTimeout(() => {
    button.textContent = "复制";
  }, 1400);
}

function formatDuration(seconds) {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  const hours = String(Math.floor(total / 3600)).padStart(2, "0");
  const minutes = String(Math.floor((total % 3600) / 60)).padStart(2, "0");
  const secs = String(total % 60).padStart(2, "0");
  return `${hours}:${minutes}:${secs}`;
}

function formatNumber(value, digits = 1) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "--";
  return number.toFixed(digits);
}

function displayResultValue(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function resultWarningMessage(warning) {
  if (!warning || typeof warning !== "object") return warning || "";
  return warning.outcome_message || warning.message || "";
}

function resultFailureDetails(result = {}) {
  const root = result.details && typeof result.details === "object" ? result.details : result;
  const found = [];
  const visited = new Set();
  function visit(value) {
    if (!value || typeof value !== "object" || visited.has(value)) return;
    visited.add(value);
    if (Array.isArray(value.failure_details)) {
      for (const detail of value.failure_details) {
        if (detail && typeof detail === "object") found.push(detail);
      }
    }
    for (const key of ["cycles", "tests", "runs", "attempts", "operations", "profile_switch"]) {
      const child = value[key];
      if (Array.isArray(child)) {
        for (const item of child) visit(item);
      } else {
        visit(child);
      }
    }
  }
  visit(root);
  const unique = [];
  const keys = new Set();
  for (const detail of found) {
    const camera = detail.camera || detail.target || "unknown";
    const topic = detail.topic || detail.operation || "";
    const reason = detail.reason || detail.message || "check failed";
    const key = `${camera}\u0000${topic}\u0000${reason}`;
    if (keys.has(key)) continue;
    keys.add(key);
    unique.push({ camera, topic, reason });
  }
  return unique;
}

function formatResultFailureDetails(details) {
  return details.map((detail) => {
    const target = detail.topic ? ` · ${detail.topic}` : "";
    return `${detail.camera}${target}: ${detail.reason}`;
  });
}

function resultFailureMessage(result = {}) {
  const errorValue = result.error?.message || result.error;
  const details = result.details && typeof result.details === "object" ? result.details : {};
  const failureDetails = resultFailureDetails(result);
  if (failureDetails.length) {
    const headline = errorValue ? [displayResultValue(errorValue)] : [];
    return [...headline, ...formatResultFailureDetails(failureDetails)].join("\n");
  }
  if (errorValue) return displayResultValue(errorValue);
  const cycles = Array.isArray(details.cycles) ? details.cycles : [];
  const failedCycle = cycles.find(
    (cycle) => cycle && typeof cycle === "object" && cycle.status === "failed"
  );
  if (failedCycle) {
    const cycleLabel = failedCycle.cycle === undefined ? "轮次" : `第 ${failedCycle.cycle} 轮`;
    const message = failedCycle.error || "测试轮次失败";
    return `${cycleLabel}失败：${displayResultValue(message)}`;
  }
  const errors = Array.isArray(details.errors) ? details.errors : [];
  return errors.length ? displayResultValue(errors[0]) : "";
}

function resultSummaryLabel(key) {
  return RESULT_SUMMARY_LABELS[key] || String(key).replaceAll("_", " ");
}

function firstSummaryValue(summary, keys) {
  for (const key of keys) {
    const value = summary[key];
    if (value !== null && value !== undefined && value !== "") return value;
  }
  return null;
}

function standaloneResultHighlights(result = {}, snapshot = {}, warnings = []) {
  const summary = result.summary && typeof result.summary === "object"
    ? result.summary
    : {};
  const progress = snapshot.standalone?.progress || {};
  if (!progress.supported) {
    return Object.entries(summary).map(([key, value]) => [resultSummaryLabel(key), value]);
  }

  const summarySuccesses = firstSummaryValue(summary, STANDALONE_SUMMARY_ALIASES.successes);
  const summaryFailures = firstSummaryValue(summary, STANDALONE_SUMMARY_ALIASES.failures);
  const successes = progress.successes ?? summarySuccesses ?? 0;
  const failures = progress.failures ?? summaryFailures ?? 0;
  const completed = (Number(successes) || 0) + (Number(failures) || 0);
  const highlights = [
    ["成功次数", successes],
    ["失败次数", failures],
    ["完成次数", completed],
  ];

  const summaryWarnings = firstSummaryValue(summary, STANDALONE_SUMMARY_ALIASES.warnings);
  const warningCount = summaryWarnings ?? warnings.length;
  if ((Number(warningCount) || 0) > 0) {
    highlights.push(["警告次数", warningCount]);
  }
  for (const [key, value] of Object.entries(summary)) {
    if (STANDALONE_NORMALIZED_SUMMARY_KEYS.has(key)) continue;
    highlights.push([resultSummaryLabel(key), value]);
  }
  return highlights;
}

function resultStatusPresentation(status) {
  return {
    passed: { mark: "✓", kicker: "RUN COMPLETE", title: "测试已通过", message: "所有已报告的检查均已完成。" },
    warning: { mark: "!", kicker: "COMPLETED WITH WARNINGS", title: "测试完成，有警告", message: "任务已完成，请检查警告信息和报告。" },
    failed: { mark: "×", kicker: "RUN FAILED", title: "测试未通过", message: "任务执行失败，请检查摘要和实时日志。" },
    interrupted: { mark: "■", kicker: "RUN INTERRUPTED", title: "测试已中断", message: "任务已停止，已生成的数据仍可在报告中查看。" },
  }[status] || { mark: "·", kicker: "RUN COMPLETE", title: "测试已完成", message: "查看本次任务的运行结果。" };
}

function showExitCodeHelp() {
  const dialog = $("exitCodeDialog");
  if (typeof dialog.showModal === "function") {
    dialog.showModal();
  } else {
    dialog.setAttribute("open", "");
  }
}

function resultPayloadFrom(snapshot, detail = {}) {
  const results = Object.values(detail.results || {}).filter(
    (item) => item && typeof item === "object"
  );
  if (snapshot.runner_type === "standalone") {
    return results[0] || snapshot.standalone?.result || {};
  }
  return results.find((item) => item.status === "failed") || results[0] || {};
}

function renderResultSummary(snapshot, detail = {}) {
  const panel = $("runResultSummary");
  if (!TERMINAL_RUN_STATUSES.has(snapshot.status) || !snapshot.run_id) {
    panel.classList.add("is-hidden");
    return;
  }

  const presentation = resultStatusPresentation(snapshot.status);
  const result = resultPayloadFrom(snapshot, detail);
  const results = Object.values(detail.results || {}).filter(
    (item) => item && typeof item === "object"
  );
  const elapsed = snapshot.standalone?.elapsed_seconds ?? snapshot.performance?.elapsed_seconds;
  const warnings = Array.isArray(result.warnings) ? result.warnings : [];
  const errorValue = snapshot.status === "failed"
    ? resultFailureMessage(result)
    : result.error?.message || result.error;
  const warningValue = warnings.length ? resultWarningMessage(warnings[0]) : "";
  const performance = snapshot.performance || {};
  const compact = snapshot.runner_type !== "standalone"
    && (snapshot.mode === TRANSPORT_MODE || Boolean(performance.transport));

  panel.dataset.status = snapshot.status;
  panel.classList.toggle("run-result-compact", compact);
  $("runResultMark").textContent = presentation.mark;
  panel.querySelector(".panel-kicker").textContent = presentation.kicker;
  $("runResultTitle").textContent = presentation.title;
  $("runResultMessage").textContent = errorValue
    ? displayResultValue(errorValue)
    : warningValue
      ? displayResultValue(warningValue)
      : compact ? "" : presentation.message;

  const timing = $("runResultTiming");
  timing.classList.toggle("is-hidden", !compact);
  if (compact) {
    const gpu = performance.gpu_transport || {};
    const sampling = gpu.final && gpu.duration_seconds > 0
      ? `每阶段采样 ${formatSamplingDuration(gpu.duration_seconds)}`
      : performance.transport_final && performance.transport_sampling_seconds > 0
        ? `采样 ${formatSamplingDuration(performance.transport_sampling_seconds)}` : "";
    const wallElapsed = (Date.parse(snapshot.ended_at) - Date.parse(snapshot.started_at)) / 1000;
    const total = Number.isFinite(wallElapsed) ? wallElapsed : elapsed;
    timing.textContent = [sampling, `总耗时 ${formatSamplingDuration(total)}`].filter(Boolean).join(" · ");
    panel.classList.remove("is-hidden");
    return;
  }

  const facts = [
    ["运行时长", formatDuration(elapsed)],
    ["退出码", snapshot.exit_code ?? "—"],
    ["结果文件", results.length || (Object.keys(result).length ? 1 : "—")],
    ["结束时间", snapshot.ended_at ? snapshot.ended_at.replace("T", " ") : "—"],
  ];
  const factContainer = $("runResultFacts");
  factContainer.replaceChildren();
  for (const [labelText, value] of facts) {
    const fact = document.createElement("div");
    const label = document.createElement("span");
    const strong = document.createElement("strong");
    label.textContent = labelText;
    if (labelText === "退出码") {
      const help = document.createElement("button");
      help.type = "button";
      help.className = "exit-code-help";
      help.textContent = "?";
      help.title = "查看所有退出码的含义";
      help.setAttribute("aria-label", "查看所有退出码的含义");
      help.addEventListener("click", showExitCodeHelp);
      label.appendChild(help);
    }
    strong.textContent = displayResultValue(value);
    fact.append(label, strong);
    factContainer.appendChild(fact);
  }

  const highlights = snapshot.runner_type === "standalone"
    ? standaloneResultHighlights(result, snapshot, warnings)
    : Object.entries(result.summary || {}).map(
        ([key, value]) => [resultSummaryLabel(key), value]
      );
  if (!highlights.length && snapshot.runner_type !== "standalone") {
    const statuses = results.map((item) => item.status).filter(Boolean);
    if (statuses.length) {
      highlights.push(
        ["通过结果", statuses.filter((status) => status === "passed").length],
        ["失败结果", statuses.filter((status) => status === "failed").length]
      );
    }
    const topics = snapshot.performance?.fps_topics || [];
    if (topics.length) highlights.push(["数据流", `${topics.length} 个 Topic`]);
  }
  if (
    warnings.length
    && !highlights.some(([labelText]) => ["警告", "警告次数", "警告数量"].includes(labelText))
  ) {
    highlights.push(["警告", `${warnings.length} 条`]);
  }

  const highlightContainer = $("runResultHighlights");
  highlightContainer.replaceChildren();
  for (const [labelText, value] of highlights.slice(0, 6)) {
    const item = document.createElement("div");
    const label = document.createElement("span");
    const strong = document.createElement("strong");
    label.textContent = labelText;
    strong.textContent = displayResultValue(value);
    strong.title = displayResultValue(value);
    item.append(label, strong);
    highlightContainer.appendChild(item);
  }
  highlightContainer.classList.toggle("is-hidden", !highlightContainer.children.length);
  panel.classList.remove("is-hidden");
}

async function updateResultSummary(snapshot) {
  state.currentSnapshot = snapshot;
  if (!TERMINAL_RUN_STATUSES.has(snapshot.status) || !snapshot.run_id) {
    $("runResultSummary").classList.add("is-hidden");
    state.resultSummaryRunId = null;
    return;
  }
  renderResultSummary(snapshot);
  if (state.resultSummaryRunId === snapshot.run_id) return;
  try {
    const detail = await api(`/api/runs/${encodeURIComponent(snapshot.run_id)}`);
    if (state.currentSnapshot?.run_id === snapshot.run_id) {
      renderResultSummary(snapshot, detail);
    }
    if (
      TERMINAL_RUN_STATUSES.has(detail.ui_status?.status) ||
      Object.keys(detail.results || {}).length
    ) {
      state.resultSummaryRunId = snapshot.run_id;
    }
  } catch (error) {
    appendLogs([`[UI] result summary load failed: ${error.message}`]);
  }
}

function formatSamplingDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  const rest = seconds % 60;
  return [
    hours ? `${hours} 小时` : "",
    minutes ? `${minutes} 分钟` : "",
    rest || (!hours && !minutes) ? `${Number(rest.toFixed(3))} 秒` : "",
  ].filter(Boolean).join(" ");
}

function samplingProgress(elapsed, duration) {
  const progress = `采样 ${formatSamplingDuration(Number(formatNumber(elapsed, 1)))}`;
  return duration > 0 ? `${progress} / ${formatSamplingDuration(duration)}` : progress;
}

function renderTransportProgress(status, message = "") {
  const progress = $("transportRunProgress");
  const visible = ACTIVE_RUN_STATUSES.has(status) && Boolean(message);
  progress.classList.toggle("is-hidden", !visible);
  if (visible && progress.textContent !== message) progress.textContent = message;
}

function gpuPhaseLabel(phase) {
  return { cpu: "CPU (DDS)", cuda: "CUDA Buffer" }[phase] || phase;
}

function renderGpuPerformance(gpu, status) {
  const backend = gpu.backend || (status === "idle" ? state.transportGpuCapability?.gpu_backend : "");
  const basis = gpu.latency_basis || (backend?.startsWith("NITROS_") ? "frame_to_callback" : "");
  const phase = gpu.elapsed_seconds > 0
    ? samplingProgress(gpu.elapsed_seconds, gpu.duration_seconds) : "等待数据与预热";
  const progress = status === "running"
    ? [gpuPhaseLabel(gpu.phase), gpu.final ? "整理结果" : phase].filter(Boolean).join(" · ")
    : STATUS_LABELS[status];
  renderTransportProgress(status, progress);
  $("streamMetricsTitle").textContent = "GPU 传输延迟 · 帧时间戳到订阅回调";
  $("transportProgress").classList.remove("is-hidden");
  $("transportProgress").textContent = backend === "NONE" ? "" : backend || "";

  const resources = Object.entries(gpu.system || {});
  const resourceBody = $("gpuSystemTableBody");
  resourceBody.replaceChildren();
  $("gpuSystemMetrics").classList.toggle("is-hidden", !resources.length);
  for (const [mode, load] of resources) {
    const row = resourceBody.insertRow();
    row.insertCell().textContent = gpuPhaseLabel(mode);
    for (const percent of [load.cpu_percent, load.gpu_percent]) {
      row.insertCell().textContent = percent == null ? "—" : formatNumber(percent, 3);
    }
  }

  const body = $("gpuStreamTableBody");
  body.replaceChildren();
  if (!gpu.rows?.length) {
    const cell = body.insertRow().insertCell();
    cell.colSpan = gpu.configured ? 9 : 8;
    cell.className = "table-message";
    cell.textContent = TERMINAL_RUN_STATUSES.has(status) ? "未采集到 GPU 测试数据" : "等待 GPU 测试阶段的数据";
    return;
  }

  const groups = new Map();
  for (const sample of gpu.rows) {
    const key = JSON.stringify([sample.camera_name, sample.stream]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(sample);
  }
  for (const samples of groups.values()) {
    const first = samples[0];
    const sharedResolution = samples.every((sample) => sample.resolution === first.resolution);
    const sharedFormat = samples.every((sample) => sample.stream_format === first.stream_format);
    samples.forEach((sample, index) => {
      const row = body.insertRow();
      row.classList.toggle("gpu-stream-start", index === 0);
      const metadata = [
        ...(gpu.configured ? [[sample.camera_name, true]] : []),
        [sample.stream, true], [sample.resolution, sharedResolution], [sample.stream_format, sharedFormat],
      ];
      for (const [value, shared] of metadata) {
        if (shared && index !== 0) continue;
        const cell = row.insertCell();
        cell.textContent = value ?? "—";
        cell.title = cell.textContent;
        if (shared) cell.rowSpan = samples.length;
      }
      const endToEnd = (sample.latency_basis || basis) === "frame_to_callback";
      const avg = endToEnd ? sample.latency_ms : null;
      const p95 = endToEnd ? sample.latency_p95_ms : null;
      const values = [
        gpuPhaseLabel(sample.phase), sample.backend,
        sample.fps == null ? null : formatNumber(sample.fps, 3),
        avg == null ? "n/a" : formatNumber(avg, 3),
        p95 == null ? (gpu.final ? "n/a" : null) : formatNumber(p95, 3),
      ];
      values.forEach((value, column) => {
        const cell = row.insertCell();
        cell.textContent = value ?? "—";
        cell.classList.toggle("gpu-transport-number", column >= 2);
      });
    });
  }
}

function updateMonitorLogs(payload, transport) {
  const logs = $("monitorLogs");
  const run = JSON.stringify([payload.run_id || "", transport]);
  const failed = payload.status === "failed";
  if (logs.dataset.run !== run || failed && logs.dataset.status !== "failed") {
    logs.open = !transport || failed;
    logs.dataset.run = run;
  }
  logs.dataset.status = payload.status || "";
}

function renderPerformance(performance, transport, status) {
  const gpu = performance.transport_receiver === "gpu" || (status === "idle" && isGpuSelection());
  const configured = status === "idle" ? isMultiCameraTransport()
    : Boolean(performance.transport_configured || performance.gpu_transport?.configured);
  $("frameworkMonitor").dataset.gpu = String(gpu);
  $("fpsColumns").classList.toggle("is-hidden", transport || gpu);
  $("transportColumns").classList.toggle("is-hidden", !transport || gpu);
  $("fpsTableWrap").classList.toggle("is-hidden", gpu);
  $("gpuStreamTableWrap").classList.toggle("is-hidden", !gpu);
  for (const column of document.querySelectorAll(".transport-camera-column")) {
    column.classList.toggle("is-hidden", !configured);
  }
  if (gpu) {
    renderGpuPerformance({ configured, ...performance.gpu_transport }, status);
    return;
  }
  $("gpuSystemMetrics").classList.add("is-hidden");
  const reportedScopes = performance.system_scopes || [];
  const hasSystemData =
    reportedScopes.length > 0 ||
    Number(performance.cpu_percent) > 0 ||
    Number(performance.memory_rss_mb) > 0 ||
    Number(performance.pid_count) > 0;
  $("perfElapsed").textContent = formatDuration(performance.elapsed_seconds);
  $("perfCpu").textContent = hasSystemData
    ? `${formatNumber(performance.cpu_percent, 1)}%`
    : "--";
  $("perfRam").textContent = hasSystemData
    ? `${formatNumber(performance.memory_rss_mb, 1)} MB`
    : "--";
  $("perfPidCount").textContent = hasSystemData
    ? String(performance.pid_count || 0)
    : "--";

  const systemBody = $("systemTableBody");
  systemBody.innerHTML = "";
  const detailScopes = reportedScopes.filter(
    (scope) => !(scope.scope === "total" && scope.camera_name === "all")
  );
  const scopes = detailScopes.length
    ? detailScopes
    : hasSystemData
      ? [
          {
            label: "总计",
            cpu_percent: performance.cpu_percent,
            memory_rss_mb: performance.memory_rss_mb,
            pid_count: performance.pid_count,
          },
        ]
      : [];
  if (!scopes.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 4;
    cell.textContent = "等待资源采样。";
    row.appendChild(cell);
    systemBody.appendChild(row);
  } else {
    for (const scope of scopes) {
      const row = document.createElement("tr");
      const values = [
        scope.label || scope.camera_name || scope.scope || "",
        `${formatNumber(scope.cpu_percent, 2)}%`,
        `${formatNumber(scope.memory_rss_mb, 1)} MB`,
        String(scope.pid_count || 0),
      ];
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.appendChild(cell);
      }
      systemBody.appendChild(row);
    }
  }

  $("streamMetricsTitle").textContent = transport ? "传输延迟" : "数据流性能";
  const progress = $("transportProgress");
  progress.classList.toggle("is-hidden", !transport);
  if (transport) {
    const communication = TRANSPORT_COMMUNICATION[performance.transport_mode || $("transportMode").value];
    const reliability = TRANSPORT_RELIABILITY[status === "idle"
      ? $("transportReliability").value : performance.transport_reliability];
    const sampling = performance.transport_sampling_seconds;
    const duration = performance.transport_duration_seconds;
    let phase = STATUS_LABELS[status];
    if (performance.transport_final) {
      phase = "整理结果";
    } else if (status === "running") {
      phase = sampling == null ? "等待数据与预热" : samplingProgress(sampling, duration);
    }
    progress.textContent = [communication, reliability].filter(Boolean).join(" · ");
    renderTransportProgress(status, phase);
  }
  const body = $("fpsTableBody");
  body.innerHTML = "";
  const topics = transport && performance.transport_sampling_seconds == null
    ? [] : performance.fps_topics || [];
  if (!topics.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = transport && configured ? 9 : 8;
    cell.className = "table-message";
    cell.textContent = transport
      ? (TERMINAL_RUN_STATUSES.has(status) ? "未采集到传输数据" : "完成预热后按话题显示采样数据")
      : (performance.available ? "暂无 FPS 采样。" : "等待性能压测数据。");
    row.appendChild(cell);
    body.appendChild(row);
    return;
  }

  for (const topic of topics) {
    const row = document.createElement("tr");
    const name = topic.topic || topic.label || "";
    const currentFps = topic.samples === 0 && transport ? "—" : formatNumber(topic.current_fps, 2);
    const avgFps = topic.samples === 0 && transport ? "—" : formatNumber(topic.avg_fps, 2);
    const values = transport ? [
      ...(configured ? [topic.camera_name || "—"] : []),
      name,
      topic.resolution || "—",
      topic.stream_format || "—",
      String(topic.samples),
      currentFps,
      avgFps,
      topic.latency_avg_ms == null ? "—" : formatNumber(topic.latency_avg_ms, 3),
      topic.latency_p95_ms == null ? "—" : formatNumber(topic.latency_p95_ms, 3),
    ] : [
      name,
      topic.resolution || "-",
      topic.stream_format || "-",
      currentFps,
      avgFps,
      formatNumber(topic.ideal_fps, 2),
      String(topic.dropped_frames || 0),
      `${formatNumber((topic.drop_rate || 0) * 100, 3)}%`,
    ];
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.appendChild(cell);
    }
    row.firstElementChild.title = [name, topic.resolution, topic.stream_format].filter(Boolean).join(" · ");
    body.appendChild(row);
  }
}

function renderRestart(restart = {}, mode = "") {
  const visible = mode === "restart" || restart.available;
  $("restartMetrics").classList.toggle("is-hidden", !visible);
  $("restartMessage").classList.toggle("is-hidden", !visible || !restart.message);
  if (!visible) return;

  $("restartSuccessCount").textContent = restart.available
    ? String(restart.successful_restarts || 0)
    : "--";
  $("restartAttemptCount").textContent = restart.available
    ? String(restart.launch_attempts || 0)
    : "--";
  $("restartAttemptStatus").textContent = restart.available
    ? restart.current_attempt_status || "-"
    : "--";
  $("restartOverallStatus").textContent = restart.available
    ? restart.status || "-"
    : "--";
  $("restartMessage").textContent = restart.message || "";
}

function formatStandaloneRound(progress = {}) {
  if (!progress.supported) return "—";
  const current = Math.max(0, Number(progress.current) || 0);
  const total = Number(progress.total);
  return Number.isFinite(total) && total > 0 ? `${current} / ${total}` : String(current);
}

function formatStandaloneCount(progress = {}, key) {
  if (progress[key] === null || progress[key] === undefined) return "—";
  return String(Math.max(0, Number(progress[key]) || 0));
}

function renderMonitor(payload = {}) {
  const standalone = payload.runner_type === "standalone";
  const performance = payload.performance || {};
  const transport = !standalone && (
    Boolean(performance.transport) || payload.mode === TRANSPORT_MODE ||
    (payload.status === "idle" && state.workspace === "framework" && $("mode").value === TRANSPORT_MODE)
  );
  updateMonitorLogs(payload, transport);
  if (!transport) renderTransportProgress(payload.status);
  $("frameworkMonitor").dataset.transport = String(transport);
  $("standaloneMonitor").classList.toggle("is-hidden", !standalone);
  $("frameworkMonitor").classList.toggle("is-hidden", standalone);
  $("runMeta").classList.toggle("is-hidden", standalone);
  const statusLabel = STATUS_LABELS[payload.status] || payload.status || "";
  const subtitle = $("monitorDescription");
  if (transport) {
    subtitle.textContent = ACTIVE_RUN_STATUSES.has(payload.status) ? "P95 在采样结束后显示" : "";
  } else {
    const description = standalone ? "独立脚本进度与实时日志" : "进程资源、数据流与实时日志";
    subtitle.textContent = [description, statusLabel].filter(Boolean).join(" · ");
  }

  if (standalone) {
    $("standaloneElapsed").textContent = formatDuration(
      payload.standalone?.elapsed_seconds
    );
    $("standaloneRound").textContent = formatStandaloneRound(
      payload.standalone?.progress
    );
    $("standaloneSuccesses").textContent = formatStandaloneCount(
      payload.standalone?.progress,
      "successes"
    );
    $("standaloneFailures").textContent = formatStandaloneCount(
      payload.standalone?.progress,
      "failures"
    );
    return;
  }
  renderPerformance(performance, transport, payload.status);
  renderRestart(payload.restart || {}, payload.mode || $("mode").value);
}

function updateLaunchConfigOptions(preferred = "", { refreshGpu = false } = {}) {
  const select = $("launchConfig");
  const options = SPECIAL_LAUNCH_CONFIGS[$("launchFile").value] || [];
  select.replaceChildren();
  const generic = document.createElement("option");
  generic.value = "generic";
  generic.textContent = "通用";
  select.appendChild(generic);
  for (const item of options) {
    const option = document.createElement("option");
    option.value = item.value;
    option.textContent = item.label;
    select.appendChild(option);
  }
  if ([...select.options].some((option) => option.value === preferred)) {
    select.value = preferred;
  }
  $("launchConfigField").classList.toggle("is-hidden", options.length === 0);
  updateSpecialConfigControls();
  refreshTransportLaunchArguments({ force: refreshGpu });
}

const TRANSPORT_CAMERA_STREAMS = {
  color: ["彩色", "enable_color"],
  depth: ["深度", "enable_depth"],
  ir: ["红外", "enable_ir"],
  left_ir: ["左红外", "enable_left_ir"],
  right_ir: ["右红外", "enable_right_ir"],
  left_color: ["左彩色", "enable_left_color"],
  right_color: ["右彩色", "enable_right_color"],
  points: ["深度点云", "enable_point_cloud"],
  colored_points: ["彩色点云", "enable_colored_point_cloud"],
};

function cameraPlanField(row, name) {
  return row.querySelector(`[data-camera-field="${name}"]`);
}

function cameraPlanArguments(text) {
  const pairs = new Map();
  for (const line of text.split("\n").map((value) => value.trim()).filter(Boolean)) {
    const match = /^([A-Za-z_]\w*)\s*=(.*)$/.exec(line);
    if (!match || pairs.has(match[1])) {
      throw new Error(`Launch 参数须使用不重复的 KEY=VALUE：${line}`);
    }
    pairs.set(match[1], match[2].trim());
  }
  return Object.fromEntries(pairs);
}

function formatCameraPlanArguments(values) {
  return Object.entries(values).map(([name, value]) => `${name}=${value}`).join("\n");
}

function addTransportCameraRow(camera = {}) {
  const list = $("transportCameraRows");
  const row = $("transportCameraRowTemplate").content.firstElementChild.cloneNode(true);
  const names = new Set([...list.children].map((item) => cameraPlanField(item, "name").value));
  let index = 1;
  while (names.has(`camera_${String(index).padStart(2, "0")}`)) index += 1;
  const name = cameraPlanField(row, "name");
  name.value = camera.name || `camera_${String(index).padStart(2, "0")}`;
  name.pattern = "[A-Za-z_][A-Za-z_0-9]*";
  const title = row.querySelector("[data-camera-title]");
  title.textContent = name.value;
  name.addEventListener("input", () => { title.textContent = name.value || "相机"; });
  const remove = row.querySelector("[data-remove-camera]");
  remove.addEventListener("click", () => row.remove());
  cameraPlanField(row, "launch").value = camera.launch === $("transportCameraSharedLaunch").value
    ? "" : camera.launch || "";
  const args = { ...camera.arguments };
  for (const field of ["serial_number", "usb_port", "time_domain"]) {
    cameraPlanField(row, field).value = args[field] ?? camera[field] ?? "";
    delete args[field];
  }
  const streams = camera.streams || ["color", "depth"];
  row.streamTopics = Array.isArray(streams) ? Object.fromEntries(streams.map((stream) => [stream, null])) : streams;
  const choices = row.querySelector("[data-camera-streams]");
  const profiles = row.querySelector("[data-camera-profiles]");
  for (const [id, [label, enableKey]] of Object.entries(TRANSPORT_CAMERA_STREAMS)) {
    const option = document.createElement("label");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.dataset.stream = id;
    check.checked = Object.hasOwn(row.streamTopics, id);
    if (check.checked) delete args[enableKey];
    option.append(check, document.createTextNode(label));
    choices.append(option);
    if (id === "points" || id === "colored_points") continue;
    const profile = document.createElement("div");
    profile.className = "camera-plan-profile";
    profile.classList.toggle("is-hidden", !check.checked);
    const heading = document.createElement("strong");
    heading.textContent = label;
    profile.append(heading);
    for (const [field, title] of [["width", "宽"], ["height", "高"], ["fps", "FPS"], ["format", "格式"]]) {
      const key = `${id}_${field}`;
      const control = document.createElement("label");
      const caption = document.createElement("span");
      caption.textContent = title;
      const input = document.createElement("input");
      input.dataset.profile = key;
      input.placeholder = "默认";
      if (field !== "format") input.inputMode = "numeric";
      input.value = args[key] ?? "";
      delete args[key];
      control.append(caption, input);
      profile.append(control);
    }
    check.addEventListener("change", () => profile.classList.toggle("is-hidden", !check.checked));
    profiles.append(profile);
  }
  cameraPlanField(row, "arguments").value = formatCameraPlanArguments(args);
  list.append(row);
}

function updateTransportCameraLaunchMode() {
  const aggregate = $("transportCameraLaunchMode").value === "aggregate";
  $("transportCameraSharedLaunchLabel").textContent = aggregate ? "多相机 Launch" : "公共 Launch";
  $("transportAggregateArguments").classList.toggle("is-hidden", !aggregate);
  $("queryTransportCameraDevices").classList.toggle("is-hidden", aggregate);
  $("cameraPlanDevicesStatus").classList.toggle("is-hidden", aggregate);
  for (const control of $("transportCameraRows").querySelectorAll("[data-individual-camera]")) {
    control.classList.toggle("is-hidden", aggregate);
  }
}

function readTransportCameraPlan() {
  const aggregate = $("transportCameraLaunchMode").value === "aggregate";
  const sharedLaunch = $("transportCameraSharedLaunch").value.trim();
  const cameras = [...$("transportCameraRows").children];
  if (cameras.length < 2) throw new Error("请至少配置两台相机");
  if (aggregate && !sharedLaunch) throw new Error("请选择多相机 Launch");
  return {
    ...(aggregate ? { launch: sharedLaunch, arguments: cameraPlanArguments($("transportAggregateLaunchArgs").value) } : {}),
    cameras: cameras.map((row) => {
      const name = cameraPlanField(row, "name").value.trim();
      const timeDomain = cameraPlanField(row, "time_domain").value;
      const selected = [...row.querySelectorAll("[data-stream]:checked")].map((input) => input.dataset.stream);
      if (!selected.length) throw new Error(`${name} 至少选择一路必测流`);
      const remapped = selected.some((stream) => row.streamTopics[stream]);
      const streams = remapped ? Object.fromEntries(selected.map((stream) => [stream, row.streamTopics[stream] || null])) : selected;
      const camera = {
        name, streams,
        ...(timeDomain ? { time_domain: timeDomain } : {}),
      };
      if (!aggregate) {
        const launch = cameraPlanField(row, "launch").value.trim() || sharedLaunch;
        if (!launch) throw new Error(`请选择 ${name} 的 Launch`);
        const args = cameraPlanArguments(cameraPlanField(row, "arguments").value);
        for (const field of ["serial_number", "usb_port"]) {
          const value = cameraPlanField(row, field).value.trim();
          if (value) args[field] = value;
        }
        if (!args.serial_number && !args.usb_port) throw new Error(`请填写 ${name} 的序列号或 USB 端口`);
        for (const input of row.querySelectorAll("[data-profile]")) {
          const value = input.value.trim();
          if (!value) continue;
          const profile = input.dataset.profile;
          if (profile.endsWith("_format") ? !/^[A-Za-z0-9_]+$/.test(value) : !/^\d+$/.test(value)) {
            throw new Error(`${name} 的 ${profile} 无效`);
          }
          args[profile] = value;
        }
        for (const stream of selected) args[TRANSPORT_CAMERA_STREAMS[stream][1]] = true;
        if (selected.includes("points") || selected.includes("colored_points")) args.enable_depth = true;
        if (selected.includes("colored_points")) args.enable_color = true;
        camera.launch = launch;
        camera.arguments = args;
      }
      return camera;
    }),
  };
}

function showTransportCameraPlanError(message = "") {
  const error = $("transportCameraPlanError");
  error.textContent = message;
  error.classList.toggle("is-hidden", !message);
}

function setTransportCameraPlanBusy(status = "") {
  const form = $("transportCameraPlanForm");
  form.dataset.busy = status;
  form.setAttribute("aria-busy", String(Boolean(status)));
  form.querySelector(".camera-plan-content").inert = Boolean(status);
  $("saveTransportCameraConfig").disabled = Boolean(status);
  $("saveTransportCameraConfig").textContent = {
    saving: "正在保存…",
    loading: "正在加载…",
  }[status] || "保存配置";
  for (const button of form.querySelectorAll("[data-close-camera-plan]")) {
    button.disabled = status === "saving";
  }
}

function updateTransportCameraPlanSummary() {
  const count = state.transportCameraPlan?.cameras.length;
  $("transportCameraPlanSummary").textContent = count ? `已配置 ${count} 台相机`
    : state.transportCameraConfigPath ? "已保存相机配置" : "尚未配置相机";
}

async function openTransportCameraPlan() {
  const dialog = $("transportCameraDialog");
  const path = state.transportCameraConfigPath;
  state.transportCameraDialogRequest?.abort();
  const load = new AbortController();
  state.transportCameraDialogRequest = load;
  $("transportCameraRows").replaceChildren();
  $("transportCameraSerials").replaceChildren();
  $("transportCameraUsbPorts").replaceChildren();
  $("cameraPlanDevicesStatus").textContent = "";
  $("transportCameraLaunches").replaceChildren(...[...$("launchFile").options].map(({ value }) => new Option(value, value)));
  showTransportCameraPlanError();
  dialog.showModal();
  let config = state.transportCameraPlan;
  if (path && !config) {
    setTransportCameraPlanBusy("loading");
    try {
      const result = await api("/api/transport/camera-config", {
        method: "POST", body: JSON.stringify({ load_path: path }), signal: load.signal,
      });
      if (load.signal.aborted || !dialog.open) return;
      config = result.config;
      state.transportCameraPlan = config;
      updateTransportCameraPlanSummary();
    } catch (error) {
      if (load.signal.aborted || !dialog.open) return;
      showTransportCameraPlanError(`无法打开已保存的配置。 ${error.message}`);
    }
  }
  if (load.signal.aborted || !dialog.open) return;
  $("transportCameraLaunchMode").value = config?.launch ? "aggregate" : "individual";
  $("transportCameraSharedLaunch").value = config?.launch || config?.cameras[0]?.launch || $("launchFile").value;
  $("transportAggregateLaunchArgs").value = formatCameraPlanArguments(config?.arguments || {});
  $("transportAggregateArguments").open = false;
  for (const camera of config?.cameras || [{}, {}]) addTransportCameraRow(camera);
  updateTransportCameraLaunchMode();
  setTransportCameraPlanBusy();
}

async function saveTransportCameraPlan(event) {
  event.preventDefault();
  if ($("transportCameraPlanForm").dataset.busy) return;
  showTransportCameraPlanError();
  try {
    const config = readTransportCameraPlan();
    setTransportCameraPlanBusy("saving");
    const payload = await api("/api/transport/camera-config", {
      method: "POST", body: JSON.stringify({
        config, ros_setup: $("rosSetup").value.trim(), camera_setup: $("cameraSetup").value.trim(),
      }),
    });
    state.transportCameraConfigPath = payload.path;
    state.transportCameraPlan = payload.config;
    updateTransportCameraPlanSummary();
    $("transportCameraDialog").close();
    clearValidation("runForm", "frameworkValidation");
    refreshTransportLaunchArguments({ force: true });
  } catch (error) {
    showTransportCameraPlanError(error.message);
  } finally {
    setTransportCameraPlanBusy();
  }
}

async function queryTransportCameraDevices() {
  if ($("showDevices").disabled || state.deviceQueryPending) return;
  const dialogRequest = state.transportCameraDialogRequest;
  const button = $("queryTransportCameraDevices");
  const status = $("cameraPlanDevicesStatus");
  state.deviceQueryPending = true;
  button.disabled = true;
  status.textContent = "正在发现相机…";
  try {
    const { devices = [] } = await api("/api/devices", {
      method: "POST", body: JSON.stringify(deviceQueryPayload()),
    });
    if (dialogRequest.signal.aborted) return;
    for (const [key, id] of [["serial", "transportCameraSerials"], ["usb_port", "transportCameraUsbPorts"]]) {
      $(id).replaceChildren(...devices.filter((device) => device[key])
        .map((device) => new Option(device.name || device[key], device[key])));
    }
    status.textContent = devices.length ? `已发现 ${devices.length} 台相机，可从设备输入框选取` : "未发现相机";
  } catch (error) {
    if (!dialogRequest.signal.aborted) status.textContent = error.message;
  } finally {
    state.deviceQueryPending = false;
    button.disabled = $("showDevices").disabled;
  }
}

function isMultiCameraTransport() {
  return $("mode").value === TRANSPORT_MODE && state.transportMultiCamera === true;
}

function transportCameraConfig() {
  return isMultiCameraTransport() ? state.transportCameraConfigPath || "" : "";
}

function transportLaunchKey() {
  const multiCamera = isMultiCameraTransport();
  const selection = multiCamera ? transportCameraConfig() : $("launchFile").value;
  const config = {
    [multiCamera ? "transport_camera_config" : "launch_file"]: selection,
    ros_setup: $("rosSetup").value.trim(),
    camera_setup: $("cameraSetup").value.trim(),
  };
  return $("mode").value === TRANSPORT_MODE && $("rosVersion").value === "2"
    && selection && config.ros_setup ? JSON.stringify(config) : "";
}

async function refreshTransportLaunchArguments({ force = false } = {}) {
  const key = transportLaunchKey();
  if (!force && state.transportLaunchKey === key) return;
  state.transportLaunchRequest?.abort();
  const request = key ? new AbortController() : null;
  state.transportLaunchRequest = request;
  state.transportLaunchKey = key;
  state.transportLaunchArguments = null;
  state.transportGpuCapability = null;
  updateSpecialConfigControls();
  updateTransportReceiverNote();
  updateFormReadiness();
  if (!request) return;
  let argumentsForLaunch;
  let capability = null;
  try {
    const result = await api("/api/transport/launch-arguments", {
      method: "POST", body: key, signal: request.signal,
    });
    argumentsForLaunch = new Set(result.arguments);
    capability = result;
  } catch (_) {
    argumentsForLaunch = null;
  }
  if (state.transportLaunchRequest !== request) return;
  state.transportLaunchRequest = null;
  state.transportLaunchArguments = argumentsForLaunch;
  state.transportGpuCapability = capability;
  updateSpecialConfigControls();
  updateTransportReceiverNote();
  updateFormReadiness();
  updateMonitorVisibility();
}

function isGpuSelection() {
  return $("mode").value === TRANSPORT_MODE && $("transportGpu").checked;
}

function gpuReceiverProblem() {
  if ($("rosVersion").value !== "2") return "GPU 对比需要 ROS 2";
  if (isMultiCameraTransport() && !transportCameraConfig()) return "配置相机后检测 GPU 后端";
  const key = transportLaunchKey();
  if (!key) return "选择相机配置并设置 ROS Setup 后检测 GPU 后端";
  if (state.transportLaunchKey !== key || state.transportLaunchRequest) return "正在检测驱动的 GPU 后端…";
  const capability = state.transportGpuCapability;
  if (!capability) return "无法检测 GPU 后端，请检查驱动环境和相机 Launch";
  if (capability.gpu_backend === "NONE") return "当前驱动没有 GPU 测试后端";
  const problem = capability.gpu_problem;
  if (!problem) return "";
  if (problem.includes("enable_gpu_transport")) return "当前 Launch 未提供 GPU 传输开关";
  if (problem.includes("component_container_name")) {
    return isMultiCameraTransport() ? "请逐台配置支持共享容器参数的 Launch"
      : "当前 Launch 未提供 GPU 对比所需的组件容器参数";
  }
  return "当前驱动或 Launch 不支持 GPU 对比";
}

function updateTransportReceiverNote() {
  const note = $("transportGpuCapability");
  const transport = $("mode").value === TRANSPORT_MODE;
  const problem = transport ? gpuReceiverProblem() : "";
  const paths = {
    NITROS_GXF: "NITROS GXF · CPU DDS ↔ NITROS IPC（同进程）",
    NITROS_BUFFER: "NITROS Buffer · CPU DDS ↔ NITROS IPC（同进程）",
    CUDA_BUFFER: "CUDA Buffer · 标准 ROS ↔ 共享 CUDA 缓冲（跨进程）",
  };
  const capability = state.transportGpuCapability;
  $("transportGpu").disabled = !transport || Boolean(problem);
  note.textContent = problem || paths[capability?.gpu_backend] || "";
  note.title = capability?.gpu_problem || "";
}

function updateSpecialConfigControls() {
  const config = $("launchConfig").value;
  const special = config !== "generic";
  const transport = $("mode").value === TRANSPORT_MODE;
  const args = state.transportLaunchArguments;
  const gpu = isGpuSelection();
  const configured = isMultiCameraTransport();
  const preset = PRESET_IMAGE_STREAMS[config];
  for (const [name, id] of Object.entries(STREAM_CONTROLS)) {
    const select = $(id);
    const row = select.closest(".stream-row");
    const fromPreset = transport && !configured && preset?.includes(name.slice("enable_".length))
      && (!gpu || !GPU_UNSUPPORTED_CONTROLS.has(id));
    const visible = !configured && (transport
      ? !special && !IMU_CONTROLS.has(id) && (!gpu || !GPU_UNSUPPORTED_CONTROLS.has(id))
        && (args ? args.has(name) : !SIDE_COLOR_CONTROLS.has(id))
      : !SIDE_COLOR_CONTROLS.has(id));
    row.classList.toggle("is-hidden", !visible && !fromPreset);
    select.classList.toggle("is-hidden", Boolean(fromPreset));
    row.querySelector(".stream-preset-state")?.classList.toggle("is-hidden", !fromPreset);
    select.disabled = special || !visible;
  }
  $("configFilePath").disabled = special || configured;
  $("streamOptions").title = special ? "特殊配置 YAML 会覆盖普通流参数" : "";
  updateStreamProfileControls();
}

function updateStreamProfileControls() {
  const transport = $("mode").value === TRANSPORT_MODE && !isMultiCameraTransport();
  const preset = PRESET_IMAGE_STREAMS[$("launchConfig").value];
  const args = state.transportLaunchArguments;
  const gpu = isGpuSelection();
  let hasEnabledProfile = false;
  for (const row of $("streamOptions").querySelectorAll(".stream-profile")) {
    const name = row.dataset.stream;
    const select = $(STREAM_CONTROLS[`enable_${name}`]);
    const fromPreset = preset?.includes(name) && (!gpu || !GPU_UNSUPPORTED_CONTROLS.has(select.id));
    const enabled = transport && (fromPreset || (!select.disabled && select.value === "true"));
    let visible = false;
    for (const input of row.querySelectorAll("input")) {
      const supported = fromPreset || !args || args.has(input.name);
      input.disabled = !enabled || !supported;
      input.closest("label").classList.toggle("is-hidden", !supported);
      visible ||= !input.disabled;
    }
    row.classList.toggle("is-hidden", !visible);
    hasEnabledProfile ||= visible;
  }
  const note = $("streamProfileNote");
  note.classList.toggle("is-hidden", !hasEnabledProfile);
  note.textContent = preset
    ? "左右两路由预设开启，留空沿用预设"
    : "留空沿用 Launch 默认值";
  note.title = preset ? "" : "相机 YAML 和额外 Launch 参数中的同名设置优先。";
  const overrides = Object.values(STREAM_CONTROLS)
    .map($)
    .filter((select) => !select.disabled && select.value).length;
  const summary = $("frameworkStreamSummary");
  const config = $("launchConfig");
  summary.textContent = config.value !== "generic" ? config.selectedOptions[0].textContent
    : overrides ? `已配置 ${overrides} 路` : "跟随 Launch";
  updateTransportTiming();
}

function updateDriverSetupSummary() {
  const setup = $("rosSetup").value.trim();
  const version = $("rosVersion").value;
  const distro = setup.match(/^\/opt\/ros\/([^/]+)\//)?.[1];
  const summary = $("frameworkRosLabel");
  summary.textContent = distro ? `ROS ${version} ${distro[0].toUpperCase()}${distro.slice(1)}`
    : setup ? `ROS ${version}` : "未配置 ROS";
  summary.title = [$("cameraSetup").value.trim(), setup].filter(Boolean).join("\n");
}

function frameworkDurationValue(mode) {
  const value = $("duration").value.trim();
  const match = DURATION_PATTERN.exec(value);
  if (mode !== TRANSPORT_MODE || !match || match[2]) return value;
  const unit = $("durationUnit").value;
  return unit === "s" ? value : `${value}${unit}`;
}

function setFrameworkDuration(value, mode) {
  const match = mode === TRANSPORT_MODE ? DURATION_PATTERN.exec(value) : null;
  $("duration").value = match ? match[1] : value;
  $("durationUnit").value = match?.[2]?.toLowerCase() || "s";
}

function transportDurationSeconds() {
  const match = DURATION_PATTERN.exec(frameworkDurationValue(TRANSPORT_MODE) || "60");
  if (!match) return NaN;
  const multiplier = { s: 1, m: 60, h: 3600 }[match[2]?.toLowerCase() || "s"];
  return Number(match[1]) * multiplier;
}

function validGpuDuration(seconds) {
  return Number.isInteger(seconds) && seconds >= 1 && seconds <= 3600;
}

function estimateTransportWarmupFps() {
  const rates = isMultiCameraTransport()
    ? (state.transportCameraPlan?.cameras || []).flatMap((camera) => {
        const streams = Array.isArray(camera.streams) ? camera.streams : Object.keys(camera.streams || {});
        return streams.map((stream) => {
          const source = stream === "points" || stream === "colored_points" ? "depth" : stream;
          return camera.arguments?.[`${source}_fps`];
        });
      })
    : STREAM_PROFILE_INPUTS.filter((input) => !input.disabled && input.name.endsWith("_fps"))
        .map((input) => input.value);
  return Math.min(30, ...rates.map(Number).filter((fps) => Number.isFinite(fps) && fps > 0));
}

function updateTransportTiming() {
  const transport = $("mode").value === TRANSPORT_MODE;
  const gpu = isGpuSelection();
  const duration = $("duration");
  const unit = $("durationUnit");
  const warmupFrames = $("transportWarmupFrames").value || "30";
  duration.placeholder = !transport ? "300 / 15m / 2h"
    : { s: "60（默认）", m: "1（默认）", h: "例如 0.5" }[unit.value];

  const seconds = transport ? transportDurationSeconds() : NaN;
  const validDuration = gpu ? validGpuDuration(seconds) : Number.isFinite(seconds) && seconds > 0;
  const phases = gpu ? 2 : 1;
  const durationNote = $("transportDurationNote");
  let note = "";
  if (gpu) {
    note = validDuration
      ? `两阶段共采样 ${formatSamplingDuration(seconds * phases)}`
      : "每阶段须为 1 秒至 1 小时，精确到整秒";
  }
  if (transport && unit.value === "h" && !duration.value.trim()) {
    note = [`留空默认${gpu ? "每阶段" : "采样"} 1 分钟`, note].filter(Boolean).join(" · ");
  }
  durationNote.textContent = note;
  durationNote.classList.toggle("is-hidden", !note);

  const estimate = $("transportDurationEstimate");
  const frames = Number(warmupFrames);
  const showEstimate = transport && validDuration && Number.isInteger(frames)
    && (gpu ? frames >= 0 && frames <= 100000 : frames > 0);
  estimate.classList.toggle("is-hidden", !showEstimate);
  if (showEstimate) {
    const fps = estimateTransportWarmupFps();
    const startupShutdownAllowance = 15;
    const total = Math.ceil(phases * (seconds + frames / fps) + startupShutdownAllowance);
    estimate.textContent = `预计耗时约 ${formatSamplingDuration(total)}`;
    estimate.title = `含采样、按 ${fps} FPS 估算的预热，以及 ${startupShutdownAllowance} 秒启停预留`;
  } else {
    estimate.textContent = "";
    estimate.title = "";
  }

  const warmup = $("frameworkAdvancedSummary");
  warmup.classList.toggle("is-hidden", !transport);
  warmup.textContent = `每路预热 ${warmupFrames} 帧`;
}

function updateRosVersionControls({ fillBlank = false } = {}) {
  const defaults = setupDefaultsForVersion($("rosVersion").value);
  $("rosSetup").placeholder = defaults.ros || "未识别到唯一 ROS 环境，请填写 setup.bash 路径";
  $("cameraSetup").placeholder = defaults.cameraPlaceholder || defaults.camera;
  const domainEnabled = $("rosVersion").value === "2";
  $("rosDomainId").closest("label").classList.toggle("is-hidden", !domainEnabled);
  $("rosLocalhostOnly").closest("label").classList.toggle("is-hidden", !domainEnabled);
  $("rosDomainId").disabled = !domainEnabled;
  $("rosDomainId").title = domainEnabled
    ? "ROS 2 Domain ID，留空表示不设置"
    : "ROS 1 不使用 Domain ID";
  $("rosLocalhostOnly").disabled = !domainEnabled;
  $("rosLocalhostOnly").title = domainEnabled
    ? "按 ROS 2 发行版限制节点只能通过本机接口发现和通信"
    : "ROS 1 不使用 ROS 2 discovery range 配置";
  if (fillBlank) {
    if (!$("rosSetup").value.trim()) {
      $("rosSetup").value = defaults.ros;
    }
    if (!$("cameraSetup").value.trim()) {
      $("cameraSetup").value = defaults.camera;
    }
  }
  updateDriverSetupSummary();
  updateModeControls();
}

function updateModeControls() {
  const mode = $("mode").value;
  const transport = mode === TRANSPORT_MODE;
  const gpu = isGpuSelection();
  const multiCamera = isMultiCameraTransport();
  const needsPerformance = mode === "performance" || mode === "all";
  const needsRestart = mode === "restart";
  const needsStreamStall = mode === "stream_stall";
  const needsStreamTopics = needsRestart || needsStreamStall;
  $("transportReceiver").classList.toggle("is-hidden", !transport);
  $("transportReceiver").disabled = !transport;
  const cameraMode = $("toggleTransportCameraMode");
  cameraMode.classList.toggle("is-hidden", !transport);
  cameraMode.setAttribute("aria-pressed", String(multiCamera));
  $("multiCameraPlanField").classList.toggle("is-hidden", !multiCamera);
  updateTransportCameraPlanSummary();
  for (const id of ["singleCameraLaunch", "singleCameraParameters", "frameworkStreams", "singleCameraLaunchArguments"]) {
    $(id).classList.toggle("is-hidden", multiCamera);
  }
  $("launchFile").disabled = multiCamera;
  $("transportWarmupSettings").classList.toggle("is-hidden", !transport);
  $("performanceScenario").closest("label").classList.toggle("is-hidden", !needsPerformance);
  for (const [id, visible] of [
    ["transportWarmupFrames", transport],
    ["transportMode", transport && !gpu], ["transportReliability", transport && !gpu],
    ["transportWarmupTimeout", transport && !gpu],
  ]) {
    $(id).closest("label").classList.toggle("is-hidden", !visible);
    $(id).disabled = !visible;
  }
  $("transportWarmupFrames").min = gpu ? "0" : "1";
  updateTransportReceiverNote();
  $("runCount").closest("label").classList.toggle("is-hidden", transport);
  $("runCount").disabled = transport;
  $("continueOnError").closest("label").classList.toggle("is-hidden", transport);
  $("durationLabel").textContent = gpu ? "每阶段采样时长" : transport ? "采样时长" : "运行时长";
  $("durationUnit").classList.toggle("is-hidden", !transport);
  $("frameworkDurationField").classList.toggle("is-hidden", mode === "functional");
  $("duration").inputMode = transport ? "decimal" : "text";
  updateTransportTiming();
  $("restartFields").classList.toggle("is-hidden", !needsRestart);
  $("streamStallFields").classList.toggle("is-hidden", !needsStreamStall);
  $("streamTopicFields").classList.toggle("is-hidden", !needsStreamTopics);
  if (transport && $("rosVersion").value !== "2") $("frameworkEnvironment").open = true;
  updateFormReadiness();
  updateMonitorVisibility();
}

function currentModeConfig() {
  return {
    performance_scenario: $("performanceScenario").value,
    transport_mode: $("transportMode").value,
    transport_receiver: $("transportGpu").checked ? "gpu" : "standard",
    transport_camera_config: state.transportCameraConfigPath,
    transport_reliability: $("transportReliability").value,
    transport_warmup_frames: $("transportWarmupFrames").value,
    transport_warmup_timeout_sec: $("transportWarmupTimeout").value,
    launch_file: $("launchFile").value,
    launch_config: $("launchConfig").value,
    stream_options: readStreamOptions(),
    run_count: $("runCount").value,
    continue_on_error: $("continueOnError").checked,
    duration: frameworkDurationValue(state.activeMode),
    stable_seconds: $("stableSeconds").value,
    stream_timeout: $("streamTimeout").value,
    max_gap_seconds: $("maxGapSeconds").value,
    restart_delay: $("restartDelay").value,
    image_topics: $("imageTopics").value,
    warning_interval_sec: $("warningIntervalSec").value,
    warmup_sec: $("warmupSec").value,
    save_csv: $("saveCsv").value,
    queue_size: $("queueSize").value,
    camera_name: $("cameraName").value,
    serial_number: $("serialNumber").value,
    usb_port: $("usbPort").value,
    config_file_path: $("configFilePath").value,
    launch_args: $("launchArgs").value,
  };
}

function applyModeConfig(mode) {
  const config = {
    ...DEFAULT_MODE_CONFIG,
    ...(state.modeConfigs[mode] || {}),
  };
  const scenario = $("performanceScenario");
  scenario.value = [...scenario.options].some((option) => option.value === config.performance_scenario)
    ? config.performance_scenario : "";
  $("transportMode").value = config.transport_mode;
  $("transportGpu").checked = config.transport_receiver === "gpu";
  if (state.transportCameraConfigPath !== config.transport_camera_config) {
    state.transportCameraConfigPath = config.transport_camera_config || "";
    state.transportCameraPlan = null;
  }
  $("transportStandard").checked = !$("transportGpu").checked;
  $("transportReliability").value = config.transport_reliability;
  $("transportWarmupFrames").value = config.transport_warmup_frames;
  $("transportWarmupTimeout").value = config.transport_warmup_timeout_sec;
  $("runCount").value = config.run_count;
  $("continueOnError").checked = truthy(config.continue_on_error);
  setFrameworkDuration(config.duration, mode);
  $("stableSeconds").value = config.stable_seconds;
  $("streamTimeout").value = config.stream_timeout;
  $("maxGapSeconds").value = config.max_gap_seconds;
  $("restartDelay").value = config.restart_delay;
  $("imageTopics").value = config.image_topics;
  $("warningIntervalSec").value = config.warning_interval_sec;
  $("warmupSec").value = config.warmup_sec;
  $("saveCsv").value = config.save_csv;
  $("queueSize").value = config.queue_size;
  $("cameraName").value = config.camera_name;
  $("serialNumber").value = config.serial_number;
  $("usbPort").value = config.usb_port;
  $("configFilePath").value = config.config_file_path;
  $("launchArgs").value = config.launch_args;
  const files = SINGLE_CAMERA_LAUNCH_FILES[$("rosVersion").value] || [];
  renderLaunchFileOptions(files, config.launch_file);
  updateLaunchConfigOptions(config.launch_config);
  for (const [name, id] of Object.entries(STREAM_CONTROLS)) {
    $(id).value = config.stream_options?.[name] || "";
  }
  for (const input of STREAM_PROFILE_INPUTS) {
    input.value = config.stream_options?.[input.name] || "";
  }
  updateSpecialConfigControls();
}

function changeFrameworkMode() {
  const previous = currentModeConfig();
  state.modeConfigs[state.activeMode] = previous;
  const mode = $("mode").value;
  if (mode === TRANSPORT_MODE && !state.modeConfigs[mode]) {
    const { launch_file, launch_config, stream_options, camera_name, serial_number, usb_port,
      config_file_path, launch_args } = previous;
    state.modeConfigs[mode] = { launch_file, launch_config, stream_options, camera_name,
      serial_number, usb_port, config_file_path, launch_args };
  }
  state.activeMode = mode;
  applyModeConfig(mode);
  updateModeControls();
}

async function loadConfig() {
  const config = await api("/api/config");
  state.config = config;
  $("feedbackViews").hidden = !config.feedback_inbox_available;
  updateAgentControls(config);
  state.setupDefaults = config.setup_defaults || {};
  state.modeConfigs = config.mode_configs || {};
  $("rosVersion").value = config.ros_version || "2";
  $("rosDomainId").value = config.ros_domain_id || "";
  $("standaloneRosDomainId").value = config.ros_domain_id || "";
  $("rosLocalhostOnly").checked = truthy(config.ros_localhost_only);
  $("standaloneRosLocalhostOnly").checked = truthy(config.ros_localhost_only);
  $("rosSetup").value = config.ros_setup || "";
  initializeRosSetupVersions($("rosSetup"), $("rosVersion").value);
  $("cameraSetup").value = config.camera_setup || "";
  $("mode").value = config.mode || "functional";
  state.activeMode = $("mode").value;
  $("workspacePath").textContent = `工作区: ${config.auto_test_ws}`;
  $("workspacePath").title = config.auto_test_ws || "";
  updateRosVersionControls({ fillBlank: true });
  applyModeConfig(state.activeMode);
  updateModeControls();
}

function renderLaunchFileOptions(files, preferred = "") {
  const select = $("launchFile");
  select.replaceChildren();
  for (const launchFile of files) {
    const option = document.createElement("option");
    option.value = launchFile;
    option.textContent = launchFile;
    select.appendChild(option);
  }
  if (files.includes(preferred)) {
    select.value = preferred;
  }
}

function loadLaunchFiles({ refreshGpu = false } = {}) {
  const rosVersion = $("rosVersion").value || "2";
  const files = SINGLE_CAMERA_LAUNCH_FILES[rosVersion] || [];
  const configured = state.config.ros_version === rosVersion ? state.config.launch_file : "";
  const preferred = refreshGpu ? $("launchFile").value || configured : configured;
  const preset = refreshGpu ? $("launchConfig").value : configured ? state.config.launch_config : "";
  renderLaunchFileOptions(files, preferred);
  $("launchFile").title = `内置 ${files.length} 个 ROS${rosVersion} 单相机 Launch`;
  if (state.workspace === "framework") {
    $("launchCount").textContent = `${files.length} 个 · ROS ${rosVersion}`;
  }
  updateLaunchConfigOptions(preset, { refreshGpu });
}

async function pollStatus() {
  if (state.statusPollPending) return;
  state.statusPollPending = true;
  try {
    const payload = await api(`/api/status?offset=${state.logOffset}`);
    setStatus(payload.status || "idle");
    agentPet.updateRun(payload);
    if (payload.run_id) {
      $("runMeta").textContent = `${payload.run_id} ${payload.exit_code === null ? "" : `exit=${payload.exit_code}`}`;
      $("currentRunId").textContent = payload.run_id;
      $("currentMode").textContent =
        payload.runner_type === "standalone"
          ? state.standaloneTest?.title || "独立脚本"
          : payload.mode === TRANSPORT_MODE ? "传输延迟" : payload.mode || "-";
    } else {
      $("runMeta").textContent = "";
      $("currentRunId").textContent = "未运行";
      $("currentMode").textContent = "—";
    }
    if (payload.command_lines) {
      renderCommands(payload.command_lines);
    }
    renderMonitor(payload);
    appendLogs(payload.logs || []);
    state.logOffset = payload.log_offset || state.logOffset;
    await updateResultSummary(payload);
    const historyRunKey = `${payload.run_id || ""}:${payload.status || "idle"}`;
    if (historyRunKey !== state.historyRunKey || TERMINAL_RUN_STATUSES.has(payload.status)) {
      await loadRuns();
      state.historyRunKey = historyRunKey;
    }
  } catch (error) {
    appendLogs([`[UI] status poll failed: ${error.message}`]);
  } finally {
    state.statusPollPending = false;
  }
}

async function startRun(event) {
  event.preventDefault();
  const validationErrors = validateFrameworkForm();
  if (!presentValidationErrors("runForm", "frameworkValidation", validationErrors)) {
    updateFormReadiness();
    return;
  }
  $("logOutput").textContent = "";
  $("reportView").textContent = "测试运行中...";
  state.logOffset = 0;
  state.resultSummaryRunId = null;
  $("runResultSummary").classList.add("is-hidden");
  try {
    const payload = await api("/api/run", {
      method: "POST",
      body: JSON.stringify(formPayload()),
    });
    setStatus(payload.status);
    renderCommands(payload.command_lines || []);
    renderMonitor(payload);
    appendLogs(payload.logs || []);
    state.logOffset = payload.log_offset || 0;
  } catch (error) {
    if (Array.isArray(error.payload?.errors)) {
      setStatus("idle");
      presentValidationErrors(
        "runForm",
        "frameworkValidation",
        serverValidationIssues(error)
      );
    } else {
      setStatus("failed");
      $("monitorLogs").open = true;
      appendLogs([`[UI] start failed: ${error.message}`]);
    }
  }
}

async function startStandaloneRun(event) {
  event.preventDefault();
  const test = state.standaloneTest;
  if (!test) return;
  const validationErrors = validateStandaloneForm();
  if (!presentValidationErrors("standaloneForm", "standaloneValidation", validationErrors)) {
    updateFormReadiness();
    return;
  }
  let confirmedTestId = "";
  if (test.risk === "high") {
    if (!window.confirm(test.confirmation || "确认运行高风险脚本？")) return;
    confirmedTestId = test.id;
  }
  $("logOutput").textContent = "";
  $("reportView").textContent = "独立脚本运行中...";
  state.logOffset = 0;
  state.resultSummaryRunId = null;
  $("runResultSummary").classList.add("is-hidden");
  try {
    const payload = await api("/api/standalone/run", {
      method: "POST",
      body: JSON.stringify({
        test_id: test.id,
        confirmed_test_id: confirmedTestId,
        ros_domain_id: $("standaloneRosDomainId").value.trim(),
        ros_localhost_only: $("standaloneRosLocalhostOnly").checked,
        values: standaloneCurrentValues(),
      }),
    });
    setStatus(payload.status);
    renderCommands(payload.command_lines || []);
    renderMonitor(payload);
    appendLogs(payload.logs || []);
    state.logOffset = payload.log_offset || 0;
  } catch (error) {
    if (Array.isArray(error.payload?.errors)) {
      setStatus("idle");
      presentValidationErrors(
        "standaloneForm",
        "standaloneValidation",
        serverValidationIssues(error, true)
      );
    } else {
      setStatus("failed");
      appendLogs([`[UI] standalone start failed: ${error.message}`]);
    }
  }
}

async function stopRun() {
  try {
    const payload = await api("/api/stop", { method: "POST", body: "{}" });
    setStatus(payload.status);
    appendLogs(payload.logs || []);
  } catch (error) {
    appendLogs([`[UI] stop failed: ${error.message}`]);
  }
}

const packageJobs = new Map();

function packageSize(bytes) {
  const value = Math.max(0, Number(bytes) || 0);
  if (value >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(2)} GB`;
  if (value >= 1024 ** 2) return `${(value / 1024 ** 2).toFixed(1)} MB`;
  return `${(value / 1024).toFixed(1)} KB`;
}

function renderPackageProgress(item, job) {
  let panel = item.querySelector(".package-progress");
  if (!panel) {
    panel = document.createElement("div");
    panel.className = "package-progress";
    const bar = document.createElement("progress");
    bar.max = 100;
    bar.setAttribute("aria-label", "结果打包进度");
    const label = document.createElement("div");
    label.setAttribute("role", "status");
    panel.append(bar, label);
    item.append(panel);
  }
  const [bar, label] = panel.children;
  const p = job.progress;
  const percent = p.status === "completed" ? 100 : Math.min(99, Math.floor(100 * (p.processed_bytes || 0) / (p.total_bytes || 1)));
  if (["preparing", "idle"].includes(p.status)) bar.removeAttribute("value");
  else bar.value = percent;
  const stages = {preparing: "正在准备打包…", idle: "正在准备打包…", finalizing: "正在完成压缩包…", completed: "打包完成 100%", failed: "打包失败"};
  label.textContent = `${stages[p.status] || `正在打包 ${percent}%`}${p.total_bytes !== undefined ? ` · ${packageSize(p.processed_bytes)} / ${packageSize(p.total_bytes)}` : ""}${p.current_file ? ` · ${p.current_file}` : ""}${p.error ? ` · ${p.error}` : ""}`;
  const button = item.querySelector(".package-button");
  if (button) {
    button.disabled = job.active;
    button.textContent = job.active ? "打包中…" : "打包";
  }
}

const ACTIVE_PACKAGE_STATUSES = new Set(["preparing", "running", "finalizing"]);

function renderPackageJob(runId, job) {
  document.querySelectorAll(".run-item").forEach(item => {
    if (item.dataset.runId === runId) renderPackageProgress(item, job);
  });
}

function finishPackageJob(runId, job, progress) {
  job.progress = progress;
  job.active = false;
  window.clearTimeout(job.timer);
  if (!job.notified) {
    job.notified = true;
    if (progress.status === "completed") {
      appendLogs([`[UI] ${progress.snapshot ? "运行中快照已打包（仅含已完成的失败窗口，共享日志保留已写入内容）" : "结果已打包"}: ${progress.archive || ""}`]);
      if (progress.warning) appendLogs([`[UI] ${progress.warning}`]);
    } else {
      appendLogs([`[UI] package failed: ${progress.error || "打包状态丢失，请检查结果目录"}`]);
    }
  }
  renderPackageJob(runId, job);
}

function trackPackageJob(runId, job) {
  if (job.polling || !job.active) return;
  job.polling = true;
  const poll = async () => {
    if (packageJobs.get(runId) !== job || !job.active) {
      job.polling = false;
      return;
    }
    try {
      const progress = await api(`/api/runs/${encodeURIComponent(runId)}/package-progress`);
      if (packageJobs.get(runId) === job && job.active) {
        const terminal = !ACTIVE_PACKAGE_STATUSES.has(progress.status);
        if (!job.postPending && progress.package_id && job.packageId && progress.package_id !== job.packageId) {
          restorePackageJob(runId, progress);
          job.polling = false;
          return;
        }
        // While POST is pending, a terminal GET may describe the previous archive.
        if ((!job.postPending || !terminal) && (!job.packageId || progress.package_id === job.packageId || progress.status === "idle")) {
          job.packageId = progress.package_id;
          if (terminal) {
            finishPackageJob(runId, job, progress.status === "idle"
              ? {status: "failed", error: "打包状态丢失，请检查结果目录或重新打包"} : progress);
          } else {
            job.progress = progress;
            renderPackageJob(runId, job);
          }
        }
      }
    } catch (_) {
      // Keep following an existing task through temporary network failures.
    }
    if (job.active && packageJobs.get(runId) === job) job.timer = window.setTimeout(poll, 500);
    else job.polling = false;
  };
  job.timer = window.setTimeout(poll, 250);
}

function restorePackageJob(runId, progress) {
  if (!progress || progress.status === "idle") return;
  const existing = packageJobs.get(runId);
  if (existing?.postPending) return;
  if (existing && existing.packageId === progress.package_id) return;
  if (existing) window.clearTimeout(existing.timer);
  const active = ACTIVE_PACKAGE_STATUSES.has(progress.status);
  const job = {active, progress, packageId: progress.package_id, notified: !active};
  packageJobs.set(runId, job);
  if (active) trackPackageJob(runId, job);
}

async function packageRun(runId, button) {
  if (packageJobs.get(runId)?.active) return;
  const job = {active: true, postPending: true, progress: {status: "preparing"}};
  packageJobs.set(runId, job);
  button.disabled = true;
  renderPackageJob(runId, job);
  trackPackageJob(runId, job);
  try {
    const payload = await api(`/api/runs/${encodeURIComponent(runId)}/package`, {
      method: "POST",
      body: "{}",
    });
    job.packageId = payload.progress?.package_id;
    finishPackageJob(runId, job, {...job.progress, ...payload.progress, ...payload, status: "completed"});
  } catch (error) {
    if (error.payload?.code === "packaging_in_progress") {
      job.packageId = error.payload.progress.package_id;
      job.progress = error.payload.progress;
      renderPackageJob(runId, job);
    } else {
      finishPackageJob(runId, job, {...job.progress, status: "failed", error: error.message});
    }
  } finally {
    job.postPending = false;
  }
}

async function openRunDirectory(runId, button) {
  button.disabled = true;
  try {
    const payload = await api(`/api/runs/${encodeURIComponent(runId)}/open-directory`, {
      method: "POST",
      body: "{}",
    });
    appendLogs([`[UI] 已打开结果目录: ${payload.directory}`]);
  } catch (error) {
    appendLogs([`[UI] open directory failed: ${error.message}`]);
  } finally {
    button.disabled = state.selectedRunId !== runId;
  }
}

async function deleteRun(runId) {
  if (!window.confirm(`删除历史记录 ${runId}？`)) {
    return;
  }
  try {
    await api(`/api/runs/${encodeURIComponent(runId)}`, { method: "DELETE" });
    state.selectedRunIds.delete(runId);
    if ($("reportTitle").textContent === runId) {
      state.selectedRunId = null;
      $("reportTitle").textContent = "";
      $("reportView").textContent = "选择一条历史记录查看结果。";
      $("openReportDirectory").disabled = true;
    }
    await loadRuns();
  } catch (error) {
    appendLogs([`[UI] delete failed: ${error.message}`]);
  }
}

function updateRunSelectionControls() {
  const checkboxes = [...document.querySelectorAll(".run-select")].filter(
    (checkbox) => !checkbox.disabled
  );
  const selectedCount = state.selectedRunIds.size;
  const selectAll = $("selectAllRuns");
  selectAll.checked = checkboxes.length > 0 && selectedCount === checkboxes.length;
  selectAll.indeterminate = selectedCount > 0 && selectedCount < checkboxes.length;
  const deleteButton = $("deleteSelectedRuns");
  deleteButton.disabled = selectedCount === 0;
  deleteButton.textContent = selectedCount ? `删除所选 (${selectedCount})` : "删除所选";
}

function setAllRunsSelected(selected) {
  for (const checkbox of document.querySelectorAll(".run-select")) {
    if (checkbox.disabled) continue;
    checkbox.checked = selected;
    const runId = checkbox.dataset.runId;
    if (selected) {
      state.selectedRunIds.add(runId);
    } else {
      state.selectedRunIds.delete(runId);
    }
    checkbox.closest(".run-item").classList.toggle("batch-selected", selected);
  }
  updateRunSelectionControls();
}

async function deleteSelectedRuns() {
  const runIds = [...state.selectedRunIds];
  if (!runIds.length || !window.confirm(`删除选中的 ${runIds.length} 条历史记录？`)) {
    return;
  }

  const deleteButton = $("deleteSelectedRuns");
  deleteButton.disabled = true;
  deleteButton.textContent = "删除中...";
  try {
    const results = await Promise.allSettled(
      runIds.map((runId) =>
        api(`/api/runs/${encodeURIComponent(runId)}`, { method: "DELETE" })
      )
    );
    const deleted = [];
    const failed = [];
    results.forEach((result, index) => {
      const runId = runIds[index];
      if (result.status === "fulfilled") {
        deleted.push(runId);
        state.selectedRunIds.delete(runId);
      } else {
        failed.push(`${runId}: ${result.reason.message}`);
      }
    });

    if (deleted.includes(state.selectedRunId)) {
      state.selectedRunId = null;
      $("reportTitle").textContent = "";
      $("reportView").textContent = "选择一条历史记录查看结果。";
      $("openReportDirectory").disabled = true;
    }
    await loadRuns();
    if (failed.length) {
      appendLogs([`[UI] batch delete failed:\n${failed.join("\n")}`]);
    }
  } catch (error) {
    appendLogs([`[UI] batch delete failed: ${error.message}`]);
    updateRunSelectionControls();
  }
}

function runItem(run) {
  const item = document.createElement("div");
  item.className = `run-item${run.run_id === state.selectedRunId ? " selected" : ""}`;
  item.dataset.runId = run.run_id;

  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.className = "run-select";
  checkbox.dataset.runId = run.run_id;
  checkbox.setAttribute("aria-label", `选择任务 ${run.run_id}`);
  checkbox.disabled = ACTIVE_RUN_STATUSES.has(run.status);
  checkbox.checked = state.selectedRunIds.has(run.run_id);
  item.classList.toggle("batch-selected", checkbox.checked);
  checkbox.addEventListener("change", () => {
    if (checkbox.checked) {
      state.selectedRunIds.add(run.run_id);
    } else {
      state.selectedRunIds.delete(run.run_id);
    }
    item.classList.toggle("batch-selected", checkbox.checked);
    updateRunSelectionControls();
  });

  const title = document.createElement("div");
  title.className = "run-title";
  title.textContent = run.run_id;

  const subtitle = document.createElement("div");
  subtitle.className = "run-subtitle";
  const runnerLabel =
    run.runner_type === "standalone" ? `独立脚本 · ${run.test_id}`
      : run.mode === TRANSPORT_MODE ? "传输延迟" : run.mode || "unknown";
  subtitle.textContent = `${runnerLabel} | ${run.started_at || ""} | ${run.results_dir}`;

  const badge = document.createElement("span");
  badge.className = `badge ${run.status}`;
  badge.textContent = STATUS_LABELS[run.status] || run.status || "unknown";
  title.append(" ");
  title.appendChild(badge);

  const actions = document.createElement("div");
  actions.className = "run-actions";

  const viewButton = document.createElement("button");
  viewButton.type = "button";
  viewButton.className = "ghost";
  viewButton.textContent = "查看";
  viewButton.addEventListener("click", () => loadRunDetail(run.run_id));

  const packageButton = document.createElement("button");
  packageButton.type = "button";
  packageButton.className = "ghost package-button";
  packageButton.textContent = "打包";
  packageButton.title = "打包失败轮次及前后各两轮；运行中仅收集已完成轮次，共享日志保留快照";
  packageButton.disabled = !TERMINAL_RUN_STATUSES.has(run.status) && !ACTIVE_RUN_STATUSES.has(run.status);
  if (packageButton.disabled) packageButton.title = "当前任务状态不支持打包";
  packageButton.addEventListener("click", () => packageRun(run.run_id, packageButton));

  const deleteButton = document.createElement("button");
  deleteButton.type = "button";
  deleteButton.className = "danger";
  deleteButton.textContent = "删除";
  deleteButton.disabled = ACTIVE_RUN_STATUSES.has(run.status);
  if (deleteButton.disabled) {
    deleteButton.title = "运行中的任务不能删除";
  }
  deleteButton.addEventListener("click", () => deleteRun(run.run_id));

  actions.append(viewButton);
  if (run.package_supported) actions.append(packageButton);
  actions.append(deleteButton);
  item.append(checkbox, title, actions, subtitle);
  if (packageJobs.has(run.run_id)) renderPackageProgress(item, packageJobs.get(run.run_id));
  return item;
}

async function loadRuns() {
  const payload = await api("/api/runs");
  const list = $("runsList");
  list.innerHTML = "";
  const runs = payload.runs || [];
  const availableRunIds = new Set(
    runs
      .filter((run) => !ACTIVE_RUN_STATUSES.has(run.status))
      .map((run) => run.run_id)
  );
  state.selectedRunIds = new Set(
    [...state.selectedRunIds].filter((runId) => availableRunIds.has(runId))
  );
  for (const run of runs) {
    restorePackageJob(run.run_id, run.package_progress);
    list.appendChild(runItem(run));
  }
  if (!list.children.length) {
    list.textContent = "暂无历史记录。";
  }
  updateRunSelectionControls();
}

function appendMarkdownInline(parent, source) {
  const tokenPattern = /(`[^`]*`|\*\*[^*]+\*\*|\*[^*]+\*|\[[^\]]+\]\([^)]+\))/g;
  let cursor = 0;

  for (const match of source.matchAll(tokenPattern)) {
    if (match.index > cursor) {
      parent.appendChild(document.createTextNode(source.slice(cursor, match.index)));
    }

    const token = match[0];
    let element = null;
    let content = "";
    if (token.startsWith("`")) {
      element = document.createElement("code");
      content = token.slice(1, -1);
    } else if (token.startsWith("**")) {
      element = document.createElement("strong");
      content = token.slice(2, -2);
    } else if (token.startsWith("*")) {
      element = document.createElement("em");
      content = token.slice(1, -1);
    } else {
      const linkMatch = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      if (linkMatch && /^(https?:|mailto:)/i.test(linkMatch[2].trim())) {
        element = document.createElement("a");
        element.href = linkMatch[2].trim();
        element.target = "_blank";
        element.rel = "noopener noreferrer";
        content = linkMatch[1];
      }
    }

    if (element) {
      element.textContent = content;
      parent.appendChild(element);
    } else {
      parent.appendChild(document.createTextNode(token));
    }
    cursor = match.index + token.length;
  }

  if (cursor < source.length) {
    parent.appendChild(document.createTextNode(source.slice(cursor)));
  }
}

function markdownTableCells(line) {
  let value = line.trim();
  if (value.startsWith("|")) value = value.slice(1);
  if (value.endsWith("|")) value = value.slice(0, -1);

  const cells = [];
  let cell = "";
  for (let index = 0; index < value.length; index += 1) {
    const character = value[index];
    if (character === "\\" && value[index + 1] === "|") {
      cell += "|";
      index += 1;
    } else if (character === "|") {
      cells.push(cell.trim());
      cell = "";
    } else {
      cell += character;
    }
  }
  cells.push(cell.trim());
  return cells;
}

function isMarkdownTableSeparator(line) {
  const cells = markdownTableCells(line);
  return cells.length > 0 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function renderMarkdown(source) {
  const container = document.createElement("div");
  container.className = "markdown-body";
  const lines = String(source || "").replace(/\r\n?/g, "\n").split("\n");
  let index = 0;

  const startsBlock = (line, nextLine = "") =>
    !line.trim() ||
    /^#{1,6}\s+/.test(line) ||
    /^```/.test(line.trim()) ||
    /^\s*(?:[-+*]|\d+\.)\s+/.test(line) ||
    /^\s*>\s?/.test(line) ||
    /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line) ||
    (line.includes("|") && isMarkdownTableSeparator(nextLine));

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const fence = line.trim().match(/^```\s*([\w-]*)\s*$/);
    if (fence) {
      const codeLines = [];
      index += 1;
      while (index < lines.length && !/^```\s*$/.test(lines[index].trim())) {
        codeLines.push(lines[index]);
        index += 1;
      }
      if (index < lines.length) index += 1;
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      if (fence[1]) code.dataset.language = fence[1];
      code.textContent = codeLines.join("\n");
      pre.appendChild(code);
      container.appendChild(pre);
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      const element = document.createElement(`h${heading[1].length}`);
      appendMarkdownInline(element, heading[2].replace(/\s+#+\s*$/, ""));
      container.appendChild(element);
      index += 1;
      continue;
    }

    if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      container.appendChild(document.createElement("hr"));
      index += 1;
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && isMarkdownTableSeparator(lines[index + 1])) {
      const headers = markdownTableCells(line);
      const alignments = markdownTableCells(lines[index + 1]).map((cell) => {
        if (cell.startsWith(":") && cell.endsWith(":")) return "center";
        if (cell.endsWith(":")) return "right";
        return "left";
      });
      const table = document.createElement("table");
      const thead = document.createElement("thead");
      const headerRow = document.createElement("tr");
      headers.forEach((text, cellIndex) => {
        const cell = document.createElement("th");
        cell.style.textAlign = alignments[cellIndex] || "left";
        appendMarkdownInline(cell, text);
        headerRow.appendChild(cell);
      });
      thead.appendChild(headerRow);
      table.appendChild(thead);
      const tbody = document.createElement("tbody");
      index += 2;
      while (index < lines.length && lines[index].trim() && lines[index].includes("|")) {
        const row = document.createElement("tr");
        const values = markdownTableCells(lines[index]);
        headers.forEach((_, cellIndex) => {
          const cell = document.createElement("td");
          cell.style.textAlign = alignments[cellIndex] || "left";
          appendMarkdownInline(cell, values[cellIndex] || "");
          row.appendChild(cell);
        });
        tbody.appendChild(row);
        index += 1;
      }
      table.appendChild(tbody);
      const wrapper = document.createElement("div");
      wrapper.className = "markdown-table-wrap";
      wrapper.appendChild(table);
      container.appendChild(wrapper);
      continue;
    }

    const listMatch = line.match(/^\s*([-+*]|\d+\.)\s+(.+)$/);
    if (listMatch) {
      const ordered = /\d+\./.test(listMatch[1]);
      const list = document.createElement(ordered ? "ol" : "ul");
      if (ordered) list.start = Number.parseInt(listMatch[1], 10);
      while (index < lines.length) {
        const itemMatch = lines[index].match(/^\s*([-+*]|\d+\.)\s+(.+)$/);
        if (!itemMatch || /\d+\./.test(itemMatch[1]) !== ordered) break;
        const item = document.createElement("li");
        appendMarkdownInline(item, itemMatch[2]);
        list.appendChild(item);
        index += 1;
      }
      container.appendChild(list);
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const quote = document.createElement("blockquote");
      const quoteLines = [];
      while (index < lines.length && /^\s*>\s?/.test(lines[index])) {
        quoteLines.push(lines[index].replace(/^\s*>\s?/, ""));
        index += 1;
      }
      appendMarkdownInline(quote, quoteLines.join(" "));
      container.appendChild(quote);
      continue;
    }

    const paragraphLines = [line.trim()];
    index += 1;
    while (
      index < lines.length &&
      !startsBlock(lines[index], lines[index + 1] || "")
    ) {
      paragraphLines.push(lines[index].trim());
      index += 1;
    }
    const paragraph = document.createElement("p");
    appendMarkdownInline(paragraph, paragraphLines.join(" "));
    container.appendChild(paragraph);
  }

  return container;
}

async function loadRunDetail(runId) {
  const payload = await api(`/api/runs/${encodeURIComponent(runId)}`);
  state.selectedRunId = runId;
  for (const item of document.querySelectorAll(".run-item")) {
    item.classList.toggle("selected", item.dataset.runId === runId);
  }
  $("reportTitle").textContent = runId;
  $("openReportDirectory").disabled = false;
  const view = $("reportView");
  view.innerHTML = "";

  for (const [name, text] of Object.entries(payload.summaries || {})) {
    const section = document.createElement("section");
    section.className = "summary-block";
    const title = document.createElement("h3");
    title.textContent = `${name}.md`;
    section.append(title, renderMarkdown(text));
    view.appendChild(section);
  }

  if (!view.children.length) {
    view.textContent = "这条记录还没有可展示的 summary.md 报告。";
  }
}

function feedbackAttachmentPreview({ id, label, href, filename, render }) {
  const attachment = document.createElement("div");
  const row = document.createElement("div");
  const name = document.createElement("strong");
  const icon = document.createElement("span");
  const actions = document.createElement("div");
  const toggle = document.createElement("button");
  const download = document.createElement("a");
  const preview = document.createElement("div");

  attachment.className = "feedback-attachment";
  row.className = "feedback-attachment-row";
  name.className = "feedback-attachment-name";
  name.textContent = label;
  icon.className = "feedback-attachment-icon";
  icon.setAttribute("aria-hidden", "true");
  name.prepend(icon);
  actions.className = "feedback-attachment-actions";
  toggle.type = "button";
  toggle.textContent = "查看";
  toggle.setAttribute("aria-label", `查看 ${label}`);
  toggle.setAttribute("aria-controls", id);
  toggle.setAttribute("aria-expanded", "false");
  download.href = href;
  download.download = filename;
  download.textContent = "下载";
  download.setAttribute("aria-label", `下载 ${label}`);
  preview.id = id;
  preview.className = "feedback-attachment-preview";
  preview.hidden = true;
  preview.tabIndex = 0;
  preview.setAttribute("role", "region");
  preview.setAttribute("aria-label", label);

  toggle.addEventListener("click", () => {
    const opened = preview.hidden;
    if (opened && !preview.firstChild) preview.append(render());
    preview.hidden = !opened;
    toggle.textContent = opened ? "收起" : "查看";
    toggle.setAttribute("aria-label", `${toggle.textContent} ${label}`);
    toggle.setAttribute("aria-expanded", String(opened));
  });
  actions.append(toggle, download);
  row.append(name, actions);
  attachment.append(row, preview);
  return attachment;
}

function feedbackPreviewText(text) {
  const pre = document.createElement("pre");
  pre.className = "feedback-attachment-text";
  pre.textContent = text;
  return pre;
}

function feedbackReportPreview(source) {
  const markdown = source.replace(/^\uFEFF/, "");
  const lines = markdown.split("\n");
  if (lines.length > 2500 || lines.some(line => line.length > 2048 || line.split("|").length > 50)) {
    return feedbackPreviewText(source);
  }
  return renderMarkdown(markdown);
}

function feedbackRecordMetadata(label, value) {
  const item = document.createElement("div");
  const term = document.createElement("dt");
  const description = document.createElement("dd");
  const text = document.createElement("code");
  term.textContent = label;
  text.textContent = value;
  description.append(text);
  item.append(term, description);
  return item;
}

function feedbackInboxRow(entry) {
  const item = document.createElement("li");
  const record = document.createElement("details");
  const row = document.createElement("summary");
  const subject = document.createElement("span");
  const receipt = document.createElement("span");
  const title = document.createElement("strong");
  const category = document.createElement("span");
  const receivedAt = document.createElement("time");
  const detail = document.createElement("div");
  const suggestion = document.createElement("p");
  const isTestIssue = entry.category === "test_issue";
  row.className = "feedback-record-row";
  subject.className = "feedback-record-subject";
  receipt.className = "feedback-record-id";
  receipt.textContent = `#${entry.id}`;
  title.textContent = entry.title;
  subject.append(receipt, title);
  category.className = isTestIssue ? "feedback-kind feedback-kind-issue" : "feedback-kind";
  category.textContent = isTestIssue ? "测试问题反馈" : "工具优化建议";
  receivedAt.dateTime = entry.received_at;
  receivedAt.textContent = new Date(entry.received_at).toLocaleString("zh-CN", { hour12: false });
  row.append(subject, category, receivedAt);
  detail.className = "feedback-record-detail";
  suggestion.className = "feedback-record-text";
  suggestion.textContent = entry.suggestion;
  detail.append(suggestion);
  record.append(row, detail);
  if (entry.has_diagnostics) {
    const attachments = document.createElement("div");
    attachments.className = "feedback-record-attachments";
    const endpoint = `/api/feedback/inbox/${encodeURIComponent(entry.id)}`;
    const status = document.createElement("p");
    status.className = "field-note";
    status.setAttribute("role", "status");
    attachments.append(status);
    detail.append(attachments);
    record.addEventListener("toggle", async () => {
      if (!record.open || attachments.dataset.loaded) return;
      attachments.dataset.loaded = "true";
      status.textContent = "正在读取附件…";
      try {
        const payload = await api(`${endpoint}/diagnostics`);
        const { diagnostics } = payload;
        const files = document.createElement("div");
        files.className = "feedback-attachment-list";
        if (diagnostics.schema_version === 2) {
          const metadata = document.createElement("dl");
          metadata.className = "feedback-record-metadata";
          if (diagnostics.task) {
            metadata.append(feedbackRecordMetadata("测试任务", diagnostics.task.run_id));
          }
          if (diagnostics.ssh) {
            const { host, username, port } = diagnostics.ssh;
            metadata.append(feedbackRecordMetadata("SSH", `ssh -p ${port} ${username}@${host}`));
          }
          if (metadata.childElementCount) attachments.append(metadata);
          if (diagnostics.summary) {
            files.append(feedbackAttachmentPreview({
              id: `feedback-summary-${entry.id}`,
              label: "summary.md",
              href: `${endpoint}/summary.md`,
              filename: "summary.md",
              render: () => feedbackReportPreview(diagnostics.summary.content),
            }));
          }
        }
        files.append(feedbackAttachmentPreview({
          id: `feedback-json-${entry.id}`,
          label: "反馈 JSON",
          href: `${endpoint}/diagnostics`,
          filename: `feedback-${entry.id}.json`,
          render: () => feedbackPreviewText(JSON.stringify(payload, null, 2)),
        }));
        attachments.append(files);
        status.textContent = "";
      } catch {
        delete attachments.dataset.loaded;
        status.textContent = "读取附件失败，请收起记录后重新展开。";
      }
    });
  }
  item.append(record);
  return item;
}

async function loadFeedbackInbox(before = "") {
  const list = $("feedbackInboxList");
  const status = $("feedbackInboxStatus");
  const refresh = $("refreshFeedbackInbox");
  const older = $("olderFeedback");
  if (refresh.disabled) return;
  refresh.disabled = older.disabled = true;
  status.textContent = "正在读取反馈…";
  try {
    const path = before ? `/api/feedback/inbox?before=${encodeURIComponent(before)}` : "/api/feedback/inbox";
    const { entries, next_before: nextBefore } = await api(path);
    const rows = entries.map(feedbackInboxRow);
    if (before) list.append(...rows);
    else list.replaceChildren(...rows);
    older.hidden = nextBefore === null;
    older.dataset.before = nextBefore ?? "";
    $("feedbackInboxTable").hidden = list.childElementCount === 0;
    $("feedbackInboxEmpty").hidden = list.childElementCount > 0;
    status.textContent = list.childElementCount ? `已加载 ${list.childElementCount} 条反馈` : "";
  } catch (error) {
    status.textContent = error.message || "读取反馈失败，请重试。";
  } finally {
    refresh.disabled = older.disabled = false;
  }
}

function feedbackSelectedRun() {
  const active = state.currentSnapshot;
  return state.selectedRunId || (ACTIVE_RUN_STATUSES.has(active?.status) ? active.run_id : "");
}

function showFeedbackView(showInbox) {
  $("feedbackInbox").hidden = !showInbox;
  $("feedbackFormView").hidden = showInbox;
  $("feedbackExternal").hidden = showInbox;
  $("showFeedbackInbox").setAttribute("aria-pressed", String(showInbox));
  $("showFeedbackForm").setAttribute("aria-pressed", String(!showInbox));
  if (showInbox) {
    loadFeedbackInbox();
  } else {
    const frame = $("feedbackFrame");
    if (!frame.hasAttribute("src")) frame.src = $("feedbackExternal").href;
    else frame.contentWindow?.postMessage("orbbec-feedback-opened", window.location.origin);
  }
}

const AGENT_CONVERSATIONS_PATH = "/api/agent/conversations";
const AGENT_CONVERSATION_STORAGE_KEY = "orbbec-agent-conversation";
const AGENT_REPLY_POLL_INTERVAL = 1800;
const AGENT_REPLY_POLL_LIMIT = 4 * 60 * 1000;
const AGENT_SCROLL_THRESHOLD = 48;
const AGENT_STREAM_LIMIT = 2 * 1024 * 1024;
const AGENT_RENDER_INTERVAL = 80;
let agentPet;
let agentAvailable = false;
let agentConversationId = "";
let agentConversationsReady = false;
let agentLoadingConversation = false;
let agentSendingMessage = false;
let agentAwaitingReply = false;
let agentReplyPoll = null;
let agentReplyPollTimer;
let agentReplyPollDeadline;
let agentDeliveryPoll = false;
let agentShowingCachedHistory = false;
let agentSavedScrollTop = 0;
let agentClosedAtLatest = true;
let agentReplyToReveal = null;
let agentCoveredElements = [];

function isAgentFullscreen() {
  return $("agentWidget").classList.contains("is-chat-fullscreen");
}

function setAgentFullscreen(fullscreen) {
  const widget = $("agentWidget");
  const panel = $("agentPanel");
  if (panel.hidden || fullscreen === isAgentFullscreen()) return;

  const messages = $("agentMessages");
  const atLatest = isAgentNearLatest();
  const viewportTop = messages.getBoundingClientRect().top;
  const anchor = !atLatest && Array.from(messages.querySelectorAll(
    ".agent-message-user, .agent-message-answer > .markdown-body > *, .agent-message-answer > pre, .agent-typing:not([hidden])"
  )).find(block => block.getBoundingClientRect().bottom > viewportTop);
  const offset = anchor ? anchor.getBoundingClientRect().top - viewportTop : 0;
  const previousScroll = messages.scrollTop;
  agentPet.closeActions(false);

  widget.classList.toggle("is-chat-fullscreen", fullscreen);
  const toggle = $("toggleAgentFullscreen");
  toggle.textContent = fullscreen ? "退出全屏" : "全屏";
  toggle.setAttribute("aria-pressed", String(fullscreen));
  const actions = $("agentPetActions");
  if (fullscreen) {
    panel.setAttribute("aria-modal", "true");
    panel.append(actions);
    agentCoveredElements = Array.from(widget.parentElement.children).filter(element => element !== widget && !element.inert);
    for (const element of agentCoveredElements) element.inert = true;
  } else {
    panel.removeAttribute("aria-modal");
    widget.append(actions);
    for (const element of agentCoveredElements) element.inert = false;
    agentCoveredElements = [];
  }
  agentPet.positionOverlays();
  if (atLatest) {
    scrollAgentMessages();
  } else if (anchor) {
    const bounds = anchor.getBoundingClientRect();
    messages.scrollTop += bounds.top - messages.getBoundingClientRect().top - Math.max(offset, 1 - bounds.height);
  } else {
    messages.scrollTop = previousScroll;
  }
  updateAgentJumpButton();
  if (!panel.contains(document.activeElement)) toggle.focus({ preventScroll: true });
}

function updateAgentControls(config) {
  agentAvailable = config.agent_available;
  agentPet.configure(config.agent_pet_available);
  updateAgentConversationControls();
  setAgentStatus(agentAvailable ? "" : config.agent_setup_hint || "请在已配置测试助手的电脑上打开本机页面。");
  $("agentContext").hidden = !agentAvailable || !config.feedback_inbox_available;
  if (!$("agentPanel").hidden) {
    if (!$("agentContext").hidden) loadAgentFeedback();
    if (!agentConversationsReady) loadAgentConversations();
  }
}

function updateAgentConversationControls() {
  $("agentQuestion").disabled = !agentAvailable;
  $("toggleAgentHistory").disabled = !agentAvailable || agentSendingMessage;
  $("resetAgent").disabled = !agentAvailable || !agentConversationId || agentLoadingConversation || agentSendingMessage;
  $("submitAgent").disabled = !agentAvailable || !agentConversationsReady
    || agentLoadingConversation || agentSendingMessage || agentAwaitingReply;
}

function showAgent(open) {
  const messages = $("agentMessages");
  if (!open) {
    setAgentFullscreen(false);
    agentSavedScrollTop = messages.scrollTop;
    agentClosedAtLatest = isAgentNearLatest();
    showAgentHistory(false);
    stopAgentReplyPolling();
  }
  $("agentPanel").hidden = !open;
  $("openAgent").setAttribute("aria-expanded", String(open));
  if (!open) {
    agentPet.closeActions(false);
    $("openAgent").focus({ preventScroll: true });
    return;
  }
  agentPet.positionOverlays();
  if (!$("agentContext").hidden) loadAgentFeedback();
  if (agentReplyToReveal) {
    revealAgentReply(agentReplyToReveal);
    agentReplyToReveal = null;
  } else if (agentClosedAtLatest) {
    scrollAgentMessages();
  } else {
    messages.scrollTop = agentSavedScrollTop;
    updateAgentJumpButton();
  }
  ($("agentQuestion").disabled ? $("closeAgent") : $("agentQuestion")).focus({ preventScroll: true });
  if (!agentConversationsReady) loadAgentConversations();
  if (agentAwaitingReply) watchAgentReply();
  else refreshAgentDeliveries();
}

function updateAgentFeedbackSelection() {
  const select = $("agentFeedback");
  $("agentContextLabel").textContent = select.value ? select.selectedOptions[0].textContent : "关联反馈";
  $("clearAgentFeedback").hidden = !select.value;
}

async function loadAgentFeedback() {
  const select = $("agentFeedback");
  const refresh = $("refreshAgentFeedback");
  const note = $("agentFeedbackNote");
  if (refresh.disabled) return;
  refresh.disabled = true;
  try {
    const { entries } = await api("/api/feedback/inbox");
    const previous = select.value;
    select.replaceChildren(new Option("不关联反馈", ""));
    for (const entry of entries) {
      select.add(new Option(`#${entry.id} · ${entry.title}`, entry.id));
    }
    select.value = entries.some(entry => String(entry.id) === previous) ? previous : "";
    updateAgentFeedbackSelection();
    select.disabled = entries.length === 0;
    note.textContent = entries.length
      ? "所选反馈的描述、任务和报告将随问题发送给模型服务。"
      : "暂无反馈可供关联。";
  } catch (error) {
    note.textContent = error.message || "读取反馈列表失败。";
  } finally {
    refresh.disabled = false;
  }
}

function isAgentNearLatest() {
  const viewport = $("agentMessages");
  return viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight <= AGENT_SCROLL_THRESHOLD;
}

function updateAgentJumpButton() {
  if (!$("agentPanel").hidden) $("agentJumpLatest").hidden = isAgentNearLatest();
}

function scrollAgentMessages() {
  const messages = $("agentMessages");
  messages.scrollTop = messages.scrollHeight;
  updateAgentJumpButton();
}

function revealAgentReply(reply) {
  const viewport = $("agentMessages");
  const { paddingTop, paddingBottom } = getComputedStyle(viewport);
  const inset = Number.parseFloat(paddingTop);
  const visibleHeight = viewport.clientHeight - inset - Number.parseFloat(paddingBottom);
  if (reply.offsetHeight <= visibleHeight) {
    scrollAgentMessages();
    return;
  }
  viewport.scrollTop += reply.getBoundingClientRect().top - viewport.getBoundingClientRect().top - viewport.clientTop - inset;
  updateAgentJumpButton();
}

function setAgentStatus(message, error = false) {
  const status = $("agentStatus");
  status.textContent = message;
  status.dataset.error = String(error);
}

function rememberAgentConversation(id) {
  agentConversationId = id;
  try {
    localStorage.setItem(AGENT_CONVERSATION_STORAGE_KEY, id);
  } catch (_) {}
}

function showAgentHistory(open) {
  $("agentHistoryPanel").hidden = !open;
  $("toggleAgentHistory").setAttribute("aria-expanded", String(open));
}

async function readAgentConversation(id, options) {
  const { conversation } = await api(`${AGENT_CONVERSATIONS_PATH}/${encodeURIComponent(id)}`, options);
  return conversation;
}

function renderAgentConversationList(conversations) {
  const items = document.createDocumentFragment();
  for (const conversation of conversations) {
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("aria-current", String(conversation.id === agentConversationId));
    const label = document.createElement("span");
    label.textContent = label.title = conversation.title || "新对话";
    const updated = document.createElement("time");
    updated.dateTime = conversation.updated_at;
    updated.textContent = new Date(conversation.updated_at).toLocaleString("zh-CN", { hour12: false });
    button.append(label, updated);
    button.addEventListener("click", () => openAgentConversation(conversation.id));
    items.append(button);
  }
  $("agentConversationList").replaceChildren(items);
  $("agentHistoryStatus").textContent = conversations.length ? "" : "暂无历史对话。";
}

async function loadAgentConversations() {
  if (!agentAvailable || agentLoadingConversation || agentSendingMessage) return;
  agentLoadingConversation = true;
  updateAgentConversationControls();
  const restoring = !agentConversationsReady;
  if (restoring) setAgentStatus("正在恢复对话…");
  $("agentHistoryStatus").textContent = "正在读取历史对话…";
  try {
    const { conversations } = await api(AGENT_CONVERSATIONS_PATH);
    if (restoring) {
      let preferredId = null;
      try {
        preferredId = localStorage.getItem(AGENT_CONVERSATION_STORAGE_KEY);
      } catch (_) {}
      const preferred = conversations.find(item => item.id === preferredId);
      const initial = preferredId === "" ? null : (preferred || conversations[0]);
      if (initial) displayAgentConversation(await readAgentConversation(initial.id));
      else {
        rememberAgentConversation("");
        setAgentStatus("");
      }
      agentConversationsReady = true;
    }
    renderAgentConversationList(conversations);
  } catch (error) {
    $("agentHistoryStatus").textContent = error.message || "读取历史对话失败。";
    if (restoring) setAgentStatus("暂时无法恢复对话，请打开历史重试。", true);
  } finally {
    agentLoadingConversation = false;
    updateAgentConversationControls();
  }
}

function clearAgentComposer() {
  $("agentContextPicker").open = false;
  $("agentFeedback").value = "";
  updateAgentFeedbackSelection();
  $("agentQuestion").value = "";
}

async function openAgentConversation(id) {
  if (agentLoadingConversation || agentSendingMessage) return;
  agentLoadingConversation = true;
  updateAgentConversationControls();
  $("agentHistoryStatus").textContent = "正在打开对话…";
  try {
    const conversation = await readAgentConversation(id);
    if (id !== agentConversationId) clearAgentComposer();
    displayAgentConversation(conversation);
    showAgentHistory(false);
    if (!$("agentPanel").hidden) $("agentQuestion").focus({ preventScroll: true });
  } catch (error) {
    $("agentHistoryStatus").textContent = error.message || "打开对话失败。";
  } finally {
    agentLoadingConversation = false;
    updateAgentConversationControls();
  }
}

function createAgentUserMessage(message, feedbackLabel) {
  const bubble = document.createElement("article");
  bubble.className = "agent-message-user";
  bubble.setAttribute("aria-label", "你的消息");
  bubble.textContent = message;
  if (feedbackLabel) {
    const context = document.createElement("small");
    context.textContent = feedbackLabel;
    bubble.append(context);
  }
  return bubble;
}

function createAgentAnswer() {
  const answer = document.createElement("article");
  answer.className = "agent-message-answer";
  answer.setAttribute("aria-label", "测试助手的回复");
  return answer;
}

function displayAgentConversation(conversation) {
  rememberAgentConversation(conversation.id);
  agentReplyToReveal = null;
  const transcript = document.createDocumentFragment();
  for (const message of conversation.messages) {
    if (message.role === "user") {
      transcript.append(createAgentUserMessage(message.content, message.feedback_label));
    } else if (message.role === "assistant") {
      const answer = createAgentAnswer();
      answer.append(feedbackReportPreview(message.content));
      transcript.append(answer);
    }
  }
  $("agentWelcome").hidden = conversation.messages.length > 0 || conversation.busy;
  $("agentTranscript").replaceChildren(transcript);
  const wasAwaitingReply = agentAwaitingReply;
  agentAwaitingReply = conversation.busy;
  agentShowingCachedHistory = Boolean(conversation.gateway_offline);
  if (agentAwaitingReply) agentPet.setReplyState("waiting");
  else if (wasAwaitingReply) agentPet.setReplyState("idle");
  $("agentTyping").hidden = !agentAwaitingReply;
  setAgentStatus(agentAwaitingReply ? "正在等待上一条回复…"
    : agentShowingCachedHistory ? "Gateway 暂未连接，正在显示本机保存的对话。" : "");
  if ($("agentPanel").hidden) agentClosedAtLatest = true;
  else scrollAgentMessages();
  updateAgentConversationControls();
  watchAgentReply();
}

function stopAgentReplyPolling() {
  clearTimeout(agentReplyPollTimer);
  clearTimeout(agentReplyPollDeadline);
  agentReplyPoll?.abort();
  agentReplyPoll = null;
}

async function refreshAgentDeliveries() {
  // Heartbeat and scheduled jobs can finish while the pet is closed or the UI is offline.
  const id = agentConversationId;
  const idle = () => id && id === agentConversationId && !document.hidden && !$("agentPanel").hidden
    && !agentSendingMessage && !agentLoadingConversation && !agentAwaitingReply;
  if (agentDeliveryPoll || !idle()) return;
  const rowCount = $("agentTranscript").childElementCount;
  agentDeliveryPoll = true;
  try {
    const conversation = await readAgentConversation(id);
    if (!idle() || conversation.gateway_offline || rowCount !== $("agentTranscript").childElementCount) return;
    if (!conversation.busy && !agentShowingCachedHistory && conversation.messages.length <= rowCount) return;
    const follow = isAgentNearLatest();
    const scrollTop = $("agentMessages").scrollTop;
    displayAgentConversation(conversation);
    if (!follow) $("agentMessages").scrollTop = scrollTop;
    if (!conversation.busy) agentPet.setReplyState("review");
  } catch (_) {
    // Keep the existing transcript visible until the gateway is back online.
  } finally {
    agentDeliveryPoll = false;
  }
}

function watchAgentReply() {
  stopAgentReplyPolling();
  if (!agentConversationId || !agentAwaitingReply || $("agentPanel").hidden) return;
  const id = agentConversationId;
  const controller = new AbortController();
  agentReplyPoll = controller;
  agentReplyPollDeadline = setTimeout(() => {
    stopAgentReplyPolling();
    setAgentStatus("暂时无法确认回复状态，请从历史重新打开此对话。", true);
  }, AGENT_REPLY_POLL_LIMIT);
  const poll = async () => {
    try {
      const conversation = await readAgentConversation(id, { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (!conversation.busy) {
        const completed = conversation.messages.length > $("agentTranscript").childElementCount;
        displayAgentConversation(conversation);
        agentPet.setReplyState(completed ? "review" : "failed");
        if (!completed) setAgentStatus("上一条回复没有完成，请重新发送。", true);
        return;
      }
    } catch (_) {
      if (controller.signal.aborted) return;
    }
    agentReplyPollTimer = setTimeout(poll, AGENT_REPLY_POLL_INTERVAL);
  };
  agentReplyPollTimer = setTimeout(poll, AGENT_REPLY_POLL_INTERVAL);
}

function resetAgentConversation() {
  displayAgentConversation({ id: "", messages: [], busy: false });
  showAgentHistory(false);
  clearAgentComposer();
  $("agentQuestion").focus({ preventScroll: true });
}

async function streamAgentReply(request, receiveText) {
  const interrupted = Object.assign(new Error("回复连接中断，请重新发送。"), { mayHaveSaved: true });
  const invalidResponse = "收到的回复格式无效，请重新发送。";
  const response = await fetch("/api/agent/analyze/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Accept": "application/x-ndjson" },
    body: JSON.stringify(request),
  }).catch(() => {
    throw interrupted;
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.error || "回复失败，请重新发送。");
  }
  if (!response.body || !/^application\/x-ndjson(?:\s*;|$)/i.test(response.headers.get("Content-Type"))) {
    throw new Error(invalidResponse);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let pending = "";
  let bytesRead = 0;
  try {
    for (;;) {
      const { value, done } = await reader.read().catch(() => {
        throw interrupted;
      });
      if (done) throw interrupted;
      bytesRead += value.byteLength;
      if (bytesRead > AGENT_STREAM_LIMIT) throw new Error("回复超过大小限制，请重新发送。");
      try {
        pending += decoder.decode(value, { stream: true });
      } catch (_) {
        throw new Error(invalidResponse);
      }
      let newline = pending.indexOf("\n");
      while (newline !== -1) {
        const line = pending.slice(0, newline);
        pending = pending.slice(newline + 1);
        if (line.trim()) {
          let event;
          try {
            event = JSON.parse(line);
          } catch (_) {
            throw new Error(invalidResponse);
          }
          if (event?.type === "delta" && typeof event.text === "string") {
            if (event.text) receiveText(event.text);
          } else if (event?.type === "done" && typeof event.truncated === "boolean") {
            return event.truncated;
          } else if (event?.type === "error") {
            throw new Error(event.error || interrupted.message);
          } else {
            throw new Error(invalidResponse);
          }
        }
        newline = pending.indexOf("\n");
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

async function submitAgentAnalysis(event) {
  event.preventDefault();
  if ($("submitAgent").disabled) return;
  const input = $("agentQuestion");
  const select = $("agentFeedback");
  const draft = input.value;
  const question = draft.trim();
  const feedbackId = $("agentContext").hidden ? "" : select.value;
  $("agentContextPicker").open = false;
  if (!question && !feedbackId) {
    setAgentStatus("请输入问题或选择一条反馈。", true);
    input.focus({ preventScroll: true });
    return;
  }
  const message = question || "请分析这条反馈并建议后续处理步骤。";
  const bubble = createAgentUserMessage(message, feedbackId ? select.selectedOptions[0].textContent : "");
  const transcript = $("agentTranscript");
  const previousMessageCount = transcript.childElementCount;
  const typing = $("agentTyping");
  transcript.append(bubble);
  $("agentWelcome").hidden = true;
  typing.hidden = false;
  input.value = "";
  input.focus({ preventScroll: true });
  agentSendingMessage = true;
  updateAgentConversationControls();
  showAgentHistory(false);
  setAgentStatus("");
  scrollAgentMessages();
  agentPet.setReplyState("waiting");
  const answer = createAgentAnswer();
  answer.setAttribute("aria-busy", "true");
  let answerText = "";
  let renderedText = "";
  let renderTimer = null;
  const renderAnswer = () => {
    renderTimer = null;
    if (!answerText.trim() || answerText === renderedText) return;
    const closed = $("agentPanel").hidden;
    const followReply = closed ? agentClosedAtLatest : isAgentNearLatest();
    answer.replaceChildren(feedbackReportPreview(answerText));
    renderedText = answerText;
    if (!answer.isConnected) {
      typing.hidden = true;
      transcript.append(answer);
    }
    if (followReply) {
      if (closed) agentReplyToReveal = answer;
      else scrollAgentMessages();
    }
    updateAgentJumpButton();
  };
  try {
    if (!agentConversationId) {
      const { conversation } = await api(AGENT_CONVERSATIONS_PATH, { method: "POST", body: "{}" });
      rememberAgentConversation(conversation.id);
    }
    const truncated = await streamAgentReply({
      question: message,
      feedback_id: feedbackId ? Number(feedbackId) : null,
      conversation_id: agentConversationId,
    }, (delta) => {
      answerText += delta;
      if (!answer.isConnected) renderAnswer();
      else if (renderTimer === null) renderTimer = setTimeout(renderAnswer, AGENT_RENDER_INTERVAL);
    });
    answerText = answerText.trim();
    if (!answerText) throw new Error("没有收到可显示的回复，请重新发送。");
    clearTimeout(renderTimer);
    renderAnswer();
    answer.removeAttribute("aria-busy");
    agentPet.setReplyState("review");
    if (truncated) setAgentStatus("回答达到长度上限，可以发送消息请助手继续。");
  } catch (error) {
    clearTimeout(renderTimer);
    bubble.remove();
    answer.remove();
    if (agentReplyToReveal === answer) agentReplyToReveal = null;
    $("agentContextPicker").open = false;
    if (error.mayHaveSaved && agentConversationId) {
      const saved = await readAgentConversation(agentConversationId).catch(() => null);
      if (saved && (saved.busy || saved.messages.length > previousMessageCount)) {
        displayAgentConversation(saved);
        if (saved.busy && !input.value) input.value = draft;
        if (!saved.busy) agentPet.setReplyState("review");
        return;
      }
    }
    if (!input.value) input.value = draft;
    agentPet.setReplyState("failed");
    $("agentWelcome").hidden = transcript.childElementCount > 0;
    setAgentStatus(error.message || "回复失败，请重新发送。", true);
  } finally {
    clearTimeout(renderTimer);
    typing.hidden = !agentAwaitingReply;
    agentSendingMessage = false;
    updateAgentConversationControls();
    updateAgentJumpButton();
  }
}

async function init() {
  initTheme();
  agentPet = mountAgentPet();
  setStatus("idle");
  const initialWorkspace =
    new URLSearchParams(window.location.search).get("workspace") === "standalone"
      ? "standalone"
      : "framework";
  switchWorkspace(initialWorkspace, false);
  $("openAgent").addEventListener("click", (event) => {
    if (agentPet.acceptClick(event)) showAgent($("agentPanel").hidden);
  });
  $("closeAgent").addEventListener("click", () => showAgent(false));
  $("toggleAgentFullscreen").addEventListener("click", () => setAgentFullscreen(!isAgentFullscreen()));
  $("toggleAgentHistory").addEventListener("click", () => {
    const open = $("agentHistoryPanel").hidden;
    showAgentHistory(open);
    if (open) loadAgentConversations();
  });
  document.addEventListener("pointerdown", event => {
    if (!$("agentHistoryPanel").hidden && !$("agentHistoryPanel").contains(event.target)
        && !$("toggleAgentHistory").contains(event.target)) showAgentHistory(false);
  });
  document.addEventListener("keydown", event => {
    if (event.key !== "Escape" || event.defaultPrevented || $("agentPanel").hidden) return;
    if (!isAgentFullscreen() && !$("agentWidget").contains(event.target)) return;
    event.preventDefault();
    if (!$("agentHistoryPanel").hidden) {
      showAgentHistory(false);
      $("toggleAgentHistory").focus({ preventScroll: true });
    } else if ($("agentContextPicker").open) {
      $("agentContextPicker").open = false;
      $("agentContextSummary").focus({ preventScroll: true });
    } else if (isAgentFullscreen()) {
      setAgentFullscreen(false);
    } else {
      showAgent(false);
    }
  });
  $("resetAgent").addEventListener("click", resetAgentConversation);
  $("agentForm").addEventListener("submit", submitAgentAnalysis);
  $("agentQuestion").addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
      event.preventDefault();
      if (!$("submitAgent").disabled) $("agentForm").requestSubmit();
    }
  });
  $("agentFeedback").addEventListener("change", updateAgentFeedbackSelection);
  $("clearAgentFeedback").addEventListener("click", () => {
    $("agentFeedback").value = "";
    updateAgentFeedbackSelection();
    $("agentContextSummary").focus({ preventScroll: true });
  });
  $("refreshAgentFeedback").addEventListener("click", loadAgentFeedback);
  $("agentJumpLatest").addEventListener("click", () => {
    scrollAgentMessages();
    $("agentMessages").focus({ preventScroll: true });
  });
  $("agentMessages").addEventListener("scroll", updateAgentJumpButton);
  new ResizeObserver(updateAgentJumpButton).observe($("agentMessages"));
  $("runForm").addEventListener("submit", startRun);
  $("standaloneForm").addEventListener("submit", startStandaloneRun);
  $("runForm").addEventListener("input", (event) => {
    clearValidation("runForm", "frameworkValidation");
    if (["duration", "durationUnit", "transportWarmupFrames"].includes(event.target.id)
      || STREAM_PROFILE_INPUTS.includes(event.target) && event.target.name.endsWith("_fps")) {
      updateTransportTiming();
    }
    if (["rosSetup", "cameraSetup"].includes(event.target.id)) {
      updateDriverSetupSummary();
      updateTransportReceiverNote();
    }
    updateFormReadiness();
  });
  $("standaloneForm").addEventListener("input", () => {
    clearValidation("standaloneForm", "standaloneValidation");
    updateFormReadiness();
  });
  $("stopButton").addEventListener("click", stopRun);
  $("standaloneStopButton").addEventListener("click", stopRun);
  $("showDevices").addEventListener("click", showDeviceInfo);
  $("refreshDevices").addEventListener("click", refreshDevices);
  $("showFeedback").addEventListener("click", () => {
    $("feedbackDialog").showModal();
    showFeedbackView(!$("feedbackInbox").hidden);
  });
  $("showFeedbackForm").addEventListener("click", () => showFeedbackView(false));
  $("showFeedbackInbox").addEventListener("click", () => showFeedbackView(true));
  $("refreshFeedbackInbox").addEventListener("click", () => loadFeedbackInbox());
  $("olderFeedback").addEventListener("click", () => loadFeedbackInbox($("olderFeedback").dataset.before));
  $("showToolUpdate").addEventListener("click", () => {
    $("toolUpdateDialog").showModal();
    toolUpdate("open");
  });
  $("checkToolUpdate").addEventListener("click", () => toolUpdate("check"));
  $("applyToolUpdate").addEventListener("click", () => toolUpdate("apply"));
  $("toolUpdateDialog").addEventListener("cancel", (event) => {
    if (toolUpdateBusy && toolUpdateInfo.state !== "initializing") event.preventDefault();
  });
  $("refreshLaunches").addEventListener("click", () => loadLaunchFiles({ refreshGpu: true }));
  $("refreshRuns").addEventListener("click", loadRuns);
  $("openReportDirectory").addEventListener("click", () => {
    if (state.selectedRunId) {
      openRunDirectory(state.selectedRunId, $("openReportDirectory"));
    }
  });
  $("selectAllRuns").addEventListener("change", (event) => {
    setAllRunsSelected(event.target.checked);
  });
  $("deleteSelectedRuns").addEventListener("click", deleteSelectedRuns);
  $("copyLogs").addEventListener("click", copyLogs);
  $("clearLogs").addEventListener("click", () => {
    $("logOutput").textContent = "";
  });
  $("monitorLogs").addEventListener("toggle", () => {
    if ($("monitorLogs").open && $("followLogs").checked) {
      $("logOutput").scrollTop = $("logOutput").scrollHeight;
    }
  });
  $("viewCurrentReport").addEventListener("click", async () => {
    const runId = state.currentSnapshot?.run_id;
    if (!runId) return;
    await loadRunDetail(runId);
    document.querySelector(".history-section")?.scrollIntoView({ behavior: "smooth" });
  });
  $("followLogs").addEventListener("change", () => {
    if ($("followLogs").checked) {
      $("logOutput").scrollTop = $("logOutput").scrollHeight;
    }
  });
  $("rosVersion").addEventListener("change", () => {
    const defaults = setupDefaultsForVersion($("rosVersion").value);
    applyRosSetupDefault($("rosSetup"), defaults, $("rosVersion").value);
    $("cameraSetup").value = defaults.camera;
    updateRosVersionControls();
    loadLaunchFiles();
  });
  $("mode").addEventListener("change", changeFrameworkMode);
  $("duration").addEventListener("change", () => {
    const value = $("duration").value.trim();
    if ($("mode").value === TRANSPORT_MODE && DURATION_PATTERN.exec(value)?.[2]) {
      setFrameworkDuration(value, TRANSPORT_MODE);
      updateTransportTiming();
    }
  });
  $("transportMode").addEventListener("change", updateMonitorVisibility);
  $("transportReceiver").addEventListener("change", () => {
    updateSpecialConfigControls();
    updateModeControls();
  });
  $("transportReliability").addEventListener("change", updateMonitorVisibility);
  $("launchFile").addEventListener("change", () => updateLaunchConfigOptions());
  $("launchConfig").addEventListener("change", () => {
    updateSpecialConfigControls();
    updateFormReadiness();
  });
  $("streamOptions").addEventListener("change", (event) => {
    if (event.target.matches("select")) {
      updateStreamProfileControls();
      updateFormReadiness();
    }
  });
  for (const id of ["rosSetup", "cameraSetup"]) {
    $(id).addEventListener("change", () => refreshTransportLaunchArguments());
  }
  $("openTransportCameraConfig").addEventListener("click", openTransportCameraPlan);
  $("transportCameraPlanForm").addEventListener("submit", saveTransportCameraPlan);
  $("transportCameraLaunchMode").addEventListener("change", updateTransportCameraLaunchMode);
  $("queryTransportCameraDevices").addEventListener("click", queryTransportCameraDevices);
  $("addTransportCamera").addEventListener("click", () => {
    addTransportCameraRow();
    updateTransportCameraLaunchMode();
    cameraPlanField($("transportCameraRows").lastElementChild, "name").focus();
  });
  $("transportCameraDialog").addEventListener("cancel", (event) => {
    if ($("transportCameraPlanForm").dataset.busy === "saving") event.preventDefault();
  });
  $("transportCameraDialog").addEventListener("close", () => {
    if (!$("transportCameraDialog").open) state.transportCameraDialogRequest?.abort();
  });
  for (const button of $("transportCameraDialog").querySelectorAll("[data-close-camera-plan]")) {
    button.addEventListener("click", () => $("transportCameraDialog").close());
  }
  $("toggleTransportCameraMode").addEventListener("click", () => {
    state.transportMultiCamera = !state.transportMultiCamera;
    clearValidation("runForm", "frameworkValidation");
    updateModeControls();
    refreshTransportLaunchArguments({ force: true });
  });
  $("standaloneTest").addEventListener("change", () =>
    renderStandaloneForm($("standaloneTest").value)
  );
  for (const button of document.querySelectorAll("[data-workspace]")) {
    button.addEventListener("click", () => switchWorkspace(button.dataset.workspace));
  }

  await loadConfig();
  await loadStandaloneTests();
  loadLaunchFiles();
  updateFormReadiness();
  await loadRuns();
  await pollStatus();
  state.polling = setInterval(pollStatus, 1000);
  setInterval(refreshAgentDeliveries, 30000);
}

init().catch((error) => {
  setStatus("failed");
  appendLogs([`[UI] init failed: ${error.message}`]);
});
