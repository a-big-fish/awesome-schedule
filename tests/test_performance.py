"""Performance collection stays bounded, anonymous, asynchronous and admin-only."""

import json
import sqlite3
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.dependencies import get_event_interpret_service
from app.core.performance import RequestTimings, node_for_path, request_timings, timed_postgres_connect
from app.core.postgres_pool import (
    SharedScope,
    connection,
    release_shared_connection,
    shared_connection,
)
from app.model.auth import AuthUser
from app.service.auth_service import hash_password
from app.service.event_text_parser import EventInterpretService
from app.service.performance_service import PerformanceService
from app.controller.schema.performance_dto import PerformanceBatch
from pydantic import ValidationError
from tests.test_public_multiuser import _login, _public_fixture


def test_async_storage_persists_distributions_and_prunes_old_samples(tmp_path):
    path = tmp_path / "performance.sqlite3"
    store = PerformanceService(path)
    for duration in (10, 100, 1000, 2000):
        store.record("calendar", "server", "request", duration, 500 if duration == 2000 else 200)
    store.record("calendar", "browser", "request", 1200, 0)
    store.record("editor", "browser", "longtask", 300)
    assert not path.exists()  # record() performs no filesystem I/O.
    store.start()
    store.stop()
    snapshot = store.dashboard()
    assert snapshot["server_count"] == 4 and snapshot["browser_count"] == 1
    assert snapshot["errors"] == 1 and snapshot["longtasks"] == 1
    group = next(row for row in snapshot["groups"] if row["source"] == "server")
    assert (group["p50"], group["p95"]) == (100, 2000)
    assert len(snapshot["trend"]) == 24
    with sqlite3.connect(path) as connection:
        assert [row[1] for row in connection.execute("PRAGMA table_info(samples)")] == [
            "id", "received", "node", "source", "metric", "duration", "status", "channel", "trace_id"]
        connection.execute("INSERT INTO samples(received,node,source,metric,duration,status) VALUES(?,?,?,?,?,?)",
                           (time.time() - 8 * 86400, "calendar", "server", "request", 10, 200))
    restarted = PerformanceService(path)
    restarted.start()
    deadline = time.monotonic() + 2
    while not restarted.ready and time.monotonic() < deadline:
        time.sleep(.01)
    restarted.stop()
    assert restarted.dashboard()["server_count"] == 4
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 6


def test_writer_health_is_persisted_so_restarts_cannot_hide_dropped_samples(tmp_path):
    path = tmp_path / "health.sqlite3"
    store = PerformanceService(path)
    for _ in range(2001):
        store.record("calendar", "server", "request", 10)
    assert store.dropped == 1  # The queue is bounded; one sample never enqueued.
    store.start()
    store.stop()
    snapshot = store.dashboard()
    assert snapshot["dropped"] == 1 and snapshot["written"] > 0
    assert snapshot["persisted"]["dropped"] == 1
    assert snapshot["persisted"]["samples"] == snapshot["written"]
    assert snapshot["persisted"]["last_drop"] is not None and snapshot["persisted"]["write_failures"] == 0
    restarted = PerformanceService(path)
    restarted.record("calendar", "server", "request", 20)
    restarted.start()
    restarted.stop()
    fresh = restarted.dashboard()
    assert fresh["dropped"] == 0 and fresh["written"] == 1  # In-process counters start over.
    assert fresh["persisted"]["dropped"] == 1  # The on-disk record keeps the loss visible.
    assert fresh["persisted"]["samples"] == snapshot["written"] + 1  # Totals accumulate across restarts.


def test_full_queue_and_broken_storage_do_not_raise_into_business_requests(tmp_path):
    invalid_path = tmp_path / "not-a-directory"
    invalid_path.write_text("occupied")
    store = PerformanceService(invalid_path / "performance.sqlite3")
    for _ in range(2001):
        store.record("calendar", "server", "request", 10)
    assert store.queue.qsize() == 2000 and store.dropped == 1
    store.start()
    deadline = time.monotonic() + 2
    while not store.write_failures and time.monotonic() < deadline:
        time.sleep(.01)
    store.stop()
    assert not store.dashboard()["ready"] and store.write_failures > 0


