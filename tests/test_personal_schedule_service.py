from datetime import date, datetime, timedelta, timezone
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


def _today() -> date:
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, datetime.min.time(), ZoneInfo("Asia/Shanghai")) + timedelta(
        hours=hour, minutes=minute)


def _save(service: PersonalScheduleService, **fields) -> PersonalEvent:
    return service.mapper.save(PersonalEvent(owner_id=service.owner_id, type="personal", **fields))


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


def test_reminder_channel_switches_default_on_and_persist():
    service = _service()
    start = datetime(2026, 10, 2, 9, tzinfo=ZoneInfo("Asia/Shanghai"))
    default = service.create_manual(
        title="默认提醒渠道", event_type="personal",
        start_at=start, end_at=start + timedelta(hours=1),
    )
    assert default.reminder_phone_enabled is True
    assert default.reminder_windows_enabled is True
    muted = service.create_manual(
        title="关闭提醒渠道", event_type="personal", confirm_overlap=True,
        start_at=start, end_at=start + timedelta(hours=1),
        reminder_phone_enabled=False, reminder_windows_enabled=False,
    )
    stored = service.get_event(muted.id)
    assert stored.reminder_phone_enabled is False
    assert stored.reminder_windows_enabled is False
    updated = service.update_event(muted.id, confirm_overlap=True, reminder_phone_enabled=True)
    assert updated.reminder_phone_enabled is True
    assert updated.reminder_windows_enabled is False


def test_invitation_reminder_channel_switches_pass_through():
    service = _service()
    muted = service.from_invitation(
        "会议主题：渠道会议\n会议时间：2026/10/02 13:00-14:00\n",
        reminder_phone_enabled=False, reminder_windows_enabled=False,
    )
    assert muted.reminder_phone_enabled is False
    assert muted.reminder_windows_enabled is False
    default = service.from_invitation("会议主题：默认会议\n会议时间：2026/10/02 13:00-14:00\n")
    assert default.reminder_phone_enabled is True
    assert default.reminder_windows_enabled is True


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


def test_daily_stats_counts_completed_unfinished_expired_and_created():
    service = _service()
    today = _today()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)
    _save(service, title="已完成", start_at=_at(today, 9), end_at=_at(today, 10),
          completed_at=_at(today, 10, 30), created_at=_at(today, 8))
    _save(service, title="未完成", start_at=_at(today, 11), end_at=_at(today, 12),
          created_at=_at(today, 8))
    _save(service, title="过期未完成", start_at=_at(yesterday, 9), end_at=_at(yesterday, 10),
          expired_unfinished_at=_at(today, 9), created_at=_at(yesterday, 8))
    _save(service, title="已废除", start_at=_at(today, 13), end_at=_at(today, 14),
          cancelled_at=_at(today, 9), created_at=_at(today, 8))
    _save(service, title="未来任务", start_at=_at(tomorrow, 9), end_at=_at(tomorrow, 10),
          created_at=_at(today, 8))

    stats = service.daily_stats(3)
    assert stats["timezone"] == "Asia/Shanghai"
    assert stats["range"] == {"days": 3, "start": (today - timedelta(days=2)).isoformat(),
                              "end": today.isoformat()}
    rows = {row["date"]: row for row in stats["days"]}
    assert rows[today.isoformat()] == {"date": today.isoformat(), "completed": 1, "unfinished": 1,
                                       "expired": 1, "created": 4}
    assert rows[yesterday.isoformat()] == {"date": yesterday.isoformat(), "completed": 0,
                                           "unfinished": 0, "expired": 0, "created": 1}
    assert rows[(today - timedelta(days=2)).isoformat()] == {
        "date": (today - timedelta(days=2)).isoformat(), "completed": 0, "unfinished": 0,
        "expired": 0, "created": 0}
    assert stats["totals"] == {"completed": 1, "unfinished": 1, "expired": 1, "created": 5}


def test_daily_stats_counts_repeat_occurrences_and_completions():
    service = _service()
    today = _today()
    first = today - timedelta(days=2)
    event = service.create_manual(
        title="每日复习", event_type="personal", repeat_weekdays=list(range(7)),
        start_at=_at(first, 8), end_at=_at(first, 9),
    )
    event.created_at = _at(first, 7)
    service.mapper.save(event)
    done_day = (today - timedelta(days=1)).isoformat()
    service.set_event_completed(f"{event.id}~{done_day}", True)

    stats = service.daily_stats(3)
    rows = {row["date"]: row for row in stats["days"]}
    assert rows[first.isoformat()] == {"date": first.isoformat(), "completed": 0, "unfinished": 1,
                                       "expired": 0, "created": 1}
    assert rows[done_day] == {"date": done_day, "completed": 1, "unfinished": 0, "expired": 0,
                              "created": 0}
    assert rows[today.isoformat()] == {"date": today.isoformat(), "completed": 0, "unfinished": 1,
                                       "expired": 0, "created": 0}
    assert stats["totals"] == {"completed": 1, "unfinished": 2, "expired": 0, "created": 1}


