from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from uuid import uuid5, NAMESPACE_URL

from app.core.exceptions import PersonalEventConflictWarning
from app.core.performance import timed_phase
from app.mapper.base_my_resume_mapper import BaseMyResumeMapper
from app.mapper.base_personal_event_mapper import BasePersonalEventMapper
from app.model.meeting_entry import MeetingEntry
from app.model.personal_event import DEFAULT_EVENT_PRIORITY, PersonalEvent, PersonalEventPriority, PersonalEventType, is_full_day_range
from app.shared.invitation_parser import InvitationParser


def _localize(value: datetime, timezone_name: str) -> datetime:
    return value.replace(tzinfo=ZoneInfo(timezone_name)) if value.tzinfo is None else value


class PersonalScheduleService:
    """Own the job seeker's events without candidate-oriented enterprise fields."""

    def __init__(
        self,
        mapper: BasePersonalEventMapper,
        profile_mapper: BaseMyResumeMapper,
        parser: InvitationParser | None = None,
        owner_id: str = "local",
    ) -> None:
        self.mapper = mapper
        self.profile_mapper = profile_mapper
        self.parser = parser or InvitationParser()
        self.owner_id = owner_id

    @property
    def profile_id(self) -> str:
        return "default" if self.owner_id == "local" else self.owner_id

    def list_events(self) -> list[PersonalEvent]:
        return self.mapper.list_all(self.owner_id)

    def daily_stats(self, days: int = 30) -> dict:
        """Aggregate per-day task counts in Asia/Shanghai for the last ``days`` days."""
        if not 1 <= days <= 90:
            raise ValueError("统计天数必须在 1 到 90 之间")
        zone = ZoneInfo("Asia/Shanghai")
        today = datetime.now(zone).date()
        start = today - timedelta(days=days - 1)
        buckets = {
            start + timedelta(days=offset): {"completed": 0, "unfinished": 0, "expired": 0, "created": 0}
            for offset in range(days)
        }

        def bump(day: date, key: str) -> None:
            bucket = buckets.get(day)
            if bucket is not None:
                bucket[key] += 1

        for event in self.list_events():
            bump(event.created_at.astimezone(zone).date(), "created")
            if event.expired_unfinished_at is not None:
                bump(event.expired_unfinished_at.astimezone(zone).date(), "expired")
            if event.repeat_weekdays:
                # A completion is a historical fact, so soft-deleted series keep counting it.
                for key in event.repeat_completions:
                    try:
                        bump(date.fromisoformat(key), "completed")
                    except ValueError:
                        continue
                if event.cancelled_at or event.expired_unfinished_at or event.deleted_at:
                    continue
                first = event.start_at.astimezone(ZoneInfo(event.timezone)).date()
                closed_on = event.repeat_closed_on
                for day in buckets:
                    if day < first or day.weekday() not in event.repeat_weekdays:
                        continue
                    if closed_on and day.isoformat() >= closed_on:
                        continue
                    if day.isoformat() in event.repeat_completions:
                        continue
                    bump(day, "unfinished")
                continue
            if event.completed_at is not None:
                bump(event.completed_at.astimezone(zone).date(), "completed")
            if (event.completed_at is None and event.cancelled_at is None
                    and event.expired_unfinished_at is None and event.deleted_at is None):
                bump(event.end_at.astimezone(zone).date(), "unfinished")

        rows = [{"date": day.isoformat(), **buckets[day]} for day in sorted(buckets)]
        totals = {key: sum(row[key] for row in rows)
                  for key in ("completed", "unfinished", "expired", "created")}
        return {
            "timezone": "Asia/Shanghai",
            "range": {"days": days, "start": start.isoformat(), "end": today.isoformat()},
            "days": rows,
            "totals": totals,
        }

    @timed_phase("interview_options")
    def list_interview_options(self) -> list[dict]:
        """Load the small projection used by interview-note association forms."""
        options = self.mapper.list_interview_options(self.owner_id)
        return [{**option, "start_at": option["start_at"].astimezone(ZoneInfo("Asia/Shanghai"))}
                for option in options]

    def get_event(self, event_id: str) -> PersonalEvent | None:
        if "~" in event_id:
            parent_id, day_text = event_id.rsplit("~", 1)
            parent = self.mapper.find_by_id(parent_id, self.owner_id)
            try:
                day = date.fromisoformat(day_text)
            except ValueError:
                return None
            return self.repeat_occurrence(parent, day) if parent else None
        return self.mapper.find_by_id(event_id, self.owner_id)

    @staticmethod
    def repeat_occurrence(event: PersonalEvent, day: date) -> PersonalEvent | None:
        zone = ZoneInfo(event.timezone)
        start, end = event.start_at.astimezone(zone), event.end_at.astimezone(zone)
        if not PersonalScheduleService._repeats_on(event, day, start.date()):
            return None
        now = datetime.now(zone)
        last = min(day, now.date())
        if (last == now.date() and datetime.combine(last, end.time(), zone) >= now
                and last.isoformat() not in event.repeat_completions):
            last -= timedelta(days=1)
        # Count whole weeks arithmetically. Only inspect recorded completions and the
        # current streak, even if this series has been active for years.
        first = start.date()
        weeks, tail = divmod(max(0, (last - first).days + 1), 7)
        weekdays = event.repeat_weekdays
        scheduled = weeks * len(weekdays) + sum((w - first.weekday()) % 7 < tail for w in weekdays)
        completed = 0
        for key in event.repeat_completions:
            try:
                done = date.fromisoformat(key)
            except ValueError:
                continue
            if first <= done <= last and done.isoformat() == key and done.weekday() in weekdays:
                completed += 1
        missed = scheduled - completed
        streak = 0
        cursor = last
        while cursor >= first and streak < completed:
            if cursor.weekday() in weekdays:
                if cursor.isoformat() not in event.repeat_completions:
                    break
                streak += 1
            cursor -= timedelta(days=1)
        return event.model_copy(update={
            "id": f"{event.id}~{day.isoformat()}",
            "start_at": datetime.combine(day, start.time(), zone),
            "end_at": datetime.combine(day, end.time(), zone),
            "completed_at": event.repeat_completions.get(day.isoformat()),
            "completion_note": event.repeat_completion_notes.get(day.isoformat()),
            "repeat_streak": streak, "repeat_missed": missed,
        })

    def close_repeat(self, event_id: str) -> PersonalEvent:
        parent = self.get_event(event_id.split("~", 1)[0])
        if not parent or not parent.repeat_weekdays:
            raise LookupError("重复任务不存在")
        parent.repeat_closed_on = (datetime.now(ZoneInfo(parent.timezone)).date() + timedelta(days=1)).isoformat()
        parent.updated_at = datetime.now(ZoneInfo(parent.timezone))
        return self.mapper.save(parent)

    def conflicting_events(self, proposed: PersonalEvent) -> list[PersonalEvent]:
        return [
            event for event in self.list_events()
            if event.id != proposed.id
            and event.cancelled_at is None
            and event.expired_unfinished_at is None
            and event.deleted_at is None
            and self._overlaps_active_occurrence(proposed, event)
        ]

    @staticmethod
    def _repeats_on(event: PersonalEvent, day: date, first: date) -> bool:
        return (day >= first and day.weekday() in event.repeat_weekdays
                and (not event.repeat_closed_on or day.isoformat() < event.repeat_closed_on))

    def _overlaps_active_occurrence(self, proposed: PersonalEvent, event: PersonalEvent) -> bool:
        # The one-off interval bounds the search regardless of which item was created first.
        if proposed.repeat_weekdays and not event.repeat_weekdays:
            proposed, event = event, proposed
        if not proposed.repeat_weekdays and proposed.completed_at is not None:
            return False
        if not event.repeat_weekdays:
            return event.completed_at is None and self._ranges_overlap(
                proposed, event.start_at, event.end_at, event.skip_weekends,
            )

        zone = ZoneInfo(event.timezone)
        start, end = event.start_at.astimezone(zone), event.end_at.astimezone(zone)
        first = max(start.date(), proposed.start_at.astimezone(zone).date())
        last = proposed.end_at.astimezone(zone).date()

        # Check actual occurrences within the submitted time window without calculating streaks.
        for weekday in event.repeat_weekdays:
            if proposed.skip_weekends and event.timezone == "Asia/Shanghai" and weekday >= 5:
                continue
            offset = (weekday - first.weekday()) % 7
            for days in range(offset, (last - first).days + 1, 7):
                day = first + timedelta(days=days)
                if event.repeat_closed_on and day.isoformat() >= event.repeat_closed_on:
                    break
                if day.isoformat() in event.repeat_completions:
                    continue
                if self._ranges_overlap(proposed, datetime.combine(day, start.time(), zone),
                                        datetime.combine(day, end.time(), zone)):
                    return True
        return False

    @staticmethod
    def _ranges_overlap(proposed: PersonalEvent, start: datetime, end: datetime,
                        skip_weekends: bool = False) -> bool:
        start, end = max(proposed.start_at, start), min(proposed.end_at, end)
        if start >= end:
            return False
        if not proposed.skip_weekends and not skip_weekends:
            return True
        zone = ZoneInfo("Asia/Shanghai")
        start, end = start.astimezone(zone), end.astimezone(zone)
        day = start.date()
        while datetime.combine(day, datetime.min.time(), zone) < end:
            if day.weekday() < 5:
                return True
            if day >= end.date():
                return False
            day += timedelta(days=1)
        return False

    def save_event(self, event: PersonalEvent, confirm_overlap: bool = False) -> PersonalEvent:
        if event.owner_id != self.owner_id:
            raise ValueError("不能保存其他用户的日程")
        conflicts = self.conflicting_events(event)
        if conflicts and not confirm_overlap:
            raise PersonalEventConflictWarning([item.title for item in conflicts])
        event.updated_at = datetime.now(ZoneInfo("Asia/Shanghai"))
        return self.mapper.save(event)

    def create_manual(
        self,
        *,
        title: str,
        event_type: PersonalEventType,
        start_at: datetime,
        end_at: datetime,
        timezone: str = "Asia/Shanghai",
        location_text: str | None = None,
        location_url: str | None = None,
        reference_links: list[dict] | None = None,
        note: str | None = None,
        position: str | None = None,
        room_number: str | None = None,
        meeting_url: str | None = None,
        repeat_weekdays: list[int] | None = None,
        skip_weekends: bool | None = None,
        workday_only: bool = False,
        all_day: bool = False,
        priority: PersonalEventPriority = DEFAULT_EVENT_PRIORITY,
        reminder_offsets_minutes: list[int] | None = None,
        reminder_phone_enabled: bool = True,
        reminder_windows_enabled: bool = True,
        confirm_overlap: bool = False,
        source_idea_id: str | None = None,
        event_id: str | None = None,
    ) -> PersonalEvent:
        idea_event_id = str(uuid5(NAMESPACE_URL, f"idea:{self.owner_id}:{source_idea_id}")) if source_idea_id else None
        if idea_event_id:
            existing = self.get_event(idea_event_id)
            if existing:
                return existing
        profile = self.profile_mapper.get(self.profile_id) if event_type == "interview" else None
        event = PersonalEvent(
            owner_id=self.owner_id,
            type=event_type,
            repeat_weekdays=repeat_weekdays or [],
            workday_only=workday_only,
            all_day=all_day,
            priority=priority,
            skip_weekends=skip_weekends if skip_weekends is not None else start_at.weekday() < 5,
            title=title.strip(),
            start_at=_localize(start_at, timezone),
            end_at=_localize(end_at, timezone),
            timezone=timezone,
            location_text=location_text or None,
            location_url=location_url or None,
            reference_links=reference_links or [],
            note=note or None,
            position=position or None if event_type == "interview" else None,
            room_number=room_number,
            meeting_url=meeting_url,
            resume_id=profile.resume_id if profile else None,
            reminder_offsets_minutes=[0] if reminder_offsets_minutes is None else reminder_offsets_minutes,
            reminder_phone_enabled=reminder_phone_enabled,
            reminder_windows_enabled=reminder_windows_enabled,
        )
        if idea_event_id:
            event.id = idea_event_id
        elif event_id:
            event.id = event_id
        return self.save_event(event, confirm_overlap)

    def from_invitation(
        self,
        raw_text: str,
        *,
        title: str | None = None,
        event_type: PersonalEventType | None = None,
        position: str | None = None,
        timezone: str = "Asia/Shanghai",
        note: str | None = None,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
        platform: str | None = None,
        room_number: str | None = None,
        meeting_url: str | None = None,
        location_text: str | None = None,
        location_url: str | None = None,
        reference_links: list[dict] | None = None,
        repeat_weekdays: list[int] | None = None,
        skip_weekends: bool | None = None,
        workday_only: bool = False,
        all_day: bool = False,
        priority: PersonalEventPriority = DEFAULT_EVENT_PRIORITY,
        reminder_offsets_minutes: list[int] | None = None,
        reminder_phone_enabled: bool = True,
        reminder_windows_enabled: bool = True,
    ) -> PersonalEvent:
        """Preview a shared parser result as a personal event without persisting it."""
        facts = self.parser.parse_facts(raw_text)
        resolved_type: PersonalEventType = event_type or (
            "interview" if facts.kind_hint == "interview" else "meeting"
        )
        profile = self.profile_mapper.get(self.profile_id) if resolved_type == "interview" else None
        return PersonalEvent(
            owner_id=self.owner_id,
            type=resolved_type,
            repeat_weekdays=repeat_weekdays or [],
            workday_only=workday_only,
            all_day=all_day,
            priority=priority,
            skip_weekends=skip_weekends if skip_weekends is not None else (start_at or facts.start_time).weekday() < 5,
            title=(title or facts.subject or ("未命名面试" if resolved_type == "interview" else "未命名会议")).strip(),
            start_at=_localize(start_at, timezone) if start_at else facts.start_time,
            end_at=_localize(end_at, timezone) if end_at else facts.end_time,
            timezone=timezone,
            source="invitation",
            location_url=location_url,
            raw_invitation=raw_text,
            position=(position or facts.position_hint) if resolved_type == "interview" else None,
            platform=platform or facts.platform,
            room_number=room_number or facts.room_number,
            meeting_url=meeting_url or facts.meeting_url,
            location_text=location_text or None,
            reference_links=reference_links or [],
            note=note or None,
            resume_id=profile.resume_id if profile and resolved_type == "interview" else None,
            reminder_offsets_minutes=[0] if reminder_offsets_minutes is None else reminder_offsets_minutes,
            reminder_phone_enabled=reminder_phone_enabled,
            reminder_windows_enabled=reminder_windows_enabled,
        )

    def create_from_invitation(self, raw_text: str, confirm_overlap: bool = False, **kwargs) -> PersonalEvent:
        event = self.from_invitation(raw_text, **kwargs)
        for existing in self.list_events():
            if (existing.start_at == event.start_at and existing.end_at == event.end_at
                    and existing.title == event.title and existing.meeting_url == event.meeting_url):
                return existing
        return self.save_event(event, confirm_overlap)

    def update_event(self, event_id: str, confirm_overlap: bool = False, **changes) -> PersonalEvent:
        current = self.get_event(event_id.split("~", 1)[0])
        if not current:
            raise LookupError("日程不存在")
        timezone = changes.get("timezone", current.timezone)
        if changes.get("type", current.type) != "interview":
            changes["resume_id"] = None
            changes["position"] = None
        elif current.type != "interview":
            profile = self.profile_mapper.get(self.profile_id)
            changes["resume_id"] = profile.resume_id if profile else None
        for key in ("start_at", "end_at"):
            if key in changes and isinstance(changes[key], datetime):
                changes[key] = _localize(changes[key], timezone)
        if current.all_day and "all_day" not in changes:
            changes["all_day"] = is_full_day_range(changes.get("start_at", current.start_at),
                                                    changes.get("end_at", current.end_at), ZoneInfo(timezone))
        updated = PersonalEvent.model_validate({**current.model_dump(), **changes})
        return self.save_event(updated, confirm_overlap)

    def delete_event(self, event_id: str) -> bool:
        parent_id = event_id.split("~", 1)[0]
        event = self.mapper.find_by_id(parent_id, self.owner_id)
        if event is None:
            return False
        if event.repeat_weekdays:
            # Keep the series row so completed occurrences and their notes survive deletion.
            if event.deleted_at is not None:
                return True
            now = datetime.now(ZoneInfo(event.timezone))
            event.deleted_at = now.isoformat()
            event.updated_at = now
            self.mapper.save(event)
            return True
        return self.mapper.delete(parent_id, self.owner_id)

    def set_event_priority(self, event_id: str, priority: int, priority_order: str | None = None) -> PersonalEvent:
        """Change only the priority of the event or its owning repeat series."""
        current = self.get_event(event_id.split("~", 1)[0])
        if current is None:
            raise LookupError("日程不存在")
        values = current.model_dump()
        values["priority"] = priority
        if priority_order is not None:
            values["priority_order"] = priority_order
        updated = PersonalEvent.model_validate(values)
        updated.updated_at = datetime.now(ZoneInfo(current.timezone))
        return self.mapper.save(updated)

    def set_event_completed(self, event_id: str, completed: bool, completion_note: str | None = None) -> PersonalEvent:
        """Keep a completion note separate from the original task description."""
        if completion_note is not None and len(completion_note) > 100000:
            raise ValueError("完成注释不能超过 100000 个字符")
        note = (completion_note or "").strip() or None
        if note and not completed:
            raise ValueError("恢复日程时不能添加完成注释")
        if "~" in event_id:
            occurrence = self.get_event(event_id)
            if occurrence is None:
                raise LookupError("日程不存在")
            parent_id, day_text = event_id.rsplit("~", 1)
            parent = self.get_event(parent_id)
            if occurrence.start_at.date() > datetime.now(ZoneInfo(parent.timezone)).date():
                raise ValueError("不能提前完成未来的重复任务")
            if completed:
                parent.repeat_completions.setdefault(day_text, datetime.now(ZoneInfo(parent.timezone)))
            else:
                parent.repeat_completions.pop(day_text, None)
                parent.repeat_completion_notes.pop(day_text, None)
            if note:
                parent.repeat_completion_notes[day_text] = note
            parent.updated_at = datetime.now(ZoneInfo(parent.timezone))
            self.mapper.save(parent)
            return self.get_event(event_id)
        event = self.get_event(event_id)
        if event is None:
            raise LookupError("日程不存在")
        if event.repeat_weekdays:
            today = datetime.now(ZoneInfo(event.timezone)).date().isoformat()
            return self.set_event_completed(f"{event.id}~{today}", completed, note)
        if event.cancelled_at is not None:
            raise ValueError("废除日程不能标记完成")
        if (event.completed_at is not None) == completed and not note:
            return event
        now = datetime.now(ZoneInfo("Asia/Shanghai"))
        event.completed_at = (event.completed_at or now) if completed else None
        event.completion_note = note
        event.updated_at = now
        return self.mapper.save(event)

    def resolve_overdue(self, event_id: str, action: str, end_at: datetime | None = None) -> PersonalEvent:
        """Defer, cancel or mark an owned, overdue and unfinished event as expired."""
        event = self.get_event(event_id)
        if event is None:
            raise LookupError("日程不存在")
        now = datetime.now(ZoneInfo("Asia/Shanghai"))
        if event.completed_at or event.cancelled_at or event.deleted_at or event.end_at > now:
            raise ValueError("仅可处理已到期且未完成的日程")
        if action in {"defer", "cancel"} and event.expired_unfinished_at is not None:
            raise ValueError("过期未完成的日程不能再延期或废除")
        if action == "defer":
            if end_at is None:
                raise ValueError("请选择新的结束时间")
            end_at = _localize(end_at, event.timezone)
            if end_at < event.end_at or end_at < now:
                raise ValueError("新结束时间不可早于原结束时间或当前时间")
            event.end_at = end_at
        elif action == "cancel":
            event.cancelled_at = now
            event.reminder_offsets_minutes = []
        elif action == "expired":
            if event.repeat_weekdays:
                raise ValueError("重复任务不支持标记为过期未完成")
            if event.expired_unfinished_at is not None:
                return event
            event.expired_unfinished_at = now
            event.reminder_offsets_minutes = []
        else:
            raise ValueError("日程操作无效")
        event.updated_at = now
        return self.mapper.save(event)

    def migrate_legacy_entry(self, entry: MeetingEntry) -> PersonalEvent:
        """Map a 1.0 personal entry while preserving its identifier and resume link."""
        if entry.source != "personal":
            raise ValueError("只能迁移个人面试记录")
        event_type: PersonalEventType = "interview" if entry.kind == "interview" else "meeting"
        return PersonalEvent(
            id=entry.id,
            owner_id=self.owner_id,
            type=event_type,
            title=entry.subject,
            start_at=entry.start_time,
            end_at=entry.end_time,
            source="migrated",
            raw_invitation=entry.raw_text,
            position=entry.position if event_type == "interview" else None,
            platform=entry.platform,
            room_number=entry.room_number,
            meeting_url=entry.meeting_url,
            note=entry.note,
            resume_id=entry.resume_id if event_type == "interview" else None,
            legacy_entry_id=entry.id,
            created_at=entry.created_at,
        )
