"""Synthetic schedules only; never read account data for the guest calendar."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from app.mapper.memory_personal_event_mapper import MemoryPersonalEventMapper
from app.mapper.memory_my_resume_mapper import MemoryMyResumeMapper
from app.model.personal_event import PersonalEvent
from app.service.personal_schedule_service import PersonalScheduleService


def build_guest_schedule() -> PersonalScheduleService:
    """Build the README example around the current date in Shanghai."""
    mapper = MemoryPersonalEventMapper()
    today = datetime.now(ZoneInfo("Asia/Shanghai")).replace(hour=0, minute=0, second=0, microsecond=0)
    examples = (
        ("interview", "模拟面试", 13, 16, 18, False),
        ("course", "复习数据库索引", 8, 15, 17, False),
        ("personal", "准备技术分享", 8, 16, 14, False),
        ("meeting", "与同学对齐进度", 10, 11, 10, True),
    )
    for day in range(-3, 8):
        date = today + timedelta(days=day)
        for index, (kind, title, start_hour, end_hour, priority, completed) in enumerate(examples):
            start = date + timedelta(hours=start_hour)
            mapper.save(PersonalEvent(
                id=f"demo-{day}-{index}", owner_id="__guest__", type=kind, title=f"[示例] {title}",
                start_at=start, end_at=date + timedelta(hours=end_hour), priority=priority,
                completed_at=start if completed else None,
            ))
    mapper.save(PersonalEvent(
        id="demo-multiday", owner_id="__guest__", type="personal", title="[示例] 整理项目计划",
        start_at=today - timedelta(days=1) + timedelta(hours=8),
        end_at=today + timedelta(days=1, hours=18), priority=20,
    ))
    return PersonalScheduleService(mapper, MemoryMyResumeMapper(), owner_id="__guest__")
