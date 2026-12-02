"""Rank original source sections alongside documented field experience."""

import re

from .core import DEFAULT_LIMIT

_CASE_REQUEST = re.compile(r"\b(?:github (?:issues?|pull requests?)|field reports?|known (?:bugs?|issues?))\b"
                           r"|工单|合并请求|已知(?:问题|故障)|现场案例|历史案例", re.I)


def is_open_question(query):
    """Recognize natural descriptions and requests, including standalone Chinese prose."""
    return not _CASE_REQUEST.search(query) and bool(re.search(r"[?？]|[\u3400-\u9fff]|[^\W_]+\s+[^\W_]+", query))


def _section_key(row):
    path = row["doc_path"]
    if row["content_kind"] == "code" and not path.lower().endswith((".md", ".markdown", ".mdx")):
        return path, row["chunk_index"]
    return path, row["chunk_index"] - row["part_index"]


def rank_open_question(con, root, meta, query, scored, rows, field_rows, case_evidence, model_weights):
    """Choose original source ranges and case passages on a shared relevance scale."""
    from .field_ranking import FieldCase, compare_primary_passages, rank_field_cases
    from .guide_ranking import interface_hints
    from .procedure_relevance import rank_procedure_sections
    from .research import _discover
    from .source_authority import rank_source_authority

    page = scored[:DEFAULT_LIMIT]
    if len(page) < DEFAULT_LIMIT:
        return scored
    available = {row["id"]: row for row in rows}
    related = _discover(con, root, query, meta)["sections"]
    authority_hits = rank_source_authority(con, query, (entry[3] for entry in page), related,
                                          model_weights=model_weights, allowed_ids=available.keys())
    authorities = [hit.chunk_id for hit in authority_hits]
    format_source = next((hit.chunk_id for hit in authority_hits
                          if hit.primary_format_match and hit.path.startswith("upstream/")), None)
    matches = rank_procedure_sections(query, rows)
    procedures = [item.chunk_id for item in sorted(matches.values(), key=lambda item: (-item.score, item.chunk_id))[:DEFAULT_LIMIT]]
    if not authorities:
        return scored

    original = {entry[3]: entry for entry in scored}
    def entry(chunk_id):
        if chunk_id in original:
            return original[chunk_id]
        # A translated link label or a table footnote can identify a range
        # with no literal query words. Keep its actual indexed provenance.
        return (0, 0.0, 0, chunk_id, available[chunk_id])

    version_lookup = re.search(r"firmware|固件|推荐|recommended|datasheet|规格书", query, re.I)
    if procedures and interface_hints(query) and not version_lookup:
        candidates = procedures[:1] + authorities[:2] + procedures[1:3] + authorities[2:] + procedures[3:]
    else:
        candidates = authorities
    if format_source:
        candidates = [format_source, *candidates]
    sources = {}
    for chunk_id in candidates:
        item = entry(chunk_id)
        sources.setdefault(_section_key(item[-1]), item)

    reports = [item for item in page if item[3] in case_evidence or item[-1]["kind"] == "field-review"]
    leading_sources = list(sources.values())
    if reports:
        records = tuple(FieldCase.from_chunk(row["id"], row["header"], row["text"]) for row in field_rows)
        report_matches = rank_field_cases(query, records)
        if not report_matches:
            return ([entry(format_source)] + [item for item in scored if item[3] != format_source]
                    if format_source else scored)
        strongest = report_matches[0]
        competing = list(dict.fromkeys(authorities + procedures[:2]))
        passages = [FieldCase(key, available[key]["header"].rsplit(" > ", 1)[-1], available[key]["text"])
                    for key in competing]
        strengths = compare_primary_passages(query, records, passages)
        ratio = max(strengths, default=0) / strongest.score
        # At parity, retain the current balance. As source evidence doubles,
        # progressively give it the spare slots while retaining a case.
        slots = sum(ratio > 2 ** (step / (DEFAULT_LIMIT - 2)) for step in range(DEFAULT_LIMIT - 1))
        slots = max(len(page) - len(reports), slots)
        if format_source:
            # Keep the direct compatibility evidence alongside incident reports.
            slots = max(slots, 1)
        if (re.search(r"\bbefore\b|prerequisites?|preconditions?|之前|前提|升级前", query, re.I)
                and re.search(r"recover|rollback|恢复|回退", query, re.I)):
            # Requests covering prerequisites, execution and recovery need
            # room for the documented stages even when incidents also match.
            slots = max(slots, 3)
        if not slots:
            return scored
        leading_sources = leading_sources[:slots]
        # Reuse a citing chunk when it opens the very same source section.
        citing = {}
        for item in reports:
            citing.setdefault(_section_key(item[-1]), item)
        leading_sources = [citing.get(_section_key(item[-1]), item) for item in leading_sources]
        selected_ids = {item[3] for item in leading_sources}
        remaining = [item for item in reports if item[3] not in selected_ids]
        keep = remaining[:DEFAULT_LIMIT - len(leading_sources)]
        best = available[strongest.chunk_id]
        citation = best["text"].rsplit("\n", 1)[-1] + ")"
        representatives = [item for item in remaining if item[3] == strongest.chunk_id or citation in item[-1]["text"]]
        representative = next(iter(representatives), None)
        if len(representatives) > 1:
            from .case_passages import score_case_passages
            ref = best["header"].split(" ", 1)[0]
            passages = score_case_passages(query, [item[-1] for item in representatives], [ref])
            if passages:
                representative = original[passages[0].chunk_id]
        if representative and keep and representative not in keep:
            keep[-1] = representative
        leading_sources.extend(keep)

    from .core import _manual_model_scope
    from .reference_intent import explicit_reference, has_resource_reference_intent, linked_pdf_pages

    models = _manual_model_scope(con, query)[0] if has_resource_reference_intent(query) else ()
    reference = explicit_reference(query, (item[-1] for item in scored), models=models)
    if reference:
        citations = [cid for cid in linked_pdf_pages(con, available[reference]) if cid in available] if models else []
        leading_sources = [entry(reference), *(entry(cid) for cid in citations[:DEFAULT_LIMIT - 1]), *leading_sources]
    front = {item[3]: item for item in (leading_sources + page)}
    return list(front.values()) + [item for item in scored if item[3] not in front]
