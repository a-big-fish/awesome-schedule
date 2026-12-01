"""Server-side local SenseVoice ASR sidecar client and engine selection."""
from __future__ import annotations

import httpx

from app.core.config import Settings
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
        if response.status_code == 413:
            raise SpeechRecognitionError("录音太长，请控制在 60 秒以内。")
        if response.status_code == 422:
            raise SpeechRecognitionError("没有听清，请再说一次或改用键盘。")
        if response.status_code != 200:
            raise SpeechRecognitionError("本地语音识别失败，请改用键盘。")
        try:
            text = str(response.json().get("text", "")).strip()
        except ValueError as exc:
            raise SpeechRecognitionError("本地语音识别返回异常，请改用键盘。") from exc
        if not text:
            raise SpeechRecognitionError("没有听清，请再说一次或改用键盘。")
        return text


class SpeechRecognitionService:
    """Select SenseVoice first, with Baidu as the fallback when auto is configured."""

    def __init__(self, settings: Settings, baidu: BaiduSpeechService,
                 sensevoice: SenseVoiceSpeechService) -> None:
        self.settings = settings
        self.baidu = baidu
        self.sensevoice = sensevoice

    async def transcribe(self, pcm: bytes, cuid: str) -> tuple[str, str]:
        engine = self.settings.speech_engine
        if engine == "sensevoice":
            return await self.sensevoice.transcribe(pcm, cuid), "sensevoice"
        if engine == "baidu":
            return await self.baidu.transcribe(pcm, cuid), "baidu"
        try:
            return await self.sensevoice.transcribe(pcm, cuid), "sensevoice"
        except SpeechRecognitionError as local_error:
            try:
                return await self.baidu.transcribe(pcm, cuid), "baidu"
            except SpeechRecognitionError:
                raise local_error
