"""Administrator statistics stay aggregate-only and isolated from regular users."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.core.dependencies import get_interview_experience_mapper
from app.mapper.memory_auth_mapper import MemoryAuthMapper
from app.mapper.memory_interview_experience_mapper import MemoryInterviewExperienceMapper
from app.model.auth import AuthUser
from app.model.interview_experience import InterviewExperience
from app.service.admin_dashboard_service import build_admin_dashboard, build_admin_trend
from app.service.auth_service import hash_password
from tests.test_public_multiuser import _login, _public_fixture


def test_dashboard_counts_users_and_both_visibility_states_by_creation_day():
    users = MemoryAuthMapper()
    notes = MemoryInterviewExperienceMapper()
    for index, day in enumerate((3, 3, 4)):
        users.create_user(AuthUser(email=f"user-{index}@example.com",
                                   created_at=datetime(2026, 10, day, tzinfo=timezone.utc)))
    notes.save_experience(InterviewExperience(owner_id="a", title="公开",
                                              is_public=True,
                                              created_at=datetime(2026, 10, 3, tzinfo=ZoneInfo("Asia/Shanghai"))))
    notes.save_experience(InterviewExperience(owner_id="b", title="私密内容",
                                              is_public=False,
                                              created_at=datetime(2026, 10, 4, tzinfo=ZoneInfo("Asia/Shanghai"))))
    stats = build_admin_dashboard(users, notes, date(2026, 10, 4))
    assert (stats["total_users"], stats["total_notes"], stats["total_public"],
            stats["total_private"]) == (3, 2, 1, 1)
    assert stats["series"][-2]["users"] == 2
    assert stats["series"][-1]["private"] == 1
    assert len(stats["series"]) == 30


def test_dashboard_trend_keeps_small_registration_counts_visible_next_to_a_large_note_spike():
    days = [
        {"users": 0, "public": 0, "private": 0},
        {"users": 1, "public": 570, "private": 7},
        {"users": 2, "public": 0, "private": 1},
    ]
    trend = build_admin_trend(days)
    baseline = trend["bottom"]
    empty, peak, small = trend["days"]
    assert empty["user_y"] == baseline
    assert 40 < baseline - peak["user_y"] < baseline - small["user_y"]
    assert trend["ticks"][-1]["users"] == 4
    assert trend["note_ticks"][-1]["value"] >= 577
    assert not empty["note_bars"] and not empty["crosses_break"]
    assert peak["crosses_break"] and not small["crosses_break"]
    assert [bar["kind"] for bar in peak["note_bars"]] == ["public", "public", "private"]
    _, upper_public, upper_private = peak["note_bars"]
    assert abs(upper_private["y"] + upper_private["height"] - upper_public["y"]) <= 0.02
    assert build_admin_trend([days[0]])["note_ticks"][-1]["value"] > 0


def test_notes_axis_uses_a_break_only_for_a_large_gap():
    days = [{"users": 0, "public": count, "private": 0} for count in (1, 26, 551)]
    trend = build_admin_trend(days)
    assert (trend["axis_break"]["from"], trend["axis_break"]["to"]) == (30, 500)
    assert [tick["value"] for tick in trend["note_ticks"]] == [0, 10, 20, 30, 500, 550, 600]
    small, peak = trend["days"][1:]
    assert small["note_bars"][0]["height"] > 60
    assert peak["note_y"] < trend["axis_break"]["top"]
    assert len(peak["note_bars"]) == 2

    comparable = build_admin_trend(days[1:2] + [{"users": 0, "public": 30, "private": 0}])
    assert comparable["axis_break"] is None
    assert [tick["y"] for tick in comparable["note_ticks"]] == [tick["y"] for tick in comparable["ticks"]]
    assert all(not row["crosses_break"] for row in comparable["days"])


def test_dashboard_requires_admin_and_never_renders_private_note_text(tmp_path, monkeypatch):
    app, mapper, _, _, _, _ = _public_fixture(tmp_path)
    notes = app.dependency_overrides[get_interview_experience_mapper]()
    admin = AuthUser(username="admin", password_hash=hash_password("admin-password"),
                     email_verified=True, is_admin=True)
    ordinary = AuthUser(email="ordinary@example.com", password_hash=hash_password("ordinary-password"),
                        email_verified=True)
    mapper.create_user(admin)
    mapper.create_user(ordinary)
    notes.save_experience(InterviewExperience(owner_id=ordinary.id, title="绝不展示的私密标题",
                                              is_public=False))
    with TestClient(app, base_url="https://testserver") as guest, \
         TestClient(app, base_url="https://testserver") as regular, \
         TestClient(app, base_url="https://testserver") as privileged:
        assert guest.get("/my-schedule/admin", follow_redirects=False).status_code == 303
        _login(regular, ordinary.email, "ordinary-password")
        assert regular.get("/my-schedule/admin").status_code == 403
        assert regular.get("/my-schedule/admin/summary").status_code == 403
        assert regular.get("/my-schedule/admin/performance").status_code == 403
        assert regular.get("/api/mobile/v1/session").json()["is_admin"] is False
        assert "数据看板" not in regular.get("/my-schedule/new").text
        _login(privileged, "admin", "admin-password")
        response = privileged.get("/my-schedule/admin")
        assert response.status_code == 200
        summary = privileged.get("/my-schedule/admin/summary")
        assert summary.status_code == 200
        assert "total_users" in summary.json()
        assert "绝不展示的私密标题" not in summary.text
        assert summary.headers["cache-control"] == "no-store"
        assert privileged.get("/api/mobile/v1/session").json()["is_admin"] is True
        assert "注册用户" in response.text and "私密面经" in response.text
        user_line = response.text.index('<polyline class="admin-user-line"')
        private_bar = response.text.index('<rect class="admin-private-bar"')
        assert user_line < private_bar
        assert response.text.count('<text class="admin-note-value"') == 1
        assert "按创建日期统计" in response.text
        assert "用户（人）" in response.text and "面经（篇）" in response.text
        assert "绝不展示的私密标题" not in response.text
        assert "数据看板" in privileged.get("/my-schedule/new").text
        assert response.headers["cache-control"] == "no-store"

        today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
        monkeypatch.setattr(notes, "experience_counts_by_day",
                            lambda: {today: (26, 0), today - timedelta(days=10): (500, 51)})
        chart = privileged.get("/my-schedule/admin").text
        assert "右轴省略 30 到 500" in chart
        assert chart.count('class="admin-note-break-connector"') == 1
