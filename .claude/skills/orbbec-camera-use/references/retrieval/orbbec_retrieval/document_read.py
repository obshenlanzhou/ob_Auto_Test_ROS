"""Original UTF-8 document reads, gated by the same verified retrieval index."""
from bisect import bisect_right
import json
from pathlib import Path
import re
import sqlite3

from .camera_terms import concept_keys, frame_rates
from .document_navigation import _github_citation_url, cited_guide_read, pinned_source_citation


_NOTE_LABEL = re.compile(r"^\s*(?:>\s*)?\[([\w^.-]+)\]\s*(?::|(?=\s|$))")
_NOTE = re.compile(r"^\s*(?:>\s*)?(?:note\b|注[:：])|\b(?:only|requires?|limited)\b|仅|须满足", re.I)
_TABLE_CAPTION = re.compile(r"^\s*(?:Table(?:\s+[0-9]|:)|表\s*[0-9])", re.I)
_TABLE_DIVIDER = re.compile(r"^\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*$")
_OMISSION = "\n[…]\n"


def _verified_text(root, doc_path, digest):
    from . import core
    path = (root / doc_path).resolve()
    if not path.is_relative_to(root):
        raise core.RetrievalError('invalid_document_path', 'indexed document resolves outside reference root')
    manual = core._MANUAL_PAGE_RE.fullmatch(doc_path)
    if manual:
        from . import manuals
        _, _, _, verified_path, raw = manuals.read_page_source(root, manual[1], int(manual[2]))
        if verified_path != path:
            raise core.RetrievalError('invalid_source', 'manual record and indexed page identify different files')
    else:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise core.RetrievalError('source_unreadable', 'indexed source cannot be read') from exc
    if core.sha256_bytes(raw) != digest:
        raise core.RetrievalError('index_stale', 'source changed since indexing; search again to refresh')
    try:
        return core.reference_view.content(root, doc_path, raw).decode('utf-8')
    except UnicodeDecodeError as exc:
        raise core.RetrievalError('unsupported_document', 'document scope requires UTF-8; use chunks or manual rendering') from exc


def _section_lines(lines, first, last):
    from . import core
    if not 1 <= first <= last <= len(lines):
        raise core.RetrievalError('index_corrupt', 'section outside the verified original source')
    return lines[first - 1:last]


def _merge_ranges(ranges):
    merged = []
    for first, last in sorted(ranges):
        if merged and first <= merged[-1][1] + 1:
            merged[-1] = merged[-1][0], max(last, merged[-1][1])
        else:
            merged.append((first, last))
    return merged


def _text_for_ranges(lines, ranges):
    return _OMISSION.join("".join(lines[first - 1:last]) for first, last in ranges)


def _matching_table_rows(lines, first, last, query):
    """Keep a matched key with its table columns even when the key already appeared in prose."""
    query = " ".join(query.casefold().split())
    heading = None
    matches = {}
    for number, line in enumerate(lines[first - 1:last], first):
        if _TABLE_DIVIDER.fullmatch(line) and number > first and lines[number - 2].lstrip().startswith("|"):
            heading = number - 1
        elif heading is not None and line.lstrip().startswith("|"):
            key = " ".join(line.lstrip().split("|", 2)[1].strip(" `").casefold().split())
            if key and re.search(r"(?<![a-z0-9_])" + re.escape(key) + r"(?![a-z0-9_])", query):
                matches[number] = heading, heading + 1
        else:
            heading = None
    return matches


