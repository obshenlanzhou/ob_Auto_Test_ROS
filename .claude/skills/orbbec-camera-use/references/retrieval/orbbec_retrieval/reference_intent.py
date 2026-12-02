"""Identify source passages for explicit reference lookups."""

from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

from .document_navigation import _LINK, _resolve
from .resources import _model_matches


_SIGNATURE = re.compile(
    r"\b(?:function signature|declaration|parameter|argument|return type)\b"
    r"|\b(?:what|which) unit\b|声明|签名|参数|返回类型|(?:什么|哪个)单位", re.I)
_SYMBOL = re.compile(
    r"(?<![\w.])(?:[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+){2,}"
    r"|(?-i:[a-z][a-z0-9]+[A-Z][A-Za-z0-9]*)|[A-Za-z][A-Za-z0-9_]*(?=\s*\())\b")
_NATIVE_HEADER = (".h", ".hh", ".hpp", ".hxx", ".pyi")
_DOWNLOAD = re.compile(
    r"\bwhere\b[^?;\n]{0,90}\bdownload\b|\bdownload\s+link\b"
    r"|(?:哪里|哪儿|何处|从哪)[^？；\n]{0,30}下载|下载(?:链接|地址|入口)", re.I)
_LOCATE = re.compile(r"\bwhere (?:is|can|to|do)\b|哪里(?:查|看)|哪儿(?:查|看)|何处", re.I)
_FIRMWARE = re.compile(r"\bfirmware\b|固件", re.I)
_DOWNLOAD_HEADING = re.compile(r"download|下载", re.I)
_ARCHIVE = re.compile(r"\.(?:zip|tar\.gz|tgz|img|bin|deb|rpm)$", re.I)
_CHANGELOG = re.compile(r"\b(?:changelog|release notes|release history)\b|变更记录|发布记录|更新日志", re.I)
_MANUAL_PAGE = re.compile(r"upstream/manuals/[^/]+/page-\d+\.md")


def has_resource_reference_intent(query):
    return bool(_FIRMWARE.search(query)
                and (_DOWNLOAD.search(query) or _CHANGELOG.search(query) and _LOCATE.search(query)))


def _native_declarations(rows, symbols):
    prefix = r"(?m)^[ \t]*(?!(?:return|if|while|for|switch|throw)\b)[A-Za-z_][\w<>:*&, \t]*[ \t*&]"
    patterns = [re.compile(prefix + re.escape(symbol) + r"[ \t]*\(") for symbol in symbols]
    return (row for row in rows if row["doc_path"].startswith("upstream/")
            and row["doc_path"].lower().endswith(_NATIVE_HEADER)
            and any(pattern.search(row["text"]) for pattern in patterns))


def explicit_reference(query, rows, *, models=()):
    """Return one indexed source chunk for a precisely requested reference.

    Pass ranked candidate rows with id, doc_path, header and text. Models are
    exact already recognized product identities. Ordinary usage questions
    and troubleshooting continue through the ordinary source/case ranking.
    """
    if _SIGNATURE.search(query):
        identifiers = tuple(dict.fromkeys(_SYMBOL.findall(query)))
        if identifiers:
            native = next(_native_declarations(rows, identifiers), None)
            if native is not None:
                return native["id"]

    if not models or not has_resource_reference_intent(query):
        return None

    changelog = _CHANGELOG.search(query)
    heading_intent = _CHANGELOG if changelog else _DOWNLOAD_HEADING
    original_page = None
    for row in rows:
        if not row["doc_path"].startswith(("knowledge/", "upstream/")):
            continue
        heading = row["header"].rsplit(" > ", 1)[-1]
        if not (_FIRMWARE.search(heading) and heading_intent.search(heading)):
            continue
        content = heading + "\n" + row["text"]
        if not all(_model_matches(model, content) for model in models):
            continue
        for link in _LINK.finditer(row["text"]):
            try:
                target = urlsplit(link[2].strip("<>"))
            except ValueError:
                continue
            if changelog and target.scheme in ("", "https") and target.path.lower().endswith(".pdf"):
                if row["doc_path"].startswith("knowledge/"):
                    return row["id"]
                if original_page is None:
                    original_page = row["id"]
            if not changelog and target.scheme == "https" and _ARCHIVE.search(target.path):
                return row["id"]
    return original_page


def linked_pdf_pages(con, row):
    """Follow an authored file reference to its own cited physical pages."""
    path = row["doc_path"]
    if not path.startswith("knowledge/"):
        return []
    position = row["chunk_index"] - row["part_index"]
    text = "\n".join(body for (body,) in con.execute(
        "SELECT text FROM chunks WHERE doc_path=? AND chunk_index-part_index=? ORDER BY chunk_index",
        (path, position)))
    links, public_pdfs = [], set()
    for link in _LINK.finditer(text):
        try:
            parsed = urlsplit(link[2].strip("<>"))
        except ValueError:
            continue
        target = _resolve(path, link[2])
        if target:
            links.append((target, unquote(parsed.fragment).casefold()))
        elif parsed.scheme == "https" and parsed.path.lower().endswith(".pdf"):
            public_pdfs.add(parsed._replace(fragment="").geturl())
    manuals = {target.rsplit("/", 1)[0] for target, _ in links
               if target.startswith("upstream/manuals/") and target.endswith("/original.pdf")}
    hits = {}
    for target, fragment in links:
        if not _MANUAL_PAGE.fullmatch(target) or target in hits:
            continue
        if target.rsplit("/", 1)[0] not in manuals:
            # Public installs can point the PDF link upstream while the indexed
            # transcriptions remain local. Match the exact manifest source URL.
            origin = con.execute("SELECT url FROM documents WHERE path=?", (target,)).fetchone() if public_pdfs else None
            if not origin or origin[0] not in public_pdfs:
                continue
        if fragment:
            match = con.execute("SELECT first_id FROM anchors WHERE doc_path=? AND fragment=?",
                                (target, fragment)).fetchone()
        else:
            match = con.execute("SELECT id FROM chunks WHERE doc_path=? ORDER BY chunk_index LIMIT 1",
                                (target,)).fetchone()
        if match:
            hits.setdefault(target, match[0])
    return list(hits.values())
