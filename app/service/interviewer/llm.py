"""AI provider helpers for C2; reuses the existing provider boundary."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import AsyncIterator

from app.model.ai_interview import AIInterviewMessage, AIModelConfig
from app.service.ai_providers.base import AIInterviewProvider
from app.service.review.orchestrator import parse_json


class LLMUnavailable(RuntimeError):
    """Raised when the optional LLM helper cannot produce a usable result."""


async def _collect(stream: AsyncIterator[str]) -> str:
    chunks: list[str] = []
    async for chunk in stream:
        chunks.append(chunk)
    return "".join(chunks)


def _stream_kwargs(provider: AIInterviewProvider, request_id: str | None,
                   model_id: str | None) -> dict:
    try:
        parameters = inspect.signature(provider.stream).parameters
    except (TypeError, ValueError):
        return {}
    kwargs: dict = {}
    if "request_id" in parameters:
        kwargs["request_id"] = request_id
    if "model_id" in parameters:
        kwargs["model_id"] = model_id
    return kwargs


async def collect_text(provider: AIInterviewProvider,
                       messages: list[AIInterviewMessage],
                       model_config: AIModelConfig | None = None, *,
                       request_id: str | None = None,
                       model_id: str | None = None,
                       timeout: float = 15.0) -> str:
    """Collect one provider stream with a hard timeout; no retry loop."""
    kwargs = _stream_kwargs(provider, request_id, model_id)
    try:
        stream = provider.stream(messages, model_config, **kwargs)
        return await asyncio.wait_for(_collect(stream), timeout=timeout)
    except asyncio.TimeoutError as exc:
        raise LLMUnavailable("模型校验超时") from exc
    except Exception as exc:  # provider details must not leak into the interview
        raise LLMUnavailable("模型校验不可用") from exc


async def collect_json(provider: AIInterviewProvider,
                       messages: list[AIInterviewMessage],
                       model_config: AIModelConfig | None = None, *,
                       request_id: str | None = None,
                       model_id: str | None = None,
                       timeout: float = 15.0) -> dict:
    text = await collect_text(provider, messages, model_config, request_id=request_id,
                              model_id=model_id, timeout=timeout)
    try:
        return parse_json(text)
    except (ValueError, TypeError) as exc:
        raise LLMUnavailable("模型没有返回可解析的 JSON") from exc
