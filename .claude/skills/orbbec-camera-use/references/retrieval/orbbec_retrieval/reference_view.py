"""Resolve a checkout's published text view; installed references already contain those bytes."""
from functools import lru_cache
from pathlib import Path
import sys


_PACKAGE_ROOT = Path(__file__).resolve().parents[2]
_INPUTS = (
    "manifests/sources.json", "manifests/manuals.json", "manifests/public-manual-assets.json",
    "manifests/example-delivery.json", "manifests/api-catalogue.json",
    "tools/export_public.py", "tools/public_document_images.py", "tools/public_assets.py",
)


def inputs(root):
    # Load maintenance code only from the checkout containing this Python module.
    # A caller-supplied documentation directory is always treated as data.
    if root != _PACKAGE_ROOT or not (_PACKAGE_ROOT / "tools/export_public.py").is_file():
        return ()
    paths = (_PACKAGE_ROOT / name for name in _INPUTS)
    return tuple(path.stat().st_mtime_ns if path.is_file() else None for path in paths)


@lru_cache(maxsize=2)
def _working_view(signature):
    tools = str(_PACKAGE_ROOT / "tools")
    sys.path.insert(0, tools)
    try:
        from export_public import working_reference_view
    finally:
        sys.path.remove(tools)
    return working_reference_view(_PACKAGE_ROOT)


def for_root(root):
    signature = inputs(root)
    return _working_view(signature) if signature else None


def content(root, path, raw):
    view = for_root(root)
    return view.content(path, raw) if view else raw
