"""D-task integration tests: facade and SSE bridge (mock provider)."""

import asyncio
import json
from types import SimpleNamespace

from app.controller.schema.resume_assistant_dto import MockInterviewConfig
from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
from app.mapper.memory_interview_session_mapper import MemoryInterviewSessionMapper
from app.service.mock_interview_service import MockInterviewService
from app.service.resume_assistant_service import ResumeContext


def config():
    return MockInterviewConfig(company="字节跳动", role="Java 后端", round="一面",
                               question_budget=4, knowledge_ratio=0.3,
                               max_followups=1, max_clarifications=1)


def resume():
    return ResumeContext(1, {1: "项目：订单系统\n负责支付模块，QPS 从 800 提升到 2400"})


def test_facade_start_answer_and_review():
    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper())
    session = asyncio.run(service.start("owner", resume(), config()))
    assert session.phase == "INTERVIEWING"
    assert session.current_question
    assert session.budget.main_asked == 1
    assert "订单系统" in session.current_question.question_text
    session = asyncio.run(service.answer("owner", session.session_id,
                                        "我负责支付模块，QPS 从 800 提升到 2400", request_id="r1"))
    assert session.current_turn == 1
    assert session.turn_records[-1].technical_evaluation is not None
    session = asyncio.run(service.review("owner", session.session_id))
    assert session.phase == "FINISHED"
    assert session.report
    assert session.report["actual_question_count"] == 1
    assert session.report["technical"]["unverifiable"] >= 0
    # The rendered report never includes a reference answer field.
    assert "reference_answer" not in json.dumps(session.report, ensure_ascii=False)


def test_facade_enforces_owner_isolation():
    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper())
    session = asyncio.run(service.start("owner", resume(), config()))
    assert service.get("other", session.session_id) is None
    try:
        asyncio.run(service.answer("other", session.session_id, "answer"))
    except LookupError:
        pass
    else:
        raise AssertionError("owner isolation failed")


def test_facade_uses_verified_card_for_fundamentals():
    bagu = MemoryBaguCardMapper()
    from app.model.bagu_card import BaguCard, BaguAnswerPoint, BaguSourceRef

    card = BaguCard(
        card_id="card-1", question="MySQL 索引为什么使用 B+ 树？", original_question="索引",
        domain="database", technology="mysql", topic="mysql", technical_depth=3,
        reference_answer="B+ 树降低树高并支持范围查询。",
        answer_points=[BaguAnswerPoint(point_id="p1", text="B+ 树降低树高并支持范围查询",
                                       required=True, status="supported")],
        verification_status="VERIFIED", content_hash="hash-card-1",
        source_refs=[BaguSourceRef(file="fixture", char_start=0, char_end=1)],
    )
    bagu.upsert(card)
    profile = SimpleNamespace(
        company_id="company-1", company_name="字节跳动",
        profile_version="p1", confidence_level="moderate", sample_count=8,
        preferred_topics=[SimpleNamespace(
            technology="mysql", independent_experience_count=6, question_count=10,
            depth_distribution={"3": 4}, confidence_level="moderate",
            applicable_scope="company_all")],
        observed_follow_up_patterns=[object()],
    )
    company = SimpleNamespace(get_profile=lambda *args, **kwargs: profile)
    service = MockInterviewService(MemoryInterviewSessionMapper(), bagu, company)
    session = asyncio.run(service.start("owner", resume(), MockInterviewConfig(
        company="字节跳动", role="Java 后端", question_budget=4,
        knowledge_ratio=0.99, max_followups=1, max_clarifications=1)))
    assert session.current_question.question_card_id == "card-1"
    assert "B+ 树" in session.current_question.question_text
    session = asyncio.run(service.answer(
        "owner", session.session_id,
        "B+ 树降低树高并支持范围查询，所以适合索引。", request_id="answer-card"))
    assert session.turn_records[-1].technical_evaluation["verdict"] == "CORRECT"


def test_old_dto_defaults_to_practice():
    from app.controller.schema.resume_assistant_dto import ResumeAssistantInput

    payload = ResumeAssistantInput(version="v1", action="start")
    assert payload.mode == "practice"
    assert payload.session_id is None


def test_mock_config_defaults_to_reference_experiences():
    config_ = MockInterviewConfig()
    assert config_.reference_experiences is True
    assert config_.use_llm is True


def test_generic_c2_rewrite_is_not_accepted_as_a_follow_up():
    from app.service.mock_interview_service import _is_generic_rewrite

    assert _is_generic_rewrite("请说明这项技术的基本原理、适用版本和适用条件")
    assert _is_generic_rewrite("请从通用原理角度说明 index 的适用条件")
    assert _is_generic_rewrite("请介绍一个你实际负责的项目")
    assert not _is_generic_rewrite("你提到 Redis 幂等键，过期时间设多长？")


def test_reference_questions_extend_planner_topics_without_raw_experience_prompt():
    profile = SimpleNamespace(
        company_id="company-2", company_name="腾讯", profile_version="p2",
        confidence_level="moderate", sample_count=10,
        preferred_topics=[], observed_follow_up_patterns=[],
    )

    def representative_question_details(_profile, limit=None):
        return [{"question_id": "q1", "experience_id": "e1", "question_text": "MySQL 索引覆盖是什么？",
                 "technology": "mysql", "technical_depth": "3"}]

    company = SimpleNamespace(
        get_profile=lambda *args, **kwargs: profile,
        representative_question_details=representative_question_details,
    )
    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper(), company)
    session = asyncio.run(service.start("owner", resume(), MockInterviewConfig(
        company="腾讯", role="Java 后端", question_budget=4, knowledge_ratio=0.9)))
    assert session.context.reference_questions[0]["question_id"] == "q1"
    assert session.context.sources.experience_origin == "profile"
    assert session.current_question.source_type == "experience"
    assert "question_text" not in session.context.reference_questions[0]
    assert any(topic.technology == "mysql" for topic in session.context.profile_topics)
    assert not any("MySQL 索引覆盖是什么" in str(turn.question.question_text)
                   for turn in session.turn_records)


