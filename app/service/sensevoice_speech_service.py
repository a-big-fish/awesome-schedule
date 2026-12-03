"""Server-side local SenseVoice ASR sidecar client and engine selection."""
from __future__ import annotations

from time import perf_counter

import httpx

from app.core.config import Settings
from app.core.performance import request_timings
from app.service.baidu_speech_service import BaiduSpeechService, SpeechRecognitionError


class SenseVoiceSpeechService:
    """Talk to the Node sidecar that owns sherpa-onnx-node + SenseVoice int8."""

    def __init__(self, settings: Settings, client_factory=None) -> None:
        self.settings = settings
        self._client_factory = client_factory or (
            lambda: httpx.AsyncClient(timeout=settings.sensevoice_timeout_seconds))

    async def close(self) -> None:
        return None

    async def transcribe(self, pcm: bytes, cuid: str) -> str:
        if not pcm:
            raise SpeechRecognitionError("没有录到声音，请重试。")
        max_bytes = self.settings.baidu_asr_max_seconds * 16000 * 2
        if len(pcm) > max_bytes:
            raise SpeechRecognitionError("录音太长，请控制在 60 秒以内。")
        try:
            async with self._client_factory() as client:
                response = await client.post(
                    self.settings.sensevoice_endpoint.rstrip("/") + "/transcribe",
                    content=pcm, headers={"Content-Type": "application/octet-stream"})
        except (httpx.HTTPError, OSError) as exc:
            raise SpeechRecognitionError("本地语音识别暂不可用，请改用键盘。") from exc
        self._record_sidecar_timings(response)
        if response.status_code == 413:
            raise SpeechRecognitionError("录音太长，请控制在 60 秒以内。")
        if response.status_code == 422:
            raise SpeechRecognitionError("没有听清，请再说一次或改用键盘。")
        if response.status_code != 200:
            raise SpeechRecognitionError("本地语音识别失败，请改用键盘。")
        try:
            payload = response.json()
        except ValueError as exc:
            raise SpeechRecognitionError("本地语音识别返回异常，请改用键盘。") from exc
        text = payload.get("text") if isinstance(payload, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise SpeechRecognitionError("没有听清，请再说一次或改用键盘。")
        return text.strip()

    @staticmethod
    def _record_sidecar_timings(response: httpx.Response) -> None:
        timings = request_timings.get()
        if timings is None:
            return
        metrics = {"sensevoice_prepare": "speech_local_prepare", "sensevoice_decode": "speech_local_decode"}
        for entry in response.headers.get("Server-Timing", "").split(","):
            name, _, value = entry.strip().partition(";dur=")
            if name not in metrics:
                continue
            try:
                duration = float(value)
            except ValueError:
                continue
            if 0 <= duration <= 120_000:
                timings.add(metrics[name], duration, status=response.status_code)


class SpeechRecognitionService:
    """Dispatch to local ASR, with an opt-in Baidu fallback."""

    def __init__(self, settings: Settings, baidu: BaiduSpeechService,
                 sensevoice: SenseVoiceSpeechService) -> None:
        self.settings = settings
        self.baidu = baidu
        self.sensevoice = sensevoice

    async def transcribe_baidu(self, pcm: bytes, cuid: str) -> str:
        return await self._attempt(self.baidu, "speech_cloud_total", pcm, cuid)

    async def transcribe(self, pcm: bytes, cuid: str) -> tuple[str, str]:
        mode = self.settings.speech_mode
        if mode == 0:
            raise SpeechRecognitionError("服务端已关闭语音识别，请直接输入文字。")
        started = perf_counter()
        try:
            return await self._attempt(self.sensevoice, "speech_local_total", pcm, cuid), "sensevoice"
        except SpeechRecognitionError as local_error:
            if mode == 1:
                raise
            try:
                return await self.transcribe_baidu(pcm, cuid), "baidu"
            except SpeechRecognitionError:
                raise local_error from None
            finally:
                if timings := request_timings.get():
                    timings.add("speech_fallback_total", (perf_counter() - started) * 1000)

    @staticmethod
    async def _attempt(engine: BaiduSpeechService | SenseVoiceSpeechService,
                       metric: str, pcm: bytes, cuid: str) -> str:
        started = perf_counter()
        status = 500
        try:
            text = await engine.transcribe(pcm, cuid)
            status = 200
            return text
        except SpeechRecognitionError:
            status = 422
            raise
        finally:
            if timings := request_timings.get():
                timings.add(metric, (perf_counter() - started) * 1000, status=status)
