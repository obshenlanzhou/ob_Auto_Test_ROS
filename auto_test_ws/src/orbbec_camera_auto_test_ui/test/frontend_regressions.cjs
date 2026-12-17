const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');

const source = fs.readFileSync(path.join(__dirname, '../orbbec_camera_auto_test_ui/static/app.js'), 'utf8');
const template = fs.readFileSync(path.join(__dirname, '../orbbec_camera_auto_test_ui/templates/index.html'), 'utf8');
function harness() {
  const timers = new Map();
  const logs = [];
  let serial = 0;
  const context = vm.createContext({
    DEFAULT_SETUPS: {'1': {ros: '/opt/ros/one/setup.bash'}, '2': {ros: '/opt/ros/humble/setup.bash'}},
    state: {setupDefaults: {'1': {ros_setup: '/opt/ros/one/setup.bash'}, '2': {ros_setup: '/opt/ros/jazzy/setup.bash'}}},
    document: {querySelectorAll: () => []},
    window: {
      setTimeout: callback => { timers.set(++serial, callback); return serial; },
      clearTimeout: id => timers.delete(id),
    },
    appendLogs: entries => logs.push(...entries),
    api: async () => { throw new Error('unexpected request'); },
  });
  vm.runInContext(source.slice(source.indexOf('function setupDefaultsForVersion('), source.indexOf('function launchFileForRosVersion(')), context);
  vm.runInContext(source.slice(source.indexOf('const packageJobs ='), source.indexOf('async function openRunDirectory(')), context);
  return {
    context, timers, logs,
    job: () => vm.runInContext('packageJobs.get("run")', context),
    async tick() {
      const [id, callback] = timers.entries().next().value;
      timers.delete(id);
      await callback();
    },
  };
}

test('each form restores custom ROS paths for the selected version', () => {
  const {context} = harness();
  for (const form of ['framework', 'standalone']) {
    const control = {value: `/custom/${form}/ros2/setup.bash`};
    context.initializeRosSetupVersions(control, '2');
    context.applyRosSetupDefault(control, context.setupDefaultsForVersion('1'), '1');
    assert.equal(control.value, '/opt/ros/one/setup.bash');
    control.value = `/custom/${form}/ros1/setup.bash`;
    context.applyRosSetupDefault(control, context.setupDefaultsForVersion('2'), '2');
    assert.equal(control.value, `/custom/${form}/ros2/setup.bash`);
    context.applyRosSetupDefault(control, context.setupDefaultsForVersion('1'), '1');
    assert.equal(control.value, `/custom/${form}/ros1/setup.bash`);
  }
});

test('page reload follows the existing package through completion without POST', async () => {
  const h = harness();
  h.context.api = async url => {
    assert.ok(url.endsWith('/package-progress'));
    return {package_id: 'one', status: 'completed', archive: '/run.tar.gz'};
  };
  h.context.restorePackageJob('run', {package_id: 'one', status: 'running', processed_bytes: 5, total_bytes: 10});
  assert.equal(h.job().active, true);
  // Repeated history refreshes must not start duplicate pollers.
  h.context.restorePackageJob('run', {package_id: 'one', status: 'running'});
  assert.equal(h.timers.size, 1);
  await h.tick();
  assert.equal(h.job().active, false);
  assert.equal(h.job().progress.status, 'completed');
  assert.equal(h.timers.size, 0);
  assert.match(h.logs.join(''), /run.tar.gz/);
});

test('409 attaches to existing work, then reports a real backend failure', async () => {
  const h = harness();
  h.context.api = async url => {
    if (url.endsWith('/package')) {
      const error = new Error('result packaging is already running');
      error.payload = {code: 'packaging_in_progress', progress: {status: 'running', package_id: 'one'}};
      throw error;
    }
    return {package_id: 'one', status: 'failed', error: 'disk full'};
  };
  await h.context.packageRun('run', {});
  assert.equal(h.job().active, true);
  assert.equal(h.logs.length, 0);
  await h.tick();
  assert.equal(h.job().progress.status, 'failed');
  assert.equal(h.job().active, false);
  assert.match(h.logs.join(''), /disk full/);
  assert.equal(h.timers.size, 0);
});

test('a previous completed archive cannot finish a newly submitted package', async () => {
  const h = harness();
  let completePost;
  h.context.api = url => url.endsWith('/package')
    ? new Promise(resolve => { completePost = resolve; })
    : Promise.resolve({package_id: 'old', status: 'completed', archive: '/old.tar.gz'});
  const request = h.context.packageRun('run', {});
  await h.tick();
  assert.equal(h.job().active, true);
  assert.equal(h.logs.length, 0);
  completePost({archive: '/new.tar.gz', progress: {package_id: 'new', processed_bytes: 10, total_bytes: 10}});
  await request;
  assert.equal(h.job().packageId, 'new');
  assert.equal(h.job().active, false);
  assert.match(h.logs.join(''), /new.tar.gz/);
  assert.equal(h.timers.size, 0);
});

test('restoring completed history does not poll or duplicate notifications', () => {
  const h = harness();
  h.context.restorePackageJob('run', {package_id: 'old', status: 'completed'});
  assert.equal(h.job().active, false);
  assert.equal(h.timers.size, 0);
  assert.equal(h.logs.length, 0);
});

test('a replaced package task and temporary network failure do not strand polling', async () => {
  const h = harness();
  h.context.restorePackageJob('run', {package_id: 'old', status: 'running'});
  h.context.api = async () => ({package_id: 'new', status: 'running'});
  await h.tick();
  assert.equal(h.job().packageId, 'new');
  h.context.api = async () => { throw new Error('network unavailable'); };
  await h.tick();
  assert.equal(h.job().active, true);
  assert.equal(h.timers.size, 1);
  h.context.api = async () => ({package_id: 'new', status: 'completed', archive: '/new.tar.gz'});
  await h.tick();
  assert.equal(h.job().active, false);
  assert.equal(h.timers.size, 0);
});

