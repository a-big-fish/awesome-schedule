from uuid import uuid4, uuid5, NAMESPACE_URL
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from copy import deepcopy

import pytest

from fastapi.testclient import TestClient

from app.model.auth import AuthUser
from app.model.personal_event import PersonalEvent
from app.mapper.postgres_personal_event_mapper import PostgresPersonalEventMapper
from app.service.auth_service import hash_password
from tests.test_public_multiuser import _public_fixture, _login


def test_priority_sync_defaults_to_normal_and_legacy_edits_preserve_existing_priority(tmp_path):
    app, users, _, _, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="priority@example.com", password_hash=hash_password("password"), email_verified=True)
    users.create_user(user)
    operation = str(uuid4())
    event_id = str(uuid5(NAMESPACE_URL, f"calendar:{user.id}:{operation}"))
    # Keep the event beyond the 72-hour deadline window so the edit form still shows the manual slider.
    start = (datetime.now(ZoneInfo("Asia/Shanghai")) + timedelta(days=4)).replace(
        hour=8, minute=0, second=0, microsecond=0)
    event = {"title": "日程", "type": "personal",
             "start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat()}
    with TestClient(app, base_url="https://testserver") as client:
        headers = {"X-CSRF-Token": _login(client, user.email, "password")}

        def post(action, values, operation_id):
            return client.post(f"/my-schedule/calendar-sync/{operation_id}",
                               json={"action": action, "event_id": event_id, "event": values}, headers=headers)

        created = post("create", event, operation).json()["event"]
        assert created["priority"] == 10
        assert created["reminder_offsets_minutes"] == [0]
        assert post("edit", {**event, "priority": "high"}, uuid4()).json()["event"]["priority"] == 18
        edited = post("edit", {**event, "title": "旧客户端"}, uuid4()).json()["event"]
        assert edited["priority"] == 18
        assert edited["reminder_offsets_minutes"] == [0]
        for invalid in (0, 21, 101, "invalid", 1.5, 10.0, True):
            assert post("edit", {**event, "priority": invalid}, uuid4()).status_code == 422
        legacy = {"action": "priority", "event_id": event_id, "priority": 37, "priority_scale": 100}
        assert client.post(f"/my-schedule/calendar-sync/{uuid4()}", json=legacy,
                           headers=headers).json()["event"]["priority"] == 8
        command = {"action": "priority", "event_id": event_id, "priority": 8,
                   "priority_scale": 20, "priority_order": "m2r"}
        path = f"/my-schedule/calendar-sync/{uuid4()}"
        saved = client.post(path, json=command, headers=headers)
        assert saved.json()["event"]["priority"] == 8
        assert saved.json()["event"]["priority_order"] == "m2r"
        assert client.post(path, json=command, headers=headers).json() == saved.json()
        assert saved.json()["event"]["title"] == "旧客户端"
        assert client.get("/my-schedule/calendar-data").json()["events"][0]["priority_order"] == "m2r"
        edit = client.get(f"/my-schedule/events/{event_id}/edit")
        assert 'type="range" name="priority" min="1" max="20" step="1" value="8"' in edit.text
        direct = client.post(f"/my-schedule/events/{event_id}/priority", data={
            "csrf_token": headers["X-CSRF-Token"], "priority": "16",
        }, follow_redirects=False)
        assert direct.status_code == 303
        after = client.get("/my-schedule/calendar-data").json()["events"][0]
        assert (after["priority"], after["priority_order"], after["priority_scale"]) == (16, "m2r", 20)


def test_stored_priority_migration_preserves_new_scores():
    event = {"type": "personal", "title": "任务", "start_at": "2026-11-13T08:00:00+08:00",
             "end_at": "2026-11-13T09:00:00+08:00"}
    assert PersonalEvent.from_storage({**event, "priority": 95}).priority == 19
    assert PersonalEvent.from_storage({**event, "priority": 18}).priority == 4
    assert PersonalEvent.from_storage({**event, "priority": 18, "priority_scale": 20}).priority == 18


def test_sync_preserves_mobile_reminder_choices_and_legacy_offset(tmp_path):
    app, users, _, _, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="reminders@example.com", password_hash=hash_password("password"), email_verified=True)
    users.create_user(user)
    operation = uuid4()
    event_id = str(uuid5(NAMESPACE_URL, f"calendar:{user.id}:{operation}"))
    offsets = [180, 0, 30, 10, 60, 1440]
    event = {"title": "多档提醒", "type": "personal", "start_at": "2026-12-08T15:00:00+08:00",
             "end_at": "2026-12-08T16:00:00+08:00", "reminder_offsets_minutes": offsets}
    with TestClient(app, base_url="https://testserver") as client:
        headers = {"X-CSRF-Token": _login(client, user.email, "password")}
        command = {"action": "create", "event_id": event_id, "event": event}
        created = client.post(f"/my-schedule/calendar-sync/{operation}", json=command, headers=headers)
        assert created.status_code == 200, created.text
        assert created.json()["event"]["reminder_offsets_minutes"] == sorted(offsets)
        assert client.get("/api/mobile/v1/snapshot").json()["events"][0]["reminder_offsets_minutes"] == sorted(offsets)

        command["action"] = "edit"
        for invalid in ([0, 0], [15], [-1]):
            command["event"]["reminder_offsets_minutes"] = invalid
            assert client.post(f"/my-schedule/calendar-sync/{uuid4()}", json=command, headers=headers).status_code == 422


