"""Company interview profile domain models (task B2).

The profile is a deterministic aggregate over public interview experiences. It is
separate from the B1 derived-analysis models in ``app.model.interview_analysis``:
B2 consumes those models and never re-implements their classification.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from app.model.interview_analysis import AssessmentIntent


CompanyAliasType = Literal[
    "full_name", "abbreviation", "english", "historical", "brand",
    "recruiting_entity", "annotation", "observed",
]
CompanyAliasStatus = Literal["confirmed", "pending", "rejected"]
CompanyStatus = Literal["confirmed", "pending", "archived"]
MergePolicy = Literal["same_company", "separate_entity"]
ProfileScope = Literal[
    "company_role_round",
    "company_same_role",
    "company_round",
    "company_all",
    "cross_company_same_role",
    "cross_company_all",
    "generic_fundamentals",
]
ConfidenceLevel = Literal["insufficient", "weak", "preliminary", "moderate", "stable"]
MatchType = Literal[
    "exact", "normalized", "annotation", "suffix", "pending", "unresolved",
]


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class CompanyAlias(BaseModel):
    """One observed or curated name for a canonical company."""

    model_config = ConfigDict(extra="ignore")

    value: str
    normalized: str
    alias_type: CompanyAliasType = "abbreviation"
    status: CompanyAliasStatus = "pending"
    merge_policy: MergePolicy = "same_company"
    source: str = "manual"
    note: str | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class CompanyEntity(BaseModel):
    """Canonical company and its auditable alias mapping.

    ``parent_company_id`` and ``merge_policy`` express brand / recruiting-entity
    relationships without forcing subsidiaries or business groups into one profile.
    """

    model_config = ConfigDict(extra="ignore")

    company_id: str
    canonical_name: str
    aliases: list[CompanyAlias] = Field(default_factory=list)
    status: CompanyStatus = "confirmed"
    merge_policy: MergePolicy = "same_company"
    parent_company_id: str | None = None
    brand_names: list[str] = Field(default_factory=list)
    notes: str | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class CompanyMatch(BaseModel):
    """Result of resolving one raw company string; the raw string is never changed."""

    model_config = ConfigDict(extra="ignore")

    raw_name: str
    normalized_name: str
    company_id: str
    canonical_name: str
    matched_alias: str | None = None
    match_type: MatchType = "exact"
    status: CompanyStatus = "confirmed"
    merge_policy: MergePolicy = "same_company"
    alias_type: CompanyAliasType | None = None
    department_annotation: str | None = None
    warnings: list[str] = Field(default_factory=list)


class PreferredTopic(BaseModel):
    """A technical tag supported by independent public experiences."""

    model_config = ConfigDict(extra="ignore")

    technology: str
    independent_experience_count: int = 0
    eligible_experience_count: int = 0
    question_count: int = 0
    applicable_scope: str
    confidence_level: ConfidenceLevel = "insufficient"
    depth_distribution: dict[str, int] = Field(default_factory=dict)
    source_experience_ids: list[str] = Field(default_factory=list)


class AssessmentIntentPreference(BaseModel):
    """An observed assessment intent, counted by independent experiences."""

    model_config = ConfigDict(extra="ignore")

    assessment_intent: AssessmentIntent | str
    label: str = ""
    independent_experience_count: int = 0
    eligible_experience_count: int = 0
    question_count: int = 0
    applicable_scope: str
    confidence_level: ConfidenceLevel = "insufficient"
    source_experience_ids: list[str] = Field(default_factory=list)


class FollowUpPattern(BaseModel):
    """An observed technical follow-up path.

    ``supporting_experience_count`` is the primary weight. ``occurrence_count``
    counts raw relation occurrences and is never treated as company-wide behaviour.
    """

    model_config = ConfigDict(extra="ignore")

    path: list[str]
    relation_type: str = "mixed"
    supporting_experience_count: int = 0
    eligible_experience_count: int = 0
    explicit_evidence_count: int = 0
    inferred_evidence_count: int = 0
    approved_evidence_count: int = 0
    pending_evidence_count: int = 0
    occurrence_count: int = 0
    depth_gain_distribution: dict[str, int] = Field(default_factory=dict)
    applicable_scope: str
    confidence_level: ConfidenceLevel = "insufficient"
    source_experience_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class FollowUpFocus(BaseModel):
    """Follow-up concentration on one parent technical topic."""

    model_config = ConfigDict(extra="ignore")

    technology: str
    supporting_experience_count: int = 0
    eligible_experience_count: int = 0
    explicit_evidence_count: int = 0
    inferred_evidence_count: int = 0
    average_depth_gain: float | None = None
    applicable_scope: str
    confidence_level: ConfidenceLevel = "insufficient"
    source_experience_ids: list[str] = Field(default_factory=list)


class CompanyProfile(BaseModel):
    """Logical DTO consumed by the later Interview Planner.

    Every statistic is computed from public experiences. ``profile_scope`` and
    ``scope_note`` make degraded profiles explicit so a cross-company or generic
    aggregate is never presented as the target company's verified preference.
    """

    model_config = ConfigDict(extra="ignore")

    company_id: str
    company_name: str
    role_scope: str = "all"
    round_scope: str = "all"
    recruitment_scope: str = "all"
    department_scope: str | None = None
    sample_count: int = 0
    analysis_coverage: float = 0.0
    profile_scope: ProfileScope
    confidence_level: ConfidenceLevel = "insufficient"
    preferred_topics: list[PreferredTopic] = Field(default_factory=list)
    preferred_assessment_intents: list[AssessmentIntentPreference] = Field(default_factory=list)
    observed_follow_up_patterns: list[FollowUpPattern] = Field(default_factory=list)
    representative_question_ids: list[str] = Field(default_factory=list)
    source_experience_ids: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=_now)
    profile_version: str

    # Auditable context beyond the minimum contract.
    requested_scope: ProfileScope | None = None
    requested_scope_sample_count: int = 0
    requested_scope_analyzed_count: int = 0
    company_alias: str | None = None
    match_status: CompanyStatus = "confirmed"
    role_family: str = "all"
    round_family: str = "all"
    analysis_source: str = "none"
    analysis_versions: list[str] = Field(default_factory=list)
    analyzed_experience_count: int = 0
    unanalyzed_experience_count: int = 0
    domain_coverage_count: int = 0
    technical_depth_distribution: dict[str, int] = Field(default_factory=dict)
    time_distribution: dict[str, int] = Field(default_factory=dict)
    recruitment_type_distribution: dict[str, int] = Field(default_factory=dict)
    latest_experience_at: datetime | None = None
    follow_up_focus: list[FollowUpFocus] = Field(default_factory=list)
    excluded_duplicate_experience_ids: list[str] = Field(default_factory=list)
    unresolved_follow_up_relation_count: int = 0
    warnings: list[str] = Field(default_factory=list)
    scope_note: str = ""
    requires_resume_context: bool = False
    degraded_from: ProfileScope | None = None
    confidence_basis: list[str] = Field(default_factory=list)


class ProfileSnapshot(BaseModel):
    """Persisted profile plus the fingerprint it was built from."""

    model_config = ConfigDict(extra="ignore")

    profile_key: str
    company_id: str
    role_family: str
    round_family: str
    department: str | None = None
    profile_scope: ProfileScope
    profile_version: str
    source_fingerprint: str
    generated_at: datetime
    profile: CompanyProfile


class ProfileRefreshReport(BaseModel):
    """Result of an explicit incremental or full refresh."""

    model_config = ConfigDict(extra="ignore")

    profile_version: str
    generated_at: datetime = Field(default_factory=_now)
    checked_companies: int = 0
    rebuilt_companies: int = 0
    skipped_companies: int = 0
    deleted_snapshots: int = 0
    failed_companies: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    duration_ms: float = 0.0
