"""Score issue citations using the prose or table row that actually cites them."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import math
import re

from .document_navigation import _LINK, _visible
from .field_ranking import _features

_THREAD = re.compile(r"https://github\.com/orbbec/([\w.-]+)/(?:issues|pull)/([1-9]\d*)(?:[/?#][^\s<>]*)?", re.I)
_MARKER = re.compile(r"(?<![\w/])#([1-9]\d*)\b")
_BLOCK_BOUNDARY = re.compile(r"^(?:\s*(?:[-+*]|\d+[.)])\s+|\s*\|)")
_SENTENCE = re.compile(r"(?<=[。！？；])|(?<=[.!?;])\s+")
_INLINE_TAG = re.compile(r"<[^>]+>")
_HEADING = re.compile(r"^\s*#+\s+")


@dataclass(frozen=True)
class CasePassageMatch:
    reference: str
    chunk_id: str
    path: str
    heading: str
    url: str
    excerpt: str
    score: float
    coverage: float
    matched_terms: int


def _blocks(text):
    pending = []
    for line in _visible(text, preserve_code_spans=True).splitlines():
        line = line.strip()
        if not line or _BLOCK_BOUNDARY.match(line) or _HEADING.match(line):
            if pending:
                yield " ".join(pending)
                pending = []
        if _HEADING.match(line):
            yield None
        elif line:
            pending.append(line)
    if pending:
        yield " ".join(pending)


def _links(block):
    for link in _LINK.finditer(block):
        url = link[2].strip("<>")
        thread = _THREAD.fullmatch(url)
        if thread:
            repo, number = thread.groups()
            yield f"{repo.casefold()}#{number}", number, url, link[1]


def _prose(block):
    visible = _LINK.sub("", block)
    return _INLINE_TAG.sub("", visible).strip(" |·-;,，")


@lru_cache(maxsize=8192)
def _cited_passages(text):
    passages = []
    previous = ""
    for block in _blocks(text):
        if block is None:
            previous = ""
            continue
        links = list(_links(block))
        prose = _prose(block)
        if not links:
            previous = prose
            continue
        references = {reference for reference, _, _, _ in links}
        number_counts = Counter(reference.rsplit("#", 1)[1] for reference in references)
        clauses = [clause.strip(" |·-;,，") for clause in _SENTENCE.split(prose) if clause.strip()]
        for reference, number, url, label in links:
            anchored = [clause for clause in clauses if number_counts[number] == 1
                        and {number} == number_counts.keys() & set(_MARKER.findall(clause))]
            if anchored:
                local = " ".join(anchored) if len(references) > 1 else prose
                attribution = 1.0
            elif len(references) == 1:
                local = prose or (previous if not _BLOCK_BOUNDARY.match(previous) else "")
                attribution = 1.0 if prose else 0.8
            else:
                # A grouped list of links only weakly attributes shared prose.
                local = prose
                attribution = 1 / math.sqrt(len(references))
            local = _MARKER.sub("", local).strip()
            label = _MARKER.sub("", label).strip(" ·-")
            if local or label:
                passages.append((reference, url, local, label, attribution))
        previous = ""
    return tuple(passages)


@lru_cache(maxsize=8192)
def _context_features(text):
    return _features(text)


def score_case_passages(query, guide_rows, known_case_refs):
    """Return relevant original guide passages for indexed report identities.

    Guide rows supply id, doc_path, header and text. The known references are
    repository-and-number identities. Each excerpt is passage-local ranking
    context. Use the chunk ID to read the unchanged source.
    """
    refs = {reference.casefold(): reference for reference in known_case_refs}
    terms = _features(query)
    if not refs or not terms:
        return []

    candidates = []
    frequencies = Counter()
    for row in guide_rows:
        path = row["doc_path"]
        if not path.startswith("knowledge/") or "https://github.com/" not in row["text"]:
            continue
        heading = row["header"].rsplit(" > ", 1)[-1]
        title_terms = _context_features(heading)
        for reference, url, excerpt, label, attribution in _cited_passages(row["text"]):
            if reference not in refs:
                continue
            body_terms = _context_features(excerpt)
            label_terms = _context_features(label)
            matches = terms.keys() & (body_terms.keys() | label_terms.keys())
            if not matches:
                continue
            frequencies.update(matches)
            candidates.append((row["id"], path, heading, refs[reference], url, excerpt or label,
                               attribution, title_terms, body_terms, label_terms, matches))

    weights = {term: terms[term] * math.log1p((len(candidates) + 1) / count)
               for term, count in frequencies.items()}
    total = sum(weights.values())
    results = {}
    for chunk_id, path, heading, reference, url, excerpt, attribution, title, body, label, matches in candidates:
        overlap = sum(weights[term] for term in sorted(matches))
        score = sum(weights[term] * (attribution * body.get(term, 0) + 0.65 * label.get(term, 0)
                                    + 0.25 * title.get(term, 0)) for term in sorted(matches))
        score /= 1 + 0.12 * math.log1p(len(body) / 60)
        hit = CasePassageMatch(reference, chunk_id, path, heading, url, excerpt, score, overlap / total,
                               len(matches))
        key = reference, chunk_id
        if key not in results or results[key].score < score:
            results[key] = hit
    return sorted(results.values(), key=lambda row: (-row.score, -row.coverage, row.reference, row.chunk_id))