def test_sync_reminder_channel_switches_default_on_and_persist(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="channels@example.com", password_hash=hash_password("password"), email_verified=True)
    users.create_user(user)
    operation = str(uuid4())
    event_id = str(uuid5(NAMESPACE_URL, f"calendar:{user.id}:{operation}"))
    event = {"title": "渠道提醒", "type": "personal",
             "start_at": "2026-12-08T15:00:00+08:00", "end_at": "2026-12-08T16:00:00+08:00"}
    with TestClient(app, base_url="https://testserver") as client:
        headers = {"X-CSRF-Token": _login(client, user.email, "password")}
        command = {"action": "create", "event_id": event_id, "event": event}
        created = client.post(f"/my-schedule/calendar-sync/{operation}", json=command, headers=headers)
        assert created.status_code == 200, created.text
        assert created.json()["event"]["reminder_phone_enabled"] is True
        assert created.json()["event"]["reminder_windows_enabled"] is True
        # Old clients that omit the switches keep their request fingerprint on retry.
        assert client.post(f"/my-schedule/calendar-sync/{operation}", json=command,
                           headers=headers).json() == created.json()
        muted = {**event, "reminder_phone_enabled": False, "reminder_windows_enabled": False}
        edited = client.post(f"/my-schedule/calendar-sync/{uuid4()}", headers=headers,
                             json={"action": "edit", "event_id": event_id, "event": muted})
        assert edited.status_code == 200, edited.text
        assert edited.json()["event"]["reminder_phone_enabled"] is False
        assert edited.json()["event"]["reminder_windows_enabled"] is False
        snapshot = client.get("/api/mobile/v1/snapshot").json()["events"][0]
        assert snapshot["reminder_phone_enabled"] is False
        assert snapshot["reminder_windows_enabled"] is False
        # An old client edit that omits the switches leaves the stored values untouched.
        legacy = client.post(f"/my-schedule/calendar-sync/{uuid4()}", headers=headers,
                             json={"action": "edit", "event_id": event_id,
                                   "event": {**event, "title": "旧客户端改名"}})
        assert legacy.status_code == 200, legacy.text
        assert legacy.json()["event"]["title"] == "旧客户端改名"
        assert legacy.json()["event"]["reminder_phone_enabled"] is False
        assert legacy.json()["event"]["reminder_windows_enabled"] is False
        restored = client.post(f"/my-schedule/calendar-sync/{uuid4()}", headers=headers,
                               json={"action": "edit", "event_id": event_id,
                                     "event": {**event, "reminder_phone_enabled": True,
                                               "reminder_windows_enabled": True}})
        assert restored.status_code == 200, restored.text
        assert restored.json()["event"]["reminder_phone_enabled"] is True
        assert restored.json()["event"]["reminder_windows_enabled"] is True