def test_full_20_question_interview_hits_6_14_ratio_and_no_repeats():
    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper())
    answer = ("我负责支付模块的幂等和对账，使用唯一键和状态机保证重复请求只处理一次；"
              "上线后日均订单 80 万，支付失败率从 1.2% 降到 0.3%，并通过压测验证 QPS 2400。")
    context = ResumeContext(1, {1: "项目：订单系统\n负责支付模块\n项目：IM 系统"})
    config_ = MockInterviewConfig(company="字节跳动", role="Java 后端", round="一面",
                                  question_budget=20, knowledge_ratio=0.3,
                                  max_followups=2, max_clarifications=2)
    session = asyncio.run(service.start("owner", context, config_))
    for index in range(40):
        if session.phase != "INTERVIEWING":
            break
        session = asyncio.run(service.answer("owner", session.session_id, answer,
                                             request_id=f"full-{index}"))
    assert session.phase == "FINISHED"
    assert len(session.turn_records) == 20
    assert session.budget.knowledge_asked == 6
    assert session.budget.project_asked == 14
    assert len(session.asked_question_hashes) == len(set(session.asked_question_hashes))
    report = asyncio.run(service.review("owner", session.session_id)).report
    assert report["actual_question_count"] == 20


def test_session_json_roundtrip_keeps_resume_context():
    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper())
    session = asyncio.run(service.start("owner", resume(), config()))
    restored = type(session).model_validate_json(session.model_dump_json())
    assert restored.context.resume_pages[1].startswith("项目：订单系统")
    assert restored.current_question.question_text == session.current_question.question_text


def test_mock_sse_bridge_emits_only_public_question_and_report():
    from app.controller.personal_resume_assistant_controller import _mock_interview_response
    from app.controller.schema.resume_assistant_dto import ResumeAssistantInput

    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper())
    session = asyncio.run(service.start("local", resume(), config()))

    payload = ResumeAssistantInput(version="v1", action="review", mode="mock_interview",
                                   session_id=session.session_id)
    response = _mock_interview_response(mock_service=service, owner_id="local",
                                        payload=payload, context=resume())
    body = asyncio.run(_collect(response))
    assert '"type": "report"' in body
    assert "reference_answer" not in body


async def _collect(response):
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk)
    return "".join(chunks)


def test_cold_profile_falls_back_to_public_plaza_and_uses_it_early(caplog, monkeypatch):
    from app.mapper.memory_company_profile_mapper import MemoryCompanyProfileMapper
    from app.mapper.memory_interview_experience_mapper import MemoryInterviewExperienceMapper
    from app.model.interview_experience import InterviewExperience, InterviewQuestion
    from app.service.company_profile.normalization import CompanyNormalizationService
    from app.service.company_profile.service import CompanyProfileService

    profile_mapper = MemoryCompanyProfileMapper()
    notes = MemoryInterviewExperienceMapper()
    profiles = CompanyProfileService(notes, profile_mapper, CompanyNormalizationService(profile_mapper))
    notes.save_experience(InterviewExperience(
        id="public", owner_id="author", company="腾讯", title="合成公开面经",
        position="后端开发", interview_round="一面", is_public=True,
    ))
    notes.save_experience(InterviewExperience(
        id="private", owner_id="author", company="腾讯", title="合成私有笔记", is_public=False,
    ))
    notes.save_question(InterviewQuestion(
        id="public-question", experience_id="public", category="fundamentals", asked_order=1,
        question_text="Redis 持久化时怎样取舍 RDB 快照和 AOF？",
    ), "author")
    notes.save_question(InterviewQuestion(
        id="private-question", experience_id="private", category="fundamentals", asked_order=1,
        question_text="MySQL 隐藏样本",
    ), "author")

    def unavailable(*args, **kwargs):
        raise asyncio.TimeoutError

    monkeypatch.setattr(profiles, "get_profile", unavailable)
    caplog.set_level("INFO", logger="app.service.mock_interview_service")
    service = MockInterviewService(MemoryInterviewSessionMapper(), MemoryBaguCardMapper(), profiles)
    session = asyncio.run(service.start("owner", resume(), MockInterviewConfig(
        company="腾讯", role="后端开发", round="一面", question_budget=20, max_followups=0,
    )))
    assert session.context.sources.profile_status == "timeout"
    assert session.context.sources.experience_status == "loaded"
    assert session.context.sources.experience_origin == "public_plaza"
    assert session.context.sources.experience_count == 1
    assert session.context.sources.reference_question_count == 1
    assert session.context.reference_questions == [{
        "question_id": "public-question", "experience_id": "public",
        "technology": "redis", "technical_depth": "basic",
    }]

    for index in range(3):
        session = asyncio.run(service.answer(
            "owner", session.session_id, "合成候选人的回答", request_id=f"r-{index}"))
    assert session.current_question.source_type == "experience"
    assert "redis" in session.current_question.target_topic
    assert "AOF" not in session.current_question.question_text
    assert "source=experience" in caplog.text
    assert "profile=timeout" in caplog.text
    assert "合成候选人" not in caplog.text
    assert "腾讯" not in caplog.text

    disabled = asyncio.run(service.start("owner", resume(), MockInterviewConfig(
        company="腾讯", role="后端开发", reference_experiences=False,
    )))
    assert disabled.context.sources.experience_status == "disabled"
    assert not disabled.context.reference_questions