def test_daily_stats_keeps_completions_of_soft_deleted_repeat_series():
    service = _service()
    today = _today()
    first = today - timedelta(days=2)
    event = service.create_manual(
        title="已删除重复", event_type="personal", repeat_weekdays=list(range(7)),
        start_at=_at(first, 8), end_at=_at(first, 9),
    )
    event.created_at = _at(first, 7)
    service.mapper.save(event)
    done_day = (today - timedelta(days=1)).isoformat()
    service.set_event_completed(f"{event.id}~{done_day}", True)
    assert service.delete_event(event.id)

    stats = service.daily_stats(3)
    rows = {row["date"]: row for row in stats["days"]}
    assert rows[done_day]["completed"] == 1
    assert rows[done_day]["unfinished"] == 0
    assert rows[first.isoformat()]["unfinished"] == 0
    assert rows[today.isoformat()]["unfinished"] == 0
    assert stats["totals"] == {"completed": 1, "unfinished": 0, "expired": 0, "created": 1}


def test_daily_stats_respects_repeat_closed_on():
    service = _service()
    today = _today()
    first = today - timedelta(days=3)
    event = service.create_manual(
        title="已结束重复", event_type="personal", repeat_weekdays=list(range(7)),
        start_at=_at(first, 8), end_at=_at(first, 9),
    )
    event.created_at = _at(first, 7)
    event.repeat_closed_on = (today - timedelta(days=1)).isoformat()
    service.mapper.save(event)

    stats = service.daily_stats(4)
    rows = {row["date"]: row for row in stats["days"]}
    assert rows[first.isoformat()]["unfinished"] == 1
    assert rows[(today - timedelta(days=2)).isoformat()]["unfinished"] == 1
    assert rows[(today - timedelta(days=1)).isoformat()]["unfinished"] == 0
    assert rows[today.isoformat()]["unfinished"] == 0
    assert stats["totals"]["unfinished"] == 2


def test_daily_stats_range_boundaries_and_validation():
    service = _service()
    today = _today()
    old = today - timedelta(days=100)
    _save(service, title="范围外", start_at=_at(old, 9), end_at=_at(old, 10),
          completed_at=_at(old, 11), created_at=_at(old, 8))

    single = service.daily_stats(1)
    assert single["range"] == {"days": 1, "start": today.isoformat(), "end": today.isoformat()}
    assert len(single["days"]) == 1
    assert single["days"][0] == {"date": today.isoformat(), "completed": 0, "unfinished": 0,
                                 "expired": 0, "created": 0}
    assert single["totals"] == {"completed": 0, "unfinished": 0, "expired": 0, "created": 0}

    widest = service.daily_stats(90)
    assert widest["range"] == {"days": 90, "start": (today - timedelta(days=89)).isoformat(),
                               "end": today.isoformat()}
    assert len(widest["days"]) == 90
    assert [row["date"] for row in widest["days"]] == [
        (today - timedelta(days=89 - offset)).isoformat() for offset in range(90)]
    assert widest["totals"] == {"completed": 0, "unfinished": 0, "expired": 0, "created": 0}

    with pytest.raises(ValueError, match="1 到 90"):
        service.daily_stats(0)
    with pytest.raises(ValueError, match="1 到 90"):
        service.daily_stats(91)


def test_daily_stats_all_zero_without_events():
    service = _service()
    stats = service.daily_stats(7)
    assert stats["timezone"] == "Asia/Shanghai"
    assert len(stats["days"]) == 7
    assert all(row["completed"] == row["unfinished"] == row["expired"] == row["created"] == 0
               for row in stats["days"])
    assert stats["totals"] == {"completed": 0, "unfinished": 0, "expired": 0, "created": 0}


def test_daily_stats_buckets_by_shanghai_day_boundary():
    service = _service()
    today = _today()
    yesterday = today - timedelta(days=1)
    # 23:30 UTC on the previous day is 07:30 in Asia/Shanghai on the current day.
    completed_at = datetime.combine(yesterday, datetime.min.time(), timezone.utc) + timedelta(
        hours=23, minutes=30)
    _save(service, title="跨日完成", start_at=_at(yesterday, 9), end_at=_at(yesterday, 10),
          completed_at=completed_at, created_at=_at(yesterday, 8))

    stats = service.daily_stats(2)
    rows = {row["date"]: row for row in stats["days"]}
    assert rows[today.isoformat()]["completed"] == 1
    assert rows[yesterday.isoformat()]["completed"] == 0
