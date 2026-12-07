"""Score task guide entry points against open-ended development questions."""

from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path, PurePosixPath
import re
import unicodedata

from .camera_terms import query_concepts
from .tasks import localized_title, localized_titles
from .document_navigation import _LINK, _resolve
from . import reference_view


_NOISE = frozenset("""
project projects engineering task develop documentation please require requirements
support supported guide data evidence check native using requested actual files
device devices camera cameras orbbec need supplied existing sdk md run read
""".split())
_TOPIC_FILES = (
    ("feature-inventory.json", ("original_label", "title")),
    ("public-topic-map.json", ("topic",)),
)
_SOURCE_NOISE = frozenset("example examples readme docs doc documentation code overview index".split())


# A response-language instruction has no camera source to look up. Accept
# only an entire presentation clause so requests about an English manual,
# a Chinese UI or the language of an SDK error still go through retrieval.
_RESPONSE_LANGUAGE = re.compile(
    r"(?:please\s+)?(?:reply|respond|answer|write|deliver|report)"
    r"(?:\s+(?:the|your))?(?:\s+(?:answer|results?|report|response))?"
    r"\s+in\s+(?:english|chinese|mandarin|french|german|spanish|japanese|korean)"
    r"|(?:最后|请|请最后|最后请)?(?:用|以)(?:中文|英文|英语|汉语|日语|法语|德语|西班牙语)"
    r"(?:交付|给出|提供|回复|回答|撰写|输出)(?:结果|报告|答案)?", re.I)


def technical_paragraphs(query):
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", query) if p.strip()]
    return [p for p in paragraphs if not _RESPONSE_LANGUAGE.fullmatch(p.rstrip(".!。！").strip())] or paragraphs


def _features(text):
    from .core import _heading_terms, _QUESTION_WORDS

    words = frozenset(
        t for t in _heading_terms(text)
        if len(t) >= 2 and not t.isdigit() and t not in _NOISE and t not in _QUESTION_WORDS
    )
    return words | {f"concept:{aliases[0]}" for aliases, _ in query_concepts(text)}


def _guide_path(path):
    if not isinstance(path, str) or "\\" in path:
        return False
    parts = PurePosixPath(path).parts
    return len(parts) > 1 and parts[0] == "knowledge" and ".." not in parts and path.endswith(".md")


def _get_stamp(path):
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _load_rows(path, key):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    rows = payload.get(key) if isinstance(payload, dict) else None
    return (row for row in rows if isinstance(row, dict)) if isinstance(rows, list) else ()


@lru_cache(maxsize=8)
def _contract_profiles(root, stamp):
    labels = localized_titles(root)
    contracts = []
    paths = set()
    for row in _load_rows(root / "manifests/task-contracts.json", "tasks"):
        if not isinstance(row.get("guides"), list):
            continue
        guides = tuple(dict.fromkeys(path for path in row["guides"] if _guide_path(path)))
        if not guides:
            continue
        title = row.get("name", "")
        steps = row.get("steps", [])
        if not isinstance(title, str) or not isinstance(steps, list):
            continue
        title_features = _features(title) | _features(localized_title(row, labels) or "")
        text_features = _features(" ".join(step for step in steps if isinstance(step, str)))
        contracts.append((title_features, text_features, guides))
        paths.update(guides)
    return tuple(contracts), tuple(sorted(paths))


