"""Structured output contract for resume review (PRD 3.3 v0.2)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ReviewCategory = Literal["stack", "project", "evidence", "structure", "wording"]
ReviewSeverity = Literal["high", "medium", "low"]
ReviewSource = Literal["skill", "jd", "own_experience", "plaza", "review"]
CoverageStatus = Literal["covered", "partial", "missing"]
CoverageSource = Literal["jd", "own_experience", "plaza"]


class CoverageItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    requirement: str = Field(min_length=1, max_length=300)
    status: CoverageStatus = "missing"
    source: CoverageSource = "jd"
    evidence: str = Field(default="", max_length=300)


class ReviewSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdict: str = Field(default="", max_length=600)
    highlights: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    coverage: list[CoverageItem] = Field(default_factory=list)


class ReviewSuggestion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    category: ReviewCategory = "wording"
    page: int | None = Field(default=None, ge=1)
    original: str = Field(default="", max_length=250)
    issue: str = Field(min_length=1, max_length=400)
    advice: str = Field(default="", max_length=400)
    severity: ReviewSeverity = "medium"
    source: ReviewSource = "review"
    sample_improvement: str = Field(default="", max_length=1000)


class ReviewReport(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    schema_name: Literal["ReviewReport.v1"] = Field(
        default="ReviewReport.v1", alias="schema", serialization_alias="schema")
    summary: ReviewSummary = Field(default_factory=ReviewSummary)
    suggestions: list[ReviewSuggestion] = Field(default_factory=list)
