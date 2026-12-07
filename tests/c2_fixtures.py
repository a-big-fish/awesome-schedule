"""Synthetic C2 fixtures; no real resumes, candidates or user data."""

from __future__ import annotations

from typing import Iterable

from app.model.bagu_card import BaguAnswerPoint, BaguCard, BaguEvidence
from app.model.interview_engine import (
    AnswerAnalysis, CandidateClaim, InterviewAgenda, InterviewBudget, InterviewDecision,
    InterviewSession, InterviewSetup, PersonaConfig, QuestionDraft, TurnRecord,
)
from app.model.interview_quality import (
    CompanyEvidence, EvidenceBundle, ExperienceEvidence, VerifiedTechnicalEvidence,
)
from app.service.ai_providers.base import AIInterviewProvider


RESUME_PAGE = (
    "候选人：测试用户。项目：个人日程工作台。负责后端接口与日历同步，"
    "使用 Java、Spring Boot、MySQL，做了缓存优化；未使用 Kafka。"
)


def make_card(*, status: str = "VERIFIED") -> BaguCard:
    point = BaguAnswerPoint(
        point_id="p1", text="RDB 是全量快照，AOF 是追加日志",
        required=True, status="supported",
        evidence=[BaguEvidence(
            evidence_id="ev1", point_id="p1", url="https://redis.io/docs",
            title="Redis persistence", snippet="RDB snapshot; AOF append commands",
            source_type="official_docs")],
    )
    return BaguCard(
        card_id="redis-persistence",
        question="Redis 的 RDB 和 AOF 有什么区别？",
        original_question="Redis 的 RDB 和 AOF 有什么区别？",
        domain="database", technology="redis", topic="persistence", technical_depth=3,
        reference_answer="RDB 是全量快照，AOF 是追加日志",
        answer_points=[point],
        accepted_alternatives=["RDB 做快照，AOF 记录写命令"],
        common_mistakes=["Redis 只有 RDB 一种持久化"],
        technical_version="Redis 6", verification_status=status, content_hash="hash1",
    )


def make_tech_evidence() -> VerifiedTechnicalEvidence:
    return VerifiedTechnicalEvidence(
        evidence_id="tech1", technology="redis", topic="io_model",
        claim="Redis 6 的 IO 是多线程的", technical_version="Redis 6",
        supporting_text="Redis 6 introduced threaded I/O",
        common_incorrect_phrasings=["Redis 6 仍然是完全单线程"],
    )


def make_bundle(*, strong_company: bool = False, resume_text: str | None = None,
                card: BaguCard | None = None) -> EvidenceBundle:
    card = card or make_card()
    company = CompanyEvidence(
        company_id="bytedance", company_name="字节跳动",
        profile_scope="company_all", confidence_level="moderate" if strong_company else "weak",
        sample_count=5 if strong_company else 1, analysis_coverage=0.8,
        preferred_topics=[{"technology": "redis", "independent_experience_count": 4}],
    )
    return EvidenceBundle(
        resume_pages={1: resume_text or RESUME_PAGE},
        candidate_claims=[CandidateClaim(
            claim_id="c1", text="我负责个人日程工作台后端",
            quote="负责后端接口与日历同步", source_turn_id=1)],
        projects=[],
        company_profiles=[company],
        experiences=[ExperienceEvidence(
            experience_id="e1", company="字节跳动", position="后端开发", round="一面",
            questions=["Redis 持久化", "MySQL 索引"], source="plaza")],
        question_cards=[card],
        technical_evidence=[make_tech_evidence()],
        candidate_stack=["java", "spring", "mysql"],
    )


def make_question(**overrides) -> QuestionDraft:
    data = {
        "question_text": "请说明 Redis 的 RDB 和 AOF 有什么区别？",
        "category": "fundamentals",
        "assessment_intent": "mechanism",
        "target_topic": "persistence",
        "target_depth": 3,
        "factual_claims": ["RDB 是全量快照，AOF 是追加日志"],
        "evidence_refs": ["VERIFIED_QUESTION_CARD:redis-persistence"],
        "question_card_id": "redis-persistence",
        "source_type": "card",
    }
    data.update(overrides)
    return QuestionDraft(**data)


def make_decision(**overrides) -> InterviewDecision:
    data = {
        "action": "ASK_NEW", "category": "fundamentals",
        "target_topic": "persistence", "target_depth": 3,
        "assessment_intent": "mechanism",
        "question_card_id": "redis-persistence",
    }
    data.update(overrides)
    return InterviewDecision(**data)


def make_answer_analysis(turn_id: int, *, relevance: float = 0.9,
                         completeness: float = 0.8,
                         contradictions: Iterable[str] = ()) -> AnswerAnalysis:
    return AnswerAnalysis(
        turn_id=turn_id, response_relevance=relevance, completeness=completeness,
        contradictions=list(contradictions),
    )


def make_turn(turn_id: int, question: QuestionDraft, answer: str,
              *, action: str = "FOLLOW_UP", relevance: float = 0.9,
              completeness: float = 0.8, hint: bool = False,
              contradictions: Iterable[str] = (),
              technical_evaluation: dict | None = None) -> TurnRecord:
    return TurnRecord(
        turn_id=turn_id, question=question, candidate_answer=answer,
        answer_analysis=make_answer_analysis(
            turn_id, relevance=relevance, completeness=completeness,
            contradictions=contradictions),
        interview_decision=make_decision(
            action=action, category=question.category,
            target_topic=question.target_topic, target_depth=question.target_depth,
            assessment_intent=question.assessment_intent,
            question_card_id=question.question_card_id),
        hint_used=hint, technical_evaluation=technical_evaluation,
    )


def make_session(turns: list[TurnRecord]) -> InterviewSession:
    return InterviewSession(
        session_id="session-c2-test", owner_id="owner-test",
        phase="FINISHED", setup=InterviewSetup(
            company="字节跳动", role="后端开发", round="一面", persona=PersonaConfig()),
        agenda=InterviewAgenda(), budget=InterviewBudget(turn_count=len(turns)),
        turn_records=turns,
    )


def make_project_question(**overrides) -> QuestionDraft:
    data = {
        "question_text": "介绍你负责的日程工作台项目，说明你的职责、技术选型和验证结果。",
        "category": "project", "assessment_intent": "project_authenticity",
        "target_topic": "日程工作台", "target_depth": 3,
        "factual_claims": [], "evidence_refs": [], "source_type": "resume",
    }
    data.update(overrides)
    return QuestionDraft(**data)


class ScriptedProvider(AIInterviewProvider):
    """Deterministic mock provider for C2 model-boundary tests."""

    def __init__(self, responses: list[str] | str) -> None:
        self.responses = [responses] if isinstance(responses, str) else list(responses)
        self.calls = 0

    @property
    def name(self) -> str:
        return "scripted"

    async def stream(self, messages, model_config=None, *, request_id=None,
                     model_id=None):
        self.calls += 1
        text = self.responses[min(self.calls - 1, len(self.responses) - 1)]
        for index in range(0, len(text), 16):
            yield text[index:index + 16]
