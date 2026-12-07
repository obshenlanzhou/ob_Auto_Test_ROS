# LeRobot / DirectShow startup and recovery

Use this route when the customer's **Windows OpenCV RGB backend** fails during initial graph setup or warmup. Establish the actual loaded backend, device identity and requested profile using the [LeRobot guide](lerobot.md). This route does not configure SDK depth or repair the SDK WMF backend.

## Choose the smallest applicable change

| Requirement | Source adaptation |
|---|---|
| Reject unsuccessful retrieval even when a buffer exists | The separate read-status patch in the LeRobot guide |
| Avoid unnecessary FPS/unspecified FOURCC reconfiguration | The separate two-comparison OpenCV patch |
| Submit explicit dimensions and requested FPS before the first DirectShow graph, retain request semantics, and bound first-frame acceptance across a cleanup retry | The **paired source candidate** below |

The paired candidate is an alternative to those smaller patches, not another patch to stack on top. Its LeRobot change already includes strict `grab`/`retrieve` status and reset-before-each-attempt. Its OpenCV change includes rounded FPS comparison but **does not include the unspecified-FOURCC guard** from the two-comparison patch. Combining changes requires a new reviewed candidate and separate validation. A result for one combination or camera must not be attributed to another.

## Exact source pair

Machine-readable hashes and application conditions are in [the candidate manifest](../../manifests/lerobot-dshow-startup.json).

- LeRobot v0.6.1, commit `7e241bd630a3719a56157a497ce5d08f244784f1`: apply [the complete backend diff](../patches/lerobot-opencv/lerobot-0.6.1-dshow-startup.patch) to `src/lerobot/cameras/opencv/camera_opencv.py`.
- OpenCV 4.13.0: apply [the initial graph diff](../patches/lerobot-opencv/opencv-4.13.0-initial-dshow.patch) to `modules/videoio/src/cap_dshow.cpp`. The original implementation and hashes are described in [the source notes](../../upstream/official-guides/known-public-fixes/opencv-dshow.md).

An alternative [complete backend diff retaining the original warmup API](../patches/lerobot-opencv/lerobot-0.6.1-dshow-initial.patch) uses the same OpenCV initial-graph diff. It includes request reset, strict status, initial dimensions/FPS and limited cleanup retry, but **does not add `first_frame_timeout_s`**. Its postimage is separately pinned in the manifest. Choose one complete backend variant; do not apply both or pass the extra keyword to the original-API variant. The initial-graph, cleanup and residual worker conditions below apply to both; the opt-in deadline section applies only to the startup-keyword variant.

Work in separate matching source checkouts. Verify each whole preimage SHA256, run `git apply --check`, apply the corresponding diff, and verify the whole postimage SHA256. Reject a mismatch; patch applicability alone does not establish the required source identity. To withdraw, verify the expected postimage, use `git apply --reverse --check`, reverse it and check the original hash. Do not forcibly overwrite unrelated customer changes.

Build OpenCV and its Python binding for the target architecture, Python ABI and dependency set in an isolated installation. Install the modified LeRobot source in that environment. Record the actual imported Python files, native videoio module paths and hashes, build information and opened backend. A copied Python file cannot change an unmodified native OpenCV implementation. The Skill carries the diffs and reference material; full build sources, native binaries and offline dependency packages must be prepared separately.

## Adapt the customer's camera path

Keep the existing camera factory, keys and data consumer. Preserve the requested configuration, including `None`, separately from observed values. Reset the backend's observed FPS, dimensions and rotation-derived capture dimensions from its configuration **before every connection attempt**, including a normal disconnect/reconnect. Do not change an explicit request to an automatic default after failure.

For explicit `CAP_DSHOW` on Windows with **both capture dimensions supplied**, the candidate passes width, height and an optional requested FPS to the `VideoCapture` constructor. The native change consumes FPS before building the initial graph. Other cases retain the ordinary constructor. FOURCC is still configured afterward: this is not an atomic transaction for every camera property. Validate native support, the negotiated dimensions/format/FPS and actual frames after configuration. Fractional-rate requirements need special review because this backend uses integer FPS setup; rounded configuration equality is not measured-rate equivalence.

The backend checks already-negotiated size and format before repeating size changes. A genuine mode change can still stop and rebuild the graph. Log the internal configuration sequence and stop/start intervals; a delay between two outer `connect()` calls does not establish the interval between internal graph rebuilds.

## Separate startup and steady-state deadlines

The paired backend adds an opt-in keyword to the existing method:

```python
# camera is the instance used by the customer's existing consumer.
# startup_budget_s is a positive finite value chosen for the task.
camera.connect(warmup=True, first_frame_timeout_s=startup_budget_s)
```