function updateHarness(api) {
  const dialog = template.match(/<dialog\b[^>]* id="toolUpdateDialog"[\s\S]*?<\/dialog>/)[0];
  const elements = Object.fromEntries([...dialog.matchAll(/\bid="([^"]+)"/g)].map(([, id]) => [id, {}]));
  elements.toolUpdateDialog.open = true;
  let reloads = 0;
  const context = vm.createContext({
    $: id => elements[id],
    api,
    setTimeout: callback => callback(),
    window: {location: {reload: () => { reloads++; }}},
  });
  vm.runInContext(source.slice(source.indexOf('let toolUpdateInfo ='),
    source.indexOf('function deviceQueryPayload(')), context);
  return {
    elements, update: context.toolUpdate, reloads: () => reloads,
    select(channel) {
      elements.toolUpdateTargetChannel.value = channel;
      context.selectToolUpdateChannel();
    },
  };
}

const installedUpdate = {
  channel: 'stable', branch: 'main', remote: 'origin', ref: 'refs/heads/main', source: 'opaque-source-identity',
  current: 'a'.repeat(40), current_version: null, enabled: true, state: 'unchecked', instance: 'old',
};
const availableUpdate = {
  ...installedUpdate, target_channel: 'stable', target_ref: 'refs/heads/main', latest: 'b'.repeat(40),
  latest_tag: 'v2.4.0', latest_version: '2.4.0', state: 'available',
};

test('versioned updates show the channel, source, installed version, target and short commits', async () => {
  let installed = installedUpdate;
  let checked = availableUpdate;
  const h = updateHarness(async url => url === '/api/update' ? installed : checked);
  const {elements} = h;
  await h.update('open');
  assert.equal(elements.toolUpdateChannel.textContent, '稳定版');
  assert.equal(elements.toolUpdateUpstream.textContent, 'origin/main');
  assert.equal(elements.toolUpdateCurrentVersion.textContent, '未标记版本');
  assert.equal(elements.toolUpdateVersionFields.hidden, false);
  assert.equal(elements.toolUpdateCommitDetails.hidden, false);
  assert.equal(elements.toolUpdateCommitDetails.open, false);
  assert.equal(elements.toolUpdateCurrent.textContent, installed.current.slice(0, 12));
  assert.equal(elements.toolUpdateCurrent.title, installed.current);
  assert.equal(elements.applyToolUpdate.disabled, true);

  await h.update('check');
  assert.equal(elements.toolUpdateLatestVersion.textContent, '2.4.0');
  assert.equal(elements.toolUpdateLatest.textContent, checked.latest.slice(0, 12));
  assert.equal(elements.applyToolUpdate.disabled, false);

  installed = {...installedUpdate, channel: 'preview', branch: 'develop', ref: 'refs/heads/develop',
    current_version: '2.5.0-beta.2'};
  checked = {...availableUpdate, ...installed, target_channel: 'preview', target_ref: 'refs/heads/develop',
    latest_tag: 'v2.5.0-beta.10', latest_version: '2.5.0-beta.10', state: 'available'};
  await h.update('open');
  await h.update('check');
  assert.equal(elements.toolUpdateChannel.textContent, '预览版');
  assert.equal(elements.toolUpdateUpstream.textContent, 'origin/develop');
  assert.equal(elements.toolUpdateCurrentVersion.textContent, '2.5.0-beta.2');
  assert.equal(elements.toolUpdateLatestVersion.textContent, '2.5.0-beta.10');
});

test('unavailable releases and failed checks keep retry enabled and clear stale install targets', async () => {
  let checked;
  const h = updateHarness(async url => {
    if (url === '/api/update') return installedUpdate;
    assert.equal(url, '/api/update/check');
    if (checked instanceof Error) throw checked;
    return checked;
  });
  const {elements} = h;
  await h.update('open');
  for (const [state, message] of [
    ['current', '当前已是最新发布版本。'],
    ['no_release', '当前更新源暂无此渠道发布版本'],
    ['blocked', '工作区有本地改动，请处理后再更新。'],
  ]) {
    checked = {...installedUpdate, state, message};
    await h.update('check');
    assert.equal(elements.toolUpdateStatus.textContent, message);
    assert.equal(elements.checkToolUpdate.disabled, false);
    assert.equal(elements.applyToolUpdate.disabled, true);
  }

  checked = availableUpdate;
  await h.update('check');
  assert.equal(elements.applyToolUpdate.disabled, false);
  checked = new Error('无法获取远程发布版本。');
  await h.update('check');
  assert.equal(elements.toolUpdateStatus.textContent, checked.message);
  assert.equal(elements.toolUpdateLatestVersion.textContent, '—');
  assert.equal(elements.toolUpdateLatest.textContent, '—');
  assert.equal(elements.checkToolUpdate.disabled, false);
  assert.equal(elements.applyToolUpdate.disabled, true);
});

test('custom branches keep commit details visible and submit no release tag', async () => {
  const open = {...installedUpdate, channel: 'custom', branch: 'test', ref: 'refs/heads/test'};
  const checked = {...open, target_channel: 'custom', target_ref: open.ref,
    latest: availableUpdate.latest, state: 'available'};
  let applied;
  const h = updateHarness(async (url, options) => {
    if (url === '/api/update') return open;
    if (url === '/api/update/check') return checked;
    assert.equal(url, '/api/update/apply');
    applied = JSON.parse(options.body);
    throw new Error('请等待当前测试结束后再更新。');
  });
  const {elements} = h;
  await h.update('open');
  await h.update('check');
  assert.equal(elements.toolUpdateChannel.textContent, '自定义分支');
  assert.equal(elements.toolUpdateUpstream.textContent, 'origin/test');
  assert.equal(elements.toolUpdateSwitchFields.hidden, true);
  assert.equal(elements.toolUpdateVersionFields.hidden, true);
  assert.equal(elements.toolUpdateCommitDetails.hidden, false);
  assert.equal(elements.toolUpdateCommitDetails.open, true);
  assert.equal(elements.toolUpdateLatest.textContent, checked.latest.slice(0, 12));
  await h.update('apply');
  assert.equal(applied.latest_tag, null);
  assert.equal(Object.hasOwn(applied, 'target_channel'), false);
  assert.equal(elements.toolUpdateStatus.textContent, '请等待当前测试结束后再更新。');
  assert.equal(elements.checkToolUpdate.disabled, false);
  assert.equal(elements.applyToolUpdate.disabled, true);
});

test('ZIP initialization polls while open and allows retry after an initialization failure', async () => {
  const states = [
    {enabled: false, state: 'initializing', message: '正在初始化 ZIP 工作区。'},
    {enabled: false, state: 'unavailable', retry_initialization: true, message: '请检查网络后重试。'},
  ];
  const h = updateHarness(async url => url === '/api/update' ? states.shift() : availableUpdate);
  await h.update('open');
  assert.equal(states.length, 0);
  assert.equal(h.elements.toolUpdateStatus.textContent, '请检查网络后重试。');
  assert.equal(h.elements.checkToolUpdate.disabled, false);
  assert.equal(h.elements.applyToolUpdate.disabled, true);
  await h.update('check');
  assert.equal(h.elements.toolUpdateChannel.textContent, '稳定版');
  assert.equal(h.elements.applyToolUpdate.disabled, false);
});

test('apply confirms the checked release and reloads only after a new instance reports that commit', async () => {
  const {branch, remote, ref, source, channel, current, latest, latest_tag} = availableUpdate;
  const statuses = [
    installedUpdate,
    {...installedUpdate, current: latest},
    {...installedUpdate, instance: 'new'},
    {...installedUpdate, instance: null, current: latest},
    new Error('connection closed'),
    {...installedUpdate, instance: 'new', current: latest},
  ];
  let confirmed;
  const h = updateHarness(async (url, options) => {
    if (url === '/api/update/check') return availableUpdate;
    if (url === '/api/update/apply') {
      assert.equal(options.method, 'POST');
      confirmed = JSON.parse(options.body);
      return {instance: installedUpdate.instance, latest};
    }
    assert.equal(url, '/api/update');
    const status = statuses.shift();
    if (status instanceof Error) throw status;
    return status;
  });
  await h.update('open');
  await h.update('check');
  await h.update('apply');

  assert.deepEqual(confirmed, {branch, remote, ref, source, channel, current, latest, latest_tag});
  assert.equal(statuses.length, 0);
  assert.equal(h.reloads(), 1);
});

const switchableUpdate = {...installedUpdate, switchable: true, current_version: '2.4.0'};
const previewSwitch = {
  ...availableUpdate, ...switchableUpdate, target_channel: 'preview', target_ref: 'refs/heads/develop',
  latest_tag: 'v2.5.0-beta.1', latest_version: '2.5.0-beta.1', state: 'available',
};

test('choosing a target channel invalidates the previous check and keeps current and target distinct', async () => {
  const checks = [];
  let applyRequests = 0;
  const h = updateHarness(async (url, options) => {
    if (url === '/api/update') return switchableUpdate;
    if (url === '/api/update/apply') {
      applyRequests++;
      throw new Error('unexpected apply request');
    }
    assert.equal(url, '/api/update/check');
    const request = JSON.parse(options.body);
    checks.push(request);
    return request.target_channel ? previewSwitch : {...availableUpdate, switchable: true};
  });
  const {elements} = h;
  await h.update('open');
  assert.equal(elements.toolUpdateSwitchFields.hidden, false);
  assert.equal(elements.toolUpdateTargetChannel.value, 'stable');
  assert.equal(elements.toolUpdateTargetUpstreamValue.hidden, true);
  await h.update('check');
  assert.equal(elements.applyToolUpdate.disabled, false);

  h.select('preview');
  assert.equal(elements.toolUpdateChannel.textContent, '稳定版');
  assert.equal(elements.toolUpdateUpstream.textContent, 'origin/main');
  assert.equal(elements.toolUpdateTargetUpstreamValue.hidden, false);
  assert.equal(elements.toolUpdateTargetUpstream.textContent, 'origin/develop');
  assert.equal(elements.toolUpdateLatestVersion.textContent, '—');
  assert.equal(elements.applyToolUpdate.textContent, '切换并重启');
  assert.equal(elements.applyToolUpdate.disabled, true);
  await h.update('apply');
  await h.update('check');
  assert.equal(elements.toolUpdateCurrentVersion.textContent, '2.4.0');
  assert.equal(elements.toolUpdateLatestVersion.textContent, '2.5.0-beta.1');
  assert.equal(elements.applyToolUpdate.disabled, false);

  h.select('stable');
  assert.equal(elements.toolUpdateTargetUpstreamValue.hidden, true);
  assert.equal(elements.toolUpdateLatestVersion.textContent, '—');
  assert.equal(elements.applyToolUpdate.textContent, '更新并重启');
  assert.equal(elements.applyToolUpdate.disabled, true);
  await h.update('apply');
  await h.update('check');
  assert.equal(applyRequests, 0);
  assert.deepEqual(checks, [{}, {target_channel: 'preview'}, {}]);
});

test('a target with no release or a switch blocker can still be checked again', async () => {
  const messages = [
    ['no_release', '当前更新源暂无此渠道发布版本'],
    ['blocked', '目标本地分支有未发布的提交。'],
  ];
  const h = updateHarness(async url => {
    if (url === '/api/update') return switchableUpdate;
    assert.equal(url, '/api/update/check');
    const [state, message] = messages.shift();
    return {...previewSwitch, state, message};
  });
  await h.update('open');
  h.select('preview');
  while (messages.length) {
    const [, message] = messages[0];
    await h.update('check');
    assert.equal(h.elements.toolUpdateTargetChannel.value, 'preview');
    assert.equal(h.elements.toolUpdateStatus.textContent, message);
    assert.equal(h.elements.checkToolUpdate.disabled, false);
    assert.equal(h.elements.applyToolUpdate.disabled, true);
  }
});

test('switching a release on the same commit waits for both the new instance and the target channel', async () => {
  const selected = {...previewSwitch, latest: switchableUpdate.current};
  const {branch, remote, ref, source, channel, current, latest, latest_tag, target_channel, target_ref} = selected;
  const afterSwitch = {...switchableUpdate, channel: 'preview', ref: target_ref, branch: 'develop'};
  const statuses = [
    switchableUpdate,
    afterSwitch,
    {...switchableUpdate, instance: 'new'},
    {...afterSwitch, instance: 'new', current: availableUpdate.latest},
    {...afterSwitch, instance: 'new'},
  ];
  let confirmed;
  const h = updateHarness(async (url, options) => {
    if (url === '/api/update/check') {
      assert.deepEqual(JSON.parse(options.body), {target_channel: 'preview'});
      return selected;
    }
    if (url === '/api/update/apply') {
      confirmed = JSON.parse(options.body);
      return {instance: switchableUpdate.instance, latest};
    }
    assert.equal(url, '/api/update');
    return statuses.shift();
  });
  await h.update('open');
  h.select('preview');
  await h.update('check');
  assert.equal(h.elements.applyToolUpdate.disabled, false);
  await h.update('apply');
  assert.deepEqual(confirmed, {branch, remote, ref, source, channel, current, latest, latest_tag,
    target_channel, target_ref});
  assert.equal(statuses.length, 0);
  assert.equal(h.reloads(), 1);

  statuses.push({...afterSwitch, instance: 'new'});
  await h.update('open');
  assert.equal(h.elements.toolUpdateTargetChannel.value, 'preview');
  h.select('stable');
  assert.equal(h.elements.toolUpdateChannel.textContent, '预览版');
  assert.equal(h.elements.toolUpdateTargetUpstream.textContent, 'origin/main');
});

test('GPU detection ignores stale results even when returning to the same driver', async () => {
  const elements = {
    mode: {value: 'transport_latency'},
    launchFile: {value: 'gemini_330_series.launch.py'},
    rosVersion: {value: '2'},
    rosSetup: {value: '/opt/ros/jazzy/setup.bash'},
    cameraSetup: {value: '/driver-a/setup.bash'},
    transportGpu: {checked: true},
    transportGpuCapability: {},
  };
  const requests = [];
  const context = vm.createContext({
    $: id => elements[id],
    state: {},
    TRANSPORT_MODE: 'transport_latency',
    AbortController,
    api: async (url, options) => new Promise(resolve => requests.push({resolve, ...options})),
    updateSpecialConfigControls() {},
    updateFormReadiness() {},
  });
  vm.runInContext(source.slice(
    source.indexOf('function isMultiCameraTransport('),
    source.indexOf('function updateSpecialConfigControls('),
  ), context);
  const first = context.refreshTransportLaunchArguments();
  assert.equal(elements.transportGpu.disabled, true);
  elements.cameraSetup.value = '/driver-b/setup.bash';
  const second = context.refreshTransportLaunchArguments();
  elements.cameraSetup.value = '/driver-a/setup.bash';
  const third = context.refreshTransportLaunchArguments();
  assert.equal(requests[0].body, requests[2].body);
  assert.equal(requests[0].signal.aborted, true);
  requests[2].resolve({arguments: [], gpu_backend: 'NITROS_BUFFER', gpu_problem: ''});
  await third;
  assert.equal(elements.transportGpu.disabled, false);
  requests[1].resolve({arguments: [], gpu_backend: 'CUDA_BUFFER', gpu_problem: ''});
  requests[0].resolve({arguments: [], gpu_backend: 'NONE', gpu_problem: 'No GPU backend'});
  await Promise.all([first, second]);
  assert.equal(elements.transportGpu.disabled, false);
  assert.match(elements.transportGpuCapability.textContent, /NITROS Buffer/);
  assert.equal(context.isGpuSelection(), true);
  assert.equal(context.transportCameraConfig(), '');
  assert.equal(JSON.parse(context.transportLaunchKey()).launch_file, 'gemini_330_series.launch.py');

  context.state.transportMultiCamera = true;
  context.state.transportCameraConfigPath = '/tmp/two-cameras.yaml';
  assert.equal(JSON.parse(context.transportLaunchKey()).transport_camera_config, '/tmp/two-cameras.yaml');
  context.state.transportCameraConfigPath = '';
  assert.equal(context.transportLaunchKey(), '');
  assert.match(context.gpuReceiverProblem(), /配置相机后/);
});

function monitorHarness() {
  const node = () => {
    const classes = new Set();
    return {classes, dataset: {}, setAttribute() {}, replaceChildren() {},
      classList: {add: name => classes.add(name),
        toggle: (name, enabled) => enabled ? classes.add(name) : classes.delete(name)}};
  };
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, node());
    return elements.get(id);
  };
  element('monitorEmpty').closest = () => element('monitor');
  element('mode').value = 'transport_latency';
  const context = vm.createContext({
    $: element, document: {createElement: node},
    state: {workspace: 'framework'},
    TRANSPORT_MODE: 'transport_latency',
    renderPerformance() {}, renderRestart() {},
  });
  vm.runInContext(source.slice(source.indexOf('const ACTIVE_RUN_STATUSES ='),
    source.indexOf('const RESULT_SUMMARY_LABELS =')), context);
  vm.runInContext(source.slice(source.indexOf('function setStatus('),
    source.indexOf('function updateMonitorEmptyCopy(')), context);
  vm.runInContext(source.slice(source.indexOf('function formatDuration('),
    source.indexOf('function formatNumber(')), context);
  vm.runInContext(source.slice(source.indexOf('function isStandaloneStressRun('),
    source.indexOf('function formatSamplingDuration(')), context);
  vm.runInContext(source.slice(source.indexOf('function updateMonitorLogs('),
    source.indexOf('function renderPerformance(')), context);
  vm.runInContext(source.slice(source.indexOf('function formatStandaloneRound('),
    source.indexOf('function updateLaunchConfigOptions(')), context);
  return {context, element};
}

