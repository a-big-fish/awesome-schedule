"""In-memory interview analysis store for tests and dry runs."""

from collections import Counter

from app.mapper.base_interview_analysis_mapper import BaseInterviewAnalysisMapper
from app.model.interview_analysis import ExperienceAnalysis, ExperienceQuality, FollowUpRelation, QuestionAnalysis


class MemoryInterviewAnalysisMapper(BaseInterviewAnalysisMapper):
    def __init__(self) -> None:
        self._quality: dict[str, ExperienceQuality] = {}
        self._questions: dict[str, QuestionAnalysis] = {}
        self._relations: dict[str, FollowUpRelation] = {}

    def ensure_schema(self) -> None:
        return None

    def upsert(self, analysis: ExperienceAnalysis) -> None:
        self._quality[analysis.quality.experience_id] = analysis.quality
        for question in analysis.questions:
            self._questions[question.question_id] = question
        reviewed = {relation.relation_id for relation in self._relations.values()
                    if relation.experience_id == analysis.quality.experience_id
                    and relation.review_status != "pending"}
        keep = reviewed | {relation.relation_id for relation in analysis.relations}
        for key in [key for key, relation in self._relations.items()
                    if relation.experience_id == analysis.quality.experience_id and key not in keep]:
            del self._relations[key]
        for relation in analysis.relations:
            existing = self._relations.get(relation.relation_id)
            if existing and existing.review_status != "pending":
                continue
            self._relations[relation.relation_id] = relation

    def quality(self, experience_id: str) -> ExperienceQuality | None:
        return self._quality.get(experience_id)

    def questions(self, experience_id: str) -> list[QuestionAnalysis]:
        return [question for question in self._questions.values() if question.experience_id == experience_id]

    def relations(self, experience_id: str, *, evidence_level=None) -> list[FollowUpRelation]:
        relations = [relation for relation in self._relations.values()
                     if relation.experience_id == experience_id]
        if evidence_level:
            relations = [relation for relation in relations if relation.evidence_level == evidence_level]
        return relations

    def query_questions(self, *, technology=None, category=None, experience_id=None,
                        limit=100) -> list[QuestionAnalysis]:
        questions = list(self._questions.values())
        if technology:
            questions = [question for question in questions if question.technology == technology]
        if category:
            questions = [question for question in questions if question.inferred_category == category]
        if experience_id:
            questions = [question for question in questions if question.experience_id == experience_id]
        return questions[:limit]

    def review_relation(self, relation_id: str, status: str, reason: str = "") -> FollowUpRelation | None:
        relation = self._relations.get(relation_id)
        if relation:
            relation.review_status = status
        return relation

    def stats(self) -> dict:
        categories = {}
        technologies = 0
        for question in self._questions.values():
            categories[question.inferred_category] = categories.get(question.inferred_category, 0) + 1
            if question.technology != "general":
                technologies += 1
        evidence = {}
        for relation in self._relations.values():
            evidence[relation.evidence_level] = evidence.get(relation.evidence_level, 0) + 1
        quality = {}
        completeness = {}
        for item in self._quality.values():
            quality[item.sequence_quality] = quality.get(item.sequence_quality, 0) + 1
            completeness[item.completeness] = completeness.get(item.completeness, 0) + 1
        groups = Counter(item.duplicate_group_id for item in self._quality.values()
                         if item.duplicate_group_id)
        duplicate_groups = sum(1 for count in groups.values() if count > 1)
        duplicate_experiences = sum(count for count in groups.values() if count > 1)
        return {"experiences": len(self._quality), "questions": len(self._questions),
                "categories": categories,
                "tagged_questions": technologies,
                "relations": evidence,
                "quality": quality,
                "completeness": completeness,
                "unresolved_adjacent": sum(item.unresolved_adjacent_count
                                           for item in self._quality.values()),
                "duplicates": duplicate_groups,
                "duplicate_experiences": duplicate_experiences}

    def all_qualities(self, limit: int = 1000) -> list[ExperienceQuality]:
        return list(self._quality.values())[:limit]

    def bulk_load(self, experience_ids):
        return {experience_id: ExperienceAnalysis(
            quality=self._quality[experience_id],
            questions=self.questions(experience_id),
            relations=self.relations(experience_id),
        ) for experience_id in experience_ids if experience_id in self._quality}
