"""Natural-language schedule drafts stay validated and read-only."""
import asyncio
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.controller.schema.event_interpret_dto import EventInterpretRequest
from app.model.auth import AuthUser
from app.service.auth_service import hash_password
from app.service.event_interpret_service import EventInterpretService
from tests.test_public_multiuser import _login, _public_fixture

ZONE = ZoneInfo("Asia/Shanghai")
NOW = datetime.now(ZONE).replace(second=0, microsecond=0)
TODAY = NOW.date()


def _weekday(days: int, hour: int) -> datetime:
    return datetime.combine(TODAY + timedelta(days=days), datetime.min.time(), tzinfo=ZONE) + timedelta(hours=hour)


def _days_to(weekday: int) -> int:
    return (weekday - TODAY.weekday()) % 7


def _draft(text: str, **context):
    request = EventInterpretRequest(text=text, now=NOW, **context)
    return asyncio.run(EventInterpretService().interpret(request)).draft


def test_rules_parse_interview_with_location_and_reminder():
    draft = _draft("明天下午三点和字节面试，地点望京，提前半小时提醒")
    assert draft.event_type == "interview"
    assert draft.title == "字节面试"
    assert draft.start_at == _weekday(1, 15)
    assert draft.end_at == _weekday(1, 16)
    assert draft.location_text == "望京"
    assert draft.reminder_offsets_minutes == [60]
    assert draft.missing_fields == []
    assert draft.confidence >= 0.8


def test_voice_time_range_without_repeating_point_keeps_both_ends():
    draft = _draft("今天下午三到四点，在公司的X会议室需要开一场会。")
    assert draft.event_type == "meeting"
    assert draft.title == "会议"
    assert draft.start_at == datetime.combine(TODAY, time(15), tzinfo=ZONE)
    assert draft.end_at == datetime.combine(TODAY, time(16), tzinfo=ZONE)
    assert draft.location_text == "公司的X会议室"
    assert draft.missing_fields == []


def test_time_without_date_defaults_to_today_and_asks_for_confirmation():
    draft = _draft("下午四点要开会。")
    assert draft.start_at == datetime.combine(TODAY, time(16), tzinfo=ZONE)
    assert draft.end_at == datetime.combine(TODAY, time(17), tzinfo=ZONE)
    assert draft.title == "会议"
    assert "date" in draft.missing_fields
    assert any("未说明日期" in warning and "今天" in warning for warning in draft.warnings)


def test_rules_parse_range_meeting_and_repeat():
    meeting = _draft("下周三上午十点开会到十一点")
    assert meeting.event_type == "meeting"
    assert meeting.title == "开会"
    assert meeting.start_at == _weekday(7 - TODAY.weekday() + 2, 10)
    assert meeting.end_at == _weekday(7 - TODAY.weekday() + 2, 11)
    assert meeting.missing_fields == []

    repeat = _draft("每周三晚上8点健身")
    assert repeat.title == "健身"
    assert repeat.repeat_weekdays == [2]
    assert repeat.start_at.weekday() == 2
    assert repeat.end_at - repeat.start_at == timedelta(hours=1)


def test_rules_missing_time_uses_workday_and_stays_unsavable():
    draft = _draft("周五交作业")
    assert draft.title == "交作业"
    assert draft.missing_fields == ["time"]
    assert draft.date_only is True
    assert draft.start_at == _weekday(_days_to(4), 8)
    assert draft.end_at == _weekday(_days_to(4), 18)
    assert draft.confidence < 0.8


def test_rules_missing_date_with_time_defaults_today_for_form():
    draft = _draft("下午三点和产品经理面试")
    assert draft.missing_fields == ["date"]
    assert draft.start_at == datetime.combine(TODAY, time(15), tzinfo=ZONE)
    assert draft.end_at == datetime.combine(TODAY, time(16), tzinfo=ZONE)
    assert draft.title == "产品经理面试"
    assert any("未说明日期" in warning for warning in draft.warnings)


def test_high_confidence_rule_parse_skips_model_round_trip():
    class SlowProvider:
        name = "slow"
        called = False

        async def stream(self, messages, model_config=None):
            self.called = True
            yield '{"title":"不应调用"}'

    provider = SlowProvider()
    request = EventInterpretRequest(text="今天下午三到四点，在公司的X会议室需要开一场会。", now=NOW)
    result = asyncio.run(EventInterpretService().interpret(request, provider))
    assert result.engine == "rules"
    assert provider.called is False
    assert result.draft.start_at == datetime.combine(TODAY, time(15), tzinfo=ZONE)
    assert result.draft.end_at == datetime.combine(TODAY, time(16), tzinfo=ZONE)


def test_model_output_must_pass_same_schema_and_falls_back():
    class FakeProvider:
        name = "fake"

        async def stream(self, messages, model_config=None):
            yield '{"title":"字节面试","event_type":"interview","start_at":"2026-12-01T15:00:00+08:00",' \
                  '"end_at":"2026-12-01T16:00:00+08:00","source_text":"明天下午三点字节面试",' \
                  '"confidence":0.8}'

    request = EventInterpretRequest(text="下周一和字节面试", now=NOW)
    result = asyncio.run(EventInterpretService().interpret(request, FakeProvider()))
    assert result.engine == "llm"
    assert result.draft.title == "字节面试"

    class BrokenProvider:
        name = "broken"

        async def stream(self, messages, model_config=None):
            yield "not json"

    fallback = asyncio.run(EventInterpretService().interpret(request, BrokenProvider()))
    assert fallback.engine == "rules"
    assert fallback.draft.start_at is not None


def test_interpret_endpoint_is_authenticated_and_does_not_write(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="interpret@example.test", password_hash=hash_password("test-pass"), email_verified=True)
    users.create_user(user)
    with TestClient(app, base_url="https://testserver") as client:
        assert client.post("/api/mobile/v1/events/interpret", json={"text": "明天下午三点面试"}).status_code == 401
        csrf = _login(client, user.email, "test-pass")
        before = client.get("/api/mobile/v1/snapshot").json()["events"]
        response = client.post("/api/mobile/v1/events/interpret",
                               json={"text": "明天下午三点面试", "now": NOW.isoformat()},
                               headers={"X-CSRF-Token": csrf})
        assert response.status_code == 200
        body = response.json()
        assert body["schema_version"] == 1
        assert body["engine"] == "rules"
        assert body["draft"]["event_type"] == "interview"
        assert body["draft"]["start_at"] is not None
        assert client.get("/api/mobile/v1/snapshot").json()["events"] == before
        assert client.post("/api/mobile/v1/events/interpret", json={"text": ""},
                           headers={"X-CSRF-Token": csrf}).status_code == 422
