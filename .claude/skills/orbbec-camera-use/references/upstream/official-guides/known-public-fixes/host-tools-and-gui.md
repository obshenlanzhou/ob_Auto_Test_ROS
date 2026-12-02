# Host tools, shared Python modules and Windows GUI diagnosis

Reviewed 2026-11-13. These are bounded paraphrases of public documentation, not a complete mirror or a claim of native execution.

- [auditwheel requirements](https://github.com/pypa/auditwheel#requirements): Linux wheel repair depends on an external patchelf executable. Check the requirements of the selected auditwheel version and the executable visible to the build shell.
- [OpenCV wheel installation](https://github.com/opencv/opencv-python#installation-and-usage): the four desktop/headless and main/contrib distributions share cv2. Select one distribution appropriate for the application; matching version numbers do not eliminate shared-file ownership.
- [Windows App Control event definitions](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/operations/event-id-explanations): CodeIntegrity Operational contains executable/DLL/driver events. 3077 is enforced blocking, 3076 is an audit-mode event, and 3089 provides correlated signature details. 3033 alone does not identify a specific App Control policy.
- [WSL GUI applications](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps): GUI integration uses WSL2 and the Windows desktop with the applicable OS and graphics prerequisites. This page does not establish a universal cause for noninteractive-session failures; the task guide describes checks for that particular condition.

The [Python build guide](../../../knowledge/tasks/python-build.md) and [platform guide](../../../knowledge/tasks/platform-installation.md) contain the relevant workflows. The [Viewer file-picker route](../../../knowledge/tasks/environment.md) is grounded separately in the fixed SDK README, which is already included locally.
