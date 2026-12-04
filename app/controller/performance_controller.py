"""Authenticated, best-effort ingestion; reading stays in the admin controller."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import ValidationError

from app.controller.schema.performance_dto import PerformanceBatch
from app.core.performance import NATIVE_ONLY_NODES, WINDOWS_CLIENT_METRICS, channel_for_request

router = APIRouter(prefix="/my-schedule/telemetry", tags=["performance"])


@router.post("", status_code=204)
async def collect(request: Request):
    service = request.app.state.performance
    if not service.enabled:
        return Response(status_code=204)
    if not request.app.state.auth_service.limiter.allow(
        f"performance:{request.state.user.id}", 30, timedelta(minutes=1)
    ):
        raise HTTPException(status_code=429, detail="上报过于频繁", headers={"Retry-After": "60"})
    form = await request.form()
    payload = str(form.get("payload", ""))
    if len(payload.encode("utf-8")) > 12000:
        raise HTTPException(status_code=413, detail="性能批次过大")
    try:
        batch = PerformanceBatch.model_validate_json(payload)
    except ValidationError as exc:
        # Validation details may echo client input. Return only a fixed message.
        raise HTTPException(status_code=422, detail="性能样本格式无效") from exc
    channel = channel_for_request(request)
    for sample in batch.samples:
        if channel != "windows" and (sample.metric in WINDOWS_CLIENT_METRICS or sample.node in NATIVE_ONLY_NODES):
            continue
        if sample.correction_mask is not None and channel != "android":
            continue
        value = sample.duration if sample.correction_mask is None else sample.correction_mask
        service.record(sample.node, "browser", sample.metric, value, sample.status, channel=channel,
                       trace_id=sample.trace_id if channel in {"android", "windows"} else None)
    return Response(status_code=204)