def test_empty_performance_dashboard_has_an_explicit_healthy_empty_state(tmp_path):
    store = PerformanceService(tmp_path / "empty.sqlite3")
    store.start()
    deadline = time.monotonic() + 2
    while not store.ready and time.monotonic() < deadline:
        time.sleep(.01)
    store.stop()
    result = store.dashboard()
    assert result["ready"] and result["groups"] == [] and result["slow"] == []
    assert result["server_count"] == result["browser_count"] == 0
    assert all(row["count"] == 0 for row in result["trend"])


def test_mobile_stream_keeps_setup_errors_and_slow_samples_visible(tmp_path):
    store = PerformanceService(tmp_path / "stream.sqlite3")
    store.record("mobile_stream", "server", "request", 30_000, 503, channel="windows")
    store.record("mobile", "server", "request", 100, 200, channel="windows")
    store.start()
    store.stop()
    result = store.dashboard(channel="windows")
    assert result["server_count"] == 2 and result["errors"] == 1
    assert [row["duration"] for row in result["slow"]] == [30_000]
    groups = {(row["node"], row["metric"]): row for row in result["groups"]}
    assert groups[("客户端实时同步流", "request")]["p95"] == 30_000
    assert groups[("客户端实时同步流", "request")]["errors"] == 1
    assert groups[("客户端同步/API", "request")]["p95"] == 100


@pytest.mark.parametrize("path,method,node", [
    ("/my-schedule", "GET", "calendar"),
    ("/my-schedule/", "GET", "calendar"),
    ("/", "GET", "home"),
    ("/my-schedule/new", "GET", "schedule_new"),
    ("/my-schedule/experiences/plaza", "GET", "plaza"),
    ("/my-schedule/experiences/plaza/private-id", "GET", "plaza_detail"),
    ("/my-schedule/experiences", "GET", "experiences"),
    ("/my-schedule/interviews", "GET", "interviews"),
    ("/my-schedule/interviews/private-id", "GET", "interview_detail"),
    ("/my-schedule/resume", "POST", "resume_upload"),
    ("/my-schedule/resume/current", "GET", "resume_state"),
    ("/my-schedule/profile", "GET", "profile"),
    ("/auth/logout", "POST", "logout"),
    ("/auth/forgot-password", "GET", "account"),
    ("/auth/reset-password", "POST", "account"),
    ("/auth/verify", "GET", "account"),
    ("/auth/resend-verification", "POST", "account"),
    ("/my-schedule/reference-title?url=https://private.example/secret", "GET", "reference_titles"),
    ("/resumes/private-id/images/private-image-id", "GET", "resume_file"),
    ("/my-schedule/experiences/private-id/export.pdf?title=secret", "GET", "pdf"),
    ("/my-schedule/experiences/private-id/draft", "POST", "draft"),
    ("/my-schedule/experiences/private-id/parse-file", "POST", "parse"),
    ("/my-schedule/events/private-id/completion", "POST", "event_write"),
    ("/my-schedule/admin/performance", "GET", None),
    ("/my-schedule/telemetry", "POST", None),
    ("/api/mobile/v1/sync/events", "GET", "mobile_stream"),
    ("/api/mobile/v1/sync/version", "GET", "mobile_version"),
    ("/api/mobile/v1/bagu/plaza", "GET", "bagu"),
    ("/api/mobile/v1/bagu/plaza/private-id", "GET", "bagu_detail"),
    ("/api/mobile/v1/bagu/favorites/sync", "POST", "bagu_favorite"),
    ("/api/mobile/v1/bagu/private-id/annotation", "POST", "bagu_annotation"),
    ("/api/mobile/v1/bagu/private-id/review", "POST", "bagu_review"),
    ("/api/mobile/v1/todo-sync/private-id", "POST", "todo_sync"),
    ("/my-schedule/bagu/plaza", "GET", "bagu"),
    ("/my-schedule/bagu/plaza/private-id", "GET", "bagu_detail"),
    ("/my-schedule/bagu/private-id/annotation", "POST", "bagu_annotation"),
    ("/my-schedule/resume/assistant/mock/sessions", "GET", "resume_assistant"),
    ("/my-schedule/resume/assistant/mock/private-id", "GET", "resume_assistant"),
    ("/my-schedule/resume/review", "POST", "resume_assistant"),
    ("/download", "GET", "download"),
    ("/download/android", "GET", "android_download"),
    ("/my-schedule/note-images/private-id", "GET", "note_image"),
    ("/my-schedule/resume/assistant/models/private-id", "DELETE", "resume_models"),
    ("/my-schedule/resume/assistant/reviews/private-id", "GET", "resume_reviews"),
    ("/download/windows/updates/private-filename", "GET", "windows_update"),
    ("/static/logo.png", "GET", None),
])
def test_nodes_never_retain_resource_ids_or_query_parameters(path, method, node):
    assert node_for_path(path, method) == node


