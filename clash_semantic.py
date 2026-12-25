"""Optional local passage retrieval and bidirectional contradiction scoring.

Models and optional imports are loaded only when the caller opts in. Text stays in
memory. A semantic suggestion is a question for the reader to resolve.
"""

import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from heapq import nlargest
from itertools import chain, islice

from clash_contrast import ASSERT, NEGATIVE, STOP
from clash_facts import scope_of
from clash_markdown import (
    Passage,
    front_matter,
    passages,
    related_directories,
    scopes_overlap,
)
from clash_models import verify_models

MAX_PASSAGES = 512
SHORTLIST = 6
ANCHORED_LIMIT = 6
MAX_SUGGESTIONS = 2
LOOKUP_LINE_LIMIT = 16_384
DIRECTIVE = re.compile(
    r"\b(?:only|each|every|mandatory|required|omit|exclude|prefer|deploy|build|enforce|"
    r"limit|pin|provide|save|return|ship|raise|place|store|keep|never|forbid|no|"
    r"delete|erase|rename|strip|call|allow|execute|force|need|before|after|preserve|"
    r"avoid|install|test|do not|do[n’']+t|publish|prevent|maintain|block|"
    r"follow|validate|retain|submit|restrict|pin|reject|include|document)\b", re.IGNORECASE)
CAVEAT = re.compile(
    r"\b(?:unless|optional|may also|if requested|previously|historically|obsolete|"
    r"example only|with permission|with approval|if approved|dry-run|for example|"
    r"by running|via codegen|automatically generated)\b|^if\b.{1,100}\bonly\b", re.IGNORECASE)
SKIP = re.compile(r"^\s*(?:https?://|[|#>]|@[\w./-]+\.md\b|[-_: ]+$)", re.IGNORECASE)
TRIVIAL = {"into", "when", "from", "then", "check", "new", "and", "all", "test", "main",
           "build", "code", "before", "after", "any", "only", "first", "not", "every", "must"}
GENERIC = TRIVIAL | {"version", "release", "package", "script", "should", "install", "support",
                     "name", "default", "module", "option", "configuration", "command", "directory",
                     "team", "client", "server", "path", "page", "step", "application", "setup"}
_CONDITIONS = (
    (r"\b(?:after|on|from|following) (?:a |the )?(?:successful|success|passing)\b|\b(?:succeeds|passes)\b",
     r"\b(?:after|on|from|following) (?:a |the )?(?:failed|failure|failing)\b|\bfails\b"),
    (r"\b(?:if|when) (?:it|[\w.-]+) is (?:already )?(?:set|defined|present)\b",
     r"\b(?:if|when) (?:it|[\w.-]+) is (?:unset|undefined|missing|absent|not set)\b"),
)
_CONDITION_PATTERNS = tuple((re.compile(x, re.IGNORECASE), re.compile(y, re.IGNORECASE)) for x, y in _CONDITIONS)
_ACTION = re.compile(
    r"(?:^|[.:;,]\s+|\b(?:must|shall|should|must not|always|never|do not|don't|required to)\s+)"
    r"(install|add|build|run|execute|invoke|use|choose|call|start|require|pin|import|export|"
    r"create|write|save|commit|track|push|publish|send|upload|store|retain|keep|preserve|"
    r"edit|modify|update|regenerate|change|allow|enable|disable|deny|forbid|block|"
    r"remove|delete|omit|erase|reject|accept|strip|include|exclude|return|raise|set|format|"
    r"place|provide|validate|verify|check|deploy|log|record|retry|skip|avoid)\b", re.IGNORECASE)
_ACTION_GROUPS = {word: group[0] for group in (
    ("run", "execute", "invoke"), ("use", "choose"), ("save", "write", "store"),
    ("commit", "track"), ("edit", "modify", "change", "update", "regenerate"),
    ("keep", "retain", "preserve", "remove", "erase", "delete", "strip"),
    ("allow", "deny", "forbid", "block"), ("include", "exclude", "omit"),
    ("enable", "disable"), ("accept", "reject"), ("return", "raise"), ("log", "record"),
) for word in group}


