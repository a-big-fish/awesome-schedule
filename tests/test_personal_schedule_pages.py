from datetime import date, datetime, timedelta
from pathlib import Path
import json
import re
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.dependencies import get_my_resume_mapper, get_personal_schedule_service, get_resume_parser_service
from app.controller.personal_schedule_controller import _dashboard_context
from app.main import app
from app.mapper.memory_my_resume_mapper import MemoryMyResumeMapper
from app.mapper.memory_personal_event_mapper import MemoryPersonalEventMapper
from app.mapper.memory_resume_mapper import MemoryResumeMapper
from app.model.auth import AuthUser
from app.model.my_resume_profile import MyResumeProfile
from app.model.personal_event import PersonalEvent
from app.model.resume import Resume
from app.service.auth_service import hash_password
from app.service.personal_schedule_service import PersonalScheduleService
from app.service.resume_parser_service import ResumeParserService
from tests.test_public_multiuser import _login, _public_fixture


def test_short_events_render_a_compact_card():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    zone = ZoneInfo("Asia/Shanghai")
    start = datetime(2026, 12, 2, 14, 40, tzinfo=zone)
    short = service.create_manual(title="短会", event_type="personal",
                                  start_at=start, end_at=start + timedelta(minutes=20))
    service.create_manual(title="整点会", event_type="personal",
                          start_at=start + timedelta(minutes=20), end_at=start + timedelta(minutes=80))
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule?view=day&date_value=2026-12-02").text
            assert page.count("is-short") == 1
            assert "短会" in page and "整点会" in page
            assert short.id in page
    finally:
        app.dependency_overrides.clear()


def test_short_events_render_density_classes_for_15_30_45_60_minutes():
    from app.controller.personal_schedule_controller import _density_class

    assert [_density_class(minutes) for minutes in (15, 30, 45, 60, 90)] == [
        "is-short", "is-compact", "is-medium", "is-brief", ""]
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    zone = ZoneInfo("Asia/Shanghai")
    day = datetime(2026, 12, 24, tzinfo=zone)
    for hour, minutes, title in [(9, 15, "十五分钟"), (10, 30, "三十分钟"),
                                 (11, 45, "四十五分钟"), (12, 60, "六十分钟")]:
        start = day.replace(hour=hour)
        service.create_manual(title=title, event_type="personal",
                              start_at=start, end_at=start + timedelta(minutes=minutes))
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule?view=day&date_value=2026-12-24").text
        for minutes, density in [(15, "is-short"), (30, "is-compact"),
                                 (45, "is-medium"), (60, "is-brief")]:
            assert re.search(
                rf'class="event-card type-personal {density}"[^>]*--duration: {minutes};', page), density
        # The day timeline keeps every secondary line in the markup; CSS decides
        # which ones stay visible under each density class.
        assert page.count("is-short") == 1
        assert "is-compact" in page and "is-medium" in page and "is-brief" in page
    finally:
        app.dependency_overrides.clear()


def test_short_card_css_shrinks_the_title_and_hides_secondary_lines():
    css = Path("app/static/css/personal_calendar_workspace.css").read_text(encoding="utf-8")
    for rule in (
        ".personal-dashboard-page .personal-time-table .event-card.is-short { --event-title-size: 10px; --event-title-lines: 1; padding: 1px 6px; }",
        ".personal-dashboard-page .personal-time-table .event-card.is-compact { --event-title-size: 12px; --event-title-lines: 2; padding: 3px 7px; }",
        ".personal-dashboard-page .personal-time-table .event-card.is-medium { --event-title-size: 12.5px; --event-title-lines: 2; padding: 4px 8px; }",
        ".personal-dashboard-page .personal-time-table .event-card.is-brief { --event-title-size: 13px; --event-title-lines: 2; padding: 5px 9px; }",
        "min-height: 0;",
        "font-size: var(--event-title-size, 12px);",
        "-webkit-line-clamp: var(--event-title-lines, 2);",
        ".personal-dashboard-page .personal-time-table .event-card.is-compact .event-meta,",
        ".personal-dashboard-page .personal-time-table .event-card.is-medium .event-meta { display: none; }",
        ".personal-dashboard-page .personal-time-table .event-card.is-compact.is-title-tall .event-time,",
        ".personal-dashboard-page .personal-time-table .event-card.is-medium.is-title-tall .event-priority-line { display: none; }",
    ):
        assert rule in css, rule


def test_overlapping_entries_get_distinct_columns_even_at_equal_priority():
    from app.controller.page_controller import _assign_entry_columns

    entries = [
        {"id": "a", "start_minutes": 0, "duration_minutes": 600, "priority": 14, "priority_order": "b"},
        {"id": "b", "start_minutes": 420, "duration_minutes": 60, "priority": 14, "priority_order": "a"},
        {"id": "c", "start_minutes": 430, "duration_minutes": 70, "priority": 10, "priority_order": "a"},
    ]
    _assign_entry_columns(entries, lambda item: item["priority"], lambda item: item["priority_order"])
    columns = {item["id"]: (item["column"], item["columns"]) for item in entries}
    assert columns == {"a": (2, 3), "b": (1, 3), "c": (3, 3)}


def test_dashboard_drops_the_redundant_grey_header_band():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule").text
            assert 'class="visually-hidden">我的日程' in page  # heading kept for screen readers
            assert not re.search(r'<div class="personal-toolbar"\s*>', page)
            assert "面试、笔试、课程与其他安排集中查看" not in page
            # The pager date is the only date title; no second heading row repeats it.
            assert 'class="calendar-day-heading"' not in page
            assert "项安排</h2>" not in page
            # The deadline legend is expanded directly in the subtoolbar, never a popover.
            assert 'calendar-deadline-legend-toggle' not in page
            assert 'calendar-deadline-legend-panel' not in page
            legend = re.search(r'<div class="calendar-deadline-legend"[^>]*>.*?</div>', page, re.S)
            assert legend is not None
            assert "期限紧迫度（临期自动优先级 21–30，边线为手动优先级）" in legend.group()
            assert "超过72小时 · 常态" in legend.group()
            assert "1小时内 / 逾期" in legend.group()
            assert re.findall(r'data-deadline-tone="([^"]+)"', legend.group()) == [
                "soon", "today", "urgent", "imminent"
            ]
            # The collapsed top is only a thin grey 展开顶部 strip; the filter lives
            # on the calendar content, right-aligned above the agenda.
            expand = re.search(
                r'<button[^>]*class="calendar-top-expand"[^>]*data-top-toggle[^>]*>展开顶部</button>', page)
            assert expand is not None
            assert 'aria-expanded="false"' in expand.group()
            assert 'aria-controls="calendar-top-region"' in expand.group()
            assert 'data-calendar-toggle' not in expand.group()
            assert page.index('calendar-top-expand') < page.index('calendar-top-region')
            top_region = re.search(
                r'<div class="calendar-top-region" id="calendar-top-region">(.*?)<div class="calendar-filter-bar">',
                page, re.S)
            assert top_region is not None
            assert 'data-calendar-toggle' not in top_region.group(1)
            filter_bar = re.search(r'<div class="calendar-filter-bar">(.*?)</div>', page, re.S)
            assert filter_bar is not None
            assert 'data-calendar-toggle' in filter_bar.group(1)
            assert '切换全部日程' in filter_bar.group(1)
            assert '<div class="calendar-top-region" id="calendar-top-region">' in page
            subtoolbar = re.search(r'<div class="calendar-workspace-subtoolbar"[^>]*>(.*?)</div>\s*</div>', page, re.S)
            assert subtoolbar is not None
            assert 'class="calendar-deadline-legend"' in subtoolbar.group(1)
            assert 'class="calendar-subtoolbar-hint"' in subtoolbar.group(1)
            assert 'data-calendar-toggle' not in subtoolbar.group(1)
            assert 'data-top-toggle' in subtoolbar.group(1)  # 收起顶部 while the top is open
            # The pager date block shows date, weekday and count on three separate lines.
            block = re.search(
                r'<div class="calendar-date-block"><strong>(\d{4}-\d{2}-\d{2})</strong>'
                r'<span class="calendar-date-value" data-calendar-period-date>(星期[一二三四五六日])</span>'
                r'<span class="calendar-period-meta" data-calendar-period-meta>\d+ 项安排</span></div>', page)
            assert block is not None
            shown = date.fromisoformat(block.group(1))
            assert block.group(2) == "星期" + "一二三四五六日"[shown.weekday()]
            assert 'data-top-toggle' in page
    finally:
        app.dependency_overrides.clear()


def test_new_event_form_quick_dates_type_order_and_workday_default():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule/new").text
            for label in ("当日任务", "三天内完成", "本周内完成", "一周内完成", "当月完成"):
                assert label in page
            assert page.index("本周内完成") < page.index("一周内完成")
            assert "data-quick-dates" in page and "data-workday-start" in page
            hint = page.index("personal-date-hint")
            quick = page.index("data-quick-dates")
            assert hint < quick  # 快捷按钮在提示之后独立成行
            assert "personal-workspace-grid" in page and "personal-invite-panel" in page
            assert re.search(r'name="workday_only"[^>]*checked', page)
            select = re.search(r'<select[^>]*name="event_type".*?</select>', page, re.S).group(0)
            assert re.findall(r'<option value="([^"]+)"', select) == ["personal", "interview", "meeting"]
            assert "selected" in re.search(r'<option value="personal"[^>]*>', select).group(0)
    finally:
        app.dependency_overrides.clear()