def test_stale_forms_merge_only_edited_fields_and_reject_divergent_writes(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="merge@example.com", password_hash=hash_password("password"), email_verified=True)
    users.create_user(user)
    operation = uuid4()
    event_id = str(uuid5(NAMESPACE_URL, f"calendar:{user.id}:{operation}"))
    base = {"title": "原题", "type": "personal", "note": None,
            "start_at": "2026-12-21T09:00:00+08:00", "end_at": "2026-12-21T10:00:00+08:00",
            "reminder_offsets_minutes": [0, 30, 180]}
    with TestClient(app, base_url="https://testserver") as client:
        headers = {"X-CSRF-Token": _login(client, user.email, "password")}

        def submit(action, event, op=None, **kwargs):
            return client.post(f"/my-schedule/calendar-sync/{op or uuid4()}", headers=headers,
                               json=dict(action=action, event_id=event_id, event=event, **kwargs))

        assert submit("create", base, operation).status_code == 200
        desktop = {**base, "note": "新备注"}
        assert submit("edit", desktop, base_event=base).status_code == 200
        mobile = {**base, "title": "改名", "note": "", "start_at": "2026-12-21T01:00:00Z"}
        op = uuid4()
        saved = submit("edit", mobile, op, base_event=base)
        assert saved.json()["event"]["note"] == "新备注"
        assert saved.json()["event"]["title"] == "改名"
        assert submit("edit", mobile, op, base_event=base).json() == saved.json()
        stale = submit("edit", {**base, "note": "另一份"}, base_event=base, confirm_overlap=True)
        assert stale.status_code == 412
        assert stale.json()["detail"]["code"] == "edit_conflict"
        assert stale.json()["detail"]["fields"] == ["note"]
        live = client.get("/api/mobile/v1/snapshot").json()["events"][0]
        assert live["note"] == "新备注" and live["reminder_offsets_minutes"] == [0, 30, 180]
        assert submit("edit", {**desktop, "reminder_offsets_minutes": []}, base_event=desktop).status_code == 200
        assert client.get("/api/mobile/v1/snapshot").json()["events"][0]["reminder_offsets_minutes"] == []


def test_single_and_weekly_overlap_independent_of_insert_order():
    from app.mapper.memory_personal_event_mapper import MemoryPersonalEventMapper
    from app.service.personal_schedule_service import PersonalScheduleService

    series = PersonalEvent(title="周会", type="personal", repeat_weekdays=[0],
                           start_at="2026-12-14T09:00:00+08:00", end_at="2026-12-14T10:00:00+08:00")
    single = PersonalEvent(title="面试", type="interview",
                           start_at="2026-12-21T09:00:00+08:00", end_at="2026-12-21T10:00:00+08:00")
    for first, second, expected in (
        (series, single, True),
        (series, single.model_copy(update={"completed_at": single.end_at}), False),
        (series.model_copy(update={"repeat_closed_on": "2026-12-21"}), single, False),
        (series.model_copy(update={"repeat_completions": {"2026-12-21": single.end_at}}), single, False),
        (series, single.model_copy(update={"start_at": single.end_at, "end_at": single.end_at + timedelta(hours=1)}), False),
    ):
        for stored, proposed in ((first, second), (second, first)):
            schedule = PersonalScheduleService(MemoryPersonalEventMapper(), None)
            schedule.mapper.save(stored)
            assert bool(schedule.conflicting_events(proposed)) is expected


