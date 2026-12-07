"""Storage boundary for derived interview analysis (B1)."""

from abc import ABC, abstractmethod

from app.model.interview_analysis import (
    ExperienceAnalysis, ExperienceQuality, FollowUpRelation, QuestionAnalysis,
)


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

    def bulk_load(self, experience_ids: list[str]) -> dict[str, ExperienceAnalysis]:
        """Load all derived rows for several experiences without N+1 queries."""
        result: dict[str, ExperienceAnalysis] = {}
        for experience_id in experience_ids:
            quality = self.quality(experience_id)
            if not quality:
                continue
            questions = [item for item in self.questions(experience_id)
                         if item.analysis_version == quality.analysis_version]
            relations = [item for item in self.relations(experience_id)
                         if item.analysis_version == quality.analysis_version]
            result[experience_id] = ExperienceAnalysis(
                quality=quality, questions=questions, relations=relations)
        return result