def test_web_collector_matches_the_web_node_catalog():
    import re
    from pathlib import Path
    from app.core.performance import NATIVE_ONLY_NODES, NODE_LABELS
    source = Path(__file__).resolve().parents[1] / "app/static/js/performance_collector.js"
    block = source.read_text(encoding="utf-8").split("const nodes = new Set([", 1)[1].split("]);", 1)[0]
    assert set(re.findall(r"'([a-z_]+)'", block)) == set(NODE_LABELS) - NATIVE_ONLY_NODES


@pytest.mark.parametrize("path,method,node", [
    ("/api/mobile/v1/snapshot", "GET", "mobile_snapshot"),
    ("/api/mobile/v1/session", "GET", "mobile_session"),
    ("/api/mobile/v1/events/parse", "POST", "event_parse"),
    ("/api/mobile/v1/speech/transcribe", "POST", "speech"),
    ("/api/mobile/v1/workspace/interviews", "GET", "interviews"),
    ("/api/mobile/v1/workspace/resume", "GET", "resume_state"),
    ("/api/mobile/v1/workspace/resume", "POST", "resume_upload"),
    ("/api/mobile/v1/workspace/resume/document", "GET", "resume_file"),
])
def test_mobile_workspace_mappings_remain_stable(path, method, node):
    assert node_for_path(path, method) == node


def test_mobile_interpretation_keeps_voice_and_typed_nodes():
    assert node_for_path("/api/mobile/v1/events/interpret", "POST", voice=True) == "voice_interpret"
    assert node_for_path("/api/mobile/v1/events/interpret", "POST") == "event_interpret"


def test_performance_batch_accepts_windows_toast_show():
    batch = PerformanceBatch.model_validate({"samples": [
        {"node": "windows_toast", "metric": "show", "duration": 10, "status": 200}]})
    assert batch.samples[0].node == "windows_toast"
    assert batch.samples[0].metric == "show"


def test_database_phases_include_failed_queries_without_retaining_sql(monkeypatch):
    connection = MagicMock()
    cursor = MagicMock()
    connection.cursor.return_value = cursor
    cursor.execute.side_effect = RuntimeError("failed query")
    pool = MagicMock()
    pool.connection.return_value.__enter__.return_value = connection
    monkeypatch.setattr("app.core.postgres_pool.get_pool", lambda *args, **kwargs: pool)
    timings = RequestTimings()
    token = request_timings.set(timings)
    try:
        with timed_postgres_connect("not-a-real-dsn") as timed:
            with timed.cursor() as query:
                with pytest.raises(RuntimeError):
                    query.execute("private sql", ["private parameters"])
    finally:
        request_timings.reset(token)
    assert set(timings.values) == {"db_pool_wait", "db_query"}
    assert all(duration >= 0 for duration in timings.values.values())


