# Windows WMF first-image startup / 首图就绪与有界重建

Use this route for Windows native SDK streaming when the **actual loaded SDK and WMF backend** match the conditions below. Keep the requested streams, profiles and customer application. Enumeration, an empty WMF callback, or a successful `start()` alone does not establish image delivery. Start with [capture](capture.md) and preserve the first failure and actual library identity; USB/network/trigger problems need their own evidence.

## Source behavior and delivered candidates

The original [WMF implementation](../../upstream/OrbbecSDK_v2/src/platform/usb/uvc/WmfUvcDevicePort.cpp) sets `hasStarted` before checking `sample` and copying its image. Its first-image wait timeout logs a warning, while `startStream` already has one exception-triggered source/reader rebuild. The checked v2.10.6 release source and the pinned main commit have identical bytes for this file. This describes that implementation, not a diagnosis of every missing-frame incident.

The local [patch catalogue](../../manifests/wmf-compatibility-patches.json) supplies exact source commits and SHA256 values for each patch, input file and output file. These are maintained **source compatibility candidates**, not an official fixed SDK release or prebuilt DLL. Their application/reversal was checked against the exact source bytes; Windows compilation, binary deployment and current camera acceptance remain pending. Preserve the included [license](../patches/windows-wmf/LICENSE.txt).

| SDK source | Required starting commit | Candidate and order |
| --- | --- | --- |
| 2.10.6 | `575347ca742d219ef61b1e214e97043f17f48d23` | [wmf-first-image-2.10.6](../patches/windows-wmf/wmf-first-image-2.10.6.patch) |
| 2.9.3 | `2f6561c28255d805b34aa00a690199ce40e96c81` | [wmf-first-image-2.9.3](../patches/windows-wmf/wmf-first-image-2.9.3.patch), then optionally [wmf-rebuild-delay-2.9.3](../patches/windows-wmf/wmf-rebuild-delay-2.9.3.patch) for the explicitly selected rebuild-delay variant |

The first-image patch signals readiness after a nonempty image was copied and its number/system/steady timestamps assigned. It still wakes the waiter on failed `HRESULT`, and makes the initial image timeout an exception so the existing bounded retry can act. It does not require timestamps to be nonzero, certify pixel correctness or guarantee physical data delivery. The 2.9.3 delay variant changes **only failed-start reader rebuilding** from 20ms to 500ms; it is not a larger image timeout or a delay on every normal start. Its required input is the first-image-patched file. Applying the delay patch alone can match text but does not produce this declared combination.

As checked on 2026-11-12, GitHub's latest release was [v2.10.6](https://github.com/orbbec/OrbbecSDK_v2/releases/tag/v2.10.6); the examined source still has the behavior above. Do not label an unexamined newer release fixed, or treat release metadata as binary execution evidence.

## Apply to an isolated, exact SDK source

Obtain the **complete official SDK source** and its required assets. The reference bundle is curated documentation, not a buildable SDK checkout. For offline work, prepare this source and the matching Windows toolchain beforehand. Keep the customer's existing SDK installation and project intact while creating the candidate.

The following PowerShell example selects 2.10.6. Set absolute paths to the installed `references` directory and a new, empty SDK checkout location. Git's repository-local LF policy is intentional: the catalogue hashes the original LF bytes.

```powershell
$ObReferences = 'C:/work/orbbec-camera-use/references'
$ObSdkDir = 'C:/work/orbbec-sdk-wmf-candidate'
$ObPatchId = 'wmf-first-image-2.10.6'
$ObCatalog = Get-Content -LiteralPath "$ObReferences/manifests/wmf-compatibility-patches.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$ObMatches = @($ObCatalog.patches | Where-Object { $_.id -eq $ObPatchId })
if ($ObMatches.Count -ne 1) { throw 'Select one declared patch' }
$ObEntry = $ObMatches[0]
git clone --config core.autocrlf=false https://github.com/orbbec/OrbbecSDK_v2.git "$ObSdkDir"
if ($LASTEXITCODE -ne 0) { throw 'Source clone failed' }
git -C "$ObSdkDir" checkout --detach $ObEntry.source_commit
if ($LASTEXITCODE -ne 0) { throw 'Exact source checkout failed' }
```

For the 2.9.3 combination, select its first-image entry before cloning. After applying it, select the delay entry only if that variant is required; repeat the checks below **without cloning or resetting the modified checkout**. The second patch's `input_sha256` is the first patch's `output_sha256`. Never force a mismatch or normalize/edit source bytes merely to make the check pass.

