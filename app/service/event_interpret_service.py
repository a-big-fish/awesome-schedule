"""Turn a short Chinese instruction into a validated schedule draft.

The deterministic parser is the fallback and the default. An optional model
provider may improve wording, but its output must pass the same Pydantic model;
it never writes an event directly.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import date, datetime, time, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

from app.core.performance import measure_phase, request_timings

from app.controller.schema.event_interpret_dto import (
    EventDraft, EventInterpretRequest, EventInterpretResponse,
)
from app.model.ai_interview import AIInterviewMessage
from app.service.ai_providers.base import AIInterviewProvider

_WEEKDAYS = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_PERIODS = ("上午", "早上", "早晨", "凌晨", "中午", "下午", "傍晚", "晚上", "夜里", "今晚", "明晚")
_PM_PERIODS = {"下午", "傍晚", "晚上", "夜里", "今晚", "明晚"}

_DATE_PATTERNS = (
    re.compile(r"\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*[日号]?"),
    re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*[日号]?"),
    re.compile(r"(?<!\d)\d{1,2}\s*/\s*\d{1,2}(?!\d)"),
    re.compile(r"(?:大后天|后天|明天|明日|今天|今日|明晚|今晚)"),
    re.compile(r"(?:这|本|下)?\s*(?:周|星期|礼拜)\s*[一二三四五六日天]"),
    re.compile(r"(?:\d+|[一二三四五六七八九十两]+)\s*天\s*后"),
)
_TIME_RE = re.compile(
    r"(?:(上午|早上|早晨|凌晨|中午|下午|傍晚|晚上|夜里|今晚|明晚)\s*)?"
    r"(\d{1,2}|[一二三四五六七八九十两]{1,3})\s*(?:点|时)\s*"
    r"(?:(半)|([零〇一二三四五六七八九十两]{1,3}|\d{1,2})\s*分?)?"
)
_COLON_RE = re.compile(
    r"(?:(上午|早上|早晨|凌晨|中午|下午|傍晚|晚上|夜里|今晚|明晚)\s*)?"
    r"(?<!\d)(\d{1,2})\s*[:：]\s*(\d{2})(?!\d)"
)
_RANGE_TIME_RE = re.compile(
    r"(?:(上午|早上|早晨|凌晨|中午|下午|傍晚|晚上|夜里|今晚|明晚)\s*)?"
    r"(\d{1,2}|[一二三四五六七八九十两]{1,3})\s*(?:点|时)?\s*(到|至|[-—~～])\s*"
    r"(?:(上午|早上|早晨|凌晨|中午|下午|傍晚|晚上|夜里|今晚|明晚)\s*)?"
    r"(\d{1,2}|[一二三四五六七八九十两]{1,3})\s*(?:点|时)"
)
_REMINDER_RE = re.compile(r"提前\s*(半\s*小时|(\d+)\s*(分钟|分|小时|钟头|天))")
_LOCATION_RE = re.compile(r"(?:地点|地址|位于|(?<![现正])在)\s*[:：]?\s*([^，,。；;\n]+)")
_REPEAT_RE = re.compile(r"每\s*(?:周|星期|礼拜)\s*([一二三四五六日天])")
_RANGE_RE = re.compile(r"到|至|[-—~～]")
_NEXT_DAY_RE = re.compile(r"次日|第二天|隔天")
_REVISION_RE = re.compile(r"改(?:到|成|为)|推迟到|提前到|不对|说错|不是.{0,24}是")


def _number(token: str) -> int:
    token = token.strip().replace("两", "二")
    if not token:
        return 1
    if token.isdigit():
        return int(token)
    if "十" in token:
        tens, _, ones = token.partition("十")
        tens_value = _CN_DIGITS.get(tens, 1) if tens else 1
        ones_value = _CN_DIGITS.get(ones, 0) if ones else 0
        return tens_value * 10 + ones_value
    value = 0
    for char in token:
        value = value * 10 + _CN_DIGITS.get(char, 0)
    return value


def _expand_time_ranges(text: str) -> str:
    """Restore a spoken range's omitted 点 without assigning either endpoint a period."""
    def replace(match: re.Match) -> str:
        first_period, first, separator, second_period, second = match.groups()
        return f"{first_period or ''}{first}点{separator}{second_period or ''}{second}点"

    return _RANGE_TIME_RE.sub(replace, text)


def _next_weekday(today: date, weekday: int) -> date:
    return today + timedelta(days=(weekday - today.weekday()) % 7)


