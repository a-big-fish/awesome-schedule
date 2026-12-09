"""Strategy-driven mock interview core contracts (task C1)."""

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator


InterviewPhase = Literal["INITIALIZING", "INTERVIEWING", "FINISHED", "REVIEWED"]
DecisionAction = Literal[
    "ASK_NEW", "FOLLOW_UP", "PROBE", "CLARIFY", "CHALLENGE",
    "GIVE_HINT", "SWITCH_TOPIC", "END_INTERVIEW",
]
Category = Literal["fundamentals", "project", "algorithm", "reverse", "behavioral", "other"]
AssessmentIntent = Literal[
    "basic_concept", "usage", "mechanism", "source_detail", "technology_choice",
    "architecture", "project_authenticity", "error_handling", "performance",
    "result_validation", "other",
]
TechnicalVerdict = Literal["correct", "partial", "incorrect", "unverifiable"]
QuestionSource = Literal["resume", "agenda", "card", "follow_up", "template", "experience", "profile"]
ValidationStatus = Literal["PASS", "REWRITE", "FALLBACK", "UNVERIFIABLE"]


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class PersonaConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    communication_style: Literal["warm", "neutral", "cold"] = "neutral"
    feedback_level: Literal["high", "medium", "low"] = "medium"
    hint_policy: Literal["allowed", "limited", "none"] = "limited"
    expertise_scope: Literal["candidate_stack", "fundamentals", "mixed"] = "mixed"
    challenge_level: Literal["low", "medium", "high"] = "medium"


class InterviewSetup(BaseModel):
    model_config = ConfigDict(extra="ignore")

    company: str = ""
    role: str = ""
    round: str = ""
    focus: str = ""
    question_budget: int = Field(default=20, ge=4, le=60)
    knowledge_ratio: float = Field(default=0.3, gt=0, lt=1)
    max_followups: int = Field(default=2, ge=0, le=5)
    max_clarifications: int = Field(default=2, ge=0, le=5)
    max_turns: int | None = Field(default=None, ge=4, le=200)
    model_id: str | None = None
    persona: PersonaConfig = Field(default_factory=PersonaConfig)
    reference_experience_ids: list[str] = Field(default_factory=list)


class ProfileTopic(BaseModel):
    model_config = ConfigDict(extra="ignore")

    technology: str
    topic: str
    technical_depth: int = Field(default=2, ge=1, le=5)
    confidence: float = Field(default=0.0, ge=0, le=1)
    source_count: int = Field(default=0, ge=0)
    followup_preference: float = Field(default=0.0, ge=0, le=1)
    provenance: Literal["template", "profile", "experience"] = "template"


class ProjectRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    source_ref: str = ""
    evidence: str = ""


class InterviewSources(BaseModel):
    profile_status: Literal["unknown", "not_requested", "not_found", "loaded", "timeout", "error"] = "unknown"
    profile_scope: str = ""
    profile_sample_count: int = 0
    profile_topic_count: int = 0
    experience_status: Literal["unknown", "disabled", "not_found", "loaded", "timeout", "error"] = "unknown"
    experience_origin: Literal["", "profile", "public_plaza"] = ""
    experience_count: int = 0
    reference_question_count: int = 0


class InterviewContext(BaseModel):
    model_config = ConfigDict(extra="ignore")

    projects: list[ProjectRef] = Field(default_factory=list)
    profile_topics: list[ProfileTopic] = Field(default_factory=list)
    question_cards: list[dict] = Field(default_factory=list)
    reference_questions: list[dict] = Field(default_factory=list)
    profile_version: str = ""
    profile_confidence: float = Field(default=0.0, ge=0, le=1)
    resume_page_count: int = 0
    resume_pages: dict[int, str] = Field(default_factory=dict)
    company_id: str = ""
    company_name: str = ""
    company_confidence: str = "insufficient"
    company_sample_count: int = 0
    sources: InterviewSources = Field(default_factory=InterviewSources)

    @field_validator("resume_pages", mode="before")
    @classmethod
    def _page_keys(cls, value):
        if not isinstance(value, dict):
            return value
        return {int(key): text for key, text in value.items()}


class AgendaItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    item_id: str
    category: Category
    target_topic: str
    technology: str = ""
    target_depth: int = Field(default=2, ge=1, le=5)
    assessment_intent: AssessmentIntent = "mechanism"
    source_refs: list[str] = Field(default_factory=list)
    priority: int = 0
    planned_questions: int = 1


class InterviewAgenda(BaseModel):
    model_config = ConfigDict(extra="ignore")

    items: list[AgendaItem] = Field(default_factory=list)
    total_main_questions: int = 0
    knowledge_target: int = 0
    project_target: int = 0
    max_followups: int = 2
    max_clarifications: int = 2
    max_turns: int = 40
    end_conditions: list[str] = Field(default_factory=list)


class InterviewBudget(BaseModel):
    model_config = ConfigDict(extra="ignore")

    total_main: int = 0
    knowledge_target: int = 0
    project_target: int = 0
    main_asked: int = 0
    effective_asked: int = 0
    knowledge_asked: int = 0
    project_asked: int = 0
    follow_up_count: int = 0
    clarification_count: int = 0
    hint_count: int = 0
    turn_count: int = 0


class CandidateClaim(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: str
    text: str
    quote: str
    source_turn_id: int
    message_id: str = ""


class AnswerAnalysis(BaseModel):
    model_config = ConfigDict(extra="ignore")

    turn_id: int
    response_relevance: float = Field(default=0.5, ge=0, le=1)
    completeness: float = Field(default=0.5, ge=0, le=1)
    covered_points: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    candidate_claims: list[CandidateClaim] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    follow_up_opportunities: list[str] = Field(default_factory=list)
    suggested_action: DecisionAction | None = None
    suggested_topic: str | None = None
    suggested_depth: int | None = Field(default=None, ge=1, le=5)
    technical_verdict: TechnicalVerdict = "unverifiable"
    evidence_refs: list[str] = Field(default_factory=list)


class InterviewDecision(BaseModel):
    model_config = ConfigDict(extra="ignore")

    action: DecisionAction
    category: Category
    target_topic: str
    target_depth: int = Field(default=2, ge=1, le=5)
    assessment_intent: AssessmentIntent = "mechanism"
    source_refs: list[str] = Field(default_factory=list)
    question_card_id: str | None = None
    reason: str = ""


class QuestionDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question_text: str
    category: Category
    assessment_intent: AssessmentIntent
    target_topic: str
    target_depth: int = Field(default=2, ge=1, le=5)
    factual_claims: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    question_card_id: str | None = None
    source_type: QuestionSource = "template"


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: ValidationStatus
    issues: list[str] = Field(default_factory=list)
    corrected_question: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)


class TurnRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    turn_id: int
    question: QuestionDraft
    candidate_answer: str
    answer_analysis: AnswerAnalysis
    interview_decision: InterviewDecision
    evidence_refs: list[str] = Field(default_factory=list)
    technical_evaluation: dict | None = None
    hint_used: bool = False
    request_id: str = ""
    created_at: datetime = Field(default_factory=_now)


class InterviewSession(BaseModel):
    model_config = ConfigDict(extra="ignore")

    session_id: str
    owner_id: str
    phase: InterviewPhase = "INITIALIZING"
    current_turn: int = 0
    agenda: InterviewAgenda = Field(default_factory=InterviewAgenda)
    agenda_cursor: int = 0
    budget: InterviewBudget = Field(default_factory=InterviewBudget)
    current_topic: str = ""
    current_question: QuestionDraft | None = None
    unanswered_question: QuestionDraft | None = None
    current_decision: InterviewDecision | None = None
    follow_up_count: int = 0
    clarification_count: int = 0
    assessed_topics: list[str] = Field(default_factory=list)
    unresolved_points: list[str] = Field(default_factory=list)
    candidate_claims: list[CandidateClaim] = Field(default_factory=list)
    turn_records: list[TurnRecord] = Field(default_factory=list)
    persona_config: PersonaConfig = Field(default_factory=PersonaConfig)
    profile_version: str = ""
    context: InterviewContext = Field(default_factory=InterviewContext)
    last_committed_turn: int = 0
    last_request_id: str = ""
    asked_question_hashes: list[str] = Field(default_factory=list)
    setup: InterviewSetup = Field(default_factory=InterviewSetup)
    report: dict | None = None
    version: int = 0
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
