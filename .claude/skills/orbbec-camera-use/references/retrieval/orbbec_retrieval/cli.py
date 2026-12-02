"""CLI fallback: build | search | get | capabilities | status. JSON on stdout.

``search`` prepares a missing/stale index once by default (``--no-auto-index`` opts out) and
pages ranked matches via ``--offset`` / ``--result-set-id``.

Without ``--index`` the index lives in the current user's cache, isolated by a hash of the
resolved documentation root (see :mod:`orbbec_retrieval.datacache`), so a read-only installed
Skill never needs a writable location inside itself. An explicit ``--index`` is used verbatim
(relative paths keep their meaning) and is never redirected to the cache.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import core, catalogue, manuals, tasks, properties, datacache, resources


def _error_json(exc: core.RetrievalError, index: str, index_source: str) -> dict:
    """Preserve core errors and add the chosen index location to build/lock failures.

    A build can also fail while reading a source, so only lock errors identify
    an unavailable cache; the original message retains the underlying cause.
    """
    out = {"error": exc.code, "message": exc.message}
    if isinstance(exc, manuals.ManualEvidenceError):
        out.update(exc.details)
    if exc.code.startswith("index_lock_") or exc.code == "index_build_failed":
        category = "index_build_failure" if exc.code == "index_build_failed" else "cache_unavailable"
        out["diagnostic"] = {"index_error": exc.code, "category": category,
                             "cache_location": {"index": index, "source": index_source}}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="orbbec-retrieval", description="Offline lexical Orbbec docs retrieval")
    ap.add_argument("--root", required=True, help="documentation root or installed Skill directory")
    ap.add_argument("--index", default=None,
                    help="index directory (default: per-user cache, isolated by the resolved --root)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="rebuild index from knowledge/*.md and manifest-listed local docs")
    sub.add_parser("status", help="index diagnostics; not a prerequisite for search")
    s = sub.add_parser("search", help="locate unknown references by task keywords",
                      description="Locate reference excerpts with task keywords and applicable filters. "
                      "For a workflow or multi-part question, pass the full request to research. "
                      "Prepares/reuses the index automatically; no status/build preflight is needed. "
                      "Expand evidence with get and follow relevant document_context links. "
                      "For more matches, pass next_offset and result_set_id from the response. "
                      "An excerpt or search miss does not establish complete coverage or device support.")
    s.add_argument("query")
    s.add_argument("--repository")
    s.add_argument("--source-id")
    s.add_argument("--version")
    s.add_argument("--manual-id", default=None,
                   help="exact manual ID (manual-<16 lowercase hex>); canonical pages only, no fallback")
    s.add_argument("--limit", type=int, default=None)
    s.add_argument("--excerpt-chars", type=int, default=None)
    s.add_argument("--max-chars", type=int, default=None)
    s.add_argument("--match", choices=("any", "all"), default="any",
                   help="all requires every analyzed keyword; separate keywords with spaces")
    s.add_argument("--offset", type=int, default=0, help="skip this many ranked matches (>= 0)")
    s.add_argument("--result-set-id", default=None,
                   help="result_set_id from the previous page; rejects a changed index/query/filters/match with search_changed")
    s.add_argument("--provenance-mode", choices=("inline", "shared"), default="inline",
                   help="inline (default) repeats document provenance per result; shared moves repeated "
                        "document metadata of documents hit at least twice into top-level sources, "
                        "each such result keeps chunk provenance plus provenance_ref")
    s.add_argument("--no-auto-index", dest="auto_index", action="store_false", default=True,
                   help="do not prepare a missing/stale index automatically; report the strict error")
    r = sub.add_parser("research", help="read cited passages for a workflow or multi-part request")
    r.add_argument("query", help="full camera question, including applicable project and platform context")
    r.add_argument("--evidence-query", action="append",
                   help="look up one independently scoped question; repeat for each required fact")
    r.add_argument("--provenance-mode", choices=("inline", "shared"), default="inline",
                   help="share identical source metadata across passages in this response")
    r.add_argument("--max-reads", type=int, default=core.DEFAULT_RESEARCH_READS)
    r.add_argument("--max-chars", type=int, default=core.DEFAULT_RESEARCH_CHARS)
    r.add_argument("--no-auto-index", dest="auto_index", action="store_false", default=True)
    g = sub.add_parser("get", help="read a known indexed document or chunk without another search",
                      description="Expand a known indexed path or chunk ID; follow context_navigation "
                      "to relevant sections and next_offset for continuation. Requires a current index "
                      "and does not build it. If missing/stale, use task-relevant search for discovery, "
                      "or directly read a known file for a focused need. Refresh stale IDs by searching "
                      "again; do not bypass source-integrity errors. Unindexed files remain available "
                      "through their API/manual entry or direct file reading.")
    g.add_argument("chunk_id", nargs="?", help="chunk ID returned by search/get; alternative to --document-path")
    g.add_argument("--document-path", help="exact indexed path, relative to the reference root; read its first chunk")
    g.add_argument("--scope", choices=("chunk", "section", "document"), default="chunk",
                   help="chunk starts at the selected ID's lines; section starts at its heading or file beginning; "
                        "document reads the full source")
    g.add_argument("--max-chars", type=int, default=None, help="characters per response; follow next_offset if needed")
    g.add_argument("--offset", type=int, default=None,
                   help="returned next_offset within the selected scope")
    c = sub.add_parser("capabilities")
    c.add_argument("--category", default=None)
    c.add_argument("--offset", type=int, default=0)
    c.add_argument("--limit", type=int, default=50)
    a = sub.add_parser("lookup-api", help="exact public declaration lookup with source-backed candidates on misses")
    a.add_argument("--name", action="append", help="exact name, alias, Class::member (C++) or Class.member (Python); repeat for several symbols")
    for key in ("group", "repository", "commit"):
        a.add_argument("--" + key, help="valid group values are listed in the response's catalogue_groups "
                                        "(declared catalogue categories such as cpp_member, not device support)"
                       if key == "group" else None)
    a.add_argument("--parent", help="exact declared class parent (case sensitive)")
    a.add_argument("--offset", type=int, default=0)
    a.add_argument("--limit", type=int, default=20)
    a = sub.add_parser("properties", help="property names, aliases and wrapper names")
    a.add_argument("--query"); a.add_argument("--kind"); a.add_argument("--commit")
    a.add_argument("--offset", type=int, default=0); a.add_argument("--limit", type=int, default=20)
    a = sub.add_parser("property", help="one property plus model-scoped documentary permissions")
    a.add_argument("name_or_id"); a.add_argument("--model"); a.add_argument("--commit")
    a = sub.add_parser("api-entry")
    a.add_argument("entry_id")
    a.add_argument("--reference-limit", type=int, default=16, help="maximum linked native types to return")
    a.add_argument("--offset", type=int, default=0)
    a.add_argument("--max-chars", type=int, default=4000)
    a = sub.add_parser("resources", help="find recorded official resource links by model and type")
    a.add_argument("--model"); a.add_argument("--type", dest="resource_type")
    a.add_argument("--offset", type=int, default=0); a.add_argument("--limit", type=int, default=20)
    a = sub.add_parser("manuals")
    a.add_argument("--model")
    a.add_argument("--language", help="zh/中文, en/英文, bilingual/中英双语, or unknown/未知")
    a.add_argument("--kind", help="exact document kind, e.g. datasheet")
    a.add_argument("--offset", type=int, default=0)
    a.add_argument("--limit", type=int, default=20)
    a = sub.add_parser("manual-page", help="read text from a known physical PDF page",
                      description="Read a physical PDF page's text without a full-text index. "
                      "Use a known manual ID or obtain it with manuals. Follow next_offset for "
                      "remaining text, and check adjacent pages for continued tables. Preserve "
                      "review status and source identity; use render-page when diagrams or "
                      "uncertain text require the original layout.")
    a.add_argument("manual_id")
    a.add_argument("page", type=int)
    a.add_argument("--offset", type=int, default=0)
    a.add_argument("--max-chars", type=int, default=4000)
    a = sub.add_parser("asset", help="resolve an exact reference-relative PDF or image and write a copy")
    a.add_argument("path")
    a.add_argument("--output", type=Path, required=True)
    a = sub.add_parser("render-page", description="Default zoom=1; omit --region for the whole page. "
                       "Choose the region and zoom appropriate to the task; no preliminary render is required.")
    a.add_argument("manual_id")
    a.add_argument("page", type=int)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--pdf", type=Path, help="matching local original for source trees and earlier packages")
    a.add_argument("--region", type=float, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"),
                   help="normalized region on the displayed full page; origin at top left")
    a.add_argument("--figure", help="use the registered figure filename from manual-page, with its original crop and scale")
    a.add_argument("--full-figure", action="store_true",
                   help="write one complete --figure PNG for local reading, without transport tiling")
    a.add_argument("--zoom", type=int, default=1,
                   help="integer 1..4 (default: 1); render from original PDF at full-page long edge 2000*zoom")
    a.add_argument("--tile-offset", type=int, default=0, help="continue unread image tiles with unchanged view parameters")
    a.add_argument("--tile-limit", type=int, default=4, help="positive number of original-scale detail tiles per page (default: 4)")
    a = sub.add_parser("tasks")
    a.add_argument("--capability-id")
    a.add_argument("--offset", type=int, default=0)
    a.add_argument("--limit", type=int, default=20)
    a = sub.add_parser("task")
    a.add_argument("task_id")
    a.add_argument("--offset", type=int, default=0)
    a.add_argument("--max-chars", type=int, default=4000)
    args = ap.parse_args(argv)
    root = str(datacache.documentation_root(args.root))
    # An explicit --index is used verbatim (relative to the caller's cwd). The default is
    # computed only; directories are created by build/search under the existing index lock.
    idx = args.index if args.index is not None else str(datacache.default_index_dir(root))
    index_source = "explicit" if args.index is not None else "default_user_cache"
    try:
        if args.cmd == "build":
            out = core.build_index(root, idx)
        elif args.cmd == "status":
            out = core.status(root, idx)
        elif args.cmd == "search":
            out = core.search_with_auto_index(root, idx, args.query, auto_index=args.auto_index,
                                              repository=args.repository, source_id=args.source_id,
                                              version=args.version, limit=args.limit, excerpt_chars=args.excerpt_chars,
                                              max_chars=args.max_chars, match=args.match,
                                              offset=args.offset, result_set_id=args.result_set_id,
                                              manual_id=args.manual_id,
                                              provenance_mode=args.provenance_mode)
        elif args.cmd == "research":
            from .research import research
            out = core.read_with_auto_index(research, root, idx, args.query, max_reads=args.max_reads,
                                            max_chars=args.max_chars, auto_index=args.auto_index,
                                            provenance_mode=args.provenance_mode,
                                            evidence_queries=args.evidence_query)
        elif args.cmd == "get":
            out = core.get_chunk(root, idx, args.chunk_id, max_chars=args.max_chars, offset=args.offset,
                                 document_path=args.document_path, scope=args.scope)
        elif args.cmd == "lookup-api":
            names = args.name or []
            out = catalogue.lookup(root, names[0] if len(names) == 1 else None, args.group, args.repository,
                                   args.commit, args.offset, args.limit, parent=args.parent,
                                   names=names if len(names) > 1 else None)
        elif args.cmd == "properties":
            out = properties.list_properties(root, args.query, args.kind, args.commit, args.offset, args.limit)
        elif args.cmd == "property":
            out = properties.get_property(root, args.name_or_id, args.model, args.commit)
        elif args.cmd == "tasks":
            out = tasks.list_tasks(root, args.capability_id, args.offset, args.limit)
        elif args.cmd == "task":
            out = tasks.get_task(root, args.task_id, args.offset, args.max_chars)
        elif args.cmd == "api-entry":
            out = catalogue.get_entry(root, args.entry_id, args.offset, args.max_chars, args.reference_limit)
        elif args.cmd == "resources":
            out = resources.lookup(root, args.model, args.resource_type, args.offset, args.limit)
        elif args.cmd == "manuals":
            out = manuals.list_manuals(root, args.model, args.offset, args.limit, args.language, args.kind)
        elif args.cmd == "manual-page":
            out = manuals.get_page(root, args.manual_id, args.page, args.offset, args.max_chars)
        elif args.cmd == "asset":
            from . import packaged_assets
            out = packaged_assets.copy_asset(root, args.path, args.output)
        elif args.cmd == "render-page":
            pdf_option = {} if args.pdf is None else {'pdf_path': args.pdf}
            images, metadata, overview = manuals.render_evidence_view(
                root, args.manual_id, args.page, args.region, args.zoom, args.tile_offset, args.tile_limit,
                args.figure, args.full_figure, **pdf_option)
            outputs = []
            overview_output = None
            write_path = args.output.parent
            try:
                write_path.mkdir(parents=True, exist_ok=True)
                for i, (content, tile) in enumerate(zip(images, metadata['tiles'])):
                    write_path = args.output if i == 0 else args.output.with_name(
                        f"{args.output.stem}-tile{tile['index']:04d}{args.output.suffix or '.png'}")
                    write_path.write_bytes(content)
                    outputs.append({'index': tile['index'], 'output': str(write_path)})
                if overview is not None:
                    write_path = args.output.with_name(f"{args.output.stem}-overview{args.output.suffix or '.png'}")
                    write_path.write_bytes(overview)
                    overview_output = str(write_path)
            except OSError as exc:
                raise core.RetrievalError('output_write_failed',
                    f"Cannot write rendered image output at {write_path}: {exc}. "
                    f"{len(outputs)} earlier tile(s) written; partial output files may remain. "
                    "Choose a writable output path and retry.") from exc
            out = {"output": str(args.output), "outputs": outputs,
                   "overview_output": overview_output, **metadata}
        else:
            out = core.list_capabilities(root, idx, category=args.category, offset=args.offset, limit=args.limit)
        code = 0
    except core.RetrievalError as exc:
        out = _error_json(exc, idx, index_source)
        code = 2
    # stdout carries this CLI's UTF-8 JSON; non-UTF-8 consoles (Windows cp1252, POSIX C locale)
    # must not make ensure_ascii=False output raise UnicodeEncodeError. StringIO lacks reconfigure.
    if callable(getattr(sys.stdout, "reconfigure", None)):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
