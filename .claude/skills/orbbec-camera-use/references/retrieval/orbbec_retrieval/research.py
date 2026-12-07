"""Read source passages for multiple aspects of a developer's question."""

from collections import Counter, defaultdict
from functools import lru_cache
from itertools import zip_longest
import math
from pathlib import Path
import re
import sqlite3
from urllib.parse import unquote, urlsplit

from .camera_terms import concept_keys, query_concepts
from .core import (
    DEFAULT_RESEARCH_CHARS, DEFAULT_RESEARCH_READS, RetrievalError,
    _bounded_int, _header_line, _heading_terms, _load_manuals_registry,
    _MANUAL_PAGE_RE, _manual_model_scope, _matching_chunk_tokens, _parse_query, _path_terms,
    _provenance, _validate_provenance_mode, _with_provenance_mode, _QUESTION_WORDS, _require_fresh, tokenize,
)
from .document_navigation import _CONTEXT, _LINK, _resolve, _visible, cited_public_sources
from .guide_ranking import (
    guide_applicability, guide_context, interface_hints, rank_guide_paths, related_procedure_terms,
    ros_scope_matches, ros_source_routes, technical_paragraphs,
)

_MAX_FACETS = 16
_NATIVE_ROUTES = frozenset({"@route:cpp", "@route:python"})
_SPLIT = re.compile(r"[。！？；]+|[!?;](?=\s|$)|\.(?=\s+[A-Z\u3400-\u9fff])|\n+|\Z")
_NOISE = frozenset("""
camera cameras orbbec project projects existing device devices requested required
requirements setup should otherwise actually your use ensure specific based
""".split())
_FIELD_REFERENCE = re.compile(
    r"单位|默认值|取值范围|字段含义|(?<![a-z])(?:units?|default values?|valid range|field descriptions?)(?![a-z])", re.I)
_PLATFORM_SUPPORT = re.compile(r"\b(?:support(?:s|ed)?|compatib(?:le|ility)|platform conditions)\b|支持|兼容|平台条件", re.I)
_SDK_RECORDING = re.compile(
    r"(?<![a-z0-9_])(?:sdk\s*(?:\.?bag(?![a-z0-9_])|录制文件|录包)|PlaybackDevice(?![a-z0-9_]))", re.I)
_SDK_RECORDING_HEADING = re.compile(r"(?<![a-z0-9_])sdk\s*(?:recording\b|playback\b|录制|回放)", re.I)
_ROS_RECORDING = re.compile(
    r"(?:(?<![a-z0-9_])(?:rosbag2?|ros(?:\s*2)?|rclcpp|rclpy|rviz2?|rqt|"
    r"OrbbecSDK_ROS2|bag_filename|bag_record_filename|ros2_wrapper)|\.(?:mcap|db3))(?![a-z0-9_])", re.I)
_COMPARISON = re.compile(r"\bcompar(?:e|ing|ison)\b|\b(?:versus|vs\.?)\b|对比|比较", re.I)
_CONTRAST = re.compile(r"\s+(?:with|against|and|versus|vs\.?)\s+|[与和]", re.I)
_READ_CHUNK = """
SELECT c.*, d.repository, d.source_id, d.version, d."commit", d.url,
       d.sha256, d.expected_sha256, d.kind, d.source_meta
FROM chunks c JOIN documents d ON d.path=c.doc_path WHERE c.id=?
"""


def _facets(query):
    # Paragraphs in a development brief keep actions with their device,
    # profile and failure conditions. Explicit questions inside a paragraph
    # still get independent searches.
    paragraphs = technical_paragraphs(query)
    if len(paragraphs) > 1:
        parts = []
        for paragraph in paragraphs:
            if re.search(r"[?？]", paragraph):
                parts.extend(_clause_facets(paragraph))
            else:
                parts.append(paragraph)
        width = math.ceil(len(parts) / _MAX_FACETS)
        return [" ".join(parts[start:start + width]) for start in range(0, len(parts), width)]
    return _clause_facets(paragraphs[0] if paragraphs else query)


def _clause_facets(query):
    parts = []
    pending = ""
    start = 0
    for boundary in _SPLIT.finditer(query):
        clause = query[start:boundary.start()].strip()
        start = boundary.end()
        if not clause:
            continue
        combined = f"{pending} {clause}".strip()
        tokens = tokenize(combined)
        explicit_question = any(mark in boundary.group() for mark in "?？")
        if len(tokens) < 5 and not (explicit_question and set(tokens) - _QUESTION_WORDS):
            pending = combined
        else:
            parts.append(combined)
            pending = ""
    if pending and parts:
        parts[-1] += " " + pending
    if len(parts) < 2:
        return [query]
    width = math.ceil(len(parts) / _MAX_FACETS)
    return [" ".join(parts[start:start + width]) for start in range(0, len(parts), width)]


def _comparison_facets(clauses):
    """An explicit comparison needs a read from each named interface."""
    def sources(text):
        routes = interface_hints(text)
        if routes:
            return routes
        return {name for name, pattern in (("sdk", _SDK_RECORDING), ("ros2", _ROS_RECORDING))
                if pattern.search(text)}

    parts = []
    for clause in clauses:
        if _COMPARISON.search(clause):
            choices = ((clause[:match.start()], clause[match.end():]) for match in _CONTRAST.finditer(clause))
            for left, right in choices:
                a, b = sources(left), sources(right)
                if len(a) == len(b) == 1 and a != b:
                    parts.extend((left.strip(), right.strip()))
                    break
            else:
                parts.append(clause)
        else:
            parts.append(clause)
    return parts if len(parts) <= _MAX_FACETS else clauses