def _actions(text):
    return frozenset(_ACTION_GROUPS.get(verb, verb) for verb in _ACTION.findall(text.lower()))


@dataclass(frozen=True)
class Statement:
    passage: Passage
    text: str
    scope: tuple
    subjects: frozenset
    negative: bool
    directive: bool
    actions: frozenset = frozenset()


def _segments(body):
    """Split long paragraphs at sentence edges while preserving the original line."""
    if len(body) <= 360:
        yield body
    else:
        yield from re.split(r"(?<=[.?!])\s+(?=[A-Z])", body)


def statements(document, *, only=None):
    lines = document.splitlines()
    start, _ = front_matter(lines)
    seen = set()
    for p in passages(lines, start):
        if only is not None and p.number not in only:
            continue
        if p.shell or SKIP.match(p.body):
            continue
        for body in _segments(p.body):
            text = " ".join(body.replace("`", "").replace("**", "").split())
            if not 10 <= len(text) <= 512 or CAVEAT.search(text) or text.endswith(":"):
                continue
            negative = bool(NEGATIVE.search(text))
            directive = bool(negative or ASSERT.search(text) or DIRECTIVE.search(text))
            words = re.findall(r"[a-zA-Z][a-zA-Z_0-9]+", text.casefold())
            if len(words) < 3:
                continue
            subjects = frozenset(w.rstrip("s") for w in words if w not in STOP and len(w) >= 3) - TRIVIAL
            if not subjects:
                continue
            scope = scope_of(p)
            if (text, scope) not in seen:
                item = Statement(p, text, scope, subjects, negative, directive, _actions(text))
                if _wrapped_fragment(lines, item):
                    continue
                seen.add((text, scope))
                yield item


class LocalModels:
    def __init__(self, directory):
        verify_models(directory)
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except (ImportError, OSError):
            raise ValueError("Install the optional semantic requirements in the Python environment running the checker.") from None
        self.np = np
        try:
            ort.disable_telemetry_events()
            options = ort.SessionOptions()
            options.intra_op_num_threads = 3
            options.inter_op_num_threads = 1
            options.log_severity_level = 3
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")

            def network(name):
                return ort.InferenceSession(str(directory / name), options, providers=["CPUExecutionProvider"])

            self.encoder = network("encoder.onnx")
            self.nli = network("model.onnx")
            self.tokens = Tokenizer.from_file(str(directory / "encoder.json"))
            self.pairs = Tokenizer.from_file(str(directory / "tokenizer.json"))
            for tok in (self.tokens, self.pairs):
                tok.no_truncation()
                tok.enable_padding(pad_id=0, pad_token="[PAD]")
        except Exception:  # noqa: BLE001 - native error types may expose local paths
            raise ValueError("Cannot load the verified local models. Check the semantic runtime versions.") from None

    def fits(self, text):
        return len(self.tokens.encode(text).ids) <= 240 and len(self.pairs.encode(text).ids) <= 240

    def _infer(self, model, tokens, texts):
        np = self.np
        encoded = tokens.encode_batch(texts)
        fields = {"input_ids": "ids", "attention_mask": "attention_mask", "token_type_ids": "type_ids"}
        inputs = {key.name: np.asarray([getattr(x, fields[key.name]) for x in encoded], dtype=np.int64)
                  for key in model.get_inputs()}
        output = model.run(None, inputs)[0]
        if not np.isfinite(output).all():
            raise ValueError("Non-finite model output")
        return output, inputs["attention_mask"]

    def vectors(self, texts):
        np = self.np
        batches = []
        for i in range(0, len(texts), 8):
            hidden, mask = self._infer(self.encoder, self.tokens, texts[i:i + 8])
            # Mask padding, mean pool and normalize before computing cosine similarity.
            vectors = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            batches.append(vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12))
        return np.concatenate(batches)

    def neighbors(self, left, right, floor):
        grid = left @ right.T
        rows, cols = self.np.nonzero(grid >= floor)
        for i, j in zip(rows, cols):
            yield int(i), int(j), float(grid[i, j])

    def contradiction(self, a, b):
        # The pinned model defines class zero as contradiction. Score each
        # direction in the same batch, independent of other documents.
        np = self.np
        logits, _ = self._infer(self.nli, self.pairs, [(a, b), (b, a)])
        exps = np.exp(logits - logits.max(axis=1, keepdims=True))
        scores = (exps / exps.sum(axis=1, keepdims=True))[:, 0]
        return float(min(scores)), float(max(scores))


