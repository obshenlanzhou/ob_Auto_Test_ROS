"""Fixed client capabilities and their projection into the WALL-E chat stream."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager


CONTROL_PATH = "/api/agent/control"
CLIENT_CONTROL_PATH = "/api/agent/device-control"
CONTROL_FRAGMENT = "wall-e-control"
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
ACTION_LABELS = {
    "system_status": "查看系统状态",
    "camera_devices": "查看 Orbbec USB 相机",
    "camera_service_status": "查看相机服务状态",
    "restart_camera_service": "重启相机服务",
}
_PROPOSAL = re.compile(r"(?:\n|\A)\[\[wall-e-control:([a-z_]{1,32})\]\][ \t]{0,8}(?:\n[ \t]{0,8}){0,2}\Z")
_TAIL_LENGTH = 80
_CONFIRM_ACTION = "请确认是否在已授权的客户机上执行这项操作。"


def control_prompt(actions: dict[str, str]) -> str:
    choices = "、".join(f"{action}（{label}）" for action, label in actions.items())
    return (f"当前浏览器已关联一台客户授权的测试电脑。仅在本轮用户请求设备操作时，解释建议的操作及影响，"
            f"并在回复最后一行单独填写 [[wall-e-control:操作编号]]，编号必须是以下之一：{choices}。"
            "每次仅提议一项，客户确认后才会执行。收到执行结果前请勿声称已执行。普通问题不需要输出操作编号。")


def clean_control_reply(text: str) -> str:
    marker = _PROPOSAL.search(text)
    return (text[:marker.start()].rstrip() or _CONFIRM_ACTION) if marker is not None else text


def _events(events: Iterator[dict], propose: Callable[[str], dict | None]) -> Iterator[dict]:
    tail = ""
    emitted = False
    for event in events:
        if event["type"] == "delta":
            tail += event["text"]
            if len(tail) > _TAIL_LENGTH:
                yield {"type": "delta", "text": tail[:-_TAIL_LENGTH]}
                tail = tail[-_TAIL_LENGTH:]
                emitted = True
            elif not event["text"]:
                yield event
            continue
        marker = _PROPOSAL.search(tail)
        if marker is not None:
            tail = tail[:marker.start()].rstrip()
            proposal = None if event["truncated"] else propose(marker[1])
            if proposal is not None:
                event = {**event, "ssh_proposal": proposal}
            if not tail and not emitted:
                tail = _CONFIRM_ACTION if proposal else "本次回复未生成可执行的客户机操作。"
        if tail:
            yield {"type": "delta", "text": tail}
        yield event


@contextmanager
def control_reply(
    reply: AbstractContextManager[Iterator[dict]], propose: Callable[[str], dict | None],
) -> Iterator[Iterator[dict]]:
    with reply as events:
        yield _events(events, propose)
