from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from typing import TYPE_CHECKING
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

if TYPE_CHECKING:
    from app.controller.schema.calendar_sync_dto import CalendarSyncInput
from app.mapper.base_personal_event_mapper import BasePersonalEventMapper, SyncResult
from app.model.personal_event import is_full_day_range, normalize_legacy_priority
from app.service.personal_idea_service import PersonalIdeaService
from app.service.personal_schedule_service import PersonalScheduleService


class EditConflict(Exception):
    """Fields independently changed since the editor was opened."""

    def __init__(self, fields: list[str]) -> None:
        self.fields = sorted(fields)
        super().__init__("其他设备修改了相同字段，请刷新后核对并重新编辑")


def _comparable(key, value):
    if key in {"location_url", "meeting_url"}:
        return str(value) if value else None
    if key in {"reminder_offsets_minutes", "repeat_weekdays"}:
        return sorted(value)
    if isinstance(value, str):
        return value.replace("\r\n", "\n") or None
    return value


def _edit_changes(command: CalendarSyncInput, current, values: dict) -> dict:
    """Compare only editable fields actually represented on both sides of this form."""
    base = command.base_event
    original = base.model_dump(mode="python", exclude_unset=True)
    if "priority" in original:
        original["priority"] = normalize_legacy_priority(original["priority"], command.priority_scale)
    stored = current.model_dump(mode="python")
    changes, conflicts = {}, []
    for key in values.keys() & original.keys() & command.event.model_fields_set:
        before = _comparable(key, original[key])
        after = _comparable(key, values[key])
        live = _comparable(key, stored[key])
        if before == after or live == after:
            continue
        if live != before:
            conflicts.append(key)
        changes[key] = values[key]
    if conflicts:
        raise EditConflict(conflicts)
    return changes


class CalendarSyncService:
    """Apply an ordered browser outbox item once, without a write-after-read HTTP round trip."""
    @staticmethod
    def apply(service: PersonalScheduleService, ideas: PersonalIdeaService, operation_id: str,
              command: CalendarSyncInput) -> SyncResult:
        # Keep the fingerprints of requests queued or acknowledged by older clients.
        optional_fields = {"room_number", "priority", "all_day",
                           "reminder_phone_enabled", "reminder_windows_enabled"}
        supplied = command.event.model_fields_set if command.event else set()
        omitted = optional_fields - supplied
        room_supplied = "room_number" in supplied
        exclude = {"event": omitted} if command.event and omitted else {}
        # The transport hint was absent from receipts created before the scale change.
        if command.priority_scale == 100 or "priority_scale" not in command.model_fields_set:
            exclude["priority_scale"] = True
        if "priority" not in command.model_fields_set:
            exclude["priority"] = True
        if "priority_order" not in command.model_fields_set:
            exclude["priority_order"] = True
        if command.completion_note is None:
            exclude["completion_note"] = True
        elif command.action != "completion" or not command.completed:
            raise ValueError("只能在完成日程时添加完成注释")
        if command.base_event is None:
            exclude["base_event"] = True
        elif command.action != "edit":
            raise ValueError("仅编辑操作可提供原日程")
        else:
            # Presence matters for patches. Distinguish omitted fields from explicit clears.
            for key in ("event", "base_event"):
                form = getattr(command, key)
                if form is not None:
                    exclude[key] = set(type(form).model_fields) - form.model_fields_set
        digest = sha256(command.model_dump_json(exclude=exclude).encode()).hexdigest()

        def execute(mapper: BasePersonalEventMapper) -> SyncResult:
            schedule = PersonalScheduleService(mapper, service.profile_mapper, service.parser, service.owner_id)
            event_id = str(command.event_id)
            target = event_id + (f"~{command.occurrence_day}" if command.occurrence_day else "")
            event = None
            if command.action in {"create", "edit"}:
                if command.event is None:
                    raise ValueError("缺少日程内容")
                values = command.event.model_dump(mode="python", exclude={"source", "raw_text", "source_idea_id"} | omitted)
                # Keep the original request fingerprint for old outbox receipts. Only the
                # actual create operation gets the new default when the sender omitted reminders.
                if "reminder_offsets_minutes" not in supplied:
                    if command.action == "create":
                        values["reminder_offsets_minutes"] = [0]
                    else:
                        values.pop("reminder_offsets_minutes", None)
                if "priority" in values:
                    values["priority"] = normalize_legacy_priority(values["priority"], command.priority_scale)
                values["reference_links"] = [link.model_dump(mode="json") for link in command.event.reference_links]
                if command.action == "create":
                    idea_id = command.event.source_idea_id
                    key = f"idea:{service.owner_id}:{idea_id}" if idea_id else f"calendar:{service.owner_id}:{operation_id}"
                    if event_id != str(uuid5(NAMESPACE_URL, key)):
                        raise ValueError("新建日程标识无效")
                    if idea_id and ideas.get(str(idea_id)).status != "pending":
                        raise ValueError("已放弃事项不能安排")
                    if schedule.get_event(event_id):
                        raise ValueError("日程已存在，请使用编辑操作")
                    values["event_type"] = values.pop("type")
                    if command.event.source == "invitation":
                        event = schedule.from_invitation(command.event.raw_text, **values)
                        event.id = event_id
                        event = schedule.save_event(event, command.confirm_overlap)
                    else:
                        values.pop("platform", None)
                        if not room_supplied:
                            values.pop("meeting_url", None)
                        # Earlier Android clients submit the draft's midnight boundaries without an all_day flag.
                        if "all_day" in omitted and not values["workday_only"] and not values["repeat_weekdays"]:
                            try:
                                zone = ZoneInfo(values["timezone"])
                            except ZoneInfoNotFoundError:
                                raise ValueError("时区无效") from None
                            values["all_day"] = is_full_day_range(values["start_at"], values["end_at"],
                                                                   zone)
                        event = schedule.create_manual(**values, source_idea_id=str(idea_id) if idea_id else None,
                            event_id=event_id, confirm_overlap=command.confirm_overlap)
                else:
                    values.pop("platform", None)
                    if not room_supplied:
                        values.pop("meeting_url", None)
                    if command.base_event is not None:
                        # execute_sync_once holds the account lock until the receipt is committed.
                        current = schedule.get_event(event_id)
                        if not current:
                            raise LookupError("日程不存在")
                        values = _edit_changes(command, current, values)
                    event = schedule.update_event(event_id, confirm_overlap=command.confirm_overlap, **values)
            elif command.action == "priority":
                if command.priority is None:
                    raise ValueError("缺少优先级")
                priority = normalize_legacy_priority(command.priority, command.priority_scale)
                event = schedule.set_event_priority(event_id, priority, command.priority_order)
            elif command.action == "delete":
                schedule.delete_event(event_id)  # Repeating a successful delete remains successful.
            elif command.action == "completion":
                if command.completed is None:
                    raise ValueError("缺少完成状态")
                event = schedule.set_event_completed(target, command.completed, command.completion_note)
                if event.repeat_weekdays:
                    event = schedule.get_event(event_id)
            elif command.action in {"defer", "cancel", "expired"}:
                event = schedule.resolve_overdue(target, command.action, command.end_at)
            elif command.action == "close_repeat":
                event = schedule.close_repeat(event_id)
            return {"schema_version": 1, "user_id": service.owner_id, "operation_id": operation_id,
                    "server_time": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
                    "event": event.model_dump(mode="json", exclude={"raw_invitation", "resume_id", "attachment_refs", "owner_id"}) if event else None,
                    "deleted_id": event_id if command.action == "delete" else None}

        return service.mapper.execute_sync_once(service.owner_id, operation_id, digest, execute)
