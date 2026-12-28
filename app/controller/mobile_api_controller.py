"""Authenticated Android snapshot and dated tasks."""

import asyncio
import gzip
import math
import hashlib
import json
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from app.controller.schema.bagu_favorites_dto import BaguFavoritesSyncInput
from app.controller.schema.event_interpret_dto import EventInterpretRequest
from app.core.dependencies import (get_bagu_plaza_service, get_bagu_review_service,
                                   get_event_interpret_service, get_interview_experience_service,
                                   get_personal_schedule_service, get_personal_todo_service,
                                   get_personal_idea_service)
from app.core.exceptions import PersonalEventConflictWarning
from app.controller.schema.todo_sync_dto import TodoSyncInput
from app.core.exceptions import MeetingParseError
from app.model.bagu_annotation import BaguAnnotation
from app.model.bagu_card import BaguCard
from app.model.bagu_review_state import BaguReviewState
from app.model.personal_event import PersonalEventType
from app.model.personal_event import ReferenceLink
from app.service.bagu_plaza_service import BaguPlazaService
from app.service.bagu_review_service import BaguReviewService
from app.service.baidu_speech_service import SpeechRecognitionError
from app.service.calendar_change_service import CalendarChangeService
from app.core.performance import measure_phase, request_timings
from app.core.postgres_pool import release_shared_connection
from app.service.event_text_parser import EventInterpretService, LocalScheduleError
from app.service.event_text_parser.glm import EventTextParserError
from app.service.interview_experience_service import InterviewExperienceService
from app.service.mobile_workspace_service import mobile_workspace
from app.service.personal_schedule_service import PersonalScheduleService
from app.service.personal_todo_service import PersonalTodoService
from app.service.personal_idea_service import PersonalIdeaService


router = APIRouter(prefix="/api/mobile/v1", tags=["mobile"])


def _calendar_changes(request: Request) -> CalendarChangeService:
    service = request.app.state.calendar_changes
    if service is None:
        raise HTTPException(status_code=404, detail="日程变更通知未启用")
    return service


@router.get("/sync/version")
def sync_version(request: Request, service: CalendarChangeService = Depends(_calendar_changes)) -> JSONResponse:
    """Read the calendar revision used by clients when the stream is unavailable."""
    if not service.schema_ready:
        raise HTTPException(status_code=503, detail="日程变更通知服务暂不可用", headers={"Retry-After": "5"})
    return JSONResponse({"revision": str(service.version(request.state.user.id))})


