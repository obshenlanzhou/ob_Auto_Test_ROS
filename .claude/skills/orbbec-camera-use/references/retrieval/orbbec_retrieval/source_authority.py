"""Compare retrieved evidence using the full text of each indexed section."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from .camera_terms import _pattern, concept_keys, frame_rates
from .core import _QUESTION_WORDS, _heading_terms, tokenize
from .document_navigation import _CONTEXT, _LINK, _resolve, _visible, is_markdown_path
from .guide_ranking import camera_transports
from .research import _NOISE, _facets


# Phrases used in configuration references, electrical specifications, and
# compatibility notes. These aliases describe topics, never particular values.
_SUBJECTS = tuple((aliases[0], _pattern(aliases)) for aliases in (
    ("power supply", "powered", "power supply", "power source", "power input", "input voltage", "input current", "供电", "电源", "电压", "电流"),
    ("direct current", "dc", "direct current", "直流"),
    ("power over ethernet", "poe", "power over ethernet"),
    ("temperature", "temperature", "temperatures", "温度", "℃"),
    ("shutdown", "power down", "power off", "power-off", "shut down", "shutdown", "断电", "掉电"),
    ("thermal protection", "ntc", "thermistor", "thermal shutdown", "热敏电阻", "过温", "激光保护"),
    ("depth accuracy", "depth accuracy", "depth precision", "深度精度", "深度准确度"),
    ("laser module", "ldm", "laser module", "laser diode module", "激光模块"),
    ("region of interest", "roi", "region of interest", "感兴趣区域"),
    ("persistent settings", "persist", "persistent", "persistence", "retain", "survive", "non-volatile", "掉电保留", "掉电保存", "断电后", "是否保留"),
    ("configuration fields", "configuration", "settings", "configured", "配置", "设置"),
    ("time units", "microseconds", "microsecond", "µs", "微秒", "单位", "units"),
    ("analysis", "analysis", "analyze", "analyse", "分析"),
    ("color", "color", "colour", "彩色"),
    ("infrared", "infrared", "nir", "ir-filter", "红外"),
    ("pixel format", "format", "pixel format", "格式"),
    ("startup", "run", "launch", "start", "startup", "运行", "启动"),
    ("image acquisition", "acquisition", "capture", "image capture", "取图", "采集"),
    ("program", "program", "programs", "application", "applications", "executable", "executables", "programs and processes", "程序", "进程", "可执行文件"),
    ("prerequisite", "before", "prerequisite", "prerequisites", "conditions", "requirements", "前提", "事先", "条件", "应先", "升级前"),
    ("firmware update", "firmware update", "update firmware", "updating firmware", "firmware upgrade", "upgrade firmware", "upgrading firmware", "upgrading device firmware", "升级固件", "固件升级", "升级前"),
    ("recovery", "recovery", "recover", "recovery procedure", "恢复", "恢复步骤"),
    ("sdk", "sdk", "c++ sdk"),
    ("python binding", "python", "pyorbbecsdk"),
    ("ros 2", "ros 2", "ros2", "ros-2"),
    ("version choice", "version selection", "highest version", "latest version", "newest version", "最高版本", "最高的版本", "最大的版本", "最新版本", "最新的版本"),
    ("recommendation", "recommend", "recommended", "recommendation", "推荐"),
    ("minimum", "minimum", "lowest", "最小", "最低"),
    ("deployment", "deploy", "deployment", "install", "installation", "部署", "安装"),
    ("compatibility", "compatible", "compatibility", "support", "supported", "共享", "共用", "兼容", "适用", "沿用"),
    ("version compatibility", "version compatibility", "firmware compatibility", "sdk requirement", "sdk requirements", "版本匹配", "版本如何匹配", "固件要求"),
    ("release notes", "release notes", "release records", "changelog", "变更记录", "版本变更", "固件发布记录"),
    ("virtual environment", "virtual environment", "virtual environments", "venv", "虚拟环境"),
    ("wiring", "wiring", "wire the", "接线", "针序", "连线"),
    ("trigger roles", "primary secondary", "primary and secondary", "master and slave", "主从", "主机与从机"),
    ("missing documents", "not available", "unavailable", "not yet", "missing", "unknown", "not confirmed", "未确认", "缺少", "缺哪些", "未取得", "需补齐"),
    ("constraints", "must", "requires", "required", "only", "not supported", "does not", "without", "不能", "必须", "不足", "不支持", "不采集", "不取图"),
))
_IDENTIFIER = re.compile(r"--[a-z][a-z0-9_-]+|[a-z][a-z0-9]*[_:][a-z0-9_:]+|(?-i:[a-z][a-z]+[A-Z][a-zA-Z0-9_]*)|\d+[a-z]{1,3}|\d+(?:\.\d+)+(?!\w)", re.I)
_NUMBER = re.compile(r"(?<![a-z0-9.])\d+(?:\.\d+)*(?![a-z0-9.])", re.I)
_ELECTRICAL_REQUIREMENT = re.compile(
    r"\b(?:IEEE|IEC)\s*\d|\d+(?:\.\d+)?\s*A\s*[@/]\s*\d+(?:\s*[-–]\s*\d+)?\s*V\b", re.I)
_MODEL_SUFFIX = re.compile(r"(?<![a-z0-9])\d{3,4}[a-z]{1,3}(?![a-z0-9])", re.I)
_METADATA_ONLY = ("knowledge/LOG.md", "docs/upstream-experience/")
_FORMAT_PREFIX = "ob_format_"
_STATEMENT = re.compile(r"[。！？；\n]+|(?<=[.!?;])\s+")


def _format_names(text):
    return {word.removeprefix(_FORMAT_PREFIX) for word in tokenize(text)}


def _format_queries(con, facets):
    contexts = [(camera_transports(text), _format_names(text)) for text in facets]
    tokens = sorted({_FORMAT_PREFIX + name for transports, names in contexts if transports
                     for name in names if name.isascii()})
    if not tokens:
        return [set() for _ in facets]
    fields = ",".join("?" for _ in tokens)
    declared = {row[0].removeprefix(_FORMAT_PREFIX) for row in con.execute(
        f"SELECT DISTINCT t.token FROM tokens t JOIN chunks c ON c.id=t.chunk_id "
        f"WHERE t.token IN ({fields}) AND c.doc_path GLOB 'upstream/*/include/libobsensor/h/ObTypes.h'", tokens)}
    return [{(transport, name) for transport in transports for name in names & declared}
            for transports, names in contexts]


def _format_keys(pairs):
    return {f"@format:{transport}:{name}" for transport, name in pairs}


def _format_evidence(text, requested):
    matches = set()
    for statement in _STATEMENT.split(text):
        transports = camera_transports(statement)
        if transports:
            names = _format_names(statement)
            matches.update((transport, name) for transport, name in requested
                           if transport in transports and name in names)
    return _format_keys(matches)


@dataclass(frozen=True)
class AuthorityHit:
    chunk_id: str
    path: str
    section_start: int
    score: float
    primary_format_match: bool = False


def _normalize(text):
    return unicodedata.normalize("NFKC", text)


@lru_cache(maxsize=4096)
def _features(text, *, query=False):
    text = _normalize(text)
    terms = _heading_terms(text) - _QUESTION_WORDS - _NOISE
    terms = {word for word in terms if len(word) > 1 and not word.isdigit()}
    topics = concept_keys(text)
    topics.update("@topic:" + name for name, pattern in _SUBJECTS if pattern.search(text))
    topics.update("@fps:" + rate for rate in frame_rates(text, infer_short=query))
    return (terms, topics, {match.casefold() for match in _IDENTIFIER.findall(text)},
            set(_NUMBER.findall(text)))


def _flatten(features):
    terms, topics, identifiers, values = features
    return terms | topics | {"@id:" + identifier for identifier in identifiers} | {"@num:" + value for value in values}


_PDF_NAV = re.compile(r"^(?:Source:|Version:|Extraction:|> \*\*Editorial note|\[(?:Original PDF|Previous physical page|Next physical page)\]).*$", re.M)


def _text(text):
    return _LINK.sub(r"\1", _PDF_NAV.sub("", _CONTEXT.sub("", text)))


def _citations(con, path, text):
    if not path.startswith("knowledge/"):
        return []
    targets = []
    for line in _visible(text, preserve_code_spans=True).splitlines():
        for link in _LINK.finditer(line):
            target_path = _resolve(path, link[2])
            if not target_path or not target_path.startswith("upstream/"):
                continue
            fragment = unquote(urlsplit(link[2].strip("<>")).fragment).casefold()
            if not fragment:
                continue
            anchor = con.execute(
                "SELECT first_id, first_position FROM anchors WHERE doc_path=? AND fragment=?",
                (target_path, fragment)).fetchone()
            if anchor:
                targets.append(((target_path, anchor[1]), anchor[0], _flatten(_features(link[1]))))
    return targets


def _candidate_rows(con, search_ids, discovered, *, position_offset=0, occupied=(), allowed_ids=None):
    candidates = dict.fromkeys([*search_ids, *(row if isinstance(row, str) else row["id"] for row in discovered)])
    if allowed_ids is not None:
        candidates = {chunk_id: None for chunk_id in candidates if chunk_id in allowed_ids}
    if not candidates:
        return []
    placeholders = ",".join("?" for _ in candidates)
    rows = con.execute(
        f"SELECT id, doc_path, chunk_index, part_index, part_count, header, content_kind "
        f"FROM chunks WHERE id IN ({placeholders})", tuple(candidates))
    sections = {}
    for row in rows:
        chunk_id, path, position, part, count, heading, kind = row
        native = kind == "code" and not is_markdown_path(path)
        start = position if native else position - part
        if path.startswith(_METADATA_ONLY) or (path, start) in occupied:
            continue
        sections.setdefault((path, start), []).append((chunk_id, 1 if native else count, heading))
    position = {chunk_id: rank for rank, chunk_id in enumerate(candidates, position_offset)}
    result = []
    for (path, start), options in sections.items():
        chunk_id, count, heading = min(options, key=lambda row: position[row[0]])
        pieces = con.execute("SELECT text, content_kind FROM chunks WHERE doc_path=? AND chunk_index>=?"
                             " AND chunk_index<? ORDER BY chunk_index", (path, start, start + count)).fetchall()
        raw = "\n".join(piece[0] for piece in pieces)
        body = _text(raw)
        kinds = {piece[1] for piece in pieces}
        result.append((chunk_id, path, start, heading, body, kinds, _citations(con, path, raw), position[chunk_id]))
    return sorted(result, key=lambda row: row[-1])


def _related_ids(con, candidates, terms):
    """Consider citations and neighboring parts already tied to relevant documents."""
    def affinity(heading, body):
        return sum(2 if term.startswith(("@id:", "@topic:", "@concept:")) else 1
                   for term in _flatten(_features(heading + "\n" + body)) & terms)

    occupied = {(path, start) for _, path, start, *_ in candidates}
    relevant = sorted(candidates, key=lambda row: (-affinity(row[3], row[4]), row[-1]))[:8]
    direct_ids = dict.fromkeys(chunk_id for _, _, _, _, _, _, links, _ in relevant
                               for key, chunk_id, _ in links if key not in occupied)
    nearby = []
    windows = set()
    for _, path, start, *_ in relevant:
        if not is_markdown_path(path):
            continue
        # Each manual page already represents one bounded physical location.
        # Guides may have a neighboring heading containing its applicability.
        lo, hi = (0, 32) if path.startswith("upstream/manuals/") else (max(0, start - 8), start + 8)
        window = (path, lo, hi)
        if window in windows:
            continue
        windows.add(window)
        for chunk_id, position, heading, body in con.execute(
                "SELECT id, chunk_index, header, text FROM chunks WHERE doc_path=? AND chunk_index BETWEEN ? AND ? "
                "AND part_index=0 ORDER BY chunk_index", window):
            if (path, position) not in occupied:
                value = affinity(heading.rsplit(" > ", 1)[-1], _text(body))
                if value > 1:
                    nearby.append((-value, abs(position - start), chunk_id))
    return list(direct_ids)[:12] + list(dict.fromkeys(chunk_id for _, _, chunk_id in sorted(nearby)))[:12]


def _manual_ids(con, query, current, terms):
    # Manuals register full model names. A shorthand like "435Le" can still
    # identify the exact model even when the family word is omitted.
    names = set(_MODEL_SUFFIX.findall(query.casefold()))
    if not names:
        return []
    requested_topics = [(name, pattern) for name, pattern in _SUBJECTS if "@topic:" + name in terms]
    if not requested_topics:
        return []
    manuals = []
    for path, metadata in con.execute(
            "SELECT path, source_meta FROM documents WHERE path GLOB 'upstream/manuals/*/index.md'"):
        models = json.loads(metadata).get("models", [])
        if any(model.casefold().split()[-1] in names for model in models if model.strip()):
            manuals.append(path.rsplit("/", 1)[0])
    occupied = {(row[1], row[2]) for row in current}
    matches = []
    for parent in sorted(manuals)[:6]:
        chapters = {}
        for chunk_id, path, start, body in con.execute(
                "SELECT id, doc_path, chunk_index-part_index, text FROM chunks WHERE doc_path GLOB ? "
                "ORDER BY doc_path, chunk_index",
                (parent + "/page-*.md",)):
            if (path, start) in occupied:
                continue
            clean = _text(body)
            hits = {name for name, pattern in requested_topics if pattern.search(clean)}
            if not hits:
                continue
            exact_range = bool(_ELECTRICAL_REQUIREMENT.search(clean) and "power supply" in hits)
            chapter = chapters.setdefault((path, start), (chunk_id, set(), []))
            chapter[1].update(hits)
            chapter[2].append(exact_range)
        matches.extend((-(len(hits) + 2 * any(ranges)), path, start, chunk_id)
                       for (path, start), (chunk_id, hits, ranges) in chapters.items() if len(hits) > 1)
    return [chunk_id for _, _, _, chunk_id in sorted(matches)[:8]]


def rank_source_authority(con, query, search_ids, discovered, *, limit=5, model_weights=None, allowed_ids=None):
    """Return actual indexed sections, ordering by query aspects and source evidence."""
    search_ids = list(search_ids)
    discovered = list(discovered)
    candidates = _candidate_rows(con, search_ids, discovered, allowed_ids=allowed_ids)
    if not candidates:
        return []
    facets = list(dict.fromkeys(_facets(query)))
    format_queries = _format_queries(con, facets)
    formats = set().union(*format_queries)
    primary_format_keys = _format_keys(next((pairs for pairs in format_queries if pairs), ()))
    aspects = [_flatten(_features(part, query=True)) | _format_keys(pairs)
               for part, pairs in zip(facets, format_queries)]
    full_terms = _flatten(_features(query, query=True))
    full_terms.update(_format_keys(formats))
    extra = _related_ids(con, candidates, full_terms)
    extra.extend(_manual_ids(con, query, candidates, full_terms))
    if extra:
        occupied = {(path, start) for _, path, start, *_ in candidates}
        initial_count = len(dict.fromkeys([*search_ids, *(row if isinstance(row, str) else row["id"] for row in discovered)]))
        added = _candidate_rows(con, extra, [], position_offset=initial_count,
                                occupied=occupied, allowed_ids=allowed_ids)
        occupied.update((path, start) for _, path, start, *_ in added)
        anchors = list(dict.fromkeys(chunk_id for _, _, _, _, _, _, links, _ in added
                                    for key, chunk_id, _ in links if key not in occupied))
        candidates.extend(added)
        candidates.extend(_candidate_rows(con, anchors[:12], [], position_offset=initial_count + len(set(extra)),
                                          occupied=occupied, allowed_ids=allowed_ids))
    term_sets = []
    heading_sets = []
    frequencies = Counter()
    for _, path, _, heading, body, _, _, _ in candidates:
        term_set = _flatten(_features(body)) & full_terms
        if formats:
            term_set.update(_format_evidence(body, formats))
        local_heading = "" if path.startswith("upstream/manuals/") and " > " not in heading else heading.rsplit(" > ", 1)[-1]
        heading_set = _flatten(_features(local_heading)) & full_terms
        frequencies.update(term_set | heading_set)
        term_sets.append(term_set)
        heading_sets.append(heading_set)

    def weight(key):
        specificity = math.log1p((len(candidates) + 1) / (frequencies[key] + 1))
        if key.startswith(("@id:", "@fps:", "@format:")):
            return 4.5 * specificity
        if key.startswith("@num:"):
            return 1.6 * specificity
        if key.startswith(("@concept:", "@topic:")):
            return 2.2 * specificity
        if len(key) == 2 and not key.isascii():
            return 0.35 * specificity
        return specificity

    weights = {key: weight(key) for key in full_terms}
    scores = []
    interfaces = full_terms & {"@topic:sdk", "@topic:python binding", "@topic:ros 2"}
    for i, (_, path, _, heading, body, kinds, links, original_position) in enumerate(candidates):
        present = term_sets[i] | heading_sets[i]
        evidence = sum(weights[key] for key in sorted(present))
        title = sum(weights[key] for key in sorted(heading_sets[i]))
        relevance = 0.9 * evidence / (1 + 0.15 * math.log1p(len(body) / 500)) + 0.30 * title
        if "table" in kinds:
            relevance += 0.30
            if len(interfaces) > 1 and "@concept:固件" in present and interfaces <= present:
                # A cross-interface comparison needs the actual per-interface
                # columns rather than a release-note reference to one SDK.
                relevance += 2 * (weights["@concept:固件"] + sum(weights[key] for key in sorted(interfaces)))
            if path.startswith("upstream/manuals/"):
                # A comparison depends on the named field actually appearing
                # in the table, rather than the model in a repeated page title.
                relevance += 0.65 * sum(weights[key] for key in sorted(term_sets[i])
                                         if key.startswith(("@topic:", "@concept:")))
        if path.startswith("upstream/"):
            relevance += 0.45
        if "@topic:power supply" in full_terms and "@topic:power supply" in term_sets[i]:
            # Separate independent current/voltage bounds and electrical
            # standards from repeated references to power consumption.
            requirements = {match.casefold() for match in _ELECTRICAL_REQUIREMENT.findall(body)}
            if requirements:
                relevance += 1.1 * weights["@topic:power supply"] + 2.5 * min(3, len(requirements))
        relevance += 2.0 / (2 + original_position)
        scores.append(relevance)

    identities = {(path, start): index for index, (_, path, start, *_) in enumerate(candidates)}
    citing = Counter()
    for i, (_, _, _, _, _, _, links, _) in enumerate(candidates):
        for key, _, label_terms in links:
            if key not in identities:
                continue
            target = identities[key]
            label_score = sum(weights[word] for word in sorted(label_terms & full_terms))
            citing[target] = max(citing[target], 0.66 * scores[i] + 0.4 * label_score)
    for target, support in citing.items():
        scores[target] += support

    chosen = []
    covered = set()
    paths = Counter()
    remaining = set(range(len(candidates)))
    for _ in range(min(len(candidates), limit)):
        def utility(index):
            terms = term_sets[index] | heading_sets[index]
            missing = terms - covered
            gain = sum(weights[key] for key in sorted(missing))
            facet_gain = max((sum(weights[key] for key in sorted(missing & part)) for part in aspects), default=0)
            path = candidates[index][1]
            relevance = scores[index] + 0.60 * gain + 0.25 * facet_gain
            # A matching term or table from another camera does not establish
            # the specification of the model explicitly named in the question.
            if model_weights and path.startswith("upstream/manuals/"):
                relevance *= model_weights.get(path.rsplit("/", 1)[0], 1.0)
            return relevance - 0.35 * paths[path]

        # A contrasting interface can have a good source of its own. Cover
        # the requested interface and format first, then resume normal ranking.
        best = max(remaining, key=lambda i: (
            bool((term_sets[i] & primary_format_keys) - covered),
            utility(i), -candidates[i][-1], candidates[i][0]))
        chunk_id, path, start, *_ = candidates[best]
        chosen.append(AuthorityHit(chunk_id, path, start, round(utility(best), 6),
                                   bool(term_sets[best] & primary_format_keys)))
        covered.update(term_sets[best] | heading_sets[best])
        paths[path] += 1
        remaining.remove(best)
    return chosen
