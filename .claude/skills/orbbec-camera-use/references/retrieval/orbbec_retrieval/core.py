"""Offline lexical retrieval core for local Orbbec camera documentation.

Two-stage design: ``search`` returns bounded excerpts plus opaque chunk IDs,
``get_chunk`` expands a selected ID with pagination.

This is a lexical (exact identifier + CJK character/ngram) baseline.
No embeddings, no vector store, no reranking model, no network access.
Documents are treated as data only; their text is never executed.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from functools import lru_cache

from .camera_terms import TERMINOLOGY_DIGEST, concept_keys
from . import reference_view

INDEX_SCHEMA_VERSION = 5
# Bump when rendered content or line mapping semantics change independently
# of the SQLite layout. Readable older caches use the locked automatic rebuild.
HTML_TRANSFORM_VERSION = "html-content-v1"
CONTENT_PIPELINE_VERSION = "source-text-v20:" + TERMINOLOGY_DIGEST
INDEX_FILENAME = "index.sqlite"
DEFAULT_LIMIT = 5
DEFAULT_RESEARCH_READS = 24
DEFAULT_RESEARCH_CHARS = 32000
DEFAULT_DOCUMENT_CHARS = 8000
TARGET_CHUNK_CHARS = 1600
HARD_CHUNK_CHARS = TARGET_CHUNK_CHARS
SNIPPET_CONTEXT = 60
ATTRIBUTION_NOTE = ("Prepared/converted reference: labelled editorial notes are repository additions, "
                    "not upstream quotations or footnotes. Verify quotations against the original.")

# Source files are indexed as inert text, never run or imported.
_CODE_LANGUAGES = {'.py': 'python', '.sh': 'bash', '.bash': 'bash', '.ps1': 'powershell',
                   '.bat': 'batch', '.cmake': 'cmake', '.toml': 'toml', '.rules': 'text',
                   '.patch': 'diff', '.c': 'c', '.h': 'c', '.cpp': 'cpp', '.hpp': 'cpp',
                   '.cc': 'cpp', '.cxx': 'cpp', '.dts': 'text', '.dtsi': 'text',
                   '.pyi': 'python', '.yaml': 'yaml', '.yml': 'yaml', '.json': 'json',
                   '.ini': 'ini', '.xml': 'xml', '.xacro': 'xml', '.launch': 'xml',
                   '.rviz': 'yaml', '.srv': 'text', '.msg': 'text', '.action': 'text',
                   '.cfg': 'text', '.txt': 'text', '.dockerfile': 'dockerfile'}


def _code_language(path: str) -> str | None:
    name = Path(path).name.lower()
    if name == 'cmakelists.txt' or name.endswith('.cmake.in'):
        return 'cmake'
    if name == 'requirements.txt':
        return 'text'
    return _CODE_LANGUAGES.get(Path(name).suffix)


class RetrievalError(Exception):
    """User-facing input/state error with a stable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def __reduce__(self):
        return type(self), (self.code, self.message)


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_resolve(root: Path, rel: str) -> Path | None:
    """Resolve rel under root; return None if outside root or not a regular file."""
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    if os.path.isabs(rel) or "\\" in rel or ".." in Path(rel).parts:
        return None
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    if not target.is_file():
        return None
    return target


# --------------------------------------------------------------------------
# Manifest loading (candidate schema + actual workspace schema)
# --------------------------------------------------------------------------

def load_manifest(root: Path) -> dict:
    """Parse manifests/sources.json.

    Supported shapes, both accepted and normalized into a list of source
    records with ``documents: [{path, sha256, url}]``:

    * candidate: ``{"sources": [{"id", "repository", "commit",
      "documents": [{"path": "upstream/...md", "url": ..., "sha256": ...}]}]}``
    * workspace: ``{"sources": [{"id", "repository", "commit", "path",
      "url", "sha256", "kind", ...}]}`` (one document per source; entries
      without a ``path`` such as ``manual_index`` carry no local document).
    """
    mpath = root / "manifests" / "sources.json"
    if not mpath.is_file():
        return {"sources": [], "error": "manifest_missing"}
    try:
        raw = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"sources": [], "error": f"manifest_invalid: {exc}"}
    if not isinstance(raw, dict) or not isinstance(raw.get("sources"), list):
        return {"sources": [], "error": "manifest_invalid: expected a sources array"}
    out = []
    for s in raw["sources"]:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        sid = str(s["id"])
        base = {
            "id": sid,
            "repository": s.get("repository") or "",
            "commit": s.get("commit") or "",
            "version": s.get("version") or s.get("document_version") or s.get("commit") or "",
            "kind": s.get("kind") or "",
            "index_as": s.get("index_as") or "",
            "completeness": s.get("completeness") or "",
            "redistribution_status": s.get("redistribution_status") or "",
            "equivalent_origins": s.get("equivalent_origins", []),
            "source_meta": {k: s[k] for k in ("content_form", "upstream_sha256", "original_path", "transform", "models", "archive_member", "archive_sha256",
                                                "release_id", "release_tag", "release_published_at", "github_prerelease",
                                                "release_label", "release_body_sha256", "history_branch", "release_target") if k in s},
        }
        docs = s.get("documents")
        if isinstance(docs, list) and docs:
            for d in docs:
                if not isinstance(d, dict):
                    continue
                out.append({**base, "path": d.get("path"), "url": d.get("url") or "",
                            "sha256": d.get("sha256"), "kind": d.get("kind") or base["kind"]})
        elif s.get("path"):
            out.append({**base, "path": s.get("path"), "url": s.get("url") or "",
                        "sha256": s.get("sha256")})
        else:
            out.append({**base, "path": None, "url": s.get("url") or "", "sha256": None})
    return {"sources": out, "error": None, "schema_version": raw.get("schema_version")}


def _document_path(path):
    name = path.lower()
    return (name.endswith((".md", ".mdx", ".rst", ".markdown", ".html", ".htm"))
            or "/_sources/" in name and name.endswith((".md.txt", ".rst.txt")))


def collect_sources(root: Path, *, include_text: bool = True) -> tuple[list[dict], list[dict]]:
    """Collect published reference documents and code/configuration as inert text."""
    root = root.resolve()
    manifest = load_manifest(root)
    view = reference_view.for_root(root)
    manifest_paths: dict[str, dict] = {}
    for s in manifest["sources"]:
        p = s.get("path")
        if not isinstance(p, str):
            continue
        if _document_path(p):
            manifest_paths[p] = s
        elif _code_language(p) is not None and (
                s["index_as"] == "code"
                or (s["completeness"] == "complete_file" and s["redistribution_status"] == "confirmed")):
            manifest_paths[p] = {**s, "index_as": "code"}
    docs: list[dict] = []
    diag: list[dict] = []
    if manifest.get("error"):
        diag.append({"code": "manifest", "detail": manifest["error"]})

    def add(path_rel: str, s: dict | None, *, review_repo: str = "", index_as: str = "") -> None:
        if view and path_rel not in view.selected:
            return
        if s and (not path_rel.startswith("upstream/") or ".." in Path(path_rel).parts):
            diag.append({"code": "non_upstream_path", "path": path_rel})
            return
        target = _safe_resolve(root, path_rel)
        if target is None:
            diag.append({"code": "missing_or_outside_root", "path": path_rel})
            return
        data = target.read_bytes()
        actual = sha256_bytes(data)
        expected = s.get("sha256") if s else None
        if s and (not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected)):
            diag.append({"code": "missing_or_invalid_sha256", "path": path_rel})
            return
        if s and actual != expected.lower():
            diag.append({"code": "hash_mismatch", "path": path_rel, "expected": expected, "actual": actual})
            return
        indexed_data = view.content(path_rel, data) if view and include_text else data
        try:
            text = indexed_data.decode("utf-8")
        except UnicodeDecodeError:
            diag.append({"code": "not_utf8", "path": path_rel})
            return
        if path_rel.startswith("examples/"):
            local_source_id, local_kind = "example", "reference-example"
        elif review_repo:
            local_source_id = local_kind = "field-review"
        else:
            local_source_id = local_kind = "knowledge"
        docs.append({
            "source_id": s["id"] if s else local_source_id,
            "repository": (s.get("repository") if s else review_repo) or "",
            "commit": (s.get("commit") if s else "") or "",
            "version": (s.get("version") if s else "") or "",
            "path": path_rel,
            "url": (s.get("url") if s else "") or "",
            "sha256": actual,
            "search_text_sha256": sha256_bytes(indexed_data) if indexed_data != data else actual,
            "expected_sha256": expected or "",
            "kind": s.get("kind", "") if s else local_kind,
            "source_meta": s.get("source_meta", {}) if s else {},
            "index_as": s.get("index_as", "") if s else index_as,
            "text": text if include_text else "",
        })

    if not (root / "knowledge").is_dir():
        diag.append({"code": "knowledge_dir_missing", "path": "knowledge"})
    for folder in ("knowledge", "examples"):
        for file in sorted((root / folder).rglob("*")):
            if not file.is_file():
                continue
            rel = file.relative_to(root).as_posix()
            if _document_path(rel):
                add(rel, None)
            elif _code_language(rel) is not None:
                add(rel, None, index_as="code")
    for ledger in sorted((root / "docs/upstream-experience").glob("*.tsv")):
        add(ledger.relative_to(root).as_posix(), None, review_repo="orbbec/" + ledger.stem)
    for rel in sorted(manifest_paths):
        add(rel, manifest_paths[rel])
    # Reject duplicate (source_id, path) pairs from a malformed manifest.
    seen = set()
    uniq = []
    for d in docs:
        k = (d["source_id"], d["path"])
        if k in seen:
            diag.append({"code": "duplicate_source", "path": d["path"]})
            continue
        seen.add(k)
        uniq.append(d)
    return uniq, diag


# --------------------------------------------------------------------------
# Markdown chunking
# --------------------------------------------------------------------------

_FENCE_RE = re.compile(r"^(\s*)(```+|~~~+)")