This option requires explicit Windows DSHOW and enabled positive warmup. The deadline starts at entry to `connect()` and is shared across both attempts. It controls **acceptance of the first frame**, including rejecting a frame received after the deadline. It does not change `warmup_s` or steady-state `async_read` timeout policy. Leaving it `None` preserves the original warmup timeout behavior. Do not turn one observed startup time into a universal timeout for all cameras.

Native open, configuration, release and thread joins can block. Therefore this keyword is **not a hard upper bound on `connect()` duration**. A customer task that needs a hard service deadline needs process-level supervision and confirmed worker termination, with an explicit resource ownership policy. Starting another capture while the old worker may still own the interface is not recovery.

## Cleanup and limited retry

The candidate retries at most once, only for a warmup `TimeoutError` after cleanup when the actual failed backend was DSHOW, the camera is disconnected, the saved failed read thread is no longer alive, and the remaining first-frame budget permits the 500 ms retry delay. Configuration `RuntimeError`, unsupported profiles, identity failures and other errors are not retried by this mechanism. The 500 ms is this candidate's policy, not a camera specification or a general repair for internal graph transitions.

The two original complete backend diffs have a residual lifecycle condition: they check the failed thread before their **automatic second attempt**, but a later independent `connect()` does not itself reject a surviving worker. Normal disconnect can also clear `self.thread` before its worker exits. For integration requiring later reconnects, apply the separate worker guard below or establish an equivalent reviewed lifecycle policy. The original diffs and their historical postimage hashes remain unchanged.

### Add the read-worker guard for later reconnects

The small [read-worker guard](../patches/lerobot-opencv/lerobot-0.6.1-read-worker-guard.patch) applies after **one** complete LeRobot backend variant above. Its `read_worker_guard` entry in the [manifest](../../manifests/lerobot-dshow-startup.json) lists the two accepted preimages and their distinct resulting hashes. Verify the whole input hash, check and apply the add-on, then verify the corresponding output hash. Applying it directly to the original LeRobot source or stacking the two complete variants is not supported. For withdrawal, reverse the add-on first, verify the complete candidate's postimage, then reverse that complete candidate if requested.

Before the native `VideoCapture` constructor or native threading configuration, the guard rejects a still-alive current worker, failed-connect worker or worker retained during cleanup with `RuntimeError`. Cleanup saves the worker reference before stop, join or release can throw; repeated cleanup with `self.thread=None` preserves that reference. It does not add retries, kill a thread or remove the existing bounded joins. Once the worker has actually exited, this guard permits the ordinary connection path to run; subsequent identity, configuration, first-frame and cleanup checks still apply.

This is for **serialized lifecycle calls on one instance**. The application must keep its existing ownership control around connect/disconnect; the check is not a lock and cannot prevent two concurrent calls or a separate object/process from opening the same interface. A rejected call is a failed recovery attempt, not restored camera service. Do not bypass it with a fresh camera object. If the worker remains stuck, use the service's process supervision and target-specific recovery plan; native release success, a hard deadline and hardware recovery remain separate requirements.

Both variants have isolated checks for live-worker rejection before native calls, normal-disconnect retention, repeated cleanup, release/join exceptions, confirmed worker exit, no-worker startup, and failed-connect retry behavior. Exact patch application, duplicate rejection and reversal are checked separately. These checks do not constitute a Windows build or a camera test.

Repeated rapid reconfiguration can leave a device in a persistent no-frame/control-transfer error state. Preventing unnecessary transitions and recovering an already-faulted device are separate tasks. If bounded software cleanup cannot recover the interface, preserve the error and require the target-specific recovery procedure; do not claim another loop or a new Python object will reset hardware. An internal diagnostic stop-to-setup delay is different from the outer reconnect gap. Do not distribute an experimental delay as a universal timing requirement or infer an ISP/firmware root cause from host USB completion statuses.

After any allowed reconnect, require new frames, actual identity/profile, cleared stale cache, correct error propagation and completed cleanup. A nonempty or all-black buffer is not sufficient evidence of new data, and black pixels alone are not an error.

## Acceptance in the customer's project

Check automatic and explicit requests separately, including rotation-dependent size. Cover new process, normal same-object reconnect, timeout after cleanup, insufficient startup budget, configuration failure and a worker that does not terminate. Validate both the first accepted frame and continued reads in the original consumer. Record retries and failed attempts separately from the successful attempt's first-frame latency. Compare original, modified and withdrawn source/runtime identities; never replace an explicit-mode failure with a default-mode success.

This delivery has source-hash, exact patch/reversal and isolated control-flow checks. It has not been built or executed on the current target Windows installation or camera. Those checks cannot establish native graph behavior, hardware recovery or customer-task equivalence.