def _separate_tasks(a, b):
    # Restrict exclusions to explicit circumstances. A bare reference to
    # failure or a default value is not a condition.
    for x, y in _CONDITION_PATTERNS:
        if x.search(a) and y.search(b) and not (y.search(a) or x.search(b)):
            return True
        if y.search(a) and x.search(b) and not (x.search(a) or y.search(b)):
            return True
    # Short, independent directives about different named settings can coexist.
    # Keep qualifiers, assignments, aliases and lists available for semantic review.
    if "_" in a and "_" in b:
        names = [re.fullmatch(r"(?i:(?:always|never|do not|don't|must not) set) "
                              r"([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)[.!]?", s) for s in (a, b)]
        if all(names) and names[0][1] != names[1][1]:
            return True
    # Two different checks in a list of prerequisites can both be run.
    checks = [re.match(r"^(?:always )?(?:run|execute) (\S+) ([a-z][\w-]*)\b.*\bbefore\b", s, re.IGNORECASE)
              for s in (a, b)]
    if (all(checks) and checks[0][1] == checks[1][1] and checks[0][2] != checks[1][2]
            and not re.search(r"\b(?:only|exclusively|instead|never|not)\b", a + " " + b, re.IGNORECASE)):
        return True
    for left, right in ((a.lower(), b.lower()), (b.lower(), a.lower())):
        if (re.search(r"\b(?:never|do not|must not|don't) (?:modify|edit|update|change)\b", left)
                and re.search(r"\b(?:lockfile|[\w-]+\.lock|pnpm-lock\.yaml)\b", left)
                and "--frozen-lockfile" in right and not re.search(r"\b(?:modify|edit|update|change)\b", right)):
            return True
    return False


def _wrapped_fragment(lines, item):
    """Keep likely prose continuations in lookup, without scoring them in isolation."""
    p = item.passage
    if item.directive or item.actions or p.number < 2 or not p.original.lstrip()[:1].islower():
        return False
    previous = lines[p.number - 2].strip()
    return bool(previous and previous[-1].isalnum() and not previous.startswith(("#", ">", "|", "~~~", "```")))


def _eligible(a, b):
    if a.text.casefold() == b.text.casefold():
        return False
    if any(x and y and x.isdisjoint(y) for x, y in zip(a.scope, b.scope)):
        return False
    return not _separate_tasks(a.text, b.text)


def _anchored(a, b, common, counts_a, counts_b):
    """Look for distinctive shared terms even when a long passage dilutes similarity."""
    if not a.actions.intersection(b.actions):
        return False
    if any(re.search(r"\b(?:instead|rather than|except|but|unless)\b|,\s*(?:not|never)\b", item.text, re.IGNORECASE)
           for item in (a, b)):
        return False
    rare = {t for t in common - GENERIC if max(counts_a[t], counts_b[t]) <= 3}
    if not rare:
        return False
    return len(common) >= 2 or a.negative != b.negative or any(len(t) >= 6 for t in rare)


def _minimum(count):
    # Comparing many unrelated passages increases the chance of a spurious hit.
    if count <= 9:
        return 0.50
    if count <= 100:
        return 0.61
    return 0.70


def _passes(low, high, similarity, floor, secondary=False):
    """Require agreement in both directions for long documents."""
    if secondary and (low < 0.97 or high < 0.99):
        return False
    if high < 0.93 or (low < 0.55 and (similarity < 0.67 or high < 0.985)):
        return False
    return floor < 0.70 or low >= 0.90


