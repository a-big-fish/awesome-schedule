"""Stable C2 facade consumed by C1/D."""

from __future__ import annotations

from typing import Iterable

from app.model.ai_interview import AIModelConfig
from app.model.interview_engine import (
    AnswerAnalysis, InterviewDecision, InterviewSession, PersonaConfig, QuestionDraft,
    ValidationResult,
)
from app.model.interview_quality import (
    EvidenceBundle, GroundingValidation, InterviewReport, PreparedQuestion,
    ProjectEvaluation, TechnicalEvaluation,
)
from app.service.ai_providers.base import AIInterviewProvider
from app.service.interviewer.evaluator import InterviewEvaluator
from app.service.interviewer.grounding import GroundingValidator
from app.service.interviewer.personas import PersonaService
from app.service.interviewer.technical_eval import ProjectEvaluator, TechnicalEvaluator


class InterviewerQualityService:
    """Persona + fact grounding + evaluation in one explicit C1-facing facade."""

    def __init__(self) -> None:
        self.personas = PersonaService()
        self.grounding = GroundingValidator(self.personas)
        self.technical = TechnicalEvaluator()
        self.project = ProjectEvaluator()
        self.evaluator = InterviewEvaluator(self.technical, self.project)

    # ------------------------------------------------------------------ question
    def validate_question(
        self,
        draft: QuestionDraft,
        bundle: EvidenceBundle,
        *,
        decision: InterviewDecision | None = None,
        persona: PersonaConfig | None = None,
        candidate_stack: Iterable[str] = (),
        expertise_technologies: Iterable[str] | None = None,
    ) -> ValidationResult:
        return self.grounding.validate(
            draft, bundle, decision=decision, persona=persona,
            candidate_stack=candidate_stack,
            expertise_technologies=expertise_technologies)

    def prepare_question_deterministic(
        self,
        draft: QuestionDraft,
        bundle: EvidenceBundle,
        *,
        decision: InterviewDecision | None = None,
        persona: PersonaConfig | None = None,
        candidate_stack: Iterable[str] = (),
        expertise_technologies: Iterable[str] | None = None,
        previous_answer: str | None = None,
    ) -> PreparedQuestion:
        persona = persona or PersonaConfig()
        validation = self.grounding.validate_detailed(
            draft, bundle, decision=decision, persona=persona,
            candidate_stack=candidate_stack,
            expertise_technologies=expertise_technologies)
        base = self._base_draft(draft, validation)
        if base is None:
            return PreparedQuestion(
                draft=draft, validation=validation, display_text="",
                persona=persona,
                fallback_used=validation.status == "FALLBACK",
                requires_revalidation=False,
            )
        styled = self.personas.render_fallback(
            base, persona, previous_answer=previous_answer)
        if styled and styled != base.question_text:
            styled_draft = base.model_copy(update={"question_text": styled})
            revalidated = self.grounding.validate_detailed(
                styled_draft, bundle, decision=decision, persona=persona,
                candidate_stack=candidate_stack,
                expertise_technologies=expertise_technologies)
            if revalidated.status in {"PASS", "REWRITE"}:
                validation = revalidated
                base = revalidated.corrected_draft or styled_draft
                styled = base.question_text
            else:
                styled = base.question_text
        return PreparedQuestion(
            draft=base, validation=validation, display_text=styled or base.question_text,
            persona=persona, fallback_used=validation.status == "FALLBACK",
            requires_revalidation=False,
        )

    async def prepare_question(
        self,
        draft: QuestionDraft,
        bundle: EvidenceBundle,
        *,
        decision: InterviewDecision | None = None,
        persona: PersonaConfig | None = None,
        candidate_stack: Iterable[str] = (),
        expertise_technologies: Iterable[str] | None = None,
        previous_answer: str | None = None,
        provider: AIInterviewProvider | None = None,
        model_config: AIModelConfig | None = None,
        request_id: str | None = None,
        model_id: str | None = None,
        timeout: float = 12.0,
    ) -> PreparedQuestion:
        persona = persona or PersonaConfig()
        if provider is None:
            return self.prepare_question_deterministic(
                draft, bundle, decision=decision, persona=persona,
                candidate_stack=candidate_stack,
                expertise_technologies=expertise_technologies,
                previous_answer=previous_answer)
        validation = await self.grounding.validate_with_llm(
            draft, bundle, provider=provider, model_config=model_config,
            decision=decision, persona=persona, candidate_stack=candidate_stack,
            expertise_technologies=expertise_technologies,
            request_id=request_id, model_id=model_id, timeout=timeout)
        base = self._base_draft(draft, validation)
        if base is None:
            return PreparedQuestion(
                draft=draft, validation=validation, display_text="",
                persona=persona,
                fallback_used=validation.status == "FALLBACK",
                requires_revalidation=False,
            )
        allowed_claims = base.factual_claims
        style = await self.personas.render_with_llm(
            base, persona, provider=provider, model_config=model_config,
            previous_answer=previous_answer, allowed_claims=allowed_claims,
            evidence_summary=[ref.for_prompt() for ref in validation.resolved_refs[:8]],
            request_id=request_id, model_id=model_id, timeout=timeout)
        styled_draft = base.model_copy(update={"question_text": style.text})
        final = validation
        display = style.text
        if style.text and style.text != base.question_text:
            revalidated = self.grounding.validate_detailed(
                styled_draft, bundle, decision=decision, persona=persona,
                candidate_stack=candidate_stack,
                expertise_technologies=expertise_technologies)
            if revalidated.status in {"PASS", "REWRITE"}:
                final = revalidated
                base = revalidated.corrected_draft or styled_draft
                display = base.question_text
            else:
                display = base.question_text
        return PreparedQuestion(
            draft=base, validation=final, display_text=display or base.question_text,
            persona=persona, fallback_used=final.status == "FALLBACK",
            requires_revalidation=False,
        )

    @staticmethod
    def _base_draft(draft: QuestionDraft,
                    validation: GroundingValidation) -> QuestionDraft | None:
        if validation.status == "UNVERIFIABLE":
            return None
        if validation.status in {"REWRITE", "FALLBACK"}:
            return validation.corrected_draft
        return draft

    # ------------------------------------------------------------------ answers
    def evaluate_answer(
        self,
        question: QuestionDraft,
        candidate_answer: str,
        bundle: EvidenceBundle,
        *,
        answer_analysis: AnswerAnalysis | None = None,
        turn_id: int | None = None,
    ) -> TechnicalEvaluation:
        return self.technical.evaluate(
            question, candidate_answer, bundle,
            answer_analysis=answer_analysis, turn_id=turn_id)

    async def evaluate_answer_with_llm(
        self,
        question: QuestionDraft,
        candidate_answer: str,
        bundle: EvidenceBundle,
        *,
        provider: AIInterviewProvider | None = None,
        model_config: AIModelConfig | None = None,
        answer_analysis: AnswerAnalysis | None = None,
        turn_id: int | None = None,
        request_id: str | None = None,
        model_id: str | None = None,
        timeout: float = 12.0,
    ) -> TechnicalEvaluation:
        return await self.technical.evaluate_with_llm(
            question, candidate_answer, bundle, provider=provider,
            model_config=model_config, answer_analysis=answer_analysis,
            turn_id=turn_id, request_id=request_id, model_id=model_id, timeout=timeout)

    def evaluate_project(self, question: QuestionDraft, candidate_answer: str, *,
                         answer_analysis: AnswerAnalysis | None = None,
                         turn_id: int | None = None) -> ProjectEvaluation:
        return self.project.evaluate(
            question, candidate_answer, answer_analysis=answer_analysis, turn_id=turn_id)

    def evaluate_session(
        self,
        session: InterviewSession,
        bundle: EvidenceBundle,
        *,
        technical_evaluations: dict[int, TechnicalEvaluation] | None = None,
    ) -> InterviewReport:
        return self.evaluator.evaluate(
            session, bundle, technical_evaluations=technical_evaluations)

    def render_text_review(self, report: InterviewReport) -> str:
        return self.evaluator.render_text_review(report)