test('transport monitor shows the waiting page until a test starts', () => {
  const {context, element} = monitorHarness();
  for (const receiver of ['standard', 'gpu']) {
    element('transportGpu').checked = receiver === 'gpu';
    const snapshot = {mode: 'transport_latency', performance: {transport_receiver: receiver}};
    context.setStatus('idle');
    context.renderMonitor({...snapshot, status: 'idle'});
    assert.equal(element('monitorEmpty').classes.has('is-hidden'), false);
    assert.equal(element('monitorContent').classes.has('is-hidden'), true);
    assert.equal(element('monitorDescription').textContent, '进程资源、数据流与实时日志 · 空闲');

    for (const status of ['starting', 'passed']) {
      context.setStatus(status);
      context.renderMonitor({...snapshot, status});
      assert.equal(element('monitorEmpty').classes.has('is-hidden'), true);
      assert.equal(element('monitorContent').classes.has('is-hidden'), false);
      assert.equal(element('frameworkMonitor').dataset.transport, 'true');
    }
  }
});

test('standalone stress tests keep the live metrics and log visibility until a report is requested', async () => {
  const {context, element} = monitorHarness();
  context.state.standaloneTests = [{id: 'launch_restart_stream_check', title: 'Launch 重启出流检查'}];
  const report = element('viewStressReport');
  const logs = element('monitorLogs');
  const run = {runner_type: 'standalone', test_id: 'launch_restart_stream_check',
    standalone: {elapsed_seconds: 67, progress: {supported: true, current: 3, successes: 2, failures: 1}}};
  for (const status of ['passed', 'failed', 'interrupted', 'warning']) {
    const running = {...run, run_id: status, status: 'running'};
    context.setStatus(running.status);
    context.renderMonitor(running);
    assert.equal(report.classes.has('is-hidden'), false);
    assert.equal(report.disabled, true);
    assert.equal(logs.open, true);
    logs.open = false;
    const finished = {...running, status};
    context.setStatus(status);
    context.renderMonitor(finished);
    await context.updateResultSummary(finished);
    assert.equal(context.state.currentSnapshot, finished);
    assert.equal(element('monitor').dataset.standaloneStress, 'true');
    assert.equal(element('runResultSummary').classes.has('is-hidden'), true);
    assert.equal(element('standaloneElapsed').textContent, '00:01:07');
    assert.equal(element('standaloneRound').textContent, '3');
    assert.equal(element('standaloneSuccesses').textContent, '2');
    assert.equal(element('standaloneFailures').textContent, '1');
    assert.equal(report.disabled, false);
    assert.equal(logs.open, false);
    logs.open = true;
    context.renderMonitor(finished);
    assert.equal(logs.open, true);
  }
  context.renderMonitor({runner_type: 'standalone', test_id: 'image_receive_stats_test',
    standalone: {progress: {supported: false}}, status: 'running'});
  assert.equal(element('monitor').dataset.standaloneStress, 'false');
  assert.equal(report.classes.has('is-hidden'), true);
});

