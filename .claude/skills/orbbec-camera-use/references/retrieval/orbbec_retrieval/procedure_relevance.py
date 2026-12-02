"""Rank original guide sections by their developer terminology and headings."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import math
import re

from .camera_terms import _pattern, concept_keys
from .core import _heading_terms, _QUESTION_WORDS
from .document_navigation import _CONTEXT, _LINK

# Additional development terminology used in guide headings and text. Each
# group represents an engineering term independent of any document or query.
_TERMS = (
    ("cpp", "c++", "cxx"),
    ("python", "pyorbbecsdk", "pyorbbecsdk2", "pip", "importerror", "modulenotfounderror"),
    ("ros2", "ros 2", "rclcpp", "rclpy"),
    ("ros", "ros1", "ros2"),
    ("depth pixel", "depth pixels", "深度像素", "深度值", "深度像素值"),
    ("raw depth", "原始深度", "原生深度", "未转换深度"),
    ("unaligned depth", "未对齐深度", "depth/image_unaligned", "rawdepthimage"),
    ("meters", "metres", "meter", "metre"),
    ("millimeters", "millimetres", "millimeter", "millimetre", "毫米", "mm"),
    ("depth scale", "getvaluescale", "深度比例", "深度缩放"),
    ("units", "unit", "单位", "量纲"),
    ("image encoding", "图像编码", "16uc1", "32fc1"),
    ("pixels", "pixel", "像素"),
    ("pixel buffer", "pixel data", "像素缓冲", "像素数据"),
    ("data pointer", "pixel pointer", "像素地址", "像素指针", "数据指针"),
    ("release", "free", "释放", "析构"),
    ("retain", "保活", "持有", "保留所有权", "shared_ptr"),
    ("ownership", "所有权", "生命周期", "lifetime"),
    ("background thread", "worker thread", "后台线程", "异步线程", "工作线程"),
    ("data capsule", "pointer capsule", "pycapsule", "指针胶囊"),
    ("get_data", "frame.get_data"),
    ("copy", "拷贝", "复制", "copies", "copied"),
    ("frameset", "frame set", "帧集"),
    ("wait_for_frames", "waitforframes", "frame wait", "wait for frames", "等待帧", "等帧"),
    ("aggregation mode", "frame aggregation", "帧聚合", "聚合模式", "setframeaggregatemode"),
    ("serial number", "序列号", "getserialnumber", "getdevicebysn", "get_device_by_serial_number"),
    ("open", "打开", "开启", "open device"),
    ("range", "ranges", "limits", "合法范围", "范围", "上限", "最小值", "最大值"),
    ("query", "查询", "获取", "读取", "inspect"),
    ("manual exposure", "手动曝光"),
    ("auto exposure", "auto-exposure", "自动曝光"),
    ("write", "writing", "写入", "设值", "设置值", "set property", "setting"),
    ("write failure", "写入失败", "设值失败", "写失败", "property write fails", "exposure write fails"),
    ("permission", "permissions", "权限", "readable", "writable", "可读", "可写"),
    ("color", "colour", "彩色", "rgb"),
    ("dual color", "both color", "left and right color", "双彩色", "左右彩色", "双路彩色"),
    ("frame profile", "stream profile", "stream profiles", "流配置", "视频流配置"),
    ("streaming", "stream", "streams", "取流", "采集", "流"),
    ("stop", "stops", "stopping", "停止", "停流"),
    ("close", "closes", "closing", "关闭"),
    ("recorder", "录制对象", "录制器", "recorddevice"),
    ("sidecar", "side car", "附属配置", "旁车文件", "sidecar preset"),
    ("offline", "离线"),
    ("bag", "rosbag", "袋文件", "录包"),
    ("acceleration", "accelerometer", "加速度", "加速度计", "m/s²"),
    ("angular velocity", "gyroscope", "角速度", "陀螺仪", "rad/s"),
    ("imu", "inertial measurement unit", "惯性测量单元"),
    ("wheel", "wheels", ".whl"),
    ("import", "importing", "导入", "importerror", "modulenotfounderror"),
    ("native module", "extension module", "原生模块", "扩展模块", "原生扩展", "native extension"),
    ("package metadata", "package information", "包信息", "包元数据", "元信息", "pip show"),
    ("undefined symbol", "symbol lookup error", "未定义符号", "符号未定义"),
    ("dynamic linking", "shared library", "dynamic library", "动态链接", "动态库", "liborbbecsdk"),
    ("component", "components", "组件", "composable node"),
    ("hardware decimation", "硬件抽降", "硬件降采样", "hw decimation"),
    ("best effort", "best-effort", "best_effort", "尽力而为"),
    ("reliable", "reliability", "可靠", "可靠性"),
    ("qos", "quality of service", "服务质量"),
    ("fps boost", "fpsboost", "触发帧率提升", "帧率提升"),
    ("enabling", "enable", "启用", "使能", "开启"),
    ("failure", "fails", "failed", "故障", "失败", "收不到", "cannot receive"),
)
_PATTERNS = tuple((aliases[0], _pattern(aliases)) for aliases in _TERMS)
_QUESTION = re.compile(r"[?？]|如何|怎么|怎样|能否|是否|为什么|什么时候|检查|排查|区别"
                       r"|\b(?:how|can|what|which|does|why|when|query|diagnose|troubleshoot)\b", re.I)
_EDITORIAL = {
    "knowledge/LOG.md", "knowledge/INDEX.md", "knowledge/CONFLICTS.md",
    "knowledge/tasks/README.md", "knowledge/source-navigation.md",
    "knowledge/query-workflow.md", "knowledge/retrieval.md",
}
_GENERIC = {"cpp", "python", "ros", "ros2", "color", "streaming", "query", "failure", "enabling"}
# A guide may use the shared camera vocabulary or the developer alias. Keep
# one feature per concept so two spellings cannot satisfy the focus threshold.
_SHARED = {
    "@concept:序列号": "serial number",
    "@concept:加速度": "acceleration",
    "@concept:角速度": "angular velocity",
    "@concept:深度比例": "depth scale",
    "@concept:毫米": "millimeters",
    "@concept:图像编码": "image encoding",
    "@concept:服务质量": "qos",
    "@concept:流配置": "frame profile",
}
_NATIVE_SDK_API = re.compile(r"(?<![a-z0-9])(?:ob::\w+|(?:get|set|waitFor|enable|switch)[A-Z]\w*\s*\()")
_COMPARISON = re.compile(r"对比|比较|区别|差别|分别|套用|同样|都能|一样|也适用"
                         r"|\b(?:versus|vs\.?|compare|differ(?:ent|ence|s)?|both|also|apply|same)\b", re.I)
_DISTANCE_FEATURES = {"meters", "millimeters", "depth scale"}
_METERS = re.compile(r"(?<![毫厘分千微纳奈])米|\d\s*m(?![a-z/²³])", re.I)
_MODEL = re.compile(r"(?<![a-z0-9])(gemini|femto|astra|dabai|physis)\s*-?\s*([0-9][a-z0-9]*|mega|bolt)(?![a-z0-9])",
                    re.I)


@dataclass(frozen=True)
class ProcedureMatch:
    chunk_id: str
    score: float


@lru_cache(maxsize=4096)
def _technical_terms(text: str, *, infer_api: bool = True) -> frozenset[str]:
    text = _LINK.sub(r"\1", _CONTEXT.sub("", text))
    terms = {name for name, matcher in _PATTERNS if matcher.search(text)}
    if _METERS.search(text):
        terms.add("meters")
    if infer_api and _NATIVE_SDK_API.search(text):
        terms.add("cpp")
    models = {"model:" + family.lower() + suffix.lower() for family, suffix in _MODEL.findall(text)}
    shared = concept_keys(text)
    # Count a qualified term once even when its unqualified form occurs inside it.
    if "hardware decimation" in terms:
        shared.discard("@concept:抽降")
    if "package metadata" in terms:
        shared.discard("@concept:元数据")
    return frozenset(terms | {_SHARED.get(term, term) for term in shared} | models)


def _guide(row):
    path = row["doc_path"]
    return row["kind"] == "knowledge" and path.startswith("knowledge/") and path.endswith(".md") and path not in _EDITORIAL


def rank_procedure_sections(query: str, rows) -> dict[tuple[str, int], ProcedureMatch]:
    """Return positive relevance by original Markdown section identity.

    Apply only for developer questions with technical focus. Learn feature
    weights from the indexed guide sections and boost their closest heading.
    A heading can retrieve a section even if its relevant facts span chunks.
    """
    if not _QUESTION.search(query):
        return {}
    concepts = _technical_terms(query, infer_api=False)
    if len(concepts - _GENERIC) < 2:
        return {}
    tokens = _heading_terms(query) - _QUESTION_WORDS
    layers = concepts & {"cpp", "python", "ros"}
    comparing = len(layers) > 1 and bool(_COMPARISON.search(query))
    unit_features = _DISTANCE_FEATURES if concepts & _DISTANCE_FEATURES else concepts & {"units"}
    sections = {}
    for row in rows:
        if not _guide(row):
            continue
        key = row["doc_path"], row["chunk_index"] - row["part_index"]
        heading = row["header"].rsplit(" > ", 1)[-1]
        sections.setdefault(key, (heading, []))[1].append(row)

    profiles = {}
    frequencies = Counter()
    for key, (heading, chunks) in sections.items():
        passages = [(row["id"], _technical_terms(row["text"])) for row in chunks]
        body_matches = frozenset().union(*(features & concepts for _, features in passages))
        heading_matches = _technical_terms(heading) & concepts
        if not body_matches and not heading_matches:
            continue
        frequencies.update(body_matches | heading_matches)
        profiles[key] = (heading_matches, body_matches, _heading_terms(heading) & tokens, passages)
    weights = {concept: math.log1p(len(sections) / count) for concept, count in frequencies.items()}

    def strength(matches):
        return math.fsum(weights[term] for term in matches)

    def comparison_weight(features):
        # Compare layers using a single passage that provides the requested
        # evidence for each layer.
        covered = comparing and layers <= features and (not unit_features or unit_features & features)
        return 2.4 if covered else 1.0

    def passage_strength(passage):
        chunk_id, features = passage
        return strength(features & concepts) * comparison_weight(features), chunk_id

    rankings = {}
    focus = concepts - _GENERIC
    for key, (heading, body, literal, passages) in profiles.items():
        covered = (heading | body) & focus
        if len(covered) < 2:
            continue
        chunk_id, features = max(passages, key=passage_strength)
        coverage = len(covered) / len(focus)
        score = (strength(body) + 1.40 * strength(heading) + 0.40 * len(literal)) * coverage
        rankings[key] = ProcedureMatch(chunk_id, round(score * comparison_weight(features), 4))
    return rankings
