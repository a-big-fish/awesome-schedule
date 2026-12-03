"""The mobile speech proxy stays authenticated and server-keyed."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.model.auth import AuthUser
from app.service.auth_service import hash_password
from app.service.baidu_speech_service import BaiduSpeechService, SpeechRecognitionError
from app.service.sensevoice_speech_service import SenseVoiceSpeechService, SpeechRecognitionService
from app.core.config import Settings
from app.core.performance import RequestTimings, request_timings
from tests.test_public_multiuser import _login, _public_fixture


def test_speech_endpoint_proxies_pcm_and_returns_text(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="voice@example.test", password_hash=hash_password("test-pass"), email_verified=True)
    users.create_user(user)

    class FakeSpeech:
        async def transcribe(self, pcm, cuid):
            assert pcm == b"\x01\x02\x03"
            assert cuid
            return "明天下午三点面试", "sensevoice"

    app.state.speech = FakeSpeech()
    with TestClient(app, base_url="https://testserver") as client:
        assert client.post("/api/mobile/v1/speech/transcribe", content=b"\x01").status_code == 401
        csrf = _login(client, user.email, "test-pass")
        response = client.post("/api/mobile/v1/speech/transcribe", content=b"\x01\x02\x03",
                               headers={"X-CSRF-Token": csrf,
                                        "Content-Type": "application/octet-stream"})
        assert response.status_code == 200
        assert response.json() == {"text": "明天下午三点面试", "engine": "sensevoice"}
        assert client.post("/api/mobile/v1/speech/transcribe", content=b"",
                           headers={"X-CSRF-Token": csrf}).status_code == 422


def test_android_baidu_attempt_returns_before_any_server_fallback(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="android-baidu@example.test", password_hash=hash_password("test-pass"), email_verified=True)
    users.create_user(user)

    class FakeSpeech:
        failure = None

        async def transcribe_baidu(self, pcm, cuid):
            assert pcm == b"\x01\x02" and len(cuid) == 32
            if self.failure is not None:
                raise self.failure
            return "明天下午开会"

        async def transcribe(self, pcm, cuid):
            raise AssertionError("Android handles its own fallback")

    speech = app.state.speech = FakeSpeech()
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.email, "test-pass")
        url = "/api/mobile/v1/speech/transcribe?engine=baidu"
        headers = {"X-CSRF-Token": csrf, "Content-Type": "application/octet-stream"}
        assert client.post(url, content=b"\x01\x02").status_code == 403
        response = client.post(url, content=b"\x01\x02", headers=headers)
        assert response.json() == {"text": "明天下午开会", "engine": "baidu"}
        assert response.headers["cache-control"] == "no-store"
        speech.failure = SpeechRecognitionError("没有听清")
        assert client.post(url, content=b"\x01\x02", headers=headers).status_code == 422
        speech.failure = asyncio.TimeoutError()
        assert client.post(url, content=b"\x01\x02", headers=headers).status_code == 504


def test_baidu_service_caches_token_and_parses_result():
    class Response:
        def __init__(self, payload):
            self.status_code = 200
            self._payload = payload

        def json(self):
            return self._payload

    class Client:
        def __init__(self):
            self.calls = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            self.calls.append((url, kwargs))
            if "oauth" in url:
                return Response({"access_token": "token", "expires_in": 3600})
            assert kwargs["json"]["format"] == "pcm"
            assert kwargs["json"]["len"] == 6
            assert kwargs["json"]["speech"] == "AQIDBAUG"
            return Response({"err_no": 0, "result": ["明天面试"]})

    client = Client()
    service = BaiduSpeechService(Settings(_env_file=None, baidu_api_key="key",
                                          baidu_secret_key="secret"), client_factory=lambda: client)
    for expected_phases in ({"speech_token", "speech_asr"}, {"speech_asr"}):
        timings = RequestTimings()
        context = request_timings.set(timings)
        try:
            result = asyncio.run(service.transcribe(b"\x01\x02\x03\x04\x05\x06", "cuid"))
        finally:
            request_timings.reset(context)
        assert result == "明天面试"
        assert set(timings.values) == expected_phases
    assert sum("oauth" in call[0] for call in client.calls) == 1
    assert service._token == "token"


def test_baidu_service_reports_missing_configuration():
    service = BaiduSpeechService(Settings(_env_file=None))
    try:
        asyncio.run(service.transcribe(b"\x00", "cuid"))
    except SpeechRecognitionError as error:
        assert "未配置" in str(error)
    else:
        raise AssertionError("expected SpeechRecognitionError")


def test_sensevoice_service_posts_raw_pcm_to_sidecar():
    class Response:
        status_code = 200
        headers = {"Server-Timing": "sensevoice_prepare;dur=3, sensevoice_decode;dur=42, ignored;dur=8"}

        def json(self):
            return {"text": "明天下午三点面试", "engine": "sensevoice"}

    class Client:
        def __init__(self):
            self.calls = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, **kwargs):
            self.calls.append((url, kwargs))
            assert url.endswith("/transcribe")
            assert kwargs["content"] == b"\x01\x02"
            return Response()

    client = Client()
    service = SenseVoiceSpeechService(Settings(_env_file=None, sensevoice_endpoint="http://127.0.0.1:8890"),
                                      client_factory=lambda: client)
    timings = RequestTimings()
    token = request_timings.set(timings)
    try:
        assert asyncio.run(service.transcribe(b"\x01\x02", "cuid")) == "明天下午三点面试"
    finally:
        request_timings.reset(token)
    assert len(client.calls) == 1
    assert timings.values == {"speech_local_prepare": 3, "speech_local_decode": 42}


@pytest.mark.parametrize("mode,local_ok,cloud_ok,expected_status,engine,expected_calls", [
    (0, True, True, 503, None, []),
    (1, True, True, 200, "sensevoice", ["local"]),
    (1, False, True, 422, None, ["local"]),
    (2, True, True, 200, "sensevoice", ["local"]),
    (2, False, True, 200, "baidu", ["local", "cloud"]),
    (2, False, False, 422, None, ["local", "cloud"]),
])
def test_speech_modes_and_independent_attempt_metrics(
    tmp_path, mode, local_ok, cloud_ok, expected_status, engine, expected_calls,
):
    app, users, *_ = _public_fixture(tmp_path)
    settings = app.state.settings
    settings.speech_mode = mode
    settings.event_text_parser_engine = "rules"
    user = AuthUser(email="voice-mode@example.test", password_hash=hash_password("test-pass"), email_verified=True)
    users.create_user(user)
    calls = []

    class Local:
        async def transcribe(self, pcm, cuid):
            calls.append("local")
            if not local_ok:
                raise SpeechRecognitionError("本地不可用")
            return "本地结果"

    class Baidu:
        async def transcribe(self, pcm, cuid):
            calls.append("cloud")
            if not cloud_ok:
                raise SpeechRecognitionError("百度不可用")
            return "百度结果"

    app.state.speech = SpeechRecognitionService(settings, Baidu(), Local())
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.email, "test-pass")
        headers = {"X-CSRF-Token": csrf, "X-Awesome-Client": "android"}
        response = client.post("/api/mobile/v1/speech/transcribe", content=b"\x01\x02", headers=headers)
        assert response.status_code == expected_status
        if engine:
            assert response.json()["engine"] == engine
        if mode == 0:
            assert "speech_audio_read" not in response.headers["server-timing"]
            draft = client.post("/api/mobile/v1/events/interpret", json={"text": "明天下午三点面试"}, headers=headers)
            assert draft.status_code == 200

    assert calls == expected_calls
    snapshot = app.state.performance.dashboard(channel="android")
    groups = {row["metric"]: row for row in snapshot["groups"] if row["node"] == "手机语音识别"}
    assert ("speech_local_total" in groups) == ("local" in calls)
    assert ("speech_cloud_total" in groups) == ("cloud" in calls)
    assert ("speech_fallback_total" in groups) == ("cloud" in calls)
    if "local" in calls:
        assert groups["speech_local_total"]["errors"] == int(not local_ok)
    if "cloud" in calls:
        assert groups["speech_cloud_total"]["errors"] == int(not cloud_ok)
        assert groups["speech_fallback_total"]["errors"] == int(not cloud_ok)


def test_speech_mode_reads_a_numeric_dotenv_value(tmp_path):
    env = tmp_path / ".env"
    env.write_text("SPEECH_MODE=0\n", encoding="utf-8")
    assert Settings(_env_file=env).speech_mode == 0