def _ros_recording_passage(path, heading):
    # A topic may share a guide with SDK recording; use the selected
    # section's headings and prefer the more specific format label.
    for name in reversed(heading.split(" > ")):
        if _SDK_RECORDING.search(name) or _SDK_RECORDING_HEADING.search(name):
            return False
        if _ROS_RECORDING.search(name):
            return True
    return (_source_route(path) == "@route:ros2"
            or path == "docs/upstream-experience/OrbbecSDK_ROS2.tsv")


def _profile(root, text, context="", *, explicit=False):
    words, symbols, _ = _parse_query(text)
    words -= _QUESTION_WORDS | _NOISE
    concepts = concept_keys(text)
    term_hints = _heading_terms(text) - _QUESTION_WORDS - _NOISE
    routes = interface_hints(text) or interface_hints(context)
    term_hints.update("@route:" + route for route in routes)
    if explicit and len(routes) == 1 and _PLATFORM_SUPPORT.search(text):
        term_hints.add("@intent:platform-support")
    if _FIELD_REFERENCE.search(text):
        term_hints.add("@intent:field-reference")
    literal_symbols = {("@symbol:" if "." in symbol or "::" in symbol else "") + symbol.casefold()
                       for symbol in symbols if not symbol.startswith("--")}
    literal_symbols.update("@option:" + flag for flag in symbols if flag.startswith("--"))
    literal_symbols.update(token.casefold() for token in re.findall(r"(?<![A-Za-z0-9_])[A-Z][A-Z0-9]{2,}(?![A-Za-z0-9_])", text)
                           if token not in {"SDK", "API", "CLI"})
    return (words, concepts, term_hints, literal_symbols,
            rank_guide_paths(root, text, context=context), related_procedure_terms(root, text))


@lru_cache(maxsize=16384)
def _section_terms(heading):
    hosts, routes, _ = guide_context(heading)
    return (_heading_terms(heading) | concept_keys(heading)
            | {"@host:" + host for host in hosts} | {"@route:" + route for route in routes})


@lru_cache(maxsize=8192)
def _source_route(path):
    if path.startswith(("upstream/OrbbecSDK_ROS1", "knowledge/tasks/ros1-", "knowledge/workflows/ros1")):
        return "@route:ros1"
    if path.startswith(("upstream/OrbbecSDK_ROS2", "knowledge/tasks/ros-", "knowledge/tasks/ros2-")):
        return "@route:ros2"
    if path.startswith(("upstream/pyorbbecsdk/", "knowledge/tasks/python-")):
        return "@route:python"
    if path.startswith("upstream/OrbbecSDK_v2/"):
        return "@route:cpp"
    return ""


