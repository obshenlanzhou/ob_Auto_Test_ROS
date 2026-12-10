"""Recognize repository-tool how-to questions before starting a model turn."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any


_TOOL_ALIASES = {
    "framework/transport_latency": ("传输延迟", "传输延迟测试", "单版本传输延迟测试"),
    "framework/performance": ("性能压测", "性能测试", "框架性能压测", "自动化框架性能压测"),
    "framework/restart": ("重启测试", "框架重启测试", "launch重启测试", "框架launch重启测试"),
    "export_load_stress_test": ("sdk参数导入导出压测", "参数导入导出压测"),
    "firmware_update_stress_test": ("固件升级压测",),
    "image_receive_stats_test": ("图像接收统计", "图像接收统计测试"),
    "launch_param_load_stress": ("launch参数加载压测", "参数加载压测"),
    "launch_restart_stream_check": ("launch重启出流检查", "重启出流检查"),
    "preset_upgrade_stress_test": ("preset升级压测",),
    "stream_toggle_stress_test": ("开关流压测", "开关流测试", "开关流"),
}
_TOOL_TOPICS = {name: topic for topic, aliases in _TOOL_ALIASES.items() for name in (topic, *aliases)}
_MODES = {
    **dict.fromkeys(("webui", "ui", "网页界面", "网页", "页面", "网页版", "图形界面"), "web_ui"),
    **dict.fromkeys(("命令行", "cli", "终端"), "cli"),
}
_TOOL_NAME = "|".join(map(re.escape, _TOOL_TOPICS))
_MODE_NAME = "|".join(map(re.escape, sorted(_MODES, key=len, reverse=True)))
_HOW = r"(?:怎么|怎样|如何)"
_VERB = r"(?:使用|运行|配置|启动|操作|用|跑)"
_DIRECT_USAGE = re.compile(
    rf"(?:{_HOW}(?P<before>{_VERB})?(?P<leading>{_TOOL_NAME})"
    rf"|(?P<trailing>{_TOOL_NAME}){_HOW}(?P<after>{_VERB})?)"
)
_MODE_MODIFIER = re.compile(rf"(?:在(?:本机)?|通过(?:本机)?|使用|用)({_MODE_NAME})(?:上|里|中|来)?")
_MODE_FOLLOWUP = re.compile(rf"(?:(?:我)?(?:想要|想|要|准备)?(?:使用|用))?({_MODE_NAME})")
_ROS_MODIFIER = re.compile(r"(?:在)?ros([12])(?:环境下|环境中|的|下|上)?")


def _phrases(text: str) -> list[str]:
    normalized = "".join(text.casefold().split()).removeprefix("请问").lstrip("，,:：")
    return [part for part in re.split(r"[。？?!！，,；;]+", normalized) if part]


def _explicit_usage(question: str) -> tuple[str, str | None, str | None] | None:
    phrases = _phrases(question)
    if not phrases:
        return None
    phrase, *followups = phrases
    modes = {_MODES[name] for name in _MODE_MODIFIER.findall(phrase)}
    for followup in followups:
        match = _MODE_FOLLOWUP.fullmatch(followup)
        if match is None:
            return None
        modes.add(_MODES[match[1]])

    versions = set(_ROS_MODIFIER.findall(phrase))
    if len(modes) > 1 or len(versions) > 1:
        return None
    subject = _MODE_MODIFIER.sub("", _ROS_MODIFIER.sub("", phrase))
    match = _DIRECT_USAGE.fullmatch(subject)
    if match is None or not (match["before"] or match["after"] or modes):
        return None
    return _TOOL_TOPICS[match["leading"] or match["trailing"]], next(iter(modes), None), next(iter(versions), None)


def usage_followup_mode(question: str) -> str | None:
    phrases = _phrases(question)
    match = _MODE_FOLLOWUP.fullmatch(phrases[0]) if len(phrases) == 1 else None
    return _MODES[match[1]] if match else None


def usage_request(
    question: str, history: Sequence[Mapping[str, Any]],
) -> tuple[str, str | None, str | None] | None:
    """Return the topic, interface and ROS version for an explicit usage question.

    History must be the public projection of this session, in chronological order.
    A topic is inherited only through consecutive interface follow-ups.
    """
    direct = _explicit_usage(question)
    if direct is not None:
        return direct
    mode = usage_followup_mode(question)
    if mode is None:
        return None

    for entry in reversed(history):
        if entry.get("role") != "user":
            continue
        previous = entry.get("content")
        if not isinstance(previous, str):
            return None
        if context := _explicit_usage(previous):
            return context[0], mode, context[2]
        if usage_followup_mode(previous) is None:
            return None
    return None
