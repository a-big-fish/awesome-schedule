"""Location generators, evidence scoring and conflict resolution."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib.resources import files

from .models import Candidate, Config, EntityHint, ParseIssue, Span
from .normalization import Normalized

_PUNCTUATION = re.compile(r"[,，。.!！?？;；\n]")
_N = r"[一二两三四五六七八九十零〇\d]+"
_ADDRESS_PART = re.compile(
    rf"{_N}(?:街|路|巷|号楼|号门|号|楼|层|栋)|[A-Za-z0-9]+(?:座|栋|号厅|室)"
    r"|[A-Za-z][A-Za-z0-9-]*\s*会议室|会议室(?:\s*[A-Za-z0-9-]+)?"
)
_TEMPORAL_CLAUSE = re.compile(r"(?:之前|之后|以后|期间|以前|完成.{0,25}后|结束.{0,25}前|测试.{0,25}后)")
_HELPER = re.compile(r"^(?:我(?:们)?|需要|准备|将要|要|打算|请|想|和|跟|与)\s*$")
_TRIM = " \t\r\n:：,，。；;、"


@lru_cache(maxsize=1)
def lexicon() -> dict[str, list[str]]:
    """Read the small packaged location vocabulary."""
    return json.loads(files(__package__).joinpath("lexicon.json").read_text(encoding="utf-8"))


def _alternation(values: list[str] | tuple[str, ...]) -> str:
    return "|".join(re.escape(value) for value in sorted(set(values), key=lambda word: (-len(word), word)))


@lru_cache(maxsize=1)
def _patterns() -> tuple[re.Pattern, re.Pattern, re.Pattern, re.Pattern]:
    words = lexicon()
    prefixes = re.compile(_alternation(words["place_prefixes"]))
    # A place called a 面试中心 or 培训室 is still a place.
    action = re.compile(rf"(?:{_alternation(words['event_verbs'])})(?!中[心]|室|地点|地址)")
    suffix = re.compile(rf"(?:{_alternation(words['place_suffixes'])})(?:\s*[A-Za-z0-9-]+)?$")
    vague = re.compile(_alternation(words["vague_places"]))
    return prefixes, action, suffix, vague


@dataclass
class _Proposal:
    span: Span
    sources: set[str] = field(default_factory=set)
    bound_prefix: Span | None = None


@dataclass(frozen=True)
class PlaceResult:
    chosen: Candidate | None
    span: Span | None
    prefix: Span | None
    candidates: tuple[Candidate, ...]


def _trim(text: str, start: int, end: int) -> Span:
    while start < end and text[start] in _TRIM:
        start += 1
    while end > start and text[end - 1] in _TRIM:
        end -= 1
    return Span(start, end)


def extract_place(normalized: Normalized, time_spans: tuple[Span, ...], custom: tuple[str, ...],
                  config: Config, hints: tuple[EntityHint, ...]) -> PlaceResult:
    """Generate several kinds of candidates, then select one complete location."""
    text = normalized.text
    prefixes, action_re, suffix, vague = _patterns()
    names = tuple(dict.fromkeys([*custom, *lexicon()["place_names"]]))
    exact_names = {name.casefold() for name in names}
    custom_names = {name.casefold() for name in custom}
    actions = list(action_re.finditer(text))
    punctuation = list(_PUNCTUATION.finditer(text))
    introducers = list(prefixes.finditer(text))
    words = list(re.finditer(_alternation(names), text, re.IGNORECASE))
    address = list(_ADDRESS_PART.finditer(text))
    proposals: dict[Span, _Proposal] = {}

    def add(span: Span, source: str, prefix: Span | None = None):
        if not 0 <= span.start < span.end <= len(text):
            return
        proposal = proposals.setdefault(span, _Proposal(span))
        proposal.sources.add(source)
        if prefix is not None and (proposal.bound_prefix is None or prefix.start < proposal.bound_prefix.start):
            proposal.bound_prefix = prefix

    guards = sorted({len(text), *(item.start() for item in punctuation),
                     *(item.start for item in time_spans), *(item.start() for item in actions)})
    for match in words:
        add(Span(*match.span()), "dictionary")
    for match in address:
        add(Span(*match.span()), "address_structure")
    for match in introducers:
        prefix = Span(*match.span())
        if any(prefix.overlaps(span) for span in time_spans):
            continue
        if match.group() in {"在", "去", "到"} and match.start() > 0 and text[match.start() - 1] in "正现还赶拿达找所实":
            continue
        if match.group() == "到" and match.start() and text[match.start() - 1] in "达收看找接":
            continue
        end = next((value for value in guards if value >= match.end()), len(text))
        span = _trim(text, match.end(), end)
        if span.start == span.end:
            continue
        add(span, "introducer", prefix)

    starts = sorted({0, *(item.end() for item in punctuation), *(item.end for item in time_spans)})
    for verb in actions:
        start = max(value for value in starts if value <= verb.start())
        span = _trim(text, start, verb.start())
        raw = text[span.start:span.end]
        if suffix.search(raw) or raw.casefold() in exact_names:
            filler = re.match(r"\s*(?:我(?:们)?)?\s*(?:需要|要|准备|想)?\s*", raw)
            span = Span(span.start + filler.end(), span.end)
            raw = text[span.start:span.end]
            if raw and not any(raw.startswith(item) for item in lexicon()["place_prefixes"]):
                add(span, "event_boundary")

    atoms = sorted({Span(*match.span()) for match in words + address}, key=lambda span: (span.start, -span.end))
    if atoms:
        cluster = atoms[0]
        count = 1
        for atom in atoms[1:]:
            if atom.start <= cluster.end or re.fullmatch(r"[\s的·-]{0,3}", text[cluster.end:atom.start]):
                cluster = Span(cluster.start, max(cluster.end, atom.end))
                count += 1
            else:
                if count > 1:
                    add(cluster, "adjacent_parts")
                cluster, count = atom, 1
        if count > 1:
            add(cluster, "adjacent_parts")
    for hint in hints:
        if hint.entity_type == "location":
            add(hint.span, hint.source)

    scored = []
    for proposal in proposals.values():
        span = proposal.span
        value = text[span.start:span.end]
        spelled = value.casefold()
        exact = spelled in exact_names
        partial = not exact and any(word in spelled for word in exact_names)
        structural = bool(suffix.search(value) or _ADDRESS_PART.search(value))
        following = text[span.end:].lstrip()
        boundary = bool(action_re.match(following))
        clause = not following or bool(_PUNCTUATION.match(following))
        prefix_text = text[proposal.bound_prefix.start:proposal.bound_prefix.end] if proposal.bound_prefix else ""
        explicit = prefix_text in {"会议地点是", "地点是", "地点", "地址是", "地址", "位于"}
        complete = (structural and partial) or "adjacent_parts" in proposal.sources or (boundary and bool(prefix_text))
        features = tuple(name for name, present in (
            ("exact_dictionary", exact), ("partial_dictionary", partial), ("introducer", bool(prefix_text)),
            ("structure", structural), ("event_boundary", boundary), ("clause_boundary", clause),
            ("complete", complete), ("weak_structure", not exact and not structural and not explicit),
            ("external_hint", any(h.entity_type == "location" and h.span == span for h in hints)),
        ) if present)
        reason = None
        if any(span.overlaps(time) for time in time_spans):
            reason = "time_conflict"
        elif vague.fullmatch(value) and spelled not in custom_names:
            reason = "vague_location"
        elif _TEMPORAL_CLAUSE.search(value) or _HELPER.fullmatch(value):
            reason = "time_condition"
        elif len(value) > 65 or action_re.search(value):
            reason = "contains_event"
        elif not prefix_text and not boundary and not clause:
            reason = "incomplete_place"
        elif not (exact or structural or explicit or (bool(prefix_text) and boundary and 2 <= len(value) <= 16)):
            reason = "unconfirmed_place"
        if explicit and not reason:
            # An explicit label establishes the location even when its name is outside the vocabulary.
            features = tuple(dict.fromkeys((*features, "complete")))
        raw = normalized.original_span(span)
        candidate = Candidate("location", normalized.raw[raw.start:raw.end], raw.start, raw.end,
                              normalized.corrected_value(span), tuple(sorted(proposal.sources)), features,
                              sum(config.weights.get(feature, 0) for feature in features), features,
                              reason is not None, reason)
        scored.append((candidate, proposal))

    if any(hit for hit in vague.finditer(text)
           if not any(location in text[max(0, hit.start()-4):hit.end()+4] for location in custom)):
        raise ParseIssue("rejected", "vague_location", "地点指代不明确，请填写具体地点。")
    valid = [(candidate, proposal) for candidate, proposal in scored
             if not candidate.rejected and candidate.score >= config.place_threshold]
    valid = [(item, proposal) for item, proposal in valid if not any(
        outer.span != proposal.span and outer.span.contains(proposal.span) and "complete" in other.features
        and (outer.bound_prefix is not None or "event_boundary" in other.features)
        for other, outer in valid
    )]
    valid.sort(key=lambda entry: (-entry[0].score, -(entry[1].span.end-entry[1].span.start), entry[1].span.start))
    if not valid:
        return PlaceResult(None, None, None, tuple(entry[0] for entry in scored))
    best, proposal = valid[0]
    labels = {candidate.normalized_value for candidate, entry in valid
              if entry.bound_prefix and text[entry.bound_prefix.start:entry.bound_prefix.end]
              in {"会议地点是", "地点是", "地点", "地址是", "地址", "位于"}}
    if len(labels) > 1 or (len(valid) > 1 and best.score - valid[1][0].score < config.place_min_gap):
        raise ParseIssue("ambiguous", "ambiguous_location", "识别到多个可能的地点，请明确日程地点。",
                         tuple(entry[0] for entry in scored))
    return PlaceResult(best, proposal.span, proposal.bound_prefix, tuple(entry[0] for entry in scored))
