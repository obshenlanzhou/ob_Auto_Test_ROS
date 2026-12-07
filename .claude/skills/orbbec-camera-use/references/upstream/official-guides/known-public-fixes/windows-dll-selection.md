# Windows DLL selection notes

Source: [Microsoft DLL search order](https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order), reviewed 2026-11-13. Paraphrased guidance, not a full page snapshot.

Under the standard unpackaged-application search order, the application directory precedes the system directory. Earlier factors include redirection, API sets, side-by-side manifests, loaded modules and Known DLLs. Alternate loading flags and directory APIs can change this order. A dependency may be searched by module name even when its parent library was loaded by a full path.

Therefore an installed runtime version alone cannot establish which DLL a camera process loaded. Inspect that process's module paths and versions, and isolate a confirmed application-local conflict in a reversible project copy. See [platform installation](../../../knowledge/tasks/platform-installation.md). This is not a blanket instruction to remove local DLLs or change system loader configuration.