def _index_ranks(con, profiles, max_reads, manual_weights, guide_scopes, *, sdk_recording=False,
                 named_sources=False, explicit_queries=False):
    lookup = set()
    for words, concepts, _, symbols, _, procedures in profiles:
        lookup.update(words)
        lookup.update("@citation:" + word for word in words)
        for terms in procedures.values():
            lookup.update(terms)
        lookup.update(concepts)
        lookup.update(symbols)
    matched = _matching_chunk_tokens(con, sorted(lookup))
    metadata = con.execute("SELECT id, doc_path, header, chunk_index, content_kind, part_index FROM chunks").fetchall()
    freq = Counter(word for words in matched.values() for word in words)
    weights = {word: math.log1p((len(metadata) + 1) / (count + 1)) for word, count in freq.items()}
    eligible = set().union(*(guides for _, _, _, _, guides, _ in profiles))
    starts = {row[0]: row[3] - row[5] for row in metadata}
    sectioned = {row[1] for row in metadata if " > " in row[2]}
    path_cache = {}
    candidates = []
    for row in metadata:
        chunk_id, path, header, position, kind, _part = row
        hits = matched.get(chunk_id, set())
        if not hits and (position != 0 or path not in eligible):
            continue
        title, separator, _ = header.partition(" > ")
        leaf = header.rsplit(" > ", 1)[-1] if separator or path not in sectioned else ""
        if path not in path_cache:
            path_cache[path] = _path_terms(path)
        ros_recording = sdk_recording and _ros_recording_passage(path, header)
        candidates.append((chunk_id, path, _section_terms(leaf), _section_terms(title), path_cache[path], hits,
                           position, kind, ros_recording, ros_source_routes(path, header)))

    ranks = []
    sections_by_facet = []
    focused_choices = []
    cited_symbols = {}
    launch_files = {symbol.removeprefix("@symbol:") for profile in profiles for symbol in profile[3]
                    if named_sources and symbol.endswith(".launch.py")}
    # A named file often provides the same parameters that many other
    # model launch files repeat. Variants can still supply a requested
    # field missing from the named source.
    launch_fields = set()
    if launch_files:
        for _, path, _, _, _, hits, _, _, _, _ in candidates:
            if path.rsplit("/", 1)[-1].casefold() in launch_files:
                launch_fields.update(hits)
    for profile, (models, manual_scope), scope in zip(profiles, manual_weights, guide_scopes):
        words, concepts, hints, symbols, guides, procedures = profile
        citations = {"@citation:" + word for word in words}
        result = []
        platform_sections = set()
        identifier_sections = set()
        heading_symbols = {symbol.removeprefix("@symbol:") for symbol in symbols} - {"ros"}
        host_terms = {"@host:" + host for host in scope[0]}
        route_terms = {term for term in hints if term.startswith("@route:")}
        comparison_terms = set().union(*(set(tokenize(name)) for name in models)) if len(models) > 1 else set()
        requested_ros = scope[1] & {"ros1", "ros2"}
        native_routes = hints & _NATIVE_ROUTES
        for chunk_id, path, heading, title, path_terms, hits, position, kind, ros_recording, ros_routes in candidates:
            if ros_recording or not ros_scope_matches(requested_ros, ros_routes):
                continue
            if launch_fields and path.endswith(".launch.py") and len(models) < 2:
                if path.rsplit("/", 1)[-1].casefold() not in launch_files and (hits & symbols) <= launch_fields:
                    continue
            shared = words & hits
            found = concepts & hits
            cited = citations & hits
            contextual = hits & procedures[path] if path in procedures else set()
            if not shared and not found and len(cited) < 2 and len(contextual) < 2 and not (position == 0 and path in guides):
                continue
            lexical = sum(weights[word] for word in sorted(shared)) / max(1, len(shared)) ** 0.4
            heading_concepts = len(concepts & heading)
            header = min(5, len(heading & hints) + heading_concepts)
            path_bonus = min(3, len(path_terms & hints)) + min(2, len(title & hints))
            guide = guides.get(path, 0.0)
            # Retain cross-interface sources. Prefer a relevant passage in the
            # requested wrapper when several layers describe the same action.
            interface_match = _source_route(path) in hints
            exact = len(symbols & hits)
            score = lexical + 3 * len(found) + 2 * header + 1.5 * path_bonus + 5 * exact + 7 * guide + 3 * interface_match
            if kind == "table" and exact and "@intent:field-reference" in hints:
                # Field schemas and option tables give meaning and units. A
                # configuration example may contain the very same identifiers.
                score += 5 * exact
            if len(cited) >= 2:
                score += sum(weights[word] for word in sorted(cited)) / len(cited) ** 0.55
            if contextual:
                local_score = sum(weights[word] for word in sorted(contextual)) / len(contextual) ** 0.55
                score += 0.9 * local_score
            if manual_scope and path.startswith("upstream/manuals/"):
                score *= manual_scope.get(path.rsplit("/", 1)[0], 1.0)
            if kind == "table" and comparison_terms and comparison_terms <= hits:
                # A table that names the requested models side by side is a
                # useful source for comparing documented values and options.
                score += sum(weights[word] for word in sorted(comparison_terms))
            score *= guide_applicability(path, scope)
            # Keep shared camera concepts and cross-language examples visible,
            # but prefer applicable code when the query names one native API.
            heading_routes = heading & _NATIVE_ROUTES
            if (len(native_routes) == 1 and path.startswith("knowledge/")
                    and heading_routes and native_routes.isdisjoint(heading_routes)):
                score *= 0.4
            result.append((-round(score, 6), position, chunk_id, path))
            if ("@intent:platform-support" in hints and path.startswith("knowledge/")
                    and host_terms & heading and route_terms & heading):
                platform_sections.add(chunk_id)
            if explicit_queries and path.startswith("knowledge/") and len(heading_symbols & heading) > 1:
                identifier_sections.add(chunk_id)
        # An explanation and its configuration can occupy different sections
        # of one reference. Apply diminishing returns to repeated documents,
        # rather than exhausting every competing document before a second
        # useful section of the strongest source can be read.
        result.sort()
        doc_counts = Counter()
        section_counts = Counter()
        balanced = []
        for score, position, chunk_id, path in result:
            repetition = doc_counts[path]
            doc_counts[path] += 1
            if len(profiles) > 1 and path in sectioned:
                section = (path, starts[chunk_id])
                repetition += section_counts[section]
                section_counts[section] += 1
            adjusted = score / (1.0 + 0.22 * math.log1p(repetition))
            balanced.append((adjusted, position, chunk_id, path))
        balanced.sort()
        focused_sections = platform_sections or identifier_sections
        focused_choices.append(next((item for item in balanced if item[2] in focused_sections), None))
        ranks.append(balanced[:max_reads * 2])
        # When a guide cites a particular source heading, select a passage
        # inside that heading, including sections split across several chunks.
        scoped = {}
        for _, _, chunk_id, path in result:
            if path.casefold().endswith((".md", ".markdown")):
                key = (path, starts[chunk_id])
                scoped.setdefault(key, chunk_id)
                # A guide can cite two different references from one paragraph.
                # Resolve each section using the clause that names its fields.
                overlap = symbols & matched.get(chunk_id, set())
                if overlap:
                    strength = (len(overlap) / len(symbols), len(overlap))
                    if key not in cited_symbols or strength > cited_symbols[key][0]:
                        cited_symbols[key] = strength, chunk_id
        sections_by_facet.append(scoped)
    for profile, scoped in zip(profiles, sections_by_facet):
        symbols = profile[3]
        for key, (_, chunk_id) in cited_symbols.items():
            if not (symbols & matched.get(scoped.get(key), set())):
                scoped[key] = chunk_id
    ranks = _cross_facet_ranks(ranks)
    # Adjacent evidence queries can favor a broad guide. Keep a section
    # with the requested platform or multiple exact identifiers first.
    for ranking, focused in zip(ranks, focused_choices):
        if focused is not None:
            ranking[:] = [focused, *(item for item in ranking if item[2] != focused[2])][:max_reads * 2]
    return ranks, sections_by_facet, len(metadata), len(matched)