test('standard and GPU transport share columns and align single- and multi-camera rows', () => {
  const elements = new Map();
  const tableBody = () => ({
    rows: [],
    replaceChildren() { this.rows = []; },
    insertRow() {
      const cells = [];
      this.rows.push(cells);
      return {classList: {toggle() {}}, insertCell: () => {
        const cell = {classList: {toggle() {}}};
        cells.push(cell);
        return cell;
      }};
    },
  });
  const body = tableBody();
  elements.set('transportTableBody', body);
  const domNode = () => ({
    dataset: {},
    classList: {toggle() {}, add() {}, remove() {}},
    setAttribute() {},
    children: [],
    set innerHTML(_) { this.children = []; },
    appendChild(child) { this.children.push(child); },
    get firstElementChild() { return this.children[0]; },
  });
  const element = id => {
    if (!elements.has(id)) elements.set(id, domNode());
    return elements.get(id);
  };
  let cameraHeaderHidden;
  elements.set('transportCameraColumn', {classList: {toggle: (_, hidden) => { cameraHeaderHidden = hidden; }}});
  const context = vm.createContext({
    $: element,
    state: {},
    document: {createElement: domNode},
    TERMINAL_RUN_STATUSES: new Set(['succeeded']),
    ACTIVE_RUN_STATUSES: new Set(['running']),
    STATUS_LABELS: {running: '运行中', succeeded: '完成'},
    TRANSPORT_COMMUNICATION: {cross_process: '跨进程', intra_process: '同进程 IPC'},
    TRANSPORT_RELIABILITY: {},
    formatDuration: () => '00:01:00',
    formatNumber: (value, digits) => value.toFixed(digits),
  });
  vm.runInContext(
    source.slice(source.indexOf('function formatSamplingDuration('), source.indexOf('function renderRestart(')),
    context,
  );
  const header = template.match(/id="transportTable"[^>]*>\s*<thead>([\s\S]*?)<\/thead>/)[1];
  assert.equal([...header.matchAll(/<tr\b/g)].length, 1);
  assert.deepEqual([...header.matchAll(/<th\b[^>]*>([^<]*)<\/th>/g)].map(match => match[1]),
    ['相机', '流', '分辨率', '格式', '模式', '接收后端', 'FPS', '平均端到端时延 (ms)']);
  context.renderTransportTable([], false, 'idle');
  assert.equal(body.rows[0][0].colSpan, 7);
  const result = {
    backend: 'CUDA_BUFFER',
    phase: 'cuda',
    duration_seconds: 60,
    latency_basis: 'frame_to_callback',
    final: true,
    rows: [{stream: 'depth', resolution: '640 x 480', stream_format: 'Y16',
      phase: 'cuda', backend: 'cuda', samples: 31, fps: 30, avg_fps: 0.517,
      latency_ms: 35.499, latency_p95_ms: 40.153, longest_gap_sec: 58.999, cpu_fallback_frames: 0}],
    system: {cuda: {cpu_percent: 52.428, gpu_percent: 40.845}},
  };
  const performance = {transport_receiver: 'gpu', transport_configured: true,
    elapsed_seconds: 23, pid_count: 2, cpu_percent: 7.5, memory_rss_mb: 245.1, gpu_percent: 13.75,
    gpu_scope: 'device', system_averages: [
      {scope: '', label: '总计', cpu_percent: 6.5, gpu_percent: 12.5, gpu_scope: 'device',
        memory_rss_mb: 244.0, pid_count: 1.5},
    ]};
  context.renderPerformance({...performance, gpu_transport: {...result, configured: false}}, true, 'succeeded');
  assert.equal(cameraHeaderHidden, true);
  assert.equal(element('streamMetricsTitle').textContent, '传输延迟');
  assert.deepEqual(body.rows[0].map(cell => cell.textContent),
    ['depth', '640 x 480', 'Y16', '跨进程', 'CUDA Buffer', '0.517', '35.499']);
  assert.equal(element('systemMetricsTitle').textContent, '测试进程资源 · 累计平均');
  assert.equal(element('perfGpu').textContent, '12.5%');
  assert.equal(element('perfGpuLabel').textContent, '平均 GPU（设备总量）');
  assert.equal(element('systemGpuColumn').textContent, 'GPU（设备总量）');
  assert.deepEqual(element('systemTableBody').firstElementChild.children.map(cell => cell.textContent),
    ['总计', '6.50%', '12.50%', '244.0 MB', '1.50']);
  context.renderPerformance({...performance, gpu_transport: {...result, configured: true,
    rows: [{...result.rows[0], camera_name: 'camera_02'}]}}, true, 'succeeded');
  assert.equal(cameraHeaderHidden, false);
  assert.equal(body.rows[0].length, 8);
  assert.equal(body.rows[0][0].textContent, 'camera_02');

  context.renderPerformance({...performance, gpu_transport: {...result, latency_basis: undefined}}, true, 'succeeded');
  assert.equal(body.rows[0].at(-1).textContent, 'n/a');
  context.renderPerformance({...performance, gpu_transport: {...result, final: false,
    elapsed_seconds: 23, rows: [{...result.rows[0], latency_p95_ms: undefined}]}}, true, 'running');
  assert.equal(element('perfGpu').textContent, '13.8%');
  assert.equal(element('perfGpuLabel').textContent, 'GPU（设备总量）');
  context.renderPerformance({...performance, gpu_percent: null, gpu_scope: null,
    gpu_transport: {...result, final: false, elapsed_seconds: 23}}, true, 'running');
  assert.equal(element('perfGpu').textContent, '—');
  assert.equal(element('perfGpuCard').title, '本次未采到 GPU 数据');
  assert.equal(element('systemTableBody').firstElementChild.children[2].textContent, '12.50%');
  context.renderPerformance({...performance, gpu_percent: 0, gpu_scope: 'process',
    gpu_transport: {...result, final: false, elapsed_seconds: 23}}, true, 'running');
  assert.equal(element('perfGpu').textContent, '0.0%');
  assert.equal(body.rows[0].at(-1).textContent, '35.499');
  assert.equal(element('runResultTitle').textContent, '运行中');
  assert.equal(element('runResultTiming').textContent, '采样 23 秒 / 1 分钟');

  const depth = {...result.rows[0], camera_name: 'camera_01'};
  context.renderPerformance({...performance, gpu_transport: {...result, configured: true,
    rows: [
      {...depth, phase: 'cpu', backend: 'cpu', stream_format: '16UC1'},
      {...depth, camera_name: 'camera_02'},
      depth,
    ]}}, true, 'succeeded');
  assert.deepEqual(body.rows[0].slice(0, 4).map(cell => cell.rowSpan), [2, 2, 2, undefined]);
  assert.equal(body.rows[1][0].textContent, 'Y16');
  assert.equal(body.rows[2][0].textContent, 'camera_02');

  const nitros = {...result, backend: 'NITROS_GXF', configured: false,
    rows: [{...depth, phase: 'NITROS (IPC)', backend: 'NITROS_GXF'}]};
  context.renderPerformance({...performance, gpu_transport: nitros}, true, 'succeeded');
  assert.deepEqual(body.rows[0].slice(3, 5).map(cell => cell.textContent), ['同进程 IPC', 'NITROS GXF']);

  const standard = {
    transport_mode: 'cross_process', transport_sampling_seconds: 60, transport_final: true,
    fps_topics: [{topic: '/camera/depth/image_raw', stream: 'depth', camera_name: 'camera',
      resolution: '640 x 480', stream_format: 'Y16', samples: 31, current_fps: 30, avg_fps: 0.517,
      latency_avg_ms: 35.499, latency_p95_ms: 40.153}],
  };
  for (const configured of [false, true]) {
    context.renderPerformance({...standard, transport_configured: configured}, true, 'succeeded');
    const row = body.rows[0];
    assert.equal(cameraHeaderHidden, !configured);
    assert.equal(row.length, configured ? 8 : 7);
    assert.equal(row[configured ? 1 : 0].title, '/camera/depth/image_raw');
    assert.deepEqual(row.slice(configured ? 1 : 0).map(cell => cell.textContent),
      ['depth', '640 x 480', 'Y16', '跨进程', 'CPU', '0.517', '35.499']);
  }
});

