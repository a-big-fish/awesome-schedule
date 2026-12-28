"""Mobile daily statistics endpoint: auth, validation, shape and owner isolation."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.model.auth import AuthUser
from app.model.personal_event import PersonalEvent
from app.service.auth_service import hash_password
from test_public_multiuser import _login, _public_fixture


def _user(mapper, label):
    user = AuthUser(email=f"{label}@example.com", password_hash=hash_password("native-test-password"),
                    email_verified=True)
    mapper.create_user(user)
    return user


def _today():
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def _at(day, hour):
    return datetime.combine(day, datetime.min.time(), ZoneInfo("Asia/Shanghai")) + timedelta(hours=hour)


def test_mobile_daily_stats_requires_login(tmp_path):
    app, *_ = _public_fixture(tmp_path)
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/api/mobile/v1/stats/daily").status_code == 401


def test_mobile_daily_stats_validates_days(tmp_path):
    app, mapper, *_ = _public_fixture(tmp_path)
    user = _user(mapper, "stats-days")
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, user.email, "native-test-password")
        url = "/api/mobile/v1/stats/daily"
        assert client.get(url, params={"days": 0}).status_code == 422
        assert client.get(url, params={"days": 91}).status_code == 422
        assert client.get(url, params={"days": "abc"}).status_code == 422
        default = client.get(url)
        assert default.status_code == 200
        assert default.json()["range"]["days"] == 30
        assert len(default.json()["days"]) == 30
        assert client.get(url, params={"days": 1}).json()["range"]["days"] == 1
        assert client.get(url, params={"days": 90}).json()["range"]["days"] == 90


def test_mobile_daily_stats_shape_and_owner_isolation(tmp_path):
    app, mapper, _, events, *_ = _public_fixture(tmp_path)
    alice = _user(mapper, "stats-alice")
    bob = _user(mapper, "stats-bob")
    today = _today()
    events.save(PersonalEvent(
        owner_id=alice.id, type="personal", title="Alice 完成",
        start_at=_at(today, 9), end_at=_at(today, 10),
        completed_at=_at(today, 11), created_at=_at(today, 8),
    ))
    events.save(PersonalEvent(
        owner_id=bob.id, type="personal", title="Bob 未完成",
        start_at=_at(today, 9), end_at=_at(today, 10), created_at=_at(today, 8),
    ))
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, alice.email, "native-test-password")
        response = client.get("/api/mobile/v1/stats/daily", params={"days": 7})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        body = response.json()
        assert body["timezone"] == "Asia/Shanghai"
        assert body["range"] == {"days": 7, "start": (today - timedelta(days=6)).isoformat(),
                                 "end": today.isoformat()}
        assert len(body["days"]) == 7
        assert [row["date"] for row in body["days"]] == [
            (today - timedelta(days=6 - offset)).isoformat() for offset in range(7)]
        for row in body["days"]:
            assert set(row) == {"date", "completed", "unfinished", "expired", "created"}
        assert body["days"][-1] == {"date": today.isoformat(), "completed": 1, "unfinished": 0,
                                    "expired": 0, "created": 1}
        assert body["totals"] == {"completed": 1, "unfinished": 0, "expired": 0, "created": 1}
