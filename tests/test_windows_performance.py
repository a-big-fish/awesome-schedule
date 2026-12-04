"""Windows operation metrics must reach the admin percentiles under the Windows channel."""

import json

from fastapi.testclient import TestClient

from app.core.performance import node_for_path
from app.model.auth import AuthUser
from app.service.auth_service import hash_password
from tests.test_public_multiuser import _login, _public_fixture


def test_windows_metrics_are_stored_and_grouped_without_web_samples(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(username="windows-metrics", password_hash=hash_password("test-password"), email_verified=True)
    users.create_user(user)
    samples = [
        {"node": "mobile_snapshot", "metric": "response_decode", "duration": 20},
        {"node": "mobile_snapshot", "metric": "response_decode", "duration": 70, "status": 0},
        {"node": "windows_outbox", "metric": "sync_outbox", "duration": 550},
        {"node": "windows_portable", "metric": "portable_open", "duration": 80},
        {"node": "windows_update", "metric": "update_download", "duration": 180000},
    ]
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.username, "test-password")
        data = {"csrf_token": csrf, "payload": json.dumps({"samples": samples})}
        for channel in ("windows", "web"):
            assert client.post("/my-schedule/telemetry", data=data, headers={
                "X-Awesome-Client": channel,
            }).status_code == 204
        data["payload"] = json.dumps({"samples": [
            {"node": "mobile_snapshot", "metric": "response_decode", "duration": 180000},
        ]})
        assert client.post("/my-schedule/telemetry", data=data,
                           headers={"X-Awesome-Client": "windows"}).status_code == 422

    windows = app.state.performance.dashboard(channel="windows")
    groups = {row["metric"]: row for row in windows["groups"]}
    decode = groups["response_decode"]
    assert (decode["count"], decode["p95"], decode["p99"], decode["errors"]) == (2, 70, 70, 1)
    assert groups["update_download"]["p99"] == 180000
    assert groups["sync_outbox"]["count"] == groups["portable_open"]["count"] == 1
    web = app.state.performance.dashboard(channel="web")
    assert not {row["metric"] for row in web["groups"]} & groups.keys()
    assert node_for_path("/api/mobile/v1/session") == "mobile_session"
    assert node_for_path("/api/mobile/v1/snapshot") == "mobile_snapshot"