class SemanticReviewer:
    """One per scan. Reuse representations of a guide across file pairs."""

    def __init__(self, models):
        self.models = models
        self._prepare = lru_cache(maxsize=64)(self._prepare_uncached)
        self._nli = lru_cache(maxsize=1024)(models.contradiction)
        self.checked = 0
        self.shortlisted = 0
        self.outside_shortlist = 0
        self.truncated = set()
        self.recognized = set()

    def _prepare_uncached(self, text):
        selected = []
        background = []
        limited = False
        for item in statements(text):
            if not item.directive and len(background) >= MAX_PASSAGES:
                limited = True
                continue
            if len(selected) == MAX_PASSAGES:
                limited = True
                break
            if self.models.fits(item.text):
                (selected if item.directive else background).append(item)
            else:
                limited = True
        limited = limited or len(selected) + len(background) > MAX_PASSAGES
        selected.extend(background[:MAX_PASSAGES - len(selected)])
        vectors = self.models.vectors([s.text for s in selected]) if selected else None
        return selected, vectors, limited

    def review(self, paths, texts, existing=()):
        try:
            return self._review(paths, texts, existing)
        except Exception:  # noqa: BLE001 - keep snippets out of runtime diagnostics
            raise ValueError("Local semantic scoring failed. Check the model files and runtime dependencies.") from None

    def _neighbor_side(self, document, number):
        """Recover a selected line outside the whole-guide shortlist without mutating it."""
        items, vectors, limited = self._prepare(document)
        known = {item.text.casefold() for item in items}
        count = len(items)
        cached = [s for s in items if s.passage.number == number]
        if limited or not cached:
            # Truncation may split a line. Deduplication may retain an earlier copy.
            selected = list(islice((s for s in statements(document, only={number})
                                    if self.models.fits(s.text)), MAX_PASSAGES))
            if selected != cached:
                items = selected
                vectors = self.models.vectors([s.text for s in items]) if items else None
                known.update(s.text.casefold() for s in items)
        return items, vectors, known, count

    def review_neighbor(self, documents, match):
        """Check just the closest edited-line match, keeping the full scan's scope rules.

        Lookup includes examples and shell snippets. Requiring a matching pair of
        eligible statements keeps those snippets from becoming automatic alerts.
        """
        if match["rank"] != 1:
            return None
        first, second = match["evidence"]
        left_doc, right_doc = (documents[e["path"]] for e in (first, second))
        left, u, left_texts, n = self._neighbor_side(left_doc, first["line"])
        right, v, right_texts, m = self._neighbor_side(right_doc, second["line"])
        li = [i for i, x in enumerate(left) if x.passage.number == first["line"]]
        ri = [j for j, x in enumerate(right) if x.passage.number == second["line"]]
        if not li or not ri:
            return None
        common = left_texts & right_texts
        # Only the closest segment pair can trigger review, even on long lines.
        # Slice cached vectors before scoring to bound the extra work per edit.
        rows = self.models.neighbors(u[li[0]:li[-1] + 1], v[ri[0]:ri[-1] + 1], 0.30)
        lset, rset = set(li), set(ri)
        best = max(((cos, li[0] + i, ri[0] + j) for i, j, cos in rows
                    if li[0] + i in lset and ri[0] + j in rset), default=None)
        if not best:
            return None
        similarity, i, j = best
        a, b = left[i], right[j]
        if (not (a.directive or b.directive) or not _eligible(a, b)
                or a.text.casefold() in common or b.text.casefold() in common):
            return None
        self.shortlisted += 1
        low, high = self._nli(*sorted((a.text, b.text)))
        if not _passes(low, high, similarity, _minimum(n * m)):
            return None
        return {
            "rule": "edit-contrast", "confidence": "semantic",
            "reason": "The closest instruction in another guide may contradict this edit.",
            "check": "Compare who must act, when the rule applies and whether an exception permits both actions.",
            "scores": {"cosine": round(similarity, 4), "contradiction_min": round(low, 4),
                       "contradiction_max": round(high, 4)},
            "evidence": [a.passage.evidence(first["path"]), b.passage.evidence(second["path"])],
        }

    def _review(self, paths, texts, existing):
        self.checked += 1
        (left, u, lim_a), (right, v, lim_b) = (self._prepare(text) for text in texts)
        self.recognized.update(path for path, group in zip(paths, (left, right)) if group)
        for path, limited in zip(paths, (lim_a, lim_b)):
            if limited:
                self.truncated.add(path)
        if not left or not right:
            return []
        # Identical policies copied across tools have a direct counterpart.
        # Do not repurpose one of them as evidence against a different rule.
        duplicate = {x.text for x in left}.intersection(x.text for x in right)
        seen = {(e["path"], e["line"]) for item in existing for e in item["evidence"]}
        floor = _minimum(len(left) * len(right))
        counts_a, counts_b = (Counter(t for item in items for t in item.subjects)
                              for items in (left, right))
        shortlist, anchored = [], []
        for i, j, similarity in self.models.neighbors(u, v, 0.42):
            a, b = left[i], right[j]
            if a.text in duplicate or b.text in duplicate:
                continue
            if (paths[0], a.passage.number) in seen or (paths[1], b.passage.number) in seen:
                continue
            shared = a.subjects & b.subjects
            if not (a.directive or b.directive):
                continue
            strength = similarity + (0.08 if a.negative != b.negative else 0)
            ordinary = (similarity >= floor and (shared or similarity >= 0.72)
                        and ((a.directive and b.directive) or (similarity >= 0.65 and shared)))
            if ordinary:
                pool = shortlist
            elif shared and _anchored(a, b, shared, counts_a, counts_b):
                pool = anchored
            else:
                continue
            if _eligible(a, b):
                pool.append((strength, i, j, similarity, not ordinary))
        ranked = []
        choices = nlargest(SHORTLIST, shortlist) + nlargest(ANCHORED_LIMIT, anchored)
        # Count per file pair, before any separate lookup of edited lines.
        self.outside_shortlist += len(shortlist) + len(anchored) - len(choices)
        for _, i, j, similarity, secondary in choices:
            a, b = left[i], right[j]
            self.shortlisted += 1
            low, high = self._nli(*sorted((a.text, b.text)))
            if not _passes(low, high, similarity, floor, secondary):
                continue
            ranked.append((similarity + 0.2 * low, i, j, similarity, low, high))
        result = []
        for _, i, j, similarity, low, high in sorted(ranked, reverse=True):
            a, b = left[i], right[j]
            keys = {(paths[0], a.passage.number), (paths[1], b.passage.number)}
            if keys & seen:
                continue
            seen |= keys
            words = set(re.findall(r"\b[a-z]{4,24}\b", a.text.casefold()))
            words.intersection_update(re.findall(r"\b[a-z]{4,24}\b", b.text.casefold()))
            hints = sorted((w for w in words if w.rstrip("s") in a.subjects & b.subjects),
                           key=lambda word: (-len(word), word))[:2]
            reason = "These passages appear to cover the same task and may require different actions."
            if hints:
                focus = " and ".join(f"“{term}”" for term in hints)
                reason = f"Both passages mention {focus}. Check whether they require different actions."
            result.append({
                "rule": "semantic-contrast", "confidence": "semantic",
                "reason": reason,
                "check": "Identify the actor and triggering condition in each passage. Can both instructions be followed?",
                "scores": {"cosine": round(similarity, 4), "contradiction_min": round(low, 4),
                           "contradiction_max": round(high, 4)},
                "evidence": [a.passage.evidence(paths[0]), b.passage.evidence(paths[1])],
            })
            if len(result) >= MAX_SUGGESTIONS:
                break
        return result