def test_shared_read_connection_is_autocommit_and_release_is_measured(monkeypatch):
    calls = []

    class Scope:
        def __enter__(self):
            return object()

        def __exit__(self, *args):
            time.sleep(0.02)
            return False

    class Pool:
        def connection(self, timeout):
            return Scope()

    monkeypatch.setattr("app.core.postgres_pool.get_pool",
                        lambda *args, **kwargs: calls.append(kwargs) or Pool())
    timings = RequestTimings()
    token = request_timings.set(timings)
    shared = SharedScope()
    shared_token = shared_connection.set(shared)
    try:
        with connection("not-a-real-dsn", row_factory=dict) as borrowed:
            assert borrowed is not None
        release_shared_connection()
    finally:
        shared_connection.reset(shared_token)
        request_timings.reset(token)
    assert calls == [{"autocommit": True, "row_factory": dict}]
    assert "db_pool_wait" in timings.values and "db_release" in timings.values
    assert timings.values["db_release"] >= 15
    assert "db_query" not in timings.values


def test_write_connections_keep_transaction_semantics(monkeypatch):
    calls = []

    class Scope:
        def __enter__(self):
            return object()

        def __exit__(self, *args):
            return False

    class Pool:
        def connection(self, timeout):
            return Scope()

    monkeypatch.setattr("app.core.postgres_pool.get_pool",
                        lambda *args, **kwargs: calls.append(kwargs) or Pool())
    with connection("not-a-real-dsn", row_factory=dict):
        pass
    assert calls == [{"row_factory": dict}]


def test_performance_ingestion_permissions_validation_and_no_self_collection(tmp_path):
    app, mapper, _, _, _, _ = _public_fixture(tmp_path)
    ordinary = AuthUser(email="metrics@example.com", password_hash=hash_password("test-password"), email_verified=True)
    admin = AuthUser(username="metrics-admin", password_hash=hash_password("test-password"),
                     email_verified=True, is_admin=True)
    mapper.create_user(ordinary)
    mapper.create_user(admin)
    payload = json.dumps({"samples": [{"node": "calendar", "metric": "request", "duration": 1234.5, "status": 200}]})
    with TestClient(app, base_url="https://testserver") as client:
        assert 'name="performance-csrf"' not in client.get("/auth/login").text
        assert client.get("/my-schedule/admin/performance", follow_redirects=False).status_code == 303
        assert client.post("/my-schedule/telemetry", data={"payload": payload}).status_code == 401
        csrf = _login(client, ordinary.email, "test-password")
        assert client.get("/my-schedule/admin/performance").status_code == 403
        assert client.post("/my-schedule/telemetry", data={"payload": payload}).status_code == 403
        assert client.post("/my-schedule/telemetry", data={"csrf_token": csrf, "payload": payload}).status_code == 204
        assert client.post("/my-schedule/telemetry", data={"csrf_token": csrf, "payload": payload},
                           headers={"User-Agent": "Chrome AwesomeInterview/Android"}).status_code == 204
        corrections = json.dumps({"samples": [
            {"node": "voice_interpret", "metric": "draft_correction", "duration": 0, "correction_mask": 0},
            {"node": "voice_interpret", "metric": "draft_correction", "duration": 0, "correction_mask": 5},
        ]})
        assert client.post("/my-schedule/telemetry", data={"csrf_token": csrf, "payload": corrections},
                           headers={"X-Awesome-Client": "android"}).status_code == 204
        invalid = json.dumps({"samples": [{"node": "/secret-account", "metric": "request", "duration": 10}]})
        response = client.post("/my-schedule/telemetry", data={"csrf_token": csrf, "payload": invalid})
        assert response.status_code == 422 and "secret-account" not in response.text
        oversized = json.dumps({"samples": [{"node": "calendar", "metric": "request", "duration": 10}] * 21})
        assert client.post("/my-schedule/telemetry", data={"csrf_token": csrf, "payload": oversized}).status_code == 422
        assert client.post("/my-schedule/telemetry", data={"csrf_token": csrf, "payload": "x" * 12001}).status_code == 413
        client.cookies.clear()
        _login(client, "metrics-admin", "test-password")
        assert client.get("/my-schedule/admin").status_code == 200
        assert client.get("/my-schedule/admin/performance?hours=2").status_code == 422
        assert client.get("/my-schedule/admin/performance?channel=invalid").status_code == 422
        assert client.get("/my-schedule/admin/performance").status_code == 200
        calendar = client.get("/my-schedule")
        assert "app;dur=" in calendar.headers["server-timing"]
        assert "auth;dur=" in calendar.headers["server-timing"]
    stored = app.state.performance.dashboard()
    assert any(row["channel"] == "android" and row["source"] == "browser" for row in stored["groups"])
    assert any(row["source"] == "browser" and row["p95"] == 1234.5 for row in stored["groups"])
    assert all(row["node"] not in {"admin", "telemetry"} for row in stored["groups"])
    assert not any(row["metric"] == "draft_correction" for row in stored["groups"])
    assert stored["draft_corrections"] == [
        {"node": "语音转写生成日程", "saved": 2, "start_at": 1, "end_at": 0, "event_type": 1}
    ]
    assert ordinary.email not in json.dumps(stored) and ordinary.id not in json.dumps(stored)