def _parse_date(text: str, today: date) -> tuple[date | None, list[str]]:
    """Return the resolved date and every matched date phrase."""
    matched: list[str] = []
    for pattern in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            raw = match.group(0).strip()
            if raw in matched:
                continue
            try:
                if re.fullmatch(r"\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*[日号]?", raw):
                    numbers = re.findall(r"\d+", raw)
                    value = date(int(numbers[0]), int(numbers[1]), int(numbers[2]))
                elif re.fullmatch(r"\d{1,2}\s*月\s*\d{1,2}\s*[日号]?", raw):
                    numbers = re.findall(r"\d+", raw)
                    value = date(today.year, int(numbers[0]), int(numbers[1]))
                    if value < today:
                        value = value.replace(year=today.year + 1)
                elif re.fullmatch(r"\d{1,2}\s*/\s*\d{1,2}", raw):
                    month, day = (int(part) for part in raw.split("/"))
                    value = date(today.year, month, day)
                    if value < today:
                        value = value.replace(year=today.year + 1)
                elif raw in {"今天", "今日"}:
                    value = today
                elif raw in {"明天", "明日", "明晚"}:
                    value = today + timedelta(days=1)
                elif raw == "今晚":
                    value = today
                elif raw == "后天":
                    value = today + timedelta(days=2)
                elif raw == "大后天":
                    value = today + timedelta(days=3)
                elif raw.endswith("天后"):
                    value = today + timedelta(days=_number(raw[:-2]))
                else:
                    weekday = _WEEKDAYS[raw[-1]]
                    prefix = raw[:1]
                    if prefix == "下":
                        monday = today - timedelta(days=today.weekday()) + timedelta(days=7)
                        value = monday + timedelta(days=weekday)
                    elif prefix in {"这", "本"}:
                        monday = today - timedelta(days=today.weekday())
                        value = monday + timedelta(days=weekday)
                    else:
                        value = _next_weekday(today, weekday)
            except (ValueError, OverflowError):
                continue
            matched.append(raw)
            return value, matched
    return None, matched


def _parse_times(text: str) -> list[tuple[int, int, int, str]]:
    """Return (start_index, end_index, minutes, raw) for each time expression."""
    found: list[tuple[int, int, int, str]] = []
    for match in _COLON_RE.finditer(text):
        period, hour, minute = match.group(1), int(match.group(2)), int(match.group(3))
        found.append((match.start(), match.end(), _clock_minutes(period, hour, minute), match.group(0)))
    for match in _TIME_RE.finditer(text):
        period = match.group(1)
        hour = _number(match.group(2))
        minute = 30 if match.group(3) else _number(match.group(4)) if match.group(4) else 0
        found.append((match.start(), match.end(), _clock_minutes(period, hour, minute), match.group(0)))
    found.sort(key=lambda item: item[0])
    deduped: list[tuple[int, int, int, str]] = []
    for item in found:
        if deduped and item[0] < deduped[-1][1]:
            continue
        deduped.append(item)
    return deduped


def _clock_minutes(period: str | None, hour: int, minute: int) -> int:
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return -1
    if period in _PM_PERIODS and hour < 12:
        hour += 12
    elif period == "中午" and hour < 12:
        hour += 12
    elif period == "凌晨" and hour == 12:
        hour = 0
    return hour * 60 + minute


def _infer_type(text: str) -> str:
    if re.search(r"面试|面谈", text):
        return "interview"
    if re.search(r"笔试|考试", text):
        return "exam"
    if re.search(r"开\s*(?:一?个|一场|一次)?\s*会|会议|例会|周会|评审", text):
        return "meeting"
    if re.search(r"上课|课程|培训", text):
        return "course"
    if re.search(r"招聘|宣讲", text):
        return "recruiting"
    return "personal"


def _infer_priority(text: str) -> int:
    if re.search(r"紧急|重要|高优", text):
        return 18
    if re.search(r"不急|低优", text):
        return 1
    return 10