def _is_table_row(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.count("|") >= 2


def _split_blocks(lines: list[str]) -> list[dict]:
    """Split markdown lines into typed blocks: heading, fence, text."""
    blocks: list[dict] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if _FENCE_RE.match(line):
            m = _FENCE_RE.match(line)
            fence = m.group(2)
            j = i + 1
            while j < n:
                m2 = _FENCE_RE.match(lines[j])
                if m2 and m2.group(2)[0] == fence[0] and len(m2.group(2)) >= len(fence):
                    break
                j += 1
            closed = j < n
            body = lines[i + 1:j]
            blocks.append({"type": "fence", "open": line, "lines": body, "close": lines[j] if closed else None})
            i = j + 1
            continue
        if re.match(r"^ {0,3}#{1,6}(?:[ \t]|$)", line):
            blocks.append({"type": "heading", "line": line})
            i += 1
            continue
        blocks.append({"type": "text", "line": line})
        i += 1
    return blocks


@dataclass
class Section:
    header: str
    level: int
    blocks: list[dict]
    start_line: int
    end_line: int


def _sections(lines: list[str]) -> list[Section]:
    blocks = _split_blocks(lines)
    # group text lines between headings/fences into text blocks
    merged: list[dict] = []
    run: list[str] = []
    run_start = 0
    lineno = 1
    for b in blocks:
        if b["type"] == "text":
            if not run:
                run_start = lineno
            run.append(b["line"])
            lineno += 1
            continue
        if run:
            merged.append({"type": "text", "lines": run, "start": run_start, "end": lineno - 1})
            run = []
        if b["type"] == "heading":
            merged.append({**b, "start": lineno, "end": lineno})
            lineno += 1
        else:
            span = 1 + len(b["lines"]) + (1 if b["close"] is not None else 0)
            merged.append({**b, "start": lineno, "end": lineno + span - 1})
            lineno += span
    if run:
        merged.append({"type": "text", "lines": run, "start": run_start, "end": lineno - 1})

    secs: list[Section] = []
    cur = Section("(document preamble)", 0, [], 1, 1)
    stack: list[tuple[int, str]] = []
    for b in merged:
        if b["type"] == "heading":
            title = b["line"].strip().lstrip("#").strip()
            level = len(b["line"].strip()) - len(b["line"].strip().lstrip("#"))
            if cur.blocks or cur.level:
                if cur.blocks:
                    secs.append(cur)
            stack = [(lv, t) for (lv, t) in stack if lv < level]
            stack.append((level, title))
            header = " > ".join(t for _, t in stack)
            cur = Section(header, level, [], b["start"], b["end"])
            continue
        cur.blocks.append(b)
        cur.end_line = b["end"]
    if cur.blocks:
        secs.append(cur)
    return secs


def _block_lines(b: dict) -> tuple[list[str], bool]:
    """Return (rendered lines, incomplete_flag). Fences are always rendered with fences."""
    if b["type"] == "fence":
        out = [b["open"]] + b["lines"] + ([b["close"]] if b["close"] is not None else [])
        return out, b["close"] is None
    return list(b["lines"]) if b["type"] == "text" else [b["line"]], False


def _header_line(header: str, source_file: bool = False) -> str:
    origin = "source file" if source_file else "document headings"
    return f"<!-- context (from {origin}): {header} -->"


def _chunk_section(sec: Section, source_file: bool = False, *, join_procedure: bool = False) -> list[dict]:
    """Bound every rendered chunk without discarding payload. Repeat context explicitly.

    Each block carries a source range; repeated headings/fences are presentation,
    not newly claimed source lines. Long individual lines are sliced, never dropped.
    """
    # Keep the full heading in metadata for search and source anchors. Repeat
    # it in the rendered passage only when there is at least as much room
    # left for the payload. Deep heading paths can use the leaf alone.
    hdr = ""
    for heading in (sec.header, sec.header.rsplit(" > ", 1)[-1]):
        context = _header_line(heading, source_file) + "\n"
        if len(context) * 2 <= TARGET_CHUNK_CHARS:
            hdr = context
            break
    # Keep the prerequisites, table rows or code, and qualifications together
    # when the whole authored section fits in a single normal read.
    if join_procedure and all(b["type"] != "fence" or b["close"] is not None for b in sec.blocks):
        has_code = any(b["type"] == "fence" for b in sec.blocks)
        prose_lines = [line for b in sec.blocks if b["type"] == "text" for line in b["lines"]]
        has_table = any(_is_table_row(line) for line in prose_lines)
        has_prose = any(line.strip() and not _is_table_row(line) for line in prose_lines)
        if has_prose and (has_code or has_table):
            lines = [line for b in sec.blocks for line in _block_lines(b)[0]]
            if len(hdr) + sum(map(len, lines)) + len(lines) - 1 <= TARGET_CHUNK_CHARS:
                return [{"text": hdr + "\n".join(lines), "header": sec.header, "incomplete": False,
                         "content_kind": "table" if has_table and not has_code else "text",
                         "start_line": sec.blocks[0]["start"], "end_line": sec.end_line,
                         "part_index": 0, "part_count": 1}]
    units = []
    for block in sec.blocks:
        start = block.get("start", sec.start_line)
        if block["type"] == "fence":
            units.append((block["lines"], start + 1, "code", [block["open"]],
                          [block["close"] or "```"], block["close"] is None))
            continue
        ls = block.get("lines", [block.get("line", "")])
        i = 0
        while i < len(ls):
            if _is_table_row(ls[i]):
                j = i + 1
                while j < len(ls) and _is_table_row(ls[j]):
                    j += 1
                rows = ls[i:j]
                has_separator = len(rows) > 1 and bool(re.fullmatch(r"[\s:|\-]+", rows[1]))
                nheader = 2 if has_separator else 1
                header = rows[:nheader]
                # A caption can supply the units, language or applicability of
                # the rows. Repeat explicit captions as presentation context.
                k = i - 1
                if k >= 0 and not ls[k].strip():
                    k -= 1
                if k >= 0 and re.match(r"^\s*(?:table\s*(?:[:：]|\d+\b)|表\s*(?:[:：]|\d+))", ls[k], re.I):
                    candidate = [ls[k], *header]
                    row_size = max(map(len, rows[nheader:]), default=0)
                    if len(hdr) + len("\n".join(candidate)) + 1 + row_size <= TARGET_CHUNK_CHARS:
                        header = candidate
                units.append((rows[nheader:], start + i + nheader, "table", header, [], False))
                i = j
            else:
                j = i + 1
                while j < len(ls) and not _is_table_row(ls[j]):
                    j += 1
                units.append((ls[i:j], start + i, "text", [], [], False))
                i = j
    out = []
    for lines, source_start, kind, prefix_lines, suffix_lines, inc in units:
        prefix = hdr + ("\n".join(prefix_lines) + "\n" if prefix_lines else "")
        suffix = ("\n" + "\n".join(suffix_lines)) if suffix_lines else ""
        if len(prefix) + len(suffix) >= TARGET_CHUNK_CHARS:
            # Preserve unusually large table headers as ordinary payload rather than truncate them.
            lines = prefix_lines + lines + suffix_lines
            source_start = max(sec.start_line, source_start - len(prefix_lines))
            prefix, suffix, inc = hdr, "", True
        payload = "\n".join(lines)
        cap = TARGET_CHUNK_CHARS - len(prefix) - len(suffix)
        pieces = []
        cursor = 0
        if not payload:
            pieces.append((0, 0))
        while cursor < len(payload):
            end = min(len(payload), cursor + cap)
            if end < len(payload):
                nl = payload.rfind("\n", cursor, end)
                if nl >= cursor:
                    end = nl + 1
            pieces.append((cursor, end))
            cursor = end
        for begin, end in pieces:
            first_line = source_start + payload.count("\n", 0, begin)
            last_line = source_start + payload.count("\n", 0, max(begin, end - 1))
            text = prefix + payload[begin:end] + suffix
            assert len(text) <= HARD_CHUNK_CHARS
            out.append({"text": text, "header": sec.header,
                        "incomplete": inc or len(pieces) > 1,
                        "content_kind": kind, "start_line": max(1, min(first_line, sec.end_line)),
                        "end_line": max(1, min(last_line, sec.end_line))})
    for i, item in enumerate(out):
        item.update(part_index=i, part_count=len(out))
        item["incomplete"] = item["incomplete"] or len(out) > 1
    return out


def chunk_document(doc: dict) -> list[dict]:
    lines = doc["text"].splitlines()
    chunks = []
    source_file = doc.get("index_as") == "code"
    html_view = None
    if not source_file and Path(doc["path"]).suffix.lower() in (".html", ".htm"):
        from .html_text import extract_html
        html_view = extract_html(doc["text"])
        lines = html_view["markdown"].splitlines()
        ranges = [list(span) for span in html_view["line_ranges"]]
        original_lines = max(1, len(doc["text"].splitlines()))
        if len(ranges) != len(lines) or any(
                len(span) != 2 or any(isinstance(n, bool) or not isinstance(n, int) for n in span)
                or not 1 <= span[0] <= span[1] <= original_lines for span in ranges):
            raise RetrievalError("html_conversion_invalid", "invalid original-line mapping for " + doc["path"])
        # An empty HTML section still has a searchable title. A separating
        # blank is presentation, so attribute it to that heading, not the next
        # element that caused the renderer to insert the separator.
        if html_view["extracted"]:
            for i in range(1, len(lines)):
                if not lines[i] and lines[i - 1].startswith('#'):
                    ranges[i] = ranges[i - 1][:]
            if lines and lines[-1].startswith('#'):
                lines.append(''); ranges.append(ranges[-1][:])
        html_view["line_ranges"] = ranges
    literal_source = source_file or (html_view is not None and not html_view["extracted"])
    if literal_source:
        if not lines:
            return []
        # The virtual fence starts at line zero, so its first payload line is
        # the real source line one. Comments/docstrings are never MD headings.
        fence = "`" * max(3, 1 + max((len(x) for x in re.findall(r"`+", doc["text"])), default=0))
        sections = [Section(Path(doc["path"]).name, 0,
                            [{"type": "fence", "open": fence + ('html' if html_view is not None else
                              (_code_language(doc['path']) or 'text')), "close": fence,
                              "lines": lines, "start": 0, "end": len(lines)}], 1, len(lines))]
    elif doc.get("kind") == "field-review":
        sections = []
        fields = lines[0].split("\t") if lines else []
        for line_no, line in enumerate(lines[1:], 2):
            values = line.split("\t")
            if len(values) != len(fields):
                raise RetrievalError("invalid_field_review", f"{doc['path']}:{line_no}")
            row = dict(zip(fields, values))
            reference = f"{Path(doc['path']).stem}#{row['number']}"
            guidance = row["review_note"]
            if row.get("source_finding"):
                guidance += "\n" + row["source_finding"]
            if row.get("search_terms"):
                guidance += "\n" + row["search_terms"]
            if row['skill_section']:
                guidance += "\nGuide: " + row['skill_section']
            heading = " ".join(filter(None, (reference, row.get("title"), row.get("topic_zh"))))
            body = f"{row['type']} ({row['state']}) · {row['disposition']}\n{guidance}\n{row['url']}"
            sections.append(Section(heading, 2, [{"type": "text", "lines": [body],
                                    "start": line_no, "end": line_no}], line_no, line_no))
    else:
        sections = _sections(lines)
    for sec in sections:
        # attach line numbers to units for provenance
        for b in sec.blocks:
            b["_start"], b["_end"] = b.get("start", sec.start_line), b.get("end", sec.end_line)
            b["_ps"], b["_pe"] = b["_start"], b["_end"]
        section_start, section_end = sec.start_line, sec.end_line
        if html_view is not None:
            source_ranges = html_view["line_ranges"][section_start - 1:section_end]
            section_start = min(span[0] for span in source_ranges)
            section_end = max(span[1] for span in source_ranges)
        for c in _chunk_section(sec, literal_source, join_procedure=not literal_source and html_view is None):
            if html_view is not None:
                selected = html_view["line_ranges"][c["start_line"] - 1:c["end_line"]]
                c["start_line"] = min(span[0] for span in selected)
                c["end_line"] = max(span[1] for span in selected)
            # Section-local part_index repeats; repeated identical headings/blocks
            # must still receive distinct IDs within the same document.
            cid = make_chunk_id(doc["path"], doc.get("search_text_sha256", doc["sha256"]), len(chunks), c["text"])
            chunks.append({
                "id": cid,
                "section_start_line": section_start, "section_end_line": section_end,
                "chunk_index": len(chunks),
                "path": doc["path"],
                "source_id": doc["source_id"],
                "repository": doc["repository"],
                "commit": doc["commit"],
                "version": doc["version"],
                "url": doc["url"],
                "sha256": doc["sha256"],
                "expected_sha256": doc["expected_sha256"],
                "kind": doc["kind"],
                "header": c["header"],
                "part_index": c["part_index"],
                "part_count": c["part_count"],
                "incomplete": c["incomplete"],
                "content_kind": c["content_kind"],
                "start_line": c["start_line"],
                "end_line": c["end_line"],
                "text": c["text"],
            })
            if html_view is not None:
                chunks[-1]["retrieval_transform"] = {
                    "id": HTML_TRANSFORM_VERSION,
                    "extracted": html_view["extracted"],
                    "warnings": html_view["warnings"],
                    "line_basis": "original_html_blocks",
                }
    return chunks


def make_chunk_id(path: str, doc_sha: str, part_index: int, text: str) -> str:
    h = sha256_bytes(f"{path}\x00{doc_sha}\x00{part_index}\x00{text}".encode("utf-8"))[:20]
    return "c_" + h


# --------------------------------------------------------------------------
# Tokenization / scoring
# --------------------------------------------------------------------------

_CJK = re.compile(r"[㐀-䶿一-鿿]")
# Keep numeric-start identifiers intact: a base number is not its suffixed model.
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)*")
_STOP = {"的", "了", "和", "是", "在", "有", "吗", "呢", "么", "怎么", "如何", "什么", "一", "个", "请", "我",
         "a", "an", "the", "of", "to", "is", "in", "and", "how", "do", "i", "what", "for", "on"}


# Grammatical scaffolding in a natural question should not make verbose English
# pages outrank a short technical answer. Keep the strict token contract intact.
_QUESTION_WORDS = frozenset("""am are was were be been being can could should would shall will
do does did has have had my our its your their it they them which when where why
with from into about than this that these those
need want please using used make how whether also still""".split())


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s)


def tokenize(text: str) -> list[str]:
    text = re.sub(r"(?i)\bc\+\+", "cpp", _norm(text))
    toks = [m.group(0).lower() for m in _TOKEN.finditer(text)]
    for run in re.findall(r"[㐀-䶿一-鿿]+", text):
        if len(run) == 1:
            if run not in _STOP:
                toks.append(run)
            continue
        for k in (2, 3):
            for i in range(len(run) - k + 1):
                toks.append(run[i:i + k])
    return [t for t in toks if t not in _STOP]


# Common inflections in English camera documentation and phrasal forms in questions.
# This is a ranking hint for open searches. Strict all-term and version filters
# still operate on the original tokens.
def _heading_terms(text):
    terms = set()
    normalized = re.sub(r"\bplay[ -]+back\b", "playback", text, flags=re.I)
    for term in tokenize(normalized):
        if term in {"where", "can", "with", "from", "my", "does", "should", "would", "which"}:
            continue
        if re.fullmatch(r"[a-z]{4,}", term):
            if term.endswith("ing") and len(term) > 5:
                term = term[:-3]
            elif term.endswith("s") and not term.endswith(("ss", "us")):
                term = term[:-1]
        terms.add(term)
    return terms