def test_android_voice_and_typed_interpretation_are_tracked_separately(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="voice-metrics@example.test", password_hash=hash_password("test-pass"),
                    email_verified=True)
    users.create_user(user)

    class FakeSpeech:
        async def transcribe(self, pcm, cuid):
            return "明天下午三点和字节面试", "sensevoice"

    def complete(request):
        if request.headers.get("authorization") == "Bearer rate-limited-key":
            return httpx.Response(429, json={"error": {"code": "1305"}})
        tomorrow = (datetime.now(ZoneInfo("Asia/Shanghai")) + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0)
        draft = {"title": "和字节面试", "event_type": "interview", "start_at": tomorrow.isoformat(),
                 "end_at": (tomorrow + timedelta(hours=1)).isoformat()}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(draft)}}]})

    app.state.speech = FakeSpeech()
    settings = Settings(_env_file=None, glm_4_7_flash_key="test-key")
    app.dependency_overrides[get_event_interpret_service] = lambda: EventInterpretService(
        settings, transport=httpx.MockTransport(complete),
    )
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.email, "test-pass")
        headers = {"X-CSRF-Token": csrf, "X-Awesome-Client": "android"}
        voice_trace = "ab" * 16
        fallback_trace = "de" * 16
        speech = client.post("/api/mobile/v1/speech/transcribe", content=b"\x01\x02", headers=headers)
        assert speech.status_code == 200
        assert "speech_audio_read;dur=" in speech.headers["server-timing"]
        body = {"text": speech.json()["text"]}
        for capture in ("voice", "typed"):
            result = client.post("/api/mobile/v1/events/interpret", json=body,
                                 headers={**headers, "X-Awesome-Capture": capture,
                                          "X-Awesome-Trace-ID": voice_trace if capture == "voice" else "not-a-trace"})
            assert result.json()["engine"] == "llm"
            assert "event_llm;dur=" in result.headers["server-timing"]
        app.dependency_overrides[get_event_interpret_service] = lambda: EventInterpretService(
            Settings(_env_file=None, glm_4_7_flash_key="rate-limited-key"), transport=httpx.MockTransport(complete),
        )
        fallback = client.post("/api/mobile/v1/events/interpret", json=body, headers={
            **headers, "X-Awesome-Capture": "voice", "X-Awesome-Trace-ID": fallback_trace,
        })
        assert fallback.json()["fallback_reason"] == "rate_limited"

        samples = [
            {"node": "speech", "metric": "speech_result", "duration": 800, "status": 200, "trace_id": voice_trace},
            {"node": "speech", "metric": "asr_stream_decode", "duration": 52.8, "trace_id": voice_trace},
            {"node": "voice_interpret", "metric": "draft_result", "duration": 1250, "status": 200,
             "trace_id": voice_trace},
            {"node": "voice_interpret", "metric": "draft_result", "duration": 100, "status": 0},
        ]
        response = client.post("/my-schedule/telemetry", headers=headers,
                               data={"csrf_token": csrf, "payload": json.dumps({"samples": samples})})
        assert response.status_code == 204
        too_much = {"samples": [samples[0] | {"trace_id": "forbidden@example.test"}]}
        assert client.post("/my-schedule/telemetry", headers=headers,
                           data={"payload": json.dumps(too_much)}).status_code == 422

    snapshot = app.state.performance.dashboard(channel="android")
    groups = {(row["node"], row["metric"]): row for row in snapshot["groups"]}
    assert ("手机语音识别", "request") in groups
    assert ("语音转写生成日程", "event_llm") in groups
    assert ("自然语言日程解析", "event_llm") in groups
    assert groups[("手机语音识别", "speech_result")]["p99"] == 800
    draft = groups[("语音转写生成日程", "draft_result")]
    assert (draft["count"], draft["p95"], draft["errors"]) == (2, 1250, 1)
    traces = {trace["id"]: trace["steps"] for trace in snapshot["recent_traces"]}
    assert {voice_trace, fallback_trace} == traces.keys()
    assert any(step["metric"] == "端侧流式解码累计耗时" and step["source"] == "browser"
               and step["duration"] == 52.8 for step in traces[voice_trace])
    assert any(step["metric"] == "LLM 文本转日程草稿" and step["status"] == 429
               for step in traces[fallback_trace])
    assert any(step["metric"] == "LLM 失败后回退到规则" and step["status"] == 200
               for step in traces[fallback_trace])
    assert user.email not in json.dumps(snapshot)
    assert node_for_path("/my-schedule/experiences/plaza", search=True) == "plaza_search"


