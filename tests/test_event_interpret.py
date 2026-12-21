"""Natural-language schedule drafts stay validated and read-only."""
import asyncio
import json
import subprocess
import sys
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

from app.controller.schema.event_interpret_dto import EventInterpretRequest
from app.core.config import Settings
from app.core.dependencies import get_event_interpret_service
from app.model.auth import AuthUser
from app.service.auth_service import hash_password
from app.service.event_text_parser import EventInterpretService, LocalScheduleError
from app.service.event_text_parser import glm_slot
from app.service.event_text_parser.rules import RuleEventParser
from tests.test_public_multiuser import _login, _public_fixture

ZONE = ZoneInfo("Asia/Shanghai")
NOW = datetime(2026, 12, 2, 10, 30, tzinfo=ZONE)
TODAY = NOW.date()


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(EventInterpretService, "_effective_now",
                        staticmethod(lambda request, zone: (request.now or NOW).astimezone(zone)))


def _weekday(days: int, hour: int) -> datetime:
    return datetime.combine(TODAY + timedelta(days=days), datetime.min.time(), tzinfo=ZONE) + timedelta(hours=hour)


def _days_to(weekday: int) -> int:
    return (weekday - TODAY.weekday()) % 7


def _draft(text: str, **context):
    request = EventInterpretRequest(text=text, now=NOW, **context)
    settings = Settings(_env_file=None, event_text_parser_engine="legacy")
    return asyncio.run(EventInterpretService(settings).interpret(request)).draft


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


def test_noon_in_spoken_range_is_same_day_and_detects_meeting():
    draft = _draft("明天早上十点到十二点我需要开个会")
    assert (draft.start_at, draft.end_at) == (_weekday(1, 10), _weekday(1, 12))
    assert draft.event_type == "meeting"
    assert draft.title == "会议"
    assert not draft.missing_fields


def test_spoken_day_and_room_transcription_keep_time_and_place_separate(monkeypatch):
    dec_2 = datetime(2026, 12, 2, 10, tzinfo=ZONE)
    monkeypatch.setattr(EventInterpretService, "_effective_now", staticmethod(lambda request, zone: dec_2))
    original = "十二号下午二点到四点我需要在示例街科创中心 A座十六楼的 AB会是开会"
    draft = _draft(original)
    assert (draft.start_at, draft.end_at) == (dec_2.replace(day=12, hour=14), dec_2.replace(day=12, hour=16))
    assert draft.location_text == "示例街科创中心 A座十六楼的 AB会议室"
    assert draft.event_type == "meeting"
    assert draft.title == "会议"
    assert draft.source_text == original
    assert "date" not in draft.missing_fields
    assert any("12 月 12 日" in note for note in draft.assumptions)


def test_spoken_day_skips_past_and_invalid_months(monkeypatch):
    dec_31 = datetime(2026, 12, 31, 10, tzinfo=ZONE)
    monkeypatch.setattr(EventInterpretService, "_effective_now", staticmethod(lambda request, zone: dec_31))
    assert _draft("十二号九点提交报告").start_at == datetime(2027, 1, 12, 9, tzinfo=ZONE)
    assert _draft("二月三日九点提交报告").start_at == datetime(2027, 2, 3, 9, tzinfo=ZONE)
    building = _draft("下午三点在十二号楼交材料")
    assert building.start_at == dec_31.replace(hour=15)
    assert building.location_text == "十二号楼"
    assert building.title == "交材料"


def test_temporal_zai_clause_is_retained_and_explicit_location_has_priority():
    temporal = _draft("明天四点在完成测试后提交报告")
    assert temporal.location_text is None
    assert temporal.title == "在完成测试后提交报告"
    spatial = _draft("明天四点在办公室写周报")
    assert spatial.location_text == "办公室"
    assert spatial.title == "写周报"
    explicit = _draft("明天四点在工作结束前提交报告，地点望京")
    assert explicit.location_text == "望京"
    assert explicit.title == "在工作结束前提交报告"
    assert _draft("明天四点到达车站").title == "到达车站"


def test_explicit_overnight_and_unconfirmed_end_time():
    explicit = _draft("今晚十一点到明天凌晨一点开会")
    assert (explicit.start_at, explicit.end_at) == (_weekday(0, 23), _weekday(1, 1))
    assert not explicit.missing_fields
    relative = _draft("明晚十一点到次日凌晨一点开会")
    assert (relative.start_at, relative.end_at) == (_weekday(1, 23), _weekday(2, 1))
    ambiguous = _draft("明天十点到八点开会")
    assert ambiguous.start_at == _weekday(1, 10)
    assert ambiguous.end_at is None
    assert ambiguous.missing_fields == ["end_at"]


def test_invalid_clock_time_is_not_rounded_to_another_time():
    draft = _draft("明天十点到25:30开会")
    assert draft.start_at == _weekday(1, 10)
    assert draft.end_at is None
    assert "end_at" in draft.missing_fields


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