def test_edit_form_keeps_a_legacy_type_and_still_offers_quick_dates():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    event = service.create_manual(title="旧笔试", event_type="exam",
                                  start_at=now.replace(minute=0, second=0, microsecond=0),
                                  end_at=now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            edit = client.get(f"/my-schedule/events/{event.id}/edit").text
            assert '<option value="exam"' in edit
            assert "data-quick-dates" in edit and "当日任务" in edit
            assert "personal-workspace-grid" in edit and "personal-edit-workspace" in edit
            workspace = edit.split('<template id="local-event-form-template">', 1)[0]
            assert workspace.count("data-workspace-save") == 1
            assert "personal-workspace-left" in workspace and "personal-workspace-right" in workspace
            assert "data-invitation-form" not in workspace
            assert re.search(r'<form[^>]+data-workspace-delete[^>]+action="[^"]+/delete"', workspace)
            select = re.search(r'<select[^>]*name="event_type".*?</select>', edit, re.S).group(0)
            assert re.findall(r'<option value="([^"]+)"', select) == ["personal", "interview", "meeting", "exam"]
    finally:
        app.dependency_overrides.clear()


def test_overdue_module_actions_and_calendar_cancelled_style():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    event = service.create_manual(title="逾期样本", event_type="personal",
                                  start_at=now - timedelta(hours=2), end_at=now - timedelta(hours=1))
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule").text
            assert "未完成日程" in page and f'data-defer-open="defer-{event.id}"' in page
            invalid = client.post(f"/my-schedule/events/{event.id}/overdue", data={
                "action": "defer", "end_at": (now - timedelta(hours=3)).isoformat()})
            assert invalid.status_code == 422
            response = client.post(f"/my-schedule/events/{event.id}/overdue", data={"action": "cancel"})
            assert response.status_code == 200
            assert "is-cancelled" in response.text and "已废除" in response.text
            assert 'class="personal-overdue-section"' not in response.text
            assert service.get_event(event.id).cancelled_at is not None
    finally:
        app.dependency_overrides.clear()


def test_overdue_expired_unfinished_button_and_calendar_label():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    event = service.create_manual(title="过期未完成样本", event_type="personal",
                                  start_at=now - timedelta(hours=2), end_at=now - timedelta(hours=1),
                                  reminder_offsets_minutes=[10])
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule").text
            assert "未完成日程" in page
            assert 'name="action" value="expired"' in page
            assert "过期未完成" in page
            response = client.post(f"/my-schedule/events/{event.id}/overdue", data={"action": "expired"})
            assert response.status_code == 200
            assert 'class="personal-overdue-section"' not in response.text
            assert "is-expired" in response.text and "过期未完成" in response.text
            stored = service.get_event(event.id)
            assert stored.expired_unfinished_at is not None
            assert stored.reminder_offsets_minutes == []
            context = _dashboard_context(service, now.date(), events=service.list_events())
            assert [item["id"] for item in context["overdue"]] == []
            assert [item["id"] for item in context["upcoming_all"]] == []
            assert any(item["id"] == event.id for item in context["entries"])
    finally:
        app.dependency_overrides.clear()


def test_personal_manual_create_edit_and_delete_pages():
    profile = MemoryMyResumeMapper()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    app.dependency_overrides[get_my_resume_mapper] = lambda: profile
    try:
        with TestClient(app) as client:
            assert client.get("/my-schedule/new").status_code == 200
            created = client.post("/my-schedule/events", data={
                "source": "manual", "title": "算法笔试", "event_type": "exam",
                "start_at": "2026-10-02T09:00", "end_at": "2026-10-02T10:00",
                "timezone": "Asia/Shanghai", "location_text": "教学楼 A",
            }, follow_redirects=False)
            assert created.status_code == 303
            event = service.list_events()[0]
            assert event.type == "exam"
            assert created.headers["location"] == "/my-schedule?view=day&date_value=2026-10-02"
            non_interview = client.get(f"/my-schedule/interviews/{event.id}", follow_redirects=False)
            assert non_interview.status_code == 303
            assert non_interview.headers["location"] == f"/my-schedule/events/{event.id}"
            page = client.get("/my-schedule?date_value=2026-10-02")
            assert "算法笔试" in page.text
            assert 'class="personal-event-list has-timeline-events"' in page.text
            assert "候选人姓名" not in page.text
            detail = client.get(f"/my-schedule/events/{event.id}")
            assert detail.status_code == 200
            assert "编辑日程" in detail.text and "教学楼 A" in detail.text
            # The event already ended, so its display priority is 30 and manual controls stay hidden.
            assert f'action="/my-schedule/events/{event.id}/priority"' not in detail.text
            assert "保存优先级" not in detail.text
            assert "日程逼近结束日期，暂不允许调整优先级。" in detail.text
            assert f'action="/my-schedule/events/{event.id}/delete"' in detail.text
            assert "data-delete-confirm" in detail.text
            edit_page = client.get(f"/my-schedule/events/{event.id}/edit")
            assert edit_page.status_code == 200
            assert 'name="title"' in edit_page.text
            edited = client.post(f"/my-schedule/events/{event.id}/edit", data={
                "title": "算法笔试第二轮", "event_type": "exam",
                "start_at": "2026-10-02T09:00", "end_at": "2026-10-02T10:00",
                "timezone": "Asia/Shanghai",
            }, follow_redirects=False)
            assert edited.status_code == 303
            assert edited.headers["location"] == "/my-schedule?view=day&date_value=2026-10-02"
            assert service.get_event(event.id).title == "算法笔试第二轮"
            deleted = client.post(f"/my-schedule/events/{event.id}/delete", follow_redirects=False)
            assert deleted.status_code == 303
            assert service.list_events() == []
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)
        app.dependency_overrides.pop(get_my_resume_mapper, None)


def test_new_personal_event_defaults_to_workday_hours():
    before = datetime.now(ZoneInfo("Asia/Shanghai")).replace(second=0, microsecond=0)
    with TestClient(app) as client:
        page = client.get("/my-schedule/new")
    after = datetime.now(ZoneInfo("Asia/Shanghai")).replace(second=0, microsecond=0)
    assert page.status_code == 200
    start = re.search(r'name="start_at" value="([^"]+)"', page.text)
    end = re.search(r'name="end_at" value="([^"]+)"', page.text)
    assert start and end
    start_at = datetime.fromisoformat(start.group(1))
    end_at = datetime.fromisoformat(end.group(1))
    assert start_at.date() in {before.date(), after.date()}
    assert (start_at.hour, start_at.minute) == (8, 0)
    assert (end_at.hour, end_at.minute) == (18, 0)


def test_non_interview_event_form_hides_invitation_parser_on_validation_error():
    with TestClient(app) as client:
        page = client.post("/my-schedule/events", data={
            "title": "课程", "event_type": "course", "start_at": "invalid",
            "end_at": "invalid", "timezone": "Asia/Shanghai",
        })
    assert page.status_code == 422
    assert 'data-invitation-form hidden' in page.text
    assert 'name="event_type"' in page.text
    assert 'personal-workspace' in page.text


def test_new_event_workspace_uses_split_pane_controls():
    with TestClient(app) as client:
        page = client.get("/my-schedule/new").text
    for marker in ("personal-workspace-head", "personal-workspace-grid",
                   'formaction="/my-schedule/parse"', "data-invitation-form",
                   "data-reference-summary", "data-map-toggle",
                   "data-repeat-enabled", "data-workspace-save"):
        assert marker in page

def test_versioned_static_assets_are_cached_immutably():
    with TestClient(app) as client:
        versioned = client.get("/static/css/style.css?v=test")
        plain = client.get("/static/css/style.css")
    assert versioned.status_code == 200
    assert "immutable" in versioned.headers.get("cache-control", "")
    assert plain.headers.get("cache-control", "").startswith("public")

def test_add_schedule_defaults_to_personal_and_keeps_shared_picker():
    with TestClient(app) as client:
        page = client.get("/my-schedule/new").text
    assert 'value="personal" selected' in page
    assert 'data-invitation-form hidden' in page
    assert page.count('data-time-dialog aria-label=') == 1


def test_personal_calendar_has_live_time_line_and_hides_it_on_other_dates():
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    with TestClient(app) as client:
        current = client.get("/my-schedule", params={"date_value": today.isoformat()})
        previous = client.get("/my-schedule", params={
            "date_value": (today - timedelta(days=1)).isoformat(),
        })
    assert 'data-now-grid' in current.text
    assert 'data-time-zone="Asia/Shanghai"' in current.text
    assert 'data-now-line' in current.text
    assert 'data-now-line hidden' in previous.text
    assert 'class="personal-event-list"' in previous.text