def _cross_facet_ranks(rankings):
    """Use other clauses in a multipart request to resolve close passage matches."""
    if len(rankings) < 3:
        return rankings
    support = Counter()
    ballots = []
    for entries in rankings:
        votes = {}
        for _, _, _, path in entries:
            if path not in votes:
                votes[path] = 1 / (1 + len(votes))
                if len(votes) == 4:
                    break
        support.update(votes)
        ballots.append(votes)

    result = []
    for entries, votes in zip(rankings, ballots):
        # No clause can vote for itself. Retain independent topics by capping
        # the bonus and keeping each clause's own queue of evidence.
        ranked = []
        for score, position, chunk_id, path in entries:
            corroboration = support[path] - votes.get(path, 0)
            adjusted = score * (1 + 0.35 * corroboration / (1 + corroboration))
            ranked.append((adjusted, position, chunk_id, path))
        result.append(sorted(ranked))
    return result


def _linked_section(con, source, target, href, section_ranks, *, requested_ros=frozenset()):
    # An explicit section citation can bridge languages even when its target
    # did not appear among the initial keyword matches. Restrict navigation
    # to the actual indexed document and exact public heading fragment.
    if not source.startswith("knowledge/") or not target:
        return None
    fragment = unquote(urlsplit(href.strip("<>")).fragment).casefold()
    if not fragment:
        return None
    anchor = con.execute(
        "SELECT first_id, first_position FROM anchors WHERE doc_path=? AND fragment=?",
        (target, fragment)).fetchone()
    if not anchor:
        return None
    preferred = section_ranks.get((target, anchor[1]), anchor[0])
    if len(requested_ros) == 1:
        row = con.execute("SELECT header FROM chunks WHERE id=?", (preferred,)).fetchone()
        if row and not ros_scope_matches(requested_ros, ros_source_routes(target, row[0])):
            return None
    if preferred != anchor[0]:
        return preferred
    # A Markdown heading directly followed by a table or code block may
    # have a separate chunk containing only the synthetic context comment.
    # Follow the citation to the actual content, within the same section.
    row = con.execute("SELECT text, part_index, part_count, chunk_index FROM chunks WHERE id=?",
                      (preferred,)).fetchone()
    if row and row[1] + 1 < row[2] and not _CONTEXT.sub("", row[0]).strip():
        sibling = con.execute("SELECT id FROM chunks WHERE doc_path=? AND chunk_index=?",
                              (target, row[3] + 1)).fetchone()
        if sibling:
            return sibling[0]
    return preferred


def _named_workflow(con, query, subqueries):
    """Prefer an explicitly named ordered procedure in the requested interface."""
    routes = interface_hints(query)
    if len(routes) != 1:
        return None
    path = f"knowledge/workflows/{next(iter(routes))}.md"
    rows = con.execute(
        "SELECT id, header, chunk_index FROM chunks WHERE doc_path=? AND part_index=0 "
        "AND instr(text, char(10) || '1. ') > 0", (path,))
    matches = []
    contextual_matches = []
    for chunk_id, heading, position in rows:
        leaf = heading.rsplit(" > ", 1)[-1]
        names = leaf.split(" / ")
        # A protocol name and its operation can be separated by qualifiers,
        # e.g. "GMSL hardware trigger" or "GMSL 主机触发". Require both
        # in the same clause and defer to an explicitly named procedure.
        if len(names) == 2:
            words = [name.split(maxsplit=1) for name in names]
            if (all(len(pair) == 2 for pair in words) and words[0][0] == words[1][0]
                    and re.fullmatch(r"[A-Z][A-Za-z0-9]{2,}", words[0][0])):
                protocol = re.compile(r"(?<![a-z0-9])" + re.escape(words[0][0]) + r"(?![a-z0-9])", re.I)
                for facet, part in enumerate(subqueries):
                    if protocol.search(part) and any(pair[1].casefold() in part.casefold() for pair in words):
                        contextual_matches.append((chunk_id, position, facet))
                        break
        for name in names:
            # Match whole English words. In Chinese a title may appear inside
            # a sentence without any separating whitespace.
            alias = next((pattern for names, pattern in query_concepts(name)
                          if name.casefold() in names), None)
            if alias is None:
                if re.search(r"[\u3400-\u9fff]{3}", name):
                    alias = re.compile(re.escape(name), re.I)
                elif len(name.split()) >= 2:
                    alias = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I)
                else:
                    continue
            for facet, part in enumerate(subqueries):
                if alias.search(part):
                    matches.append((chunk_id, position, facet))
                    break
    matches = matches or contextual_matches
    if len({match[0] for match in matches}) != 1:
        return None
    chunk_id, position, facet = matches[0]
    return chunk_id, position, facet, path