def _completion(draft: dict) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{
        "finish_reason": "stop", "message": {"content": json.dumps(draft)},
    }]})


def _glm_settings(**kwargs):
    return Settings(_env_file=None, glm_4_7_flash_key="test-key", **kwargs)


def _meeting_draft() -> dict:
    return {"title": "开项目周会", "event_type": "meeting", "location_text": "科创中心十六楼",
            "start_at": _weekday(1, 14).isoformat(), "end_at": _weekday(1, 16).isoformat()}


def _forbid_rules(*args, **kwargs):
    pytest.fail("rules must not execute in GLM mode")


@pytest.mark.parametrize("base, wraps_answer", [
    ("https://model.test/v4/", False), ("https://model.test/v4/chat/completions", True),
])
def test_glm_is_default_and_requests_structured_output(monkeypatch, base, wraps_answer):
    monkeypatch.setattr(RuleEventParser, "parse", _forbid_rules)
    text = "明天下午两点到四点在科创中心十六楼开项目周会"
    payload = EventInterpretRequest(text=text, now=NOW)
    settings = _glm_settings(glm_base_url=base)

    def complete(request):
        assert request.url == httpx.URL("https://model.test/v4/chat/completions")
        assert request.headers["authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == "glm-4.5-flash"
        assert body["response_format"] == {"type": "json_object"}
        assert body["thinking"] == {"type": "disabled"}
        assert body["stream"] is False and body["do_sample"] is False
        assert body["messages"][1] == {"role": "user", "content": text}
        assert NOW.isoformat() in body["messages"][0]["content"]
        draft = {**_meeting_draft(), "source_text": "模型改写的文本"}
        return _completion({"answer": draft} if wraps_answer else draft)

    parser = EventInterpretService(settings, transport=httpx.MockTransport(complete))
    result = asyncio.run(parser.interpret(payload))
    assert result.engine == "llm"
    assert result.draft.source_text == text
    assert result.draft.location_text == "科创中心十六楼"
    assert result.draft.start_at == _weekday(1, 14)
    assert result.draft.end_at == _weekday(1, 16)


@pytest.mark.parametrize("changes", [
    {"end_at": _weekday(1, 13).isoformat()},
    {"start_at": "2026-12-12T14:00:00", "end_at": None, "missing_fields": ["end_at"]},
    {"start_at": "2026-12-12T14:00:00Z", "end_at": "2026-12-12T16:00:00Z"},
    {"event_type": "unknown"}, {"missing_fields": ["unknown"]},
    {"start_at": None, "end_at": None}, {"owner_id": "extra"},
])
def test_invalid_model_output_uses_local_parser(monkeypatch, changes):
    monkeypatch.setattr(RuleEventParser, "parse", _forbid_rules)
    transport = httpx.MockTransport(lambda request: _completion({**_meeting_draft(), **changes}))
    parser = EventInterpretService(_glm_settings(), transport=transport)
    result = asyncio.run(parser.interpret(EventInterpretRequest(text="明天下午两点到四点开会", now=NOW)))
    assert result.engine == "rules"
    assert result.draft.start_at == _weekday(1, 14)


@pytest.mark.parametrize("response_code", [401, 429, 500])
def test_upstream_failure_uses_local_parser(monkeypatch, response_code):
    monkeypatch.setattr(RuleEventParser, "parse", _forbid_rules)
    transport = httpx.MockTransport(lambda request: httpx.Response(response_code, text="private response"))
    parser = EventInterpretService(_glm_settings(), transport=transport)
    result = asyncio.run(parser.interpret(EventInterpretRequest(text="明天下午三点开会", now=NOW)))
    assert result.engine == "rules"
    assert result.fallback_reason == ("rate_limited" if response_code == 429 else "unavailable")
    assert result.draft.title == "开会"


def test_unconfigured_glm_uses_local_parser_without_network(monkeypatch):
    monkeypatch.setattr(RuleEventParser, "parse", _forbid_rules)
    settings = Settings(_env_file=None, glm_4_7_flash_key="")
    parser = EventInterpretService(settings, transport=httpx.MockTransport(_forbid_rules))
    result = asyncio.run(parser.interpret(EventInterpretRequest(text="明天开会", now=NOW)))
    assert result.engine == "rules"
    assert result.fallback_reason == "unavailable"
    assert result.draft.all_day


def test_glm_fast_timeout_and_busy_requests_do_not_wait():
    payload = EventInterpretRequest(text="明天下午两点到四点在科创中心十六楼开项目周会", now=NOW)

    async def run():
        started = asyncio.Event()
        release = asyncio.Event()

        async def delayed(request):
            started.set()
            await release.wait()
            return _completion({**_meeting_draft(), "title": "开项目周会"})

        parser = EventInterpretService(_glm_settings(glm_fast_timeout_seconds=0.25),
                                       transport=httpx.MockTransport(delayed))
        first = asyncio.create_task(parser.interpret(payload))
        await asyncio.wait_for(started.wait(), timeout=10)
        second = await parser.interpret(payload)
        assert second.engine == "rules" and second.fallback_reason == "busy" and not first.done()
        timed_out = await first
        assert timed_out.engine == "rules" and timed_out.fallback_reason == "timeout"
        assert second.draft.location_text == "科创中心十六楼"

    asyncio.run(run())


def test_unsupported_local_input_does_not_call_glm():
    parser = EventInterpretService(_glm_settings(), transport=httpx.MockTransport(_forbid_rules))
    with pytest.raises(LocalScheduleError) as failure:
        asyncio.run(parser.interpret(EventInterpretRequest(text="每周五下午三点开会", now=NOW)))
    assert failure.value.result.status == "unsupported"
    assert failure.value.result.errors[0].code == "recurring_event"


def test_glm_slot_cannot_be_acquired_by_second_local_process(tmp_path, monkeypatch):
    slot = tmp_path / "cross-process.lock"
    monkeypatch.setattr(glm_slot, "_SLOT_FILE", slot)
    child = (
        "import sys; from pathlib import Path; from app.service.event_text_parser import glm_slot\n"
        "glm_slot._SLOT_FILE = Path(sys.argv[1])\n"
        "with glm_slot.try_glm_slot() as acquired:\n    print(acquired)\n"
    )
    with glm_slot.try_glm_slot() as acquired:
        assert acquired
        result = subprocess.check_output([sys.executable, "-c", child, str(slot)], text=True, timeout=10)
    assert result.strip() == "False"


def test_interpret_endpoint_is_authenticated_and_does_not_write(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    transport = httpx.MockTransport(lambda request: _completion({
        "title": "面试", "event_type": "interview",
        "start_at": _weekday(1, 15).isoformat(), "end_at": _weekday(1, 16).isoformat(),
    }))
    app.dependency_overrides[get_event_interpret_service] = lambda: EventInterpretService(
        _glm_settings(), transport=transport,
    )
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
        assert body["engine"] == "llm"
        assert "fallback_reason" not in body
        assert body["draft"]["event_type"] == "interview"
        assert body["draft"]["start_at"] is not None
        assert client.get("/api/mobile/v1/snapshot").json()["events"] == before
        app.dependency_overrides[get_event_interpret_service] = lambda: EventInterpretService(
            _glm_settings(), transport=httpx.MockTransport(
                lambda request: httpx.Response(429, json={"error": "rate limit"})),
        )
        request = {"text": "明天下午三点面试", "now": NOW.isoformat()}
        fallback = client.post("/api/mobile/v1/events/interpret", json=request, headers={"X-CSRF-Token": csrf})
        assert fallback.json()["fallback_reason"] == "rate_limited"
        rule_only = client.post("/api/mobile/v1/events/interpret", json=request,
                                headers={"X-CSRF-Token": csrf, "X-Awesome-Parser": "rules"})
        assert rule_only.json()["engine"] == "rules"
        assert "fallback_reason" not in rule_only.json()
        multi = client.post("/api/mobile/v1/events/interpret",
                            json={"text": "明后天看一下额度能不能上调一点",
                                  "workday_start": "09:30", "workday_end": "17:00"},
                            headers={"X-CSRF-Token": csrf, "X-Awesome-Parser": "rules"})
        assert multi.status_code == 200
        draft = multi.json()["draft"]
        assert draft["title"] == "看一下额度能不能上调一点"
        assert draft["start_at"][11:16] == "09:30" and draft["end_at"][11:16] == "17:00"
        assert not draft["repeat_weekdays"] and not draft["missing_fields"]
        ambiguous = client.post("/api/mobile/v1/events/interpret", json={"text": "七点到八点开会"},
                                headers={"X-CSRF-Token": csrf})
        assert ambiguous.status_code == 422
        assert ambiguous.json()["status"] == "ambiguous"
        assert ambiguous.json()["errors"][0]["code"] == "ambiguous_clock"
        assert client.post("/api/mobile/v1/events/interpret", json={"text": ""},
                           headers={"X-CSRF-Token": csrf}).status_code == 422


def test_new_drafts_default_to_start_reminder_and_respect_explicit_off_and_offset():
    for suffix, expected in (("", [0]), ("，不用提醒", []), ("，开始时提醒", [0]),
                             ("，提前10分钟提醒", [10])):
        text = "明天下午三点提交报告" + suffix
        assert _draft(text).reminder_offsets_minutes == expected
        settings = Settings(_env_file=None, event_text_parser_engine="rules")
        request = EventInterpretRequest(text=text, now=NOW)
        draft = asyncio.run(EventInterpretService(settings).interpret(request)).draft
        assert draft.reminder_offsets_minutes == expected
        assert draft.title == "提交报告"