test('transport comparison aligns both metric groups and marks the direction of change', () => {
  const createElement = () => ({
    children: [], dataset: {},
    classList: {add() {}, toggle() {}},
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
  });
  const elements = new Map();
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, createElement());
    return elements.get(id);
  };
  const context = vm.createContext({
    $: element,
    document: {createElement},
    formatNumber: (value, digits) => Number(value).toFixed(digits),
    formatSamplingDuration: () => '1 分钟',
    transportBackendLabel: (backend) => backend,
    TRANSPORT_COMMUNICATION: {},
    TRANSPORT_RELIABILITY: {},
  });
  vm.runInContext(source.slice(source.indexOf('function comparisonReferenceLabel('),
    source.indexOf('async function openTransportComparison(')), context);
  const run = {run_id: 'run', report: 'result', backend: 'CPU', receiver: 'standard', duration_seconds: 60,
    driver_versions: ['2.11.3'], sdk_versions: ['2.11.2'], firmware_versions: ['1.8.00']};
  const baseline = {...run, run_id: 'older', driver_versions: ['2.11.2']};
  context.renderComparisonRun('Baseline', baseline);
  context.renderComparisonRun('Current', run);
  assert.equal(element('comparisonBaselineReport').dataset.runId, 'older');
  assert.equal(element('comparisonCurrentReport').dataset.runId, 'run');
  assert.match(context.comparisonReferenceLabel(run), /标准 ROS · 驱动 2.11.3/);
  assert.match(element('comparisonBaselineRun').textContent, /SDK 2.11.2 · 固件 1.8.00/);
  assert.match(context.comparisonReferenceLabel({...run, receiver: 'gpu'}), /^GPU/);
  const measurement = {resolution: '1280 × 720', format: 'MJPG'};
  const cpuPath = '/home/jetson/ros2/driver_cpu/install/orbbec_camera/share/orbbec_camera';
  const gpuPath = '/home/jetson/ros2/driver_gpu/install/orbbec_camera/share/orbbec_camera';
  const cpuHash = 'a'.repeat(64);
  const gpuHash = 'b'.repeat(64);
  const differences = [
    {label: '相机驱动安装路径', kind: 'path', baseline: cpuPath, current: gpuPath},
    {label: 'SDK 库文件不同', kind: 'sdk', baseline: {versions: ['2.11.2'], hashes: [cpuHash]},
      current: {versions: ['2.11.2'], hashes: [gpuHash]}},
    {label: '固件版本', kind: 'text', baseline: null, current: '1.0.0'},
  ];
  const resources = [
    {metric: 'cpu', baseline: 23.52, current: 7.61, difference: -15.91},
    {metric: 'gpu', scope: 'device', baseline: 20.38, current: 43.74, difference: 23.36,
      samples: [{valid: 56, total: 56}, {valid: 56, total: 56}]},
    {metric: 'gpu', scope: 'process', baseline: null, current: 19.27, difference: null},
    {metric: 'ram', baseline: 225.39, current: 550.76, difference: 325.37},
  ];
  context.renderTransportComparison({baseline, current: run, version_differences: differences,
    differences: [{label: '订阅 QoS', kind: 'qos', baseline: 'reliable', current: 'best_effort'}], resources, rows: [
    {stream: 'color', baseline: {...measurement, fps: 25.683, latency_ms: 72.487},
      current: {...measurement, fps: 29.967, latency_ms: 32.652},
      latency_change_ms: -39.835, latency_change_percent: -55, fps_change: 4.284},
    {stream: 'depth', baseline: {...measurement, fps: 29.967, latency_ms: 22},
      current: {...measurement, fps: 29.967, latency_ms: 23},
      latency_change_ms: 1, fps_change: 0},
    {stream: 'ir', baseline: null, current: {...measurement, fps: 29.967, latency_ms: 23}},
  ]});
  const table = template.match(/aria-labelledby="comparisonStreamsTitle"[^>]*>\s*<thead>([\s\S]*?)<\/thead>/)[1];
  assert.deepEqual([...table.matchAll(/colspan="(\d+)" scope="colgroup"/g)].map(match => match[1]), ['3', '3']);
  const [color, depth, missing] = element('comparisonStreams').children.map(row => row.children);
  assert.equal(color.length, 8);
  assert.deepEqual(color.slice(2).map(cell => cell.textContent),
    ['72.49', '32.65', '−39.84', '25.68', '29.97', '+4.28']);
  assert.equal(color[4].children[0].textContent, ' (−55.0%)');
  assert.equal(color[4].dataset.tone, 'better');
  assert.equal(color[7].dataset.tone, 'better');
  assert.equal(depth[4].dataset.tone, 'worse');
  assert.equal(depth[7].textContent, '0.00');
  assert.equal(depth[7].dataset.tone, 'neutral');
  assert.equal(missing[7].textContent, '—');
  assert.equal(missing[7].dataset.tone, 'neutral');
  assert.equal(element('comparisonDifferencesTitle').textContent, '测试条件差异 · 1 项');
  assert.equal(element('comparisonVersionsTitle').textContent, '版本与安装信息差异 · 3 项');
  const [pathDiff, sdkDiff, missingDiff] = element('comparisonVersionsRows').children.map(row => row.children);
  assert.match(pathDiff[1].children[0].children[0].textContent, /driver_cpu/);
  assert.equal(pathDiff[2].children[0].children[1].textContent, gpuPath);
  assert.equal(sdkDiff[0].textContent, 'SDK 库文件不同');
  assert.equal(sdkDiff[1].children[0].children[0].textContent, '2.11.2 · aaaaaaaa');
  assert.equal(sdkDiff[2].children[0].children[1].textContent, gpuHash);
  assert.equal(missingDiff[1].textContent, '未记录');
  const resourceRows = element('comparisonResources').children.map(row => row.children);
  assert.deepEqual(resourceRows.map(row => row.map(cell => cell.textContent)), [
    ['CPU', '23.52%', '7.61%', '−15.91 个百分点'],
    ['GPU（设备总量）', '20.38%', '43.74%', '+23.36 个百分点'],
    ['GPU（进程 SM）', '—', '19.27%', '—'],
    ['内存', '225.39 MB', '550.76 MB', '+325.37 MB'],
  ]);
  assert.deepEqual(resourceRows.map(row => row[3].dataset.tone), ['better', 'worse', 'neutral', 'worse']);
});