def _workflow_citation_groups(text, query):
    terms = _heading_terms(query) | concept_keys(query)
    for line in _visible(text).splitlines():
        if not re.match(r"^\d+\. ", line):
            # Labelled bullets describe optional outputs of the procedure.
            label = re.match(r"^- \*\*(.+?)\*\*", line)
            if not label or not (terms & (_heading_terms(label[1]) | concept_keys(label[1]))):
                continue
        yield _LINK.finditer(line)


def _workflow_citations(text, query):
    for links in _workflow_citation_groups(text, query):
        yield from links


def _prioritized_workflow_links(con, path, text, query, requested_ros, exclude):
    """Give each step and relevant output a cited passage before following extra links."""
    groups = []
    selected = set(exclude)
    for links in _workflow_citation_groups(text, query):
        group = []
        for link in links:
            target = _resolve(path, link[2])
            linked = _linked_section(con, path, target, link[2], {}, requested_ros=requested_ros)
            if linked and linked not in selected:
                selected.add(linked)
                group.append(linked)
        if group:
            groups.append(group)
    for round_of_links in zip_longest(*groups):
        yield from (chunk_id for chunk_id in round_of_links if chunk_id is not None)


def _workflow_section_parts(con, chunk_id):
    return list(con.execute(
        "SELECT part.id, part.text FROM chunks first JOIN chunks part ON part.doc_path=first.doc_path "
        "AND part.chunk_index>=first.chunk_index AND part.chunk_index<first.chunk_index+first.part_count "
        "WHERE first.id=? ORDER BY part.chunk_index", (chunk_id,)))


def _workflow_section_text(con, chunk_id):
    return "\n".join(text for _, text in _workflow_section_parts(con, chunk_id))


def _next_passage(rankings, positions, served, seen):
    """Cover each question once, then spend additional reads on strong matches."""
    eligible = []
    for facet, ranking in enumerate(rankings):
        pos = positions[facet]
        while pos < len(ranking) and ranking[pos][2] in seen:
            pos += 1
        positions[facet] = pos
        if pos < len(ranking):
            score, _, chunk_id, _ = ranking[pos]
            # First reads preserve the question order. Subsequent choices
            # balance match strength against the number of passages used.
            priority = score / math.sqrt(served[facet]) if served[facet] else facet
            eligible.append((bool(served[facet]), priority, facet, chunk_id))
    if eligible:
        _, _, facet, chunk_id = min(eligible)
        return facet, chunk_id
    return None


