"""Rank field reports using evidence local to the report collection."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import re
import unicodedata

from .camera_terms import concept_keys


_TERM = re.compile(r"[a-z0-9]+(?:[_.:+-][a-z0-9]+)*|[㐀-䶿一-鿿]+")
_HAN = re.compile(r"[㐀-䶿一-鿿]")
_STOP = frozenset("""
a about after all am an and any are as at be been before being both but by can
could did do does during each for from had has have how i if in into is it its
me my of on or our please should so than that the their them then there these
they this those to use using was we were what when where whether which who why
will with would you your
""".split())
_QUESTION = re.compile(r"(?:请问|能不能|可不可以|是否|怎么样|怎么|如何|什么|为什么|怎样|哪个|哪些|有没有|的吗|吗|呢)")
_METADATA = re.compile(r"^(?:issue|pr|pull request) \([^()]+\) · ", re.I)
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_LOCATION_QUESTION = re.compile(r"\b(?:where|which (?:line|function|file|part|section))\b|哪(?:一)?(?:行|段|个函数|个文件)|在哪")
_CODE_LOCATION = re.compile(r"\.py\b|\.cpp\b|\.hpp\b|\bsource code\b|代码|源码")
_COMPATIBILITY_QUESTION = re.compile(r"\b(?:can|could) \w+ use\b|是否(?:可以|能)用|可以用|能用")

# Surface forms used in report titles, user symptoms and build logs. Keep
# distinct values and hardware/software mechanisms in separate concepts.
_ALIASES = (
    ("依赖", "dependencies", "dependency"),
    ("编译", "compile", "compilation", "build"),
    ("未使用", "未用", "unused"), ("未声明", "undeclared"),
    ("清理", "cleanup", "clean up"),
    ("设备时钟", "相机时钟", "device clock", "device clocks", "camera clock", "camera clocks"),
    ("同步线", "sync cable", "sync cables", "synchronization cable", "trigger cable"),
    ("同步", "sync", "synchronize", "synchronization", "synchronizing"),
    ("双机", "双摄", "两台", "dual camera", "dual cameras", "two cameras", "two devices", "two units"),
    ("多机", "多台", "多设备", "多相机", "multi-device", "multi-camera", "multiple cameras"),
    ("示例", "例程", "样例", "sample", "samples", "example", "examples", "demo", "demos"),
    ("彩色", "color", "colour", "rgb"),
    ("深度", "depth"),
    ("图像", "深度图", "彩色图", "image", "images"),
    ("不支持", "unsupported", "not supported", "not support"),
    ("输入格式", "input format", "input formats"),
    ("配准", "对齐", "align", "aligning", "aligned", "alignment", "register", "registered", "registration"),
    ("跨相机", "跨设备", "不同相机", "cross-camera", "different cameras"),
    ("代码", "code", "source code"),
    ("安装", "install", "installed", "installation"),
    ("部署", "deploy", "deploying", "deployment"),
    ("应用程序", "application", "applications", "app"),
    ("预编译包", "wheel", "wheels", "prebuilt wheel", "pre-built wheel"),
    ("延时", "lag"),
    ("取流", "streaming", "capture"),
    ("崩溃", "crash", "crashed", "crashes", "crashing", "segfault", "segmentation fault"),
    ("拔插", "插拔", "replug", "unplug and replug"),
    ("投影矩阵", "projection matrix"),
    ("相机矩阵", "camera matrix", "intrinsic matrix"),
    ("畸变系数", "distortion coefficients", "distortion coefficient"),
    ("固件升级", "固件更新", "firmware upgrade", "firmware upgrades", "firmware update", "firmware updates",
     "update firmware", "upgrade firmware"),
    ("虚拟环境", "venv", "virtual environment"),
    ("姿态", "姿态角", "orientation", "attitude", "pose"),
    ("着色", "渲染", "colorize", "colorization", "render", "rendering"),
    ("兼容性", "支持", "compatibility", "compatible", "supports", "support", "supported", "unsupported"),
)
_ALIAS_PATTERNS = tuple(
    re.compile("|".join(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
                        if alias.isascii() else re.escape(alias) for alias in aliases))
    for aliases in _ALIASES
)


@dataclass(frozen=True)
class FieldCase:
    chunk_id: str
    title: str
    evidence: str
    reference: str = ""

    @classmethod
    def from_chunk(cls, chunk_id: str, header: str, text: str) -> "FieldCase":
        """Extract evidence from the indexed report passage."""
        reference, _, title = header.partition(" ")
        lines = text.splitlines()
        if lines and (lines[0].startswith("<!-- context (from document headings):") or
                      lines[0].lstrip("# ") == header):
            lines = lines[1:]
        if lines and _METADATA.match(lines[0]):
            lines = lines[1:]
        if lines and lines[-1].startswith(("https://", "http://")):
            lines = lines[:-1]
        if lines and lines[-1].startswith("Guide: "):
            lines = lines[:-1]
        return cls(chunk_id, title, "\n".join(lines), reference)


@dataclass(frozen=True)
class FieldMatch:
    chunk_id: str
    score: float
    coverage: float
    matched_terms: int


def _stem(word: str) -> str:
    if not word.isalpha() or len(word) < 4:
        return word
    if word.endswith("ies") and len(word) > 5:
        return word[:-3] + "y"
    if word.endswith(("ing", "ed")) and len(word) > 5:
        base = word[:-3] if word.endswith("ing") else word[:-2]
        if base[-1] == base[-2] and base[-1] in "bdgmnprt":
            return base[:-1]
        return base.removesuffix("e")
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    return word if len(word) <= 4 else word.removesuffix("e")


def _features(text: str) -> dict[str, float]:
    text = unicodedata.normalize("NFKC", text)
    folded = text.casefold()
    normalized = re.sub(r"\bc\+\+", "cpp", folded)
    normalized = _QUESTION.sub(" ", normalized)
    features = {alias: 0.85 for alias in concept_keys(normalized)}
    alias_text = _CAMEL_BOUNDARY.sub(" ", text).casefold().replace("_", " ")
    for aliases, pattern in zip(_ALIASES, _ALIAS_PATTERNS):
        if pattern.search(normalized) or pattern.search(alias_text):
            features["@field:" + aliases[0]] = 1.25
    if _LOCATION_QUESTION.search(folded):
        features["@field:代码位置"] = 1.5 if _CODE_LOCATION.search(folded) else 0.9
    if _COMPATIBILITY_QUESTION.search(folded):
        features["@field:兼容性"] = 1.25
    phrase = []
    previous_end = 0
    for match in _TERM.finditer(normalized):
        word = match[0]
        if _HAN.match(word):
            for size, weight in ((2, 0.65), (3, 0.75)):
                for i in range(len(word) - size + 1):
                    features[word[i:i + size]] = weight
            phrase.clear()
        elif word in _STOP:
            phrase.clear()
        else:
            stem = _stem(word)
            features[stem] = 1.0 if len(word) > 1 else 0.35
            if stem.isdigit():
                features[stem] = 0.5 if len(stem) > 1 else 0.25
            if any(sep in word for sep in "_.:+-") and not word.replace(".", "").isdigit():
                features[stem] = 1.45
                for component in re.split(r"[_.:+-]+", word):
                    if len(component) > 1 and component not in _STOP:
                        features.setdefault(_stem(component), 0.55)
            if normalized[previous_end:match.start()].strip():
                phrase.clear()
            phrase.append(stem)
            if len(phrase) >= 2:
                features[" ".join(phrase[-2:])] = 0.75
            if len(phrase) >= 3:
                features[" ".join(phrase)] = 0.65
                phrase.pop(0)
        previous_end = match.end()
    return features


@lru_cache(maxsize=4)
def _case_postings(records: tuple[FieldCase, ...]):
    postings = defaultdict(list)
    for record in records:
        title = _features(record.title)
        evidence = _features(record.evidence)
        for feature in sorted(title.keys() | evidence.keys()):
            phrase_weight = max(title.get(feature, 0), evidence.get(feature, 0))
            prominence = 1.45 if feature in title else 1.0
            postings[feature].append((record.chunk_id, prominence * phrase_weight))
    return {
        term: (math.log1p((len(records) - len(hits) + 0.5) / (len(hits) + 0.5)), hits)
        for term, hits in postings.items()
    }


def rank_field_cases(query: str, records: Iterable[FieldCase]) -> list[FieldMatch]:
    """Return positive case matches in score order with query coverage.

    Coverage is the fraction of in-collection query evidence matched by a
    report, weighted by importance and measured before the title boost.
    """
    records = tuple(records)
    postings = _case_postings(records)
    identifiers = {record.chunk_id: record.reference or record.chunk_id for record in records}
    matches = defaultdict(lambda: [0.0, 0.0, 0])
    total = 0.0
    for term, weight in sorted(_features(query).items()):
        if term not in postings:
            continue
        rarity, hits = postings[term]
        importance = weight * rarity
        total += importance
        for chunk_id, prominence in hits:
            summary = matches[chunk_id]
            summary[0] += importance * prominence
            summary[1] += importance
            summary[2] += 1
    ranked = [FieldMatch(chunk_id, score, overlap / total, count)
              for chunk_id, (score, overlap, count) in matches.items()]
    return sorted(ranked, key=lambda item: (-item.score, -item.coverage, identifiers[item.chunk_id]))


@lru_cache(maxsize=512)
def _passage_features(title, text):
    return _features(title), _features(text)


def compare_primary_passages(query, records, passages):
    """Score primary sources on the same feature scale as the report collection.

    A term absent from every report can still distinguish a manual or a source
    declaration. Give it the weight of an unseen term in the reference corpus.
    """
    postings = _case_postings(tuple(records))
    unseen = math.log1p(len(records))
    query_weights = {term: weight * (postings[term][0] if term in postings else unseen)
                     for term, weight in _features(query).items()}
    result = []
    for passage in passages:
        title, body = _passage_features(passage.title, passage.evidence)
        score = sum(weight * max(1.45 * title.get(term, 0), body.get(term, 0))
                    for term, weight in query_weights.items())
        result.append(score)
    return result

@lru_cache(maxsize=4)
def _reported_vocabulary(path, stamp):
    # Each term is attested in the upstream report. Treat separate terms as
    # independent observations so adjacent entries never form an invented phrase.
    vocabulary = json.loads(path.read_text(encoding="utf-8"))
    postings = defaultdict(set)
    for reference, terms in vocabulary.items():
        for term in terms:
            for feature in _features(term):
                postings[feature].add(reference)
    return len(vocabulary), postings


def reported_overlap(root, query):
    """Independent support from words in the original reporter's description."""
    path = root / "docs/upstream-experience/source-vocabulary.json"
    if not path.is_file():
        return {}
    stat = path.stat()
    size, postings = _reported_vocabulary(path, (stat.st_mtime_ns, stat.st_size))
    scores = defaultdict(float)
    for term, weight in _features(query).items():
        references = postings.get(term)
        if references:
            strength = weight * math.log1p((size - len(references) + 0.5) / (len(references) + 0.5))
            for reference in references:
                scores[reference] += strength
    return scores
