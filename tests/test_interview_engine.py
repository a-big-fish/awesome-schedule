"""Mock interview planner, policy and session engine tests (task C1)."""

import asyncio

import pytest

from app.mapper.memory_interview_session_mapper import MemoryInterviewSessionMapper
from app.model.interview_engine import (
    AnswerAnalysis,
    InterviewBudget,
    InterviewDecision,
    InterviewSetup,
    ProfileTopic,
    QuestionDraft,
)
from app.service.interview_engine import (
    HeuristicAnswerAnalyzer,
    InterviewContextBuilder,
    InterviewEngine,
    InterviewPlanner,
    InterviewPolicyEngine,
    SessionConflict,
)


def setup(**overrides):
    values = dict(company="字节跳动", role="Java 后端", round="一面",
                  question_budget=20, knowledge_ratio=0.3)
    values.update(overrides)
    return InterviewSetup(**values)


class FakeAnalyzer:
    def __init__(self, completeness=0.4, relevance=0.6, followups=None, verdict="unverifiable"):
        self.completeness = completeness
        self.relevance = relevance
        self.followups = followups or []
        self.verdict = verdict
        self.calls = 0

    async def analyze(self, session, question, answer):
        self.calls += 1
        return AnswerAnalysis(
            turn_id=session.current_turn + 1, response_relevance=self.relevance,
            completeness=self.completeness, follow_up_opportunities=self.followups,
            technical_verdict=self.verdict,
        )


class FakeInterviewer:
    def __init__(self):
        self.calls = 0

    async def ask(self, session, decision):
        self.calls += 1
        return QuestionDraft(
            question_text=f"{decision.action}:{decision.target_topic}:{self.calls}",
            category=decision.category, assessment_intent=decision.assessment_intent,
            target_topic=decision.target_topic, target_depth=decision.target_depth,
            evidence_refs=decision.source_refs, source_type="template",
        )


def context():
    return InterviewContextBuilder().build(
        setup(), resume_pages={1: "项目：订单系统重构\n负责支付模块\n项目：IM 系统"},
        profile_topics=[ProfileTopic(technology="mysql", topic="index", technical_depth=3,
                                     confidence=0.8, source_count=4, followup_preference=0.8)],
    )


def test_planner_enforces_default_3_7_and_company_depth_budget():
    agenda = InterviewPlanner().plan(setup(), context())
    assert agenda.total_main_questions == 20
    assert agenda.knowledge_target == 6 and agenda.project_target == 14
    assert sum(item.category == "fundamentals" for item in agenda.items) == 6
    assert sum(item.category == "project" for item in agenda.items) == 14
    assert agenda.max_followups == 3  # profile preference raises within hard cap
    assert agenda.max_turns > agenda.total_main_questions


def test_context_builder_falls_back_without_company_profile():
    built = InterviewContextBuilder().build(setup(), resume_pages={1: "项目：订单系统"})
    assert built.projects and built.projects[0].name
    assert built.profile_topics and built.profile_confidence == 0


def test_policy_clarifies_then_limits_clarification():
    engine = InterviewPolicyEngine()
    from app.model.interview_engine import InterviewBudget, InterviewSession
    session = InterviewSession(
        session_id="s", owner_id="o", phase="INTERVIEWING",
        agenda=InterviewPlanner().plan(setup(), context()),
        budget=InterviewBudget(total_main=20, knowledge_target=6, project_target=14),
    )
    analysis = AnswerAnalysis(turn_id=1, response_relevance=0.2, completeness=0.2,
                              suggested_action="CLARIFY")
    assert engine.decide(session, analysis).action == "CLARIFY"
    session.clarification_count = session.agenda.max_clarifications
    decision = engine.decide(session, analysis)
    assert decision.action != "CLARIFY"


def test_policy_ends_when_hard_budget_is_exhausted():
    from app.model.interview_engine import InterviewSession
    session = InterviewSession(
        session_id="s", owner_id="o", phase="INTERVIEWING",
        agenda=InterviewPlanner().plan(setup(), context()),
        budget=InterviewBudget(total_main=20, knowledge_target=6, project_target=14,
                               main_asked=20, knowledge_asked=6, project_asked=14, turn_count=20),
    )
    decision = InterviewPolicyEngine().decide(session, AnswerAnalysis(turn_id=21))
    assert decision.action == "END_INTERVIEW"


