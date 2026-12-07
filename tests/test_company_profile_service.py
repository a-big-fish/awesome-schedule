"""Company profile service, refresh, invalidation and planner context (B2)."""

import json

from app.mapper.experience_analysis_reader import B1ExperienceAnalysisReader
from app.core.config import Settings
from app.mapper.memory_company_profile_mapper import MemoryCompanyProfileMapper
from app.mapper.memory_interview_experience_mapper import MemoryInterviewExperienceMapper
from app.mapper.memory_interview_analysis_mapper import MemoryInterviewAnalysisMapper
from app.service.company_profile.config import CompanyProfileConfig
from app.service.company_profile.normalization import CompanyNormalizationService
from app.service.company_profile.service import CompanyProfileService
from app.service.interview_analysis import analyze_experience
from tests.company_profile_fixtures import (
    QSpec, RSpec, analysis, experience, question, service,
)


def _three_company_experiences(company: str, prefix: str, *, rounds=None):
    rounds = rounds or ["一面", "一面", "一面"]
    experiences = [experience(f"{prefix}{index}", company, round_value=rounds[index - 1],
                              day_offset=index) for index in range(1, 4)]
    questions = [question(item.id, f"{item.id}-q", f"{company} Redis 问题 {index}")
                 for index, item in enumerate(experiences, 1)]
    analyses = {
        item.id: analysis(item, [questions[index - 1]],
                          [QSpec(f"{item.id}-q", "redis", "persistence", 3, "mechanism")])
        for index, item in enumerate(experiences, 1)
    }
    return experiences, questions, analyses


def test_profile_is_canonical_snapshot_backed_and_planner_safe():
    experiences, questions, analyses = _three_company_experiences("字节", "b")
    experiences[0].note_text = "私有备注：不要进入 Prompt"
    profile_service, profile_mapper = service(experiences, questions, analyses,
                                              min_scope_samples=1)
    first = profile_service.get_profile("字节")
    assert first.company_id == "bytedance"
    assert first.company_name == "字节跳动"
    assert first.sample_count == 3
    assert first.preferred_topics[0].technology == "redis"
    assert first.preferred_assessment_intents
    assert first.representative_question_ids
    assert first.time_distribution

    second = profile_service.get_profile("字节")
    assert second.generated_at == first.generated_at
    assert len(profile_mapper.list_profiles()) == 1

    context = profile_service.build_planner_context("字节", role="后端开发", round="一面")
    text = json.dumps(context, ensure_ascii=False)
    assert "私有备注" not in text
    assert context["preferred_topics"]
    assert context["representative_questions"]
    assert context["scope"]["profile_scope"] in {
        "company_role_round", "company_same_role", "company_all",
    }

    focus = profile_service.get_assessment_focus("字节")
    assert focus and focus[0].assessment_intent
    follow = profile_service.get_follow_up_preferences("字节")
    assert {"patterns", "focus", "profile_scope", "confidence_level"} <= set(follow)
    details = profile_service.get_representative_questions("字节")
    assert details and all("question_text" in item for item in details)


def test_incremental_refresh_rebuilds_only_changed_company_and_force_rebuilds_all():
    by, by_questions, by_analyses = _three_company_experiences("字节", "b")
    tx, tx_questions, tx_analyses = _three_company_experiences("腾讯", "t")
    experiences = by + tx
    questions = by_questions + tx_questions
    analyses = {**by_analyses, **tx_analyses}
    profile_service, profile_mapper = service(experiences, questions, analyses,
                                              min_scope_samples=1)
    assert profile_service.get_profile("字节").sample_count == 3
    assert profile_service.get_profile("腾讯").sample_count == 3
    assert len(profile_mapper.list_profiles()) == 2

    unchanged = profile_service.refresh()
    assert unchanged.checked_companies == 2
    assert unchanged.rebuilt_companies == 0
    assert unchanged.skipped_companies == 2

    new = experience("b4", "字节", day_offset=10)
    new_question = question("b4", "b4-q", "Redis 持久化")
    profile_service.experience_mapper.save_experience(new)
    profile_service.experience_mapper.save_question(new_question, new.owner_id)
    analyses["b4"] = analysis(new, [new_question],
                              [QSpec("b4-q", "redis", "persistence", 3, "mechanism")])

    incremental = profile_service.refresh()
    assert incremental.checked_companies == 2
    assert incremental.rebuilt_companies == 1
    assert incremental.skipped_companies == 1

    forced = profile_service.refresh(force=True)
    assert forced.rebuilt_companies == 2
    assert forced.deleted_snapshots >= 2

    deleted = profile_service.invalidate()
    assert deleted >= 2
    assert profile_mapper.list_profiles() == []