@router.get("/sync/events")
async def sync_events(request: Request, service: CalendarChangeService = Depends(_calendar_changes)) -> StreamingResponse:
    """Send only the signed-in account's calendar revision, without any calendar content."""
    if not service.listening:
        raise HTTPException(status_code=503, detail="日程变更通知服务暂不可用", headers={"Retry-After": "5"})
    release_shared_connection()
    return StreamingResponse(service.events(request.state.user.id), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no"})


class NativeEventInput(BaseModel):
    """Editable event fields sent by the native schedule screen."""

    title: str = Field(min_length=1, max_length=200)
    event_type: PersonalEventType
    start_at: datetime
    end_at: datetime
    timezone: str = "Asia/Shanghai"
    position: str | None = None
    location_text: str | None = None
    note: str | None = None
    reminder_offsets_minutes: list[int] = Field(default_factory=list)
    confirm_overlap: bool = False
    raw_invitation: str | None = None
    skip_weekends: bool | None = None
    workday_only: bool = False
    all_day: bool = False
    source_idea_id: UUID | None = None
    repeat_weekdays: list[int] = Field(default_factory=list)
    location_url: str | None = None
    reference_links: list[ReferenceLink] = Field(default_factory=list, max_length=20)


class NativeInvitationInput(BaseModel):
    raw_text: str = Field(min_length=1)


class NativeCompletionInput(BaseModel):
    completed: bool = Field(strict=True)


def _event_error(error: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(error))


@router.post("/events/parse")
def parse_event(payload: NativeInvitationInput,
                schedule: PersonalScheduleService = Depends(get_personal_schedule_service)) -> dict:
    """Parse a pasted invitation for review in the native event editor."""
    try:
        event = schedule.from_invitation(payload.raw_text)
    except (MeetingParseError, ValidationError, ValueError) as error:
        raise _event_error(error) from error
    return event.model_dump(mode="json")


@router.post("/events/interpret")
async def interpret_event(payload: EventInterpretRequest, request: Request,
                          parser: EventInterpretService = Depends(get_event_interpret_service)) -> JSONResponse:
    """Turn a short instruction into a validated draft; never writes an event."""
    user = request.state.user
    limiter = request.app.state.auth_service.limiter
    if not limiter.allow(f"event-interpret:{user.id}", 30, timedelta(minutes=1)):
        raise HTTPException(429, "解析过于频繁，请稍后再试", headers={"Retry-After": "60"})
    if "workday_start" not in payload.model_fields_set:
        payload = payload.model_copy(update={"workday_start": getattr(user, "workday_start", "08:00")})
    if "workday_end" not in payload.model_fields_set:
        payload = payload.model_copy(update={"workday_end": getattr(user, "workday_end", "18:00")})
    release_shared_connection()
    try:
        result = await parser.interpret(payload, use_shared_glm=request.headers.get("X-Awesome-Parser") != "rules")
    except LocalScheduleError as error:
        return JSONResponse({"detail": str(error), "status": error.result.status,
                             "errors": [asdict(item) for item in error.result.errors],
                             "corrections": [asdict(item) for item in error.result.corrections]},
                            status_code=422, headers={"Cache-Control": "no-store"})
    except EventTextParserError as error:
        raise HTTPException(error.status_code, str(error), headers={"Cache-Control": "no-store"}) from None
    excluded = {"fallback_reason"} if result.fallback_reason is None else set()
    return JSONResponse(result.model_dump(mode="json", exclude=excluded), headers={"Cache-Control": "no-store"})


@router.post("/speech/transcribe")
async def transcribe_speech(request: Request, engine: Literal["default", "baidu"] = "default") -> JSONResponse:
    """Recognize short PCM recordings with the server policy or one bounded Baidu attempt."""
    settings = request.app.state.settings
    if settings.speech_mode == 0:
        raise HTTPException(503, "服务端已关闭语音识别，请直接输入文字。")
    limiter = request.app.state.auth_service.limiter
    if not limiter.allow(f"speech-transcribe:{request.state.user.id}", 30, timedelta(minutes=1)):
        raise HTTPException(429, "语音识别过于频繁，请稍后再试", headers={"Retry-After": "60"})
    limit = settings.baidu_asr_max_seconds * 16000 * 2
    release_shared_connection()
    content = bytearray()
    with measure_phase("speech_audio_read"):
        async for chunk in request.stream():
            if len(content) + len(chunk) > limit:
                raise HTTPException(413, "录音太长，请控制在 60 秒以内")
            content.extend(chunk)
    if not content:
        raise HTTPException(422, "没有录到声音，请重试")
    cuid = hashlib.sha256(request.state.user.id.encode("utf-8")).hexdigest()[:32]
    try:
        speech = request.app.state.speech
        if engine == "baidu":
            text = await asyncio.wait_for(speech.transcribe_baidu(bytes(content), cuid), timeout=4.0)
        else:
            text, engine = await speech.transcribe(bytes(content), cuid)
    except asyncio.TimeoutError:
        if timings := request_timings.get():
            timings.set_status("speech_cloud_total", 504)
        raise HTTPException(504, "百度语音识别超时") from None
    except SpeechRecognitionError as error:
        raise HTTPException(422, str(error)) from error
    return JSONResponse({"text": text, "engine": engine}, headers={"Cache-Control": "no-store"})


@router.post("/events", status_code=201)
def create_event(payload: NativeEventInput, request: Request, background: BackgroundTasks,
                 schedule: PersonalScheduleService = Depends(get_personal_schedule_service),
                 ideas: PersonalIdeaService = Depends(get_personal_idea_service)) -> dict:
    """Create an event with the same ownership, validation and overlap rules as Web."""
    try:
        if payload.source_idea_id:
            if ideas.get(str(payload.source_idea_id)).status != "pending":
                raise ValueError("已放弃事项不能安排")
            if payload.raw_invitation:
                raise ValueError("待安排事项请使用手动日程表单安排")
        fields = dict(title=payload.title, event_type=payload.event_type,
                      start_at=payload.start_at, end_at=payload.end_at,
                      timezone=payload.timezone, position=payload.position,
                      location_text=payload.location_text, note=payload.note,
                      reminder_offsets_minutes=payload.reminder_offsets_minutes if "reminder_offsets_minutes" in payload.model_fields_set else [0],
                      skip_weekends=payload.skip_weekends,
                      workday_only=payload.workday_only,
                      all_day=payload.all_day,
                      repeat_weekdays=payload.repeat_weekdays,
                      location_url=payload.location_url,
                      reference_links=[link.model_dump(mode="json") for link in payload.reference_links],
                      confirm_overlap=payload.confirm_overlap)
        event = (schedule.create_from_invitation(payload.raw_invitation, **fields)
                 if payload.raw_invitation else schedule.create_manual(
                     **fields, source_idea_id=str(payload.source_idea_id) if payload.source_idea_id else None))
    except LookupError as error:
        raise HTTPException(404, detail=str(error)) from error
    except PersonalEventConflictWarning as error:
        raise HTTPException(409, detail={"conflicts": error.event_titles}) from error
    except (ValueError, ValidationError, MeetingParseError) as error:
        raise _event_error(error) from error
    background.add_task(request.app.state.reference_titles.enrich_event, schedule, event)
    return event.model_dump(mode="json", exclude={"raw_invitation"})


@router.put("/events/{event_id}")
def update_event(event_id: str, payload: NativeEventInput, request: Request, background: BackgroundTasks,
                 schedule: PersonalScheduleService = Depends(get_personal_schedule_service)) -> dict:
    """Update one owned event and preserve its existing source metadata."""
    try:
        event = schedule.update_event(
            event_id, title=payload.title.strip(), type=payload.event_type,
            start_at=payload.start_at, end_at=payload.end_at,
            timezone=payload.timezone, position=payload.position,
            location_text=payload.location_text, note=payload.note,
            **{key: value for key, value in payload.model_dump(mode="python", exclude_unset=True).items()
               if key in {"skip_weekends", "workday_only", "all_day", "repeat_weekdays", "location_url", "reference_links", "reminder_offsets_minutes"}},
            confirm_overlap=payload.confirm_overlap,
        )
    except LookupError as error:
        raise HTTPException(404, detail=str(error)) from error
    except PersonalEventConflictWarning as error:
        raise HTTPException(409, detail={"conflicts": error.event_titles}) from error
    except (ValueError, ValidationError) as error:
        raise _event_error(error) from error
    background.add_task(request.app.state.reference_titles.enrich_event, schedule, event)
    return event.model_dump(mode="json", exclude={"raw_invitation"})


@router.delete("/events/{event_id}", status_code=204)
def delete_event(event_id: str,
                 schedule: PersonalScheduleService = Depends(get_personal_schedule_service)) -> None:
    """Delete one event owned by the current account."""
    if not schedule.delete_event(event_id):
        raise HTTPException(404, detail="日程不存在")


class NativeEventCompletionInput(NativeCompletionInput):
    completion_note: str | None = Field(default=None, max_length=100000)


@router.post("/events/{event_id}/completion")
def complete_event(event_id: str, payload: NativeEventCompletionInput,
                   schedule: PersonalScheduleService = Depends(get_personal_schedule_service)) -> dict:
    """Set completion for an owned event and return its updated native detail."""
    try:
        event = schedule.set_event_completed(event_id, payload.completed, payload.completion_note)
    except LookupError as error:
        raise HTTPException(404, detail="日程不存在") from error
    except ValueError as error:
        raise _event_error(error) from error
    return event.model_dump(mode="json", exclude={"raw_invitation"})


class NativeOverdueInput(BaseModel):
    action: str = Field(pattern="^(defer|cancel)$")
    end_at: datetime | None = None


@router.post("/events/{event_id}/overdue")
def resolve_overdue(event_id: str, payload: NativeOverdueInput,
                    schedule: PersonalScheduleService = Depends(get_personal_schedule_service)) -> dict:
    try:
        return schedule.resolve_overdue(event_id, payload.action, payload.end_at).model_dump(
            mode="json", exclude={"raw_invitation"})
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise _event_error(error) from error


@router.post("/events/{event_id}/close-repeat")
def close_repeat(event_id: str,
                 schedule: PersonalScheduleService = Depends(get_personal_schedule_service)) -> dict:
    try:
        return schedule.close_repeat(event_id).model_dump(mode="json", exclude={"raw_invitation"})
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


def _profile(user) -> dict:
    """Explicit allowlist; never serialize AuthUser/password_hash to clients."""
    return {"user_id": user.id, "display_name": user.display_name,
            "email": user.email, "workday_start": user.workday_start,
            "workday_end": user.workday_end}


class NativeProfileInput(BaseModel):
    display_name: str = Field(min_length=1, max_length=40)
    workday_start: str | None = None
    workday_end: str | None = None


@router.get("/profile")
def profile(request: Request, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return _profile(request.state.user)


@router.put("/profile")
def update_profile(payload: NativeProfileInput, request: Request, response: Response) -> dict:
    user = request.state.user
    try:
        updated = request.app.state.auth_service.update_preferences(
            user.id, payload.display_name,
            payload.workday_start if payload.workday_start is not None else user.workday_start,
            payload.workday_end if payload.workday_end is not None else user.workday_end)
    except ValueError as error:
        raise _event_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return _profile(updated)


def _author(owner_id: str, users: dict) -> str:
    user = users.get(owner_id)
    if user and user.display_name:
        return user.display_name
    if user and user.email:
        return f"热心用户_{user.email.split('@', 1)[0][:3]}"
    if user and user.username:
        return user.username
    if owner_id == "local":
        return "本地用户"
    return f"用户 #{owner_id.replace('-', '')[:8]}"


@router.get("/plaza")
def plaza(request: Request, response: Response, company: str = "", order: str = "newest", page: int = 1,
          title: str = "", technology: str = "", page_size: int | None = None,
          service: InterviewExperienceService = Depends(get_interview_experience_service)) -> dict:
    """Typed native equivalent of Web's HTML batches, with the same visibility rules."""
    page = max(1, page)
    limit = max(1, min(40, page_size)) if page_size is not None else 20
    rows, total = service.list_plaza(company=company.strip()[:200],
                                     title=title.strip()[:200], technology=technology.strip()[:100],
                                     order=order if order in {"newest", "oldest"} else "newest",
                                     page=page, page_size=limit, use_created_date=page_size is not None)
    users = request.app.state.auth_service.mapper.get_users(list({row["experience"].owner_id for row in rows}))
    items = []
    for row in rows:
        item = row["experience"]
        items.append({"id": item.id, "title": item.title, "company": item.company,
                      "position": item.position, "interviewed_at": item.interviewed_at,
                      "created_at": item.created_at, "technologies": item.technologies,
                      "interview_round": item.interview_round, "author": _author(item.owner_id, users),
                      "question_count": row.get("question_count", 0)})
    response.headers["Cache-Control"] = "no-store"
    return {"items": items, "total": total, "next_page": page + 1 if page * limit < total else None}


@router.get("/plaza/{experience_id}")
def plaza_detail(experience_id: str, request: Request, response: Response,
                 service: InterviewExperienceService = Depends(get_interview_experience_service)) -> dict:
    result = service.get_public_experience(experience_id)
    if result is None:
        raise HTTPException(404, "面经不存在或未公开")
    item, questions = result
    users = request.app.state.auth_service.mapper.get_users([item.owner_id])
    response.headers["Cache-Control"] = "no-store"
    return {"experience": {**item.model_dump(mode="json", exclude={"raw_text_draft"}),
                           "questions": [q.model_dump(mode="json") for q in questions]},
            "author": _author(item.owner_id, users)}


class NativeBaguAnnotationInput(BaseModel):
    """Private bookmark and note for one shared 八股 card."""

    marked: bool = Field(strict=True)
    note: str = Field(default="", max_length=2000)


class NativeBaguReviewInput(BaseModel):
    """One spaced-repetition rating for a card."""

    rating: Literal["again", "hard", "good", "easy"]


def _bagu_annotation(annotation: BaguAnnotation | None) -> dict:
    return {"marked": bool(annotation and annotation.marked),
            "note": annotation.note if annotation else "",
            "updated_at": annotation.updated_at.isoformat() if annotation else None}


def _bagu_card(card: BaguCard, annotation: BaguAnnotation | None) -> dict:
    """Explicit allowlist; evidence payloads stay out of the mobile card list."""
    return {
        "card_id": card.card_id,
        "question": card.question,
        "category": card.category,
        "domain": card.domain,
        "technology": card.technology,
        "topic": card.topic,
        "subtopic": card.subtopic,
        "difficulty": card.difficulty,
        "answer_points": [{"point_id": point.point_id, "text": point.text,
                           "required": point.required, "status": point.status}
                          for point in card.answer_points],
        "reference_answer": card.reference_answer,
        "common_mistakes": list(card.common_mistakes),
        "follow_up_topics": list(card.follow_up_topics),
        "marked": bool(annotation and annotation.marked),
        "note": annotation.note if annotation else "",
    }


def _bagu_review(state: BaguReviewState) -> dict:
    return {
        "review_count": state.review_count,
        "next_review_at": state.next_review_at.isoformat() if state.next_review_at else None,
        "interval_days": state.interval_days,
        "ease": round(state.ease, 3),
    }


@router.get("/bagu/plaza")
def bagu_plaza(response: Response, q: str = "", technology: str = "", topic: str = "",
               limit: int = 20, offset: int = 0, marked_only: bool = False,
               seed: Annotated[int | None, Query(ge=0, le=2147483647)] = None,
               include_review: bool = False, review_due: bool = False,
               service: BaguPlazaService = Depends(get_bagu_plaza_service),
               reviews: BaguReviewService = Depends(get_bagu_review_service)) -> dict:
    """List native cards with opt-in account review schedules and due filtering."""
    limit = max(1, min(50, limit))
    offset = max(0, offset)
    review_states = reviews.list_states(due_only=review_due) if include_review or review_due else None
    items, total, marked_count = service.list_cards(
        q=q.strip()[:120], technology=technology.strip()[:80], topic=topic.strip()[:80],
        marked_only=marked_only, page_size=limit, offset=offset, seed=seed,
        eligible_ids=set(review_states) if review_due and review_states is not None else None,
    )
    cards = []
    for row in items:
        card = _bagu_card(row["card"], row["annotation"])
        if review_states is not None:
            state = review_states.get(card["card_id"])
            card["review"] = _bagu_review(state) if state else None
        cards.append(card)
    response.headers["Cache-Control"] = "no-store"
    return {"schema_version": 1, "cards": cards,
            "total": total, "marked_count": marked_count, "has_more": offset + len(cards) < total}


@router.get("/bagu/plaza/{card_id}")
def bagu_card_detail(card_id: str, response: Response,
                     service: BaguPlazaService = Depends(get_bagu_plaza_service)) -> dict:
    result = service.get(card_id)
    if not result:
        raise HTTPException(404, "八股卡片不存在")
    card, annotation = result
    response.headers["Cache-Control"] = "no-store"
    return {"schema_version": 1,
            "card": {**_bagu_card(card, annotation), "annotation": _bagu_annotation(annotation)}}


@router.post("/bagu/favorites/sync")
def sync_bagu_favorites(payload: BaguFavoritesSyncInput, response: Response,
                        service: BaguPlazaService = Depends(get_bagu_plaza_service)) -> dict:
    """Set the signed-in account's bookmark states without replacing its notes."""
    response.headers["Cache-Control"] = "no-store"
    return service.sync_favorites({change.card_id: change.marked for change in payload.changes})


@router.post("/bagu/{card_id}/annotation")
def annotate_bagu_card(card_id: str, payload: NativeBaguAnnotationInput, response: Response,
                       service: BaguPlazaService = Depends(get_bagu_plaza_service)) -> dict:
    """Save the signed-in account's bookmark and note for one shared card."""
    try:
        annotation = service.annotate(card_id, marked=payload.marked, note=payload.note)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    response.headers["Cache-Control"] = "no-store"
    return {"schema_version": 1, "annotation": _bagu_annotation(annotation)}


@router.post("/bagu/{card_id}/review")
def review_bagu_card(card_id: str, payload: NativeBaguReviewInput, response: Response,
                     plaza: BaguPlazaService = Depends(get_bagu_plaza_service),
                     reviews: BaguReviewService = Depends(get_bagu_review_service)) -> dict:
    """Record one review and return the account's next Ebbinghaus schedule."""
    if not plaza.get(card_id):
        raise HTTPException(404, "八股卡片不存在")
    state = reviews.review(card_id, payload.rating)
    response.headers["Cache-Control"] = "no-store"
    return {"schema_version": 1, **_bagu_review(state)}


@router.get("/experiences")
def experiences(request: Request, response: Response, q: str = "", visibility: str = "all",
                order: str = "newest", page: int = 1,
                service: InterviewExperienceService = Depends(get_interview_experience_service)) -> dict:
    """Owner-scoped summary page for the native experience list; never returns drafts or bodies."""
    query = q.strip()[:100]
    visibility = visibility if visibility in {"all", "public", "private"} else "all"
    order = order if order in {"newest", "oldest"} else "newest"
    requested = max(1, page)
    rows, total = service.list_summaries(query=query, visibility=visibility, order=order,
                                        page=requested, page_size=20)
    page_count = max(1, math.ceil(total / 20))
    current = min(requested, page_count)
    if current != requested:
        rows, total = service.list_summaries(query=query, visibility=visibility, order=order,
                                            page=current, page_size=20)
    response.headers["Cache-Control"] = "no-store"
    return {
        "items": [{"id": row["experience"].id, "title": row["experience"].title,
                   "company": row["experience"].company, "position": row["experience"].position,
                   "interview_round": row["experience"].interview_round,
                   "is_public": row["experience"].is_public,
                   "updated_at": row["experience"].updated_at.isoformat(),
                   "question_count": row["question_count"]} for row in rows],
        "total": total, "page": current, "page_size": 20, "has_more": current < page_count,
        "page_count": page_count, "next_page": current + 1 if current < page_count else None,
    }


class NativeExperienceInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    position: str | None = Field(default=None, max_length=200)
    interview_round: str | None = Field(default=None, max_length=50)
    linked_event_id: str | None = None
    interviewed_at: datetime | None = None
    is_public: bool = False


class NativeExperienceNoteInput(BaseModel):
    draft_id: UUID
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    position: str | None = Field(default=None, max_length=200)
    note_text: str = Field(min_length=1, max_length=100000)


@router.post("/experiences/publish-note", status_code=201)
def publish_experience_note(payload: NativeExperienceNoteInput, response: Response,
                            service: InterviewExperienceService = Depends(get_interview_experience_service)) -> dict:
    try:
        item = service.publish_note(**payload.model_dump())
    except ValueError as error:
        raise _event_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return {"id": item.id}


@router.get("/experiences/{experience_id}")
def experience_detail(experience_id: str, response: Response,
                      service: InterviewExperienceService = Depends(get_interview_experience_service)) -> dict:
    item = service.get_experience(experience_id)
    if item is None:
        raise HTTPException(404, "面经不存在")
    response.headers["Cache-Control"] = "no-store"
    return {"experience": item.model_dump(mode="json"),
            "questions": [question.model_dump(mode="json") for question in service.list_questions(experience_id)]}


@router.post("/experiences", status_code=201)
@router.put("/experiences/{experience_id}")
def save_experience(payload: NativeExperienceInput, response: Response, experience_id: str | None = None,
                    service: InterviewExperienceService = Depends(get_interview_experience_service)) -> dict:
    fields = payload.model_dump()
    try:
        item = (service.update_experience(experience_id, **fields) if experience_id
                else service.create_experience(**fields))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise _event_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return {"experience": item.model_dump(mode="json")}


def _accepts_snapshot_gzip(header: str) -> bool:
    """Honor explicit gzip refusal even if the client also sends a wildcard."""
    encodings = {}
    for item in header.lower().split(","):
        coding, *parameters = item.strip().split(";")
        quality = 1.0
        for parameter in parameters:
            key, _, value = parameter.strip().partition("=")
            if key.strip() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0
        encodings[coding.strip()] = quality
    return 0 < encodings.get("gzip", encodings.get("*", 0)) <= 1


@router.get("/snapshot")
def snapshot(
    request: Request,
    schedule: PersonalScheduleService = Depends(get_personal_schedule_service),
    experiences: InterviewExperienceService = Depends(get_interview_experience_service),
    todos: PersonalTodoService = Depends(get_personal_todo_service),
    ideas: PersonalIdeaService = Depends(get_personal_idea_service),
    conditional: bool = False,
) -> Response:
    """Return an authorized offline snapshot, or validate a client's existing copy."""
    user = request.state.user
    profile = _profile(user)
    # Include session-dependent response fields, so privilege and profile edits invalidate the tag.
    variant = None
    if conditional:
        encoded = json.dumps(["workspace-v1", user.id, user.is_admin, profile], sort_keys=True).encode()
        variant = hashlib.sha256(encoded).hexdigest()
    fields, revision = mobile_workspace(
        schedule, todos, ideas, experiences, variant=variant,
        known_revision=request.headers.get("if-none-match") if conditional else None,
    )
    headers = {"Cache-Control": "no-store", "Vary": "Accept-Encoding"}
    if revision is not None:
        headers["ETag"] = revision
    if fields is None:
        return Response(status_code=304, headers=headers)
    response = JSONResponse({
        "schema_version": 1, "user_id": user.id, "is_admin": user.is_admin,
        "server_time": datetime.now(timezone.utc).isoformat(), **fields, "profile": profile,
    }, headers=headers)
    if len(response.body) < 4096 or not _accepts_snapshot_gzip(request.headers.get("accept-encoding", "")):
        return response
    body = gzip.compress(response.body, compresslevel=1, mtime=0)
    return Response(body, media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})


@router.get("/calendar")
def calendar(request: Request,
             schedule: PersonalScheduleService = Depends(get_personal_schedule_service),
             todos: PersonalTodoService = Depends(get_personal_todo_service),
             ideas: PersonalIdeaService = Depends(get_personal_idea_service)) -> JSONResponse:
    """Refresh scheduling resources without reading notes/questions or resume files."""
    fields, _ = mobile_workspace(schedule, todos, ideas)
    return JSONResponse({
        "schema_version": 1, "user_id": request.state.user.id, "is_admin": request.state.user.is_admin,
        "server_time": datetime.now(timezone.utc).isoformat(),
        **fields, "profile": _profile(request.state.user),
    }, headers={"Cache-Control": "no-store"})


@router.get("/stats/daily")
def daily_stats(response: Response,
                days: int = Query(30, ge=1, le=90),
                schedule: PersonalScheduleService = Depends(get_personal_schedule_service)) -> dict:
    """Return the signed-in account's per-day task counts for the dashboard."""
    response.headers["Cache-Control"] = "no-store"
    return schedule.daily_stats(days)


class NativeIdeaInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=20000)
    reference_links: list[ReferenceLink] = Field(default_factory=list, max_length=20)