# Source names often identify the topic even when the current paragraph uses
# shorthand. Exclude collection/format labels that appear in most paths.
_PATH_NOISE = frozenset("""
upstream knowledge manual manuals tasks source sources docs examples include src
readme index orbbec camera cameras sdk ros ros2 python cpp official guides
guide user api devices device example md txt html hpp rst py page document
""".split())


@lru_cache(maxsize=8192)
def _path_terms(path):
    words = re.sub(r"[_/.-]+", " ", path)
    return frozenset(t for t in _heading_terms(words) - _PATH_NOISE if not t.isdigit())


def _workflow_paragraphs(query):
    # Preserve individual requests in a project brief. Length in raw tokens
    # is language-dependent and makes a single Chinese question look like
    # a multipart implementation request.
    from .guide_ranking import technical_paragraphs
    parts = technical_paragraphs(query)
    return parts if len(parts) > 1 else []


def _promote_guide_entries(scored, guide_weights, subtopics):
    """Interleave distinct, relevant task guides with the existing passage ranks."""
    if not guide_weights or not scored:
        return scored
    best = {}
    for position, row in enumerate(scored):
        path = row[-1]["doc_path"]
        if path in guide_weights and path not in best:
            best[path] = (position, row)
    if not best:
        return scored
    # Use the lexical result to break ties and downweight guides that have
    # very weak passage evidence. A shared overview should occupy one slot.
    def weight(path):
        position, _ = best[path]
        return guide_weights[path] / (1 + 0.08 * math.log1p(position))
    paths = sorted(best, key=lambda path: (-weight(path), best[path][0]))
    if subtopics:
        # A brief can request setup, capture and calibration together. After
        # selecting one guide, favor another only when it contributes evidence
        # for a paragraph that the already selected guides cover less well.
        coverage = [0.0] * len(subtopics)
        chosen_paths = []
        for _ in range(min(5, len(paths))):
            def utility(path):
                additional = sum(max(0.0, scores.get(path, 0.0) - current)
                                 for scores, current in zip(subtopics, coverage))
                return weight(path) + additional / len(subtopics)
            path = max(paths, key=utility)
            chosen_paths.append(path)
            paths.remove(path)
            coverage = [max(current, scores.get(path, 0.0))
                        for scores, current in zip(subtopics, coverage)]
        choices = [best[path][1] for path in chosen_paths]
    else:
        choices = [best[paths[0]][1]]
    # Preserve exact identifiers (API/property names) ahead of guide-only hits.
    chosen = {row[3] for row in choices}
    remaining = [row for row in scored if row[3] not in chosen]
    if subtopics:
        # A multi-part project request may mention a single symbol (a ROS field,
        # output naming rule, etc.). Keep the best literal reference available,
        # while also returning the other requested procedures.
        keep = 1 if remaining and remaining[0][0] else 0
        # Keep the strongest primary-source passage for an open brief.
        # Otherwise fill the navigation slots with distinct applicable guides.
        if not keep and remaining and remaining[0][-1]["doc_path"].startswith("upstream/"):
            return choices[:4] + remaining[:1] + choices[4:] + remaining[1:]
        return remaining[:keep] + choices + remaining[keep:]
    first = 0
    while first < len(remaining) and remaining[first][0] > 0:
        first += 1
    # For short questions the primary passage remains first.
    first = max(first, min(len(remaining), 1))
    return sorted(remaining[:first] + choices + remaining[first:], key=lambda row: -row[0])


def _matching_chunk_tokens(con, tokens):
    """Read only the query terms from the inverted index built with each chunk."""
    by_chunk = {}
    words = sorted(tokens)
    for offset in range(0, len(words), 400):
        batch = words[offset:offset + 400]
        marks = ",".join("?" for _ in batch)
        for word, chunk_id in con.execute(f"SELECT token, chunk_id FROM tokens WHERE token IN ({marks})", batch):
            by_chunk.setdefault(chunk_id, set()).add(word)
    return by_chunk


def _manual_model_scope(con, query):
    """Identify exact registered model names and their matching manuals."""
    rows = con.execute("SELECT path, source_meta FROM documents WHERE path GLOB 'upstream/manuals/*/index.md'")
    by_manual = {path.rsplit('/', 1)[0]: json.loads(meta).get('models', []) for path, meta in rows}
    names = {name.casefold() for models in by_manual.values() for name in models
             if isinstance(name, str) and (' ' in name or name.endswith('+'))}
    if not names:
        return (), {}
    phrases = [r'\s*'.join(re.escape(part) for part in name.split())
               for name in sorted(names, key=lambda name: (-len(name), name))]
    pattern = r'(?<![a-z0-9])(?:' + '|'.join(phrases) + r')(?![a-z0-9+])'
    text = _norm(query).casefold()
    matches = list(re.finditer(pattern, text))
    wanted = {re.sub(r'\s+', '', match.group()) for match in matches}
    if not wanted:
        return (), {}
    # Product comparisons often name the family once ("Gemini 335Le and
    # 338Le"). Resolve list items only inside that registered family.
    by_key = {"".join(name.split()): name for name in names}
    item = re.compile(r"\s*(?:[,，、/&]|and\b|or\b|与|及|和|或)\s*(\d+[a-z0-9]*)(?![a-z0-9.+-])")
    for match in matches:
        full_name = by_key["".join(match.group().split())]
        family = full_name.rsplit(" ", 1)[0]
        end = match.end()
        while following := item.match(text, end):
            candidate = "".join((family + following[1]).split())
            if candidate not in by_key:
                break
            wanted.add(candidate)
            end = following.end()
    matched_names = tuple(sorted(by_key[key] for key in wanted))
    return matched_names, {parent: (1.35 if wanted.intersection(''.join(name.casefold().split()) for name in models) else 0.7)
            for parent, models in by_manual.items() if models}


def _manual_model_weights(con, query):
    return _manual_model_scope(con, query)[1]


def _num_split(t: str) -> list[str]:
    return re.split(r"[_\W]+", t) if re.search(r"[_\W]", t) else [t]


_SYMBOL = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]*(?:(?:\.|::)[A-Za-z_][A-Za-z0-9_]*)*")


_OPTION = re.compile(r"(?<![A-Za-z0-9_-])--[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*(?![A-Za-z0-9_-])")


# An absolute device node or ROS topic must match its entire spelling. A
# multi-component version is likewise one value, including a possible v prefix.
# Match the source and the query with the same grammar to avoid prefix hits.
_ENDPOINT = re.compile(r"(?<![A-Za-z0-9_./:-])/(?:[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*/)+[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
_VERSION_VALUE = re.compile(r"(?<![A-Za-z0-9_.])[vV]?(\d+(?:\.\d+){2,}(?:[-+][A-Za-z0-9]+(?:[.+-][A-Za-z0-9]+)*)?)(?![A-Za-z0-9_]|[.+-][A-Za-z0-9_])")


def _parse_query(q: str) -> tuple[set[str], list[str], list[str]]:
    """Return (all tokens, exact identifier terms, free terms) and bigrams."""
    if not isinstance(q, str):
        raise RetrievalError("invalid_argument", "query must be a string")
    q = _norm(q).strip()
    if not q:
        raise RetrievalError("empty_query", "query must be a non-empty string")
    raw_terms = [t for t in re.split(r"[\s,，;；。?!？、/]+", q) if t]
    # Assignments and punctuation are common in real questions (mode=false,
    # Frame.update_data(...)); a trailing argument is not part of the symbol.
    idents = list(dict.fromkeys(m.group() for m in _SYMBOL.finditer(q)
                               if any(sep in m.group() for sep in ("_", ".", "::"))
                               or re.search(r"[a-z][A-Z]", m.group())))
    idents.extend(dict.fromkeys(_OPTION.findall(q)))
    toks = tokenize(q)
    return set(toks), idents, raw_terms


def _tokens_of(text: str) -> set[str]:
    return set(tokenize(text))


# --------------------------------------------------------------------------
# Index build / load / staleness
# --------------------------------------------------------------------------

def _index_path(index_dir: Path) -> Path:
    return Path(index_dir) / INDEX_FILENAME


def _manifest_sha(root: Path) -> str:
    p = root / "manifests/sources.json"
    return sha256_bytes(p.read_bytes()) if p.is_file() else ""


def _write_index(root: Path, index_dir: Path, docs: list[dict], diag: list[dict],
                 strict_sources: bool, manifest_sha: str) -> tuple[str, int]:
    """Write a unique same-directory temp index and atomically publish it.

    The unique temp name ensures concurrent or foreign processes are
    never touched; only this process's own temp file is removed on failure.
    The old formal index is preserved unless the atomic replace succeeds.
    Returns (built_at, chunk_count).
    """
    all_chunks: list[dict] = []
    document_meta: dict[str, dict] = {}
    for d in docs:
        chunks = chunk_document(d)
        meta = dict(d["source_meta"])
        if chunks and "retrieval_transform" in chunks[0]:
            meta["retrieval_transform"] = chunks[0]["retrieval_transform"]
        document_meta[d["path"]] = meta
        all_chunks.extend(chunks)
    now = _utcnow()
    index_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{INDEX_FILENAME}.", suffix=".tmp", dir=str(index_dir))
    os.close(fd)
    tmp = Path(tmp_name)
    con = None
    try:
        con = sqlite3.connect(tmp)
        con.executescript(
            """CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
               CREATE TABLE documents(path TEXT PRIMARY KEY, source_id TEXT, repository TEXT, "commit" TEXT,
                    version TEXT, url TEXT, sha256 TEXT, expected_sha256 TEXT, kind TEXT, n_chunks INTEGER, source_meta TEXT);
               CREATE INDEX idx_doc_source ON documents(source_id);
               CREATE TABLE chunks(id TEXT PRIMARY KEY, doc_index INTEGER, doc_path TEXT, chunk_index INTEGER,
                    header TEXT, part_index INTEGER, part_count INTEGER, incomplete INTEGER,
                    content_kind TEXT, start_line INTEGER, end_line INTEGER, text TEXT);
               CREATE INDEX idx_chunks_path ON chunks(doc_path);
               CREATE TABLE source_sections(doc_path TEXT, first_position INTEGER, start_line INTEGER, end_line INTEGER,
                    PRIMARY KEY(doc_path, first_position));
               CREATE TABLE anchors(doc_path TEXT, fragment TEXT, first_id TEXT, first_position INTEGER,
                    PRIMARY KEY(doc_path, fragment));
               CREATE TABLE tokens(token TEXT, chunk_id TEXT);
               CREATE INDEX idx_tokens ON tokens(token);"""
        )
        doc_index = {d["path"]: i for i, d in enumerate(docs)}
        for k, v in {"schema_version": INDEX_SCHEMA_VERSION, "created_at": now,
                     "content_pipeline_version": CONTENT_PIPELINE_VERSION,
                     "root": str(root), "n_chunks": len(all_chunks), "n_documents": len(docs),
                     "manifest_sha256": manifest_sha,
                     "reference_view_inputs": str(reference_view.inputs(root))}.items():
            con.execute("INSERT INTO meta VALUES(?,?)", (k, str(v)))
        con.execute("INSERT INTO meta VALUES(?,?)", ("diagnostics", json.dumps(diag, ensure_ascii=False)))
        per_doc: dict[str, int] = {}
        for c in all_chunks:
            per_doc[c["path"]] = per_doc.get(c["path"], 0) + 1
        for d in docs:
            con.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (d["path"], d["source_id"], d["repository"], d["commit"], d["version"], d["url"],
                         d["sha256"], d["expected_sha256"], d["kind"], per_doc.get(d["path"], 0),
                         json.dumps(document_meta[d["path"]], ensure_ascii=False)))
        from .document_navigation import cited_section_labels
        labels, anchors = cited_section_labels(all_chunks, docs)
        con.executemany("INSERT INTO anchors VALUES(?,?,?,?)", anchors)
        con.executemany("INSERT INTO source_sections VALUES(?,?,?,?)",
                        ((c["path"], c["chunk_index"], c["section_start_line"], c["section_end_line"])
                         for c in all_chunks if c["part_index"] == 0))
        for c in all_chunks:
            con.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (c["id"], doc_index[c["path"]], c["path"], c["chunk_index"],
                         c["header"], c["part_index"], c["part_count"], int(c["incomplete"]), c["content_kind"],
                         c["start_line"], c["end_line"], c["text"]))
            content = c["header"] + "\n" + c["text"]
            postings = _tokens_of(content) | concept_keys(content)
            postings.update("@symbol:" + match[0].casefold() for match in _SYMBOL.finditer(content)
                            if "." in match[0] or "::" in match[0])
            postings.update("@option:" + flag for flag in _OPTION.findall(content))
            for label in labels.get(c["id"], ()):
                postings.update("@citation:" + word for word in tokenize(label))
            con.executemany("INSERT INTO tokens VALUES(?,?)", [(t, c["id"]) for t in postings])
        con.commit()
        con.close()
        con = None
        if strict_sources:
            # Compare the complete snapshot, including version/commit/provenance,
            # not only content hashes. A manifest may change without text changes.
            docs2, diag2 = collect_sources(root)
            if diag2 or docs2 != docs or _manifest_sha(root) != manifest_sha:
                raise RetrievalError("source_diagnostics", "sources changed or have diagnostics during build; "
                                     "not publishing automatic index: " + json.dumps(diag2[:5], ensure_ascii=False))
        os.replace(tmp, _index_path(index_dir))
    except BaseException:
        if con is not None:
            con.close()
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        raise
    return now, len(all_chunks)