test('transport baseline scope is independent of the current report and resets on reopen', async () => {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {
      dataset: {}, options: [],
      showModal() { this.open = true; },
      replaceChildren(...options) { this.options = options; },
      get selectedOptions() { return this.options.filter(option => option.value === this.value); },
    });
    return elements.get(id);
  };
  const anchor = {run_id: 'new', receiver: 'standard', report: 'iteration_02'};
  const candidate = {run_id: 'old', receiver: 'standard', report: 'iteration_01', compatible: false};
  const requests = [];
  const context = vm.createContext({
    $: element, URLSearchParams,
    Option: function (text, value) { this.textContent = text; this.value = value; },
    comparisonReferenceLabel: run => run.run_id,
    renderTransportComparison() {}, renderComparisonRun() {},
    async api(url) {
      const query = new URL(url, 'http://localhost').searchParams;
      requests.push(Object.fromEntries(query));
      const candidates = query.get('scope') === 'gpu' ? [] : [candidate];
      const selected = query.has('baseline_run_id') ? candidate : null;
      return {anchor, reports: [anchor], candidates, selected,
        comparison: selected ? {differences: [{}]} : null};
    },
  });
  vm.runInContext(source.slice(source.indexOf('async function openTransportComparison('),
    source.indexOf('let unmountIssueWorkspace')), context);
  await context.openTransportComparison('new');
  const baseline = element('comparisonBaseline');
  assert.equal(baseline.disabled, false);
  assert.match(element('comparisonStatus').textContent, /手动选择/);
  element('comparisonScope').value = 'standard';
  await context.openTransportComparison('new', anchor.report, baseline.options[1].value);
  assert.deepEqual(requests[1], {scope: 'standard', report: 'iteration_02',
    baseline_run_id: 'old', baseline_report: 'iteration_01'});
  assert.equal(element('comparisonStatus').dataset.warning, 'true');
  element('comparisonScope').value = 'gpu';
  await context.openTransportComparison('new', anchor.report);
  assert.equal(baseline.disabled, true);
  assert.equal(element('comparisonReport').value, anchor.report);
  element('transportComparisonDialog').open = false;
  await context.openTransportComparison('new');
  assert.equal(requests.at(-1).scope, 'all');
});

