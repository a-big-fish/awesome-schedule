"""Server-side Baidu one-sentence speech recognition proxy.

The Android client only records PCM and calls this service through the app's own
authenticated endpoint; Baidu credentials never leave the server.
"""
from __future__ import annotations

import asyncio
import base64
from time import monotonic

import httpx

from app.core.config import Settings
from app.core.performance import measure_phase


class SpeechRecognitionError(RuntimeError):
    """Safe, user-facing speech recognition failure."""


class BaiduSpeechService:
    """Token-cached Baidu ASR client with a bounded audio request."""

    def __init__(self, settings: Settings, client_factory=None) -> None:
        self.settings = settings
        self._client_factory = client_factory or (
            lambda: httpx.AsyncClient(timeout=settings.baidu_asr_timeout_seconds))
        self._token: str | None = None
        self._token_expires_at = 0.0
        self._lock = asyncio.Lock()

    async def close(self) -> None:
        # Clients are created per request; nothing is kept open.
        return None

    async def transcribe(self, pcm: bytes, cuid: str) -> str:
        if not self.settings.baidu_api_key or not self.settings.baidu_secret_key:
            raise SpeechRecognitionError("语音识别服务尚未配置，请改用键盘输入。")
        if not pcm:
            raise SpeechRecognitionError("没有录到声音，请重试。")
        max_bytes = self.settings.baidu_asr_max_seconds * 16000 * 2
        if len(pcm) > max_bytes:
            raise SpeechRecognitionError("录音太长，请控制在 60 秒以内。")
        token = await self._access_token()
        payload = {
            "format": "pcm",
            "rate": 16000,
            "channel": 1,
            "cuid": cuid[:60],
            "token": token,
            "model": self.settings.baidu_asr_model,
            "speech": base64.b64encode(pcm).decode("ascii"),
            "len": len(pcm),
        }
        try:
            with measure_phase("speech_asr"):
                async with self._client_factory() as client:
                    response = await client.post(self.settings.baidu_asr_endpoint, json=payload)
        except (httpx.HTTPError, OSError) as exc:
            raise SpeechRecognitionError("语音识别服务暂时不可用，请改用键盘。") from exc
        if response.status_code >= 500:
            raise SpeechRecognitionError("语音识别服务暂时不可用，请稍后重试。")
        try:
            data = response.json()
        except ValueError as exc:
            raise SpeechRecognitionError("语音识别返回异常，请改用键盘。") from exc
        if data.get("err_no") != 0:
            raise SpeechRecognitionError(self._error_text(data.get("err_no")))
        result = data.get("result") or []
        text = str(result[0]).strip() if result else ""
        if not text:
            raise SpeechRecognitionError("没有听清，请再说一次或改用键盘。")
        return text

    async def _access_token(self) -> str:
        if self._token and monotonic() < self._token_expires_at:
            return self._token
        async with self._lock:
            if self._token and monotonic() < self._token_expires_at:
                return self._token
            params = {
                "grant_type": "client_credentials",
                "client_id": self.settings.baidu_api_key,
                "client_secret": self.settings.baidu_secret_key,
            }
            try:
                with measure_phase("speech_token"):
                    async with self._client_factory() as client:
                        response = await client.post(self.settings.baidu_asr_token_endpoint, params=params)
                data = response.json()
                token = data.get("access_token")
                if not token:
                    raise SpeechRecognitionError("语音识别授权失败，请检查服务端配置。")
                expires = int(data.get("expires_in") or 2592000)
                self._token = str(token)
                self._token_expires_at = monotonic() + max(60, expires - 300)
                return self._token
            except SpeechRecognitionError:
                raise
            except (httpx.HTTPError, OSError, ValueError) as exc:
                raise SpeechRecognitionError("语音识别授权暂时不可用，请改用键盘。") from exc

    @staticmethod
    def _error_text(code) -> str:
        if code == 2000:
            return "没有录到有效语音，请再说一次。"
        if code in {282000, 282003, 282004, 282101, 282102, 282103, 282110, 282111}:
            return "语音格式或音频内容不符合要求，请重试。"
        if code in {282001, 282002}:
            return "语音识别服务拒绝请求，请稍后重试。"
        return "语音识别失败，请重试或改用键盘。"
