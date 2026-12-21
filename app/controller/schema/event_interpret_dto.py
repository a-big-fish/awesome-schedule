"""Validated natural-language schedule drafts shared by the mobile parser."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.model.personal_event import REMINDER_OFFSETS_MINUTES, PersonalEventType, ReferenceLink, is_full_day_range


class EventInterpretRequest(BaseModel):
    """A short Chinese instruction plus the caller's display context."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=500)
    timezone: str = "Asia/Shanghai"
    now: datetime | None = None
    workday_start: str = Field(default="08:00", pattern=r"^\d{2}:\d{2}$")
    workday_end: str = Field(default="18:00", pattern=r"^\d{2}:\d{2}$")
    custom_locations: list[str] = Field(default_factory=list, max_length=20)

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
        if any(not name.strip() or len(name) > 65 for name in self.custom_locations):
            raise ValueError("自定义地点长度须为 1 至 65 字符")
        return self


class EventDraft(BaseModel):
    """One parsed event, before the client shows its confirmation form."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    event_type: PersonalEventType = "personal"
    start_at: datetime | None = None
    end_at: datetime | None = None
    date_only: bool = False
    all_day: bool = False
    timezone: str = "Asia/Shanghai"
    workday_only: bool = True
    skip_weekends: bool = False
    location_text: str | None = Field(default=None, max_length=200)
    location_url: HttpUrl | None = None
    position: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=20000)
    priority: int = Field(default=10, ge=1, le=20)
    reminder_offsets_minutes: list[int] = Field(default_factory=lambda: [0], max_length=len(REMINDER_OFFSETS_MINUTES))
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
            zone = ZoneInfo(self.timezone)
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
            too_long = ((self.end_at.astimezone(zone).date() - self.start_at.astimezone(zone).date()).days > 31
                        if self.all_day else (self.end_at - self.start_at).total_seconds() > 31 * 24 * 3600)
            if too_long:
                raise ValueError("单次日程不能超过 31 天")
        if self.all_day and (not self.start_at or not self.end_at or self.date_only or self.workday_only
                             or self.skip_weekends or not is_full_day_range(self.start_at, self.end_at, zone)):
            raise ValueError("全天日程必须以所选时区的本地零点为边界")
        if len(set(self.repeat_weekdays)) != len(self.repeat_weekdays):
            raise ValueError("重复星期不能重复")
        if any(day < 0 or day > 6 for day in self.repeat_weekdays):
            raise ValueError("重复星期必须在 0 到 6 之间")
        if self.repeat_weekdays and self.start_at and self.end_at:
            if self.start_at.astimezone(zone).date() != self.end_at.astimezone(zone).date():
                raise ValueError("重复任务必须使用单日内的起止时间")
        if any(offset not in REMINDER_OFFSETS_MINUTES for offset in self.reminder_offsets_minutes):
            raise ValueError("提醒只支持 10 分钟、1 小时或 1 天")
        if self.date_only and self.start_at is None:
            raise ValueError("仅日期模式需要开始日期")
        return self


class EventInterpretResponse(BaseModel):
    """Parser result; never an authoritative event write."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    engine: Literal["rules", "llm"]
    fallback_reason: Literal["busy", "rate_limited", "timeout", "unavailable", "invalid_result"] | None = None
    status: Literal["success"] = "success"
    draft: EventDraft