def test_dashboard_completion_moves_events_and_grays_calendar_views():
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).date()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    today_event = service.create_manual(
        title="整理简历", event_type="personal",
        start_at=datetime.combine(today, datetime.min.time(), zone) + timedelta(hours=9),
        end_at=datetime.combine(today, datetime.min.time(), zone) + timedelta(hours=10),
    )
    tomorrow = today + timedelta(days=1)
    service.create_manual(
        title="准备面试", event_type="personal",
        start_at=datetime.combine(tomorrow, datetime.min.time(), zone) + timedelta(hours=9),
        end_at=datetime.combine(tomorrow, datetime.min.time(), zone) + timedelta(hours=10),
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            current = client.get("/my-schedule")
            assert "整理简历" in current.text
            assert "显示更多" in current.text
            assert 'class="personal-completed-section"' in current.text
            expanded = client.get("/my-schedule?show_all=1")
            assert "准备面试" in expanded.text

            completed = client.post(f"/my-schedule/events/{today_event.id}/completion", data={
                "completed": "true", "view": "day", "date_value": today.isoformat(),
            }, follow_redirects=False)
            assert completed.status_code == 303
            assert service.get_event(today_event.id).completed_at is not None
            day = client.get("/my-schedule")
            assert 'class="personal-completed-section" open' in day.text
            assert "恢复" in day.text
            assert 'event-card type-personal is-completed' in day.text
            assert 'class="personal-side-row is-completed"' in day.text
            week = client.get("/my-schedule?view=week")
            month = client.get("/my-schedule?view=month")
            assert 'calendar-board-event type-personal is-completed' in week.text
            assert 'personal-period-event type-personal is-completed' in month.text

            restored = client.post(f"/my-schedule/events/{today_event.id}/completion", data={
                "completed": "false", "view": "day", "date_value": today.isoformat(),
            }, follow_redirects=False)
            assert restored.status_code == 303
            assert service.get_event(today_event.id).completed_at is None
            assert 'class="personal-completed-section"' in client.get("/my-schedule").text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_show_more_does_not_expand_future_repeating_occurrences():
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).date()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    service.create_manual(
        title="每日站会", event_type="personal",
        start_at=datetime.combine(today, datetime.min.time(), zone) + timedelta(hours=9),
        end_at=datetime.combine(today, datetime.min.time(), zone) + timedelta(hours=10),
        repeat_weekdays=[0, 1, 2, 3, 4, 5, 6],
    )
    tomorrow = today + timedelta(days=1)
    service.create_manual(
        title="明天会议", event_type="personal",
        start_at=datetime.combine(tomorrow, datetime.min.time(), zone) + timedelta(hours=10),
        end_at=datetime.combine(tomorrow, datetime.min.time(), zone) + timedelta(hours=11),
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            expanded = client.get("/my-schedule?show_all=1")
            section = expanded.text.split("personal-upcoming-section")[1].split("</section>")[0]
            assert section.count("每日站会") == 1
            assert "明天会议" in section
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_completion_cannot_change_another_users_event():
    mapper = MemoryPersonalEventMapper()
    owner = PersonalScheduleService(mapper, MemoryMyResumeMapper(), owner_id="owner")
    other = PersonalScheduleService(mapper, MemoryMyResumeMapper(), owner_id="other")
    event = owner.create_manual(
        title="私人任务", event_type="personal",
        start_at=datetime(2026, 10, 27, 9, tzinfo=ZoneInfo("Asia/Shanghai")),
        end_at=datetime(2026, 10, 27, 10, tzinfo=ZoneInfo("Asia/Shanghai")),
    )
    try:
        other.set_event_completed(event.id, True)
    except LookupError:
        pass
    else:
        raise AssertionError("其他用户不应能修改该日程")
    assert owner.get_event(event.id).completed_at is None


def test_deleted_repeat_event_hides_calendar_but_keeps_completed_sidebar():
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).date()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    start = datetime.combine(today, datetime.min.time(), zone) + timedelta(hours=9)
    event = service.create_manual(
        title="每日复盘", event_type="personal", repeat_weekdays=list(range(7)),
        start_at=start, end_at=start + timedelta(hours=1),
    )
    service.set_event_completed(f"{event.id}~{today.isoformat()}", True, "今日完成")
    service.delete_event(event.id)
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get(f"/my-schedule?view=day&date_value={today.isoformat()}").text
            assert 'class="personal-completed-section" open' in page
            assert "每日复盘" in page
            assert 'event-card type-personal is-repeating' not in page
            assert 'data-calendar-period-meta>0 项安排<' in page
            week = client.get(f"/my-schedule?view=week&date_value={today.isoformat()}").text
            assert 'calendar-board-event type-personal is-repeating' not in week
            month = client.get(f"/my-schedule?view=month&date_value={today.isoformat()}").text
            assert 'personal-period-event type-personal is-repeating' not in month
            snapshot = client.get("/my-schedule/calendar-data?format=json").json()
            assert snapshot["events"][0]["deleted_at"]
            assert today.isoformat() in snapshot["events"][0]["repeat_completions"]
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_deleted_repeat_interview_hides_from_interview_workspace():
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).date()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    start = datetime.combine(today, datetime.min.time(), zone) + timedelta(hours=9)
    event = service.create_manual(
        title="每日面试练习", event_type="interview", repeat_weekdays=list(range(7)),
        start_at=start, end_at=start + timedelta(hours=1),
    )
    service.delete_event(event.id)
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get(f"/my-schedule/interviews?date_value={today.isoformat()}").text
            assert "每日面试练习" not in page
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_personal_calendar_week_and_month_views_keep_period_navigation():
    profile = MemoryMyResumeMapper()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    service.create_manual(
        title="周内面试", event_type="interview",
        start_at=datetime(2026, 10, 9, 9, tzinfo=ZoneInfo("Asia/Shanghai")),
        end_at=datetime(2026, 10, 9, 10, tzinfo=ZoneInfo("Asia/Shanghai")),
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            week = client.get("/my-schedule?view=week&date_value=2026-10-10")
            month = client.get("/my-schedule?view=month&date_value=2026-10-10")
        assert week.status_code == month.status_code == 200
        assert 'calendar-week-board' in week.text
        assert '09:00—10:00' in week.text
        assert 'data-calendar-period-date>10-05 — 10-11<' in week.text
        assert 'data-calendar-period-meta>1 项安排<' in week.text
        assert '2026-10-05 — 10-11' not in week.text
        assert 'view=week&amp;date_value=2026-10-03' in week.text
        assert 'class="btn secondary personal-today-link" href="/my-schedule?view=week&amp;date_value=' in week.text
        assert '周内面试' in week.text
        assert 'personal-period-month' in month.text
        assert 'data-calendar-period-meta>1 项安排<' in month.text
        assert '2026 年 10 月 · 1 项安排' not in month.text
        assert 'view=month&amp;date_value=2026-11-01' in month.text
        assert 'class="btn secondary personal-today-link" href="/my-schedule?view=month&amp;date_value=' in month.text
        assert '查看 2026-11-01 的日程' in month.text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_month_calendar_keeps_multiday_tasks_continuous_across_weeks_and_months():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    event = service.create_manual(
        title="连续任务", event_type="personal", skip_weekends=False,
        start_at=datetime(2026, 9, 30, 9, tzinfo=zone),
        end_at=datetime(2026, 10, 6, 0, tzinfo=zone),
    )
    service.create_manual(
        title="重叠事项", event_type="personal", skip_weekends=False, confirm_overlap=True,
        start_at=datetime(2026, 10, 2, 10, tzinfo=zone),
        end_at=datetime(2026, 10, 4, 11, tzinfo=zone),
    )
    context = _dashboard_context(service, date(2026, 10, 1), "month")
    days = {day["date"]: day for day in context["calendar_days"]}
    assert context["period_title"] == "2026 年 10 月 · 2 项安排"
    for day in (date(2026, 9, 30) + timedelta(days=offset) for offset in range(6)):
        assert any(item["id"] == event.id for item in days[day]["entries"])
    assert not days[date(2026, 10, 6)]["entries"]
    friday, saturday = (days[date(2026, 10, day)]["entries"] for day in (2, 3))
    assert {item["id"]: item["month_lane"] for item in friday} == {
        item["id"]: item["month_lane"] for item in saturday
    }
    monday = days[date(2026, 10, 5)]["entries"][0]
    assert monday["continues_before"] and not monday["continues_after"]
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule?view=month&date_value=2026-10-01")
        assert page.status_code == 200
        assert 'personal-period-event type-personal continues-before continues-after' in page.text
        assert '09/30 09:00–10/06 00:00' in page.text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_month_calendar_shows_later_lanes_even_when_earlier_tasks_have_ended():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    for index in range(4):
        service.create_manual(
            title=f"周内任务 {index}", event_type="personal", skip_weekends=False, confirm_overlap=True,
            start_at=datetime(2026, 10, 26, 9, tzinfo=zone),
            end_at=datetime(2026, 10, 31, 0, tzinfo=zone),
        )
    continuing = service.create_manual(
        title="周末仍持续的任务", event_type="personal", skip_weekends=False, confirm_overlap=True,
        start_at=datetime(2026, 10, 27, 9, tzinfo=zone),
        end_at=datetime(2026, 11, 6, 18, tzinfo=zone),
    )
    context = _dashboard_context(service, date(2026, 10, 1), "month")
    days = {day["date"]: day for day in context["calendar_days"]}
    for day in (date(2026, 10, 31), date(2026, 11, 1)):
        assert len(days[day]["entries"]) == 1
        assert days[day]["entries"][0]["month_lane"] == 4
        assert days[day]["month_lane_count"] == 5
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule?view=month&date_value=2026-10-01")
        assert page.status_code == 200
        assert f'grid-row: 5;" href="/my-schedule/events/{continuing.id}"' in page.text
        assert 'grid-template-rows: repeat(5, 20px)' in page.text
        assert "另有 " not in page.text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_week_timeline_splits_overnight_events_at_day_and_week_boundaries():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    service.create_manual(
        title="跨周任务", event_type="personal",
        start_at=datetime(2026, 10, 11, 23, tzinfo=zone),
        end_at=datetime(2026, 10, 12, 1, tzinfo=zone),
    )
    service.create_manual(
        title="跨天任务", event_type="personal",
        start_at=datetime(2026, 10, 12, 23, tzinfo=zone),
        end_at=datetime(2026, 10, 13, 1, tzinfo=zone),
    )
    monday_context = _dashboard_context(service, date(2026, 10, 12), "week")
    monday_segment = monday_context["calendar_days"][0]["week_segments"][0]
    monday_late_segment = monday_context["calendar_days"][0]["week_segments"][1]
    tuesday_segment = monday_context["calendar_days"][1]["week_segments"][0]
    assert (monday_segment["start_minutes"], monday_segment["duration_minutes"]) == (0, 60)
    assert monday_segment["continues_before"] is True
    assert (monday_late_segment["start_minutes"], monday_late_segment["duration_minutes"]) == (1380, 60)
    assert monday_late_segment["continues_after"] is True
    assert (tuesday_segment["start_minutes"], tuesday_segment["duration_minutes"]) == (0, 60)
    assert tuesday_segment["continues_before"] is True
    day_start = _dashboard_context(service, date(2026, 10, 12), "day")
    day_next = _dashboard_context(service, date(2026, 10, 13), "day")
    assert day_start["end_hour"] == 24
    assert any(item["title"] == "跨天任务" and item["duration_minutes"] == 60
               for item in day_start["entries"])
    assert any(item["title"] == "跨天任务" and item["start_minutes"] == 0
               for item in day_next["entries"])
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            sunday = client.get("/my-schedule?view=week&date_value=2026-10-11")
            monday = client.get("/my-schedule?view=week&date_value=2026-10-12")
        assert sunday.status_code == monday.status_code == 200
        assert 'data-calendar-period-date>10-05 — 10-11<' in sunday.text
        assert 'data-calendar-period-meta>1 项安排<' in sunday.text
        assert '延续到次日' in sunday.text
        assert '从前一天延续' in monday.text
        assert 'data-calendar-period-date>10-12 — 10-18<' in monday.text
        assert 'data-calendar-period-meta>2 项安排<' in monday.text
        assert '延续到次日' in monday.text
        assert '从前一天延续' in monday.text
        assert monday.text.count('class="calendar-task-arrow to-right"') == 1
        assert monday_late_segment['board_row'] == tuesday_segment['board_row']
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_personal_invitation_preview_and_interview_workspace():
    profile = MemoryMyResumeMapper()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    app.dependency_overrides[get_my_resume_mapper] = lambda: profile
    raw = "会议主题：后端面试\n面试时间：2026/10/02 13:00-14:00\n"
    try:
        with TestClient(app) as client:
            preview = client.post("/my-schedule/parse", data={"raw_text": raw})
            assert preview.status_code == 200
            assert "后端面试" in preview.text
            assert service.list_events() == []
            saved = client.post("/my-schedule/events", data={
                "source": "invitation", "raw_text": raw, "title": "后端面试",
                "event_type": "interview", "start_at": "2026-10-02T13:00",
                "end_at": "2026-10-02T14:00", "timezone": "Asia/Shanghai",
            }, follow_redirects=False)
            assert saved.status_code == 303
            assert saved.headers["location"] == "/my-schedule?view=day&date_value=2026-10-02"
            workspace = client.get("/my-schedule/interviews?date_value=2026-10-02")
            assert workspace.status_code == 200
            assert "后端面试" in workspace.text
            assert "我的简历" in workspace.text
            assert 'class="my-interviews-main"' in workspace.text
            assert 'class="my-interview-layout"' in workspace.text
            assert 'class="date-tabs-row"' in workspace.text
            assert 'data-date-scope' not in workspace.text
            assert 'class="plan-group-title today"' in workspace.text
            assert 'class="plan-group-title finished"' in workspace.text
            event = service.list_events()[0]
            assert f'href="/my-schedule/interviews/{event.id}"' in workspace.text
            questions = client.get(f"/my-schedule/interviews/{event.id}")
            assert questions.status_code == 200
            assert 'class="card my-resume-panel"' in questions.text
            assert 'class="card interview-questions-panel"' in questions.text
            assert "还没有问题记录" in questions.text
            assert "返回面试计划" in questions.text
            assert 'class="card schedule-group"' not in questions.text
            assert 'class="card my-plan-panel"' not in questions.text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)
        app.dependency_overrides.pop(get_my_resume_mapper, None)


def test_personal_interview_resume_keeps_full_page_view_but_loads_pdf_independently(tmp_path):
    profile = MemoryMyResumeMapper()
    resumes = MemoryResumeMapper()
    saved = resumes.save(Resume(file_name="sample.pdf", pdf_path="sample.pdf", page_count=1))
    profile.save(MyResumeProfile(resume_id=saved.id))
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    app.dependency_overrides[get_my_resume_mapper] = lambda: profile
    app.dependency_overrides[get_resume_parser_service] = lambda: ResumeParserService(
        resume_mapper=resumes, storage_dir=tmp_path,
    )
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule/interviews")
            assert page.status_code == 200
            assert 'class="card my-resume-panel"' in page.text
            assert 'class="own-resume-a4"' in page.text
            assert 'class="resume-replace-form"' in page.text
            assert 'data-resume-file hidden' in page.text
            assert 'data-resume-cache' in page.text and '打开简历助手' in page.text
            assert '/resumes/' + saved.id + '/pdf' not in page.text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)
        app.dependency_overrides.pop(get_my_resume_mapper, None)
        app.dependency_overrides.pop(get_resume_parser_service, None)