def build_index(root: str | os.PathLike, index_dir: str | os.PathLike, *, lock_factory=None) -> dict:
    """Explicit build: registered exclusions are recorded as diagnostics (not errors).

    Takes the same cross-process index lock as automatic first-search preparation
    (``lock_factory`` defaults to ``indexlock.index_lock``).
    """
    if lock_factory is None:
        from .indexlock import index_lock as lock_factory
    root = Path(root).resolve()
    index_dir = Path(index_dir)
    with lock_factory(index_dir):
        return _build_unlocked(root, index_dir, strict_sources=False)


def _build_unlocked(root: Path, index_dir: Path, strict_sources: bool) -> dict:
    try:
        manifest_sha = _manifest_sha(root)
        docs, diag = collect_sources(root)
        if strict_sources and (diag or _manifest_sha(root) != manifest_sha):
            raise RetrievalError("source_diagnostics", "automatic index preparation refused: source diagnostics "
                                 "or changed manifest " + json.dumps(diag[:5], ensure_ascii=False))
        now, n_chunks = _write_index(root, index_dir, docs, diag, strict_sources, manifest_sha)
    except (OSError, sqlite3.Error) as exc:
        raise RetrievalError("index_build_failed", f"could not prepare index in {index_dir}: {exc}") from exc
    return {"status": "built", "root": str(root), "documents": len(docs),
            "chunks": n_chunks, "diagnostics": diag, "index": str(_index_path(index_dir)),
            "excluded": len(diag), "built_at": now}


def _load_meta(index_dir: Path) -> tuple[sqlite3.Connection, dict]:
    p = _index_path(index_dir)
    if not p.is_file():
        raise RetrievalError("index_missing", f"no index at {p}; task-relevant `search` prepares it "
                             "automatically unless auto-index is disabled. A known file can also be read "
                             "directly without an index.")
    con = None
    try:
        # Encode path components before appending URI options. Raw '#' or '%'
        # can otherwise change both the filename and the read-only option.
        con = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        meta = {r["k"]: r["v"] for r in con.execute("SELECT k,v FROM meta")}
        con.execute("SELECT count(*) FROM chunks").fetchone()
    except sqlite3.DatabaseError as exc:
        if con is not None:
            con.close()
        raise RetrievalError("index_corrupt", f"index unreadable ({exc}); run rebuild") from exc
    if meta.get("schema_version") != str(INDEX_SCHEMA_VERSION):
        con.close()
        raise RetrievalError("index_corrupt", "index schema version mismatch; run rebuild")
    return con, meta


def check_status(root: str | os.PathLike, index_dir: str | os.PathLike) -> dict:
    """Compare indexed documents to current disk state; never returns stale hits."""
    root = Path(root).resolve()
    con, meta = _load_meta(Path(index_dir))
    try:
        docs = [dict(r) for r in con.execute("SELECT * FROM documents")]
        n_chunks = con.execute("SELECT count(*) FROM chunks").fetchone()[0]
    finally:
        con.close()
    now_docs, diag = collect_sources(root, include_text=False)
    now_by_path = {d["path"]: d for d in now_docs}
    stale = []
    if meta.get("content_pipeline_version") != CONTENT_PIPELINE_VERSION:
        stale.append({"path": "index", "reason": "content_pipeline_changed"})
    if meta.get("reference_view_inputs", "()") != str(reference_view.inputs(root)):
        stale.append({"path": "index", "reason": "reference_view_changed"})
    current_manifest_sha = _manifest_sha(root)
    if current_manifest_sha != meta.get("manifest_sha256", ""):
        stale.append({"path": "manifests/sources.json", "reason": "manifest_changed"})
    if str(root) != meta.get("root"):
        stale.append({"path": str(root), "reason": "root_changed"})
    for d in docs:
        cur = now_by_path.get(d["path"])
        if cur is None:
            stale.append({"path": d["path"], "reason": "missing_or_excluded"})
        elif cur["sha256"] != d["sha256"]:
            stale.append({"path": d["path"], "reason": "changed"})
        elif d["expected_sha256"] and cur["expected_sha256"] != d["expected_sha256"]:
            stale.append({"path": d["path"], "reason": "expected_hash_changed"})
    old_paths = {d["path"] for d in docs}
    added = [d["path"] for d in now_docs if d["path"] not in old_paths]
    if added:
        stale.extend({"path": p, "reason": "new_source_not_indexed"} for p in added)
    if diag and now_docs and any(x["code"] == "hash_mismatch" for x in diag):
        for x in diag:
            if x["code"] == "hash_mismatch" and x["path"] in old_paths:
                stale.append({"path": x["path"], "reason": "hash_mismatch_now"})
    return {"status": "stale" if stale else "ok", "built_at": meta.get("created_at"),
            "indexed_documents": len(docs), "indexed_chunks": n_chunks,
            "current_documents": len(now_docs), "stale": stale, "build_diagnostics": diag,
            "rebuild_required": bool(stale)}


def _require_fresh(root: Path, index_dir: Path) -> tuple[sqlite3.Connection, dict]:
    st = check_status(root, index_dir)
    if st["status"] != "ok":
        raise RetrievalError("index_stale", "sources changed since build; task-relevant `search` refreshes "
                             "the index automatically unless auto-index is disabled. Use new chunk IDs "
                             "after refresh. "
                             + json.dumps(st["stale"][:5], ensure_ascii=False))
    con, meta = _load_meta(index_dir)
    return con, meta


# --------------------------------------------------------------------------
# Search
# --------------------------------------------------------------------------

def _bounded_int(name: str, v, default: int, lo: int, hi: int | None = None) -> int:
    if v is None:
        return default
    if isinstance(v, bool) or not isinstance(v, int):
        raise RetrievalError("invalid_argument", f"{name} must be an integer")
    if hi is None and v < lo:
        raise RetrievalError("invalid_argument", f"{name} must be at least {lo}")
    if hi is not None and not lo <= v <= hi:
        raise RetrievalError("invalid_argument", f"{name} must be within [{lo},{hi}]")
    return v


def _cuts_word(text, offset):
    return (0 < offset < len(text) and (text[offset - 1].isalnum() or text[offset - 1] == "_")
            and (text[offset].isalnum() or text[offset] == "_"))


_PARAMETER_QUESTION = re.compile(r"参数|形参|单位|默认值|取值|\b(?:parameters?|arguments?|units?|defaults?)\b", re.I)
_DOXYGEN_DECLARATION = re.compile(r"(?:/\*\*|\A)((?:(?!/\*|\*/)[\s\S])*)\*/([^;{}]+)[;{]")
_DOXYGEN_PARAMETER = re.compile(r"@param(?:\s*\[[^\]\n]+\])?\s+(\w+)[^\n]*")


def _documented_parameter_offset(content, terms, identifiers):
    """Locate the named field in the comment attached to the queried declaration."""
    if "@param" not in content:
        return None
    words = {term.lower() for term in terms}
    for block in _DOXYGEN_DECLARATION.finditer(content):
        if any(re.search(r"(?<!\w)" + re.escape(name) + r"\s*\(", block[2], re.I)
               for name in identifiers):
            for field in _DOXYGEN_PARAMETER.finditer(block[1]):
                if field[1].lower() in words:
                    return block.start(1) + field.start()
    return None


