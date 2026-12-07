"""Private one-call worker in the pinned nanobot venv. Receives JSON only on stdin."""

from __future__ import annotations

import asyncio
import ctypes
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import signal
import sys


class ModelFailure(Exception):
    def __init__(self, code: int):
        self.code = code


def protect_parent_lifetime(parent_pid: int) -> None:
    if sys.platform.startswith("linux"):
        # Arrange cleanup even if the long-lived queue worker is killed mid-request.
        if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent_pid:
            raise RuntimeError("worker parent unavailable")


def search_docs(query: str, cache_home: str) -> list[dict]:
    import hashlib

    skill = Path(__file__).resolve().parents[4] / ".claude/skills/orbbec-camera-use"
    root = skill / "references"
    sys.path.insert(0, str(root / "retrieval"))
    from orbbec_retrieval.core import search_with_auto_index

    # Same local read-only corpus and index as the existing WALL-E documentation MCP.
    digest = hashlib.sha256(os.fsencode(skill.resolve())).hexdigest()[:16]
    index = Path(cache_home) / "orbbec-auto-test/skills" / f"orbbec-camera-use-{digest}"
    hits = search_with_auto_index(root, index, query, source_id="knowledge", limit=3,
                                  excerpt_chars=900, max_chars=2700)["results"]
    return [{"source": f"{hit['provenance']['path']}#{hit['id']}", "excerpt": hit["excerpt"]} for hit in hits]


async def model_call(payload: dict) -> str:
    from nanobot.config.schema import Config
    from nanobot.providers.factory import build_provider_snapshot

    # Only the provider layer is instantiated: no agents, channels, registries, MCP or plugins.
    snapshot = build_provider_snapshot(Config.model_validate(payload["settings"]))
    try:
        limit = min(snapshot.generation.max_tokens, 8000) if snapshot.generation else 4096
        result = await snapshot.provider.chat(messages=payload["messages"], model=snapshot.model,
                                              tools=None, max_tokens=limit, temperature=0.2)
        if result.finish_reason == "length":
            raise ModelFailure(10)
        if result.tool_calls:
            raise ModelFailure(11)
        if result.finish_reason == "error":
            if result.error_status_code in (401, 403):
                raise ModelFailure(12)
            if result.error_status_code == 429 or result.error_kind == "rate_limit":
                raise ModelFailure(13)
            if result.error_kind == "timeout":
                raise ModelFailure(14)
            raise ModelFailure(15)
        if result.finish_reason not in ("stop", "end_turn") or not isinstance(result.content, str):
            raise ModelFailure(16)
        if not 0 < len(result.content) <= 20000:
            raise ModelFailure(16)
        return result.content
    finally:
        await snapshot.provider.aclose()


def main() -> None:
    protect_parent_lifetime(int(sys.argv[1]))
    request = json.load(sys.stdin)
    with redirect_stdout(sys.stderr):
        if request["operation"] == "model":
            result = asyncio.run(model_call(request))
        elif request["operation"] == "search":
            result = search_docs(request["query"], request["cache_home"])
        else:
            raise ValueError("unknown operation")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except ModelFailure as failure:
        sys.exit(failure.code)
    except Exception:
        # Provider exceptions may include request bodies or credentials.
        sys.exit(1)