def test_policy_gives_one_hint_for_partial_answer():
    from app.model.interview_engine import InterviewSession
    session = InterviewSession(
        session_id="s", owner_id="o", phase="INTERVIEWING",
        agenda=InterviewPlanner().plan(setup(), context()),
        budget=InterviewBudget(total_main=20, knowledge_target=6, project_target=14),
        current_decision=InterviewDecision(action="ASK_NEW", category="fundamentals",
                                           target_topic="索引", target_depth=2),
    )
    decision = InterviewPolicyEngine().decide(
        session, AnswerAnalysis(turn_id=1, technical_verdict="partial", completeness=0.9))
    assert decision.action == "GIVE_HINT"
    session.budget.hint_count = 1
    assert InterviewPolicyEngine().decide(
        session, AnswerAnalysis(turn_id=2, technical_verdict="partial", completeness=0.9)).action != "GIVE_HINT"


def test_engine_start_and_answer_with_mock_models():
    engine = InterviewEngine(MemoryInterviewSessionMapper(), analyzer=FakeAnalyzer(),
                             interviewer=FakeInterviewer())
    session = asyncio.run(engine.start("owner", setup(), context()))
    assert session.phase == "INTERVIEWING"
    assert session.budget.main_asked == 1
    assert session.current_question is not None
    turn = asyncio.run(engine.answer("owner", session.session_id, "我负责支付模块，QPS 提升 30%",
                                     request_id="req-1"))
    assert turn.current_turn == 1
    assert turn.budget.turn_count == 1
    assert turn.turn_records[0].answer_analysis.completeness == 0.4
    assert turn.phase in {"INTERVIEWING", "FINISHED"}


def test_duplicate_answer_request_is_idempotent_and_owner_isolated():
    engine = InterviewEngine(MemoryInterviewSessionMapper(), analyzer=FakeAnalyzer(),
                             interviewer=FakeInterviewer())
    session = asyncio.run(engine.start("owner", setup(), context()))
    first = asyncio.run(engine.answer("owner", session.session_id, "回答一", request_id="same"))
    second = asyncio.run(engine.answer("owner", session.session_id, "覆盖", request_id="same"))
    assert second.current_turn == first.current_turn
    assert second.turn_records[0].candidate_answer == "回答一"
    assert engine.get("other-owner", session.session_id) is None
    with pytest.raises(LookupError):
        asyncio.run(engine.answer("other-owner", session.session_id, "x", request_id="x"))


def test_finished_session_rejects_answers():
    engine = InterviewEngine(MemoryInterviewSessionMapper(), analyzer=FakeAnalyzer(),
                             interviewer=FakeInterviewer())
    session = asyncio.run(engine.start("owner", setup(), context()))
    asyncio.run(engine.finish("owner", session.session_id))
    with pytest.raises(ValueError):
        asyncio.run(engine.answer("owner", session.session_id, "answer", request_id="late"))


def test_heuristic_analyzer_never_claims_technical_verdict():
    session = asyncio.run(InterviewEngine(MemoryInterviewSessionMapper(),
                                          interviewer=FakeInterviewer()).start(
        "owner", setup(), context()))
    analysis = asyncio.run(HeuristicAnswerAnalyzer().analyze(
        session, session.current_question, "我负责订单系统，QPS 从 800 提升到 2400"))
    assert analysis.technical_verdict == "unverifiable"
    assert analysis.candidate_claims


def test_complete_mock_interview_terminates_with_budget_and_record():
    engine = InterviewEngine(MemoryInterviewSessionMapper(),
                             analyzer=FakeAnalyzer(completeness=0.9),
                             interviewer=FakeInterviewer())
    session = asyncio.run(engine.start("owner", setup(question_budget=4, max_followups=0,
                                                      max_clarifications=0), context()))
    for index in range(8):
        session = asyncio.run(engine.answer("owner", session.session_id, f"answer-{index}",
                                            request_id=f"r-{index}"))
        if session.phase == "FINISHED":
            break
    assert session.phase == "FINISHED"
    assert session.budget.main_asked <= 4
    assert len(session.turn_records) == 4
    assert session.turn_records[-1].interview_decision.action == "END_INTERVIEW"


def check_session_isolation(store):
    from uuid import uuid4
    from app.model.interview_engine import InterviewSession

    owner = str(uuid4())
    session = store.create(InterviewSession(session_id=str(uuid4()), owner_id=owner))
    session.assessed_topics.append("unsaved")
    draft = store.get(session.session_id, owner)
    assert draft.assessed_topics == []
    draft.assessed_topics.append("saved")
    stale = store.get(session.session_id, owner)
    assert stale.assessed_topics == []
    assert store.save(draft, expected_version=1)
    draft.assessed_topics.clear()
    store.list_for_owner(owner)[0].assessed_topics.clear()
    assert not store.save(stale, expected_version=1)
    assert store.get(session.session_id, owner).assessed_topics == ["saved"]