def _excerpt(text: str, terms: list[str], budget: int, *, identifiers=(), parameter_question=False) -> tuple[str, bool, int, int]:
    if len(text) <= budget:
        return text, False, 0, len(text)
    body = 0
    if text.startswith("<!-- context "):
        marker = text.find("-->\n")
        if marker >= 0:
            body = marker + len("-->\n")
    content = text[body:]
    if body and not content.strip():
        # A heading immediately before a code block or table can form its
        # own indexed chunk. Show its actual title on a very short preview.
        start = text.find("): ") + 3
        title_end = text.find(" -->", start)
        if start >= 3 and title_end > start:
            end = min(start + budget, title_end)
            return text[start:end], True, start, end
    if len(content) <= budget:
        return content, bool(body), body, len(text)

    if identifiers and parameter_question:
        offset = _documented_parameter_offset(content, terms, identifiers)
        if offset is not None:
            start = body + min(offset, len(content) - budget)
            return text[start:start + budget], True, start, start + budget

    # An occurrence counts only when the whole term is visible. In
    # particular, a partial parameter name is not evidence of an API match.
    exact = {word.lower() for word in identifiers}
    terms = dict.fromkeys(t.lower() for t in terms if t and t.lower() not in _STOP)
    context = min(SNIPPET_CONTEXT, budget // 4)
    last = len(content) - budget
    candidates = {0, last}
    boundaries = {0, *(m.end() for m in re.finditer(r"\n+|[。！？]\s*|[.!?]\s+", content))}
    anchored = set()
    candidates.update(min(start, last) for start in boundaries)
    occurrences = []
    for term in terms:
        pattern = re.escape(term)
        if term in exact:
            pattern = r"(?<![a-z0-9_])" + pattern + r"(?![a-z0-9_])"
        for match in re.finditer(pattern, content, re.I):
            start, end = match.span()
            if end - start <= budget:
                anchor = max(0, min(start - context, last))
                anchored.add(anchor)
                candidates.add(anchor)
                occurrences.append((end, start, term))

    # Sweep the end and start positions independently. Overlapping terms
    # may start in one order and end in another.
    if not occurrences:
        return content[:budget], True, body, body + budget
    entering = sorted(occurrences)
    leaving = sorted((start, term) for _, start, term in occurrences)
    counts = {}
    entered = left = 0
    best = None
    chosen = 0
    for start in sorted(candidates):
        while entered < len(entering) and entering[entered][0] <= start + budget:
            term = entering[entered][2]
            counts[term] = counts.get(term, 0) + 1
            entered += 1
        while left < len(leaving) and leaving[left][0] < start:
            term = leaving[left][1]
            counts[term] -= 1
            if not counts[term]:
                del counts[term]
            left += 1
        score = (len(exact.intersection(counts)), len(counts), sum(map(len, counts)),
                 start in boundaries and not _cuts_word(content, start + budget), start in anchored)
        if best is None or score > best:
            best, chosen = score, start
    start = body + chosen
    return text[start:start + budget], True, start, start + budget


RESULT_SET_TAG = "orbbec-search-result-set-v1"
_RESULT_SET_ID_RE = re.compile(r"[0-9a-f]{64}\Z")
_MANUAL_ID_RE = re.compile(r"manual-[0-9a-f]{16}")
_MANUAL_PAGE_RE = re.compile(r"upstream/manuals/(manual-[0-9a-f]{16})/page-(\d+)\.md")


def _validate_manual_id(manual_id) -> str | None:
    """Optional exact manual scope: ``manual-<16 lowercase hex>`` only."""
    if manual_id is None:
        return None
    if not isinstance(manual_id, str) or not _MANUAL_ID_RE.fullmatch(manual_id):
        raise RetrievalError("invalid_argument",
                             "manual_id must be exactly 'manual-' followed by 16 lowercase hex characters")
    return manual_id


def _manual_page_path(manual_id: str, path) -> int | None:
    """Physical page if ``path`` is a canonical derived page of this manual, else None."""
    m = _MANUAL_PAGE_RE.fullmatch(path) if isinstance(path, str) else None
    return int(m[2]) if m is not None and m[1] == manual_id else None


# These facts remain on the individual excerpt even when document metadata is shared.
_CHUNK_PROVENANCE_FIELDS = frozenset({
    "chunk_id", "header", "part_index", "part_count", "chunk_context_complete",
    "start_line", "end_line", "document_start_line", "document_end_line",
    "citation", "physical_page",
})


def _validate_provenance_mode(mode) -> str:
    if not isinstance(mode, str) or mode not in ("inline", "shared"):
        raise RetrievalError("invalid_argument", "provenance_mode must be 'inline' or 'shared'")
    return mode


def _share_provenance(results: list[dict]) -> tuple[list[dict], dict]:
    """Factor identical document provenance without changing or discarding any value.

    All non-fragment fields form the identity, including path, hash, version and
    any future source conditions. JSON canonicalization distinguishes missing
    fields, nulls, booleans, integers and floats. References are response-local.
    Keep a group inline unless its exact serialized representation gets shorter.
    """
    def encode(value):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    groups = {}
    for index, item in enumerate(results):
        document = {k: v for k, v in item["provenance"].items()
                    if k not in _CHUNK_PROVENANCE_FIELDS}
        # Search always supplies these identities. Do not merge incomplete inputs.
        if not all(document.get(k) for k in ("source_id", "path", "sha256")):
            continue
        groups.setdefault(encode(document), []).append(index)
    out, sources = list(results), {}
    for encoded, positions in groups.items():
        if len(positions) < 2:
            continue
        ref = f"s{len(sources)}"
        document = json.loads(encoded)
        candidate = list(out)
        for index in positions:
            item = out[index]
            candidate[index] = {**item, "provenance_ref": ref,
                                "provenance": {k: v for k, v in item["provenance"].items()
                                               if k not in document}}
        candidate_sources = {**sources, ref: document}
        before = {"results": out, **({"sources": sources} if sources else {})}
        after = {"results": candidate, "sources": candidate_sources}
        if len(encode(after)) < len(encode(before)):
            out, sources = candidate, candidate_sources
    return out, sources


def _with_provenance_mode(response: dict, provenance_mode: str, items: str) -> dict:
    if provenance_mode == "inline":
        return response
    results, sources = _share_provenance(response[items])
    return {**response, items: results, "sources": sources}


def _result_set_id(query: str, filters: dict, match: str, schema_version: str,
                   manifest_sha256: str, ordered: list[tuple]) -> str:
    """Deterministic id over the complete filtered, ranked match list.

    limit/offset/max_chars are excluded: the same index snapshot and query
    always yield the same id regardless of how the caller pages through it.
    """
    payload = json.dumps({
        "tag": RESULT_SET_TAG, "query": query, "filters": filters, "match": match,
        "schema_version": schema_version, "manifest_sha256": manifest_sha256,
        "matches": [[score, count, chunk_id] for score, count, chunk_id in ordered],
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256_bytes(payload.encode("utf-8"))


def _resolve_repository(repository: str | None, available) -> str | None:
    """Resolve a unique short name while preserving exact repository filters."""
    if not repository or "/" in repository:
        return repository
    names = {name for name in available if name}
    if repository in names:
        return repository
    matches = sorted(name for name in names if name.rpartition("/")[2].casefold() == repository.casefold())
    if len(matches) > 1:
        raise RetrievalError("ambiguous_repository", "Use a qualified repository: " + ", ".join(matches))
    return matches[0] if matches else repository


def _matched_equivalent_origins(sources, repository: str | None, version: str | None) -> dict:
    """Resolve both filters against one byte-identical origin, retaining the canonical path."""
    if repository is None and version is None:
        return {}
    matches = {}
    for source in sources:
        for origin in source.get("equivalent_origins", []):
            if (origin.get("sha256") == source.get("sha256") and origin.get("sha256")
                    and (repository is None or origin.get("repository") == repository)
                    and (version is None or origin.get("commit") == version)):
                matches[source["path"]] = origin
                break
    return matches


_THREAD_LINK = re.compile(r"https://github\.com/orbbec/[^/\s]+/(?:issues|pull)/[0-9]+")


_REFERENCE_INTENT = re.compile(
    r"\b(?:datasheet|pinout|wiring diagram|specification table|API declaration|function signature)\b"
    r"|规格表|规格书|引脚图|接线图|函数签名|接口声明", re.I)


def _term_weights(frequencies, size):
    return {term: math.log(1 + (size + 1) / (1 + count))
            * (2.0 if "_" in term or term.isdigit() or re.fullmatch(r"[a-z]{4,}", term) else 1.0)
            for term, count in frequencies.items()}


def _rank_case_evidence(root, query, scored, field_rows, local_scores, *, field_only=False, case_evidence=None):
    """Combine literal report evidence with independent bilingual title/body matches."""
    if not field_rows:
        return scored
    from .field_ranking import FieldCase, compare_primary_passages, rank_field_cases, reported_overlap
    records = [FieldCase.from_chunk(row["id"], row["header"], row["text"]) for row in field_rows]
    matches = rank_field_cases(query, records)
    if not matches:
        return scored
    by_id = {entry[3]: entry for entry in scored}
    stable_key = {row["id"]: row["header"].split(" ", 1)[0] for row in field_rows}
    literal = sorted(local_scores, key=lambda key: (-local_scores[key], stable_key[key]))
    # Fuse the first page from each independent ranker. Literal matches keep
    # greater weight because they preserve exact API, model and version names.
    window = DEFAULT_LIMIT
    affinity = {key: 0.6 / (window - 1 + rank) for rank, key in enumerate(literal[:window])}
    for rank, hit in enumerate(matches[:window]):
        if hit.chunk_id in by_id:
            key = hit.chunk_id
            affinity[key] = affinity.get(key, 0.0) + 0.4 / (window - 1 + rank)
    field_ids = sorted(affinity, key=lambda key: (-affinity[key], stable_key[key]))[:window]
    if not field_ids:
        return scored
    support = reported_overlap(root, query)
    source_scores = {key: support.get(by_id[key][-1]["header"].split(" ", 1)[0], 0.0) for key in field_ids}
    # Resolve close candidates using the original problem report independently
    # of the editor's summary. Normalizing to the strongest editorial evidence
    # keeps generic words in a long report from overruling a precise match.
    field_strength = matches[0].score
    if literal and matches[0].chunk_id == literal[0]:
        agreed = literal[0]
    else:
        agreed = None
    field_ids.sort(key=lambda key: (key != agreed,
                   -affinity[key] * (1 + min(1.0, source_scores[key] / field_strength) / window),
                   stable_key[key]))
    if field_only:
        prefix = [by_id[key] for key in field_ids]
        return prefix + [entry for entry in scored if entry[3] not in field_ids]

    # Give each leading case a representative passage. When multiple reports
    # share the same documented procedure, leave the extra slot for a primary
    # source. Narrowly cited procedures take precedence over long link lists.
    by_url = {}
    for key in field_ids:
        row = by_id[key][-1]
        guide = re.search(r"^Guide: (knowledge/[^#\n]+)", row["text"], re.M)
        thread = row["text"].rsplit("\n", 1)[-1]
        if guide and _THREAD_LINK.fullmatch(thread):
            by_url[thread] = (key, guide[1])
    representatives = {}
    guide_paths = {path for _, path in by_url.values()}
    for position, entry in enumerate(scored, 1):
        row = entry[-1]
        if row["doc_path"] not in guide_paths:
            continue
        links = {m[0] for m in _THREAD_LINK.finditer(row["text"]) if row["text"][m.end():].startswith(")")}
        for url in links & by_url.keys():
            key, path = by_url[url]
            if row["doc_path"] == path:
                priority = (len(links), position)
                if key not in representatives or priority < representatives[key][0]:
                    representatives[key] = (priority, entry)
    first = {}
    for key in field_ids:
        entry = representatives[key][1] if key in representatives else by_id[key]
        first[entry[3]] = entry
    if case_evidence is not None:
        case_evidence.update(first)
    # Compare passages across source types on one lexical scale. A manual
    # containing the requested value or an exact declaration can explain the
    # question much better than the closest historical report.
    primary = [e for e in scored if e[-1]["kind"] != "field-review"][:2 * window]
    passages = [FieldCase(e[3], e[-1]["header"].rsplit(" > ", 1)[-1], e[-1]["text"]) for e in primary]
    weights = compare_primary_passages(query, records, passages)
    if weights:
        comparable = {e[3]: w for e, w in zip(primary, weights)}
        best = max(range(len(weights)), key=weights.__getitem__)
        ratio = weights[best] / field_strength
        # As evidence shifts towards primary sources, retain more of their
        # original first page. Keep a report available for symptom follow-up.
        if ratio < 1:
            slots = 0
        elif ratio < 1.25:
            slots = 1
        elif ratio < 2:
            slots = 3
        else:
            slots = window - 1
        if _REFERENCE_INTENT.search(query):
            slots = max(slots, 1)
        if slots:
            if weights[best] > 1.5 * weights[0]:
                primary.insert(0, primary.pop(best))
            # A cross-interface comparison needs primary evidence from each
            # requested software layer (the same unit need not carry over).
            from .guide_ranking import guide_context
            def routes(text):
                return {"ros2" if route == "ros" else route for route in guide_context(text)[1]}
            requested = routes(query)
            compared = set()
            if len(requested) > 1:
                relevant = {}
                for entry in primary:
                    row = entry[-1]
                    for route in sorted(requested & routes(row["doc_path"] + " " + row["header"])):
                        relevant.setdefault(route, entry)
                if len(relevant) == len(requested):
                    leading = {entry[3]: entry for entry in relevant.values()}
                    compared = set(leading)
                    primary = list(leading.values()) + [e for e in primary if e[3] not in leading]
                    slots = max(slots, len(leading))
            selected = {}
            headings = set()
            for entry in primary[:slots]:
                row = entry[-1]
                section = (row["doc_path"], row["header"])
                # One excellent manual match need not promote its weaker
                # neighbors, or multiple parts of the same source heading.
                if section not in headings and (comparable[entry[3]] >= field_strength or entry[3] in compared):
                    selected[entry[3]] = entry
                    headings.add(section)
            first = {**selected, **first}
    return list(first.values()) + [entry for entry in scored if entry[3] not in first]


def search(root, index_dir, query: str, repository: str | None = None, source_id: str | None = None,
           version: str | None = None, limit: int | None = None, excerpt_chars: int | None = None,
           max_chars: int | None = None, match: str = "any", offset: int = 0,
           result_set_id: str | None = None, manual_id: str | None = None,
           provenance_mode: str = "inline") -> dict:
    """Lexical search with metadata pre-filtering and offset pagination.

    ``limit`` selects the page size; ``excerpt_chars`` bounds each excerpt; ``max_chars`` bounds
    the sum of excerpt characters (not the JSON envelope). ``max_chars`` is an
    optional positive total budget. Without an explicit excerpt budget a
    result can contain the entire indexed chunk. Unfiltered questions can use spare
    budget for the full original section or relevant original lines from the same section.
    ``match=all`` requires every analyzed query token in the chunk or its heading.
    Use space-separated keywords; this is not semantic matching or phrase search.

    Results are ranked by lexical matches, then ``offset`` (>= 0, default 0)
    skips that many matching chunks. Every success reports ``offset``,
    ``next_offset`` (advances by the actual returned count, so a character
    budget may stop before ``limit``; ``None`` at/past the end) and a
    deterministic ``result_set_id`` over the complete ranked match list.
    ``manual_id`` (optional) restricts results to canonical
    ``upstream/manuals/<manual_id>/page-<digits>.md`` pages; it intersects the
    other filters, never falls back to other manuals, and is part of the
    ``result_set_id`` so pages cannot be mixed across manuals.
    Pass the id back with the next ``offset``; if the index snapshot, query,
    filters or match mode changed since it was issued, ``search_changed`` is
    raised instead of silently mixing result sets.
    ``provenance_mode`` only changes output representation, never ranking,
    excerpts, filters, paging or ``result_set_id``: ``inline`` (default) keeps
    each item's full provenance; ``shared`` moves repeated document metadata of
    documents hit at least twice into top-level ``sources`` and adds
    ``provenance_ref`` to those items.
    """
    provenance_mode = _validate_provenance_mode(provenance_mode)
    root = Path(root).resolve()
    limit = _bounded_int("limit", limit, DEFAULT_LIMIT, 1)
    # With no explicit budgets the finite indexed chunks determine the
    # response size. A caller can request any positive count or text budget.
    default_preview = excerpt_chars is None and max_chars is None
    excerpt_chars = _bounded_int("excerpt_chars", excerpt_chars, HARD_CHUNK_CHARS, 1)
    max_chars = _bounded_int("max_chars", max_chars, limit * excerpt_chars, 1)
    excerpt_chars = min(excerpt_chars, max_chars)
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise RetrievalError("invalid_offset", "offset must be a non-negative integer")
    if result_set_id is not None and (not isinstance(result_set_id, str)
                                      or not _RESULT_SET_ID_RE.fullmatch(result_set_id)):
        raise RetrievalError("invalid_argument",
                             "result_set_id must be a result_set_id returned by search (64 lowercase hex chars)")
    manual_id = _validate_manual_id(manual_id)
    for name, v in (("repository", repository), ("source_id", source_id), ("version", version)):
        if v is not None and not isinstance(v, str):
            raise RetrievalError("invalid_argument", f"{name} must be a string")
    if not isinstance(match, str) or match not in ("any", "all"):
        raise RetrievalError("invalid_argument", "match must be 'any' or 'all'")
    tokens, idents, raw_terms = _parse_query(query)
    from .guide_ranking import guide_context, ros_scope_matches, ros_source_routes

    requested_ros = guide_context(query)[1] & {"ros1", "ros2"}
    if match == "all" and not tokens:
        raise RetrievalError("empty_query", "query has no searchable terms after normalization")
    if match == "any" and tokens - _QUESTION_WORDS:
        tokens = tokens - _QUESTION_WORDS
        raw_terms = [term for term in raw_terms if term.lower() not in _QUESTION_WORDS]
    matching = {"match_mode": match}
    if match == "all":
        matching["required_terms"] = sorted(tokens)
    filters = {"repository": repository, "source_id": source_id, "version": version}
    if manual_id is not None:
        filters["manual_id"] = manual_id
    con, meta = _require_fresh(root, Path(index_dir))
    try:
        con.execute("BEGIN")
        sources = load_manifest(root)["sources"] if repository is not None or version is not None else ()
        if repository and "/" not in repository:
            names = {name for (name,) in con.execute("SELECT DISTINCT repository FROM documents")}
            names.update(origin.get("repository") for source in sources
                         for origin in source.get("equivalent_origins", [])
                         if origin.get("sha256") and origin["sha256"] == source.get("sha256"))
            repository = _resolve_repository(repository, names)
            filters["repository"] = repository
        model_weights = _manual_model_weights(con, query) if match == "any" and not manual_id else {}
        # A bilingual source citation can describe an English declaration
        # in the user's language. Keep these postings separate from literals
        # for strict queries, exact identifier counts and body excerpts.
        citation_terms = {f"@citation:{word}" for word in tokens} if match == "any" else set()
        matched_tokens = _matching_chunk_tokens(con, tokens | citation_terms)
        reference = re.fullmatch(r"(?:(?:https?://github\.com/)?orbbec/)?([a-z0-9_-]+)"
                                 r"(?:\s*#\s*|/(?:issues|pull)/|\s+(?:issue|pr|工单|问题|合并请求)\s*#?\s*)([1-9]\d*)/?", query.strip(), re.I)
        sql = ("SELECT c.*, d.repository, d.source_id, d.version, d.\"commit\", d.url, d.sha256, d.expected_sha256, d.kind, "
            "d.path AS doc_path2, d.source_meta FROM chunks c JOIN documents d ON d.path=c.doc_path")
        args = ()
        if reference and match == "any":
            repo, number = reference.groups()
            # Spaces delimit the reference from the title. #1 must not match #10.
            sql += " WHERE d.kind='field-review' AND d.repository=? COLLATE NOCASE AND " \
                   "(c.header=? COLLATE NOCASE OR instr(lower(c.header), lower(?))=1)"
            key = f"{repo}#{number}"
            args = ("orbbec/" + repo, key, key + " ")
        elif source_id == "field-review":
            sql += " WHERE d.source_id=?"
            args = (source_id,)
        q = list(con.execute(sql, args))
        question_search = False
        procedure_order = {}
        requested_output = None
        if not reference and match == "any" and not any(filters.values()) and len(tokens) >= 3:
            from .research import _linked_section, _named_workflow, _workflow_citations, _workflow_section_text
            named = _named_workflow(con, query, [query])
            if named:
                from .document_navigation import _resolve
                chunk_id, _, _, path = named
                text = _workflow_section_text(con, chunk_id)
                linked_docs = set()
                linked_steps = 0
                for line in text.splitlines():
                    optional = line.startswith("- **")
                    if linked_steps >= 2 and not optional:
                        continue
                    count_before = len(linked_docs)
                    for link in _workflow_citations(line, query):
                        target = _resolve(path, link[2])
                        if target in linked_docs:
                            continue
                        section = _linked_section(con, path, target, link[2], {}, requested_ros=requested_ros)
                        if section:
                            if optional:
                                requested_output = section, target
                            else:
                                procedure_order[section] = len(procedure_order)
                            linked_docs.add(target)
                        if len(linked_docs) >= 2:
                            break
                    # A single prerequisite can cite both an environment and a
                    # wrapper. Still reserve the first source for the next step.
                    if not optional and len(linked_docs) > count_before:
                        linked_steps += 1
                    if requested_output:
                        break
            from .source_ranking import is_open_question
            question_search = is_open_question(query)
        candidates = []
        aliases = _matched_equivalent_origins(sources, repository, version)
        matched_aliases = {}
        for r in q:
            if len(requested_ros) == 1 and not ros_scope_matches(
                    requested_ros, ros_source_routes(r["doc_path"], r["header"])):
                continue
            primary_matches = (repository is None or r["repository"] == repository) and (
                version is None or version in (r["version"], r["commit"]))
            if not primary_matches:
                if r["doc_path"] not in aliases:
                    continue
                matched_aliases[r["doc_path"]] = aliases[r["doc_path"]]
            if source_id is not None and r["source_id"] != source_id:
                continue
            if manual_id is not None and _manual_page_path(manual_id, r["doc_path"]) is None:
                continue
            candidates.append(r)
        if not candidates:
            rs_id = _result_set_id(query, filters, match, str(meta.get("schema_version", "")), meta.get("manifest_sha256", ""), [])
            if result_set_id is not None and result_set_id != rs_id:
                raise _search_changed()
            return _with_provenance_mode({"query": query, "results": [], "count": 0, "total_matches": 0, "excerpt_chars_sum": 0,
                    "filters": filters,
                    "offset": offset, "next_offset": None, "result_set_id": rs_id,
                    "note": "no documents matched metadata filters" if q else "index empty", "retrieval_mode": "lexical", **matching}, provenance_mode, "results")
        # Prefer the requested integration when several layers describe the same operation.
        # Explicit repository constraints and all-term matching still apply to every hit.
        requested_repo = None
        if requested_ros == {"ros1"}:
            requested_repo = "orbbec/OrbbecSDK_ROS1"
        elif requested_ros == {"ros2"}:
            requested_repo = "orbbec/OrbbecSDK_ROS2"
        elif not requested_ros and ("python" in tokens or "pyorbbecsdk" in tokens):
            requested_repo = "orbbec/pyorbbecsdk"
        elif not requested_ros and "cpp" in tokens:
            requested_repo = "orbbec/OrbbecSDK_v2"
        natural = not reference and match == "any" and not any(filters.values()) and len(tokens) >= 3
        workflow_parts = _workflow_paragraphs(query) if natural else []
        if workflow_parts:
            # A host name in a project brief should not take a slot reserved
            # for technical identifiers ahead of the requested procedures.
            idents = [term for term in idents if term.casefold() != "macos"]
        symbol_patterns = [re.compile(r"(?<![a-z0-9_])" + re.escape(t) + r"(?![a-z0-9_])", re.I)
                           for t in idents]
        # An uppercase token in a guide-only lookup can name a literal
        # metadata field or pin label. Prefer the spelling used in the
        # documentation over accidental prose matches.
        label_pattern = None
        if source_id == "knowledge" and match == "any":
            label = _norm(query).strip()
            if re.fullmatch(r"[A-Z][A-Z0-9]{2,}", label):
                label_pattern = re.compile(r"(?<![A-Za-z0-9_])" + label + r"(?![A-Za-z0-9_])")
        endpoints = set(_ENDPOINT.findall(query)) if match == "any" else set()
        versions = set(_VERSION_VALUE.findall(query)) if match == "any" else set()
        # rank with BM25-ish idf over candidate chunks
        scored = []
        q_core = sorted(tokens)
        df_map: dict[str, int] = {}
        for r in candidates:
            for term in matched_tokens.get(r["id"], ()):
                df_map[term] = df_map.get(term, 0) + 1
        query_heading = _heading_terms(query) if match == "any" else set()
        from .camera_terms import count_concepts, query_concepts
        concepts = query_concepts(query) if match == "any" else []
        heading_tokens = {}
        path_bonuses = {}
        path_query = query_heading - _PATH_NOISE if natural else set()
        subtopics = []
        from .reference_intent import has_resource_reference_intent
        resource_lookup = natural and has_resource_reference_intent(query)
        prefer_current_guides = natural and (resource_lookup or not re.search(
            r"变更记录|维护记录|更新历史|changelog|change log|revision history|knowledge/log\.md", query, re.I))
        if natural:
            from .guide_ranking import guide_applicability, rank_guide_paths
            guide_scope = guide_context(query)
            weights_for_brief = rank_guide_paths(root, query, normalize=False)
            scale = max(weights_for_brief.values(), default=1.0)
            guide_weights = {path: strength / scale for path, strength in weights_for_brief.items()}
            for paragraph in workflow_parts:
                scores = rank_guide_paths(root, paragraph, context=query, normalize=False)
                if scores:
                    # A generic introductory paragraph can have a first-ranked
                    # result even with very little evidence. Keep its strength on
                    # the same scale as the substantive instructions in the brief.
                    divisor = max(scale, max(scores.values()))
                    relevance = {path: score / divisor for path, score in scores.items()}
                    subtopics.append(relevance)
                    for path, strength in relevance.items():
                        guide_weights[path] = max(guide_weights.get(path, 0.0), 0.75 * strength)
        else:
            guide_weights = {}
        free_terms = [w.lower().strip() for w in raw_terms
                      if len(w.strip()) >= 2 and w.lower().strip() not in _STOP and not _CJK.search(w)]
        weights = _term_weights(df_map, len(candidates))
        case_search = match == "any" and len(tokens) >= 3 and not reference
        field_rows = [r for r in candidates if r["kind"] == "field-review"] if case_search else []
        field_weights = weights
        if natural and field_rows:
            local_df = {}
            for row in field_rows:
                for term in matched_tokens.get(row["id"], ()):
                    local_df[term] = local_df.get(term, 0) + 1
            field_weights = _term_weights(local_df, len(field_rows))
        local_scores = {}
        for r in candidates:
            ct = matched_tokens.get(r["id"], set())
            if match == "all" and not tokens.issubset(ct):
                continue
            cl = (r["header"] + "\n" + r["text"]).lower()
            matched = tokens & ct
            field = case_search and r["kind"] == "field-review"
            scoring_weights = field_weights if field else weights
            total = sum(scoring_weights[t] for t in q_core if t in ct)
            if r["content_kind"] == "code" and r["doc_path"].startswith("upstream/"):
                # A label belongs to this indexed source range, not its file.
                # Use its strongest evidence without counting the same term
                # twice when both the source and the link describe it.
                for key in sorted(ct & citation_terms):
                    word = key.removeprefix("@citation:")
                    literal_weight = weights[word] if word in matched else 0.0
                    total += max(0.0, weights[key] - literal_weight)

            # phrase bonuses
            exact_symbols = sum(bool(pattern.search(cl)) for pattern in symbol_patterns)
            if endpoints or versions or label_pattern:
                source = r["header"] + "\n" + r["text"]
                if label_pattern:
                    exact_symbols += bool(label_pattern.search(source))
                if endpoints:
                    exact_symbols += len(endpoints.intersection(_ENDPOINT.findall(source)))
                if versions:
                    exact_symbols += len(versions.intersection(_VERSION_VALUE.findall(source)))
            total += 5.0 * exact_symbols
            for wl in free_terms:
                if wl in cl and (not wl[0].isdigit() or wl in ct):
                    total += 1.0
            if concepts:
                # Require a lexical foothold or several matching technical concepts.
                # The union search can thus discover another language without adding
                # inferred terms to strict queries, filters or identifier matches.
                concept_hits = count_concepts(cl, concepts)
                if total or concept_hits >= 2 or (concept_hits and count_concepts(r["header"].lower(), concepts)):
                    total += 4.0 * concept_hits * concept_hits / len(concepts)
            if total <= 0:
                continue
            if query_heading:
                header = r["header"].rsplit(" > ", 1)[-1]
                if header not in heading_tokens:
                    heading_tokens[header] = _heading_terms(header)
                overlap = query_heading & heading_tokens[header]
                if overlap:
                    # A specific section matching several concepts is a better entry
                    # than a single keyword repeated in every page's parent title.
                    total *= 1 + len(overlap) / len(query_heading)
            if path_query and not field:
                path = r["doc_path"]
                if path not in path_bonuses:
                    path_bonuses[path] = min(3, len(_path_terms(path) & path_query))
                total *= 1 + 0.12 * path_bonuses[path]
            if requested_repo and r["repository"] == requested_repo:
                total *= 1.25
            elif requested_repo and r["repository"] in {
                    "orbbec/OrbbecSDK_v2", "orbbec/pyorbbecsdk", "orbbec/OrbbecSDK_ROS1", "orbbec/OrbbecSDK_ROS2"}:
                total *= 0.8
            if model_weights and r["doc_path"].startswith("upstream/manuals/"):
                total *= model_weights.get(r["doc_path"].rsplit("/", 1)[0], 1.0)
            if field:
                local_scores[r["id"]] = round(total, 4)
            if natural:
                total *= guide_applicability(r["doc_path"], guide_scope)
            scored.append((exact_symbols, round(total, 4), len(matched), r["id"], r))
        def passage_order(entry):
            symbols, score, count, chunk_id, row = entry
            # The maintenance journal often names many unrelated APIs. Keep it
            # searchable while favoring their operating instructions by default.
            if source_id == "field-review" and match == "any" and len(tokens) >= 3:
                # A product or library name in a question can also look like an API
                # symbol. Keep its existing exact-match bonus while ranking the
                # whole symptom above unrelated reports that only share that name.
                return (0, -score, -count, chunk_id)
            if prefer_current_guides and row["doc_path"] == "knowledge/LOG.md":
                return (0, -0.35 * score, -count, chunk_id)
            return (-symbols, -score, -count, chunk_id)
        scored.sort(key=passage_order)
        scored = _promote_guide_entries(scored, guide_weights, subtopics)
        case_evidence = set()
        if field_rows and (source_id == "field-review" or (natural and not subtopics)):
            scored = _rank_case_evidence(root, query, scored, field_rows, local_scores, field_only=source_id == "field-review",
                                         case_evidence=case_evidence)
        if question_search and prefer_current_guides and (resource_lookup or not subtopics and not procedure_order):
            from .source_ranking import rank_open_question
            scored = rank_open_question(con, root, meta, query, scored, candidates, field_rows, case_evidence, model_weights)
        if procedure_order:
            # Keep matching prerequisites in authored order across result pages.
            scored.sort(key=lambda entry: procedure_order.get(entry[3], len(procedure_order)))
        if requested_output:
            section, target = requested_output
            if not any(row["doc_path"] == target for *_, row in scored[:DEFAULT_LIMIT]):
                # An optional output adds a reference only if the first page
                # does not already cover that source.
                procedure_order[section] = len(procedure_order)
                scored.sort(key=lambda entry: procedure_order.get(entry[3], len(procedure_order)))
        rs_id = _result_set_id(query, filters, match, str(meta.get("schema_version", "")),
                               meta.get("manifest_sha256", ""), [(score, nm, _id) for _symbols, score, nm, _id, _r in scored])
        if result_set_id is not None and result_set_id != rs_id:
            raise _search_changed()
        page = scored[offset:]
        # Load the manual registry at most once per call; only when a manual page
        # can actually be returned, so other searches do no extra file I/O.
        registry = _load_manuals_registry(root) if any(
            _MANUAL_PAGE_RE.fullmatch(r["doc_path"]) for *_x, r in page[:limit]) else None
        results = []
        used = 0
        terms_for_snip = idents + [w for w in raw_terms if len(w) >= 2] + sorted(q_core, key=len, reverse=True)[:5]
        # An English query can rank a Chinese instruction (and conversely).
        # Include its actual technical terms when choosing the visible body window.
        terms_for_snip.extend(alias for aliases, _ in concepts for alias in aliases)
        parameter_question = bool(_PARAMETER_QUESTION.search(query))
        for symbol_count, score, nm, _id, r in page:
            if len(results) >= limit or used >= max_chars:
                break
            budget = min(excerpt_chars, max_chars - used)
            snip, trunc, s, e = _excerpt(r["text"], terms_for_snip, budget, identifiers=idents,
                                         parameter_question=parameter_question)
            used += len(snip)
            results.append({
                "id": r["id"],
                "score": score,
                "matched_terms": nm,
                "matched_identifiers": symbol_count,
                "excerpt": snip,
                "excerpt_chars": len(snip),
                "excerpt_truncated": trunc,
                "excerpt_start_in_chunk": s,
                "excerpt_end_in_chunk": e,
                "chunk_truncated": bool(r["incomplete"]),
                "chunk_context_complete": not bool(r["incomplete"]),
                # context_complete is True only for a whole source chunk shown untruncated.
                "context_complete": not bool(r["incomplete"]) and not trunc,
                "content_kind": r["content_kind"],
                "provenance": _provenance(r, registry=registry),
            })
        per_excerpt_cap = excerpt_chars
        if default_preview and question_search and not subtopics and not procedure_order and prefer_current_guides:
            from .document_read import complete_page_sections
            complete_page_sections(con, root, results, max_chars - used, query=query)
            used = sum(hit["excerpt_chars"] for hit in results)
            per_excerpt_cap = max_chars
        for item in results:
            provenance = item["provenance"]
            if provenance["path"] in matched_aliases:
                provenance["matched_equivalent_origin"] = matched_aliases[provenance["path"]]
        next_offset = offset + len(results) if results and offset + len(results) < len(scored) else None
        from .document_navigation import build_document_context, cited_public_sources
        document_context = build_document_context(q, [r["provenance"]["path"] for r in results],
                                                  excerpt_chars=excerpt_chars, reference_limit=limit)
        citations = cited_public_sources(con, results, "excerpt", limit)
        return _with_provenance_mode({"query": query, "results": results, "count": len(results), "total_matches": len(scored),
                "excerpt_chars_sum": used, "excerpt_chars_cap": max_chars, "per_excerpt_cap": per_excerpt_cap,
                "filters": filters,
                "offset": offset, "next_offset": next_offset, "result_set_id": rs_id,
                "retrieval_mode": "lexical",
                **matching,
                "document_context": document_context,
                **({"cited_sources": citations} if citations else {}),
                "next_stage": "use get_chunk to expand evidence; scope=document reads the original parent document. "
                              "document_context exposes explicit references, not additional search hits",
                "rebuild_required": False}, provenance_mode, "results")
    except sqlite3.DatabaseError as exc:
        raise RetrievalError("index_corrupt", f"index unreadable ({exc}); run rebuild") from exc
    finally:
        con.close()


def _search_changed() -> RetrievalError:
    return RetrievalError(
        "search_changed",
        "result_set_id does not match the current index, query, filters or match mode; "
        "restart from offset 0 without result_set_id and use the newly returned result_set_id")


SEARCH_AUTO_INDEX_CODES = ("index_missing", "index_stale")


def search_with_auto_index(root, index_dir, *args, auto_index: bool = True, lock_factory=None, **kwargs) -> dict:
    """Search, preparing a missing/stale index once for the first query.

    Strict ``search`` validates arguments and serves fresh indexes unchanged.
    Only missing/stale indexes trigger one strict-source build under the
    cross-process index lock, after rechecking whether another process built
    it meanwhile. Other errors (corrupt index, invalid input) pass through
    untouched. Adds a small ``auto_index`` action/reason only when it acted.
    ``search_changed`` is never retried: paging against a replaced snapshot
    must restart from offset 0, not silently switch result sets.
    """
    return read_with_auto_index(search, root, index_dir, *args, auto_index=auto_index,
                                lock_factory=lock_factory, **kwargs)


def read_with_auto_index(reader, root, index_dir, *args, auto_index=True, lock_factory=None, **kwargs):
    """Prepare a missing/stale index once for a validated read operation."""
    try:
        return reader(root, index_dir, *args, **kwargs)
    except RetrievalError as exc:
        if not auto_index or exc.code not in SEARCH_AUTO_INDEX_CODES:
            raise
        reason = exc.code
    if lock_factory is None:
        from .indexlock import index_lock as lock_factory
    index_dir = Path(index_dir)
    with lock_factory(index_dir):
        try:
            out = reader(root, index_dir, *args, **kwargs)  # another process may have published it
            out["auto_index"] = {"action": "reused", "reason": reason}
            return out
        except RetrievalError as exc:
            if exc.code not in SEARCH_AUTO_INDEX_CODES:
                raise
        _build_unlocked(Path(root).resolve(), index_dir, strict_sources=True)
        try:
            out = reader(root, index_dir, *args, **kwargs)
        except RetrievalError as exc:
            if exc.code in SEARCH_AUTO_INDEX_CODES:
                raise RetrievalError(exc.code, exc.message + " (automatic index preparation did not make "
                                     "the index current)") from exc
            raise
        out["auto_index"] = {"action": "built", "reason": reason}
        return out


_REVIEWED = "reviewed"
_CONVERSION_SCOPE = ("document conversion review only, not device validation; "
                     "render the original PDF for diagrams and ambiguous values")


def _load_manuals_registry(root: Path) -> dict:
    """Read manifests/manuals.json once per call; never raise for a broken registry.

    Returns ``{"status": ok|missing|invalid, "manuals": {id: record}, "pages": {(id, path): entry}}``.
    A repeated manual ID, or the same (manual, path) with conflicting records,
    is kept in ``invalid``: its records are not used for any review claim.
    """
    path = root / "manifests" / "manuals.json"
    if not path.is_file():
        return {"status": "missing", "manuals": {}, "pages": {}, "invalid": set()}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "invalid", "manuals": {}, "pages": {}, "invalid": set()}
    docs = data.get("documents") if isinstance(data, dict) else None
    if not isinstance(docs, list):
        return {"status": "invalid", "manuals": {}, "pages": {}, "invalid": set()}
    manuals, pages, invalid, seen_ids = {}, {}, set(), set()
    for rec in docs:
        if not isinstance(rec, dict) or not isinstance(rec.get("id"), str):
            continue
        mid = rec["id"]
        if mid in seen_ids:
            invalid.add(mid)
            continue
        seen_ids.add(mid)
        manuals[mid] = rec
        entries = rec.get("pages")
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                continue
            key = (mid, entry["path"])
            if key in pages and pages[key] != entry:
                invalid.add(key)
            else:
                pages[key] = entry
    return {"status": "ok", "manuals": manuals, "pages": pages, "invalid": invalid}


def _manual_provenance(manual_id: str, doc_path: str, doc_sha: str | None, registry) -> dict:
    """Registry facts for one indexed manual page, gated on its exact indexed path.

    A conversion review is reported only
    when the registry record's path is exactly the indexed path and its page
    number and hash agree; a conversion review is never device validation.
    Missing, broken or mismatching metadata is unknown evidence
    (``unverified``), not evidence of an unreviewed page.
    """
    page_match = _MANUAL_PAGE_RE.fullmatch(doc_path)
    if page_match is None:  # only canonical manual page paths reach here
        raise ValueError(f"not a manual page path: {doc_path!r}")
    physical_page = int(page_match[2])
    out = {"manual_id": manual_id, "physical_page": physical_page, "attribution_note": ATTRIBUTION_NOTE,
           "extraction_method": "not_recorded", "structured_review_status": "unverified"}
    status = registry.get("status") if registry else "missing"
    valid = status == "ok"
    rec = registry["manuals"].get(manual_id) if valid else None
    invalid = registry.get("invalid", set()) if valid else set()
    note = None
    problems: list[str] = []
    if status == "missing":
        out["manual_metadata_status"] = "metadata_missing"
        note = "no manual registry"
    elif not valid:
        out["manual_metadata_status"] = "metadata_invalid"
        note = "manual registry unreadable"
    elif manual_id in invalid:
        out["manual_metadata_status"] = "manual_id_duplicate"
        note = "registry repeats this manual ID; its records are not used"
    elif rec is None:
        out["manual_metadata_status"] = "manual_not_in_registry"
        note = "manual not in registry"
    elif (manual_id, doc_path) in invalid:
        out["manual_metadata_status"] = "page_record_conflict"
        note = "registry has conflicting records for this page path; not used"
    else:
        entry = registry["pages"].get((manual_id, doc_path))
        if entry is None:
            out["manual_metadata_status"] = "page_not_in_registry"
            note = "this exact page path is not registered"
        else:
            problems = []
            page = entry.get("page")
            if "page" in entry and (isinstance(page, bool) or page != physical_page):
                problems.append("page_number_mismatch")
            # search/get already require a fresh index against current sources.
            # Bind review metadata to that indexed body without rereading it per hit.
            if not isinstance(entry.get("sha256"), str):
                problems.append("page_hash_missing")
            elif not entry["sha256"] or entry["sha256"].lower() != (doc_sha or ""):
                problems.append("page_hash_mismatch")
            review = entry.get("structured_review_status")
            if problems:
                out["manual_metadata_status"] = "+".join(problems)
                note = "registry record for this path does not match the indexed page; review evidence unverified"
            else:
                # The record describes this exact registered path, page and body,
                # so its current extraction method may be reported as such.
                out["manual_metadata_status"] = "ok"
                out["extraction_method"] = _entry_method(entry)
                if not isinstance(review, str) or not review.strip():
                    note = "registry record has no conversion review status for this page"
                else:
                    out["structured_review_status"] = review
                    if review == _REVIEWED:
                        out["conversion"] = f"{out['extraction_method']}; source conversion reviewed"
    if problems and out["structured_review_status"] != _REVIEWED and _claims_reviewed(entry):
        # The record cannot describe this indexed text; say the claim was withheld.
        out["review_claim_withheld"] = True
    if rec is not None:
        candidate = rec.get("original_pdf_path") or rec.get("pdf_path")
        if candidate == f"upstream/manuals/{manual_id}/original.pdf":
            out["original_pdf_path"] = candidate
    if "conversion" not in out and out["structured_review_status"] != "unverified":
        out["conversion"] = (f"{out['extraction_method']}; conversion review status "
                             f"{out['structured_review_status']} (not reviewed)")
    elif "conversion" not in out:
        out["conversion"] = "conversion review status unverified"
    if note is not None:
        out["conversion_notice"] = note + " (" + _CONVERSION_SCOPE + ")"
    else:
        out["conversion_notice"] = _CONVERSION_SCOPE
    return out


def _claims_reviewed(entry) -> bool:
    return entry.get("structured_review_status") == _REVIEWED


def _entry_method(entry) -> str:
    """Current extraction method as registered; history is not evidence for the current body."""
    method = entry.get("extraction_method")
    return method if isinstance(method, str) and method else "not_recorded"


def _provenance(r, start: int | None = None, end: int | None = None, registry=None) -> dict:
    is_knowledge = r["doc_path"].startswith("knowledge/")
    p = {
        "source_id": r["source_id"], "path": r["doc_path"], "sha256": r["sha256"],
        "kind": r["kind"], "chunk_id": r["id"], "header": r["header"],
        "part_index": r["part_index"], "part_count": r["part_count"],
        "chunk_context_complete": not bool(r["incomplete"]),
    }
    if is_knowledge:
        p.update({"citation": f"knowledge:{r['doc_path']}#{r['id']}", "repository": r["repository"] or None,
                  "commit": None, "url": None})
    else:
        p.update({"citation": f"{r['url'] or r['doc_path']}", "repository": r["repository"],
                  "commit": r["commit"], "version": r["version"], "url": r["url"],
                  "start_line": start if start is not None else r["start_line"],
                  "end_line": end if end is not None else r["end_line"],
                  "document_start_line": r["start_line"], "document_end_line": r["end_line"]})
    if r["kind"] == "field-review":
        # The row is an editorial finding with a link to its public thread.
        matched = re.search(r"https://github\.com/orbbec/[^/\s]+/(?:issues|pull)/[0-9]+$", r["text"])
        if matched:
            p["url"] = matched.group()
            p["citation"] = p["url"]
    p["source_range_scope"] = "source block range; rendered text may repeat headings/fences/table headers"
    try:
        source_meta = json.loads(r["source_meta"] or "{}")
    except (TypeError, ValueError) as exc:
        raise RetrievalError("index_corrupt", "invalid document metadata; rebuild") from exc
    p.update(source_meta)
    if "retrieval_transform" in source_meta:
        p["source_range_scope"] = (
            "original HTML block range; extracted text may repeat heading/table context"
            if source_meta["retrieval_transform"].get("extracted") else
            "original HTML lines; raw fallback, see retrieval_transform warnings")
        p["hash_scope"] = "sha256 identifies the unchanged original HTML, not the rendered extraction"
    if source_meta.get("content_form") == "prepared_reference":
        p["attribution_note"] = ATTRIBUTION_NOTE
        p["source_range_scope"] = "local prepared document range; original upstream layout may differ"
        p["hash_scope"] = "sha256 is local content; upstream_sha256 is the pinned upstream original"
    elif source_meta.get("content_form") == "archive_member":
        p["source_range_scope"] = "extracted archive member range; source URL identifies the archive"
        p["hash_scope"] = "sha256 is extracted member content; archive_sha256 is the containing archive"
    # Derived manual pages retain a physical-page identity even in lexical results.
    manual_match = _MANUAL_PAGE_RE.fullmatch(r["doc_path"])
    if manual_match:
        p["start_line"] = r["start_line"]
        p["end_line"] = r["end_line"]
        p.update(_manual_provenance(manual_match[1], r["doc_path"], r["sha256"], registry))
        return p
    p["start_line"] = r["start_line"]
    p["end_line"] = r["end_line"]
    if not is_knowledge and r["kind"] != "field-review":
        from .document_navigation import pinned_source_citation
        p["citation"] = pinned_source_citation(r, source_meta, p["start_line"], p["end_line"])
    return p


# --------------------------------------------------------------------------
# get_chunk
# --------------------------------------------------------------------------

def _chunk_navigation(con, current) -> dict:
    """Use contiguous section parts, never title equality, to determine context."""
    rows = list(con.execute(
        "SELECT id, chunk_index, header, part_index, part_count FROM chunks "
        "WHERE doc_path=? ORDER BY chunk_index", (current["doc_path"],)))
    if any(r["chunk_index"] != i for i, r in enumerate(rows)):
        raise RetrievalError("index_corrupt", "document chunk order is invalid; rebuild")
    # Repeated headings remain separate: ordinals identify contiguous sections.
    sections = []
    cursor = 0
    while cursor < len(rows):
        first = rows[cursor]
        count = first["part_count"]
        if not isinstance(count, int) or count < 1 or cursor + count > len(rows):
            raise RetrievalError("index_corrupt", "invalid section part count; rebuild")
        group = rows[cursor:cursor + count]
        if any(r["part_index"] != i or r["part_count"] != count or r["header"] != first["header"]
               for i, r in enumerate(group)):
            raise RetrievalError("index_corrupt", "inconsistent section parts; rebuild")
        sections.append(group)
        cursor += count
    selected = next((i for i, group in enumerate(sections)
                     if any(r["id"] == current["id"] for r in group)), None)
    if selected is None:
        raise RetrievalError("index_corrupt", "chunk is absent from its document; rebuild")
    group = sections[selected]
    pos = current["part_index"]
    def section_link(index):
        if not 0 <= index < len(sections):
            return None
        first = sections[index][0]
        return {"first_chunk_id": first["id"], "header": first["header"]}
    return {
        "previous_chunk_id": group[pos - 1]["id"] if pos else None,
        "next_chunk_id": group[pos + 1]["id"] if pos + 1 < len(group) else None,
        "context_navigation": {
            "scope": "same document snapshot, in source order; not semantic relevance",
            # The head chunk of this source snapshot (same source_id and path);
            # navigate there directly instead of stepping through every section.
            "document_first_chunk_id": rows[0]["id"],
            "section_first_chunk_id": group[0]["id"],
            "previous_section": section_link(selected - 1),
            "next_section": section_link(selected + 1),
        },
    }


def get_chunk(root, index_dir, chunk_id: str | None = None, max_chars: int | None = None,
              offset: int | None = None, document_path: str | None = None, scope: str = "chunk") -> dict:
    root = Path(root).resolve()
    if scope not in ("chunk", "section", "document"):
        raise RetrievalError("invalid_argument", "scope must be chunk, section or document")
    if document_path is not None:
        if chunk_id is not None:
            raise RetrievalError("invalid_chunk_selector", "provide either chunk_id or document_path, not both")
        # An exact indexed key, never an arbitrary filesystem read or a fuzzy filename match.
        if (not isinstance(document_path, str) or not document_path
                or "\\" in document_path or ":" in document_path
                or any(part in ("", ".", "..") for part in document_path.split("/"))):
            raise RetrievalError("invalid_document_path", "document_path must be an exact root-relative indexed path")
    elif not isinstance(chunk_id, str) or not re.fullmatch(r"c_[0-9a-f]{20}", chunk_id):
        raise RetrievalError("invalid_chunk_id", "chunk_id must be an opaque id returned by search (c_<20 hex>)")
    max_chars = _bounded_int("max_chars", max_chars, HARD_CHUNK_CHARS if scope == "chunk" else DEFAULT_DOCUMENT_CHARS, 1)
    if offset is None:
        offset = 0
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise RetrievalError("invalid_offset", "offset must be a non-negative integer")
    if scope in ("section", "document"):
        from .document_read import read_document
        return read_document(root, index_dir, chunk_id, document_path, max_chars, offset, scope=scope)
    from .document_navigation import cited_guide_read

    con, meta = _require_fresh(root, Path(index_dir))
    try:
        n = con.execute("SELECT count(*) FROM chunks").fetchone()[0]
        if isinstance(n, int) and n != int(meta.get("n_chunks", n)):
            raise RetrievalError("index_corrupt", "chunk count does not match index metadata; run rebuild")
        if document_path is not None:
            first = con.execute("SELECT id FROM chunks WHERE doc_path=? ORDER BY chunk_index LIMIT 1",
                                (document_path,)).fetchone()
            if first is None:
                raise RetrievalError("unknown_document", "path has no indexed text; use search or the API/manual tools to locate the source")
            chunk_id = first["id"]
        r = con.execute(
            "SELECT c.*, d.repository, d.source_id, d.version, d.\"commit\", d.url, d.sha256, d.expected_sha256, d.kind, d.source_meta "
            "FROM chunks c JOIN documents d ON d.path=c.doc_path WHERE c.id=?", (chunk_id,)).fetchone()
        if r is None:
            raise RetrievalError("unknown_chunk_id", f"no chunk with id {chunk_id}; rebuild or re-run search")
        text = r["text"]
        if offset > len(text):
            raise RetrievalError("offset_out_of_range", f"offset {offset} exceeds chunk length {len(text)}")
        part = text[offset:offset + max_chars]
        navigation = _chunk_navigation(con, r)
        citations = cited_guide_read(con, r["doc_path"], part, DEFAULT_LIMIT)
    except sqlite3.DatabaseError as exc:
        raise RetrievalError("index_corrupt", f"index unreadable ({exc}); run rebuild") from exc
    finally:
        con.close()
    end = offset + len(part)
    next_offset = end if end < len(text) else None
    fragment_complete = offset == 0 and next_offset is None
    chunk_complete = not bool(r["incomplete"])
    registry = _load_manuals_registry(root) if _MANUAL_PAGE_RE.fullmatch(r["doc_path"]) else None
    prov = _provenance(r, registry=registry)
    prov["chunk_total_chars"] = len(text)
    if chunk_complete:
        chunk_scope = "complete source chunk"
    else:
        chunk_scope = f"section part {r['part_index'] + 1}/{r['part_count']} (incomplete chunk)"
    return {
        **navigation,
        **({"cited_sources": citations} if citations else {}),
        "id": chunk_id, "text": part, "offset": offset, "returned_chars": len(part),
        "chunk_total_chars": len(text), "next_offset": next_offset,
        "truncated": next_offset is not None,
        # context_complete describes this returned fragment only.
        "context_complete": fragment_complete and chunk_complete,
        "chunk_context_complete": chunk_complete,
        "content_kind": r["content_kind"],
        "completeness_note": _completeness_note(fragment_complete, chunk_scope),
        "provenance": prov,
        "rebuild_required": False,
    }


def _completeness_note(fragment_complete: bool, chunk_scope: str) -> str:
    """State exactly what the current response covers; never claim the whole document."""
    fragment = ("this response returns the whole current chunk" if fragment_complete else
                "this response returns only part of the current chunk; read from offset 0 for omitted earlier text "
                "and follow next_offset when non-null for later text")
    return (f"{fragment}; {chunk_scope}; the rest of the document is not included. "
            "Include only the parts needed for the question; these flags do not show whether "
            "the retrieved text is sufficient evidence")


# --------------------------------------------------------------------------
# Capabilities
# --------------------------------------------------------------------------

def list_capabilities(root, index_dir=None, category: str | None = None, offset: int = 0, limit: int = 50) -> dict:
    root = Path(root).resolve()
    p = root / "manifests" / "capabilities.json"
    if not p.is_file():
        raise RetrievalError("capabilities_missing", f"{p} not found; capability evidence unavailable")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RetrievalError("capabilities_invalid", f"cannot parse capabilities.json: {exc}") from exc
    if not isinstance(data, dict):
        raise RetrievalError("capabilities_invalid", "capabilities.json must be an object")
    caps = data.get("capabilities")
    if not isinstance(caps, list):
        raise RetrievalError("capabilities_invalid", "capabilities.json must contain a 'capabilities' list")
    if category is not None and not isinstance(category, str):
        raise RetrievalError("invalid_argument", "category must be a string")
    items = []
    for c in caps:
        if not isinstance(c, dict):
            continue
        if category is not None:
            hay = json.dumps(c, ensure_ascii=False).lower()
            if category.lower() not in hay:
                continue
        items.append({k: c.get(k) for k in ("id", "name", "status", "description", "limitations", "evidence")
                      if k in c} | {k: c[k] for k in c if k not in ("id", "name", "status", "description", "limitations", "evidence")})
    total = len(items)
    offset = _bounded_int("offset", offset, 0, 0, max(total, 1))
    limit = _bounded_int("limit", limit, 50, 1)
    items = items[offset:offset+limit]
    return {
        "total": total, "offset": offset,
        "next_offset": offset+len(items) if offset+len(items)<total else None,
        "inventory_complete": data.get("inventory_complete", False),
        "capabilities": items, "count": len(items), "category_filter": category,
        "disclaimer": data.get("disclaimer") or (
            "Evidence is document facts and documented capability support, not current device readings. "
            "No hardware was queried; status reflects documentation only."),
        "schema_version": data.get("schema_version"),
    }


def status(root, index_dir) -> dict:
    root = Path(root).resolve()
    try:
        st = check_status(root, index_dir)
        return {"index": str(_index_path(Path(index_dir))), **st}
    except RetrievalError as exc:
        man = load_manifest(root)
        return {"index": str(_index_path(Path(index_dir))), "status": "missing" if exc.code == "index_missing" else "corrupt",
                "error": exc.code, "detail": exc.message, "rebuild_required": True,
                "manifest_sources": len(man["sources"])}