def test_data_change_invalidates_published_snapshot_on_next_read():
    experiences, questions, analyses = _three_company_experiences("字节", "b")
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=1)
    first = profile_service.get_profile("字节")
    new = experience("b4", "字节", day_offset=10)
    new_question = question("b4", "b4-q", "Redis 持久化")
    profile_service.experience_mapper.save_experience(new)
    profile_service.experience_mapper.save_question(new_question, new.owner_id)
    analyses["b4"] = analysis(new, [new_question],
                              [QSpec("b4-q", "redis", "persistence", 3, "mechanism")])
    second = profile_service.get_profile("字节")
    assert second.sample_count == 4
    assert second.generated_at != first.generated_at


def test_b1_contract_reader_runs_the_shared_offline_analyzer_for_real_data_shape():
    mapper = MemoryInterviewExperienceMapper()
    items = []
    questions = []
    texts = [
        "Redis 的持久化原理是什么？",
        "那 Redis 主从复制怎么保证一致性？",
        "MySQL 索引失效的常见场景",
        "Kafka 如何保证消息顺序？",
    ]
    for index in range(1, 5):
        item = experience(f"e{index}", "字节", day_offset=index)
        mapper.save_experience(item)
        for order, text in enumerate(texts[index - 1:index + 1] or texts, 1):
            question_item = question(item.id, f"e{index}-q{order}", text, order=order,
                                     parent=f"e{index}-q{order - 1}" if order > 1 else None)
            mapper.save_question(question_item, item.owner_id)
            questions.append(question_item)
        items.append(item)

    profile_mapper = MemoryCompanyProfileMapper()
    normalization = CompanyNormalizationService(profile_mapper)
    profile_service = CompanyProfileService(
        mapper, profile_mapper, normalization, B1ExperienceAnalysisReader(None),
        CompanyProfileConfig(min_scope_samples=1))
    profile = profile_service.get_profile("字节")
    assert profile.analysis_source == "b1_on_the_fly"
    assert "b1_analysis_not_persisted" in profile.warnings
    assert profile.sample_count >= 1
    assert profile.preferred_topics
    assert any(item.technology == "redis" for item in profile.preferred_topics)


def test_persisted_b1_analysis_is_preferred_over_on_the_fly():
    mapper = MemoryInterviewExperienceMapper()
    item = experience("e1", "字节")
    mapper.save_experience(item)
    q1 = question("e1", "q1", "Redis 持久化", order=1)
    q2 = question("e1", "q2", "那 Redis 复制呢？", order=2, parent="q1")
    mapper.save_question(q1, item.owner_id)
    mapper.save_question(q2, item.owner_id)

    b1_mapper = MemoryInterviewAnalysisMapper()
    b1_mapper.upsert(analyze_experience(item, [q1, q2]))
    reader = B1ExperienceAnalysisReader(b1_mapper)
    snapshot = reader.load([item], {"e1": [q1, q2]})
    assert snapshot.records["e1"].source == "b1_persisted"
    assert snapshot.records["e1"].analysis.quality.analysis_status == "ANALYZED"

    profile_mapper = MemoryCompanyProfileMapper()
    profile_service = CompanyProfileService(
        mapper, profile_mapper, CompanyNormalizationService(profile_mapper), reader,
        CompanyProfileConfig(min_scope_samples=1))
    profile = profile_service.get_profile("字节")
    assert profile.analysis_source == "b1_persisted"
    assert "b1_analysis_not_persisted" not in profile.warnings


def test_unknown_company_is_pending_not_silently_merged():
    experiences, questions, analyses = _three_company_experiences("某未收录公司", "u")
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=1)
    profile = profile_service.get_profile("某未收录公司")
    assert profile.match_status == "pending"
    assert profile.company_id.startswith("pending-")
    assert "company_alias_pending" in profile.warnings
    assert profile.company_name == "某未收录公司"


def test_profile_thresholds_are_read_from_settings():
    settings = Settings(
        _env_file=None, company_profile_min_scope_samples=4,
        company_profile_weak_max=1, company_profile_preliminary_max=4,
        company_profile_moderate_max=8, company_profile_max_topics=7,
        company_profile_max_patterns=9, company_profile_max_questions=5,
        company_profile_stale_after_days=365,
    )
    config = CompanyProfileConfig.from_settings(settings)
    assert config.min_scope_samples == 4
    assert (config.weak_max, config.preliminary_max, config.moderate_max) == (1, 4, 8)
    assert (config.max_topics, config.max_patterns, config.max_questions) == (7, 9, 5)
    assert config.stale_after_days == 365
