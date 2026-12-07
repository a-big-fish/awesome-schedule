"""Batch analysis service for interview experiences (task B1)."""

from __future__ import annotations

from app.mapper.base_interview_analysis_mapper import BaseInterviewAnalysisMapper
from app.mapper.base_interview_experience_mapper import BaseInterviewExperienceMapper
from app.model.interview_analysis import ExperienceAnalysis
from app.service.interview_analysis import analyze_experience


class InterviewAnalysisService:
    def __init__(self, analysis_mapper: BaseInterviewAnalysisMapper,
                 experience_mapper: BaseInterviewExperienceMapper) -> None:
        self.analysis_mapper = analysis_mapper
        self.experience_mapper = experience_mapper

    def public_experiences(self):
        return self.experience_mapper.list_public_experiences()

    def analyze(self, experience, questions, force: bool = False) -> tuple[str, ExperienceAnalysis]:
        analysis = analyze_experience(experience, questions)
        existing = self.analysis_mapper.quality(experience.id)
        if existing and existing.content_hash == analysis.quality.content_hash and not force:
            return "skipped", analysis
        self.analysis_mapper.upsert(analysis)
        return "updated" if existing else "inserted", analysis

    def report(self) -> dict:
        return self.analysis_mapper.stats()

    def review_relation(self, relation_id: str, status: str, reason: str = ""):
        return self.analysis_mapper.review_relation(relation_id, status, reason)
