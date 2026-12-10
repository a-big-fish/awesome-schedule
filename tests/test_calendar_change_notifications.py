"""Verify persistence, account isolation and recovery for calendar change events."""

import asyncio
from uuid import NAMESPACE_URL, uuid4, uuid5

import psycopg
from fastapi.testclient import TestClient

from app.core.dependencies import get_personal_event_mapper, get_personal_idea_mapper, get_personal_todo_mapper
from app.mapper.postgres_personal_event_mapper import PostgresPersonalEventMapper
from app.mapper.postgres_personal_idea_mapper import PostgresPersonalIdeaMapper
from app.mapper.postgres_personal_todo_mapper import PostgresPersonalTodoMapper
from app.model.auth import AuthUser
from app.service.auth_service import hash_password
from app.service.calendar_change_service import CalendarChangeService
from tests.test_public_multiuser import _login, _public_fixture


VERSION = "/api/mobile/v1/sync/version"
EVENTS = "/api/mobile/v1/sync/events"
CALENDAR = "/api/mobile/v1/calendar"


def test_calendar_change_endpoints_are_private_and_allow_no_cache(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    alice = AuthUser(email="alice-notify@example.com", password_hash=hash_password("test-password"),
                     email_verified=True)
    assert users.create_user(alice)
    service = CalendarChangeService(app.state.settings)
    service.version = {alice.id: 9}.get
    received = []

    async def events(owner):
        received.append(owner)
        yield 'event: calendar\nid: 9\ndata: {"revision":"9"}\n\n'

    service.events = events
    with TestClient(app, base_url="https://testserver") as client:
        assert client.get(VERSION).status_code == 401
        assert client.get(EVENTS).status_code == 401
        _login(client, alice.email, "test-password")
        assert client.get(EVENTS).status_code == 404
        assert client.get(VERSION).status_code == 404
        app.state.calendar_changes = service
        assert client.get(EVENTS).status_code == 503
        assert client.get(VERSION).status_code == 503
        service.listening = service.schema_ready = True
        assert client.get(VERSION, params={"owner_id": "other"}).json() == {"revision": "9"}
        response = client.get(EVENTS, params={"owner_id": "other"})
        assert response.headers["Content-Type"].startswith("text/event-stream")
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Accel-Buffering"] == "no"
        assert response.text == 'event: calendar\nid: 9\ndata: {"revision":"9"}\n\n'
        assert received == [alice.id]


def test_revision_stream_coalesces_updates_and_reconnects_with_current_revision():
    async def scenario():
        service = CalendarChangeService(None)
        revision = 1
        service.version = lambda owner: revision
        service.listening = True
        alice = service.events("alice")
        bob = service.events("bob")
        for stream in (alice, bob):
            assert await anext(stream) == "retry: 2000\n\n"
            assert "id: 1\n" in await anext(stream)
        service._publish("alice", 3)
        service._publish("alice", 2)
        assert "id: 3\n" in await anext(alice)
        service._listener_closed()
        assert await anext(bob, None) is None
        assert await anext(alice, None) is None
        assert not service._subscriptions
        service.listening = True
        revision = 5
        stream = service.events("alice")
        assert await anext(stream) == "retry: 2000\n\n"
        assert "id: 5\n" in await anext(stream)
        await stream.aclose()
        assert not service._subscriptions

    asyncio.run(scenario())


def test_committed_mobile_write_notifies_two_workers_and_preserves_receipts(postgres_settings, tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    event_mapper = PostgresPersonalEventMapper(postgres_settings)
    idea_mapper = PostgresPersonalIdeaMapper(postgres_settings)
    todo_mapper = PostgresPersonalTodoMapper(postgres_settings)
    app.dependency_overrides[get_personal_event_mapper] = lambda: event_mapper
    app.dependency_overrides[get_personal_idea_mapper] = lambda: idea_mapper
    app.dependency_overrides[get_personal_todo_mapper] = lambda: todo_mapper
    alice = AuthUser(email="voice-notify@example.com", password_hash=hash_password("test-password"),
                     email_verified=True)
    assert users.create_user(alice)
    other_owner = str(uuid4())
    operation = uuid4()
    event_id = str(uuid5(NAMESPACE_URL, f"calendar:{alice.id}:{operation}"))
    path = f"/my-schedule/calendar-sync/{operation}"
    command = {"action": "create", "event_id": event_id, "event": {
        "title": "语音确认后的日程", "type": "personal",
        "start_at": "2026-12-10T08:00:00+08:00", "end_at": "2026-12-10T09:00:00+08:00",
    }}

    async def scenario():
        services = [CalendarChangeService(postgres_settings) for _ in range(2)]
        app.state.calendar_changes = services[0]
        tasks = [asyncio.create_task(service.run()) for service in services]
        streams = [service.events(alice.id) for service in services]
        other = services[0].events(other_owner)
        try:
            for _ in range(100):
                if all(service.listening for service in services):
                    break
                await asyncio.sleep(0.05)
            assert all(service.listening for service in services)
            for stream in [*streams, other]:
                assert await anext(stream) == "retry: 2000\n\n"
                assert "id: 0\n" in await anext(stream)

            with TestClient(app, base_url="https://testserver") as client:
                headers = {"X-CSRF-Token": _login(client, alice.email, "test-password")}
                result = await asyncio.to_thread(client.post, path, json=command, headers=headers)
                assert result.status_code == 200, result.text
                for stream in streams:
                    assert "id: 1\n" in await asyncio.wait_for(anext(stream), 3)
                assert client.get(CALENDAR).json()["events"][0]["title"] == command["event"]["title"]
                assert client.post(path, json=command, headers=headers).json() == result.json()

                with psycopg.connect(postgres_settings.postgres_dsn, autocommit=True) as db:
                    with db.transaction(force_rollback=True):
                        db.execute("DELETE FROM personal_schedule_events WHERE id=%s", (event_id,))
                    db.execute("UPDATE personal_schedule_events SET payload=payload WHERE id=%s", (event_id,))
                    assert client.get(VERSION).json() == {"revision": "1"}
                    with db.transaction():
                        db.execute("INSERT INTO personal_ideas (id,owner_id,created_at,payload) "
                                   "VALUES (%s,%s,now(),'{}')", (str(uuid4()), alice.id))
                        db.execute("INSERT INTO personal_todos (id,owner_id,due_date,payload) "
                                   "VALUES (%s,%s,CURRENT_DATE,'{}')", (str(uuid4()), alice.id))
                        db.execute("DELETE FROM personal_schedule_events WHERE id=%s", (event_id,))
                assert client.get(VERSION).json() == {"revision": "4"}
                assert services[0].version(other_owner) == 0

            services[0]._listener_closed()
            assert await anext(other, None) is None
            resumed = services[1].events(alice.id)
            assert await anext(resumed) == "retry: 2000\n\n"
            assert "id: 4\n" in await anext(resumed)
            await resumed.aclose()
        finally:
            for stream in [*streams, other]:
                await stream.aclose()
            for service in services:
                service.stop()
            await asyncio.gather(*tasks)

    asyncio.run(scenario())
