"""Lead-section navigation from existing search rows; no inferred links or new index."""
import posixpath
import re
from urllib.parse import unquote, urlsplit

_CONTEXT = re.compile(r'<!-- context \(from document headings\): .*? -->\s*')
_CODE = re.compile(r'(`+)(.*?)\1', re.DOTALL)
_LINK = re.compile(r'(?<![!\\])\[([^\]\n]+)\]\(\s*(<[^>]+>|[^\s)]+)(?:\s+["\'][^\n]*?["\'])?\s*\)')


def is_markdown_path(path):
    """Sphinx exports Markdown source files with an added .txt suffix."""
    path = path.casefold()
    return path.endswith((".md", ".markdown", ".mdx")) or "/_sources/" in path and path.endswith(".md.txt")


def _visible(text, *, preserve_code_spans=False):
    lines, fence = [], None
    for line in _CONTEXT.sub('', text).splitlines():
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})', line)
        if marker and fence is None:
            fence = marker[1]
        elif marker and fence and marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
            fence = None
        elif fence is None:
            lines.append(line)
    visible = '\n'.join(lines)
    return visible if preserve_code_spans else _CODE.sub('', visible)


def _resolve(source, target):
    try:
        url = urlsplit(target.strip('<>'))
    except ValueError:
        return None
    if not url.path and url.fragment and not (url.scheme or url.netloc or url.query):
        return source
    path = unquote(url.path)
    if url.scheme or url.netloc or not path or path.startswith('/') or any(c in path for c in ('\\', ':', '\x00')):
        return None
    path = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    return None if path == '..' or path.startswith('../') else path


def heading_slug(header):
    leaf = header.rsplit(" > ", 1)[-1].casefold()
    return re.sub(r"[^\w\s-]", "", leaf).strip().replace(" ", "-")


_ANCHOR_TAG = r"""^ {0,3}<a\s+(?:id|name)=["']([^"'<>]+)["']\s*>\s*</a>[ \t]*$"""
_ANCHOR_LINE = re.compile(_ANCHOR_TAG, re.I | re.M)
_HEADING_LINE = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)$")


def _heading_aliases(text):
    pending = []
    for line in text.splitlines():
        anchor = _ANCHOR_LINE.fullmatch(line)
        if anchor:
            pending.append(anchor[1].casefold())
        elif line.strip():
            heading = _HEADING_LINE.match(line)
            if heading:
                for alias in dict.fromkeys(pending):
                    yield alias, heading[1]
            pending.clear()


_LINE_ANCHOR = re.compile(r"l([1-9][0-9]{0,8})(?:-l([1-9][0-9]{0,8}))?")