def _windows(text, models):
    """Bisect oversized paragraphs near a word boundary. Keep one source anchor."""
    if len(text) <= 512 and models.fits(text):
        yield text
        return
    if len(text) <= 64:
        yield None
        return
    middle = len(text) // 2
    split = text.rfind(" ", max(0, middle - 48), middle + 1)
    if split < len(text) // 4:
        split = middle
    yield from _windows(text[:split].strip(), models)
    yield from _windows(text[split:].strip(), models)


def _lookup_snippets(lines, start, only):
    # Parse the complete Markdown for scope and history before filtering by line.
    for passage in passages(lines, start, line_limit=LOOKUP_LINE_LIMIT):
        if only is not None and passage.number not in only:
            continue
        for body in _segments(passage.body):
            snippet = " ".join(body.replace("`", "").replace("**", "").split())
            if len(snippet) >= 3:
                yield passage, snippet


def _lookup_terms(entries):
    return frozenset(word for _, text in entries for word in re.findall(r"[^\W_]{3,}", text.casefold())
                     if word not in STOP and word not in TRIVIAL)


def _search_passages(text, models, *, only=None, terms=None):
    """Reserve the source budget for selected lines. Prioritize overlap on long targets."""
    lines = text.splitlines()
    start, globs = front_matter(lines)
    found = []
    incomplete = any(len(line) > LOOKUP_LINE_LIMIT and (only is None or i in only)
                     for i, line in enumerate(lines, 1))
    snippets = _lookup_snippets(lines, start, only)
    if terms:
        initial = list(islice(snippets, MAX_PASSAGES + 1))
        if len(initial) > MAX_PASSAGES:
            incomplete = True

            def overlap(pair):
                return len(terms.intersection(re.findall(r"[^\W_]{3,}", pair[1].casefold())))

            snippets = nlargest(MAX_PASSAGES, chain(initial, snippets), key=overlap)
        else:
            snippets = initial
    for passage, snippet in snippets:
        for window in _windows(snippet, models):
            if len(found) == MAX_PASSAGES:
                return globs, found, True
            if window is None:
                incomplete = True
            else:
                found.append((passage, window))
    return globs, found, incomplete