def _read_sections(con, root, rankings, sections_by_facet, max_reads, max_chars,
                   workflow=None, query="", *, ros_scopes=None, shared_workflow=None, evidence_queries=None):
    sections = []
    seen = set()
    queued = {}
    table_context = set()
    original_citations = set()
    registry = None
    remaining = max_chars
    fallback = [dict((item[-1], item[2]) for item in reversed(ranks)) for ranks in rankings]
    ranked = {item[2] for ranks in rankings for item in ranks}
    # For guide-to-guide links, retain the target passage that matches the
    # question. Guide citations into upstream originals may bridge languages.
    positions = [0] * len(rankings)
    served = [0] * len(rankings)
    first_choices = defaultdict(set)
    for facet, ranks in enumerate(rankings):
        if ranks:
            first_choices[ranks[0][2]].add(facet)
    follow_count = 0
    continuations = 0
    reference_reads = 0
    workflow_queue = {}
    workflow_reads = 0
    shared_reads = int(shared_workflow is not None)
    followed_by_facet = Counter()
    follow_limit = max_reads // 6
    question_terms = _heading_terms(query)
    evidence_routes = None if evidence_queries is None else [
        {"@route:" + route for route in interface_hints(part)} for part in evidence_queries
    ]
    reads = 0
    while reads < max_reads and remaining:
        from_id = None
        shared = shared_workflow is not None
        # An explicit lookup may share its first-ranked passage with
        # another lookup. Both can use it and move on to the cited source.
        first_pass_read = (first_choices.keys() <= seen if evidence_queries is not None
                           else len(sections) - shared_reads >= len(rankings))
        if shared:
            facet, chunk_id = shared_workflow
            shared_workflow = None
        elif workflow_queue and first_pass_read and workflow_reads < max_reads // 2:
            while workflow_queue:
                linked_id = next(iter(workflow_queue))
                facet, relation = workflow_queue.pop(linked_id)
                if linked_id not in seen:
                    from_id, chunk_id = workflow, linked_id
                    workflow_reads += int(relation == "referenced_by")
                    break
        if not shared and from_id is None and first_pass_read:
            # Exact citations for the requested interface use the same
            # overall budget as ranked passages. They can be found after
            # the allowance for general links and continuations is used.
            candidates = (chunk for chunk in queued if chunk not in seen
                          and (follow_count < follow_limit or chunk in original_citations))
            linked_id = min(candidates, key=lambda chunk: (
                chunk not in table_context, evidence_routes is not None and chunk not in original_citations,
                followed_by_facet[queued[chunk][1]],
                evidence_routes is not None and queued[chunk][2] != "continued_from"), default=None)
            if linked_id is not None:
                from_id, facet, relation = queued.pop(linked_id)
                chunk_id = linked_id
        if not shared and from_id is None:
            choice = _next_passage(rankings, positions, served, seen)
            if choice is None:
                break
            facet, chunk_id = choice
        # A passage independently ranked first for two clauses satisfies a
        # first read for both. Spend later reads on their remaining evidence.
        for covered in first_choices.get(chunk_id, set()) | (set() if shared else {facet}):
            served[covered] += 1
        row = con.execute(_READ_CHUNK, (chunk_id,)).fetchone()
        reads += 1
        if row is None:
            raise RetrievalError("index_corrupt", "ranked chunk is missing; run rebuild")
        path, full_text = row["doc_path"], row["text"]
        seen.add(chunk_id)
        if registry is None and _MANUAL_PAGE_RE.fullmatch(path):
            registry = _load_manuals_registry(root)
        part = full_text[:remaining]
        remaining -= len(part)
        prov = _provenance(row, registry=registry)
        # Knowledge documents use their content hash as a version
        # identifier when the registered source has no released version.
        prov.setdefault("version", row["version"])
        sections.append({
            "id": chunk_id, "path": path, "text": part, "provenance": prov,
            "subquery_index": facet, "truncated": len(part) < len(full_text),
            "chunk_context_complete": not bool(row["incomplete"]),
            "returned_chars": len(part), "chunk_total_chars": len(full_text),
            "next_offset": len(part) if len(part) < len(full_text) else None,
        })
        if (path.startswith("upstream/") and row["sha256"] == (row["expected_sha256"] or "").lower()
                and (row["url"] or "").startswith("https://")
                and not (prov.get("content_form") or prov.get("retrieval_transform"))):
            sections[-1]["pinned_original"] = True
        if from_id is not None:
            sections[-1][relation] = from_id
            if from_id == workflow and relation == "continued_from" and shared_reads:
                sections[-1]["shared_workflow"] = True
            continuations += int(relation == "continued_from")
            reference_reads += int(relation == "referenced_by")
            follow_count += int(from_id != workflow)
            followed_by_facet[facet] += 1
            if from_id == workflow and row["part_index"] == 0 and row["part_count"] > 1:
                # Some indexed tables repeat their caption in a standalone
                # opening passage. Read the table together with that caption.
                caption = _visible(part, preserve_code_spans=True).strip()
                if caption:
                    table = con.execute(
                        "SELECT id FROM chunks WHERE doc_path=? AND chunk_index=? "
                        "AND content_kind='table' AND instr(text, ?) > 0",
                        (path, row["chunk_index"] + 1, caption)).fetchone()
                    if table:
                        workflow_queue.setdefault(table[0], (facet, "referenced_by"))
        elif chunk_id == workflow:
            if shared:
                sections[-1]["shared_workflow"] = True
            requested_ros = ros_scopes[facet] if ros_scopes else frozenset()
            parts = _workflow_section_parts(con, workflow)
            # Read the ordered steps before supporting references. Each part
            # retains its own provenance and uses the caller's read budget.
            for part_id, text in parts[1:]:
                if re.search(r"(?m)^\d+\. ", _visible(text)):
                    workflow_queue.setdefault(part_id, (facet, "continued_from"))
            text = "\n".join(text for _, text in parts)
            for linked in _prioritized_workflow_links(con, path, text, query, requested_ros,
                                                      seen | workflow_queue.keys()):
                workflow_queue[linked] = (facet, "referenced_by")
        elif path.endswith((".md", ".markdown")) and (follow_count < follow_limit or evidence_routes is not None):
            # A heading can span separate prose, table and code chunks. If
            # this is the best match for the facet, read its missing context
            # before following citations, within the same read/size limits.
            if follow_count < follow_limit and chunk_id == rankings[facet][0][2] and row["part_count"] > 1:
                first = row["chunk_index"] - row["part_index"]
                # In a long procedure the matching table or example may omit
                # the heading's prerequisites. Read its opening when the rest
                # cannot fit in the remaining follow-up reads.
                count = row["part_count"] if row["part_count"] <= follow_limit - follow_count + 1 else 1
                siblings = con.execute(
                    "SELECT id, length(text), content_kind FROM chunks WHERE doc_path=? AND chunk_index>=? "
                    "AND chunk_index<? ORDER BY chunk_index", (path, first, first + count))
                missing = [(other, size, kind) for other, size, kind in siblings if other not in seen]
                required_chars = sum(size for _, size, _ in missing)
                if required_chars <= remaining:
                    for other, _, _ in missing:
                        queued.setdefault(other, (chunk_id, facet, "continued_from"))
                    # A table under a subheading may rely on definitions or
                    # applicability notes in the document's opening prose.
                    # Only follow an opening that also matched the query.
                    if (first and len(missing) < follow_limit - follow_count
                            and (row["content_kind"] == "table" or any(kind == "table" for _, _, kind in missing))):
                        intro = con.execute(
                            "SELECT id, text FROM chunks WHERE doc_path=? AND chunk_index=0 "
                            "AND content_kind='text' AND part_count=1 AND length(text)<=?",
                            (path, remaining - required_chars)).fetchone()
                        if (intro and intro[0] in ranked and intro[0] not in seen
                                and not re.search(r"(?m)^\*\*(?:入口|Entry points?)\*\*", intro[1], re.I)):
                            queued.setdefault(intro[0], (chunk_id, facet, "continued_from"))
                            table_context.add(intro[0])
                            table_context.update(other for other, _, _ in missing)
            requested_ros = ros_scopes[facet] if ros_scopes else frozenset()
            for line in _visible(part).splitlines():
                for link in _LINK.finditer(line):
                    target = _resolve(path, link[2])
                    linked = fallback[facet].get(target)
                    anchored = "#" in link[2]
                    priority_original = False
                    if target and anchored and (linked or target == path or (
                            target.startswith("upstream/") and
                            (target.casefold().endswith((".md", ".markdown")) or question_terms & _heading_terms(line)))):
                        linked = _linked_section(con, path, target, link[2], sections_by_facet[facet],
                                                 requested_ros=requested_ros)
                        if evidence_routes is not None and target.startswith("upstream/"):
                            source_route = _source_route(target)
                            routes = evidence_routes[facet]
                            priority_original = not routes or not source_route or source_route in routes
                    if (linked and linked not in seen and (target != path or anchored)
                            and (follow_count < follow_limit or priority_original)):
                        queued.setdefault(linked, (chunk_id, facet, "referenced_by"))
                        if priority_original:
                            original_citations.add(linked)
    return sections, reads, max_chars - remaining, reference_reads, continuations