def test_sync_retries_replay_committed_receipt_and_never_resurrect_deleted_event(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    user = AuthUser(email='outbox@example.com', password_hash=hash_password('password'), email_verified=True)
    users.create_user(user)
    operation = str(uuid4())
    event_id = str(uuid5(NAMESPACE_URL, f'calendar:{user.id}:{operation}'))
    command = {'action': 'create', 'event_id': event_id, 'event': {
        'title': '队列任务', 'type': 'personal', 'start_at': '2026-11-13T08:00:00+08:00',
        'end_at': '2026-11-13T09:00:00+08:00'}}
    with TestClient(app, base_url='https://testserver') as client:
        csrf = _login(client, user.email, 'password')
        headers = {'X-CSRF-Token': csrf}
        def post(op, body):
            return client.post(f'/my-schedule/calendar-sync/{op}', json=body, headers=headers)
        first = post(operation, command)
        assert first.status_code == 200, first.text
        assert post(operation, command).json() == first.json()
        assert len(events.list_all(user.id)) == 1
        changed = {**command, 'event': {**command['event'], 'title': '不允许复用相同操作号'}}
        assert post(operation, changed).status_code == 422
        assert events.find_by_id(event_id, user.id).title == '队列任务'
        completion = str(uuid4())
        done = {'action': 'completion', 'event_id': event_id, 'completed': True}
        completed = post(completion, done)
        assert completed.status_code == 200
        assert post(completion, done).json() == completed.json()
        deletion = str(uuid4())
        deleted = post(deletion, {'action': 'delete', 'event_id': event_id})
        assert deleted.status_code == 200 and deleted.json()['deleted_id'] == event_id
        assert post(operation, command).json() == first.json()  # Late retry returns receipt only.
        assert post(deletion, {'action': 'delete', 'event_id': event_id}).json() == deleted.json()
        assert not events.list_all(user.id)
        assert client.post(f'/my-schedule/calendar-sync/{uuid4()}', json=command).status_code == 403


def test_sync_rejection_is_atomic_and_a_corrected_draft_can_retry(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    user = AuthUser(email='rollback@example.com', password_hash=hash_password('password'), email_verified=True)
    users.create_user(user)
    with TestClient(app, base_url='https://testserver') as client:
        csrf = _login(client, user.email, 'password')
        def create(title, confirm=False, op=None):
            op = op or str(uuid4())
            event_id = str(uuid5(NAMESPACE_URL, f'calendar:{user.id}:{op}'))
            body = {'action': 'create', 'event_id': event_id, 'confirm_overlap': confirm,
                    'event': {'title': title, 'type': 'personal', 'start_at': '2026-11-13T08:00:00+08:00',
                              'end_at': '2026-11-13T09:00:00+08:00'}}
            return client.post(f'/my-schedule/calendar-sync/{op}', json=body, headers={'X-CSRF-Token': csrf}), op
        assert create('已有任务')[0].status_code == 200
        response, op = create('重叠任务')
        assert response.status_code == 409 and response.json()['conflicts'] == ['已有任务']
        assert len(events.list_all(user.id)) == 1
        assert create('重叠任务', True, op)[0].status_code == 200
        assert len(events.list_all(user.id)) == 2
        # The mapper transaction also restores changes if a callback fails after writing.
        original = events.list_all(user.id)[0]
        def fail_after_save(mapper):
            mapper.delete(original.id, user.id)
            raise ValueError('rejected')
        try:
            events.execute_sync_once(user.id, str(uuid4()), 'hash', fail_after_save)
        except ValueError:
            pass
        assert events.find_by_id(original.id, user.id)


def test_sync_cannot_create_over_or_modify_another_accounts_event(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    first = AuthUser(email='first@example.com', password_hash=hash_password('password'), email_verified=True)
    second = AuthUser(email='second@example.com', password_hash=hash_password('password'), email_verified=True)
    users.create_user(first); users.create_user(second)
    op = str(uuid4())
    event_id = str(uuid5(NAMESPACE_URL, f'calendar:{first.id}:{op}'))
    body = {'action': 'create', 'event_id': event_id, 'event': {'title': '私有任务', 'type': 'personal',
            'start_at': '2026-11-13T08:00:00+08:00', 'end_at': '2026-11-13T09:00:00+08:00'}}
    with TestClient(app, base_url='https://testserver') as client:
        csrf = _login(client, first.email, 'password')
        assert client.post(f'/my-schedule/calendar-sync/{op}', json=body, headers={'X-CSRF-Token': csrf}).status_code == 200
    with TestClient(app, base_url='https://testserver') as client:
        csrf = _login(client, second.email, 'password')
        headers = {'X-CSRF-Token': csrf}
        assert client.post(f'/my-schedule/calendar-sync/{op}', json=body, headers=headers).status_code == 422
        body['action'] = 'edit'
        assert client.post(f'/my-schedule/calendar-sync/{uuid4()}', json=body, headers=headers).status_code == 404
        assert events.find_by_id(event_id, first.id).title == '私有任务'


def test_sync_repeat_completion_close_and_overdue_operations(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    user = AuthUser(email='actions@example.com', password_hash=hash_password('password'), email_verified=True)
    users.create_user(user)
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    with TestClient(app, base_url='https://testserver') as client:
        csrf = _login(client, user.email, 'password')
        def post(body, op=None):
            return client.post(f'/my-schedule/calendar-sync/{op or uuid4()}', json=body, headers={'X-CSRF-Token': csrf})
        def create(title, repeat=False):
            op = str(uuid4())
            event_id = str(uuid5(NAMESPACE_URL, f'calendar:{user.id}:{op}'))
            start = (now - timedelta(days=2)).replace(hour=8, minute=0)
            response = post({'action':'create', 'event_id':event_id, 'confirm_overlap':True,
                'event':{'title':title, 'type':'personal', 'start_at':start.isoformat(),
                         'end_at':(start+timedelta(hours=1)).isoformat(),
                         'repeat_weekdays':list(range(7)) if repeat else []}}, op)
            assert response.status_code == 200, response.text
            return event_id
        repeat = create('每日任务', True)
        day = now.date().isoformat()
        done = post({'action':'completion', 'event_id':repeat, 'occurrence_day':day, 'completed':True})
        assert day in done.json()['event']['repeat_completions']
        restored = post({'action':'completion', 'event_id':repeat, 'occurrence_day':day, 'completed':False})
        assert day not in restored.json()['event']['repeat_completions']
        assert post({'action':'close_repeat', 'event_id':repeat}).json()['event']['repeat_closed_on']
        expired = create('延期任务')
        op = str(uuid4())
        command = {'action':'defer', 'event_id':expired, 'end_at':(now+timedelta(days=1)).isoformat()}
        deferred = post(command, op)
        assert deferred.status_code == 200 and post(command, op).json() == deferred.json()
        cancelled = create('废除任务')
        assert post({'action':'cancel', 'event_id':cancelled}).json()['event']['cancelled_at']
        assert post({'action':'completion', 'event_id':cancelled, 'completed':True}).status_code == 422
        expired_unfinished = create('过期未完成任务')
        op = str(uuid4())
        command = {'action':'expired', 'event_id':expired_unfinished}
        expired_response = post(command, op)
        assert expired_response.status_code == 200
        assert expired_response.json()['event']['expired_unfinished_at']
        assert expired_response.json()['event']['reminder_offsets_minutes'] == []
        assert post(command, op).json() == expired_response.json()


def test_sync_delete_soft_deletes_repeat_series_and_keeps_completions(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    user = AuthUser(email='repeat-delete@example.com', password_hash=hash_password('password'), email_verified=True)
    users.create_user(user)
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    with TestClient(app, base_url='https://testserver') as client:
        csrf = _login(client, user.email, 'password')
        headers = {'X-CSRF-Token': csrf}
        def post(body, op=None):
            return client.post(f'/my-schedule/calendar-sync/{op or uuid4()}', json=body, headers=headers)
        operation = str(uuid4())
        event_id = str(uuid5(NAMESPACE_URL, f'calendar:{user.id}:{operation}'))
        start = (now - timedelta(days=2)).replace(hour=8, minute=0, second=0, microsecond=0)
        created = post({'action': 'create', 'event_id': event_id, 'confirm_overlap': True,
            'event': {'title': '每日任务', 'type': 'personal', 'start_at': start.isoformat(),
                      'end_at': (start + timedelta(hours=1)).isoformat(),
                      'repeat_weekdays': list(range(7))}}, operation)
        assert created.status_code == 200, created.text
        day = (now.date() - timedelta(days=1)).isoformat()
        done = post({'action': 'completion', 'event_id': event_id, 'occurrence_day': day, 'completed': True})
        assert done.status_code == 200 and day in done.json()['event']['repeat_completions']
        deleted = post({'action': 'delete', 'event_id': event_id})
        assert deleted.status_code == 200 and deleted.json()['deleted_id'] == event_id
        assert deleted.json()['event'] is None
        stored = events.find_by_id(event_id, user.id)
        assert stored is not None and stored.deleted_at
        assert day in stored.repeat_completions
        snapshot = client.get('/api/mobile/v1/snapshot').json()
        assert snapshot['events'][0]['deleted_at'] == stored.deleted_at
        assert day in snapshot['events'][0]['repeat_completions']


def test_postgres_receipt_and_event_share_one_commit_and_rollback_together():
    """Transaction-aware connection double: an inner commit would make this test fail."""
    class Database:
        events = None
        receipts = None
        fail_receipt = False
        commits = 0

        def __init__(self):
            self.events, self.receipts = {}, {}

        def connection(self):
            db = self
            class Connection:
                def __enter__(self):
                    self.before = deepcopy((db.events, db.receipts))
                    return self

                def __exit__(self, kind, *_):
                    if kind:
                        db.events, db.receipts = self.before

                def commit(self):
                    db.commits += 1
                    self.before = deepcopy((db.events, db.receipts))

                def execute(self, sql, params):
                    row = None
                    if sql.startswith('SELECT request_hash'):
                        row = db.receipts.get(params)
                    elif sql.startswith('INSERT INTO personal_schedule_events'):
                        db.events[params[0]] = params[2].obj
                    elif sql.startswith('INSERT INTO personal_calendar_sync_receipts'):
                        if db.fail_receipt:
                            raise RuntimeError('lost connection before receipt insert')
                        db.receipts[params[:2]] = {'request_hash':params[2], 'payload':params[3].obj}
                    class Cursor:
                        def fetchone(self):
                            return row
                    return Cursor()
            return Connection()

    db = Database()
    def mapper():
        instance = object.__new__(PostgresPersonalEventMapper)
        instance.settings = None
        instance._connection_factory = db.connection
        return instance
    event = PersonalEvent(owner_id='owner', type='personal', title='原子写入',
                          start_at=datetime(2026,11,13,8,tzinfo=ZoneInfo('Asia/Shanghai')),
                          end_at=datetime(2026,11,13,9,tzinfo=ZoneInfo('Asia/Shanghai')))
    def apply(bound):
        bound.save(event)
        return {'event_id': event.id}
    db.fail_receipt = True
    with pytest.raises(RuntimeError):
        mapper().execute_sync_once('owner','operation','hash',apply)
    assert not db.events and not db.receipts and db.commits == 0
    db.fail_receipt = False
    assert mapper().execute_sync_once('owner','operation','hash',apply) == {'event_id':event.id}
    assert db.commits == 1 and len(db.events) == len(db.receipts) == 1
    def must_not_reapply(_):
        raise AssertionError('receipt lost across mapper instances')
    assert mapper().execute_sync_once('owner','operation','hash',must_not_reapply) == {'event_id':event.id}


def test_sync_overlap_filters_completed_and_cancelled_occurrences(tmp_path):
    app, users, _, events, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="overlap@example.com", password_hash=hash_password("password"), email_verified=True)
    users.create_user(user)
    zone = ZoneInfo("Asia/Shanghai")

    def time(day, hour):
        return datetime(2026, 11, day, hour, tzinfo=zone)

    events.save(PersonalEvent(owner_id=user.id, title="已完成事项", type="personal",
                              start_at=time(16, 8), end_at=time(16, 10), completed_at=time(16, 9)))
    events.save(PersonalEvent(owner_id=user.id, title="已废除事项", type="personal",
                              start_at=time(16, 8), end_at=time(16, 10), cancelled_at=time(16, 9)))
    events.save(PersonalEvent(owner_id=user.id, title="每周复习", type="personal",
                              start_at=time(9, 8), end_at=time(9, 10), repeat_weekdays=[0],
                              repeat_completions={"2026-11-16": time(16, 9)}, repeat_closed_on="2026-11-30"))
    events.save(PersonalEvent(owner_id=user.id, title="尚未完成", type="personal",
                              start_at=time(23, 8), end_at=time(23, 9)))

    with TestClient(app, base_url="https://testserver") as client:
        headers = {"X-CSRF-Token": _login(client, user.email, "password")}

        def create(day, start=8, end=9):
            operation = str(uuid4())
            event_id = str(uuid5(NAMESPACE_URL, f"calendar:{user.id}:{operation}"))
            return client.post(f"/my-schedule/calendar-sync/{operation}", headers=headers, json={
                "action": "create", "event_id": event_id,
                "event": {"title": "新增事项", "type": "personal",
                          "start_at": time(day, start).isoformat(), "end_at": time(day, end).isoformat()},
            })

        assert create(16).status_code == 200
        pending = create(23)
        assert pending.status_code == 409
        assert set(pending.json()["conflicts"]) == {"每周复习", "尚未完成"}
        assert create(23, 10, 11).status_code == 200  # Adjacent to the open occurrence.
        assert create(30).status_code == 200  # No occurrence from the closed date.
