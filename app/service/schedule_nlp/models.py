"""Data contract for deterministic schedule extraction."""
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Literal, Protocol

Status = Literal["success", "ambiguous", "rejected", "incomplete", "unsupported"]
EntityType = Literal["time", "location", "title"]


@dataclass(frozen=True)
class Config:
    default_duration: timedelta = timedelta(hours=1)
    clock_policy: Literal["strict", "am", "pm"] = "strict"
    allow_noon_rollover: bool = True
    place_threshold: int = 5
    place_min_gap: int = 2
    weights: dict[str, int] = field(default_factory=lambda: {
        "exact_dictionary": 5, "partial_dictionary": 2, "introducer": 3,
        "structure": 4, "event_boundary": 3, "clause_boundary": 1,
        "complete": 3, "external_hint": 1, "weak_structure": -2,
    })

    workday_start: time = time(8)
    workday_end: time = time(18)

    def __post_init__(self):
        if not timedelta(0) < self.default_duration <= timedelta(days=31):
            raise ValueError("default_duration must be positive and at most 31 days")
        if self.clock_policy not in {"strict", "am", "pm"}:
            raise ValueError("unsupported clock policy")


@dataclass(frozen=True)
class Span:
    start: int
    end: int

    def overlaps(self, other: "Span") -> bool:
        return self.start < other.end and other.start < self.end

    def contains(self, other: "Span") -> bool:
        return self.start <= other.start and other.end <= self.end


@dataclass(frozen=True)
class EntityHint:
    entity_type: EntityType
    span: Span
    source: str


class EntityExtractor(Protocol):
    """Produce entity span hints in normalized text, independently of semantics."""

    def extract(self, text: str, reference_time: datetime) -> tuple[EntityHint, ...]: ...


@dataclass(frozen=True)
class Candidate:
    entity_type: EntityType
    raw_text: str
    start_offset: int
    end_offset: int
    normalized_value: str
    sources: tuple[str, ...]
    features: tuple[str, ...] = ()
    score: int = 0
    evidence: tuple[str, ...] = ()
    rejected: bool = False
    reject_reason: str | None = None


@dataclass(frozen=True)
class Correction:
    start_offset: int
    end_offset: int
    original: str
    replacement: str
    reason: str


@dataclass(frozen=True)
class Schedule:
    title: str
    location: str | None
    start_time: datetime
    end_time: datetime
    all_day: bool
    end_inferred: bool = False


@dataclass(frozen=True)
class Issue:
    code: str
    message: str


@dataclass(frozen=True)
class Result:
    status: Status
    original_text: str
    data: Schedule | None = None
    entities: tuple[Candidate, ...] = ()
    candidates: tuple[Candidate, ...] = ()
    warnings: tuple[Issue, ...] = ()
    errors: tuple[Issue, ...] = ()
    corrections: tuple[Correction, ...] = ()


class ParseIssue(ValueError):
    def __init__(self, status: Status, code: str, message: str, candidates: tuple[Candidate, ...] = ()):
        super().__init__(message)
        self.status = status
        self.issue = Issue(code, message)
        self.candidates = candidates