class EventInterpretService:
    """Rule-first parser with an optional, strictly validated model assist."""

    def __init__(self, timezone: str = "Asia/Shanghai") -> None:
        self.timezone = timezone

    async def interpret(self, request: EventInterpretRequest,
                        provider: AIInterviewProvider | None = None) -> EventInterpretResponse:
        zone = ZoneInfo(request.timezone)
        now = self._effective_now(request, zone)
        with measure_phase("event_rules"):
            fallback = EventInterpretResponse(engine="rules", draft=self._rules(request, now, zone))
        if provider is None or provider.name == "static":
            return fallback
        # A complete, high-confidence rule parse is the fast path; only ambiguous
        # text should pay for a model round-trip.
        if fallback.draft.confidence >= 0.9 and not fallback.draft.missing_fields:
            return fallback
        started = perf_counter()
        try:
            draft = await asyncio.wait_for(self._model_draft(request, provider, now, zone), timeout=4)
            draft = self._review_model_times(draft, fallback.draft, request, zone)
            result, metric = EventInterpretResponse(engine="llm", draft=draft), "event_llm"
        except Exception:
            result, metric = fallback, "event_llm_fallback"
        if timings := request_timings.get():
            timings.add(metric, (perf_counter() - started) * 1000)
        return result

    @staticmethod
    def _review_model_times(draft: EventDraft, rules: EventDraft,
                            request: EventInterpretRequest, zone: ZoneInfo) -> EventDraft:
        # The model can suggest wording and time choices, but a guessed date must
        # not silently turn a vague end time into an overnight event.
        if draft.timezone != request.timezone:
            raise ValueError("model changed the requested timezone")
        pending = list(draft.missing_fields)
        warnings = list(draft.warnings)
        start_at, end_at, date_only = draft.start_at, draft.end_at, draft.date_only
        has_clock = any(clock[2] >= 0 for clock in _parse_times(request.text))
        if not has_clock:
            # Keep the stated date and provisional workday boundaries, if any.
            start_at, end_at, date_only = rules.start_at, rules.end_at, rules.date_only
            if "time" not in pending:
                pending.insert(0, "time")
            warnings.extend(message for message in rules.assumptions if message not in warnings)
        if draft.start_at is not None and draft.end_at is not None:
            start_day, end_day = (value.astimezone(zone).date()
                                  for value in (draft.start_at, draft.end_at))
            if (rules.start_at is not None and "date" not in rules.missing_fields
                    and not _REVISION_RE.search(request.text) and start_day != rules.start_at.date()
                    and has_clock):
                raise ValueError("model changed an explicit date")
            if ("end_at" in rules.missing_fields and "time" not in rules.missing_fields
                    and rules.start_at != draft.start_at):
                raise ValueError("model changed a confirmed start time")
            verified_overnight = (rules.start_at is not None and rules.end_at is not None
                                  and rules.start_at.date() != rules.end_at.date()
                                  and rules.start_at.date() == start_day and rules.end_at.date() == end_day)
            if start_day != end_day and not verified_overnight:
                raise ValueError("model proposed an unverified overnight event")
        if start_at is None and rules.start_at is not None:
            start_at, end_at, date_only = rules.start_at, rules.end_at, rules.date_only
            if "time" in rules.missing_fields and "time" not in pending:
                pending.insert(0, "time")
        for field in ("date", "end_at"):
            if field in rules.missing_fields and field not in pending:
                pending.insert(0, field)
        if "end_at" in rules.missing_fields and "结束时间不明确，请确认结束时间" not in warnings:
            warnings.insert(0, "结束时间不明确，请确认结束时间")
        return EventDraft.model_validate({
            **draft.model_dump(), "source_text": request.text,
            "start_at": start_at, "end_at": end_at, "date_only": date_only,
            "missing_fields": pending[:10], "warnings": warnings[:10],
        })

    @staticmethod
    def _effective_now(request: EventInterpretRequest, zone: ZoneInfo) -> datetime:
        server_now = datetime.now(zone).replace(second=0, microsecond=0)
        if request.now is None:
            return server_now
        candidate = request.now if request.now.tzinfo else request.now.replace(tzinfo=zone)
        candidate = candidate.astimezone(zone)
        if abs((candidate - server_now).total_seconds()) <= 300:
            return candidate.replace(second=0, microsecond=0)
        return server_now

    def _rules(self, request: EventInterpretRequest, now: datetime, zone: ZoneInfo) -> EventDraft:
        text = _expand_time_ranges(request.text.strip())
        today = now.date()
        times = _parse_times(text)
        gap = text[times[0][1]:times[1][0]] if len(times) >= 2 else ""
        is_range = bool(_RANGE_RE.search(gap))
        stated_end_day, end_phrases = _parse_date(gap, today) if is_range else (None, [])
        relative_end = is_range and bool(_NEXT_DAY_RE.search(gap))
        date_source = text[:times[0][1]] if stated_end_day or relative_end else text
        parsed_date, date_phrases = _parse_date(date_source, today)
        date_phrases.extend(end_phrases)
        if relative_end:
            date_phrases.extend(_NEXT_DAY_RE.findall(gap))
        type_value = _infer_type(text)
        priority = _infer_priority(text)
        assumptions: list[str] = []
        warnings: list[str] = []
        missing: list[str] = []

        location_text = None
        location_match = _LOCATION_RE.search(text)
        if location_match:
            candidate = location_match.group(1)
            candidate = re.split(
                r"(?:需要|要|准备|安排|举行|进行|开(?!会)|开会|面试|面谈|笔试|上课|培训|招聘)",
                candidate)[0]
            location_text = candidate.strip(" ，,。；;：:")
            if not location_text:
                location_text = None
        if not location_text:
            for token in ("线上", "线下", "远程"):
                if token in text:
                    location_text = token
                    break

        reminder_offsets: list[int] = []
        reminder_match = _REMINDER_RE.search(text)
        if reminder_match:
            raw = reminder_match.group(1).replace(" ", "")
            if raw == "半小时":
                minutes = 30
            else:
                amount = int(reminder_match.group(2))
                unit = reminder_match.group(3)
                minutes = amount * 1440 if unit == "天" else amount * 60 if unit in {"小时", "钟头"} else amount
            reminder = 10 if minutes <= 10 else 60 if minutes <= 60 else 1440
            reminder_offsets = [reminder]
            if reminder != minutes:
                warnings.append("提醒仅支持提前 10 分钟、1 小时或 1 天，已按最接近的选项处理")

        repeat_days: list[int] = []
        repeat_match = _REPEAT_RE.search(text)
        if repeat_match:
            repeat_days = [_WEEKDAYS[repeat_match.group(1)]]
            if parsed_date is None:
                parsed_date = _next_weekday(today, repeat_days[0])
                date_phrases.append(repeat_match.group(0))

        start_at: datetime | None = None
        end_at: datetime | None = None
        date_only = False
        if parsed_date is None and times:
            # A time without a date is a common voice phrase ("下午四点要开会").
            # Default to today, but keep it flagged so the confirmation card asks
            # the user to verify both date and time before saving.
            parsed_date = today
            missing.append("date")
            warnings.append("未说明日期，已暂按今天处理；请确认日期以及时间")
        if parsed_date is None:
            missing.append("date")
        elif not times:
            missing.append("time")
            date_only = True
            start_at = datetime.combine(parsed_date, self._work_time(request.workday_start), tzinfo=zone)
            end_at = datetime.combine(parsed_date, self._work_time(request.workday_end), tzinfo=zone)
            assumptions.append("未说明具体时间，暂用账号工作时段")
        elif times[0][2] < 0:
            missing.append("time")
            warnings.append("开始时间无效，请重新选择")
        else:
            first = times[0]
            start_minutes = first[2]
            start_at = datetime.combine(parsed_date, self._minutes_time(start_minutes), tzinfo=zone)
            if len(times) > 2 or (len(times) == 2 and not is_range) or _REVISION_RE.search(text):
                missing.append("time")
                warnings.append("检测到多个时间或改口，请核对起止时间")
            if is_range:
                second = times[1]
                end_minutes = second[2]
                start_period = next((period for period in _PERIODS if first[3].startswith(period)), None)
                end_has_period = second[3].startswith(_PERIODS)
                if (not end_has_period and not (stated_end_day or relative_end)
                        and 0 <= end_minutes < 12 * 60):
                    hour, minute = divmod(end_minutes, 60)
                    end_minutes = _clock_minutes(start_period, hour, minute)
                end_day = stated_end_day or (parsed_date + timedelta(days=1) if relative_end else parsed_date)
                candidate = datetime.combine(end_day, self._minutes_time(end_minutes), tzinfo=zone)
                if end_minutes < 0 or candidate <= start_at or candidate - start_at > timedelta(days=31):
                    missing.append("end_at")
                    warnings.append("结束时间不明确，请确认结束时间")
                else:
                    end_at = candidate
            else:
                end_at = start_at + timedelta(hours=1)
                assumptions.append("未说明结束时间，按开始后 1 小时")
            if repeat_days and end_at is not None and start_at.date() != end_at.date():
                repeat_days = []
                warnings.append("重复任务必须使用单日内的起止时间，已取消重复")
            if start_at < now:
                warnings.append("时间早于当前时间，请确认日期")

        title = self._title(text, date_phrases, times, location_match, reminder_match, repeat_match)
        if not title:
            title = {"interview": "面试", "meeting": "会议", "exam": "笔试",
                     "course": "课程", "recruiting": "招聘活动"}.get(type_value, "新日程")
            if type_value == "personal":
                missing.append("title")
                warnings.append("未能提取标题，请补充")
            else:
                assumptions.append("未提取到明确标题，暂用类型名称")
        title = title[:200]

        confidence = 0.35
        if parsed_date is not None:
            confidence += 0.2
        if times:
            confidence += 0.2
        if title:
            confidence += 0.15
        if type_value != "personal":
            confidence += 0.1
        if "date" in missing:
            confidence -= 0.15
        if "time" in missing:
            confidence -= 0.1
        confidence = round(max(0.05, min(0.95, confidence)), 2)

        return EventDraft(
            title=title,
            event_type=type_value,
            start_at=start_at,
            end_at=end_at,
            date_only=date_only,
            timezone=request.timezone,
            location_text=location_text,
            priority=priority,
            reminder_offsets_minutes=reminder_offsets,
            repeat_weekdays=repeat_days,
            source_text=request.text,
            confidence=confidence,
            assumptions=assumptions[:10],
            missing_fields=missing[:10],
            warnings=warnings[:10],
        )

    @staticmethod
    def _work_time(value: str) -> time:
        hour, minute = value.split(":", 1)
        return time(int(hour), int(minute))

    @staticmethod
    def _minutes_time(minutes: int) -> time:
        minutes %= 24 * 60
        return time(minutes // 60, minutes % 60)

    @staticmethod
    def _title(text: str, date_phrases: list[str], times: list[tuple[int, int, int, str]],
               location_match: re.Match | None, reminder_match: re.Match | None,
               repeat_match: re.Match | None) -> str:
        value = text
        if repeat_match:
            value = value.replace(repeat_match.group(0), " ")
        if reminder_match:
            value = value.replace(reminder_match.group(0), " ")
        for _, _, _, raw in times:
            value = value.replace(raw, " ")
        for phrase in sorted(set(date_phrases), key=len, reverse=True):
            value = value.replace(phrase, " ")
        if location_match:
            value = value.replace(location_match.group(0), " ")
        for token in ("线上", "线下", "远程"):
            value = value.replace(token, " ")
        value = re.sub(r"提醒", " ", value)
        value = re.sub(r"\s*[到至]\s*", " ", value)
        value = re.sub(r"[，,、；;：:]+", " ", value)
        value = re.sub(r"^[\s，,。；;：:、和跟与去在参加安排有个一个]+", "", value)
        value = re.sub(r"^(?:我\s*)?(?:需要|要|准备|安排)\s*(?:开|举行|进行)\s*(?:一场|一个|个)?\s*(?:会|会议)?\s*[。.!！?？]?\s*$", "", value)
        value = re.sub(r"^(?:开|举行|进行)\s*(?:一场|一个)\s*(?:会|会议)\s*[。.!！?？]?\s*$", "", value)
        value = re.sub(r"[\s，,。；;：:、]+$", "", value)
        value = re.sub(r"\s+", " ", value).strip()
        return value

    async def _model_draft(self, request: EventInterpretRequest, provider: AIInterviewProvider,
                           now: datetime, zone: ZoneInfo) -> EventDraft:
        prompt = (
            "你是日程解析器。只输出一个 JSON 对象，不要 Markdown，不要解释。"
            "字段沿用给定结构：title,event_type(start_at/end_at 为 ISO 8601 带时区或 null),"
            "date_only,timezone,location_text,position,note,priority(1-20),"
            "reminder_offsets_minutes(仅 10/60/1440),repeat_weekdays(0-6),"
            "source_text,confidence(0-1),assumptions,missing_fields,warnings。"
            f"当前时间 {now.isoformat()}，时区 {request.timezone}，"
            f"工作时段 {request.workday_start}-{request.workday_end}。"
            "缺少日期或时间时把 start_at/end_at 设为 null，并写入 missing_fields；不确定的标题、地点、结束时间不要猜，留 null 或空字符串，不要用工作时段或当前时间兜底。"
        )
        messages = [AIInterviewMessage(role="system", content=prompt),
                    AIInterviewMessage(role="user", content=request.text)]
        chunks: list[str] = []
        async for chunk in provider.stream(messages):
            chunks.append(chunk)
            if sum(len(part) for part in chunks) > 8000:
                raise ValueError("model output too long")
        raw = "".join(chunks).strip()
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("model did not return JSON")
        payload = json.loads(raw[start:end + 1])
        payload.setdefault("source_text", request.text)
        payload.setdefault("confidence", 0.7)
        payload.setdefault("timezone", request.timezone)
        draft = EventDraft.model_validate(payload)
        return draft