def research(root, index, query, *, max_reads=DEFAULT_RESEARCH_READS, max_chars=DEFAULT_RESEARCH_CHARS,
             provenance_mode="inline", evidence_queries=None):
    """Return true indexed source chunks with bounded reads and character use.

    Results cover aspects of the query on a best-effort basis. A returned
    section is evidence for the reader to evaluate, not an assembled answer.
    Supply independent evidence queries to scope each lookup explicitly.
    """
    provenance_mode = _validate_provenance_mode(provenance_mode)
    _parse_query(query)
    if evidence_queries is not None:
        if not isinstance(evidence_queries, list) or not evidence_queries:
            raise RetrievalError("invalid_argument", "evidence_queries must be a non-empty list of query strings")
        for part in evidence_queries:
            _parse_query(part)
        evidence_queries = [part.strip() for part in evidence_queries]
    max_reads = _bounded_int("max_reads", max_reads, DEFAULT_RESEARCH_READS, 1)
    max_chars = _bounded_int("max_chars", max_chars, DEFAULT_RESEARCH_CHARS, 1)
    query = query.strip()
    root = Path(root).resolve()
    con, meta = _require_fresh(root, Path(index))
    try:
        con.execute("BEGIN")
        result = _discover(con, root, query, meta, max_reads, max_chars,
                           focus_sections=True, evidence_queries=evidence_queries)
        origins = {}
        requested_ros = set().union(*(guide_context(part)[1] for part in (query, *result["subqueries"])))
        requested_ros &= {"ros1", "ros2"}
        citations = cited_public_sources(
            con, result["sections"], "text", max_reads, origins=origins,
            include_target=lambda path: ros_scope_matches(requested_ros, ros_source_routes(path)))
        if citations:
            result["cited_sources"] = citations
        _attach_local_evidence(result, citations, origins)
    except sqlite3.DatabaseError as exc:
        raise RetrievalError("index_corrupt", f"index unreadable ({exc}); run rebuild") from exc
    finally:
        con.close()
    for section in result["sections"]:
        text = section["text"]
        opening, _, body = text.partition("\n")
        header = section["provenance"]["header"]
        leaf = header.rsplit(" > ", 1)[-1]
        # The index repeats the heading so chunks can be read alone. Research
        # already sends it with every passage's citation. Preserve the actual
        # passage and keep continuation offsets relative to the indexed chunk.
        if body.strip() and any(opening == _header_line(name, source_file)
                                for name in (header, leaf) for source_file in (False, True)):
            content = body.lstrip("\n")
            section["text_start_in_chunk"] = len(text) - len(content)
            section["text"] = content
            section["returned_chars"] = len(content)
    result["cost"]["selection_chars"] = result["cost"]["chars"]
    result["cost"]["chars"] = sum(section["returned_chars"] for section in result["sections"])
    # Present the reuse and follow-up information before the source excerpts.
    leading = ("evidence_by_query", "cited_sources")
    ordered = {key: result[key] for key in leading if key in result}
    ordered.update(result)
    return _with_provenance_mode(ordered, provenance_mode, "sections")


def _attach_local_evidence(result, citations, origins):
    """Point each lookup to returned originals and exact linked local reads."""
    originals = {s["id"] for s in result["sections"] if s.get("pinned_original") and not s["truncated"]}
    for lookup in result["evidence_by_query"]:
        requested_ros = guide_context(lookup.get("query", result["query"]))[1] & {"ros1", "ros2"}
        supporting = set(lookup["passage_ids"])
        returned = supporting & originals
        local = {}
        for name, source in citations.items():
            if "#" not in name or not (origins[name] & supporting):
                continue
            if not ros_scope_matches(requested_ros, ros_source_routes(name.split("#", 1)[0])):
                continue
            chunk = source["chunk_id"]
            if chunk in originals or source.get("in_response"):
                returned.add(chunk)
            else:
                local[chunk] = None
        if returned:
            lookup["original_passage_ids"] = [s["id"] for s in result["sections"] if s["id"] in returned]
        if local:
            lookup["local_read_ids"] = list(local)