def _additional_evidence_ranges(lines, first, last, hit, budget, query):
    """Keep the ranked source lines and the same section's complementary evidence."""
    from .core import _QUESTION_WORDS, _parse_query, tokenize
    from .research import _NOISE

    _, identifiers, _ = _parse_query(query)
    identifiers = {word.casefold() for word in identifiers}

    def features(text, *, query_text=False):
        words = set(tokenize(text)) - _QUESTION_WORDS - _NOISE
        scoped = concept_keys(text) | {"@fps:" + rate for rate in frame_rates(text, infer_short=query_text)}
        return words | scoped

    requested = features(query, query_text=True)

    def line_features(line):
        terms = features(line) & requested
        if _NOTE.search(line):
            terms |= {"@condition:" + term for term in terms if term.startswith("@") or term in identifiers}
        return terms

    prov = hit["provenance"]
    anchor = (prov["start_line"], prov["end_line"])
    original = _text_for_ranges(lines, [anchor])
    covered = features(original) & requested
    covered.update(term for line in original.splitlines() for term in line_features(line))
    references = set()
    candidates = []
    table = None
    tables = {}
    evidence_lines = []
    section = lines[first - 1:last]
    matching_rows = _matching_table_rows(lines, first, last, query)
    for number, line in enumerate(section, first):
        if _TABLE_CAPTION.match(line):
            table = number
        tables[number] = table
        if anchor[0] <= number <= anchor[1]:
            refs = re.findall(r"\[([\w^.-]+)\](?!\()", line)
            references.update((None if label.startswith("^") else table, label) for label in refs)
            if refs or line_features(line) or _NOTE.search(line):
                evidence_lines.append(number)
    for number, line in enumerate(section, first):
        if anchor[0] <= number <= anchor[1] or not line.strip():
            continue
        terms = line_features(line)
        table = tables[number]
        match = _NOTE_LABEL.match(line)
        label = (None if match[1].startswith("^") else table, match[1]) if match else None
        attached = label in references
        columns = matching_rows.get(number)
        if not attached and columns is None and terms <= covered:
            continue
        # Preserve the table caption when a note or row belongs to a different table.
        span = [(number, number)]
        if table is not None:
            span.append((table, table))
        if columns is not None:
            span.append(columns)
        exact = sum(term.startswith("@") for term in terms - covered)
        priority = (attached, columns is not None, exact, bool(_NOTE.search(line)), len(terms - covered),
                    len(terms), -abs(number - anchor[0]))
        candidates.append((priority, terms, span, label if attached else None, columns is not None))

    selected = []
    current_anchor = anchor
    if hit['content_kind'] == 'text' and evidence_lines:
        first_evidence = evidence_lines[0]
        # When the response has no spare space, trim only the unused edges of
        # the original prose hit. Keep its matching lines and any table caption.
        caption = tables[first_evidence] or first_evidence
        compact_anchor = max(anchor[0], min(caption, first_evidence)), evidence_lines[-1]
        if not (features(original) & requested) <= features(_text_for_ranges(lines, [compact_anchor])):
            compact_anchor = anchor
    else:
        compact_anchor = anchor
    for _, terms, span, label, matching_row in sorted(candidates, key=lambda item: item[0], reverse=True):
        if label not in references and not matching_row and terms <= covered:
            continue
        proposed = _merge_ranges([current_anchor, *selected, *span])
        size = len(_text_for_ranges(lines, proposed))
        if size > budget and current_anchor != compact_anchor:
            proposed = _merge_ranges([compact_anchor, *selected, *span])
            size = len(_text_for_ranges(lines, proposed))
            if size <= budget:
                current_anchor = compact_anchor
        if size <= budget:
            selected.extend(span)
            covered.update(terms)
            references.discard(label)
    return _merge_ranges([current_anchor, *selected]) if selected else None


def complete_page_sections(con, root, results, spare, *, query=""):
    """Use spare budget for complete sections or additional evidence in the hit section."""
    documents = {}
    shown = set()
    for hit in results:
        prov = hit['provenance']
        path = prov['path']
        if prov['part_count'] <= 1 or Path(path).suffix.lower() not in ('.md', '.markdown', '.mdx'):
            continue
        span = con.execute(
            'SELECT s.start_line,s.end_line FROM chunks c JOIN source_sections s ON s.doc_path=c.doc_path '
            'AND s.first_position=c.chunk_index-c.part_index WHERE c.id=?', (hit['id'],)).fetchone()
        if span is None:
            from .core import RetrievalError
            raise RetrievalError('index_corrupt', 'indexed source section is missing; rebuild')
        first, last = span
        identity = path, first, last
        if identity in shown:
            continue
        if path not in documents:
            documents[path] = _verified_text(root, path, prov['sha256']).splitlines(keepends=True)
        lines = documents[path]
        excerpt = "".join(_section_lines(lines, first, last))
        budget = hit["excerpt_chars"] + spare
        complete = len(excerpt) <= budget
        scope = "section"
        ranges = [(first, last)]
        if not complete:
            ranges = _additional_evidence_ranges(lines, first, last, hit, budget, query)
            if not ranges:
                continue
            first, last = ranges[0][0], ranges[-1][1]
            excerpt = _text_for_ranges(lines, ranges)
            scope = "section_range" if len(ranges) == 1 else "section_ranges"
            hit["excerpt_ranges"] = [{"start_line": lo, "end_line": hi} for lo, hi in ranges]
        shown.add(identity)
        spare -= len(excerpt) - hit["excerpt_chars"]
        hit.update(excerpt=excerpt, excerpt_chars=len(excerpt), excerpt_scope=scope,
                   excerpt_truncated=not complete, context_complete=complete,
                   excerpt_start_in_chunk=None, excerpt_end_in_chunk=None)
        # The opaque ID continues to locate the original ranking anchor. The
        # displayed citation covers the exact source lines returned by scope=section.
        prov.update(start_line=first, end_line=last, source_range_scope=(
            "original local UTF-8 source ranges; intervening lines omitted" if len(ranges) > 1
            else "original local UTF-8 section lines"))
        if 'document_start_line' in prov:
            prov.update(document_start_line=first, document_end_line=last)
        if prov.get("url") and prov["citation"] != prov["url"] and "#L" in prov["citation"]:
            # The original hit already carries a verified GitHub citation.
            # Cite the displayed range after expansion, or use the file URL
            # with excerpt_ranges when the displayed evidence is disjoint.
            citation = _github_citation_url({
                "source_url": prov["url"], "commit": prov["commit"], "line_start": first, "line_end": last,
            }) if len(ranges) == 1 else None
            prov["citation"] = citation or prov["url"]