def test_disabled_performance_does_not_create_files(tmp_path):
    app, mapper, _, _, _, _ = _public_fixture(tmp_path)
    app.state.performance.enabled = False
    app.state.settings.performance_enabled = False
    user = AuthUser(email="disabled@example.com", password_hash=hash_password("test-password"), email_verified=True)
    mapper.create_user(user)
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, user.email, "test-password")
        assert 'name="performance-csrf"' not in client.get("/my-schedule/new").text
    assert not app.state.performance.path.exists()


def test_channel_migration_and_filtered_metrics(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE samples (id INTEGER PRIMARY KEY, received REAL, node TEXT, "
                           "source TEXT, metric TEXT, duration REAL, status INTEGER)")
        connection.execute("INSERT INTO samples VALUES (1, ?, 'calendar', 'server', 'request', 300, 200)", (time.time(),))
    store = PerformanceService(path)
    store.record("calendar", "server", "request", 10, channel="web")
    store.record("calendar", "server", "request", 500, 503, channel="android")
    store.record("calendar", "browser", "request", 600, channel="android")
    store.record("calendar", "server", "request", 20, channel="windows")
    store.start()
    store.stop()
    overview = store.dashboard()
    assert {row["key"]: row["requests"] for row in overview["channels"]} == {
        "web": 1, "windows": 1, "android": 1, "unknown": 1}
    android = store.dashboard(channel="android")
    assert android["server_count"] == android["browser_count"] == android["errors"] == 1
    assert all(row["channel"] == "android" for row in android["groups"] + android["slow"])
    assert store.dashboard(channel="windows")["server_count"] == 1
    assert store.dashboard(channel="unknown")["server_count"] == 1


@pytest.mark.parametrize("headers, expected", [
    ({}, "web"), ({"user-agent": "Android Chrome"}, "web"),
    ({"user-agent": "Chrome AwesomeInterview/Android"}, "android"),
    ({"user-agent": "Edge AwesomeInterview/Windows"}, "windows"),
    ({"x-awesome-client": "android"}, "android"),
    ({"x-awesome-client": "arbitrary-private-text"}, "web"),
])
def test_client_channel_uses_fixed_markers(headers, expected):
    from starlette.requests import Request
    from app.core.performance import channel_for_request
    request = Request({"type": "http", "headers": [(k.encode(), v.encode()) for k, v in headers.items()]})
    assert channel_for_request(request) == expected


def test_performance_batches_are_rate_limited(tmp_path):
    app, mapper, _, _, _, _ = _public_fixture(tmp_path)
    user = AuthUser(email="rate@example.com", password_hash=hash_password("test-password"), email_verified=True)
    mapper.create_user(user)
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.email, "test-password")
        data = {"csrf_token": csrf, "payload": json.dumps({"samples": [
            {"node": "calendar", "metric": "request", "duration": 10}]})}
        for _ in range(30):
            assert client.post("/my-schedule/telemetry", data=data).status_code == 204
        response = client.post("/my-schedule/telemetry", data=data)
        assert response.status_code == 429 and response.headers["retry-after"] == "60"


