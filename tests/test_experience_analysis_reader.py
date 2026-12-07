"""B1 analysis reader adapter behavior (B2)."""

from app.mapper.experience_analysis_reader import (
    B1ExperienceAnalysisReader, FixtureExperienceAnalysisReader,
)
from app.mapper.memory_interview_analysis_mapper import MemoryInterviewAnalysisMapper
from app.model.interview_experience import InterviewExperience, InterviewQuestion
from app.service.interview_analysis import analyze_experience


def _source():
    experience = InterviewExperience(owner_id="o", title="面经", company="字节",
                                     position="后端开发", interview_round="一面")
    questions = [
        InterviewQuestion(experience_id=experience.id, category="fundamentals",
                          asked_order=1, question_text="Redis 的持久化原理是什么？"),
        InterviewQuestion(experience_id=experience.id, category="fundamentals",
                          asked_order=2, question_text="那 Redis 主从复制怎么保证一致性？",
                          parent_question_id=None),
    ]
    return experience, questions


def test_reader_falls_back_to_b1_analyzer_and_keeps_contract_fields():
    experience, questions = _source()
    snapshot = B1ExperienceAnalysisReader(None).load([experience], {experience.id: questions})
    record = snapshot.records[experience.id]
    assert record.source == "b1_on_the_fly"
    assert snapshot.primary_source == "b1_on_the_fly"
    assert "b1_on_the_fly_analysis_used" in snapshot.warnings
    assert record.analysis.quality.experience_id == experience.id
    assert record.analysis.quality.analysis_status == "ANALYZED"
    assert record.analysis.questions
    assert all(question.analysis_version for question in record.analysis.questions)


def test_reader_prefers_persisted_analysis_and_fills_other_experiences():
    first, first_questions = _source()
    second = InterviewExperience(owner_id="o", title="另一篇", company="腾讯",
                                 position="后端开发", interview_round="一面")
    second_questions = [InterviewQuestion(
        experience_id=second.id, category="fundamentals", asked_order=1,
        question_text="MySQL 索引失效场景")]

    mapper = MemoryInterviewAnalysisMapper()
    mapper.upsert(analyze_experience(first, first_questions))
    snapshot = B1ExperienceAnalysisReader(mapper).load(
        [first, second], {first.id: first_questions, second.id: second_questions})
    assert snapshot.records[first.id].source == "b1_persisted"
    assert snapshot.records[second.id].source == "b1_on_the_fly"
    assert snapshot.primary_source == "mixed"
    assert snapshot.source_counts == {"b1_persisted": 1, "b1_on_the_fly": 1}


def test_fixture_reader_marks_missing_experience_as_unusable_not_absent():
    experience, questions = _source()
    snapshot = FixtureExperienceAnalysisReader({}).load(
        [experience], {experience.id: questions})
    record = snapshot.records[experience.id]
    assert record.source == "none"
    assert record.analysis.quality.analysis_status == "SKIPPED"
    assert record.analysis.questions == []
