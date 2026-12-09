"""HTTP/SSE integration test for the mock-interview branch."""

import json
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller import personal_resume_assistant_controller as controller
from app.core.dependencies import (
    get_ai_interview_provider,
    get_interview_experience_service, get_mock_interview_service,
    get_personal_resume_state_service,
    get_resume_parser_service,
)
from app.controller.personal_resume_assistant_controller import (
    get_custom_resume_provider, get_resume_model_store, get_resume_review_store,
)
from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.mapper.memory_interview_session_mapper import MemoryInterviewSessionMapper
from app.service.ai_providers.static import StaticAIInterviewProvider
from app.service.mock_interview_service import MockInterviewService
from app.service.resume_assistant_service import ResumeContext


def _sse_events(text: str) -> list[dict]:
    events = []
    for frame in text.split("\n\n"):
        if frame.startswith("data: "):
            events.append(json.loads(frame[6:]))
    return events


def test_http_mock_interview_start_answer_review(monkeypatch):
    monkeypatch.setattr(
        ResumeContext, "read",
        classmethod(lambda cls, parser, resume: ResumeContext(1, {1: "项目：订单系统\n负责支付模块"})),
    )

    class State:
        owner_id = "local"

        def current(self):
            return {"id": "resume-1", "version": "v1"}

    class Parser:
        def get_resume(self, resume_id):
            return SimpleNamespace(id=resume_id, owner_id="local", candidate_name="",
                                   pdf_path="x.pdf")

    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper())
    app = FastAPI()
    app.state.settings = SimpleNamespace(app_mode="local")
    app.include_router(controller.router)
    app.dependency_overrides[get_mock_interview_service] = lambda: service
    app.dependency_overrides[get_personal_resume_state_service] = lambda: State()
    app.dependency_overrides[get_resume_parser_service] = lambda: Parser()
    app.dependency_overrides[get_interview_experience_service] = lambda: SimpleNamespace()
    app.dependency_overrides[get_ai_interview_provider] = lambda: StaticAIInterviewProvider()
    app.dependency_overrides[get_custom_resume_provider] = lambda: StaticAIInterviewProvider()
    app.dependency_overrides[get_resume_model_store] = lambda: SimpleNamespace()
    app.dependency_overrides[get_resume_review_store] = lambda: SimpleNamespace()

    client = TestClient(app)
    start = client.post("/resume/assistant", json={
        "version": "v1", "action": "start", "mode": "mock_interview",
        "mock_config": {"company": "字节跳动", "role": "Java 后端",
                        "question_budget": 4, "knowledge_ratio": 0.3,
                        "max_followups": 1, "max_clarifications": 1},
    })
    assert start.status_code == 200
    events = _sse_events(start.text)
    assert next(item for item in events if item["type"] == "sources")["sources"]["profile_status"] == "not_found"
    question = next(item for item in events if item["type"] == "question")
    session_id = question["session_id"]
    assert question["question"]
    assert "reference_answer" not in start.text

    restored = client.get(f"/resume/assistant/mock/{session_id}")
    assert restored.status_code == 200
    assert restored.json()["question"]["question"] == question["question"]
    assert restored.json()["turns"] == []
    assert restored.headers["Cache-Control"] == "no-store"

    # A saved mock session has its own resume context and may outlive the active PDF.
    monkeypatch.setattr(State, "current", lambda self: None)
    answer = client.post("/resume/assistant", json={
        "version": "", "action": "answer", "mode": "mock_interview",
        "session_id": session_id, "request_id": "req-http-1",
        "answer": "我负责支付模块，QPS 从 800 提升到 2400",
    })
    assert answer.status_code == 200
    assert '"type": "question"' in answer.text
    assert "reference_answer" not in answer.text

    duplicate = client.post("/resume/assistant", json={
        "version": "v1", "action": "answer", "mode": "mock_interview",
        "session_id": session_id, "request_id": "req-http-1",
        "answer": "重复请求",
    })
    assert duplicate.status_code == 200
    assert duplicate.text == answer.text

    review = client.post("/resume/assistant", json={
        "action": "review", "mode": "mock_interview",
        "session_id": session_id,
    })
    assert review.status_code == 200
    report_event = next(item for item in _sse_events(review.text) if item["type"] == "report")
    assert report_event["report"]["actual_question_count"] >= 1
    assert "reference_answer" not in review.text
    assert "answer_points" not in review.text

    finished = client.get(f"/resume/assistant/mock/{session_id}").json()
    assert finished["question"] is None
    assert finished["unanswered_question"]["turn_id"] == 2
    assert finished["unanswered_question"]["question"] == next(
        event["question"] for event in _sse_events(answer.text) if event["type"] == "question")
    assert finished["turns"] == [{
        "turn_id": 1, "question": question["question"], "category": question["category"],
        "answer": "我负责支付模块，QPS 从 800 提升到 2400", "source": question["source"],
    }]

    history = client.get("/resume/assistant/mock/sessions")
    assert history.status_code == 200
    sessions = history.json()["sessions"]
    assert any(item["session_id"] == session_id for item in sessions)
    assert all("reference_answer" not in item for item in sessions)
    assert all(item["company"] == "字节跳动" for item in sessions)


def test_history_does_not_expose_other_owners_or_unrecorded_legacy_sources():
    from app.model.interview_engine import InterviewContext, InterviewSession

    mapper = MemoryInterviewSessionMapper()
    mapper.create(InterviewSession(
        session_id="old-session", owner_id="owner-1", phase="FINISHED",
        context=InterviewContext(profile_version="v-old", profile_topics=[]),
    ))
    service = MockInterviewService(mapper, MemoryBaguCardMapper())
    app = FastAPI()
    app.state.settings = SimpleNamespace(app_mode="public_personal")
    app.dependency_overrides[get_mock_interview_service] = lambda: service

    @app.middleware("http")
    async def synthetic_session(request, call_next):
        request.state.user = SimpleNamespace(id=request.headers["X-Synthetic-Owner"])
        return await call_next(request)

    app.include_router(controller.router)
    client = TestClient(app)
    other_headers = {"X-Synthetic-Owner": "owner-2"}
    owner_headers = {"X-Synthetic-Owner": "owner-1"}
    assert client.get("/resume/assistant/mock/old-session", headers=other_headers).status_code == 404
    assert client.get("/resume/assistant/mock/sessions", headers=other_headers).json() == {"sessions": []}

    data = client.get("/resume/assistant/mock/old-session", headers=owner_headers).json()
    assert data["sources"]["profile_status"] == "unknown"
    assert data["sources"]["experience_status"] == "unknown"
    assert data["unanswered_question"] is None
    assert data["turns"] == []
