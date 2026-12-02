"""Retrieve nearby public declarations without relaxing exact lookup."""
from collections import Counter
from difflib import SequenceMatcher
import hashlib
from pathlib import Path
import re

from . import core, reference_view
from .camera_terms import concept_keys
from .catalogue import (_blank_non_code, _declaration_hint, _github_citation_url,
                        _qualified_request, _same_declared_owner)
from .guide_ranking import interface_hints, ros_source_routes

_WORDS = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[^A-Za-z]|$)|[A-Z]?[a-z]+|[0-9]+")
_QUALIFIER = re.compile(r"::|\.")
_OPERATIONS = frozenset("get set read write list create enable disable query".split())
_STOP_WORDS = frozenset("return returns new current const the of for by to how do i".split())


def _terms(text):
    return tuple(word.casefold() for word in _WORDS.findall(text))


def _normalized(text):
    # C++ destructors and ordinary class names have different roles.
    return ("~" if text.startswith("~") else "") + "".join(_terms(text))


def _meaningful(tokens):
    if tokens and tokens[0] in _OPERATIONS:
        tokens = tokens[1:]
    return tuple(token for token in tokens if token not in _STOP_WORDS)


def _subject(tokens):
    by = tokens.index("by") if "by" in tokens else len(tokens)
    return _meaningful(tokens[:by])


def _argument_terms(signature):
    return set(_terms(signature.partition("(")[2].rsplit(")", 1)[0]))


def _one_edit(left, right):
    """One insertion, deletion, substitution, or adjacent transposition."""
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) > len(right):
        left, right = right, left
    for i, (a, b) in enumerate(zip(left, right)):
        if a == b:
            continue
        if len(left) < len(right):
            return left[i:] == right[i + 1:]
        return left[i + 1:] == right[i + 1:] or (
            left[i:i + 2] == right[i:i + 2][::-1] and left[i + 2:] == right[i + 2:])
    return len(left) + 1 == len(right)


class _Sources:
    def __init__(self, root):
        self.root = (Path(root).resolve() / "upstream")
        self.files = {}

    def lines(self, entry):
        local_path = entry.get("local_path")
        if not isinstance(local_path, str):
            return ()
        path = (self.root.parent / local_path).resolve()
        if not path.is_relative_to(self.root):
            return ()
        if path not in self.files:
            try:
                raw = path.read_bytes()
                self.files[path] = (hashlib.sha256(raw).hexdigest(), raw.decode("utf-8").splitlines())
            except (OSError, UnicodeError):
                self.files[path] = None
        source = self.files[path]
        return source[1] if source and source[0] == entry.get("source_sha256") else ()

    def contract(self, entry):
        lines = self.lines(entry)
        start = entry.get("line_start")
        if type(start) is not int or not 1 < start <= len(lines):
            return ""
        before = start - 2
        if not lines[before].rstrip().endswith("*/"):
            return ""
        for pos in range(before, -1, -1):
            if "/**" in lines[pos] or "/*!" in lines[pos]:
                return " ".join(lines[pos:before + 1])
            if pos < before and "*/" in lines[pos]:
                break
        return ""


def _enum_mentions(value, entries, sources):
    if not value.isidentifier() or not value.isupper():
        return []
    member = re.compile(r"^\s*" + re.escape(value) + r"\s*(?:[=,]|$)")
    matches = []
    for entry in entries:
        if entry.get("group") != "c_type" or entry.get("declared_kind") != "enum":
            continue
        lines = sources.lines(entry)
        first, last = entry.get("line_start"), entry.get("line_end")
        if type(first) is not int or type(last) is not int or not 1 <= first <= last <= len(lines):
            continue
        sanitized = _blank_non_code("\n".join(lines[first - 1:last]))
        for line_no, line in enumerate(sanitized.splitlines(), first):
            if member.match(line):
                matches.append((entry, line_no))
    return matches


def _profile(entry):
    names = [entry["name"], *(entry.get("lookup_aliases") or ())]
    spellings = {_normalized(name) for name in names}
    token_sequences = [_terms(name) for name in names]
    sequences = [_meaningful(tokens) for tokens in token_sequences]
    subjects = [_subject(tokens) for tokens in token_sequences]
    words = set().union(*map(set, sequences))
    signature = str(entry.get("signature") or "")
    tokens = token_sequences[0]
    return (entry, spellings, words, set(_terms(signature)), tokens[0] if tokens else "", sequences,
            subjects, _argument_terms(signature))


def _named_match(query, owner, entry, spellings):
    same_owner = not owner or _normalized(entry.get("parent") or "") == owner
    if same_owner and (query in spellings
                       or (owner == query and entry.get("name") == "__init__")):
        return True
    return False