def test_memory_session_isolation():
    check_session_isolation(MemoryInterviewSessionMapper())


def test_postgres_session_isolation(postgres_settings):
    from app.mapper.postgres_interview_session_mapper import PostgresInterviewSessionMapper

    check_session_isolation(PostgresInterviewSessionMapper(postgres_settings))


def test_session_store_rejects_stale_version():
    store = MemoryInterviewSessionMapper()
    engine = InterviewEngine(store, analyzer=FakeAnalyzer(), interviewer=FakeInterviewer())
    session = asyncio.run(engine.start("owner", setup(), context()))
    expected = session.version
    assert store.save(session, expected_version=expected) is True
    assert store.save(session, expected_version=expected) is False


def test_postgres_session_mapper_is_read_only(postgres_settings):
    from app.mapper.postgres_interview_session_mapper import PostgresInterviewSessionMapper

    mapper = PostgresInterviewSessionMapper(postgres_settings)
    assert mapper.get("does-not-exist", "owner") is None


def test_provider_analyzer_parses_json_and_forces_unverifiable():
    from app.model.ai_interview import AIInterviewMessage
    from app.service.interview_engine_provider import ProviderAnswerAnalyzer

    class FakeProvider:
        async def stream(self, messages: list[AIInterviewMessage], model_config=None):
            yield '{"turn_id": 1, "response_relevance": 0.8, "completeness": 0.7, '
            yield '"candidate_claims": [{"claim_id":"c1","text":"QPS 2400","quote":"QPS 从 800 提升到 2400",'
            yield '"source_turn_id":1,"message_id":"m1"}], "technical_verdict":"correct"}'

    engine = InterviewEngine(MemoryInterviewSessionMapper(), interviewer=FakeInterviewer(),
                             analyzer=ProviderAnswerAnalyzer(FakeProvider()))
    session = asyncio.run(engine.start("owner", setup(), context()))
    analysis = asyncio.run(engine.analyzer.analyze(session, session.current_question, "QPS 从 800 提升到 2400"))
    assert analysis.completeness == 0.7
    assert analysis.technical_verdict == "unverifiable"
    assert analysis.candidate_claims[0].quote == "QPS 从 800 提升到 2400"


def test_provider_interviewer_prompt_uses_last_answer_specifics():
    from app.model.interview_engine import (
        AnswerAnalysis, CandidateClaim, InterviewDecision, InterviewSession,
        InterviewSetup, QuestionDraft, TurnRecord,
    )
    from app.service.interview_engine_provider import ProviderInterviewer

    class CaptureProvider:
        name = "fake"

        def __init__(self):
            self.messages = None

        async def stream(self, messages, model_config=None):
            self.messages = messages
            yield "你提到 QPS 从 800 提升到 2400，这个数字的测量口径是什么？"

    question = QuestionDraft(question_text="你在订单系统中做了什么？", category="project",
                             assessment_intent="project_authenticity", target_topic="订单系统")
    decision = InterviewDecision(action="PROBE", category="project", target_topic="订单系统",
                                 target_depth=3, assessment_intent="result_validation")
    analysis = AnswerAnalysis(
        turn_id=1, completeness=0.5,
        candidate_claims=[CandidateClaim(claim_id="c1", text="QPS 提升",
                                         quote="QPS 从 800 提升到 2400", source_turn_id=1)],
        missing_points=["测量口径"],
        follow_up_opportunities=["追问 QPS 的测量口径和压测方法"],
    )
    session = InterviewSession(
        session_id="s", owner_id="o", phase="INTERVIEWING",
        setup=InterviewSetup(company="字节跳动", role="Java 后端"),
        turn_records=[TurnRecord(turn_id=1, question=question,
                                 candidate_answer="我负责订单系统，QPS 从 800 提升到 2400",
                                 answer_analysis=analysis, interview_decision=decision)],
    )
    provider = CaptureProvider()
    draft = asyncio.run(ProviderInterviewer(provider).ask(session, decision))
    system = provider.messages[0].content
    user = provider.messages[1].content
    assert "QPS 从 800 提升到 2400" in user
    assert "测量口径" in user
    assert "不得引入" in system
    assert "QPS" in draft.question_text
