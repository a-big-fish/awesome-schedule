"""Synthetic fixtures for company profile tests (no real user data)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.mapper.experience_analysis_reader import FixtureExperienceAnalysisReader
from app.mapper.memory_company_profile_mapper import MemoryCompanyProfileMapper
from app.mapper.memory_interview_experience_mapper import MemoryInterviewExperienceMapper
from app.model.interview_analysis import (
    ExperienceAnalysis, ExperienceQuality, FollowUpRelation, QuestionAnalysis,
)
from app.model.interview_experience import InterviewExperience, InterviewQuestion
from app.service.company_profile.config import CompanyProfileConfig
from app.service.company_profile.normalization import CompanyNormalizationService
from app.service.company_profile.service import CompanyProfileService


BASE_TIME = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)


def _hash(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


@dataclass
class QSpec:
    question_id: str
    technology: str = "redis"
    topic: str = "persistence"
    depth: int = 3
    intent: str = "mechanism"
    category: str = "fundamentals"
    domain: str = "database"
    subtopic: str | None = None


@dataclass
class RSpec:
    parent: str
    child: str
    level: str = "EXPLICIT"
    depth_gain: int = 1
    review_status: str = "pending"
    relation_type: str = "explicit_parent"
    evidence_refs: list[str] = field(default_factory=list)


def experience(experience_id: str, company: str, *, owner: str = "owner",
               position: str = "后端开发", round_value: str = "一面",
               day_offset: int = 0, is_public: bool = True,
               title: str | None = None, note: str = "") -> InterviewExperience:
    return InterviewExperience(
        id=experience_id, owner_id=owner, title=title or f"{company}面经",
        company=company, position=position, interview_round=round_value,
        interviewed_at=BASE_TIME + timedelta(days=day_offset),
        is_public=is_public, note_text=note,
    )


def question(experience_id: str, question_id: str, text: str,
             *, category: str = "fundamentals", order: int = 1,
             parent: str | None = None) -> InterviewQuestion:
    return InterviewQuestion(
        id=question_id, experience_id=experience_id, parent_question_id=parent,
        category=category, asked_order=order, question_text=text,
    )


def analysis(experience: InterviewExperience, questions: list[InterviewQuestion],
             specs: list[QSpec], relations: list[RSpec] | None = None,
             *, duplicate_group_id: str = "", status: str = "ANALYZED",
             completeness: str = "partial") -> ExperienceAnalysis:
    by_question = {spec.question_id: spec for spec in specs}
    question_analyses = []
    for spec in specs:
        question_analyses.append(QuestionAnalysis(
            experience_id=experience.id, question_id=spec.question_id,
            original_category=spec.category, inferred_category=spec.category,
            domain=spec.domain, technology=spec.technology, topic=spec.topic,
            subtopic=spec.subtopic, technical_depth=spec.depth,
            assessment_intent=spec.intent, analysis_status="ANALYZED",
            content_hash=_hash("q", experience.id, spec.question_id, spec.technology,
                               spec.topic, str(spec.depth), spec.intent),
        ))
    relation_models = []
    for spec in relations or []:
        parent_spec = by_question.get(spec.parent)
        child_spec = by_question.get(spec.child)
        if not parent_spec or not child_spec:
            continue
        relation_models.append(FollowUpRelation(
            relation_id=f"rel:{experience.id}:{spec.child}:{spec.level}",
            experience_id=experience.id, parent_question_id=spec.parent,
            child_question_id=spec.child, evidence_level=spec.level,  # type: ignore[arg-type]
            evidence_refs=spec.evidence_refs or [f"question:{spec.child}"],
            relation_type=spec.relation_type, depth_gain=spec.depth_gain,
            review_status=spec.review_status,  # type: ignore[arg-type]
            content_hash=_hash("r", experience.id, spec.parent, spec.child, spec.level),
        ))
    quality = ExperienceQuality(
        experience_id=experience.id, sequence_quality="ordered",
        completeness=completeness, duplicate_group_id=duplicate_group_id,
        analysis_status=status,  # type: ignore[arg-type]
        question_count=len(questions), answer_count=0,
        explicit_relation_count=sum(1 for item in relation_models
                                    if item.evidence_level == "EXPLICIT"),
        inferred_relation_count=sum(1 for item in relation_models
                                    if item.evidence_level == "INFERRED"),
        related_relation_count=sum(1 for item in relation_models
                                   if item.evidence_level == "RELATED"),
        unresolved_adjacent_count=0,
        content_hash=_hash("quality", experience.id, duplicate_group_id, status),
    )
    return ExperienceAnalysis(quality=quality, questions=question_analyses,
                              relations=relation_models)


def service(experiences: list[InterviewExperience],
            questions: list[InterviewQuestion],
            analyses: dict[str, ExperienceAnalysis],
            *, min_scope_samples: int = 3,
            max_topics: int = 20, max_patterns: int = 20,
            max_questions: int = 12) -> tuple[CompanyProfileService, MemoryCompanyProfileMapper]:
    experience_mapper = MemoryInterviewExperienceMapper()
    for item in experiences:
        experience_mapper.save_experience(item)
    for item in questions:
        owner = next((exp.owner_id for exp in experiences if exp.id == item.experience_id),
                     "owner")
        experience_mapper.save_question(item, owner)
    reader = FixtureExperienceAnalysisReader(analyses)
    profile_mapper = MemoryCompanyProfileMapper()
    normalization = CompanyNormalizationService(profile_mapper)
    config = CompanyProfileConfig(
        min_scope_samples=min_scope_samples, max_topics=max_topics,
        max_patterns=max_patterns, max_questions=max_questions)
    return CompanyProfileService(experience_mapper, profile_mapper, normalization,
                                 reader, config), profile_mapper
