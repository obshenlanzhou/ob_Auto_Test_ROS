"""Resolve shipped or SHA-256-pinned optional assets for the slim candidate."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from time import monotonic
from urllib.error import URLError
from urllib.parse import quote, urlsplit
from urllib.request import urlopen

from .core import RetrievalError
from .datacache import default_index_dir


def _match(path, item):
    try:
        if path.stat().st_size != item["bytes"]:
            return False
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            while block := stream.read(1024 * 1024):
                digest.update(block)
            return digest.hexdigest() == item["sha256"]
    except OSError:
        return False


def _asset_record(root, name):
    manifest = root / "manifests" / "package-assets.json"
    try:
        return json.loads(manifest.read_text(encoding="utf-8"))["assets"][name]
    except (KeyError, OSError, ValueError) as exc:
        raise RetrievalError("asset_unknown", f"No registered asset for {name}") from exc


def _verify_location(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise RetrievalError("invalid_asset", "Asset resolves outside references")
    return path


def _base_url():
    address = os.environ.get("ORBBEC_ASSET_BASE_URL", "").rstrip("/")
    if not address:
        return None
    try:
        url = urlsplit(address)
    except ValueError as exc:
        raise RetrievalError("invalid_asset_source", "Invalid asset base URL") from exc
    if not url.hostname or url.username or url.password or url.query or url.fragment:
        raise RetrievalError("invalid_asset_source", "Invalid asset base URL")
    if url.scheme == "https" or url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"}:
        return address
    raise RetrievalError("invalid_asset_source", "Asset base URL must use HTTPS")


def _download(url, output, item):
    digest = hashlib.sha256()
    count = 0
    deadline = monotonic() + 60
    with urlopen(url, timeout=12) as response, output.open("wb") as stream:
        if urlsplit(url).scheme == "https" and urlsplit(response.geturl()).scheme != "https":
            raise ValueError("Insecure redirect")
        while block := response.read1(1024 * 1024):
            if monotonic() > deadline:
                raise TimeoutError("The original PDF download exceeded 60 seconds")
            count += len(block)
            if count > item["bytes"]:
                raise ValueError("Download exceeds registered size")
            stream.write(block)
            digest.update(block)
    if count != item["bytes"] or digest.hexdigest() != item["sha256"]:
        raise ValueError("Downloaded bytes do not match the registered version")


def resolve(root, name, *, official_only=False):
    root = Path(root).resolve()
    item = _asset_record(root, name)
    if official_only and (not item["remote"] or not item.get("official_url")):
        raise RetrievalError("asset_unavailable", f"No official download is registered for {name}")
    local_path = _verify_location(root, name)
    if not official_only and _match(local_path, item):
        return local_path
    if not official_only and local_path.exists():
        raise RetrievalError("source_changed", f"Bundled asset does not match the registered bytes: {name}")
    if not item["remote"]:
        raise RetrievalError("asset_unavailable", f"Bundled asset is missing: {name}")

    digest = item["sha256"]
    if re.fullmatch("[0-9a-f]{64}", digest) is None:
        raise RetrievalError("invalid_asset", "Invalid asset SHA-256")
    cache = default_index_dir(root).parent.parent / "assets" / digest[:2] / digest
    if _match(cache, item):
        return cache
    base = None if official_only else _base_url()
    urls = [f"{base}/{digest}"] if base else []
    if item.get("official_url"):
        official_url = quote(item["official_url"], safe=":/%?=&+")
        if urlsplit(official_url).scheme == "https":
            urls.append(official_url)

    failures = []
    for url in urls:
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=cache.parent) as directory:
                staged = Path(directory) / "download"
                _download(url, staged, item)
                staged.replace(cache)
            return cache
        except (OSError, URLError, ValueError) as exc:
            failures.append(str(exc))
    detail = "; ".join(failures) if failures else "No URL configured for the registered original"
    raise RetrievalError("asset_unavailable", f"{name}: {detail}")


def copy_asset(root, name, output):
    source = resolve(root, name)
    output = Path(output)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as directory:
            staged = Path(directory) / "asset"
            shutil.copyfile(source, staged)
            staged.replace(output)
    except OSError as exc:
        raise RetrievalError("output_write_failed", f"Unable to save asset to {output}: {exc}") from exc
    return {"asset": name, "output": str(output)}