test('transport duration restores saved units and submits them as supported duration strings', () => {
  let gpu = true;
  let multiCamera = false;
  const profileRate = {name: "depth_fps", value: "", disabled: false};
  const elements = {
    duration: {value: ''}, durationUnit: {value: 'm'}, mode: {value: 'transport_latency'},
    transportDurationNote: {classList: {toggle() {}}},
    transportDurationEstimate: {classList: {toggle() {}}},
    frameworkAdvancedSummary: {classList: {toggle() {}}}, transportWarmupFrames: {},
  };
  const context = vm.createContext({
    $: id => elements[id],
    TRANSPORT_MODE: 'transport_latency',
    isGpuSelection: () => gpu,
    isMultiCameraTransport: () => multiCamera,
    STREAM_PROFILE_INPUTS: [profileRate],
    state: {
      transportCameraPlan: {cameras: [
        {streams: ['depth'], arguments: {depth_fps: 15}},
        {streams: {points: null}, arguments: {depth_fps: 5}},
      ]},
    },
  });
  const durationPattern = source.match(/^const DURATION_PATTERN = .*;$/m)[0];
  vm.runInContext(durationPattern, context);
  vm.runInContext(source.slice(source.indexOf('function formatSamplingDuration('),
    source.indexOf('function samplingProgress(')), context);
  vm.runInContext(source.slice(source.indexOf('function frameworkDurationValue('),
    source.indexOf('function updateModeControls(')), context);
  assert.equal(context.frameworkDurationValue('transport_latency'), '');
  assert.equal(context.transportDurationSeconds(), 60);
  elements.duration.value = '15';
  assert.equal(context.frameworkDurationValue('transport_latency'), '15m');
  assert.equal(context.frameworkDurationValue('performance'), '15');
  context.updateTransportTiming();
  assert.equal(elements.transportDurationNote.textContent, '');
  assert.equal(elements.transportDurationEstimate.textContent, '预计耗时约 15 分钟 16 秒');
  context.setFrameworkDuration('1H', 'transport_latency');
  assert.equal(elements.duration.value, '1');
  assert.equal(elements.durationUnit.value, 'h');
  assert.equal(context.transportDurationSeconds(), 3600);
  context.updateTransportTiming();
  assert.equal(elements.transportDurationEstimate.textContent, '预计耗时约 1 小时 16 秒');
  elements.duration.value = '2';
  assert.equal(context.validGpuDuration(context.transportDurationSeconds()), false);
  context.updateTransportTiming();
  assert.equal(elements.transportDurationEstimate.textContent, '');
  elements.duration.value = '30m';
  assert.equal(context.frameworkDurationValue('transport_latency'), '30m');
  assert.equal(context.transportDurationSeconds(), 1800);

  context.setFrameworkDuration('10', 'transport_latency');
  context.updateTransportTiming();
  assert.equal(elements.transportDurationEstimate.textContent, '预计耗时约 26 秒');
  elements.transportWarmupFrames.value = '0';
  context.updateTransportTiming();
  assert.equal(elements.transportDurationEstimate.textContent, '预计耗时约 25 秒');
  elements.transportWarmupFrames.value = '30';
  profileRate.value = '10';
  context.updateTransportTiming();
  assert.equal(elements.transportDurationEstimate.textContent, '预计耗时约 28 秒');
  multiCamera = true;
  context.updateTransportTiming();
  assert.equal(elements.transportDurationEstimate.textContent, '预计耗时约 31 秒');
  gpu = false;
  context.updateTransportTiming();
  assert.equal(elements.transportDurationEstimate.textContent, '预计耗时约 31 秒');
});