def test_personal_overlap_saves_and_reports_conflicts_from_form():
    profile = MemoryMyResumeMapper()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    service.create_manual(
        title="课程", event_type="course",
        start_at=datetime(2026, 10, 2, 9, tzinfo=ZoneInfo("Asia/Shanghai")),
        end_at=datetime(2026, 10, 2, 10, tzinfo=ZoneInfo("Asia/Shanghai")),
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    form = {
        "source": "manual", "title": "笔试", "event_type": "exam",
        "start_at": "2026-10-02T09:30", "end_at": "2026-10-02T10:30",
        "timezone": "Asia/Shanghai",
    }
    try:
        with TestClient(app) as client:
            saved = client.post("/my-schedule/events", data=form, follow_redirects=False)
            assert saved.status_code == 303
            query = parse_qs(urlparse(saved.headers["location"]).query)
            assert query["overlap"] == ["课程"]
            assert query["overlap_action"] == ["create"]
            assert len(service.list_events()) == 2
            page = client.get("/my-schedule/new")
            assert "data-overlap-dialog" not in page.text
            assert 'name="confirm_overlap"' not in page.text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_personal_overlap_edit_saves_and_reports_conflicts_from_form():
    profile = MemoryMyResumeMapper()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    zone = ZoneInfo("Asia/Shanghai")
    service.create_manual(
        title="课程", event_type="course",
        start_at=datetime(2026, 10, 2, 9, tzinfo=zone),
        end_at=datetime(2026, 10, 2, 10, tzinfo=zone),
    )
    event = service.create_manual(
        title="笔试", event_type="exam",
        start_at=datetime(2026, 10, 2, 11, tzinfo=zone),
        end_at=datetime(2026, 10, 2, 12, tzinfo=zone),
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    form = {
        "title": "笔试", "event_type": "exam",
        "start_at": "2026-10-02T09:30", "end_at": "2026-10-02T10:30",
        "timezone": "Asia/Shanghai",
    }
    try:
        with TestClient(app) as client:
            saved = client.post(f"/my-schedule/events/{event.id}/edit", data=form, follow_redirects=False)
            assert saved.status_code == 303
            query = parse_qs(urlparse(saved.headers["location"]).query)
            assert query["overlap"] == ["课程"]
            assert query["overlap_action"] == ["edit"]
            assert service.get_event(event.id).start_at == datetime(2026, 10, 2, 9, 30, tzinfo=zone)
            edit_page = client.get(f"/my-schedule/events/{event.id}/edit")
            assert "data-overlap-dialog" not in edit_page.text
            assert 'name="confirm_overlap"' not in edit_page.text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_completed_filter_only_changes_calendar_views():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    event = service.create_manual(
        title="已完成任务", event_type="personal",
        start_at=datetime(2026, 10, 27, 9, tzinfo=zone),
        end_at=datetime(2026, 10, 27, 10, tzinfo=zone),
    )
    service.set_event_completed(event.id, True)
    for view in ("day", "week", "month"):
        context = _dashboard_context(service, date(2026, 10, 27), view, show_completed=False)
        assert not context["entries"]
        assert all(not day["entries"] and not day["week_segments"] for day in context["calendar_days"])
        assert _dashboard_context(service, date(2026, 10, 27), view)["period_title"].endswith("1 项安排")


def test_ordinary_meeting_invitation_has_no_resume():
    from unittest.mock import Mock
    profile = Mock()
    service = PersonalScheduleService(MemoryPersonalEventMapper(), profile)
    raw = ("会议主题: aistack产品介绍\n会议时间: 2026/11/03 10:00-11:00\n"
           "点击链接直接加入会议:\nhttps://xin.asiainfo.com/t/QGVBnUvx\n会议 ID: 564 391 942")
    event = service.from_invitation(raw)
    assert event.title == "aistack产品介绍"
    assert event.type == "meeting"
    assert event.start_at.isoformat() == "2026-11-03T10:00:00+08:00"
    assert event.end_at.isoformat() == "2026-11-03T11:00:00+08:00"
    assert str(event.meeting_url) == "https://xin.asiainfo.com/t/QGVBnUvx"
    assert event.room_number == "564391942"
    assert event.resume_id is None and event.position is None
    profile.get.assert_not_called()
    service.save_event(event)
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            preview = client.post("/my-schedule/parse", data={"raw_text": raw})
            assert preview.status_code == 200
            assert 'data-invitation-form' in preview.text
            detail = client.get(f"/my-schedule/events/{event.id}")
            assert detail.status_code == 200
            assert 'data-resume-cache' not in detail.text
            assert 'href="https://xin.asiainfo.com/t/QGVBnUvx" target="_blank" rel="noopener noreferrer">点击入会</a>' in detail.text
            assert '564391942' in detail.text
            redirected = client.get(f"/my-schedule/interviews/{event.id}", follow_redirects=False)
            assert redirected.status_code == 303
            assert redirected.headers["location"] == f"/my-schedule/events/{event.id}"
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_meeting_link_survives_invitation_save_and_edit():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    raw = "会议主题: 示例会议\n会议时间: 2026/11/03 10:00-11:00\nhttps://example.com/join\n会议 ID: 123 456 789"
    try:
        with TestClient(app) as client:
            fields = {"source": "invitation", "raw_text": raw, "title": "示例会议", "event_type": "meeting",
                      "start_at": "2026-11-03T10:00", "end_at": "2026-11-03T11:00",
                      "meeting_url": "https://example.com/join"}
            assert client.post("/my-schedule/events", data=fields, follow_redirects=False).status_code == 303
            event = service.list_events()[0]
            assert str(event.meeting_url) == "https://example.com/join"
            detail = client.get(f"/my-schedule/events/{event.id}")
            assert 'href="https://example.com/join"' in detail.text and "点击入会" in detail.text
            assert "123456789" in detail.text
            assert 'data-resume-cache' not in detail.text
            assert client.post(f"/my-schedule/events/{event.id}/edit", data={**fields, "title": "更新会议"}, follow_redirects=False).status_code == 303
            assert str(service.get_event(event.id).meeting_url) == "https://example.com/join"
            assert "点击入会" in client.get(f"/my-schedule/events/{event.id}").text
            plain = service.create_manual(title="无链接会议", event_type="meeting",
                       start_at=datetime(2026,11,4,10), end_at=datetime(2026,11,4,11))
            assert "点击入会" not in client.get(f"/my-schedule/events/{plain.id}").text
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_skip_weekends_form_and_calendar_roundtrip():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            fields = {"event_type": "personal", "title": "工作日任务", "start_at": "2026-11-06T08:00",
                      "end_at": "2026-11-10T18:00", "skip_weekends": "true"}
            assert client.post("/my-schedule/events", data=fields, follow_redirects=False).status_code == 303
            task = service.list_events()[0]
            assert task.skip_weekends
            for view in ["day", "week", "month"]:
                ctx = _dashboard_context(service, date(2026,11,7), view)
                if view == "day":
                    assert not ctx["entries"]
                else:
                    for day in ctx["calendar_days"]:
                        if day["date"].weekday() >= 5:
                            assert not day["entries"] and not day["week_segments"]
            assert _dashboard_context(service, date(2026,11,9))["entries"]
            # A weekend task does not conflict with a task that skips weekends.
            weekend = service.create_manual(title="周末任务", event_type="personal",
                      start_at=datetime(2026,11,7,10), end_at=datetime(2026,11,7,11), skip_weekends=True)
            assert weekend.skip_weekends is False
            fields.pop("skip_weekends")
            fields["confirm_overlap"] = "true"
            assert client.post(f"/my-schedule/events/{task.id}/edit", data=fields, follow_redirects=False).status_code == 303
            assert not service.get_event(task.id).skip_weekends
            assert len(_dashboard_context(service, date(2026,11,7))["entries"]) == 2
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_wecom_preview_preserves_retry_and_does_not_create_event():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            calendar = client.get("/my-schedule").text
            local_form = calendar.split('<template id="local-event-form-template">', 1)[1].split("</template>", 1)[0]
            assert 'formaction="/my-schedule/parse"' in local_form
            for escaped in (False, True):
                sep = "\\\r\n" if escaped else "\n"
                url = "https://work.weixin.qq.com/webapp/tm/example"
                raw = sep.join(["会议主题：12.15AI开发实习生-测试", "会议时间：2026/12/15 10:00-10:30",
                                "发起人：示例", "", "点击链接加入会议或直接入会：",
                                url.replace(":", "\\:") if escaped else url])
                preview = client.post("/my-schedule/parse", data={"raw_text": raw, "event_type": "meeting"})
                assert preview.status_code == 200
                for value in ("12.15AI开发实习生-测试", "2026-12-15T10:00", "2026-12-15T10:30", "企业微信会议", url):
                    assert f'value="{value}"' in preview.text
            failed = client.post("/my-schedule/parse", data={"raw_text": "缺少时间", "event_type": "meeting"})
            assert failed.status_code == 422
            assert 'data-invitation-form hidden' not in failed.text.split('<template id="local-event-form-template">')[0]
            assert "缺少时间" in failed.text
            assert not service.list_events()
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_invitation_parse_json_stays_in_place_and_does_not_create_event():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    raw = "会议主题：12.15AI开发实习生-测试\n会议时间：2026/12/15 10:00-10:30\n"
    form = {
        "raw_text": raw,
        "event_type": "meeting",
        "title": "先填的标题",
        "note": "先填的备注",
        "start_at": "2026-12-16T09:00",
        "end_at": "2026-12-16T10:00",
        "timezone": "Asia/Shanghai",
        "priority": "12",
        "reminder_offsets_minutes": ["10", "30"],
    }
    try:
        with TestClient(app) as client:
            preview = client.post("/my-schedule/parse", data=form, headers={"Accept": "application/json"})
            assert preview.status_code == 200
            assert preview.headers["cache-control"] == "no-store"
            event = preview.json()["event"]
            assert event["title"] == "12.15AI开发实习生-测试"
            assert event["event_type"] == "meeting"
            assert event["start_at"] == "2026-12-15T10:00"
            assert event["end_at"] == "2026-12-15T10:30"
            assert event["timezone"] == "Asia/Shanghai"
            assert "source" not in event and "raw_text" not in event

            failed = client.post("/my-schedule/parse", data={**form, "raw_text": "缺少时间"},
                                 headers={"Accept": "application/json"})
            assert failed.status_code == 422
            assert failed.headers["cache-control"] == "no-store"
            assert "未识别到会议时间" in failed.json()["detail"]
            assert service.list_events() == []
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_invitation_parse_failure_html_keeps_submitted_fields():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            failed = client.post("/my-schedule/parse", data={
                "raw_text": "缺少时间",
                "event_type": "interview",
                "title": "先填的标题",
                "note": "先填的备注",
                "start_at": "2026-12-16T09:00",
                "end_at": "2026-12-16T10:00",
                "timezone": "Asia/Shanghai",
                "priority": "12",
                "reminder_offsets_minutes": ["10", "30"],
                "reference_title": "参考资料",
                "reference_url": "https://example.com/a",
            })
            assert failed.status_code == 422
            page = failed.text.split('<template id="local-event-form-template">')[0]
            assert "缺少时间" in page
            assert 'value="先填的标题"' in page
            assert "先填的备注" in page
            assert 'name="start_at" value="2026-12-16T09:00"' in page
            assert 'name="priority" min="1" max="20" step="1" value="12"' in page
            assert 'value="10" checked' in page and 'value="30" checked' in page
            assert 'value="参考资料"' in page and 'value="https://example.com/a"' in page
            assert "未识别到会议时间" in page
            assert service.list_events() == []
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_deadline_tones_exclude_inactive_occurrences_and_recompute_on_defer():
    from app.controller.personal_schedule_controller import _deadline_tone, _event_view
    from app.model.personal_event import PersonalEvent

    now = datetime(2026, 12, 18, 14, tzinfo=ZoneInfo("Asia/Shanghai"))
    assert [_deadline_tone(hours * 3600) for hours in (73, 72, 24, 6, 1, -1)] == [
        "", "soon", "today", "urgent", "imminent", "imminent"]
    event = PersonalEvent(title="任务", type="personal", start_at=now - timedelta(days=2),
                          end_at=now + timedelta(hours=5), priority=12)
    view = _event_view(event, now)
    assert view["deadline_tone"] == "urgent"
    assert view["deadline_at"] == event.end_at.timestamp() * 1000
    assert view["priority"] == 12
    assert view["auto_priority"] == 27
    assert view["effective_priority"] == 27
    for changes in ({"completed_at": now}, {"cancelled_at": now}, {"id": event.id + "~2026-12-18"}):
        inactive = _event_view(event.model_copy(update=changes), now)
        assert inactive["deadline_at"] is None
        assert inactive["auto_priority"] is None
        assert inactive["effective_priority"] == 12
    overdue = event.model_copy(update={"end_at": now - timedelta(hours=1)})
    assert _event_view(overdue, now)["deadline_tone"] == "imminent"
    assert _event_view(overdue, now)["auto_priority"] == 30
    assert _event_view(overdue, now)["effective_priority"] == 30
    recovered = overdue.model_copy(update={"end_at": now + timedelta(days=4)})
    assert _event_view(recovered, now)["deadline_tone"] == ""
    assert _event_view(recovered, now)["auto_priority"] is None
    assert _event_view(recovered, now)["effective_priority"] == 12


def test_auto_priority_maps_remaining_time_to_display_only_21_to_30():
    from app.controller.personal_schedule_controller import _auto_priority

    assert [_auto_priority(hours * 3600) for hours in (72, 48, 36, 24, 18, 12, 6, 3, 2, 1)] == [
        21, 22, 23, 24, 25, 26, 27, 28, 29, 30]
    assert _auto_priority(0) == 30
    assert _auto_priority(-1) == 30
    assert _auto_priority(72 * 3600 + 1) is None
    assert _auto_priority(48 * 3600 + 1) == 21
    assert _auto_priority(48 * 3600) == 22


def test_calendar_normal_background_uses_light_blue():
    css = Path("app/static/css/personal_calendar_workspace.css").read_text(encoding="utf-8")
    assert "var(--deadline-fill, #EAF2FF)" in css
    assert ".deadline-normal { background: #EAF2FF; }" in css


def test_calendar_top_fold_uses_a_thin_grey_handle_and_hides_the_toolbar_when_short():
    css = Path("app/static/css/personal_calendar_workspace.css").read_text(encoding="utf-8")
    # The folded top leaves only a thin grey 展开顶部 strip; the open top hides it
    # and keeps 收起顶部 in the subtoolbar.
    assert ".calendar-top-expand { position: sticky; top: 0;" in css
    assert "body.personal-dashboard-page.calendar-top-collapsed .calendar-top-expand { display: flex; }" in css
    assert "body.personal-dashboard-page.calendar-top-collapsed .calendar-top-collapse { display: none; }" in css
    assert "body.personal-dashboard-page.calendar-top-collapsed .calendar-workspace-subtoolbar { display: none; }" in css
    assert "body.personal-dashboard-page.calendar-top-collapsed .calendar-workspace-toolbar { display: none; }" in css
    # Quarter-screen windows on large displays are short, so the compact pager and
    # the folded toolbar follow the height as well as the width.
    assert "@media (max-width: 700px), (max-height: 480px)" in css
    assert "@media(max-width:640px), (max-height:480px)" in css
    # The all/incomplete filter sits on the calendar content, not in the top bar.
    assert ".calendar-filter-bar { display: flex;" in css
    assert ".calendar-filter-toggle { display: inline-flex;" in css
    # Wide screens keep a compact pager row; the date block owns real width and spacing.
    assert "body.personal-dashboard-page.calendar-top-collapsed .calendar-idea-action" in css
    assert "min-width: 196px; padding: 6px 18px" in css
    assert "gap: 8px 24px" in css
    assert ".personal-dashboard-page .personal-calendar { padding: 0; overflow: clip; }" in css


def test_dashboard_renders_effective_priority_and_manual_border_in_every_view():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    ending = service.create_manual(
        title="临期任务", event_type="personal", priority=5,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(hours=5),
    )
    far = service.create_manual(
        title="远期任务", event_type="personal", priority=12, confirm_overlap=True,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(days=4),
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            for view in ("day", "week", "month"):
                page = client.get(f"/my-schedule?view={view}&date_value={now.date().isoformat()}").text
                ending_tag = re.search(r'<a[^>]*data-priority="27"[^>]*>', page).group(0)
                assert 'data-manual-priority="5"' in ending_tag
                assert 'data-auto-priority="1"' in ending_tag
                far_tag = re.search(r'<a[^>]*data-priority="12"[^>]*>', page).group(0)
                assert 'data-manual-priority="12"' in far_tag
                assert "data-auto-priority" not in far_tag
                assert "--event-priority: 5;" in page
                assert "--event-priority: 12;" in page
                assert "优先级 27" in page
                assert "优先级 12" in page
    finally:
        app.dependency_overrides.clear()


def test_effective_priority_orders_overlapping_columns_and_week_board_rows():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    auto = service.create_manual(
        title="临期任务", event_type="personal", priority=5, confirm_overlap=True,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(hours=5),
    )
    manual = service.create_manual(
        title="手动高优先级", event_type="personal", priority=20, confirm_overlap=True,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(days=4),
    )
    context = _dashboard_context(service, now.date(), "day")
    entries = {item["id"]: item for item in context["entries"]}
    assert entries[auto.id]["column"] == 1
    assert entries[manual.id]["column"] == 2
    week = _dashboard_context(service, now.date(), "week")
    segments = {item["id"]: item for day in week["calendar_days"] for item in day["week_segments"]}
    assert segments[auto.id]["board_row"] < segments[manual.id]["board_row"]


def test_week_board_collapses_to_five_rows_and_offers_a_toggle():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    monday = now.date() - timedelta(days=now.weekday())
    for index in range(7):
        day = monday + timedelta(days=index)
        service.create_manual(
            title=f"折叠任务{index + 1}", event_type="personal", priority=10 + index,
            start_at=datetime(day.year, day.month, day.day, 10, tzinfo=zone),
            end_at=datetime(day.year, day.month, day.day, 11, tzinfo=zone),
        )
    context = _dashboard_context(service, monday, "week")
    assert context["board_active_row_count"] == 7
    assert context["board_collapsed"] is True
    assert context["board_visible_rows"] == 5
    assert len(context["board_visible_row_numbers"]) == 5
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get(f"/my-schedule?view=week&date_value={monday.isoformat()}").text
        assert 'id="calendar-board-columns"' in page
        assert 'style="--board-rows: 5;"' in page
        toggle = re.search(r'<button[^>]*data-board-toggle[^>]*>[^<]*</button>', page)
        assert toggle is not None
        assert 'aria-expanded="false"' in toggle.group()
        assert 'aria-controls="calendar-board-columns"' in toggle.group()
        assert "展开全部 7 行" in toggle.group()
        assert page.count("is-row-hidden") == 2
    finally:
        app.dependency_overrides.clear()


def test_week_board_with_five_or_fewer_rows_has_no_collapse_toggle():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    monday = now.date() - timedelta(days=now.weekday())
    for index in range(3):
        day = monday + timedelta(days=index)
        service.create_manual(
            title=f"少量任务{index + 1}", event_type="personal", priority=10 + index,
            start_at=datetime(day.year, day.month, day.day, 9, tzinfo=zone),
            end_at=datetime(day.year, day.month, day.day, 10, tzinfo=zone),
        )
    context = _dashboard_context(service, monday, "week")
    assert context["board_active_row_count"] == 3
    assert context["board_collapsed"] is False
    assert context["board_visible_rows"] == 3
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get(f"/my-schedule?view=week&date_value={monday.isoformat()}").text
        assert 'style="--board-rows: 3;"' in page
        assert "data-board-toggle" not in page
        assert "is-row-hidden" not in page
    finally:
        app.dependency_overrides.clear()


def test_week_board_collapse_counts_only_incomplete_rows():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    monday = now.date() - timedelta(days=now.weekday())
    events = []
    for index in range(8):
        day = monday + timedelta(days=index % 7)
        events.append(service.create_manual(
            title=f"过滤任务{index + 1}", event_type="personal", priority=10 + index,
            confirm_overlap=True,
            start_at=datetime(day.year, day.month, day.day, 12, tzinfo=zone),
            end_at=datetime(day.year, day.month, day.day, 13, tzinfo=zone),
        ))
    service.set_event_completed(events[0].id, True)
    service.update_event(events[1].id, confirm_overlap=True, cancelled_at=now)
    context = _dashboard_context(service, monday, "week")
    assert context["board_active_row_count"] == 6
    assert context["board_collapsed"] is True
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get(f"/my-schedule?view=week&date_value={monday.isoformat()}").text
        toggle = re.search(r'<button[^>]*data-board-toggle[^>]*>[^<]*</button>', page)
        assert toggle is not None
        assert "展开全部 6 行" in toggle.group()
        assert 'aria-expanded="false"' in toggle.group()
        assert " hidden" not in toggle.group()
    finally:
        app.dependency_overrides.clear()


def test_week_board_toggle_exists_when_only_completed_rows_are_hidden():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    monday = now.date() - timedelta(days=now.weekday())
    events = []
    for index in range(7):
        day = monday + timedelta(days=index)
        events.append(service.create_manual(
            title=f"完成过滤任务{index + 1}", event_type="personal", priority=10 + index,
            start_at=datetime(day.year, day.month, day.day, 12, tzinfo=zone),
            end_at=datetime(day.year, day.month, day.day, 13, tzinfo=zone),
        ))
    for event in events[:3]:
        service.set_event_completed(event.id, True)
    context = _dashboard_context(service, monday, "week")
    assert context["board_row_count"] == 7
    assert context["board_active_row_count"] == 4
    assert context["board_collapsed"] is False
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get(f"/my-schedule?view=week&date_value={monday.isoformat()}").text
        toggle = re.search(r'<button[^>]*data-board-toggle[^>]*>[^<]*</button>', page)
        assert toggle is not None
        assert " hidden>" in toggle.group()
        assert "展开全部 4 行" in toggle.group()
        assert "is-row-hidden" not in page
    finally:
        app.dependency_overrides.clear()


def test_week_board_ssr_rows_skip_hidden_completed_rows():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    monday = now.date() - timedelta(days=now.weekday()) + timedelta(days=28)
    for index in range(6):
        day = monday + timedelta(days=index)
        service.create_manual(
            title=f"行映射任务{index + 1}", event_type="personal", priority=10 + index,
            start_at=datetime(day.year, day.month, day.day, 10, tzinfo=zone),
            end_at=datetime(day.year, day.month, day.day, 11, tzinfo=zone),
        )
    completed = service.create_manual(
        title="行映射已完成", event_type="personal", priority=20,
        start_at=datetime(monday.year, monday.month, monday.day, 8, tzinfo=zone),
        end_at=datetime(monday.year, monday.month, monday.day, 9, tzinfo=zone),
    )
    service.set_event_completed(completed.id, True)
    context = _dashboard_context(service, monday, "week")
    assert context["board_row_count"] == 7
    assert context["board_active_row_count"] == 6
    assert context["board_collapsed"] is True
    assert context["board_visible_rows"] == 5
    assert context["board_display_rows"][1] == 1
    assert context["board_display_rows"][6] == 5
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get(f"/my-schedule?view=week&date_value={monday.isoformat()}").text
        assert 'style="--board-rows: 5;"' in page
        toggle = re.search(r'<button[^>]*data-board-toggle[^>]*>[^<]*</button>', page)
        assert toggle is not None and "展开全部 6 行" in toggle.group()
    finally:
        app.dependency_overrides.clear()


def test_quick_calendar_starts_collapsed_with_a_toolbar_toggle():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule?view=week").text
        assert 'class="personal-layout has-quick-calendar quick-calendar-collapsed"' in page
        aside = re.search(r'<aside class="personal-quick-calendar"[^>]*>', page)
        assert aside is not None and " hidden>" in aside.group()
        toggle = re.search(r'<button[^>]*data-quick-calendar-toggle[^>]*>', page)
        assert toggle is not None
        assert 'aria-expanded="false"' in toggle.group()
        assert 'aria-label="展开快速跳转日历"' in toggle.group()
        assert 'aria-controls="personal-quick-calendar"' in toggle.group()
        assert '<div class="quick-calendar-backdrop" data-quick-calendar-backdrop hidden></div>' in page
        assert "data-quick-calendar-close" in page
    finally:
        app.dependency_overrides.clear()


def test_pager_date_block_shows_date_weekday_and_count_on_separate_lines():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    for day in (21, 22, 23):
        service.create_manual(
            title=f"紧凑任务{day}", event_type="personal", priority=10,
            start_at=datetime(2026, 12, day, 9, tzinfo=zone),
            end_at=datetime(2026, 12, day, 10, tzinfo=zone),
        )
    day_context = _dashboard_context(service, date(2026, 12, 22), "day")
    week_context = _dashboard_context(service, date(2026, 12, 22), "week")
    month_context = _dashboard_context(service, date(2026, 12, 22), "month")
    assert day_context["period_date"] == "2026-12-22"
    assert day_context["period_meta"] == "1 项安排"
    assert day_context["selected_weekday"] == "星期二"
    assert week_context["period_date"] == "12-21 — 12-27"
    assert week_context["period_meta"] == "3 项安排"
    assert month_context["period_date"] == ""
    assert month_context["period_meta"] == "3 项安排"
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            day = client.get("/my-schedule?view=day&date_value=2026-12-22").text
            week = client.get("/my-schedule?view=week&date_value=2026-12-22").text
            month = client.get("/my-schedule?view=month&date_value=2026-12-22").text
        # Day view: date, weekday and count each on their own line.
        assert ('<div class="calendar-date-block"><strong>2026-12-22</strong>'
                '<span class="calendar-date-value" data-calendar-period-date>'
                '星期二</span>'
                '<span class="calendar-period-meta" data-calendar-period-meta>'
                '1 项安排</span></div>') in day
        assert '2026-12-22 星期二' not in day  # no single-line duplicate of the old detail title
        assert '2026 / 12 / 22' not in day
        # Week and month keep their existing lines and never gain a weekday.
        assert ('<div class="calendar-date-block"><strong>2026 年 12 月</strong>'
                '<span class="calendar-date-value" data-calendar-period-date>'
                '12-21 — 12-27</span>'
                '<span class="calendar-period-meta" data-calendar-period-meta>'
                '3 项安排</span></div>') in week
        assert '2026-12-21 — 12-27' not in week
        assert ('<div class="calendar-date-block"><strong>2026 年 12 月</strong>'
                '<span class="calendar-date-value" data-calendar-period-date></span>'
                '<span class="calendar-period-meta" data-calendar-period-meta>'
                '3 项安排</span></div>') in month
        assert '2026 年 12 月 · 3 项安排' not in month
        # Week and month keep the month title on the first line.
        assert week.count("2026 年 12 月") == 1
        assert month.count("2026 年 12 月") == 1
    finally:
        app.dependency_overrides.clear()


def test_calendar_top_can_fold_without_hiding_key_actions():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule?view=day&date_value=2026-12-22").text
        # The folded state is a thin grey 展开顶部 strip; the open state hides it and
        # puts 收起顶部 in the subtoolbar. Neither is the all/incomplete filter.
        expand = re.search(
            r'<button[^>]*class="calendar-top-expand"[^>]*data-top-toggle[^>]*>展开顶部</button>', page)
        assert expand is not None
        assert 'aria-expanded="false"' in expand.group()
        assert 'aria-controls="calendar-top-region"' in expand.group()
        assert "data-calendar-toggle" not in expand.group()
        collapse = re.search(
            r'<button[^>]*class="calendar-top-collapse"[^>]*data-top-toggle[^>]*>收起顶部</button>', page)
        assert collapse is not None
        assert 'aria-expanded="true"' in collapse.group()
        assert 'aria-controls="calendar-top-region"' in collapse.group()
        assert '<div class="calendar-top-region" id="calendar-top-region">' in page
        assert 'class="calendar-subtoolbar-hint"' in page
        # Key actions stay in the toolbar; the filter sits on the calendar content below it.
        toolbar = re.search(r'<div class="calendar-workspace-toolbar">.*?</div>\s*<div class="calendar-workspace-subtoolbar"', page, re.S)
        assert toolbar is not None
        for action in ("＋ 添加日程", "新点子", "data-quick-calendar-toggle", "personal-today-link",
                       "aria-label=\"日视图\"", "aria-label=\"周视图\"", "aria-label=\"月视图\""):
            assert action in toolbar.group()
        assert 'calendar-deadline-legend' not in toolbar.group()
        assert "data-calendar-toggle" not in toolbar.group()
        assert "data-top-toggle" not in toolbar.group()
        subtoolbar = re.search(r'<div class="calendar-workspace-subtoolbar"[^>]*>.*?</div>\s*</div>', page, re.S)
        assert subtoolbar is not None
        assert 'class="calendar-deadline-legend"' in subtoolbar.group()
        assert "data-calendar-toggle" not in subtoolbar.group()
        assert "data-top-toggle" in subtoolbar.group()  # the open-top 收起顶部 button
        filter_bar = re.search(r'<div class="calendar-filter-bar">(.*?)</div>', page, re.S)
        assert filter_bar is not None
        assert "data-calendar-toggle" in filter_bar.group(1)
        assert page.index('calendar-filter-bar') > page.index('calendar-top-region')
        # The default collapsed state is decided in the browser before first paint,
        # and now covers narrow (quarter-screen) windows as well.
        assert "calendar-top-collapsed" in page and "matchMedia" in page
        assert "(max-width: 1350px), (max-height: 480px)" in page
    finally:
        app.dependency_overrides.clear()


def test_calendar_toolbar_offers_browser_reminders_and_serves_the_worker():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            page = client.get("/my-schedule?view=day&date_value=2026-12-22").text
            worker = client.get("/personal-reminder-sw.js")
    finally:
        app.dependency_overrides.clear()
    toolbar = re.search(
        r'<div class="calendar-workspace-toolbar">.*?</div>\s*<div class="calendar-workspace-subtoolbar"',
        page, re.S)
    assert toolbar is not None
    assert 'data-browser-reminders' in toolbar.group()
    assert 'data-browser-reminders-toggle' in toolbar.group()
    assert 'data-browser-reminders-status' in toolbar.group()
    assert '浏览器提醒' in toolbar.group()
    assert 'aria-pressed="false"' in toolbar.group()
    assert '未开启' in toolbar.group()
    # The server toolbar and the cached local template both carry the control.
    assert page.count('data-browser-reminders-toggle') >= 2
    assert 'personal_reminders.js' in page
    assert page.index('personal_calendar_data.js') < page.index('personal_reminders.js')
    assert worker.status_code == 200
    assert worker.headers['content-type'].startswith('application/javascript')
    assert worker.headers.get('service-worker-allowed') == '/'
    assert 'notificationclick' in worker.text
    assert 'clients.openWindow' in worker.text


def test_same_effective_priority_breaks_ties_by_manual_priority():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    low = service.create_manual(
        title="低手动", event_type="personal", priority=5, confirm_overlap=True,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(hours=5),
    )
    high = service.create_manual(
        title="高手动", event_type="personal", priority=12, confirm_overlap=True,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(hours=5),
    )
    context = _dashboard_context(service, now.date(), "day")
    entries = {item["id"]: item for item in context["entries"]}
    assert entries[high.id]["column"] == 1
    assert entries[low.id]["column"] == 2


def test_month_view_keeps_start_time_order_instead_of_priority():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    day = date(2026, 12, 2)
    early = service.create_manual(
        title="早开始低优先级", event_type="personal", priority=2, confirm_overlap=True,
        start_at=datetime(2026, 12, 2, 9, tzinfo=zone), end_at=datetime(2026, 12, 2, 10, tzinfo=zone),
    )
    late = service.create_manual(
        title="晚开始高优先级", event_type="personal", priority=20, confirm_overlap=True,
        start_at=datetime(2026, 12, 2, 11, tzinfo=zone), end_at=datetime(2026, 12, 2, 12, tzinfo=zone),
    )
    context = _dashboard_context(service, day, "month")
    entries = next(item["entries"] for item in context["calendar_days"] if item["date"] == day)
    assert [item["id"] for item in entries] == [early.id, late.id]


def test_form_default_reminder_preserves_explicit_disabled_on_edit():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    event = service.create_manual(title="不提醒任务", event_type="personal",
                                  start_at=now, end_at=now + timedelta(hours=1), reminder_offsets_minutes=[])
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            new = client.get("/my-schedule/new").text.split('<template id="local-event-form-template">')[0]
            edit = client.get(f"/my-schedule/events/{event.id}/edit").text.split('<template id="local-event-form-template">')[0]
            assert re.search(r'name="reminder_offsets_minutes" value="0"[^>]*checked', new)
            assert not re.search(r'name="reminder_offsets_minutes" value="\d+"[^>]*checked', edit)
    finally:
        app.dependency_overrides.clear()


def test_reminder_channel_switches_parse_hidden_false_and_checkbox_true():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    base = {"source": "manual", "title": "渠道任务", "event_type": "personal",
            "start_at": "2026-10-02T09:00", "end_at": "2026-10-02T10:00",
            "timezone": "Asia/Shanghai"}
    try:
        with TestClient(app) as client:
            # Hidden false + checkbox true means enabled.
            enabled = client.post("/my-schedule/events", data={
                **base, "reminder_phone_enabled": ["false", "true"],
                "reminder_windows_enabled": ["false", "true"],
            }, follow_redirects=False)
            assert enabled.status_code == 303
            first = service.list_events()[0]
            assert first.reminder_phone_enabled is True
            assert first.reminder_windows_enabled is True
            # Only the hidden false means disabled.
            disabled = client.post("/my-schedule/events", data={
                **base, "title": "关闭渠道", "confirm_overlap": "true",
                "reminder_phone_enabled": "false", "reminder_windows_enabled": "false",
            }, follow_redirects=False)
            assert disabled.status_code == 303
            second = next(item for item in service.list_events() if item.title == "关闭渠道")
            assert second.reminder_phone_enabled is False
            assert second.reminder_windows_enabled is False
            # An old form that omits the fields keeps reminders on.
            legacy = client.post("/my-schedule/events", data={
                **base, "title": "旧表单", "confirm_overlap": "true",
            }, follow_redirects=False)
            assert legacy.status_code == 303
            third = next(item for item in service.list_events() if item.title == "旧表单")
            assert third.reminder_phone_enabled is True
            assert third.reminder_windows_enabled is True
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_reminder_channel_switches_edit_and_retry_page():
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(ZoneInfo("Asia/Shanghai")).replace(second=0, microsecond=0)
    event = service.create_manual(
        title="渠道编辑", event_type="personal",
        start_at=now, end_at=now + timedelta(hours=1),
        reminder_phone_enabled=False, reminder_windows_enabled=False,
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            edit_page = client.get(f"/my-schedule/events/{event.id}/edit").text.split(
                '<template id="local-event-form-template">')[0]
            assert "手机提醒" in edit_page and "WinApp 提醒" in edit_page
            phone = re.search(r'<input type="checkbox" name="reminder_phone_enabled" value="true"[^>]*>', edit_page)
            assert phone is not None and "checked" not in phone.group(0)
            windows = re.search(r'<input type="checkbox" name="reminder_windows_enabled" value="true"[^>]*>', edit_page)
            assert windows is not None and "checked" not in windows.group(0)
            saved = client.post(f"/my-schedule/events/{event.id}/edit", data={
                "title": "渠道编辑", "event_type": "personal",
                "start_at": now.strftime("%Y-%m-%dT%H:%M"),
                "end_at": (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
                "timezone": "Asia/Shanghai",
                "reminder_phone_enabled": ["false", "true"],
                "reminder_windows_enabled": "false",
            }, follow_redirects=False)
            assert saved.status_code == 303
            stored = service.get_event(event.id)
            assert stored.reminder_phone_enabled is True
            assert stored.reminder_windows_enabled is False
            # A validation failure keeps the submitted switch state on the retry page.
            retry = client.post(f"/my-schedule/events/{event.id}/edit", data={
                "title": "渠道编辑", "event_type": "personal",
                "start_at": "invalid", "end_at": "invalid",
                "timezone": "Asia/Shanghai",
                "reminder_phone_enabled": "false",
                "reminder_windows_enabled": ["false", "true"],
            })
            assert retry.status_code == 422
            page = retry.text.split('<template id="local-event-form-template">')[0]
            phone = re.search(r'<input type="checkbox" name="reminder_phone_enabled" value="true"[^>]*>', page)
            assert phone is not None and "checked" not in phone.group(0)
            windows = re.search(r'<input type="checkbox" name="reminder_windows_enabled" value="true"[^>]*>', page)
            assert windows is not None and "checked" in windows.group(0)
    finally:
        app.dependency_overrides.pop(get_personal_schedule_service, None)


def test_schedule_editor_uses_switches_for_reminder_and_repeat_options():
    with TestClient(app) as client:
        page = client.get("/my-schedule/new").text.split('<template id="local-event-form-template">')[0]
    for label in ("手机提醒", "WinApp 提醒", "开始时", "提前 10 分钟",
                  "添加为重复任务", "仅上班时间显示", "任务跳过周末"):
        assert label in page
    assert 'class="switch"' in page
    assert 'class="switch-track"' in page and 'class="switch-thumb"' in page
    assert 'name="reminder_phone_enabled" value="false"' in page
    assert 'name="reminder_windows_enabled" value="false"' in page
    assert re.search(r'name="reminder_phone_enabled" value="true"[^>]*checked', page)
    assert re.search(r'name="reminder_windows_enabled" value="true"[^>]*checked', page)
    css = Path("app/static/css/style.css").read_text(encoding="utf-8")
    for rule in (".switch {", ".switch-track {", ".switch-thumb {",
                 ".switch input:checked + .switch-track {",
                 ".switch input:focus-visible + .switch-track {"):
        assert rule in css


def test_detail_and_edit_hide_priority_controls_for_deadline_events():
    zone = ZoneInfo("Asia/Shanghai")
    service = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    now = datetime.now(zone)
    ending = service.create_manual(
        title="临期任务", event_type="personal", priority=5, confirm_overlap=True,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(hours=5),
    )
    far = service.create_manual(
        title="远期任务", event_type="personal", priority=12, confirm_overlap=True,
        start_at=now - timedelta(hours=1), end_at=now + timedelta(days=4),
    )
    app.dependency_overrides[get_personal_schedule_service] = lambda: service
    try:
        with TestClient(app) as client:
            ending_detail = client.get(f"/my-schedule/events/{ending.id}").text.split(
                '<template id="local-event-form-template">')[0]
            far_detail = client.get(f"/my-schedule/events/{far.id}").text.split(
                '<template id="local-event-form-template">')[0]
            ending_edit = client.get(f"/my-schedule/events/{ending.id}/edit").text.split(
                '<template id="local-event-form-template">')[0]
            far_edit = client.get(f"/my-schedule/events/{far.id}/edit").text.split(
                '<template id="local-event-form-template">')[0]
            for page in (ending_detail, ending_edit):
                assert "日程逼近结束日期，暂不允许调整优先级。" in page
                assert "保存优先级" not in page
                assert "data-priority-control" not in page
                assert 'name="priority"' not in page
            assert "优先级 27" in ending_detail
            assert "优先级 27" in ending_edit
            # The delete action sits beside the title and asks for confirmation.
            assert f'action="/my-schedule/events/{ending.id}/delete"' in ending_detail
            assert "data-delete-confirm" in ending_detail
            for page in (far_detail, far_edit):
                assert 'name="priority"' in page
                assert "日程逼近结束日期，暂不允许调整优先级。" not in page
            assert "保存优先级" in far_detail
            # Saving other fields without a priority field keeps the manual priority.
            saved = client.post(f"/my-schedule/events/{ending.id}/edit", data={
                "title": "临期任务改名", "event_type": "personal",
                "start_at": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
                "end_at": (now + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M"),
                "timezone": "Asia/Shanghai", "confirm_overlap": "true",
            }, follow_redirects=False)
            assert saved.status_code == 303
            updated = service.get_event(ending.id)
            assert updated.title == "临期任务改名"
            assert updated.priority == 5
    finally:
        app.dependency_overrides.clear()


def _profile_user(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="stats-profile@example.com",
                    password_hash=hash_password("stats-profile-password"),
                    email_verified=True)
    users.create_user(user)
    return app, user, events


def _seed_profile_stats(events, user):
    zone = ZoneInfo("Asia/Shanghai")
    today = datetime.now(zone).replace(hour=0, minute=0, second=0, microsecond=0)

    def at(day_offset, hour):
        return today + timedelta(days=day_offset, hours=hour)

    events.save(PersonalEvent(
        owner_id=user.id, title="今日完成", type="personal",
        start_at=at(0, 9), end_at=at(0, 10),
        created_at=at(0, 8), completed_at=at(0, 11),
    ))
    events.save(PersonalEvent(
        owner_id=user.id, title="今日未完成", type="personal",
        start_at=at(0, 11), end_at=at(0, 12), created_at=at(0, 8),
    ))
    events.save(PersonalEvent(
        owner_id=user.id, title="昨日过期", type="personal",
        start_at=at(-1, 9), end_at=at(-1, 10),
        created_at=at(-1, 8), expired_unfinished_at=at(0, 8),
    ))
    events.save(PersonalEvent(
        owner_id=user.id, title="明日任务", type="personal",
        start_at=at(1, 9), end_at=at(1, 10), created_at=at(0, 8),
    ))


def _stats_path_segments(path):
    """Split a stats SVG path into (start, control1, control2, end) cubic segments."""
    tokens = re.findall(r"[MLC]|-?\d+(?:\.\d+)?", path)
    segments = []
    index = 0
    current = None
    while index < len(tokens):
        command = tokens[index]
        index += 1
        if command == "M":
            current = (float(tokens[index]), float(tokens[index + 1]))
            index += 2
        elif command == "C":
            values = [float(value) for value in tokens[index:index + 6]]
            index += 6
            control_one = (values[0], values[1])
            control_two = (values[2], values[3])
            end = (values[4], values[5])
            segments.append((current, control_one, control_two, end))
            current = end
        else:
            raise AssertionError(f"unexpected path command {command}")
    return segments


def _assert_smooth_curve(path, expected_points, plot_top, plot_bottom):
    """A smooth curve uses C commands, hits every point and stays inside the plot."""
    assert path.startswith("M")
    assert "L" not in path
    segments = _stats_path_segments(path)
    assert len(segments) == len(expected_points) - 1
    assert segments[0][0] == expected_points[0]
    for index, (start, control_one, control_two, end) in enumerate(segments):
        assert start == expected_points[index]
        assert end == expected_points[index + 1]
        for _, y in (control_one, control_two):
            assert plot_top <= y <= plot_bottom
    # C1 continuity: both handles of an interior point share one tangent.
    for index in range(1, len(expected_points) - 1):
        point = expected_points[index]
        incoming = segments[index - 1][2]
        outgoing = segments[index][1]
        incoming_slope = (point[1] - incoming[1]) / (point[0] - incoming[0])
        outgoing_slope = (outgoing[1] - point[1]) / (outgoing[0] - point[0])
        # Coordinates are rounded to 2 decimals, so allow a sub-pixel tangent drift.
        assert abs(incoming_slope - outgoing_slope) <= 0.01 * max(1.0, abs(incoming_slope))


def test_profile_stats_dashboard_renders_svg_lines_legend_totals_and_switcher(tmp_path):
    app, user, events = _profile_user(tmp_path)
    _seed_profile_stats(events, user)
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, user.email, "stats-profile-password")
        page = client.get("/my-schedule/profile?stats_days=7")
    assert page.status_code == 200
    html = page.text
    nav = re.search(r'<nav class="account-profile-nav"[^>]*>(.*?)</nav>', html, re.S).group(1)
    assert re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', nav) == [
        ("#stats-dashboard", "统计看板"), ("#basic-settings", "基础设置"), ("#resume-models", "模型配置")]
    assert '<a href="#stats-dashboard" aria-current="location">统计看板</a>' in nav
    assert 'aria-current' not in re.search(r'<a href="#basic-settings"[^>]*>', nav).group(0)
    assert 'aria-current' not in re.search(r'<a href="#resume-models"[^>]*>', nav).group(0)
    assert 'id="stats-dashboard"' in html
    # The stats dashboard is the first section, above basic settings and model config.
    assert html.index('id="stats-dashboard"') < html.index('id="basic-settings"') < html.index('id="resume-models"')
    assert 'viewBox="0 0 720 260"' in html
    assert 'class="stats-chart"' in html
    assert html.count('class="stats-line ') == 4
    for tone in ("completed", "unfinished", "expired", "created"):
        assert f'class="stats-line stats-tone-{tone}"' in html
    for label in ("完成", "未完成", "过期未完成", "新建"):
        assert label in html
    assert 'class="stats-legend"' in html
    totals = re.search(r'<ul class="stats-totals".*?</ul>', html, re.S).group(0)
    assert re.findall(r'<strong class="stats-total-value">(\d+)</strong>', totals) == ["1", "1", "1", "4"]
    assert "时区 Asia/Shanghai" in html
    assert "· 7 天 ·" in html
    for option in (7, 30, 90):
        assert f'href="/my-schedule/profile?stats_days={option}#stats-dashboard"' in html
    active = re.search(r'<a href="/my-schedule/profile\?stats_days=7#stats-dashboard"[^>]*>', html).group(0)
    assert 'aria-current="true"' in active
    inactive = re.search(r'<a href="/my-schedule/profile\?stats_days=30#stats-dashboard"[^>]*>', html).group(0)
    assert 'aria-current="true"' not in inactive
    # 7 days render one point per series per day and all seven date labels.
    assert html.count('class="stats-point ') == 28
    assert html.count('text-anchor="middle"') == 7
    # Every series is a smooth cubic curve that passes through its seven data points.
    paths = re.findall(r'<path class="stats-line stats-tone-(\w+)" d="([^"]+)"', html)
    assert [tone for tone, _ in paths] == ["completed", "unfinished", "expired", "created"]
    circles = re.findall(
        r'<circle class="stats-point stats-tone-(\w+)" cx="([\d.]+)" cy="([\d.]+)"', html)
    assert len(circles) == 28
    points_by_tone = {}
    for tone, cx, cy in circles:
        points_by_tone.setdefault(tone, []).append((float(cx), float(cy)))
    for tone, path in paths:
        _assert_smooth_curve(path, points_by_tone[tone], 16, 226)
    # Hover hooks: embedded chart data, series markers, tooltip and script.
    assert 'data-stats-chart' in html
    assert re.search(
        r'<div class="stats-tooltip" data-stats-tooltip role="status" aria-live="polite" hidden></div>',
        html)
    assert 'js/personal_stats_chart.js' in html
    for tone in ("completed", "unfinished", "expired", "created"):
        assert f'data-series="{tone}"' in html
    data_match = re.search(
        r'<script type="application/json" id="stats-chart-data"[^>]*>(.*?)</script>', html, re.S)
    assert data_match is not None
    chart_data = json.loads(data_match.group(1))
    assert [item["key"] for item in chart_data["series"]] == [
        "completed", "unfinished", "expired", "created"]
    for item in chart_data["series"]:
        assert len(item["points"]) == 7
        assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", point["date"]) for point in item["points"])
        assert [point["value"] for point in item["points"]] == item["values"]
    assert chart_data["plot_top"] == 16 and chart_data["plot_bottom"] == 226


def test_profile_stats_dashboard_switches_7_30_90_and_clamps_range(tmp_path):
    app, user, events = _profile_user(tmp_path)
    _seed_profile_stats(events, user)
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, user.email, "stats-profile-password")
        for requested, expected in ((None, 30), (7, 7), (30, 30), (90, 90), (0, 1), (200, 90)):
            params = {} if requested is None else {"stats_days": requested}
            page = client.get("/my-schedule/profile", params=params)
            assert page.status_code == 200
            assert f"· {expected} 天 · 时区 Asia/Shanghai" in page.text
            assert '<a href="#stats-dashboard" aria-current="location">统计看板</a>' in page.text
            active = re.search(
                rf'<a href="/my-schedule/profile\?stats_days={expected}#stats-dashboard"[^>]*>', page.text)
            if expected in (7, 30, 90):
                assert active is not None and 'aria-current="true"' in active.group(0)
            else:
                assert 'aria-current="true"' not in page.text
            paths = re.findall(r'<path class="stats-line stats-tone-\w+" d="([^"]+)"', page.text)
            assert len(paths) == 4
            for path in paths:
                assert path.startswith("M") and "L" not in path
                assert path.count("C") == expected - 1


def test_profile_stats_dashboard_handles_empty_and_all_zero_data(tmp_path):
    app, user, _ = _profile_user(tmp_path)

    class _EmptyStatsService:
        def daily_stats(self, days):
            return {"timezone": "Asia/Shanghai", "range": {"days": days, "start": "", "end": ""},
                    "days": [], "totals": {"completed": 0, "unfinished": 0, "expired": 0, "created": 0}}

    app.dependency_overrides[get_personal_schedule_service] = lambda: _EmptyStatsService()
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, user.email, "stats-profile-password")
        empty = client.get("/my-schedule/profile?stats_days=30")
    assert empty.status_code == 200
    assert "暂无统计数据" in empty.text
    assert 'class="stats-chart"' not in empty.text
    assert 'class="stats-line ' not in empty.text
    assert "最近 30 天 · 时区 Asia/Shanghai" in empty.text

    zero_app, zero_user, _ = _profile_user(tmp_path)
    with TestClient(zero_app, base_url="https://testserver") as client:
        _login(client, zero_user.email, "stats-profile-password")
        zero = client.get("/my-schedule/profile?stats_days=7")
    assert zero.status_code == 200
    assert "暂无统计数据" not in zero.text
    assert zero.text.count('class="stats-line ') == 4
    assert re.findall(r'<strong class="stats-total-value">(\d+)</strong>', zero.text) == ["0", "0", "0", "0"]
    assert '>0</text>' in zero.text and '>1</text>' in zero.text
    zero_paths = re.findall(r'<path class="stats-line stats-tone-\w+" d="([^"]+)"', zero.text)
    assert len(zero_paths) == 4
    for path in zero_paths:
        segments = _stats_path_segments(path)
        assert len(segments) == 6
        for start, control_one, control_two, end in segments:
            assert {start[1], control_one[1], control_two[1], end[1]} == {226.0}


def test_stats_chart_builds_smooth_curves_for_every_range_and_edge_case():
    from app.controller.account_profile_controller import _build_stats_chart

    def stats(days):
        return {
            "timezone": "Asia/Shanghai",
            "range": {"days": len(days), "start": days[0]["date"] if days else "",
                      "end": days[-1]["date"] if days else ""},
            "days": days,
            "totals": {},
        }

    def day(index, **values):
        return {"date": f"2026-12-{index + 1:02d}", "completed": 0, "unfinished": 0,
                "expired": 0, "created": 0, **values}

    for count in (7, 30, 90):
        chart = _build_stats_chart(stats([
            day(index, completed=index % 5, unfinished=(index * 3) % 4,
                expired=1 if index % 9 == 0 else 0, created=(index * 2) % 6)
            for index in range(count)
        ]))
        assert chart["has_data"] is True
        for series in chart["series"]:
            expected = [(point["x"], point["y"]) for point in series["points"]]
            assert len(expected) == count
            assert [point["date"] for point in series["points"]] == [
                f"2026-12-{index + 1:02d}" for index in range(count)]
            _assert_smooth_curve(series["path"], expected, chart["plot_top"], chart["plot_bottom"])

    single = _build_stats_chart(stats([day(0, completed=3)]))
    point = single["series"][0]["points"][0]
    assert single["series"][0]["path"] == f"M{point['x']} {point['y']}"
    assert "C" not in single["series"][0]["path"]

    pair = _build_stats_chart(stats([day(0, completed=1), day(1, completed=4)]))
    pair_points = [(item["x"], item["y"]) for item in pair["series"][0]["points"]]
    assert pair["series"][0]["path"].count("C") == 1
    _assert_smooth_curve(pair["series"][0]["path"], pair_points, pair["plot_top"], pair["plot_bottom"])

    empty = _build_stats_chart(stats([]))
    assert empty["has_data"] is False
    assert all(series["path"] == "" for series in empty["series"])

    zero = _build_stats_chart(stats([day(index) for index in range(7)]))
    assert zero["all_zero"] is True
    for series in zero["series"]:
        expected = [(item["x"], item["y"]) for item in series["points"]]
        assert all(y == zero["plot_bottom"] for _, y in expected)
        _assert_smooth_curve(series["path"], expected, zero["plot_top"], zero["plot_bottom"])


def test_settings_navigation_script_defaults_to_stats_dashboard():
    script = Path("app/static/js/personal_navigation.js").read_text(encoding="utf-8")
    assert "['#stats-dashboard', '#basic-settings', '#resume-models'].includes(window.location.hash)" in script
    assert "? window.location.hash : '#stats-dashboard';" in script


def test_stats_chart_hover_script_samples_paths_and_reinitializes():
    script = Path("app/static/js/personal_stats_chart.js").read_text(encoding="utf-8")
    for hook in ("getPointAtLength", "getTotalLength", "pointermove", "pointerleave",
                 "personal:navigated", "is-hovering", "is-active", "stats-guide",
                 "stats-marker", "stats-tooltip", "data-stats-chart-data"):
        assert hook in script


def test_profile_update_error_rerenders_stats_dashboard(tmp_path):
    app, user, events = _profile_user(tmp_path)
    _seed_profile_stats(events, user)
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.email, "stats-profile-password")
        page = client.post("/my-schedule/profile", data={
            "csrf_token": csrf, "display_name": "统计用户",
            "workday_start": "18:00", "workday_end": "08:00", "stats_days": "7",
        })
    assert page.status_code == 422
    assert "工作结束时间必须晚于开始时间" in page.text
    assert 'id="stats-dashboard"' in page.text
    assert '<a href="#stats-dashboard" aria-current="location">统计看板</a>' in page.text
    assert page.text.index('id="stats-dashboard"') < page.text.index('id="basic-settings"')
    assert page.text.count('class="stats-line ') == 4
    assert all("C" in path for path in re.findall(
        r'<path class="stats-line stats-tone-\w+" d="([^"]+)"', page.text))
    assert "· 7 天 · 时区 Asia/Shanghai" in page.text
    assert 'name="stats_days" value="7"' in page.text