def _rank(query, owner, ordered_words, subject, operation, concepts, profile, frequency, sources):
    entry, spellings, name_words, signature, candidate_op, sequences, subjects, _ = profile
    if entry["name"].startswith("~") != query.startswith("~"):
        return None
    declared_owner = _normalized(entry.get("parent") or "")
    same_owner = bool(owner and declared_owner == owner)
    words = set(ordered_words)
    operation_match = int(bool(operation and operation == candidate_op))
    if _named_match(query, owner, entry, spellings):
        return (5, same_owner), "normalized_name"
    if query in spellings:
        return (4, same_owner), "same_member"
    compatible_operation = candidate_op not in _OPERATIONS or not operation or operation_match
    if compatible_operation and len(query) >= 4:
        if any(_one_edit(query, name) for name in spellings if len(name) >= 4):
            return (3, same_owner, operation_match, 1), "spelling"
        if operation_match and any(name.startswith(query) for name in spellings):
            return (3, same_owner, operation_match, 0), "related_declaration"
    if operation == "create" and words == {declared_owner} and (
            declared_owner in spellings or entry["name"] == "__init__"):
        return (3, same_owner, 0, 0), "constructor_candidate"
    if not words:
        return None
    if concepts and compatible_operation:
        owner_terms = _terms(entry.get("parent") or "")
        if any(concepts & concept_keys(" ".join((*owner_terms, *subject_words)))
               for subject_words in subjects):
            return (3, same_owner, operation_match, -1), "related_concept"
    overlap = words & name_words
    documented = words & signature
    if same_owner and words - overlap - documented:
        documented |= words & set(_terms(sources.contract(entry)))
    if not (overlap or documented):
        return None
    if not same_owner and (len(overlap | documented) < 2 or not overlap):
        return None
    adjacent = max(SequenceMatcher(None, ordered_words, sequence, autojunk=False)
                   .find_longest_match().size for sequence in sequences)
    rank = (2, operation_match, len(subject & name_words), adjacent, same_owner,
            len(overlap | documented), sum(1 / frequency[word] for word in overlap))
    return rank, "related_declaration" if compatible_operation else "different_operation"


def discover(root, missing, entries, filters, limit):
    """Find source-backed candidates and preserve explicit API selection scope."""
    sources = _Sources(root)
    profiles = [_profile(entry) for entry in entries]
    frequency = Counter(word for profile in profiles for word in profile[2])
    matches = {}
    unresolved = []
    for value in missing:
        clean = value.strip().partition("(")[0].strip()
        parts = _QUALIFIER.split(clean)
        leaf = parts[-1]
        query = _normalized(leaf)
        owner = _normalized(parts[-2]) if len(parts) > 1 else ""
        language = "cpp_" if "::" in clean else "python_" if "." in clean else ""
        tokens = _terms(leaf)
        operation = tokens[0] if tokens and tokens[0] in _OPERATIONS else ""
        ordered_words = _meaningful(tokens)
        subject_words = _subject(tokens)
        subject = set(subject_words)
        owner_terms = _terms(parts[-2]) if owner else ()
        concepts = concept_keys(" ".join((*owner_terms, *subject_words)))
        arguments = _argument_terms(value)
        ranked = []
        for profile in profiles:
            entry = profile[0]
            group = entry.get("group") or ""
            if language and not group.startswith(language):
                continue
            violations = {key: entry.get(key) for key in ("group", "parent")
                          if filters.get(key) is not None and entry.get(key) != filters[key]}
            if violations and not _named_match(query, owner, entry, profile[1]):
                continue
            result = _rank(query, owner, ordered_words, subject, operation, concepts, profile, frequency, sources)
            if result:
                score, reason = result
                argument_overlap = len(arguments & profile[-1])
                if reason == "normalized_name" and argument_overlap:
                    reason = "signature_candidate"
                ranked.append(((*score, argument_overlap), entry,
                               "filter_conflict" if violations else reason, violations))
        verified = []
        for entry, line_no in _enum_mentions(leaf, entries, sources):
            if (filters.get("group") not in (None, "c_type") or filters.get("parent") is not None):
                continue
            line_entry = {**entry, "line_start": line_no, "line_end": line_no}
            verified.append({**_declaration_hint(line_entry, entry["name"]),
                             "reason": "enum_member", "declared_identifier": leaf})
        if not verified:
            ranked.sort(key=lambda item: item[0], reverse=True)
            identities = set()
            best_score = None
            for score, entry, reason, violations in ranked:
                if best_score is not None and score != best_score:
                    break
                identity = tuple(entry.get(key) for key in
                                 ("repository", "commit", "parent", "name", "group", "signature"))
                if identity in identities or not sources.lines(entry):
                    continue
                identities.add(identity)
                best_score = score
                row = {**_declaration_hint(entry, entry["name"]), "reason": reason}
                if violations:
                    row["candidate_scope"] = violations
                if entry.get("signature"):
                    row["signature"] = entry["signature"]
                verified.append(row)
        if verified:
            matches[value] = verified
        else:
            unresolved.append(value)
    # Give each requested miss a result before using capacity for more alternatives.
    ordered = []
    for depth in range(max(map(len, matches.values()), default=0)):
        for requested, values in matches.items():
            if depth < len(values):
                ordered.append({"requested_name": requested, **values[depth]})
                if len(ordered) == limit:
                    return ordered, unresolved
    return ordered, unresolved


