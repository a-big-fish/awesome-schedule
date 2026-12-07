"""Task C2 models: persona presets, evidence, grounding and structured evaluation.

C2 consumes the C1 contracts in ``app.model.interview_engine`` and BaguCard
verification states. It does not persist or modify C1 session state.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from app.model.bagu_card import BaguCard
from app.model.interview_engine import (
    AnswerAnalysis, CandidateClaim, DecisionAction, InterviewDecision, PersonaConfig,
    ProjectRef, QuestionDraft, TurnRecord, ValidationResult,
)


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


EvidenceSourceType = Literal[
    "RESUME", "CANDIDATE_MESSAGE", "COMPANY_PROFILE", "EXPERIENCE",
    "VERIFIED_QUESTION_CARD", "VERIFIED_TECHNICAL_EVIDENCE", "HYPOTHETICAL",
]
IssueSeverity = Literal["fatal", "rewrite", "warning"]
GroundingStatus = Literal["PASS", "REWRITE", "FALLBACK", "UNVERIFIABLE"]
EvaluationVerdict = Literal[
    "CORRECT", "PARTIALLY_CORRECT", "INCORRECT", "INSUFFICIENT",
    "UNVERIFIABLE", "NOT_APPLICABLE",
]
PersonaPresetId = Literal["warm", "robotic", "mismatched"]
CompetencyStatus = Literal["observed", "insufficient_samples", "not_observed"]
CompetencyLevel = Literal["strong", "adequate", "weak", "unknown"]


class EvidenceRef(BaseModel):
    """One grounded source used by the interviewer.

    ``source_type`` decides what the evidence is allowed to prove:
    resume/candidate claims prove self-reported facts, profiles/experiences prove
    interview direction only, verified cards/technical evidence prove technical
    content, and hypothetical evidence only supports explicitly hypothetical text.
    """

    model_config = ConfigDict(extra="ignore")

    source_type: EvidenceSourceType
    source_id: str
    source_version: str = ""
    anchor: str = ""
    supporting_text: str = ""

    @property
    def ref_id(self) -> str:
        return f"{self.source_type}:{self.source_id}"

    def for_prompt(self) -> dict:
        return {
            "source_type": self.source_type,
            "source_id": self.source_id,
            "source_version": self.source_version,
            "anchor": self.anchor,
            "supporting_text": self.supporting_text[:300],
        }


class CompanyEvidence(BaseModel):
    """Compact evidence projected from a B2 CompanyProfile."""

    model_config = ConfigDict(extra="ignore")

    company_id: str
    company_name: str = ""
    profile_scope: str = ""
    confidence_level: str = "insufficient"
    sample_count: int = 0
    analysis_coverage: float = 0.0
    preferred_topics: list[dict] = Field(default_factory=list)
    source_experience_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def topic_support(self, topic: str) -> int:
        needle = topic.strip().casefold()
        for item in self.preferred_topics:
            technology = str(item.get("technology") or "").strip().casefold()
            if technology == needle:
                return int(item.get("independent_experience_count") or 0)
        return 0

    @property
    def is_target_company_scope(self) -> bool:
        return bool(self.profile_scope) and (
            self.profile_scope.startswith("company_")
            or self.profile_scope == "company_all"
        )

    @property
    def is_strong(self) -> bool:
        return (self.is_target_company_scope and self.sample_count >= 3
                and self.confidence_level not in {"insufficient", "weak"})

    def support_ref(self, topic: str) -> EvidenceRef:
        return EvidenceRef(
            source_type="COMPANY_PROFILE",
            source_id=self.company_id,
            source_version=self.profile_scope,
            anchor=topic,
            supporting_text=f"{topic} independent_experience_count="
                            f"{self.topic_support(topic)} sample_count={self.sample_count}",
        )


class ExperienceEvidence(BaseModel):
    """An interview experience used to prove a direction, never a technical answer."""

    model_config = ConfigDict(extra="ignore")

    experience_id: str
    company: str = ""
    position: str = ""
    round: str = ""
    questions: list[str] = Field(default_factory=list)
    source: str = "plaza"

    def support_ref(self, question: str = "") -> EvidenceRef:
        return EvidenceRef(
            source_type="EXPERIENCE",
            source_id=self.experience_id,
            anchor=question[:80],
            supporting_text="；".join(self.questions[:3])[:300],
        )


class VerifiedTechnicalEvidence(BaseModel):
    """A verified technical fact with version and (optionally) known wrong phrasings."""

    model_config = ConfigDict(extra="ignore")

    evidence_id: str
    technology: str = ""
    topic: str = ""
    claim: str
    technical_version: str | None = None
    supporting_text: str = ""
    source_id: str = ""
    source_version: str = ""
    verification_status: Literal["VERIFIED", "DRAFT", "CONFLICTED"] = "VERIFIED"
    source_kind: Literal[
        "official_docs", "source_code", "rfc", "textbook", "article", "community",
    ] = "official_docs"
    url: str = ""
    common_incorrect_phrasings: list[str] = Field(default_factory=list)

    def support_ref(self) -> EvidenceRef:
        return EvidenceRef(
            source_type="VERIFIED_TECHNICAL_EVIDENCE",
            source_id=self.evidence_id,
            source_version=self.technical_version or self.source_version,
            anchor=self.topic or self.technology,
            supporting_text=(self.claim or self.supporting_text)[:500],
        )


class EvidenceBundle(BaseModel):
    """Prompt-safe evidence available to one interview turn."""

    model_config = ConfigDict(extra="ignore")

    resume_pages: dict[int, str] = Field(default_factory=dict)
    resume_version: str = ""
    candidate_claims: list[CandidateClaim] = Field(default_factory=list)
    projects: list[ProjectRef] = Field(default_factory=list)
    company_profiles: list[CompanyEvidence] = Field(default_factory=list)
    experiences: list[ExperienceEvidence] = Field(default_factory=list)
    question_cards: list[BaguCard] = Field(default_factory=list)
    technical_evidence: list[VerifiedTechnicalEvidence] = Field(default_factory=list)
    candidate_stack: list[str] = Field(default_factory=list)
    hypothetical_notes: list[str] = Field(default_factory=list)
    refs: dict[str, EvidenceRef] = Field(default_factory=dict)

    def resume_text(self, page: int | None = None) -> str:
        if page is not None:
            return (self.resume_pages.get(page)
                    or self.resume_pages.get(str(page))  # type: ignore[call-overload]
                    or "")
        def _key(value):
            try:
                return int(value)
            except (TypeError, ValueError):
                return 0
        return "\n".join(self.resume_pages[key] for key in sorted(self.resume_pages, key=_key))

    def candidate_text(self) -> str:
        return "\n".join(claim.text + "\n" + claim.quote for claim in self.candidate_claims)

    def candidate_known_text(self) -> str:
        projects = "\n".join(
            f"{project.name}\n{project.evidence}" for project in self.projects)
        return "\n".join(filter(None, [self.resume_text(), self.candidate_text(), projects]))

    def candidate_technologies(self) -> set[str]:
        import re

        from app.service.bagu_taxonomy import TECHNOLOGY_ALIASES, detect_technology

        text = self.candidate_known_text().casefold()
        technologies = {item.casefold() for item in self.candidate_stack if item.strip()}
        for alias, canonical in TECHNOLOGY_ALIASES.items():
            if not re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", text):
                continue
            # A negated mention ("未使用 Kafka") is not candidate experience.
            negative = re.compile(
                rf"(?:未|没有|没|不)[^。；;\n]{{0,8}}{re.escape(alias)}|"
                rf"{re.escape(alias)}[^。；;\n]{{0,8}}(?:未|没有|没|不)")
            if negative.search(text):
                continue
            technologies.add(detect_technology(alias, None)[1])
        return {item for item in technologies if item}

    def find_card(self, card_id: str | None) -> BaguCard | None:
        if not card_id:
            return None
        return next((card for card in self.question_cards if card.card_id == card_id), None)

    def find_technical_evidence(self, evidence_id: str) -> VerifiedTechnicalEvidence | None:
        return next((item for item in self.technical_evidence
                     if item.evidence_id == evidence_id), None)

    def find_company(self, company_id: str) -> CompanyEvidence | None:
        return next((item for item in self.company_profiles
                     if item.company_id == company_id), None)

    def find_experience(self, experience_id: str) -> ExperienceEvidence | None:
        return next((item for item in self.experiences
                     if item.experience_id == experience_id), None)

    def find_claim(self, claim_id: str) -> CandidateClaim | None:
        return next((claim for claim in self.candidate_claims
                     if claim.claim_id == claim_id), None)

    def index(self) -> dict[str, EvidenceRef]:
        refs = dict(self.refs)
        for claim in self.candidate_claims:
            ref = EvidenceRef(source_type="CANDIDATE_MESSAGE", source_id=claim.claim_id,
                              anchor="", supporting_text=claim.quote[:300])
            refs.setdefault(ref.ref_id, ref)
        for card in self.question_cards:
            ref = EvidenceRef(source_type="VERIFIED_QUESTION_CARD", source_id=card.card_id,
                              source_version=card.technical_version or card.processing_version,
                              anchor=card.topic, supporting_text=card.question[:300])
            refs.setdefault(ref.ref_id, ref)
        for evidence in self.technical_evidence:
            refs.setdefault(evidence.support_ref().ref_id, evidence.support_ref())
        for company in self.company_profiles:
            refs.setdefault(f"COMPANY_PROFILE:{company.company_id}", company.support_ref(""))
        for experience in self.experiences:
            refs.setdefault(f"EXPERIENCE:{experience.experience_id}",
                            experience.support_ref(""))
        for project in self.projects:
            ref = EvidenceRef(source_type="RESUME", source_id=project.source_ref or project.name,
                              anchor=project.name[:80],
                              supporting_text=(project.evidence or project.name)[:300])
            refs.setdefault(ref.ref_id, ref)
        return refs


class ResolvedEvidence(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ref: EvidenceRef
    exists: bool = False
    anchor_ok: bool = False
    supporting_text_ok: bool = False
    technical_ok: bool = False
    directional_ok: bool = False
    self_reported_ok: bool = False
    hypothetical_ok: bool = False
    source_version: str = ""
    notes: list[str] = Field(default_factory=list)


class GroundingIssue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str
    severity: IssueSeverity = "fatal"
    message: str = ""
    claim: str = ""
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)

    def as_text(self) -> str:
        suffix = f":{self.claim}" if self.claim else ""
        return f"{self.code}{suffix}"


class GroundingValidation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    result: ValidationResult
    issues: list[GroundingIssue] = Field(default_factory=list)
    resolved_refs: list[EvidenceRef] = Field(default_factory=list)
    corrected_draft: QuestionDraft | None = None
    llm_used: bool = False
    rewrite_count: int = 0

    @property
    def status(self) -> GroundingStatus:
        return self.result.status

    @property
    def codes(self) -> set[str]:
        return {issue.code for issue in self.issues}


class PersonaPolicy(BaseModel):
    model_config = ConfigDict(extra="ignore")

    allow_hint: bool = True
    max_hints_per_topic: int = 1
    allowed_actions: list[DecisionAction] = Field(default_factory=list)
    preferred_intents: list[str] = Field(default_factory=list)
    avoided_intents_for_alien_tech: list[str] = Field(default_factory=list)
    max_alien_tech_depth: int = 3
    small_talk_allowed: bool = False
    style_instruction: str = ""


class PersonaPreset(BaseModel):
    model_config = ConfigDict(extra="ignore")

    preset_id: PersonaPresetId
    name: str
    description: str
    config: PersonaConfig
    policy: PersonaPolicy


class PersonaDecisionAdjustment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    decision: InterviewDecision
    applied: bool = False
    issues: list[str] = Field(default_factory=list)


class StyleResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str
    used_llm: bool = False
    fallback_used: bool = False
    revalidated: bool = False
    issues: list[str] = Field(default_factory=list)


class TechnicalEvaluation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    turn_id: int | None = None
    verdict: EvaluationVerdict
    card_id: str | None = None
    card_status: str | None = None
    covered_points: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    incorrect_claims: list[str] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    version_checked: bool = False
    notes: list[str] = Field(default_factory=list)
    reason: str = ""
    llm_used: bool = False
    counts_toward_correctness: bool = False
    verification_eligible: bool = False

    def to_answer_verdict(self) -> str:
        if self.verdict == "CORRECT":
            return "correct"
        if self.verdict == "PARTIALLY_CORRECT":
            return "partial"
        if self.verdict == "INCORRECT":
            return "incorrect"
        return "unverifiable"

    def to_turn_payload(self) -> dict:
        return self.model_dump(mode="json")


class ProjectEvaluation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    turn_id: int | None = None
    answered_question: bool = False
    responsibilities_clear: bool = False
    design_rationale: bool = False
    implementation_detail: bool = False
    edge_cases: bool = False
    result_validation: bool = False
    contradictions: list[str] = Field(default_factory=list)
    specificity_level: Literal["high", "medium", "low", "insufficient"] = "insufficient"
    authenticity_assessment: Literal[
        "specific_and_consistent", "partially_specific", "insufficient_evidence",
        "contradictory",
    ] = "insufficient_evidence"
    authenticity_confirmed: bool = False
    external_verification: Literal["not_available"] = "not_available"
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    def dimension_count(self) -> int:
        return sum(1 for value in (
            self.responsibilities_clear, self.design_rationale,
            self.implementation_detail, self.edge_cases, self.result_validation,
        ) if value)


class TechnicalSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    technical_questions: int = 0
    correct: int = 0
    partially_correct: int = 0
    incorrect: int = 0
    insufficient: int = 0
    unverifiable: int = 0
    not_applicable: int = 0
    valid_correctness_denominator: int = 0
    correctness_rate: float | None = None
    verification_coverage: float = 0.0
    denominator_policy: str = (
        "correctness denominator = CORRECT + PARTIALLY_CORRECT + INCORRECT; "
        "INSUFFICIENT affects completeness, UNVERIFIABLE is excluded"
    )


class CategoryRatio(BaseModel):
    model_config = ConfigDict(extra="ignore")

    fundamentals: int = 0
    project: int = 0
    algorithm: int = 0
    behavioral: int = 0
    reverse: int = 0
    other: int = 0
    actual_fundamentals_share: float | None = None
    note: str = (
        "Observed actual ratio only; the 3:7 target is a later Planner policy, "
        "not inferred from this interview."
    )


class FollowUpSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    main_questions: int = 0
    follow_up_questions: int = 0
    max_observed_depth: int = 0
    rounds: list[str] = Field(default_factory=list)
    by_action: dict[str, int] = Field(default_factory=dict)


class CompetencyEvaluation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    competency: str
    label: str
    status: CompetencyStatus = "insufficient_samples"
    level: CompetencyLevel | None = None
    sample_turn_ids: list[int] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)


class ProjectSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    project_turns: int = 0
    answered: int = 0
    responsibilities_clear: int = 0
    design_rationale: int = 0
    implementation_detail: int = 0
    edge_cases: int = 0
    result_validation: int = 0
    contradictions: int = 0
    authenticity_counts: dict[str, int] = Field(default_factory=dict)
    note: str = (
        "项目真实性仅依据候选人自述的一致性、具体性和可验证程度评价；"
        "没有外部证据时不做真伪确认，缺少细节不被当成造假。"
    )


class WeakKnowledgePoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    topic: str
    turn_ids: list[int] = Field(default_factory=list)
    verdict: EvaluationVerdict
    reason: str = ""
    hint_used: bool = False
    independent_mastery: bool = True
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class UnverifiableItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    turn_id: int
    topic: str = ""
    question: str = ""
    reason: str = ""
    card_status: str | None = None


class HintUsage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    turn_id: int
    question: str = ""
    hint_used: bool = False
    treated_as_independent_mastery: bool = False
    note: str = "提示后的回答不作为独立掌握证据。"


class PracticeSuggestion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    topic: str
    reason: str
    priority: Literal["high", "medium", "low"] = "medium"
    turn_ids: list[int] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class InterviewReport(BaseModel):
    model_config = ConfigDict(extra="ignore")

    session_id: str
    report_version: str = "c2-interview-report-v1"
    generated_at: datetime = Field(default_factory=_now)
    summary: str = ""
    text_review: str = ""
    actual_question_count: int = 0
    category_ratio: CategoryRatio = Field(default_factory=CategoryRatio)
    assessed_topics: list[str] = Field(default_factory=list)
    assessed_technologies: list[str] = Field(default_factory=list)
    assessed_intents: dict[str, int] = Field(default_factory=dict)
    follow_up: FollowUpSummary = Field(default_factory=FollowUpSummary)
    technical: TechnicalSummary = Field(default_factory=TechnicalSummary)
    competencies: list[CompetencyEvaluation] = Field(default_factory=list)
    project_summary: ProjectSummary = Field(default_factory=ProjectSummary)
    weak_points: list[WeakKnowledgePoint] = Field(default_factory=list)
    insufficient_items: list[WeakKnowledgePoint] = Field(default_factory=list)
    unverifiable_items: list[UnverifiableItem] = Field(default_factory=list)
    hint_usage: list[HintUsage] = Field(default_factory=list)
    practice_suggestions: list[PracticeSuggestion] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_turn_ids: list[int] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class PreparedQuestion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    draft: QuestionDraft
    validation: GroundingValidation
    display_text: str = ""
    persona: PersonaConfig = Field(default_factory=PersonaConfig)
    fallback_used: bool = False
    requires_revalidation: bool = False


class TechnicalAnswerInput(BaseModel):
    """Convenience contract for C1/D when calling the evaluator."""

    model_config = ConfigDict(extra="ignore")

    question: QuestionDraft
    candidate_answer: str
    answer_analysis: AnswerAnalysis | None = None
    turn_id: int | None = None


class TurnEvaluationBundle(BaseModel):
    model_config = ConfigDict(extra="ignore")

    turn: TurnRecord
    technical: TechnicalEvaluation | None = None
    project: ProjectEvaluation | None = None