def focus_documents(documents, skipped, focus, models, *, passages_for=None, source_data=None):
    """Retrieve up to three neighboring lines without making any conflict decision."""
    name, _, raw_number = focus.rpartition(":")
    if name not in documents or not re.fullmatch(r"[1-9][0-9]{0,7}", raw_number):
        raise ValueError("Choose a discovered repository-relative guide and a positive line number, e.g. AGENTS.md:4.")
    number = int(raw_number)
    if source_data is None:
        source_data = _search_passages(documents[name], models, only={number})
    globs, source, partial = source_data
    selected = [(p, text) for p, text in source if p.number == number]
    if not selected:
        raise ValueError("Choose a readable instruction line in the selected guide.")
    if passages_for is None:
        terms = _lookup_terms(selected)

        def passages_for(path):
            return _search_passages(documents[path], models, terms=terms)
    query = models.vectors([text for _, text in selected])
    pairs, ranked, excluded, missing = [], [], 0, list(skipped)
    if partial:
        missing.append({"path": name, "reason": "some source lines exceeded the lookup limits"})
    for other in documents:
        if name == other:
            continue
        if not related_directories(name, other):
            excluded += 1
            continue
        other_globs, targets, limited = passages_for(other)
        if not scopes_overlap(globs, other_globs, name, other):
            excluded += 1
            continue
        pairs.append([name, other])
        if limited:
            missing.append({"path": other, "reason": "some target lines exceeded the lookup limits"})
        if not targets:
            continue
        vectors = models.vectors([text for _, text in targets])
        best = {}
        for i, j, similarity in models.neighbors(query, vectors, 0.30):
            target = targets[j][0]
            if target.number not in best or similarity > best[target.number][0]:
                best[target.number] = (similarity, selected[i][0], target)
        ranked.extend((score, other, left, right) for score, left, right in best.values())
    matches = []
    ranked.sort(key=lambda x: (-x[0], x[1], x[3].number))
    for rank, (score, other, left, right) in enumerate(ranked[:3], 1):
        matches.append({
            "rule": "line-lookup", "confidence": "lookup", "rank": rank,
            "reason": f"Related passage {rank} · {other}, line {right.number}",
            "check": "Review this line when changing the selected instruction. The two passages may agree.",
            "scores": {"cosine": round(score, 4)},
            "evidence": [left.evidence(name), right.evidence(other)],
        })
    return {"mode": "lookup", "focus": focus, "files": list(documents), "pairs": pairs,
            "pairs_reviewed": len(pairs), "matches": matches, "skipped": missing,
            "excluded_by_scope": excluded,
            "status": "incomplete" if missing else ("complete" if pairs else "no-comparable-pairs")}
