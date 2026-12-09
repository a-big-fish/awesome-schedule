"""D-task facade that wires C1 engine, C2 quality services and B2/A evidence."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from collections.abc import Callable
from typing import Literal, TypeVar

from app.controller.schema.resume_assistant_dto import MockInterviewConfig
from app.mapper.base_bagu_card_mapper import BaseBaguCardMapper
from app.mapper.base_interview_session_mapper import BaseInterviewSessionMapper
from app.model.bagu_card import BaguCard
from app.model.company_profile import CompanyProfile
from app.model.interview_engine import (
    InterviewSession, InterviewSetup, InterviewSources,
    ProfileTopic,
)
from app.model.interview_quality import CompanyEvidence, EvidenceBundle, InterviewReport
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

logger = logging.getLogger(__name__)
_Result = TypeVar("_Result")
_LookupStatus = Literal["loaded", "not_found", "timeout", "error"]


async def _lookup(read: Callable[[], _Result], *, timeout: float) -> tuple[_Result | None, _LookupStatus]:
    try:
        result = await asyncio.wait_for(run_in_threadpool(read), timeout=timeout)
    except asyncio.TimeoutError:
        return None, "timeout"
    except Exception:
        return None, "error"
    return (result, "loaded") if result else (None, "not_found")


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
        sources = InterviewSources(profile_status="not_requested", experience_status="disabled")
        profile = None
        if config.company.strip():
            profile, sources.profile_status = await _lookup(lambda: self._profile(config), timeout=3.0)
        profile_topics = self._profile_topics(profile)
        if profile:
            sources.profile_scope = getattr(profile, "profile_scope", "")
            sources.profile_sample_count = profile.sample_count
            sources.profile_topic_count = len(profile_topics)
            if not profile.sample_count and not profile_topics:
                sources.profile_status = "not_found"

        reference_questions = await self._load_experience_directions(config, profile, sources)
        topics = self._merge_reference_topics(profile_topics, reference_questions)
        setup = self._setup(config)
        context = InterviewContextBuilder().build(
            setup,
            resume_pages=resume.pages,
            profile_topics=topics,
            question_cards=[card.model_dump(mode="json") for card in self._cards()],
            profile_version=profile.profile_version if profile else "",
            profile_confidence=_CONFIDENCE.get(profile.confidence_level, 0.1) if profile else 0.0,
        )
        context.reference_questions = reference_questions
        context.sources = sources
        context.company_id = profile.company_id if profile else ""
        context.company_name = profile.company_name if profile else config.company
        context.company_confidence = profile.confidence_level if profile else "insufficient"
        context.company_sample_count = profile.sample_count if profile else 0
        session = await self.engine.start(owner_id, setup, context)
        await self._prepare_current(session)
        self._save(session)
        logger.info(
            "Mock interview sources session_key=%s profile=%s scope=%s profile_samples=%d profile_topics=%d "
            "experience=%s experience_origin=%s experiences=%d questions=%d",
            self._log_session_key(session), sources.profile_status, sources.profile_scope, sources.profile_sample_count,
            sources.profile_topic_count, sources.experience_status, sources.experience_origin,
            sources.experience_count, sources.reference_question_count,
        )
        self._log_question(session)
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
        self._log_question(session)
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

    @staticmethod
    def _log_session_key(session: InterviewSession) -> str:
        return hashlib.sha256(session.session_id.encode()).hexdigest()[:12]

    def _log_question(self, session: InterviewSession) -> None:
        if question := session.current_question:
            logger.info("Mock interview question session_key=%s turn=%d category=%s source=%s",
                        self._log_session_key(session), session.current_turn + 1,
                        question.category, question.source_type)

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
        if not self.company_profiles:
            return None
        cached = getattr(self.company_profiles, "get_cached_profile", None)
        if callable(cached):
            snapshot = cached(config.company, role=config.role or None,
                              round=config.round or None)
            if snapshot:
                return snapshot
        return self.company_profiles.get_profile(
            config.company, role=config.role or None, round=config.round or None,
            allow_degrade=True)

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
                provenance="profile",
            ))
        return topics

    def _cards(self) -> list[BaguCard]:
        try:
            return self.bagu_mapper.query(status="VERIFIED", limit=50)
        except Exception:
            return []

    async def _load_experience_directions(self, config: MockInterviewConfig,
                                          profile: CompanyProfile | None,
                                          sources: InterviewSources) -> list[dict]:
        if not config.reference_experiences:
            return []

        sources.experience_status = "not_found"
        profile_reader = getattr(self.company_profiles, "representative_question_details", None)
        plaza_reader = getattr(self.company_profiles, "plaza_reference_directions", None)
        if profile and callable(profile_reader) and not sources.profile_scope.startswith(("cross_", "generic_")):
            directions = await self._read_directions(lambda: profile_reader(profile, limit=12), "profile", sources)
            if directions:
                return directions
        if callable(plaza_reader):
            directions = await self._read_directions(
                lambda: plaza_reader(config.company, role=config.role, round=config.round),
                "public_plaza", sources,
            )
            if directions:
                return directions
        if profile and callable(profile_reader) and sources.profile_scope.startswith(("cross_", "generic_")):
            return await self._read_directions(lambda: profile_reader(profile, limit=12), "profile", sources)
        return []

    @staticmethod
    async def _read_directions(read: Callable[[], list[dict]],
                               origin: Literal["profile", "public_plaza"],
                               sources: InterviewSources) -> list[dict]:
        raw, status = await _lookup(read, timeout=2.5)
        directions = [
            {key: question.get(key) for key in ("question_id", "experience_id",
                                               "technology", "technical_depth")}
            for question in raw or [] if question.get("technology") not in (None, "", "general")
        ]
        if directions:
            sources.experience_status = "loaded"
            sources.experience_origin = origin
            sources.reference_question_count = len(directions)
            sources.experience_count = len({item["experience_id"] for item in directions if item["experience_id"]})
        elif status in {"timeout", "error"}:
            sources.experience_status = status
        return directions

    @staticmethod
    def _merge_reference_topics(topics: list[ProfileTopic],
                                reference_questions: list[dict]) -> list[ProfileTopic]:
        """Use public questions to steer fundamentals without reusing their wording."""
        result = []
        seen = set()
        for question in reference_questions:
            technology = str(question["technology"])
            if technology in seen:
                continue
            seen.add(technology)
            raw_depth = str(question.get("technical_depth") or "")
            depth = {"basic": 2, "intermediate": 3, "advanced": 4}.get(raw_depth, 2)
            if raw_depth.isascii() and raw_depth.isdecimal():
                depth = max(1, min(5, int(raw_depth)))
            result.append(ProfileTopic(
                technology=technology, topic=technology, technical_depth=depth,
                confidence=0.45, source_count=1, provenance="experience",
            ))
        # Retain distinct profile topics in the agenda alongside public references.
        return result[:2] + topics + result[2:]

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
                profile_scope=session.context.sources.profile_scope or session.context.profile_version,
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
        if question.category == "fundamentals" and question.source_type != "experience" and not question.question_card_id:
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
