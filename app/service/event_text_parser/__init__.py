"""Parse natural-language text into an editable schedule draft."""
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app.controller.schema.event_interpret_dto import EventInterpretRequest, EventInterpretResponse
from app.core.config import Settings
from app.core.performance import measure_phase
from app.service.event_text_parser.glm import GlmEventParser


class EventInterpretService:
    """Select the configured parser and keep the mobile response contract stable."""

    def __init__(self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self.transport = transport

    async def interpret(self, request: EventInterpretRequest) -> EventInterpretResponse:
        """Return one validated draft without writing to the calendar."""
        zone = ZoneInfo(request.timezone)
        now = self._effective_now(request, zone)
        if self.settings.event_text_parser_engine == "rules":
            from app.service.event_text_parser.rules import RuleEventParser

            with measure_phase("event_rules"):
                return EventInterpretResponse(engine="rules", draft=RuleEventParser().parse(request, now, zone))
        with measure_phase("event_llm"):
            draft = await GlmEventParser(self.settings, transport=self.transport).parse(request, now, zone)
        return EventInterpretResponse(engine="llm", draft=draft)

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
