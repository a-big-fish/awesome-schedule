"""Two-round review execution: one model call, then deterministic validation."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from time import perf_counter

from starlette.concurrency import run_in_threadpool

from app.core.exceptions import AIInterviewError
from app.model.ai_interview import AIInterviewMessage, AIModelConfig
from app.model.review_report import ReviewReport
from app.service.ai_providers.base import AIInterviewProvider
from app.service.resume_assistant_service import ResumeContext
from app.service.review.validator import validate_report

logger = logging.getLogger(__name__)
DEFAULT_TIMEOUT_SECONDS = 120.0


def event(kind: str, **payload) -> str:
    return f"data: {json.dumps({'type': kind, **payload}, ensure_ascii=False)}\n\n"


def parse_json(text: str) -> dict:
    body = (text or "").strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[-1].rsplit("```", 1)[0]
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型没有返回 JSON")
    data = json.loads(body[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("模型返回的不是 JSON 对象")
    return data


async def _collect(stream) -> str:
    chunks: list[str] = []
    async for chunk in stream:
        chunks.append(chunk)
    return "".join(chunks)


async def stream_review(*, provider: AIInterviewProvider, config: AIModelConfig | None,
                        messages: list[AIInterviewMessage], context: ResumeContext,
                        request_id: str | None, model_id: str | None,
                        save: Callable[..., dict] | None = None,
                        sources: dict | None = None,
                        timeout: float = DEFAULT_TIMEOUT_SECONDS) -> AsyncIterator[str]:
    """Yield SSE frames: stage → report → saved → done (or error)."""
    started = perf_counter()
    yield event("stage", phase="assembling")
    yield event("stage", phase="reviewing")
    try:
        text = await asyncio.wait_for(
            _collect(provider.stream(messages, config, request_id=request_id, model_id=model_id)),
            timeout=timeout,
        )
        yield event("stage", phase="refining")
        report: ReviewReport = validate_report(parse_json(text), context)
    except asyncio.TimeoutError:
        yield event("error", message="审阅超时，请缩小范围后重试。")
        return
    except (AIInterviewError, ValueError) as exc:
        yield event("error", message=str(exc) or "模型返回格式不完整，请重试。")
        return
    except Exception:  # noqa: BLE001 - never leak provider details to the page
        logger.warning("Resume review failed request_id=%s", request_id, exc_info=True)
        yield event("error", message="审阅中断，请稍后重试。")
        return

    payload = report.model_dump()
    yield event("report", report=payload)
    if sources is not None:
        yield event("sources", **sources)
    if save is not None:
        try:
            stored = await run_in_threadpool(save, report=payload)
            yield event("saved", review_id=stored.get("review_id", ""))
        except Exception:  # noqa: BLE001 - history is optional
            logger.warning("Resume review persistence failed request_id=%s", request_id, exc_info=True)
    logger.info("Resume review done request_id=%s model_id=%s suggestions=%s total_ms=%s",
                request_id, model_id, len(report.suggestions), round((perf_counter() - started) * 1000))
    yield event("done")