def _phrase_words(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.findall(r"[a-z0-9]+|[㐀-䶿一-鿿]+", text)


def _label_phrases(label):
    phrases = set()
    for part in re.split(r"[:：、,，;；/()（）]", label):
        words = _phrase_words(part)
        if 2 <= len(words) <= 8 and len(_features(part) - _SOURCE_NOISE) >= 2:
            phrases.add(" ".join(words))
        elif len(words) == 1 and re.fullmatch(r"[㐀-䶿一-鿿]{4,12}", words[0]):
            phrases.add(words[0])
    return frozenset(phrases)


def _reference_features(ref):
    heading = ref.get("heading")
    path = ref.get("path")
    text = heading if isinstance(heading, str) else ""
    if isinstance(path, str):
        ref_path = PurePosixPath(path)
        # The basename and nearest group identify the example; repo names and
        # directory scaffolding usually identify the SDK rather than the topic.
        text += " " + re.sub(r"[_\W]+", " ", f"{ref_path.parent.name} {ref_path.stem}")
    return _features(text) - _SOURCE_NOISE


@lru_cache(maxsize=8)
def _topic_profiles(root, stamps):
    topics = []
    paths = set()
    document_frequency = Counter()
    for (file, fields), stamp in zip(_TOPIC_FILES, stamps):
        if stamp is None:
            continue
        for row in _load_rows(root / "manifests" / file, "rows"):
            links = row.get("guides")
            if not isinstance(links, list):
                continue
            guides = tuple(dict.fromkeys(
                link["path"] for link in links if isinstance(link, dict) and _guide_path(link.get("path"))
            ))
            if not guides:
                continue
            labels = [row[field] for field in fields if isinstance(row.get(field), str) and row[field]]
            title = frozenset().union(*(_features(label) for label in labels)) - _SOURCE_NOISE
            if not title:
                continue
            phrases = frozenset().union(*(_label_phrases(label) for label in labels))
            refs = row.get("source_refs", [])
            if not isinstance(refs, list):
                refs = []
            references = tuple(_reference_features(ref) for ref in refs if isinstance(ref, dict))
            document_frequency.update(title.union(*references))
            topics.append((title, phrases, references, guides))
            paths.update(guides)
    rarity = {term: math.log1p(len(topics) / count) for term, count in document_frequency.items()}
    return tuple(topics), tuple(sorted(paths)), rarity


def _topic_evidence(topics, rarity, query_features, query):
    query = unicodedata.normalize("NFKC", query).casefold()
    query_phrase = " " + " ".join(_phrase_words(query)) + " "
    evidence = {}

    def overlap(features):
        hits = features & query_features
        if len(hits) < 2:
            return 0.0
        weight = sum(rarity[term] for term in sorted(hits))
        return weight / len(hits) ** 0.45

    for title, phrases, references, guides in topics:
        exact = any(
            (phrase in query if not phrase.isascii() and " " not in phrase else f" {phrase} " in query_phrase)
            for phrase in phrases
        )
        label_score = overlap(title)
        ref_score = max(map(overlap, references), default=0.0)
        score = max(label_score, 0.65 * ref_score)
        if score < 2.3 and not exact:
            continue
        if exact:
            score += 2.0
        # A manifest cross-reference can nominate a guide; independent topical
        # evidence is needed to distinguish guides sharing the same label.
        score /= 1 + 0.2 * math.log(len(guides))
        for path in guides:
            evidence[path] = max(score, evidence.get(path, 0.0))
    return evidence


@lru_cache(maxsize=8)
def _guide_profiles(root, stamps):
    profiles = {}
    for path, _stamp in stamps:
        try:
            resolved = (root / path).resolve()
            if not resolved.is_relative_to(root / "knowledge"):
                continue
            content = reference_view.content(root, path, resolved.read_bytes()).decode("utf-8")
        except (OSError, ValueError):
            continue
        title_and_path = _features(PurePosixPath(path).stem.replace("-", " "))
        headings = []
        product_names = set()
        fence = ""
        for line in content.splitlines():
            fence_match = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
            if fence_match:
                marker = fence_match[1]
                if not fence:
                    fence = marker
                elif marker.startswith(fence):
                    fence = ""
                continue
            heading = re.match(r"^ {0,3}#{1,3}\s+(.+)", line)
            if heading and not fence:
                label = heading[1].strip()
                headings.append(_features(label))
                # Preserve protocol, tool and API names from authored titles.
                # Alone, an ordinary overlap cannot identify a topic reliably.
                for word in re.findall(r"(?<![a-zA-Z0-9])[A-Z][a-zA-Z0-9_]+", label):
                    if word == label or word.isupper() or any(c.isupper() for c in word[1:]):
                        product_names.add(word.casefold())
        if headings:
            title_and_path |= headings[0]
        profiles[path] = (title_and_path, headings, product_names)
    return profiles


_WORKFLOWS = {
    "cpp": re.compile(r"(?<![a-z0-9])(?:c\+\+|cpp|cmake)(?![a-z0-9])", re.I),
    "python": re.compile(r"(?<![a-z0-9])(?:python|pyorbbecsdk)(?![a-z0-9])", re.I),
    "ros1": re.compile(r"(?<![a-z0-9])(?:ros\s*1|noetic|roscpp|rospy|roslaunch|rostopic|rosparam"
                       r"|rosservice|catkin(?:_make)?|ros[\s-]+(?:one|o)"
                       r"|ros_distro\s*=\s*['\"]?one)(?![a-z0-9])", re.I),
    "ros2": re.compile(r"(?<![a-z0-9])(?:ros\s*2|rclcpp|rclpy|rosbag2|ament(?:_cmake|_python)?)(?![a-z0-9])", re.I),
}

_ROS_ROUTES = frozenset({"ros1", "ros2"})

def interface_hints(text):
    return {route for route, pattern in _WORKFLOWS.items() if pattern.search(text)}

@lru_cache(maxsize=8192)
def ros_source_routes(path, header=""):
    """Identify version-specific sources without matching incidental body terms."""
    if path.startswith(("upstream/OrbbecSDK_ROS1", "knowledge/workflows/ros1",
                        "knowledge/tasks/ros1-", "examples/reused/ros1/",
                        "docs/upstream-experience/OrbbecSDK_ROS1.", "upstream/github-history/OrbbecSDK_ROS1/")):
        return frozenset({"ros1"})
    if path.startswith(("upstream/OrbbecSDK_ROS2", "knowledge/workflows/ros2",
                        "knowledge/tasks/ros2-", "knowledge/tasks/ros-",
                        "knowledge/troubleshooting/ros-data-", "examples/reused/ros2/",
                        "docs/upstream-experience/OrbbecSDK_ROS2.", "upstream/github-history/OrbbecSDK_ROS2/")):
        return frozenset({"ros2"})
    return frozenset(interface_hints(header) & _ROS_ROUTES)


def ros_scope_matches(requested, source):
    return len(requested) != 1 or not source or bool(requested & source)


# Match explicit host and integration names. Native Windows and WSL may
# both be relevant to the same request, as can a Python ROS consumer.
_HOSTS = {
    "windows": re.compile(r"(?<![a-z0-9])(?:windows|win(?:10|11|32|64)|wmf|dshow|directshow|wsl2?)(?![a-z])", re.I),
    "linux": re.compile(r"(?<![a-z0-9])(?:linux|ubuntu|debian|jetson|wsl2?)(?![a-z])", re.I),
    "macos": re.compile(r"(?<![a-z0-9])(?:macos|mac os|mac|darwin|os x)(?![a-z])", re.I),
}


_CAMERA_TRANSPORTS = {
    "usb": re.compile(r"(?<![a-z0-9_])usb(?:[23](?:\.[012])?)?(?![a-z0-9_])", re.I),
    "gmsl": re.compile(r"(?<![a-z0-9_])gmsl[23]?(?![a-z0-9_])", re.I),
    "ethernet": re.compile(r"(?<![a-z0-9_])ethernet(?![a-z0-9_])|网口|以太网", re.I),
}


def camera_transports(text):
    return frozenset(key for key, pattern in _CAMERA_TRANSPORTS.items() if pattern.search(text))


@lru_cache(maxsize=256)
def guide_context(text):
    hosts = frozenset(key for key, pattern in _HOSTS.items() if pattern.search(text))
    routes = interface_hints(text)
    if re.search(r"(?<![A-Za-z0-9])ros(?![A-Za-z0-9])", text, re.I):
        routes.add("ros")
    return hosts, frozenset(routes), camera_transports(text)


@lru_cache(maxsize=4096)
def guide_applicability(path, context):
    """Prefer instructions applicable to the requested host, interface and camera transport."""
    host, routes, transports = context
    if path.startswith("upstream/"):
        # The native SDK underlies both wrappers; its contracts and headers
        # remain applicable. A different wrapper's implementation is weaker
        # evidence for an explicitly chosen native or Python application.
        if path.startswith(("upstream/OrbbecSDK_ROS1/", "upstream/OrbbecSDK_ROS2/")) and routes and routes.isdisjoint(
                {"ros", "ros1", "ros2"}):
            return 0.65
        if path.startswith("upstream/pyorbbecsdk/") and routes == {"cpp"}:
            return 0.65
        if path.startswith("upstream/OrbbecSDK_v2/src/platform/"):
            parts = PurePosixPath(path).parts
            backend = {"windows"} if parts[-1].startswith("Wmf") else set(parts) & {"linux", "windows", "macos"}
            if host and backend and host.isdisjoint(backend):
                return 0.35
        return 1.0
    if not path.startswith("knowledge/"):
        return 1.0
    name = PurePosixPath(path).stem
    guide_hosts, _, guide_transports = guide_context(name)
    # A shared guide has no transport restriction. An explicitly different
    # transport is still discoverable, and comparison queries retain both.
    if transports and guide_transports and transports.isdisjoint(guide_transports):
        return 0.35
    if host and guide_hosts and host.isdisjoint(guide_hosts):
        return 0.35
    interface = name.split("-")[0]
    if interface in {"ros", "ros1", "ros2"} and routes and routes.isdisjoint({"ros", "ros1", "ros2"}):
        return 0.6
    if interface == "python" and routes == {"cpp"}:
        return 0.6
    return 1.0


@lru_cache(maxsize=24)
def _workflow_rows(root, path, stamp):
    if stamp is None:
        return ()
    try:
        lines = reference_view.content(root, path, (root / path).read_bytes()).decode("utf-8").splitlines()
    except (OSError, UnicodeError):
        return ()
    rows = []
    for line in lines:
        cells = line.strip().strip("|").split("|")
        if not line.startswith("|") or len(cells) != 2:
            continue
        targets = tuple(target for link in _LINK.finditer(cells[1])
                        if _guide_path(target := _resolve(path, link[2])))
        if targets:
            rows.append((_features(cells[0]), targets))
    return tuple(rows)


def rank_guide_paths(root: Path, query: str, *, context: str = "", normalize: bool = True) -> dict[str, float]:
    """Return relative guide paths with evidence of relevance to the query."""

    query_features = _features(query)
    if len(query_features) < 2:
        return {}
    root = Path(root).resolve()
    stamp = _get_stamp(root / "manifests/task-contracts.json")
    contracts, paths = _contract_profiles(root, (stamp, _get_stamp(root / "manifests/task-titles.json"))) if stamp is not None else ((), ())
    topic_stamps = tuple(_get_stamp(root / "manifests" / name) for name, _ in _TOPIC_FILES)
    topics, topic_paths, topic_rarity = _topic_profiles(root, topic_stamps)
    workflow_rows = []
    for route in sorted(interface_hints(context or query)):
        path = f"knowledge/workflows/{route}.md"
        workflow_rows.extend(_workflow_rows(root, path, _get_stamp(root / path)))
    workflow_paths = {path for _, targets in workflow_rows for path in targets}
    paths = sorted(set(paths).union(topic_paths, workflow_paths))
    stamps = tuple((path, stamp) for path in paths if (stamp := _get_stamp(root / path)) is not None)
    profiles = _guide_profiles(root, stamps)
    counts = Counter(term for title, details, _ in contracts for term in title | details)
    source_counts = Counter(path for _, _, guides in contracts for path in guides)
    rarity = {term: math.log1p((len(contracts) + 1) / (counts[term] + 1)) for term in query_features}

    def similarity(features):
        hits = features & query_features
        if len(hits) < 2:
            return 0.0
        return sum(rarity[term] for term in sorted(hits)) / max(1, len(hits)) ** 0.4

    evidence = {}
    supporting_titles = {}
    multipart = bool(re.search(r"\n\s*\n", query))
    for title, details, guides in contracts:
        title_score = similarity(title)
        score = max(title_score, similarity(details) * 0.55)
        for path in guides:
            if path in profiles:
                breadth = 1 + 0.3 * math.log(source_counts[path])
                evidence[path] = max(evidence.get(path, 0.0), score / breadth)
                if multipart and title_score:
                    supporting_titles.setdefault(path, {})[title] = title_score / breadth
    for path, nominations in supporting_titles.items():
        # A project brief can ask for several operations served by one
        # guide. Count distinct matching titles, with diminishing weight.
        ordered = sorted(nominations.values(), reverse=True)
        evidence[path] += sum(score / rank for rank, score in enumerate(ordered[1:4], 2))

    workflow_scores = {}
    for label, targets in workflow_rows:
        score = similarity(label)
        for path in targets:
            workflow_scores[path] = max(score, workflow_scores.get(path, 0.0))

    scope = guide_context(context or query)
    scores = {}
    topic_scores = _topic_evidence(topics, topic_rarity, query_features, query)
    name_counts = Counter(name for _, _, names in profiles.values() for name in names)
    literal_words = set(_phrase_words(query))
    for path, (title, headings, names) in profiles.items():
        doc_score = max(similarity(title), max(map(similarity, headings), default=0.0) * 0.8)
        # A named tool can be the only matching word in its own section
        # title. Names appearing across many guides carry less evidence.
        named = literal_words & names
        if named:
            doc_score += max(math.log1p(len(profiles) / name_counts[name]) for name in named)
        contract_score = evidence.get(path, 0.0)
        topic_score = topic_scores.get(path, 0.0)
        # The selected language's workflow table is an independent navigation
        # source. A guide nominated by both that table and another source
        # should keep that corroboration even if its own heading is generic.
        signals = sorted((contract_score, topic_score, workflow_scores.get(path, 0.0)), reverse=True)
        score = doc_score + signals[0] + 0.5 * signals[1] + 0.25 * signals[2]
        if score >= 2.3:
            scores[path] = score * guide_applicability(path, scope)
    if not normalize:
        return scores
    maximum = max(scores.values(), default=1.0)
    return {path: score / maximum for path, score in scores.items()}


@lru_cache(maxsize=8)
def _procedure_index(root, stamps):
    """Vocabulary of maintained procedures, kept separate from user prompts."""
    from .core import tokenize
    labels = localized_titles(root)
    entries = []
    frequencies = Counter()
    for task in _load_rows(root / "manifests/task-contracts.json", "tasks"):
        title = (task.get("name") or "") + " " + (localized_title(task, labels) or "")
        steps = " ".join(s for s in task.get("steps", []) if isinstance(s, str))
        routes = tuple(p for p in task.get("guides", []) if _guide_path(p))
        if not routes:
            continue
        names = _features(title)
        details = _features(steps)
        # Use only literals from the public procedure for a source-local search.
        # Strip source paths; directory names should not become procedure terms.
        content = re.sub(r"(?:knowledge|upstream)/[^\s。，；]+", " ", title + " " + steps)
        terms = {t for t in tokenize(content) if len(t) > 1 and not t.isdigit() and t not in _NOISE}
        frequencies.update(names | details | terms)
        entries.append((names, details, terms, routes))
    return entries, {term: math.log1p(len(entries) / count) for term, count in frequencies.items()}


def related_procedure_terms(root, query):
    """Find source-specific words in public instructions matching this part of a request."""
    root = Path(root)
    stamps = tuple(_get_stamp(root / "manifests" / name)
                   for name in ("task-contracts.json", "task-titles.json"))
    entries, rarity = _procedure_index(root, stamps)
    question = _features(query)
    scored = []
    for names, details, terms, paths in entries:
        title_matches = names & question
        all_matches = (names | details) & question
        if len(all_matches) < 2 or not title_matches:
            continue
        score = (sum(rarity[t] for t in sorted(title_matches)) +
                 0.28 * sum(rarity[t] for t in sorted(all_matches - title_matches)))
        scored.append((score, terms, paths))
    scored.sort(key=lambda row: -row[0])
    result = {}
    for score, terms, paths in scored[:2]:
        if score < 0.65 * scored[0][0]:
            break
        specific = sorted(terms - question, key=lambda t: (-rarity[t], -len(t), t))[:32]
        for path in paths:
            result.setdefault(path, set()).update(specific)
    return result
