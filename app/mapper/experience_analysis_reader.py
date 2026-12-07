"""Read the B1 analysis contract for profile aggregation (B2).

B2 never writes B1 analysis. ``B1ExperienceAnalysisReader`` prefers persisted B1
results and falls back to B1's own deterministic ``analyze_experience`` function
for experiences that have not been persisted yet. That keeps one analysis model
and one classifier in the codebase while allowing B2 to run before B1's batch job
has populated its tables.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from app.mapper.base_interview_analysis_mapper import BaseInterviewAnalysisMapper
from app.model.interview_analysis import ExperienceAnalysis, ExperienceQuality
from app.model.interview_experience import InterviewExperience, InterviewQuestion
from app.service.interview_analysis import ANALYSIS_VERSION, analyze_experience


def empty_analysis(experience_id: str) -> ExperienceAnalysis:
    """Placeholder for an experience with no usable B1 analysis yet."""
    digest = hashlib.sha256(f"missing|{experience_id}".encode("utf-8")).hexdigest()
    return ExperienceAnalysis(
        quality=ExperienceQuality(
            experience_id=experience_id,
            sequence_quality="unknown",
            completeness="unknown",
            duplicate_group_id="",
            analysis_status="SKIPPED",
            analysis_version=ANALYSIS_VERSION,
            content_hash=digest,
            reasons=["no_analysis_available"],
        ),
        questions=[],
        relations=[],
    )


@dataclass
class AnalysisRecord:
    experience_id: str
    analysis: ExperienceAnalysis
    source: str  # b1_persisted | b1_on_the_fly | fixture


@dataclass
class AnalysisSnapshot:
    records: dict[str, AnalysisRecord] = field(default_factory=dict)
    source_counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    analysis_version: str = ANALYSIS_VERSION

    def for_experience(self, experience_id: str) -> AnalysisRecord | None:
        return self.records.get(experience_id)

    @property
    def primary_source(self) -> str:
        sources = {record.source for record in self.records.values()}
        if not sources:
            return "none"
        if len(sources) == 1:
            return next(iter(sources))
        return "mixed"


class B1ExperienceAnalysisReader:
    def __init__(self, analysis_mapper: BaseInterviewAnalysisMapper | None = None) -> None:
        self.analysis_mapper = analysis_mapper

    def revision(self) -> str:
        """Cheap bulk revision for persisted B1 analysis; empty means on-the-fly."""
        if not self.analysis_mapper:
            return "no-mapper"
        try:
            qualities = self.analysis_mapper.all_qualities(limit=100000)
        except Exception:
            return "unavailable"
        payload = sorted(
            (item.experience_id, item.analysis_version, item.content_hash,
             item.updated_at.isoformat())
            for item in qualities
        )
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()

    def _persisted_available(self) -> bool:
        if not self.analysis_mapper:
            return False
        try:
            return bool(self.analysis_mapper.all_qualities(limit=1))
        except Exception:  # B1 tables may not exist yet during parallel development.
            return False

    def load(self, experiences: list[InterviewExperience],
             questions_by_experience: dict[str, list[InterviewQuestion]]) -> AnalysisSnapshot:
        snapshot = AnalysisSnapshot()
        persisted_available = self._persisted_available()
        bulk = None
        if persisted_available and hasattr(self.analysis_mapper, "bulk_load"):
            try:
                bulk = self.analysis_mapper.bulk_load([item.id for item in experiences])
            except Exception:
                bulk = None
        for experience in experiences:
            record = None
            if bulk is not None:
                analysis = bulk.get(experience.id)
                if analysis and analysis.quality.analysis_status == "ANALYZED":
                    record = AnalysisRecord(experience_id=experience.id, analysis=analysis,
                                            source="b1_persisted")
            elif persisted_available:
                record = self._load_persisted(experience)
            if record is None:
                try:
                    record = self._analyze_on_the_fly(
                        experience, questions_by_experience.get(experience.id, []))
                except Exception:
                    record = AnalysisRecord(
                        experience_id=experience.id,
                        analysis=empty_analysis(experience.id), source="b1_failed")
            snapshot.records[experience.id] = record
        for record in snapshot.records.values():
            snapshot.source_counts[record.source] = snapshot.source_counts.get(record.source, 0) + 1
        if snapshot.source_counts.get("b1_on_the_fly"):
            snapshot.warnings.append("b1_on_the_fly_analysis_used")
        if snapshot.source_counts.get("b1_failed"):
            snapshot.warnings.append("b1_analysis_failed")
        return snapshot

    def _load_persisted(self, experience: InterviewExperience) -> AnalysisRecord | None:
        assert self.analysis_mapper is not None
        try:
            quality = self.analysis_mapper.quality(experience.id)
            if not quality or quality.analysis_status != "ANALYZED":
                return None
            questions = [question for question in self.analysis_mapper.questions(experience.id)
                         if question.analysis_version == quality.analysis_version]
            relation_count = (quality.explicit_relation_count + quality.inferred_relation_count
                              + quality.related_relation_count)
            relations = []
            if relation_count:
                relations = [relation for relation in self.analysis_mapper.relations(experience.id)
                             if relation.analysis_version == quality.analysis_version]
            if not questions and quality.question_count:
                return None
            return AnalysisRecord(
                experience_id=experience.id,
                analysis=ExperienceAnalysis(quality=quality, questions=questions,
                                            relations=relations),
                source="b1_persisted",
            )
        except Exception:
            return None

    @staticmethod
    def _analyze_on_the_fly(experience: InterviewExperience,
                            questions: list[InterviewQuestion]) -> AnalysisRecord:
        analysis = analyze_experience(experience, questions)
        return AnalysisRecord(experience_id=experience.id, analysis=analysis, source="b1_on_the_fly")


class FixtureExperienceAnalysisReader:
    """Deterministic fixture reader for unit tests and dry runs."""

    def __init__(self, records: dict[str, ExperienceAnalysis], *,
                 fallback_to_b1: bool = False) -> None:
        self.records = records
        self.fallback_to_b1 = fallback_to_b1

    def revision(self) -> str:
        payload = sorted(
            (experience_id, analysis.quality.content_hash,
             analysis.quality.analysis_version)
            for experience_id, analysis in self.records.items()
        )
        return "fixture-" + hashlib.sha256(
            json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()

    def load(self, experiences: list[InterviewExperience],
             questions_by_experience: dict[str, list[InterviewQuestion]]) -> AnalysisSnapshot:
        snapshot = AnalysisSnapshot()
        for experience in experiences:
            analysis = self.records.get(experience.id)
            source = "fixture"
            if analysis is None and self.fallback_to_b1:
                analysis = analyze_experience(experience,
                                              questions_by_experience.get(experience.id, []))
                source = "b1_on_the_fly"
            if analysis is None:
                analysis = empty_analysis(experience.id)
                source = "none"
            snapshot.records[experience.id] = AnalysisRecord(
                experience_id=experience.id, analysis=analysis, source=source)
        for record in snapshot.records.values():
            snapshot.source_counts[record.source] = snapshot.source_counts.get(record.source, 0) + 1
        if snapshot.source_counts.get("b1_on_the_fly"):
            snapshot.warnings.append("b1_on_the_fly_analysis_used")
        return snapshot