def read_document(root, index_dir, chunk_id, document_path, max_chars, offset, *, scope="document"):
    from . import core
    root = Path(root).resolve()
    con, _ = core._require_fresh(root, Path(index_dir))
    try:
        selector, value = ('c.id', chunk_id) if chunk_id is not None else ('c.doc_path', document_path)
        row = con.execute(
            'SELECT c.doc_path, c.chunk_index, c.part_index, c.header, d.source_id, d.repository, d.version, d."commit", '
            'd.url, d.sha256, d.expected_sha256, d.kind, d.source_meta FROM chunks c JOIN documents d ON d.path=c.doc_path '
            f'WHERE {selector}=? ORDER BY c.chunk_index LIMIT 1', (value,)).fetchone()
        if row is None:
            code = 'unknown_chunk_id' if chunk_id is not None else 'unknown_document'
            raise core.RetrievalError(code, 'source absent from index; locate it with search or API/manual tools')
        row = dict(row)
        if scope == 'section':
            span = con.execute(
                'SELECT start_line,end_line FROM source_sections WHERE doc_path=? AND first_position=?',
                (row['doc_path'], row['chunk_index'] - row['part_index'])).fetchone()
            if span is None:
                raise core.RetrievalError('index_corrupt', 'indexed source section is missing; rebuild')
        text = _verified_text(root, row['doc_path'], row['sha256'])
        document_chars = len(text)
        base_line = 1
        section_info = {}
        if scope == 'section':
            base_line, last_line = span
            lines = _section_lines(text.splitlines(keepends=True), base_line, last_line)
            text = ''.join(lines)
            # Track source line starts for pages that split a CRLF.
            line_starts = []
            pos = 0
            for line in lines:
                line_starts.append(pos)
                pos += len(line)
            section_info = {'section_header': row['header'], 'section_start_line': base_line,
                            'section_end_line': last_line, 'section_total_chars': len(text)}
        if offset > len(text):
            raise core.RetrievalError('offset_out_of_range', f'offset {offset} exceeds {scope} length {len(text)}')
        part = text[offset:offset+max_chars]
        citations = cited_guide_read(con, row['doc_path'], part, core.DEFAULT_LIMIT)
    except sqlite3.DatabaseError as exc:
        raise core.RetrievalError('index_corrupt', f'index unreadable ({exc}); run rebuild') from exc
    finally:
        con.close()
    manual = core._MANUAL_PAGE_RE.fullmatch(row['doc_path'])
    end = offset + len(part)
    next_offset = end if end < len(text) else None
    try:
        source_meta = json.loads(row['source_meta'] or '{}')
    except (ValueError, TypeError) as exc:
        raise core.RetrievalError('index_corrupt', 'invalid document metadata; rebuild') from exc
    provenance = {key: row[key] for key in ('source_id', 'repository', 'version', 'commit', 'url', 'sha256', 'kind')}
    provenance.update({
        'path': row['doc_path'], 'citation': row['url'] or row['doc_path'], 'source_metadata': source_meta,
        'start_line': text.count('\n', 0, offset) + 1,
        'end_line': text.count('\n', 0, max(offset, end-1)) + 1,
        'source_range_scope': 'original local UTF-8 source lines; not chunk-rendered offsets',
    })
    if scope == 'section':
        provenance['start_line'] = base_line - 1 + bisect_right(line_starts, offset)
        provenance['end_line'] = base_line - 1 + bisect_right(line_starts, max(offset, end - 1))
    if manual:
        provenance.update(core._manual_provenance(manual[1], row['doc_path'], row['sha256'],
                                                   core._load_manuals_registry(root)))
    elif part:
        provenance["citation"] = pinned_source_citation(
            row, source_meta, provenance["start_line"], provenance["end_line"])
    return {
        'scope': scope, **section_info, 'document_path': row['doc_path'], 'text_form': 'original_utf8_source',
        **({'cited_sources': citations} if citations else {}),
        'text': part, 'offset': offset, 'returned_chars': len(part), 'document_total_chars': document_chars,
        'next_offset': next_offset, 'truncated': next_offset is not None,
        'context_complete': offset == 0 and next_offset is None,
        'provenance': provenance, 'rebuild_required': False,
        'reading_note': f'Keep scope={scope} and the same selector while paging; offsets are local to the {scope}. '
                        'HTML returns original source lines, which may contain adjacent elements on the same line.',
    }
