"""The mobile speech proxy stays authenticated and server-keyed."""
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
    import asyncio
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
    import asyncio
    try:
        asyncio.run(service.transcribe(b"\x00", "cuid"))
    except SpeechRecognitionError as error:
        assert "未配置" in str(error)
    else:
        raise AssertionError("expected SpeechRecognitionError")


def test_sensevoice_service_posts_raw_pcm_to_sidecar():
    class Response:
        status_code = 200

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
    import asyncio
    assert asyncio.run(service.transcribe(b"\x01\x02", "cuid")) == "明天下午三点面试"
    assert len(client.calls) == 1


def test_speech_router_prefers_local_and_falls_back():
    class Local:
        async def transcribe(self, pcm, cuid):
            return "本地结果"

    class LocalDown:
        async def transcribe(self, pcm, cuid):
            raise SpeechRecognitionError("本地不可用")

    class Baidu:
        async def transcribe(self, pcm, cuid):
            return "百度结果"

    import asyncio
    auto = SpeechRecognitionService(Settings(_env_file=None, speech_engine="auto"), Baidu(), Local())
    assert asyncio.run(auto.transcribe(b"\x00", "cuid")) == ("本地结果", "sensevoice")
    fallback = SpeechRecognitionService(Settings(_env_file=None, speech_engine="auto"), Baidu(), LocalDown())
    assert asyncio.run(fallback.transcribe(b"\x00", "cuid")) == ("百度结果", "baidu")
    baidu_only = SpeechRecognitionService(Settings(_env_file=None, speech_engine="baidu"), Baidu(), LocalDown())
    assert asyncio.run(baidu_only.transcribe(b"\x00", "cuid")) == ("百度结果", "baidu")
