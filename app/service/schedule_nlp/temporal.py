"""JioNLP time hints and deterministic, half-open interval resolution."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from threading import RLock
from zoneinfo import ZoneInfo

from .models import Config, EntityHint, Issue, ParseIssue, Span

_N = r"[0-9零〇一二两三四五六七八九十]+"
_PERIOD = r"上午|下午|早上|早晨|凌晨|中午|傍晚|晚上|夜里"
_RANGE = r"到|至|[-~～–—]"
_RANGE_ONLY = re.compile(rf"\s*(?:{_RANGE})\s*")
_INLINE_RANGE = re.compile(r"\s*(?:开会|开个会|上课|培训|面试|笔试|值班|学习)\s*(?P<connector>到|至)\s*")
_DATE = re.compile(
    rf"(?<![\d第])(?:\d{{4}}\s*[-/]\s*\d{{1,2}}\s*[-/]\s*\d{{1,2}}(?!\d)"
    rf"|\d{{1,2}}\s*/\s*\d{{1,2}}(?![\d/:])"
    rf"|(?:{_N}\s*年\s*)?{_N}\s*月\s*{_N}\s*[日号]"
    rf"|大后天|后天|明天|明日|今天|今日|昨天|昨日|前天|今晚|明晚"
    rf"|(?:下下|上上|本|这|下|上)?(?:周|星期|礼拜)[一二三四五六日天]"
    rf"|(?<![一二两三四五六七八九十]){_N}\s*[日号](?!\s*[楼门线院站座厅馆房桌车]))"
)
_CLOCK = re.compile(
    rf"(?:(?P<period>{_PERIOD})\s*|(?<![\d一二两三四五六七八九十]))"
    rf"(?:(?P<hour>\d{{1,3}})\s*:\s*(?P<minute>\d{{1,2}})(?:\s*:\s*(?P<second>\d{{2}}))?(?!\d)"
    rf"|(?P<spoken>{_N})\s*[点时](?![钟间])(?P<minute_word>半|一刻|三刻|{_N}\s*分)?(?:钟)?"
    rf"|(?P<abbreviated>{_N})(?=\s*(?:{_RANGE})\s*(?:(?:{_PERIOD})\s*)?{_N}\s*[点时]))"
)
_DURATION = re.compile(rf"(?:持续|历时|时长[为:]?|为期)\s*({_N})\s*(?:个)?(小时|分钟|天)")
_OFFSET = re.compile(rf"({_N})\s*(?:个)?(小时|钟头|分钟|天)\s*(?:之)?后")
_DAY_MODE = re.compile(r"全天|整天|全日")
_NEXT_DAY = re.compile(r"次日|第二天|隔天")
_SOON = re.compile(r"等(?:一)?会(?:儿)?|过(?:一)?会(?:儿)?|待会(?:儿)?|稍等(?:一)?会(?:儿)?")
_LONG_RANGE = re.compile(r"(?:这|本)(?:个)?(?:周|星期|礼拜|月)\s*每(?:天|日)(?:都)?")
_TASK_RANGE = re.compile(r"明(?:天\s*[、,，和]?\s*)?后天|这[两二2]天|(?:这|本)(?:个)?(?:周|星期|礼拜)(?![一二三四五六日天末])")
_FUZZY_PERIOD = re.compile(rf"(?:{_PERIOD})|傍晚|饭后|下班后|午休后|早些时候")
_WEEK = re.compile(r"(下下|上上|本|这|下|上)?(?:周|星期|礼拜)([一二三四五六日天])")
_WEEKDAY = dict(zip("一二三四五六日天", (0, 1, 2, 3, 4, 5, 6, 6)))
_PM = {"下午", "中午", "傍晚", "晚上", "夜里"}
_AM = {"上午", "早上", "早晨", "凌晨"}
_JIO_LOCK = RLock()


def _number(value: str) -> int:
    if value.isdecimal():
        return int(value)
    digits = dict(zip("零〇一二两三四五六七八九", "001223456789"))
    if "十" in value:
        left, right = value.split("十", 1)
        return 10 * int(digits.get(left, "1")) + int(digits.get(right, "0"))
    return int("".join(digits[char] for char in value))


class JioEntityExtractor:
    """Run the installed rule-based JioNLP time extractor with a fixed wall clock."""

    def extract(self, text: str, reference_time: datetime) -> tuple[EntityHint, ...]:
        from jionlp import ner

        with _JIO_LOCK:
            matches = ner.extract_time(text, time_base=reference_time.replace(tzinfo=None))
        return tuple(EntityHint("time", Span(*item["offset"]), "jionlp") for item in matches)


def _parse_jio(value: str, reference: datetime) -> datetime:
    from jionlp import parse_time

    with _JIO_LOCK:
        parsed = parse_time(value, time_base=reference.replace(tzinfo=None), strict=True)
    return datetime.fromisoformat(parsed["time"][0])


@dataclass(frozen=True)
class Clock:
    span: Span
    period: str | None
    hour: int
    minute: int
    second: int
    numeric: bool


@dataclass(frozen=True)
class TimeResult:
    start: datetime
    end: datetime
    all_day: bool
    inferred: bool
    spans: tuple[Span, ...]
    cleanup: tuple[Span, ...]
    warnings: tuple[Issue, ...]


def _span(match: re.Match) -> Span:
    return Span(*match.span())


def _add_delta(current: datetime, span: timedelta) -> datetime:
    return (current.astimezone(timezone.utc) + span).astimezone(current.tzinfo)


def _duration(amount: str, unit: str) -> timedelta:
    value = _number(amount)
    return timedelta(minutes=value) if unit == "分钟" else (
        timedelta(days=value) if unit == "天" else timedelta(hours=value))


def _day(match: re.Match, reference: datetime, after: date | None = None) -> date:
    value = re.sub(r"\s+", "", match.group())
    try:
        if re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", value):
            return date(*map(int, re.split(r"[-/]", value)))
        if "月" in value or re.fullmatch(r"\d{1,2}/\d{1,2}", value):
            if "/" in value:
                value = value.replace("/", "月") + "日"
            match = re.fullmatch(rf"(?:({_N})年)?({_N})月({_N})[日号]", value)
            year, month, day = match.groups()
            if year:
                return date(_number(year), _number(month), _number(day))
            anchor = after or reference.date()
            candidate = date(anchor.year, _number(month), _number(day))
            return candidate.replace(year=anchor.year + 1) if candidate < anchor else candidate
        if re.fullmatch(rf"{_N}[日号]", value):
            day = _number(value[:-1])
            if not 1 <= day <= 31:
                raise ValueError
            anchor = after or reference.date()
            month = anchor.replace(day=1)
            for _ in range(12):
                try:
                    candidate = month.replace(day=day)
                    if candidate >= anchor:
                        return candidate
                except ValueError:
                    pass
                month = (month + timedelta(days=32)).replace(day=1)
            raise ValueError
        if value == "今晚":
            return reference.date()
        if value == "明晚":
            return reference.date() + timedelta(days=1)
        week = _WEEK.fullmatch(value)
        if week and week[1] in {"下下", "上上"}:
            days = 14 if week[1] == "下下" else -14
            return reference.date() + timedelta(days=days + _WEEKDAY[week[2]] - reference.weekday())
        return _parse_jio(value, reference).date()
    except (ValueError, OverflowError, TypeError, KeyError, AttributeError):
        raise ParseIssue("rejected", "invalid_date", "日期无效，请核对年月日。") from None


def _clock(match: re.Match) -> Clock:
    numeric = match["hour"] is not None
    hour = _number(match["hour"] or match["spoken"] or match["abbreviated"])
    modifier = (match["minute_word"] or "").strip()
    if modifier in {"半", "一刻", "三刻"}:
        minute = {"半": 30, "一刻": 15, "三刻": 45}[modifier]
    else:
        minute = _number(modifier.removesuffix("分").strip()) if modifier else int(match["minute"] or 0)
    second = int(match["second"] or 0)
    if hour > 24 or minute > 59 or second > 59 or (hour == 24 and (minute or second or match["period"])):
        raise ParseIssue("rejected", "invalid_clock", "时刻无效，请核对小时和分钟。")
    return Clock(_span(match), match["period"], hour, minute, second, numeric)


def _hour(clock: Clock, config: Config, inherited: str | None = None) -> int:
    hour = clock.hour
    period = clock.period or (None if clock.numeric else inherited)
    if clock.period in _AM and hour > 12:
        raise ParseIssue("rejected", "invalid_clock", "上午或凌晨与所填小时不符。")
    if period in _PM and hour < 12:
        return hour + 12
    if period == "凌晨" and hour == 12:
        return 0
    if not clock.numeric and not period and 1 <= hour <= 12:
        if config.clock_policy == "strict":
            raise ParseIssue("ambiguous", "ambiguous_clock", "请说明上午或下午，或输入 24 小时制时间。")
        if config.clock_policy == "pm" and hour < 12:
            return hour + 12
    return hour


def _nearest_clock(clock: Clock, reference: datetime, zone: ZoneInfo, date_given: bool) -> datetime:
    """Resolve a spoken 12-hour value to the next matching wall time."""
    hours = (clock.hour % 12, clock.hour % 12 + 12)
    days = (reference.date(),) if date_given else (reference.date(), reference.date() + timedelta(days=1))
    for day in days:
        for hour in hours:
            value = _wall(day, hour, clock.minute, clock.second, zone)
            if value > reference:
                return value
    raise ParseIssue("ambiguous", "soon_time_passed", "今天的这个时刻已过，请明确日期。")


def _wall(day: date, hour: int, minute: int, second: int, zone: ZoneInfo) -> datetime:
    naive = datetime.combine(day + timedelta(days=hour // 24), time(hour % 24, minute, second))
    candidates = [naive.replace(tzinfo=zone, fold=fold) for fold in (0, 1)]
    valid = {candidate.utcoffset(): candidate for candidate in candidates
             if candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == naive}
    if not valid:
        raise ParseIssue("rejected", "invalid_local_clock", "该时刻在所选时区不存在。")
    if len(valid) > 1:
        raise ParseIssue("ambiguous", "ambiguous_local_clock", "该时刻在所选时区出现两次，请选择其他时刻。")
    return next(iter(valid.values()))


def _merge(parts: list[Span], text: str, include_spaces: bool = False) -> tuple[Span, ...]:
    merged: list[Span] = []
    for span in sorted(parts, key=lambda item: item.start):
        if merged and (span.start <= merged[-1].end or
                       (include_spaces and not text[merged[-1].end:span.start].strip())):
            merged[-1] = Span(merged[-1].start, max(merged[-1].end, span.end))
        else:
            merged.append(span)
    return tuple(merged)


def resolve_time(text: str, reference: datetime, zone: ZoneInfo, config: Config) -> TimeResult:
    long_range = _LONG_RANGE.search(text)
    task = None if long_range else _TASK_RANGE.search(text)
    dates = [m for m in _DATE.finditer(text) if not task or not _span(task).overlaps(_span(m))]
    clocks = [_clock(match) for match in _CLOCK.finditer(text)
              if not (task and match.group() == "一点" and text[:match.start()].endswith(
                  ("调", "高", "低", "多", "少", "大", "小", "早", "晚", "快", "慢", "好", "加", "改")))
              and not any(_span(match).overlaps(_span(day)) for day in dates)]
    duration = list(_DURATION.finditer(text))
    offsets = list(_OFFSET.finditer(text))
    mode = _DAY_MODE.search(text)
    soon = _SOON.search(text)
    markers = [_span(mode)] if mode else []
    warnings: list[Issue] = []
    anchor = reference.date()
    parts = [_span(match) for match in dates] + [clock.span for clock in clocks]
    if task:
        if dates or offsets or duration or _TASK_RANGE.search(text, task.end()):
            raise ParseIssue("ambiguous", "conflicting_times", "请确认跨天任务的起止日期。")
        if len(clocks) == 1 or (clocks and mode):
            raise ParseIssue("ambiguous", "conflicting_times", "请明确跨天任务的起止时刻。")
    if long_range or task:
        long_range = long_range or task
        if len(clocks) > 2:
            raise ParseIssue("unsupported", "multiple_events", "一次只能录入一条日程，请分开输入。")
        if task:
            tomorrow = task.group().startswith("明")
            start_day = anchor + timedelta(days=int(tomorrow))
            end_day = start_day + timedelta(days=2 if task.group().endswith("天") else 7 - anchor.weekday())
            if not clocks and not mode:
                a, b = config.workday_start, config.workday_end
                return TimeResult(_wall(start_day, a.hour, a.minute, 0, zone),
                                  _wall(end_day - timedelta(days=1), b.hour, b.minute, 0, zone),
                                  False, False, (_span(task),), (),
                                  (Issue("long_task", "已按工作时段安排跨天任务。"),))
        elif "月" in long_range.group():
            start_day = anchor.replace(day=1)
            end_day = (start_day + timedelta(days=32)).replace(day=1)
        else:
            start_day = anchor - timedelta(days=anchor.weekday())
            end_day = start_day + timedelta(days=7)
        if not clocks:
            start = _wall(start_day, 0, 0, 0, zone)
            end = _wall(end_day, 0, 0, 0, zone)
            all_day = True
        else:
            first = clocks[0]
            hour = _hour(first, config, first.period)
            if hour == 24:
                raise ParseIssue("rejected", "invalid_clock", "24:00 只能用于结束边界。")
            start = _wall(start_day, hour, first.minute, first.second, zone)
            if len(clocks) == 2:
                last = clocks[1]
                last_hour = _hour(last, config, last.period)
                if last_hour == 24:
                    raise ParseIssue("rejected", "invalid_clock", "24:00 只能用于结束边界。")
                end = _wall(end_day - timedelta(days=1), last_hour, last.minute, last.second, zone)
            else:
                end = _add_delta(_wall(end_day - timedelta(days=1), hour, first.minute,
                                       first.second, zone), config.default_duration)
            all_day = False
        return TimeResult(start, end, all_day, False,
                          (_span(long_range), *(clock.span for clock in clocks)), (),
                          (Issue("long_task", "已按多日任务处理。"),))
    if len(dates) > 2 or len(clocks) > 2 or len(offsets) > 1:
        raise ParseIssue("unsupported", "multiple_events", "一次只能录入一条日程，请分开输入。")
    if offsets:
        if dates or clocks or duration or mode:
            raise ParseIssue("ambiguous", "conflicting_times", "相对时间与其他时间条件冲突，请明确开始时间。")
        offset = offsets[0]
        relative = _duration(*offset.groups())
        if not timedelta(0) < relative <= timedelta(days=366):
            raise ParseIssue("rejected", "invalid_offset", "相对时间超出可解析范围。")
        start = _add_delta(reference, relative)
        end = _add_delta(start, config.default_duration)
        warnings.append(Issue("end_inferred", "结束时间按默认时长推导。"))
        return TimeResult(start, end, False, True, (_span(offset),), (), tuple(warnings))
    if not dates and not clocks and not mode:
        if _FUZZY_PERIOD.search(text) or soon:
            raise ParseIssue("ambiguous", "vague_time", "请给出明确的开始时间或全天日期。")
        raise ParseIssue("incomplete", "missing_time", "请补充日程日期或时间。")
    start_day = _day(dates[0], reference) if dates else anchor
    if dates and re.fullmatch(rf"{_N}\s*[日号]", dates[0].group()):
        warnings.append(Issue("day_assumed", "未指定月份，取最近的该日期。"))
    if len(dates) == 2 and len(clocks) == 1:
        raise ParseIssue("ambiguous", "conflicting_times", "日期范围和单一时刻无法合并，请明确起止。")
    if not clocks:
        if _FUZZY_PERIOD.search(text) or duration or soon:
            raise ParseIssue("ambiguous", "vague_time", "请补充明确的时刻。")
        if len(dates) == 2:
            join = _RANGE_ONLY.fullmatch(text, dates[0].end(), dates[1].start())
            if not join:
                raise ParseIssue("unsupported", "multiple_events", "一次只能录入一条日程，请分开输入。")
            parts.append(_span(join))
        last_day = _day(dates[1], reference, start_day) if len(dates) == 2 else start_day
        if last_day < start_day:
            raise ParseIssue("rejected", "end_not_after_start", "结束日期早于开始日期。")
        return _finish(_wall(start_day, 0, 0, 0, zone), _wall(last_day + timedelta(days=1), 0, 0, 0, zone),
                       True, False, _merge(parts or markers, text, True), tuple(markers), warnings)
    if mode:
        raise ParseIssue("ambiguous", "conflicting_times", "全天与具体时刻冲突，请确认。")
    if len(duration) > 1 or (duration and len(clocks) > 1):
        raise ParseIssue("ambiguous", "conflicting_times", "时长与起止时间冲突，请确认。")
    first = clocks[0]
    if len(clocks) == 2:
        gap = text[first.span.end:clocks[1].span.start]
        connector = re.match(rf"\s*(?:{_RANGE})", gap)
        inline = _INLINE_RANGE.fullmatch(gap) if not connector else None
        if not (connector or inline):
            raise ParseIssue("unsupported", "multiple_events", "检测到多个独立时间，请分开录入或用“到”连接。")
        left, right = inline.span("connector") if inline else connector.span()
        parts.append(Span(first.span.end + left, first.span.end + right))
    first_period = first.period
    if not first_period and dates and dates[0].group() in {"今晚", "明晚"}:
        first_period = "晚上"
    soon_before_clock = soon is not None and soon.end() <= first.span.start and (
        not re.search(r"[。！？；;]", text[soon.end():first.span.start])
        and first.span.start - soon.end() <= 16
    )
    if soon_before_clock:
        markers.append(_span(soon))
    if (soon_before_clock and start_day == anchor and not first.numeric and not first_period
            and 1 <= first.hour <= 12):
        start = _nearest_clock(first, reference, zone, bool(dates))
        start_day, first_hour = start.date(), start.hour
        first_period = "下午" if first_hour >= 12 else "上午"
        warnings.append(Issue("nearest_clock", "按最近尚未到的时刻理解，请核对。"))
    else:
        first_hour = _hour(first, config, first_period)
        if first_hour == 24:
            raise ParseIssue("rejected", "invalid_clock", "24:00 只能用于结束边界。")
        start = _wall(start_day, first_hour, first.minute, first.second, zone)
    inferred = False
    if len(clocks) == 2:
        second = clocks[1]
        relative_end = _NEXT_DAY.search(text, first.span.end, second.span.start)
        if relative_end:
            parts.append(_span(relative_end))
        if len(dates) == 2 and not (dates[0].end() <= first.span.start and
                                   first.span.end <= dates[1].start() < second.span.start):
            raise ParseIssue("ambiguous", "conflicting_times", "请分别注明两个时刻对应的日期。")
        last_day = (_day(dates[1], reference, start_day) if len(dates) == 2 else
                    start_day + timedelta(days=1) if relative_end else start_day)
        last_hour = _hour(second, config, first_period if not relative_end and len(dates) < 2 else None)
        if (config.allow_noon_rollover and last_day == start_day and first.period in {"上午", "早上", "早晨"}
                and first_hour == 11 and not second.period and not second.numeric and 1 <= last_hour <= 3):
            last_hour += 12
            warnings.append(Issue("noon_rollover", "按跨中午处理，结束时间使用下午时刻。"))
        if (last_day == start_day and len(dates) < 2 and not relative_end and second.period == "凌晨"
                and first_hour >= 18 and last_hour <= 6):
            last_day += timedelta(days=1)
        end = _wall(last_day, last_hour, second.minute, second.second, zone)
    elif duration:
        amount = _duration(*duration[0].groups())
        parts.append(_span(duration[0]))
        end = _add_delta(start, amount)
        after_clock = re.match(r"\s*开始", text[first.span.end:])
        if after_clock:
            markers.append(Span(first.span.end, first.span.end + after_clock.end()))
    else:
        inferred = True
        end = _add_delta(start, config.default_duration)
        warnings.append(Issue("end_inferred", "结束时间按默认时长推导。"))
    return _finish(start, end, False, inferred, _merge(parts, text, len(dates) == 2), tuple(markers), warnings)


def _finish(start, end, all_day, inferred, spans, cleanup, warnings) -> TimeResult:
    elapsed = end.astimezone(timezone.utc) - start.astimezone(timezone.utc)
    if elapsed <= timedelta(0):
        raise ParseIssue("rejected", "end_not_after_start", "结束时间必须晚于开始时间，请核对是否跨日。")
    if (end.date() - start.date() > timedelta(days=31) if all_day else elapsed > timedelta(days=31)):
        raise ParseIssue("rejected", "range_too_long", "单条日程最多支持 31 天。")
    return TimeResult(start, end, all_day, inferred, spans, cleanup, tuple(warnings))