def unresolved_context(root, names, entries, filters, limit):
    """Give a scope and a next read while leaving the exact miss intact."""
    sources = _Sources(root)
    rows = []
    used = 0
    for value in names:
        name = value.partition("(")[0].strip()
        scope = _qualified_request(name)
        leaf = _QUALIFIER.split(name)[-1]
        subject = " ".join(_subject(_terms(leaf)))
        item = {"requested_name": value, "status": "unresolved_in_pinned_catalogue"}
        if subject:
            item["topic_query"] = " ".join(part for part in (
                filters.get("repository"), scope[2] if scope else filters.get("parent"),
                leaf if leaf.isidentifier() and leaf != subject else None, subject) if part)
        if scope and used < limit:
            prefix, separator, owner, _ = scope
            owners = [entry for entry in entries
                      if (entry.get("group") == prefix + "class" or entry.get("declared_kind") == "class")
                      and (entry.get("group") or "").startswith(prefix)
                      and _same_declared_owner(owner, entry["name"], separator)]
            evidence = [_declaration_hint(entry, entry["name"]) for entry in owners[:limit - used]
                        if sources.lines(entry)]
            if evidence:
                item["owner_declarations"] = evidence
                used += len(evidence)
        rows.append(item)
    return {"scope": {key: value for key, value in filters.items() if value is not None},
            "note": "A miss is limited to the searched catalogue and filters. Use the binding or header and "
                    "operation documentation for the selected version before using the name.",
            "items": rows}


def source_mentions(root, missing, repository, commit, limit):
    """Find exact callable mentions in pinned source files, even before indexing."""
    if not missing or not repository or limit <= 0:
        return []
    queries = {}
    for value in missing:
        clean = value.strip().partition("(")[0].strip()
        split = _QUALIFIER.split(clean)
        member = split[-1]
        if not member.isidentifier():
            continue
        patterns = []
        language = {"c", "cpp", "python"}
        if member[0].isupper() and not member.isupper():
            patterns.append(r"\b(?:class|struct)\s+(?:[A-Z_]+\s+)*" + re.escape(member) + r"\b")
        if len(split) > 1:
            patterns.append(r"\b" + re.escape(member) + r"(?=\s*\()")
            language = {"c", "cpp"} if "::" in clean else {"python"}
        if patterns:
            queries[value] = (member, language, re.compile("|".join(patterns)))
    if not queries:
        return []
    root = Path(root).resolve()
    view = reference_view.for_root(root)
    routes = interface_hints(repository) & {"ros1", "ros2"}
    all_sources = core.load_manifest(root)["sources"]
    scoped = sorted(all_sources, key=lambda r: (r["repository"] != repository, r["path"] or ""))
    found = []
    for record in scoped:
        path, repo = record["path"], record["repository"]
        url = view.urls.get(path, "") if view else record["url"]
        if not path or not path.startswith("upstream/") or not url.startswith("https://"):
            continue
        if commit and (commit != record["commit"] or repo != repository):
            continue
        if repo != repository and not routes.intersection(ros_source_routes(path)):
            continue
        if view and path not in view.selected:
            continue
        language = core._code_language(path)
        work = [(value, member, pattern) for value, (member, languages, pattern) in queries.items()
                if language in languages]
        if not work:
            continue
        local = core._safe_resolve(root, path)
        if local is None or not local.is_relative_to(root / "upstream"):
            continue
        try:
            raw = local.read_bytes()
        except OSError:
            continue
        work = [(value, member, pattern) for value, member, pattern in work if member.encode() in raw]
        if not work or hashlib.sha256(raw).hexdigest() != record["sha256"]:
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeError:
            continue
        code = _blank_non_code(text)
        for value, member, pattern in work:
            hit = pattern.search(code)
            if not hit:
                continue
            line = code.count("\n", 0, hit.start()) + 1
            source = {"source_url": url, "commit": record["commit"],
                      "line_start": line, "line_end": line}
            found.append({
                "requested_name": value, "reason": "source_occurrence", "matched_member": member,
                "path": path, "repository": repo, "excerpt": text.split("\n")[line - 1].strip(), **source,
                **({"citation_url": citation} if (citation := _github_citation_url(source)) else {}),
                **({"requested_repository": repository} if repo != repository else {}),
            })
            del queries[value]
            if len(found) == limit or not queries:
                return found
    return found