def test_unhandled_business_failure_still_records_a_failed_server_sample(tmp_path):
    from app.core.dependencies import get_personal_schedule_service
    app, mapper, _, _, _, _ = _public_fixture(tmp_path)
    user = AuthUser(email="failure@example.com", password_hash=hash_password("test-password"), email_verified=True)
    mapper.create_user(user)

    def unavailable():
        raise RuntimeError("backend unavailable")

    app.dependency_overrides[get_personal_schedule_service] = unavailable
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as client:
        _login(client, user.email, "test-password")
        assert client.get("/my-schedule").status_code == 500
    rows = app.state.performance.dashboard()["groups"]
    assert any(row["node"] == "日程表" and row["metric"] == "request" and row["errors"] == 1 for row in rows)


@pytest.mark.parametrize("changes", [
    {"duration": -1}, {"duration": float("nan")}, {"duration": 120001},
    {"metric": "arbitrary"}, {"path": "/private-id"}, {"status": 1},
])
def test_client_samples_reject_unbounded_or_identifying_fields(changes):
    sample = {"node": "calendar", "metric": "request", "duration": 10, **changes}
    with pytest.raises(ValidationError):
        PerformanceBatch.model_validate({"samples": [sample]})


def test_parse_and_export_phases_keep_only_numeric_timings():
    from app.model.interview_experience import InterviewExperience
    from app.service.interview_experience_export import export_markdown
    from app.service.interview_experience_parser import parse_experience_text
    timings = RequestTimings()
    token = request_timings.set(timings)
    try:
        parse_experience_text("1 private question")
        export_markdown(InterviewExperience(owner_id="local", title="private title"), [])
    finally:
        request_timings.reset(token)
    assert set(timings.values) == {"parse_text", "markdown_render"}
    assert "private" not in repr(timings.values)


def test_windows_percentiles_and_request_trace_join(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="win-trace@example.test", password_hash=hash_password("test-pass"),
                    email_verified=True)
    users.create_user(user)
    trace_id = "ec" * 16
    headers = {"X-Awesome-Client": "windows", "X-Awesome-Trace-ID": trace_id}
    durations = [*range(1, 20), 75]
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.email, "test-pass")
        assert client.get("/api/mobile/v1/calendar", headers=headers).status_code == 200

        # A trace reused by another channel must not mix stages into the Windows chain.
        assert client.get("/api/mobile/v1/calendar", headers=headers | {"X-Awesome-Client": "android"}).status_code == 200
        samples = [{"node": "calendar", "metric": "response_decode", "duration": duration,
                    "status": 0 if duration == 75 else 200, "trace_id": trace_id}
                   for duration in durations]
        for channel in ("windows", "web"):
            response = client.post("/my-schedule/telemetry", headers={"X-Awesome-Client": channel},
                                   data={"csrf_token": csrf, "payload": json.dumps({"samples": samples})})
            assert response.status_code == 204

    dashboard = app.state.performance.dashboard(channel="windows")
    group = next(row for row in dashboard["groups"] if row["metric"] == "response_decode")
    assert (group["count"], group["p95"], group["p99"], group["errors"]) == (20, 19, 75, 1)
    trace, = dashboard["recent_traces"]
    assert trace["id"] == trace_id and trace["channel"] == "windows"
    assert sum(step["source"] == "server" and step["metric_key"] == "request"
               for step in trace["steps"]) == 1
    assert sum(step["source"] == "browser" and step["metric_key"] == "response_decode"
               for step in trace["steps"]) == 20
    assert not app.state.performance.dashboard(channel="web")["recent_traces"]
    android_trace, = app.state.performance.dashboard(channel="android")["recent_traces"]
    assert android_trace["channel"] == "android"
    assert all(step["source"] == "server" for step in android_trace["steps"])
