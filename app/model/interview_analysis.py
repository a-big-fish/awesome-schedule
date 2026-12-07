"""Derived offline analysis for interview experiences (task B1)."""

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field


AnalysisStatus = Literal["ANALYZED", "FAILED", "SKIPPED"]
EvidenceLevel = Literal["EXPLICIT", "INFERRED", "RELATED", "UNKNOWN"]
SequenceQuality = Literal["ordered", "partially_ordered", "unordered", "unknown"]
Completeness = Literal["complete", "partial", "sparse", "unknown"]
InferredCategory = Literal["fundamentals", "project", "algorithm", "reverse", "behavioral", "other"]
AssessmentIntent = Literal[
    "basic_concept", "usage", "mechanism", "source_detail", "technology_choice",
    "architecture", "project_authenticity", "error_handling", "performance",
    "result_validation", "other",
]


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class QuestionAnalysis(BaseModel):
    model_config = ConfigDict(extra="ignore")

    experience_id: str
    question_id: str
    original_category: str
    inferred_category: InferredCategory
    domain: str
    technology: str
    topic: str
    subtopic: str | None = None
    technical_depth: int = Field(ge=1, le=5)
    assessment_intent: AssessmentIntent
    analysis_status: AnalysisStatus = "ANALYZED"
    analysis_version: str = "b1-v1"
    content_hash: str
    updated_at: datetime = Field(default_factory=_now)


class FollowUpRelation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    relation_id: str
    experience_id: str
    parent_question_id: str
    child_question_id: str
    evidence_level: EvidenceLevel
    evidence_refs: list[str] = Field(default_factory=list)
    relation_type: str
    depth_gain: int = 0
    review_status: Literal["pending", "approved", "rejected"] = "pending"
    analysis_version: str = "b1-v1"
    content_hash: str
    updated_at: datetime = Field(default_factory=_now)


class ExperienceQuality(BaseModel):
    model_config = ConfigDict(extra="ignore")

    experience_id: str
    sequence_quality: SequenceQuality
    completeness: Completeness
    duplicate_group_id: str
    analysis_status: AnalysisStatus = "ANALYZED"
    analysis_version: str = "b1-v1"
    question_count: int = 0
    answer_count: int = 0
    explicit_relation_count: int = 0
    inferred_relation_count: int = 0
    related_relation_count: int = 0
    unresolved_adjacent_count: int = 0
    reasons: list[str] = Field(default_factory=list)
    content_hash: str
    updated_at: datetime = Field(default_factory=_now)


class ExperienceAnalysis(BaseModel):
    quality: ExperienceQuality
    questions: list[QuestionAnalysis] = Field(default_factory=list)
    relations: list[FollowUpRelation] = Field(default_factory=list)