def _discover(con, root, query, meta, max_reads=DEFAULT_RESEARCH_READS, max_chars=DEFAULT_RESEARCH_CHARS, *,
              focus_sections=False, evidence_queries=None):
    """Discover and read related sources on the caller's index snapshot."""
    subqueries = evidence_queries if evidence_queries is not None else _facets(query)
    comparison = False
    if focus_sections and evidence_queries is None:
        compared = _comparison_facets(subqueries)
        comparison = compared != subqueries
        subqueries = compared
    if evidence_queries is None:
        model_scope = _manual_model_scope(con, query)
        # Keep a joint reading for clauses that refer to a model named
        # only in the opening without carrying it into a different clause.
        if model_scope[0] and len(subqueries) > 1:
            subqueries = [query, *subqueries]
        scopes = [_manual_model_scope(con, part) if model_scope[0] and part != query else model_scope
                  for part in subqueries]
        guide_scopes = [guide_context(query)] * len(subqueries)
        profiles = [_profile(root, part, query) for part in subqueries]
    else:
        scopes = [_manual_model_scope(con, part) for part in subqueries]
        guide_scopes = [guide_context(part) for part in subqueries]
        profiles = [_profile(root, part, explicit=True) for part in subqueries]
    sdk_recording = bool(evidence_queries is None and focus_sections
                         and _SDK_RECORDING.search(query) and not _ROS_RECORDING.search(query))
    rankings, sections_by_facet, indexed, matched = _index_ranks(
        con, profiles, max_reads, scopes, guide_scopes, sdk_recording=sdk_recording,
        named_sources=focus_sections and evidence_queries is None,
        explicit_queries=evidence_queries is not None)
    if sdk_recording and any(not ranked for ranked in rankings):
        rankings, sections_by_facet, indexed, matched = _index_ranks(
            con, profiles, max_reads, scopes, guide_scopes, named_sources=focus_sections)
    if comparison or evidence_queries is not None:
        # Splitting also splits the scoring vocabulary. Keep one side rich
        # in identifiers from taking the additional reads from the other.
        for ranking in rankings:
            if ranking and (best := abs(ranking[0][0])):
                ranking[:] = [(score / best, position, chunk_id, path)
                              for score, position, chunk_id, path in ranking]
    if str(indexed) != meta.get("n_chunks"):
        raise RetrievalError("index_corrupt", "chunk count does not match index metadata; run rebuild")
    named = _named_workflow(con, query, subqueries) if evidence_queries is None else None
    workflow = None
    shared_workflow = None
    if named:
        workflow, position, facet, path = named
        ranking = rankings[facet]
        ranking.insert(0, (ranking[0][0] if ranking else -1, position, workflow, path))
    elif evidence_queries is not None and max_reads > len(subqueries):
        # An explicitly requested procedure still applies when the caller
        # asks for additional facts separately. Leave the facet rankings intact.
        named = _named_workflow(con, query, [query, *subqueries])
        if named:
            candidate, _, matched_facet, _ = named
            first_reads = {entry[0][2] for entry in rankings if entry} | {candidate}
            ids = ",".join("?" for _ in first_reads)
            char_count, = con.execute(f"SELECT sum(length(text)) FROM chunks WHERE id IN ({ids})",
                                      tuple(first_reads)).fetchone()
            if char_count <= max_chars:
                workflow = candidate
                shared_workflow = max(0, matched_facet - 1), workflow
    sections, reads, chars, follow_count, continuations = _read_sections(
        con, root, rankings, sections_by_facet, max_reads, max_chars, workflow, query,
        ros_scopes=[scope[1] & {"ros1", "ros2"} for scope in guide_scopes], shared_workflow=shared_workflow,
        evidence_queries=evidence_queries)
    result = {
        "query": query, "subqueries": subqueries, "sections": sections,
        "source_manifest_sha256": meta.get("manifest_sha256"),
        "scope": "bounded local source discovery and readback; passages require interpretation",
        "cost": {
            "reads": reads, "chars": chars, "index_snapshots": 1,
            "indexed_chunks": indexed, "token_matched_chunks": matched, "reference_reads": follow_count,
            "continuation_reads": continuations, "max_reads": max_reads, "max_chars": max_chars,
        },
    }
    if focus_sections or evidence_queries is not None:
        # The first-ranked passage may have been read on behalf of several
        # queries. Reuse ranked sibling passages from the same guide topic
        # too, so their original citations can support related explicit facts.
        guide_topics = {
            section["id"]: (section["path"], section["provenance"]["header"].rsplit(" > ", 1)[0])
            for section in sections if section["path"].startswith("knowledge/")
            and " > " in section["provenance"]["header"]
        } if evidence_queries is not None else {}
        result["evidence_by_query"] = []
        for facet, (part, ranking) in enumerate(zip(subqueries, rankings)):
            first_id = ranking[0][2] if ranking else None
            shared = {first_id}
            if first_id in guide_topics:
                shared.update(item[2] for item in ranking if guide_topics.get(item[2]) == guide_topics[first_id])
            passage_ids = [section["id"] for section in sections
                           if section["id"] in shared or (
                               section["subquery_index"] == facet and not section.get("shared_workflow"))]
            evidence = {"query": part} if evidence_queries is not None else {"subquery_index": facet}
            evidence["passage_ids"] = passage_ids
            if not passage_ids:
                evidence["read_status"] = "budget_exhausted" if ranking else "no_index_match"
            result["evidence_by_query"].append(evidence)
    return result
