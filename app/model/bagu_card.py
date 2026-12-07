"""Standard 八股 Q&A cards and their verification evidence."""

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field


VerificationStatus = Literal["RAW", "DRAFT", "VERIFIED", "CONFLICTED", "REJECTED"]
Difficulty = Literal["easy", "medium", "hard"]
EvidenceKind = Literal["official_docs", "source_code", "rfc", "textbook", "article", "community"]
EvidenceSupport = Literal["supports", "partial", "contradicts"]


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class BaguSourceRef(BaseModel):
    model_config = ConfigDict(extra="ignore")

    file: str
    section: str | None = None
    page: int | None = None
    char_start: int = Field(ge=0)
    char_end: int = Field(ge=0)


class BaguEvidence(BaseModel):
    model_config = ConfigDict(extra="ignore")

    evidence_id: str
    point_id: str
    url: str
    title: str = ""
    snippet: str
    source_type: EvidenceKind = "article"
    technical_version: str | None = None
    supports: EvidenceSupport = "supports"
    retrieved_at: datetime = Field(default_factory=_now)


class BaguAnswerPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")

    point_id: str
    text: str = Field(min_length=1, max_length=2000)
    required: bool = True
    evidence: list[BaguEvidence] = Field(default_factory=list)
    status: Literal["unverified", "supported", "conflicted"] = "unverified"


class BaguCard(BaseModel):
    model_config = ConfigDict(extra="ignore")

    card_id: str
    question: str = Field(min_length=1, max_length=500)
    original_question: str = Field(min_length=1, max_length=1000)
    category: str = "fundamentals"
    domain: str
    technology: str
    topic: str
    subtopic: str | None = None
    difficulty: Difficulty = "medium"
    technical_depth: int = Field(ge=1, le=5)
    reference_answer: str = ""
    answer_points: list[BaguAnswerPoint] = Field(default_factory=list)
    accepted_alternatives: list[str] = Field(default_factory=list)
    common_mistakes: list[str] = Field(default_factory=list)
    follow_up_topics: list[str] = Field(default_factory=list)
    technical_version: str | None = None
    source_refs: list[BaguSourceRef] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = "RAW"
    processing_version: str = "bagu-v1"
    content_hash: str
    manual_edited: bool = False
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class BaguReviewRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    review_id: str
    card_id: str
    from_status: str
    to_status: str
    reason: str = ""
    actor: str = "system"
    created_at: datetime = Field(default_factory=_now)
