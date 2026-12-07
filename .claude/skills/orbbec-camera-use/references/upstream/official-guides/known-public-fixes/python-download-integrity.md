# Python package download and integrity checks

Paraphrased primary-source notes, checked 2026-11-13 against pip documentation v26.3. These describe tools, not a completed installation or a diagnosis of any particular network failure. Check the installed pip version before use.

- [Secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/): `--require-hashes` checks requirements against supplied hashes. All direct and transitive requirements must be pinned and hashed; distinct distribution archives may need distinct allowed hashes. A newly calculated hash alone does not establish the archive's origin.
- [Caching](https://pip.pypa.io/en/stable/topics/caching/): `--no-cache-dir` disables caching for that invocation. Routine disabling can increase downloads and build work. `pip cache remove` removes matching wheel-cache entries, not HTTP-cache entries; purging the whole cache has a wider scope. The task guide uses one isolated download rather than clearing shared caches.
- [pip download](https://pip.pypa.io/en/stable/cli/pip_download/): collects distributions instead of installing them. `--no-deps` omits dependency downloads; `--only-binary=:all:` rejects source distributions. Neither option establishes a complete installed environment. Offline installation still needs the full target-specific dependency set.

Task-specific recovery, expected-versus-received hashes and artifact identity are described in the [platform guide](../../../knowledge/tasks/platform-installation.md#下载失败与哈希不匹配). No package was installed or imported while preparing this note.
