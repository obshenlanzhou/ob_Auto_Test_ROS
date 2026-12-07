"""Per-user, per-installation default index location.

An installed Skill may live on a read-only medium, so the default index cannot be
written next to ``run.py``. The default is instead one directory in the current
user's cache, isolated by a stable hash of the normalized documentation root
(``Path(root).resolve()``). An explicit ``--index`` is never routed here.

Everything in this module is pure computation: it never creates directories and
performs no I/O beyond resolving the root path. Cache directories are created
only inside the existing index lock when a search/build actually writes.

Base directory (standard library only, no platform package):

* Windows (``os.name == 'nt'``): an absolute ``%LOCALAPPDATA%``; otherwise
  ``%USERPROFILE%\\AppData\\Local``; otherwise ``~\\AppData\\Local``.
* macOS (``sys.platform == 'darwin'``): ``~/Library/Caches``.
* other (Linux/Unix): an absolute ``$XDG_CACHE_HOME``; relative or unset means
  ``~/.cache``.

The path layout is ``<base>/orbbec-camera-docs/index/<root hash>`` where the hash
is the first 32 hex characters of SHA-256 over the resolved root's POSIX form.
Different installations therefore never share an index, and the same normalized
root always maps to the same directory.
"""
from __future__ import annotations

import hashlib
import ntpath
import os
import sys
from pathlib import Path

APP_DIR = "orbbec-camera-docs"
ROOT_HASH_CHARS = 32


def _absolute(env, name: str, *, windows: bool = False) -> str | None:
    value = env.get(name)
    if not value:
        return None
    # Windows drive/UNC semantics must also hold when platform selection is
    # exercised on another host. A drive-relative value is not an absolute base.
    absolute = (ntpath.isabs(value) and bool(ntpath.splitdrive(value)[0])
                if windows else os.path.isabs(value))
    return value if absolute else None


def cache_base(env=None, *, platform: str | None = None, os_name: str | None = None,
               home: str | os.PathLike | None = None) -> Path:
    """Return the platform cache base. ``platform``/``os_name``/``home`` exist for tests only."""
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    os_name = os.name if os_name is None else os_name
    home_path = Path(home) if home is not None else Path.home()
    if os_name == "nt":
        local_app_data = _absolute(env, "LOCALAPPDATA", windows=True)
        if local_app_data:
            return Path(local_app_data)
        profile = _absolute(env, "USERPROFILE", windows=True)
        if profile:
            return Path(profile) / "AppData" / "Local"
        return home_path / "AppData" / "Local"
    if platform == "darwin":
        return home_path / "Library" / "Caches"
    return Path(_absolute(env, "XDG_CACHE_HOME") or str(home_path / ".cache"))


def documentation_root(root: str | Path) -> Path:
    """Accept the installed Skill directory as well as its references directory."""
    root = Path(root).resolve()
    if (root / "knowledge").exists() or (root / "manifests").exists():
        return root
    references = root / "references"
    if ((root / "SKILL.md").is_file() and (references / "knowledge").is_dir()
            and (references / "manifests/sources.json").is_file()):
        return references.resolve()
    return root


def root_key(root: str | os.PathLike) -> str:
    """Stable key for the normalized root (first 32 hex chars of its SHA-256)."""
    canonical = Path(root).resolve().as_posix()
    return hashlib.sha256(canonical.encode("utf-8", "surrogatepass")).hexdigest()[:ROOT_HASH_CHARS]


def default_index_dir(root: str | os.PathLike, env=None) -> Path:
    """Default index directory for this root (pure path computation, no creation)."""
    return cache_base(env) / APP_DIR / "index" / root_key(root)
