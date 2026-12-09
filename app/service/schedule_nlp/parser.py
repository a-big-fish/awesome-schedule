"""Pure text-to-schedule pipeline with original-character evidence."""
from __future__ import annotations

import re
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import Candidate, Config, EntityExtractor, Issue, ParseIssue, Result, Schedule, Span
from .normalization import Normalized, normalize
from .places import extract_place
from .temporal import JioEntityExtractor, resolve_time

_VAGUE_DATE = re.compile(r"改天|哪天|某一天|有空(?:的时候|时)?|找个时间|到时候|择日")
_RECURRENCE = re.compile(r"每(?:天|周|星期|礼拜|月|年|隔|个工作日)|每逢|定期")
_LONG_RANGE = re.compile(r"(?:这|本)(?:个)?(?:周|星期|礼拜|月)\s*每(?:天|日)(?:都)?")
_NON_CREATE = re.compile(r"^\s*(?:请\s*)?(?:帮我\s*)?(?:删除|修改|取消|查(?:询|看)|改期|推迟|改到|提醒我.{0,8}已有)")
_ANOTHER = re.compile(r"[，,；;。]\s*(?:然后|之后|接着|另外|再安排)(?=\S)")
_FILLER = re.compile(r"^\s*(?:(?:请\s*)?帮我\s*(?:安排|添加|记一下)\s*|我(?:们)?\s+(?=\S))"
                     r"(?:需要|准备|要|打算|想)?\s*")
_FILLER_ACTION = re.compile(r"^\s*我(?:们)?\s*(?:需要|打算|准备|要|想)\s+(?=\S)")
_SCOPE_FILLER = re.compile(r"^\s*(?:需要|准备|打算|将要|要|想|请)\s+(?=\S)")
_TRIM_TITLE = re.compile(r"^[\s，,。；;：:、!?！？]+|[\s，,。；;：:、!?！？]+$")


def _masked_title(normalized: Normalized, masks: list[Span], times: tuple[Span, ...]) -> tuple[str, tuple[Candidate, ...]]:
    raw = normalized.raw
    characters = list(raw)
    selected = [normalized.original_span(span) for span in masks]
    for time in times:
        span = normalized.original_span(time)
        prefix = re.search(r"(?:从|于|在)\s*$", raw[:span.start])
        if prefix and (prefix.start() == 0 or raw[prefix.start() - 1] not in "现正所还"):
            selected.append(Span(*prefix.span()))
    for span in selected:
        characters[span.start:span.end] = " " * (span.end - span.start)
    for expression in (_FILLER, _FILLER_ACTION, _SCOPE_FILLER):
        match = expression.match("".join(characters))
        if match:
            characters[match.start():match.end()] = " " * (match.end() - match.start())
    visible = "".join(characters)
    for match in _TRIM_TITLE.finditer(visible):
        characters[match.start():match.end()] = " " * (match.end() - match.start())
    visible = "".join(characters)
    # Splitting only where a span was removed keeps normal word spaces and punctuation in the title.
    chunks = []
    offset = 0
    for match in re.finditer(r"\s{2,}", visible):
        chunks.append((offset, match.start()))
        offset = match.end()
    chunks.append((offset, len(visible)))
    title = ""
    entities = []
    for left, right in chunks:
        value = visible[left:right].strip(" \t\r\n，,。；;：:、")
        if not value:
            continue
        first = visible.find(value, left, right)
        if title and title[-1].isascii() and value[0].isascii() and title[-1].isalnum() and value[0].isalnum():
            title += " "
        title += value
        entities.append(Candidate("title", raw[first:first + len(value)], first, first + len(value),
                                  value, ("remaining_text",), evidence=("original_fragment",)))
    return title, tuple(entities)


def parse(text: str, reference_time: datetime, timezone: str = "Asia/Shanghai",
          custom_locations: tuple[str, ...] | list[str] = (), config: Config | None = None,
          *, extractor: EntityExtractor | None = None) -> Result:
    """Resolve one human-entered schedule without accessing any external service."""
    normalized = normalize(text)
    candidates: tuple[Candidate, ...] = ()
    entities: tuple[Candidate, ...] = ()
    settings = config or Config()
    try:
        try:
            zone = ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ParseIssue("rejected", "invalid_timezone", "时区无效。") from None
        if reference_time.utcoffset() is None:
            raise ParseIssue("rejected", "reference_timezone_required", "参考时间必须包含时区。")
        reference = reference_time.astimezone(zone)
        if not normalized.text.strip():
            raise ParseIssue("incomplete", "missing_text", "请提供日程原文。")
        if _NON_CREATE.search(normalized.text):
            raise ParseIssue("unsupported", "non_create_command", "这里只能录入新日程。")
        if _RECURRENCE.search(normalized.text) and not _LONG_RANGE.search(normalized.text):
            raise ParseIssue("unsupported", "recurring_event", "暂不支持通过自然语言录入重复日程。")
        if _ANOTHER.search(normalized.text):
            raise ParseIssue("unsupported", "multiple_events", "一次只能录入一条日程，请分开输入。")
        if _VAGUE_DATE.search(normalized.text):
            raise ParseIssue("rejected", "vague_date", "日期不明确，请给出具体日期或相对时间。")

        hint_source = extractor or JioEntityExtractor()
        hints = hint_source.extract(normalized.text, reference)
        instant = resolve_time(normalized.text, reference, zone, settings)
        interval = f"{instant.start.isoformat()}/{instant.end.isoformat()}"
        time_entities = []
        for span in instant.spans:
            original = normalized.original_span(span)
            sources = {item.source for item in hints if item.entity_type == "time" and item.span.overlaps(span)}
            time_entities.append(Candidate(
                "time", text[original.start:original.end], original.start, original.end, interval,
                ("time_syntax", *sorted(sources)), evidence=("validated_half_open_interval",),
            ))
        entities = tuple(time_entities)
        custom = tuple(dict.fromkeys(place.strip() for place in custom_locations if place.strip()))
        location = extract_place(normalized, instant.spans, custom, settings, hints)
        candidates = location.candidates
        masks = list(instant.spans + instant.cleanup)
        if location.chosen:
            masks.append(location.span)
            entities += (location.chosen,)
        if location.prefix:
            masks.append(location.prefix)
        title, title_entities = _masked_title(normalized, masks, instant.spans)
        if not re.search(r"[^\W\d_]", title) and not title.strip().isdigit():
            raise ParseIssue("incomplete", "missing_title", "请补充事项标题。")
        if not title or len(title) > 200:
            raise ParseIssue("incomplete", "missing_title", "请补充 1 至 200 字的事项标题。")
        data = Schedule(title, location.chosen.normalized_value if location.chosen else None,
                        instant.start, instant.end, instant.all_day, instant.inferred)
        return Result("success", text, data, entities + title_entities, candidates, instant.warnings,
                      corrections=normalized.corrections)
    except ParseIssue as error:
        return Result(error.status, text, entities=entities, candidates=error.candidates or candidates,
                      errors=(error.issue,), corrections=normalized.corrections)
    except (OverflowError, ValueError, KeyError):
        return Result("rejected", text, entities=entities, candidates=candidates,
                      errors=(Issue("invalid_time", "无法验证日期或时刻，请核对后重试。"),),
                      corrections=normalized.corrections)