test('transport logs preserve the user’s choice through completion and failure', () => {
  const logs = {dataset: {}, open: true};
  const context = vm.createContext({$: () => logs});
  vm.runInContext(source.slice(source.indexOf('function updateMonitorLogs('),
    source.indexOf('function renderPerformance(')), context);
  const run = {run_id: 'run', status: 'running'};
  context.updateMonitorLogs(run, true);
  assert.equal(logs.open, false);
  logs.open = true;
  context.updateMonitorLogs(run, true);
  assert.equal(logs.open, true);
  logs.open = false;
  context.updateMonitorLogs({...run, status: 'passed'}, true);
  assert.equal(logs.open, false);
  const failed = {...run, status: 'failed'};
  context.updateMonitorLogs(failed, true);
  assert.equal(logs.open, false);
  logs.open = true;
  context.updateMonitorLogs(failed, true);
  assert.equal(logs.open, true);
  context.updateMonitorLogs({...run, run_id: 'next'}, true);
  assert.equal(logs.open, false);
  context.updateMonitorLogs(run, false);
  logs.open = false;
  context.updateMonitorLogs(failed, false);
  assert.equal(logs.open, true);
});

test('transport progress becomes the final result without replacing the status bar', async () => {
  const classes = new Set(['is-hidden']);
  const panel = {
    dataset: {}, setAttribute() {},
    classList: {add: value => classes.add(value), remove: value => classes.delete(value)},
  };
  const elements = {runResultSummary: panel, runResultMark: {}, runResultTitle: {},
    runResultTiming: {}, viewCurrentReport: {dataset: {}},
    compareCurrentTransport: {classList: {toggle: (name, hidden) => { elements.compareHidden = hidden; }}}};
  let reply;
  let requests = 0;
  const context = vm.createContext({
    $: id => elements[id],
    state: {},
    STATUS_LABELS: {running: '运行中'},
    TERMINAL_RUN_STATUSES: new Set(['passed', 'failed']),
    ACTIVE_RUN_STATUSES: new Set(['running']),
    TRANSPORT_MODE: 'transport_latency',
    api: () => { requests += 1; return new Promise(resolve => { reply = resolve; }); },
  });
  vm.runInContext(source.slice(source.indexOf('function displayResultValue('),
    source.indexOf('function gpuPhaseLabel(')), context);

  const running = {run_id: 'run', mode: 'transport_latency', status: 'running',
    started_at: '2026-12-07T00:00:00Z', performance: {transport: true}};
  context.renderTransportProgress(running.status, '采样 9 秒 / 1 分钟');
  await context.updateResultSummary(running);
  assert.equal(classes.has('is-hidden'), false);
  assert.equal(elements.viewCurrentReport.disabled, true);
  assert.equal(elements.compareHidden, true);
  assert.equal(elements.runResultTiming.textContent, '采样 9 秒 / 1 分钟');

  const passed = {...running, status: 'passed', ended_at: '2026-12-07T00:01:16Z',
    performance: {transport: true, transport_final: true, transport_sampling_seconds: 60}};
  const passUpdate = context.updateResultSummary(passed);
  assert.equal(classes.has('is-hidden'), false);
  assert.equal(elements.runResultTitle.textContent, '测试已通过');
  assert.equal(elements.viewCurrentReport.disabled, false);
  assert.equal(elements.compareHidden, false);
  assert.equal(elements.runResultTiming.textContent, '采样 1 分钟 · 总耗时 1 分钟 16 秒');
  reply({ui_status: {status: 'passed'}});
  await passUpdate;

  const failed = {...passed, run_id: 'next', status: 'failed'};
  const failUpdate = context.updateResultSummary(failed);
  assert.equal(elements.viewCurrentReport.textContent, '查看日志');
  assert.equal(elements.viewCurrentReport.dataset.action, 'logs');
  assert.equal(elements.compareHidden, true);
  reply({results: {result: {status: 'failed', error: '未收到深度帧'}}});
  await failUpdate;
  await context.updateResultSummary({...failed});
  assert.equal(classes.has('run-result-compact'), true);
  assert.equal(classes.has('is-hidden'), false);
  assert.equal(elements.runResultTiming.textContent, '未收到深度帧');
  assert.equal(requests, 2);
});

test('issue stream resumes from the snapshot and ignores duplicate or outdated results', async () => {
  const { followIssue } = await import('../issue-workspace/workflow.js');
  const shown = [], reads = [], stream = {close() { this.closed = true; }};
  let url;
  const monitor = followIssue('/api/issues/4', {
    show: issue => shown.push(issue.revision), connection() {}, error() {},
  }, {
    read: (_url, opts) => new Promise(resolve => reads.push({resolve, signal: opts.signal})),
    openStream: endpoint => { url = endpoint; return stream; },
    later() {}, cancel() {},
  });
  const snapshot = (revision, id) => ({revision, events: [{id}]});
  const settled = () => new Promise(resolve => setImmediate(resolve));
  reads[0].resolve(snapshot(1, 12));
  await settled();
  assert.equal(url, '/api/issues/4/events?after=12');
  stream.onmessage({lastEventId: '12'});
  assert.equal(reads.length, 1);
  stream.onmessage({lastEventId: '13'});
  stream.onmessage({lastEventId: '14'});
  assert.equal(reads.length, 2);
  monitor.accept(snapshot(4,15));
  reads[1].resolve(snapshot(2,13));
  await settled();
  assert.deepEqual(shown, [1,4]);
  assert.equal(reads.length, 3);
  monitor.close();
  reads[2].resolve(snapshot(5,16));
  await settled();
  assert.equal(stream.closed, true);
  assert.equal(reads[2].signal.aborted, true);
  assert.deepEqual(shown, [1,4]);
});

test('board previews find older open issues omitted from the first queue page', async () => {
  const { boardPage } = await import('../issue-workspace/workflow.js');
  const first = {
    entries: Array.from({length: 30}, (_, i) => ({id: 40 - i, status: 'completed', revision: 1})),
    counts: {completed: 39, review: 1, waiting: 1, failed: 0},
    next_before: 11,
  };
  const rows = {review: [{id: 1, status: 'review', revision: 1}], waiting: [{id: 40, status: 'waiting', revision: 2}]};
  const fetched = [];
  const board = await boardPage(first, async status => {
    fetched.push(status);
    return {entries: rows[status]};
  });
  assert.deepEqual(fetched.sort(), ['review', 'waiting']);
  assert.deepEqual(board.entries.at(-1), rows.review[0]);
  assert.deepEqual(board.entries[0], rows.waiting[0]);
  assert.equal(new Set(board.entries.map(issue => issue.id)).size, board.entries.length);
  const small = {entries: rows.review, counts: {review: 1}, next_before: null};
  assert.equal(await boardPage(small, () => assert.fail('Small queues need a single read')), small);
});