def _github_citation_url(source):
    """Link to verified lines in a registered GitHub source pinned by commit."""
    commit = source['commit']
    if not isinstance(commit, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", commit):
        return None
    try:
        url = urlsplit(source['source_url'])
    except ValueError:
        return None
    if url.scheme != "https" or url.query:
        return None
    parts = url.path.lstrip("/").split("/")
    if url.netloc == "raw.githubusercontent.com" and len(parts) >= 4 and parts[2] == commit:
        path = "/".join([*parts[:2], "blob", *parts[2:]])
    elif url.netloc == "github.com" and len(parts) >= 5 and parts[2:4] == ["blob", commit]:
        path = "/".join(parts)
    else:
        return None
    first, last = source['line_start'], source['line_end']
    if not isinstance(first, int) or not isinstance(last, int) or not 1 <= first <= last:
        return None
    if first == last:
        return f"https://github.com/{path}#L{first}"
    return f"https://github.com/{path}#L{first}-L{last}"


def pinned_source_citation(row, source_meta, first, last):
    """Cite indexed lines only when the source is a verified original."""
    url = row["url"]
    path = row["doc_path"]
    if (path.startswith("upstream/") and row["sha256"] == (row["expected_sha256"] or "").lower()
            and url and source_meta.get("upstream_sha256", row["sha256"]) == row["sha256"]
            and not (source_meta.get("content_form") or source_meta.get("retrieval_transform"))):
        citation = _github_citation_url({
            "source_url": url, "commit": row["commit"], "line_start": first, "line_end": last,
        })
        if citation:
            return citation
    return url or path


def _cited_source_part(chunks, fragment):
    span = _LINE_ANCHOR.fullmatch(fragment)
    if not span:
        return None
    start = int(span[1])
    end = int(span[2] or span[1])
    # Keep the exact original range together. A line split across passages
    # cannot identify one complete piece of evidence.
    if end < start:
        return None
    matches = [part for part in chunks if part["start_line"] <= end and start <= part["end_line"]]
    if len(matches) == 1 and matches[0]["start_line"] <= start and end <= matches[0]["end_line"]:
        return matches[0]
    return None


def cited_section_labels(chunks, documents):
    """Index source labels and workflow table entries at their actual destinations."""
    targets = {}
    source_paths = {
        doc["path"] for doc in documents
        if doc.get("index_as") == "code" or (
            doc["path"].startswith("upstream/") and is_markdown_path(doc["path"])
            and doc.get("source_meta", {}).get("upstream_sha256", doc.get("expected_sha256", "")).lower()
                == doc.get("search_text_sha256")
        )
    }
    source_by_path = {}
    for chunk in chunks:
        path = chunk["path"]
        if path in source_paths:
            source_by_path.setdefault(path, []).append(chunk)
        if is_markdown_path(path):
            key = path, heading_slug(chunk["header"])
            targets.setdefault(key, []).append(chunk)
            if path.casefold().endswith(".md.txt") and " > " in chunk["header"]:
                parent, leaf = chunk["header"].rsplit(" > ", 1)
                qualified = heading_slug(parent) + "--" + heading_slug(leaf)
                targets.setdefault((path, qualified), []).append(chunk)
    aliases = {}
    for doc in documents:
        if not doc["path"].startswith("knowledge/") or "<a " not in doc["text"].lower():
            continue
        for alias, heading in _heading_aliases(_visible(doc["text"], preserve_code_spans=True)):
            key = doc["path"], alias.casefold()
            parts = targets.get((doc["path"], heading_slug(heading)))
            if parts and key not in targets:
                aliases.setdefault(key, []).append(parts)
    targets.update({key: matches[0] for key, matches in aliases.items() if len(matches) == 1})
    # A heading split into several chunks has one first part. Repeated
    # headings do not uniquely identify a destination.
    targets = {key: parts for key, parts in targets.items()
               if sum(part["part_index"] == 0 for part in parts) == 1}
    labels = {}
    line_anchors = {}
    for chunk in chunks:
        path = chunk["path"]
        if not path.startswith("knowledge/"):
            continue
        heading = chunk["header"].rsplit(" > ", 1)[-1]
        for line in _visible(chunk["text"]).splitlines():
            workflow_row = path.startswith("knowledge/workflows/") and line.lstrip().startswith("|")
            cells = line.strip().strip("|").split("|") if workflow_row else []
            row_label = cells[0].strip() if len(cells) == 2 else ""
            for link in _LINK.finditer(line):
                target = _resolve(path, link[2])
                if not target:
                    continue
                anchor = unquote(urlsplit(link[2].strip("<>")).fragment).casefold()
                parts = targets.get((target, anchor)) if anchor else None
                if not parts and target in source_by_path:
                    part = _cited_source_part(source_by_path[target], anchor)
                    if part is not None:
                        line_anchors[target, anchor] = part
                        parts = [part]
                if not parts:
                    continue
                for part in parts:
                    names = labels.setdefault(part["id"], set())
                    names.add(link[1])
                    if row_label or target.startswith("upstream/"):
                        names.add(row_label or heading)
    anchors = [(path, fragment, part["id"], part["chunk_index"])
               for (path, fragment), parts in targets.items() for part in parts if part["part_index"] == 0]
    anchors.extend((path, fragment, part["id"], part["chunk_index"])
                   for (path, fragment), part in line_anchors.items())
    return labels, anchors


def cited_public_sources(con, passages, text_field, limit, *, origins=None, include_target=None):
    """Resolve explicit local citations to the indexed original and its public URL."""
    references = {}
    seen = set()
    resolved_names = {}
    displayed = {row["id"]: row for row in passages}
    for passage in passages:
        path = passage["provenance"]["path"]
        if not path.startswith("knowledge/"):
            continue
        for link in _LINK.finditer(_visible(passage[text_field])):
            target = _resolve(path, link[2])
            if not target or not target.startswith("upstream/"):
                continue
            if include_target is not None and not include_target(target):
                continue
            fragment = unquote(urlsplit(link[2].strip("<>")).fragment)
            key = target, fragment.casefold()
            if origins is not None and key in resolved_names:
                origins[resolved_names[key]].add(passage["id"])
                continue
            if key in seen:
                continue
            seen.add(key)
            if len(references) >= limit:
                if origins is None:
                    return references
                continue
            if fragment:
                source = con.execute(
                    'SELECT d.url, a.first_id, d."commit" FROM documents d JOIN anchors a ON a.doc_path=d.path '
                    "WHERE d.path=? AND a.fragment=? AND lower(d.expected_sha256)=d.sha256", key).fetchone()
            else:
                source = con.execute(
                    "SELECT d.url, c.id FROM documents d JOIN chunks c ON c.doc_path=d.path "
                    "WHERE d.path=? AND c.chunk_index=0 AND lower(d.expected_sha256)=d.sha256", (target,)).fetchone()
            if source is None or not (source[0] or "").startswith("https://"):
                continue
            reference = {"url": source[0], "chunk_id": source[1]}
            if span := _LINE_ANCHOR.fullmatch(key[1]):
                citation = _github_citation_url({
                    "source_url": source[0], "commit": source[2],
                    "line_start": int(span[1]), "line_end": int(span[2] or span[1]),
                })
                if citation:
                    reference["citation_url"] = citation
            if source[1] in displayed:
                # Research uses precise local citations to associate a shared
                # original with every citing query, including non-GitHub URLs.
                if text_field != "text" or not fragment:
                    continue
                if not displayed[source[1]].get("truncated"):
                    reference["in_response"] = True
            name = target + ("#" + fragment if fragment else "")
            references[name] = reference
            if origins is not None:
                resolved_names[key] = name
                origins[name] = {passage["id"]}
    return references


def cited_guide_read(con, path, text, limit):
    """Resolve citations in the portion of a guide just returned to the reader."""
    if not path.startswith("knowledge/"):
        return {}
    passage = {"id": None, "provenance": {"path": path}, "text": text}
    return cited_public_sources(con, [passage], "text", limit)


def build_document_context(rows, hit_paths, *, excerpt_chars, reference_limit):
    by_path = {}
    for row in rows:
        by_path.setdefault(row['doc_path'], []).append(row)
    for group in by_path.values():
        group.sort(key=lambda row: row['chunk_index'])
    documents = {}
    for path in dict.fromkeys(hit_paths):
        if not is_markdown_path(path):
            continue
        group = by_path[path]
        first = group[0]
        lead = '\n'.join(row['text'] for row in group[:first['part_count']])
        visible = _visible(lead)
        links, seen = [], {path}
        for match in _LINK.finditer(visible):
            target = _resolve(path, match[2])
            if target not in by_path or target in seen:
                continue
            seen.add(target)
            head = by_path[target][0]
            links.append({'path': target, 'label': match[1], 'first_chunk_id': head['id'],
                          'title': head['header'].split(' > ')[0],
                          **{key: head[key] for key in ('source_id', 'version', 'commit', 'sha256')}})
        if not links:
            continue
        # The lead is navigation context. Return its opening paragraph,
        # bounded by the caller's excerpt budget; the full source is paged separately.
        plain = _CONTEXT.sub('', lead).strip()
        paragraph = re.split(r'\n\s*\n', plain, maxsplit=1)[0]
        summary = ' '.join(paragraph.split())
        documents[path] = {'title': first['header'].split(' > ')[0],
                           'first_chunk_id': first['id'],
                           'intro_excerpt': summary[:excerpt_chars], 'intro_truncated': len(summary) > excerpt_chars or paragraph != plain,
                           'references': links[:reference_limit], 'references_truncated': len(links) > reference_limit,
                           'scope': 'inline Markdown links in the first section only; read the document for other references'}
    return {'documents': documents,
            'scope': 'structural navigation, not additional search hits; referenced sources may be outside the query filters',
            'read_hint': 'use get_chunk with a referenced first_chunk_id; scope=document reads the full source with pagination'}
