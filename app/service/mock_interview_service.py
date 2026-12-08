"""D-task facade that wires C1 engine, C2 quality services and B2/A evidence."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

from app.controller.schema.resume_assistant_dto import MockInterviewConfig
from app.mapper.base_bagu_card_mapper import BaseBaguCardMapper
from app.mapper.base_interview_session_mapper import BaseInterviewSessionMapper
from app.model.bagu_card import BaguCard
from app.model.company_profile import CompanyProfile
from app.model.interview_engine import (
    InterviewContext, InterviewSession, InterviewSetup, PersonaConfig,
    ProfileTopic, QuestionDraft,
)
from app.model.interview_quality import CompanyEvidence, EvidenceBundle, InterviewReport
from app.model.interview_analysis import ExperienceQuality
from app.service.ai_providers.base import AIInterviewProvider
from app.service.company_profile import CompanyProfileService
from app.service.interview_engine import (
    HeuristicAnswerAnalyzer, InterviewContextBuilder, InterviewEngine, TemplateInterviewer,
)
from app.service.interview_engine_provider import ProviderAnswerAnalyzer, ProviderInterviewer
from app.service.interviewer import InterviewerQualityService, PersonaService
from app.service.interviewer.text import extract_technologies
from app.service.resume_assistant_service import ResumeContext
from starlette.concurrency import run_in_threadpool


_CONFIDENCE = {
    "insufficient": 0.1, "weak": 0.3, "preliminary": 0.5,
    "moderate": 0.7, "stable": 0.9,
}


class MockInterviewService:
    def __init__(
        self,
        session_mapper: BaseInterviewSessionMapper,
        bagu_mapper: BaseBaguCardMapper,
        company_profiles: CompanyProfileService | None = None,
        provider: AIInterviewProvider | None = None,
        quality: InterviewerQualityService | None = None,
        engine: InterviewEngine | None = None,
    ) -> None:
        self.session_mapper = session_mapper
        self.bagu_mapper = bagu_mapper
        self.company_profiles = company_profiles
        self.provider = provider
        self.quality = quality or InterviewerQualityService()
        self.personas = PersonaService()
        self.engine = engine or self._build_engine(provider)

    def _build_engine(self, provider: AIInterviewProvider | None) -> InterviewEngine:
        if provider is not None and getattr(provider, "name", "static") != "static":
            analyzer = ProviderAnswerAnalyzer(provider)
            interviewer = ProviderInterviewer(provider)
        else:
            analyzer = HeuristicAnswerAnalyzer()
            interviewer = TemplateInterviewer()
        return InterviewEngine(self.session_mapper, analyzer=analyzer, interviewer=interviewer)

    async def start(self, owner_id: str, resume: ResumeContext,
                    config: MockInterviewConfig) -> InterviewSession:
        try:
            profile = await asyncio.wait_for(run_in_threadpool(self._profile, config), timeout=3.0)
        except Exception:
            profile = None
        reference_questions: list[dict] = []
        if config.reference_experiences and profile:
            try:
                reference_questions = await asyncio.wait_for(
                    run_in_threadpool(self._reference_questions, profile), timeout=2.5)
            except Exception:
                reference_questions = []
        topics = self._merge_reference_topics(self._profile_topics(profile), reference_questions)
        context = InterviewContextBuilder().build(
            self._setup(config),
            resume_pages=resume.pages,
            profile_topics=topics,
            question_cards=[card.model_dump(mode="json") for card in self._cards()],
            profile_version=profile.profile_version if profile else "",
            profile_confidence=_CONFIDENCE.get(profile.confidence_level, 0.1) if profile else 0.0,
        )
        context.reference_questions = reference_questions
        context.company_id = profile.company_id if profile else ""
        context.company_name = profile.company_name if profile else config.company
        context.company_confidence = profile.confidence_level if profile else "insufficient"
        context.company_sample_count = profile.sample_count if profile else 0
        session = await self.engine.start(owner_id, self._setup(config), context)
        await self._prepare_current(session)
        self._save(session)
        return session

    async def answer(self, owner_id: str, session_id: str, answer: str,
                     request_id: str | None = None) -> InterviewSession:
        existing = self.engine.get(owner_id, session_id)
        if existing and request_id and existing.last_request_id == request_id:
            return existing
        session = await self.engine.answer(owner_id, session_id, answer,
                                           request_id=request_id or f"auto-{uuid.uuid4()}")
        if session.turn_records:
            record = session.turn_records[-1]
            evaluation = self.quality.evaluate_answer(
                record.question, answer, self._bundle(session),
                answer_analysis=record.answer_analysis, turn_id=record.turn_id)
            record.technical_evaluation = evaluation.to_turn_payload()
            record.answer_analysis.technical_verdict = evaluation.to_answer_verdict()  # type: ignore[assignment]
        if session.phase == "INTERVIEWING":
            await self._prepare_current(session)
        self._save(session)
        return session

    async def finish(self, owner_id: str, session_id: str) -> InterviewSession:
        session = await self.engine.finish(owner_id, session_id)
        self._save(session)
        return session

    async def review(self, owner_id: str, session_id: str) -> InterviewSession:
        session = self.engine.get(owner_id, session_id)
        if not session:
            raise LookupError("面试会话不存在")
        if session.phase != "FINISHED":
            session = await self.engine.finish(owner_id, session_id)
        report = self.quality.evaluate_session(session, self._bundle(session))
        session.report = report.model_dump(mode="json")
        self._save(session)
        return session

    def get(self, owner_id: str, session_id: str) -> InterviewSession | None:
        return self.engine.get(owner_id, session_id)

    def history(self, owner_id: str, limit: int = 20) -> list[InterviewSession]:
        return self.session_mapper.list_for_owner(owner_id, limit=max(1, min(50, limit)))

    def report(self, session: InterviewSession) -> InterviewReport | None:
        return InterviewReport.model_validate(session.report) if session.report else None

    def _save(self, session: InterviewSession) -> None:
        if not self.session_mapper.save(session, expected_version=session.version):
            raise RuntimeError("面试状态已被其他请求更新，请刷新后重试。")

    def _setup(self, config: MockInterviewConfig) -> InterviewSetup:
        return InterviewSetup(
            company=config.company, role=config.role or "",
            round=config.round, focus=config.focus,
            question_budget=config.question_budget,
            knowledge_ratio=config.knowledge_ratio,
            max_followups=config.max_followups,
            max_clarifications=config.max_clarifications,
            persona=self.personas.config_for(config.persona_preset),
        )

    def _profile(self, config: MockInterviewConfig) -> CompanyProfile | None:
        if not self.company_profiles or not config.company.strip():
            return None
        try:
            cached = getattr(self.company_profiles, "get_cached_profile", None)
            if callable(cached):
                snapshot = cached(config.company, role=config.role or None,
                                  round=config.round or None)
                if snapshot:
                    return snapshot
            return self.company_profiles.get_profile(
                config.company, role=config.role or None, round=config.round or None,
                allow_degrade=True)
        except Exception:
            return None

    @staticmethod
    def _profile_topics(profile: CompanyProfile | None) -> list[ProfileTopic]:
        if not profile:
            return []
        confidence = _CONFIDENCE.get(profile.confidence_level, 0.1)
        topics = []
        for item in profile.preferred_topics[:12]:
            depths = [int(key) for key in item.depth_distribution if str(key).isdigit()]
            topics.append(ProfileTopic(
                technology=item.technology, topic=item.technology,
                technical_depth=max(depths) if depths else 2,
                confidence=min(1.0, item.independent_experience_count / 5),
                source_count=item.independent_experience_count,
                followup_preference=confidence if profile.observed_follow_up_patterns else 0.0,
            ))
        return topics

    def _cards(self) -> list[BaguCard]:
        try:
            return self.bagu_mapper.query(status="VERIFIED", limit=50)
        except Exception:
            return []

    def _reference_questions(self, profile: CompanyProfile) -> list[dict]:
        if not self.company_profiles:
            return []
        getter = getattr(self.company_profiles, "representative_question_details", None)
        if not callable(getter):
            return []
        try:
            return list(getter(profile, limit=12))
        except Exception:
            return []

    @staticmethod
    def _merge_reference_topics(topics: list[ProfileTopic],
                                reference_questions: list[dict]) -> list[ProfileTopic]:
        """Use B1 representative questions as directional topics, never raw prompt text."""
        result = list(topics)
        seen = {(item.technology, item.topic) for item in result}
        for question in reference_questions:
            technology = str(question.get("technology") or "").strip()
            if not technology or technology == "general":
                continue
            key = (technology, technology)
            if key in seen:
                continue
            seen.add(key)
            raw_depth = str(question.get("technical_depth") or "2")
            match = next((int(char) for char in raw_depth if char.isdigit()), 2)
            result.append(ProfileTopic(
                technology=technology, topic=technology,
                technical_depth=max(1, min(5, match)),
                confidence=0.45, source_count=1,
                followup_preference=0.45,
            ))
        return result

    def _bundle(self, session: InterviewSession) -> EvidenceBundle:
        cards = []
        for raw in session.context.question_cards:
            try:
                card = BaguCard.model_validate(raw)
            except Exception:
                continue
            if card.verification_status == "VERIFIED":
                cards.append(card)
        company = []
        if session.context.company_id:
            company.append(CompanyEvidence(
                company_id=session.context.company_id,
                company_name=session.context.company_name,
                profile_scope=session.context.profile_version,
                confidence_level=session.context.company_confidence,
                sample_count=session.context.company_sample_count,
                analysis_coverage=0.0,
                preferred_topics=[topic.model_dump() for topic in session.context.profile_topics],
            ))
        resume_text = "\n".join(session.context.resume_pages.values())
        known = "\n".join([resume_text, *[project.evidence or project.name
                                         for project in session.context.projects]])
        return EvidenceBundle(
            resume_pages=session.context.resume_pages,
            resume_version=session.setup.round or "",
            candidate_claims=session.candidate_claims,
            projects=session.context.projects,
            company_profiles=company,
            question_cards=cards,
            candidate_stack=sorted(extract_technologies(known)),
        )

    async def _prepare_current(self, session: InterviewSession) -> None:
        question = session.current_question
        if not question:
            return
        bundle = self._bundle(session)
        decision = session.current_decision
        # Link a verified card for a fundamentals question before validation.
        if question.category == "fundamentals" and not question.question_card_id:
            card = self._find_card(question, bundle.question_cards)
            if card:
                question = question.model_copy(update={
                    "question_text": card.question,
                    "question_card_id": card.card_id,
                    "factual_claims": [point.text for point in card.answer_points[:3]],
                    "source_type": "card",
                    "evidence_refs": [card.card_id],
                })
        prepared = self.quality.prepare_question_deterministic(
            question, bundle, decision=decision, persona=session.persona_config,
            candidate_stack=bundle.candidate_stack,
            previous_answer=session.turn_records[-1].candidate_answer if session.turn_records else None,
        )
        if prepared.display_text:
            # C2's generic fallback can erase the answer-specific context. Keep
            # the interviewer's original question unless C2 produced a real
            # grounded rewrite/pass; a generic template is worse than the
            # question the model just generated from the transcript.
            if prepared.validation.status == "FALLBACK" or _is_generic_rewrite(prepared.display_text):
                session.current_question = question
            else:
                session.current_question = prepared.draft.model_copy(
                    update={"question_text": prepared.display_text})
        else:
            session.current_question = question

    @staticmethod
    def _find_card(question: QuestionDraft, cards: list[BaguCard]) -> BaguCard | None:
        topic = (question.target_topic or "").split("·", 1)[0].casefold()
        return next((card for card in cards
                     if card.topic.casefold() == topic
                     or card.technology.casefold() == topic), None)


_GENERIC_REWRITES = (
    "请说明这项技术的基本原理",
    "请从通用原理角度说明",
    "请介绍一个你实际负责的项目",
    "请结合你的项目经历",
    "请从通用原理",
)


def _is_generic_rewrite(text: str) -> bool:
    return any(marker in (text or "") for marker in _GENERIC_REWRITES)
