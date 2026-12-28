from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.exceptions import PersonalEventConflictWarning
from app.mapper.memory_my_resume_mapper import MemoryMyResumeMapper
from app.mapper.memory_personal_event_mapper import MemoryPersonalEventMapper
from app.model.my_resume_profile import MyResumeProfile
from app.model.personal_event import PersonalEvent
from app.service.personal_schedule_service import PersonalScheduleService


def _service() -> PersonalScheduleService:
    return PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())


def test_overdue_defer_cancel_and_owner_boundaries():
    service = _service()
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    event = service.create_manual(title="过期任务", event_type="personal",
                                  start_at=now - timedelta(hours=2), end_at=now - timedelta(hours=1))
    with pytest.raises(ValueError, match="不可早于"):
        service.resolve_overdue(event.id, "defer", now - timedelta(minutes=5))
    with pytest.raises(ValueError, match="不可早于"):
        service.resolve_overdue(event.id, "defer", now - timedelta(hours=3))
    other = PersonalScheduleService(service.mapper, service.profile_mapper, owner_id="other")
    with pytest.raises(LookupError):
        other.resolve_overdue(event.id, "cancel")
    deferred = service.resolve_overdue(event.id, "defer", now + timedelta(hours=1))
    assert deferred.start_at == event.start_at
    with pytest.raises(ValueError, match="仅可处理"):
        service.resolve_overdue(event.id, "cancel")
    expired = service.create_manual(title="废除任务", event_type="personal",
                                    start_at=now - timedelta(days=2), end_at=now - timedelta(days=1),
                                    reminder_offsets_minutes=[10])
    cancelled = service.resolve_overdue(expired.id, "cancel")
    assert cancelled.cancelled_at and cancelled.reminder_offsets_minutes == []
    assert service.get_event(expired.id).cancelled_at
    with pytest.raises(ValueError, match="废除"):
        service.set_event_completed(expired.id, True)


def test_overdue_expired_unfinished_is_idempotent_and_keeps_the_record():
    service = _service()
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    event = service.create_manual(title="过期未完成任务", event_type="personal",
                                  start_at=now - timedelta(hours=2), end_at=now - timedelta(hours=1),
                                  reminder_offsets_minutes=[10])
    expired = service.resolve_overdue(event.id, "expired")
    assert expired.expired_unfinished_at is not None
    assert expired.reminder_offsets_minutes == []
    assert expired.cancelled_at is None and expired.completed_at is None
    assert expired.model_dump(mode="json")["expired_unfinished_at"].endswith("+08:00")
    again = service.resolve_overdue(event.id, "expired")
    assert again.expired_unfinished_at == expired.expired_unfinished_at
    assert again.updated_at == expired.updated_at
    assert service.get_event(event.id).expired_unfinished_at == expired.expired_unfinished_at
    with pytest.raises(ValueError, match="不能再延期或废除"):
        service.resolve_overdue(event.id, "cancel")
    future = service.create_manual(title="未来任务", event_type="personal",
                                   start_at=now + timedelta(hours=1), end_at=now + timedelta(hours=2))
    with pytest.raises(ValueError, match="仅可处理"):
        service.resolve_overdue(future.id, "expired")
    other = PersonalScheduleService(service.mapper, service.profile_mapper, owner_id="other")
    with pytest.raises(LookupError):
        other.resolve_overdue(event.id, "expired")


def test_manual_event_and_soft_overlap_warning():
    service = _service()
    start = datetime(2026, 10, 2, 9, 0)
    end = datetime(2026, 10, 2, 10, 0)
    first = service.create_manual(title="算法笔试", event_type="exam", start_at=start, end_at=end)
    assert first.type == "exam"
    assert first.start_at.isoformat() == "2026-10-02T09:00:00+08:00"
    with pytest.raises(PersonalEventConflictWarning, match="重叠"):
        service.create_manual(
            title="课程", event_type="course",
            start_at=datetime(2026, 10, 2, 9, 30),
            end_at=datetime(2026, 10, 2, 10, 30),
        )
    assert len(service.list_events()) == 1
    service.create_manual(
        title="课程", event_type="course",
        start_at=datetime(2026, 10, 2, 9, 30),
        end_at=datetime(2026, 10, 2, 10, 30),
        confirm_overlap=True,
    )
    assert len(service.list_events()) == 2


def test_invitation_uses_shared_parser_without_candidate_field():
    profile = MemoryMyResumeMapper()
    profile.save(MyResumeProfile(resume_id="resume-1"))
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    event = service.create_from_invitation(
        "面试时间：2026/10/02 13:00-14:00\n会议主题：后端面试\n"
    )
    assert event.type == "interview"
    assert event.resume_id == "resume-1"
    assert "candidate_name" not in PersonalEvent.model_fields
    assert event.source == "invitation"
    assert service.create_from_invitation(event.raw_invitation).id == event.id


def test_update_and_delete_are_owner_scoped():
    service = _service()
    event = service.create_manual(
        title="宣讲会", event_type="recruiting",
        start_at=datetime(2026, 10, 2, 9, tzinfo=ZoneInfo("Asia/Shanghai")),
        end_at=datetime(2026, 10, 2, 10, tzinfo=ZoneInfo("Asia/Shanghai")),
    )
    updated = service.update_event(event.id, title="企业宣讲会")
    assert updated.title == "企业宣讲会"
    assert service.delete_event(event.id)
    assert service.get_event(event.id) is None


def test_deleting_repeat_event_soft_deletes_and_keeps_completed_occurrences():
    service = _service()
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).date()
    start = datetime.combine(today - timedelta(days=2), datetime.min.time(), zone) + timedelta(hours=8)
    event = service.create_manual(
        title="每日复习", event_type="personal", repeat_weekdays=list(range(7)),
        start_at=start, end_at=start + timedelta(hours=1),
    )
    day = (today - timedelta(days=1)).isoformat()
    service.set_event_completed(f"{event.id}~{day}", True, "完成备注")
    assert service.delete_event(event.id)
    stored = service.get_event(event.id)
    assert stored is not None and stored.deleted_at
    assert day in stored.repeat_completions
    assert stored.repeat_completion_notes[day] == "完成备注"
    assert [item.id for item in service.list_events()] == [event.id]
    # A repeated delete stays successful and keeps the original deletion time.
    assert service.delete_event(event.id)
    assert service.get_event(event.id).deleted_at == stored.deleted_at
    occurrence = service.get_event(f"{event.id}~{day}")
    assert occurrence is not None and occurrence.deleted_at == stored.deleted_at
    assert occurrence.completed_at is not None


def test_deleted_repeat_event_no_longer_conflicts_with_new_events():
    service = _service()
    zone = ZoneInfo("Asia/Shanghai")
    start = datetime(2026, 11, 9, 8, tzinfo=zone)
    event = service.create_manual(
        title="每日复习", event_type="personal", repeat_weekdays=[0],
        start_at=start, end_at=start + timedelta(hours=1),
    )
    service.delete_event(event.id)
    created = service.create_manual(
        title="新任务", event_type="personal",
        start_at=datetime(2026, 11, 16, 8, tzinfo=zone),
        end_at=datetime(2026, 11, 16, 9, tzinfo=zone),
    )
    assert created.title == "新任务"