@router.post("/ideas", status_code=201)
@router.put("/ideas/{idea_id}")
def save_idea(payload: NativeIdeaInput, idea_id: str | None = None,
              ideas: PersonalIdeaService = Depends(get_personal_idea_service)) -> dict:
    try:
        return ideas.save(**payload.model_dump(mode="json"), idea_id=idea_id).model_dump(mode="json")
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise _event_error(error) from error


@router.post("/ideas/{idea_id}/abandon")
def abandon_idea(idea_id: str, ideas: PersonalIdeaService = Depends(get_personal_idea_service)) -> dict:
    try:
        return ideas.abandon(idea_id).model_dump(mode="json")
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


class NativeTodoInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due_date: date


@router.post("/todo-sync/{operation_id}")
def sync_native_todo(operation_id: UUID, payload: TodoSyncInput, response: Response,
                     todos: PersonalTodoService = Depends(get_personal_todo_service)) -> dict:
    """Accept one encrypted Android outbox command and return the committed effect."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return todos.apply_sync(str(operation_id), payload)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except ValueError as error:
        raise _event_error(error) from error


@router.put("/todos", status_code=201)
def create_native_todo(payload: NativeTodoInput,
                       todos: PersonalTodoService = Depends(get_personal_todo_service)) -> dict:
    if not payload.title.strip():
        raise HTTPException(422, "请输入待办内容")
    return todos.create(payload.title, payload.due_date).model_dump(mode="json")


@router.post("/todos/{todo_id}/completion")
def complete_native_todo(todo_id: str, payload: NativeCompletionInput,
                         todos: PersonalTodoService = Depends(get_personal_todo_service)) -> dict:
    try:
        return todos.set_completed(todo_id, payload.completed).model_dump(mode="json")
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/session")
def session(request: Request, response: Response) -> dict:
    """Give the native client the current session's CSRF token for task writes."""
    response.headers["Cache-Control"] = "no-store"
    return {"user_id": request.state.user.id, "csrf_token": request.state.csrf_token, "is_admin": request.state.user.is_admin}


@router.post("/todos", status_code=201)
def create_todo(title: str = Form(min_length=1, max_length=200), due_date: date = Form(),
                todos: PersonalTodoService = Depends(get_personal_todo_service)) -> dict:
    if not title.strip():
        raise HTTPException(422, "请输入待办内容")
    return todos.create(title, due_date).model_dump(mode="json")


@router.post("/todos/{todo_id}/toggle")
def toggle_todo(todo_id: str, todos: PersonalTodoService = Depends(get_personal_todo_service)) -> dict:
    try:
        return todos.toggle(todo_id).model_dump(mode="json")
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.delete("/todos/{todo_id}", status_code=204)
def delete_todo(todo_id: str, todos: PersonalTodoService = Depends(get_personal_todo_service)) -> None:
    if not todos.delete(todo_id):
        raise HTTPException(404, "待办不存在")


# Inherit the authenticated mobile router dependencies for every native workspace route.
from app.controller.native_workspace_controller import router as workspace_router
router.include_router(workspace_router)
