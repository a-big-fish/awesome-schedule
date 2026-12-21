"""Parse natural-language text into an editable schedule draft."""
import asyncio
import re
from datetime import datetime, time, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo

import httpx

from app.controller.schema.event_interpret_dto import EventDraft, EventInterpretRequest, EventInterpretResponse
from app.core.config import Settings
from app.core.performance import measure_phase, request_timings
from app.service.event_text_parser.glm import EventTextParserError, GlmEventParser
from app.service.event_text_parser.glm_slot import try_glm_slot
from app.service.event_text_parser.reminders import reminder_request
from app.service.schedule_nlp import Config, Result, parse


_KINDS = (
    ("interview", re.compile("面试|面谈")), ("exam", re.compile("笔试|考试")),
    ("course", re.compile("上课|课程|培训")), ("recruiting", re.compile("招聘|宣讲")),
    ("meeting", re.compile("开.*会|会议|周会|例会|评审|讨论")),
)


class LocalScheduleError(EventTextParserError):
    """A structured local rejection the user can correct in the editor."""

    def __init__(self, result: Result):
        super().__init__(422, result.errors[0].message)
        self.result = result


class EventInterpretService:
    """Select the configured parser and keep the mobile response contract stable."""

    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self.transport = transport

    async def interpret(self, request: EventInterpretRequest, *, use_shared_glm: bool = True) -> EventInterpretResponse:
        """Return one validated draft without writing to the calendar."""
        zone = ZoneInfo(request.timezone)
        now = self._effective_now(request, zone)
        if self.settings.event_text_parser_engine == "legacy":
            from app.service.event_text_parser.rules import RuleEventParser

            with measure_phase("event_rules"):
                return EventInterpretResponse(engine="rules", draft=RuleEventParser().parse(request, now, zone))
        config = Config(default_duration=timedelta(minutes=self.settings.event_default_duration_minutes),
                        clock_policy=self.settings.event_clock_policy,
                        workday_start=time.fromisoformat(request.workday_start),
                        workday_end=time.fromisoformat(request.workday_end))
        timings = request_timings.get()
        parser_text, reminders = reminder_request(request.text)
        with measure_phase("event_rules"):
            result = await asyncio.to_thread(parse, parser_text, now, request.timezone,
                                             request.custom_locations, config)
        if result.status != "success":
            raise LocalScheduleError(result)
        local = self._draft(result, request).model_copy(update={"reminder_offsets_minutes": reminders})
        if not use_shared_glm or self.settings.event_text_parser_engine != "glm":
            return EventInterpretResponse(engine="rules", draft=local)
        fallback = "unavailable"
        if self.settings.glm_4_7_flash_key.get_secret_value():
            slot_started = perf_counter()
            with try_glm_slot() as acquired:
                if timings is not None:
                    timings.add("event_glm_slot", (perf_counter() - slot_started) * 1000,
                                status=200 if acquired else 429)
                if not acquired:
                    fallback = "busy"
                else:
                    try:
                        with measure_phase("event_llm"):
                            model = await asyncio.wait_for(
                                GlmEventParser(self.settings, transport=self.transport).parse(request, now, zone),
                                timeout=self.settings.glm_fast_timeout_seconds,
                            )
                        if self._matches_local(model, local):
                            enriched = local.model_copy(update={"event_type": model.event_type,
                                                                "note": model.note, "position": model.position})
                            return EventInterpretResponse(engine="llm", draft=enriched)
                        fallback = "invalid_result"
                        if timings is not None:
                            timings.set_status("event_llm", 422)
                    except EventTextParserError as error:
                        fallback = error.reason
                        if timings is not None:
                            upstream_status = 429 if error.reason == "rate_limited" else error.status_code
                            timings.set_status("event_llm", upstream_status)
                    except asyncio.TimeoutError:
                        fallback = "timeout"
                        if timings is not None:
                            timings.set_status("event_llm", 408)
        with measure_phase("event_llm_fallback"):
            return EventInterpretResponse(engine="rules", draft=local, fallback_reason=fallback)

    @staticmethod
    def _draft(result: Result, request: EventInterpretRequest) -> EventDraft:
        data = result.data
        assert data is not None
        event_type = next((kind for kind, pattern in _KINDS if pattern.search(data.title)), "personal")
        return EventDraft(
            title=data.title, event_type=event_type, start_at=data.start_time, end_at=data.end_time,
            location_text=data.location, all_day=data.all_day, workday_only=False, timezone=request.timezone,
            source_text=request.text, confidence=0.7,
            assumptions=[issue.message for issue in result.warnings],
            warnings=[f"转写纠正：{item.original} → {item.replacement}" for item in result.corrections][:10],
        )

    @staticmethod
    def _matches_local(model: EventDraft, local: EventDraft) -> bool:
        def compact(value: str | None) -> str:
            return re.sub(r"\s+", "", value or "")

        return (model.start_at == local.start_at and model.end_at == local.end_at
                and model.all_day == local.all_day and not model.missing_fields
                and compact(model.title) == compact(local.title)
                and compact(model.location_text) == compact(local.location_text))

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
