"""Storage boundary for derived interview analysis (B1)."""

from abc import ABC, abstractmethod

from app.model.interview_analysis import ExperienceAnalysis, ExperienceQuality, FollowUpRelation, QuestionAnalysis


class BaseInterviewAnalysisMapper(ABC):
    @abstractmethod
    def ensure_schema(self) -> None: ...

    @abstractmethod
    def upsert(self, analysis: ExperienceAnalysis) -> None: ...

    @abstractmethod
    def quality(self, experience_id: str) -> ExperienceQuality | None: ...

    @abstractmethod
    def questions(self, experience_id: str) -> list[QuestionAnalysis]: ...

    @abstractmethod
    def relations(self, experience_id: str, *, evidence_level: str | None = None) -> list[FollowUpRelation]: ...

    @abstractmethod
    def query_questions(self, *, technology: str | None = None, category: str | None = None,
                        experience_id: str | None = None, limit: int = 100) -> list[QuestionAnalysis]: ...

    @abstractmethod
    def review_relation(self, relation_id: str, status: str, reason: str = "") -> FollowUpRelation | None: ...

    @abstractmethod
    def stats(self) -> dict: ...

    @abstractmethod
    def all_qualities(self, limit: int = 1000) -> list[ExperienceQuality]: ...
