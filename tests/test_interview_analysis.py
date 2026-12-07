"""Interview experience analysis tests (task B1)."""

from app.mapper.memory_interview_analysis_mapper import MemoryInterviewAnalysisMapper
from app.model.interview_experience import InterviewExperience, InterviewQuestion
from app.service.interview_analysis import analyze_experience, assessment_intent, infer_category
from app.service.interview_analysis_service import InterviewAnalysisService


def experience(identifier="exp-1", title="字节后端一面"):
    return InterviewExperience(owner_id="owner-1", title=title, company="字节跳动",
                               position="后端开发", is_public=True)


def question(identifier, order, text, category="other", parent=None, answer=None):
    return InterviewQuestion(id=identifier, experience_id="exp-1", category=category,
                             asked_order=order, question_text=text, parent_question_id=parent,
                             on_site_answer=answer)


def test_category_and_intent_use_question_intent():
    assert infer_category(question("q1", 1, "Redis 有哪些数据结构？")) == "fundamentals"
    assert infer_category(question("q2", 2, "你为什么在这个项目中使用 Redis？")) == "project"
    assert infer_category(question("q3", 3, "手撕反转链表")) == "algorithm"
    assert infer_category(question("q4", 4, "为什么投递我们公司？未来规划是什么？")) == "behavioral"
    assert infer_category(question("q5", 5, "你有什么问题想反问？")) == "reverse"
    assert assessment_intent("这个项目为什么选择 Redis？", 2) == "technology_choice"
    assert assessment_intent("如何排查 Redis 超时？", 4) == "error_handling"


def test_explicit_parent_relation_is_explicit_and_same_experience():
    exp = experience()
    questions = [
        question("q1", 1, "介绍一下 Redis 持久化", answer="RDB 和 AOF"),
        question("q2", 2, "那 RDB 的缺点是什么？", parent="q1"),
    ]
    result = analyze_experience(exp, questions)
    relation = next(item for item in result.relations if item.evidence_level == "EXPLICIT")
    assert relation.parent_question_id == "q1"
    assert relation.child_question_id == "q2"
    assert relation.relation_type == "explicit_parent"
    assert result.quality.explicit_relation_count == 1


def test_inferred_and_related_relations_only_use_adjacent_same_technology():
    exp = experience()
    questions = [
        question("q1", 1, "Redis 有哪些数据结构？"),
        question("q2", 2, "那 Redis 的持久化策略是什么？"),
        question("q3", 3, "Redis 集群模式有哪些？"),
    ]
    result = analyze_experience(exp, questions)
    levels = {(item.parent_question_id, item.child_question_id): item.evidence_level
              for item in result.relations}
    assert levels[("q1", "q2")] == "INFERRED"
    assert levels[("q2", "q3")] == "RELATED"
    assert result.quality.inferred_relation_count == 1
    assert result.quality.related_relation_count == 1


def test_cross_experience_parent_and_cycles_are_rejected():
    exp = experience()
    questions = [
        question("q1", 1, "Redis 数据结构", parent="missing"),
        question("q2", 2, "Redis 持久化", parent="q3"),
        question("q3", 3, "Redis 集群", parent="q2"),
    ]
    result = analyze_experience(exp, questions)
    assert all(item.parent_question_id != "missing" for item in result.relations)
    assert not any(item.parent_question_id == "missing" for item in result.relations)
    # q2/q3 form a two-node cycle, so neither explicit edge may be emitted.
    assert not [item for item in result.relations if item.evidence_level == "EXPLICIT"]


def test_quality_detects_sequence_and_duplicate_groups():
    exp = experience()
    questions = [
        question("q1", 1, "Redis 数据结构", category="fundamentals", answer="String"),
        question("q2", 2, "手撕 LRU", category="algorithm"),
        question("q3", 3, "反问业务", category="reverse"),
        question("q4", 4, "Redis 持久化", category="fundamentals", answer="RDB"),
        question("q5", 5, "Redis 集群", category="fundamentals"),
        question("q6", 6, "Redis 主从", category="fundamentals"),
        question("q7", 7, "Redis 锁", category="fundamentals"),
        question("q8", 8, "为什么用 Redis", category="project"),
    ]
    first = analyze_experience(exp, questions)
    second = analyze_experience(experience("exp-2"), questions)
    assert first.quality.sequence_quality == "ordered"
    assert first.quality.completeness == "complete"
    assert first.quality.duplicate_group_id == second.quality.duplicate_group_id


class FakeExperienceMapper:
    def __init__(self, experiences, questions):
        self.experiences, self.questions = experiences, questions

    def list_public_experiences(self):
        return self.experiences

    def list_questions(self, experience_id, owner_id):
        return self.questions


def test_service_is_incremental_and_idempotent():
    exp = experience()
    questions = [question("q1", 1, "Redis 数据结构")]
    analysis_mapper = MemoryInterviewAnalysisMapper()
    service = InterviewAnalysisService(analysis_mapper, FakeExperienceMapper([exp], questions))
    first = service.analyze(exp, questions)
    second = service.analyze(exp, questions)
    assert first[0] == "inserted"
    assert second[0] == "skipped"
    assert service.report()["experiences"] == 1
    assert analysis_mapper.questions(exp.id)


def test_manual_relation_review_survives_reprocessing():
    exp = experience()
    questions = [
        question("q1", 1, "Redis 数据结构"),
        question("q2", 2, "那 Redis 持久化呢？"),
    ]
    mapper = MemoryInterviewAnalysisMapper()
    service = InterviewAnalysisService(mapper, FakeExperienceMapper([exp], questions))
    service.analyze(exp, questions)
    relation = mapper.relations(exp.id, evidence_level="INFERRED")[0]
    mapper.review_relation(relation.relation_id, "approved")
    service.analyze(exp, questions, force=True)
    assert mapper.relations(exp.id, evidence_level="INFERRED")[0].review_status == "approved"


def test_postgres_analysis_mapper_is_read_only():
    from app.core.config import Settings
    from app.mapper.postgres_interview_analysis_mapper import PostgresInterviewAnalysisMapper

    mapper = PostgresInterviewAnalysisMapper(Settings())
    stats = mapper.stats()
    assert "experiences" in stats and "relations" in stats