```powershell
$ObCommit = git -C "$ObSdkDir" rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $ObCommit -ne $ObEntry.source_commit) { throw 'Source commit mismatch' }
$ObPatchFile = Join-Path $ObReferences $ObEntry.path
$ObTargetFile = Join-Path $ObSdkDir $ObEntry.target
if ((Get-FileHash -LiteralPath $ObPatchFile -Algorithm SHA256).Hash -ne $ObEntry.sha256) { throw 'Patch hash mismatch' }
if ((Get-FileHash -LiteralPath $ObTargetFile -Algorithm SHA256).Hash -ne $ObEntry.input_sha256) { throw 'Source byte mismatch or prerequisite missing' }
git -C "$ObSdkDir" apply --check "$ObPatchFile"
if ($LASTEXITCODE -ne 0) { throw 'Patch check failed' }
git -C "$ObSdkDir" apply "$ObPatchFile"
if ($LASTEXITCODE -ne 0) { throw 'Patch application failed' }
if ((Get-FileHash -LiteralPath $ObTargetFile -Algorithm SHA256).Hash -ne $ObEntry.output_sha256) { throw 'Patched source mismatch' }
```

Preserve the source commit, selected patch IDs, original/modified hashes and application log. Unexpected other modifications require separate review. Rollback a candidate in reverse patch order only when its current file hash matches the declared output; `git apply --reverse --check` precedes `git apply --reverse`, and the resulting hash must match the declared input. Do not reset or overwrite customer changes.

## Build and deploy the matching application

Follow the [official build guide](../../upstream/OrbbecSDK_v2/docs/tutorial/building_orbbec_sdk.md) and [platform/toolchain selection](platform-installation.md). A Windows x64 example with Visual Studio 2022 requires CMake 3.21+, the selected Windows SDK and the installed v141 toolset. This is a source-derived build route, not a recorded successful Windows build of this candidate:

```powershell
cmake -S "$ObSdkDir" -B "$ObSdkDir/build-wmf" -G 'Visual Studio 17 2022' -A x64 -T 'v141,host=x64' -DOB_BUILD_EXAMPLES=OFF -DOB_BUILD_TOOLS=OFF -DOB_BUILD_TESTS=OFF -DOB_BUILD_DOCS=OFF -DOB_INSTALL_EXAMPLES_SOURCE=OFF "-DCMAKE_INSTALL_PREFIX=$ObSdkDir/install-wmf"
if ($LASTEXITCODE -ne 0) { throw 'SDK configure failed' }
cmake --build "$ObSdkDir/build-wmf" --config Release --target install
if ($LASTEXITCODE -ne 0) { throw 'SDK build/install failed' }
```

Use a fresh build directory, retain required extension/runtime libraries and license notices, and record build/install output hashes. Configure the [C++ customer project](../workflows/cpp.md) against that install's headers, import library and runtime as one versioned set. For [Python](python-build.md), match the wrapper's actual SDK baseline, interpreter ABI and architecture; do not copy a 2.10.6 DLL into an arbitrary 2.9.3 wheel and infer compatibility. This guide supplies source patches, not every wrapper's binary distribution.

Keep deployment local to the candidate application. Inspect the **running application's loaded module path and hash** after it initializes the SDK; an SDK version string alone can be unchanged by a local patch. PowerShell process-module inspection or an existing debugger can provide the loaded path; if access is denied or the module has not loaded, that check remains incomplete. Compare that file with the candidate output. Preserve the previous application bundle for rollback; do not replace global SDK/Viewer installations or unrelated processes.

## Accept the requested result

After construction and when device execution is authorized, use the original customer task and [independent data checks](../data-validation.md). Require every requested stream/profile, real nonempty payloads, valid layout/data semantics, proper close and the prescribed same-object/new-process reopen repetitions. Record failed `HRESULT`, empty callbacks, retry count, elapsed startup and any retained error; a second failure remains failure. A saved image or a single successful reopen cannot replace the original task's result.

This patch does not repair PLY serialization, change Python runtime behavior, establish Windows 10 equivalence from Windows 11, or remove unknown device/USB causes. Keep each observed failure and required repair separate. If the candidate cannot build, deploy or meet the task, preserve the evidence and leave the task incomplete.
