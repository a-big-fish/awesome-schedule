"""Validated natural-language schedule drafts shared by the mobile parser."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.model.personal_event import PersonalEventType, ReferenceLink

_ALLOWED_REMINDERS = {10, 60, 1440}


class EventInterpretRequest(BaseModel):
    """A short Chinese instruction plus the caller's display context."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=500)
    timezone: str = "Asia/Shanghai"
    now: datetime | None = None
    workday_start: str = Field(default="08:00", pattern=r"^\d{2}:\d{2}$")
    workday_end: str = Field(default="18:00", pattern=r"^\d{2}:\d{2}$")

    @model_validator(mode="after")
    def validate_context(self):
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("请提供有效时区") from exc
        for value in (self.workday_start, self.workday_end):
            hour, minute = (int(part) for part in value.split(":", 1))
            if hour > 23 or minute > 59:
                raise ValueError("工作时段必须是有效时间")
        if self.workday_start >= self.workday_end:
            raise ValueError("工作时段结束必须晚于开始")
        return self


class EventDraft(BaseModel):
    """One parsed event, before the client shows its confirmation form."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    event_type: PersonalEventType = "personal"
    start_at: datetime | None = None
    end_at: datetime | None = None
    date_only: bool = False
    timezone: str = "Asia/Shanghai"
    workday_only: bool = True
    skip_weekends: bool = False
    location_text: str | None = Field(default=None, max_length=200)
    location_url: HttpUrl | None = None
    position: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=20000)
    priority: int = Field(default=10, ge=1, le=20)
    reminder_offsets_minutes: list[int] = Field(default_factory=list, max_length=3)
    repeat_weekdays: list[int] = Field(default_factory=list, max_length=7)
    reference_links: list[ReferenceLink] = Field(default_factory=list, max_length=20)
    source_text: str = Field(min_length=1, max_length=500)
    confidence: float = Field(ge=0, le=1)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    missing_fields: list[str] = Field(default_factory=list, max_length=10)
    warnings: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def validate_draft(self):
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("请提供有效时区") from exc
        if self.end_at is not None and self.start_at is None:
            raise ValueError("结束时间需要开始时间")
        if self.start_at is not None and self.end_at is None and "end_at" not in self.missing_fields:
            raise ValueError("未确定的结束时间需要标记待确认")
        if self.start_at is not None and self.start_at.utcoffset() is None:
            raise ValueError("开始时间必须带时区")
        if self.start_at is not None and self.end_at is not None:
            if self.start_at.tzinfo is None or self.end_at.tzinfo is None:
                raise ValueError("开始和结束时间必须带时区")
            if self.end_at <= self.start_at:
                raise ValueError("结束时间必须晚于开始时间")
            if (self.end_at - self.start_at).total_seconds() > 31 * 24 * 3600:
                raise ValueError("单次日程不能超过 31 天")
        if len(set(self.repeat_weekdays)) != len(self.repeat_weekdays):
            raise ValueError("重复星期不能重复")
        if any(day < 0 or day > 6 for day in self.repeat_weekdays):
            raise ValueError("重复星期必须在 0 到 6 之间")
        if self.repeat_weekdays and self.start_at and self.end_at:
            if self.start_at.date() != self.end_at.date():
                raise ValueError("重复任务必须使用单日内的起止时间")
        if any(offset not in _ALLOWED_REMINDERS for offset in self.reminder_offsets_minutes):
            raise ValueError("提醒只支持 10 分钟、1 小时或 1 天")
        if self.date_only and self.start_at is None:
            raise ValueError("仅日期模式需要开始日期")
        return self


class EventInterpretResponse(BaseModel):
    """Parser result; never an authoritative event write."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    engine: Literal["rules", "llm"]
    draft: EventDraft
