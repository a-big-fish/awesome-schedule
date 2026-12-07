"""Company profile aggregation rules (B2)."""

from datetime import timedelta

from tests.company_profile_fixtures import (
    QSpec, RSpec, analysis, experience, question, service,
)


def _redis_specs(experience_id: str, count: int = 1, prefix: str = "r"):
    return [
        QSpec(f"{prefix}{index}", technology="redis", topic="persistence",
              depth=3, intent="mechanism")
        for index in range(1, count + 1)
    ]


def test_topic_weight_is_independent_experiences_not_question_occurrences():
    experiences = [
        experience("e1", "字节", day_offset=0),
        experience("e2", "字节", day_offset=1),
        experience("e3", "字节", day_offset=2),
    ]
    questions = []
    analyses = {}
    specs = _redis_specs("e1", 20, "a")
    for index, spec in enumerate(specs, 1):
        questions.append(question("e1", spec.question_id, f"Redis 问题 {index}"))
    questions.append(question("e1", "a-mysql", "MySQL 索引失效场景"))
    specs.append(QSpec("a-mysql", technology="mysql", topic="index", depth=4,
                       intent="source_detail"))
    analyses["e1"] = analysis(experiences[0], [q for q in questions if q.experience_id == "e1"], specs)

    q2 = [question("e2", "b1", "Redis 持久化")]
    analyses["e2"] = analysis(experiences[1], q2, _redis_specs("e2", 1, "b"))
    q3 = [question("e3", "c1", "Redis 主从复制")]
    analyses["e3"] = analysis(experiences[2], q3, _redis_specs("e3", 1, "c"))
    questions.extend(q2 + q3)

    profile_service, _ = service(experiences, questions, analyses)
    profile = profile_service.get_profile("字节", role="后端开发", round="一面")

    assert profile.sample_count == 3
    assert profile.analysis_coverage == 1.0
    redis = next(item for item in profile.preferred_topics if item.technology == "redis")
    assert redis.independent_experience_count == 3
    assert redis.question_count == 22          # informational only, never the weight
    assert redis.eligible_experience_count == 3
    assert redis.confidence_level == "preliminary"
    assert profile.confidence_level == "preliminary"
    assert len(profile.representative_question_ids) == 3
    assert len(set(profile.representative_question_ids)) == 3


def test_duplicate_group_counts_once_and_excluded_ids_are_auditable():
    first = experience("e1", "字节", day_offset=0)
    duplicate = experience("e2", "字节", day_offset=1)
    questions = [question("e1", "q1", "Redis 持久化"), question("e2", "q2", "Redis 持久化")]
    analyses = {
        "e1": analysis(first, [questions[0]], _redis_specs("e1", 1, "q"),
                       duplicate_group_id="dup-1"),
        "e2": analysis(duplicate, [questions[1]],
                       _redis_specs("e2", 5, "q"), duplicate_group_id="dup-1"),
    }
    profile_service, _ = service([first, duplicate], questions, analyses,
                                 min_scope_samples=1)
    profile = profile_service.get_profile("字节")
    assert profile.sample_count == 1
    assert profile.source_experience_ids == ["e2"]  # richer representative
    assert profile.excluded_duplicate_experience_ids == ["e1"]
    redis = profile.preferred_topics[0]
    assert redis.independent_experience_count == 1
    assert redis.question_count == 5


def test_unanalyzed_experiences_are_not_treated_as_topic_absent():
    experiences = [
        experience("e1", "字节", day_offset=0),
        experience("e2", "字节", day_offset=1),
        experience("e3", "字节", day_offset=2),
    ]
    questions = [question("e1", "q1", "Redis 持久化"),
                 question("e2", "q2", "Redis 主从复制"),
                 question("e3", "q3", "Kafka 消息顺序")]
    analyses = {
        "e1": analysis(experiences[0], [questions[0]], _redis_specs("e1", 1, "q")),
        "e2": analysis(experiences[1], [questions[1]], _redis_specs("e2", 1, "q")),
        "e3": analysis(experiences[2], [questions[2]], [], status="SKIPPED",
                       completeness="unknown"),
    }
    profile_service, _ = service(experiences, questions, analyses)
    profile = profile_service.get_profile("字节")
    assert profile.sample_count == 3
    assert profile.analyzed_experience_count == 2
    assert profile.unanalyzed_experience_count == 1
    assert profile.analysis_coverage == 0.6667
    redis = profile.preferred_topics[0]
    assert redis.independent_experience_count == 2
    assert redis.eligible_experience_count == 2
    assert "analysis_coverage_low" not in profile.warnings


def test_all_unanalyzed_scope_is_insufficient_not_weak():
    experiences = [experience(f"e{index}", "字节", day_offset=index) for index in range(1, 4)]
    questions = [question(item.id, f"{item.id}-q", "Redis 持久化")
                 for item in experiences]
    analyses = {
        item.id: analysis(item, [], [], status="SKIPPED", completeness="unknown")
        for item in experiences
    }
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=1)
    profile = profile_service.get_profile("字节", allow_degrade=False)
    assert profile.sample_count == 3
    assert profile.analyzed_experience_count == 0
    assert profile.analysis_coverage == 0.0
    assert profile.confidence_level == "insufficient"
    assert "no_analyzed_experiences" in profile.confidence_basis
    assert profile.preferred_topics == []


def test_follow_up_statistics_use_explicit_and_inferred_only_and_weight_by_experience():
    experiences = [
        experience("e1", "字节", day_offset=0),
        experience("e2", "字节", day_offset=1),
        experience("e3", "字节", day_offset=2),
    ]
    questions = [
        question("e1", "e1-q1", "Redis 持久化", order=1),
        question("e1", "e1-q2", "那 Redis 主从复制怎么保证一致性？", order=2, parent="e1-q1"),
        question("e1", "e1-q3", "MySQL 索引失效场景", order=3),
        question("e1", "e1-q4", "Kafka 消息顺序", order=4),
        question("e1", "e1-q5", "其他问题", order=5),
        question("e2", "e2-q1", "Redis 持久化", order=1),
        question("e2", "e2-q2", "那 Redis 复制呢？", order=2, parent="e2-q1"),
        question("e3", "e3-q1", "Redis 持久化", order=1),
        question("e3", "e3-q2", "继续 Redis", order=2, parent="e3-q1"),
        question("e3", "e3-q3", "再深一点 Redis", order=3, parent="e3-q2"),
        question("e3", "e3-q4", "继续 Redis", order=4, parent="e3-q3"),
        question("e3", "e3-q5", "继续 Redis", order=5, parent="e3-q4"),
    ]
    specs = [
        QSpec("e1-q1", "redis", "persistence", 2, "basic_concept"),
        QSpec("e1-q2", "redis", "replication", 4, "mechanism"),
        QSpec("e1-q3", "mysql", "index", 4, "source_detail"),
        QSpec("e1-q4", "kafka", "ordering", 3, "mechanism"),
        QSpec("e1-q5", "general", "general", 1, "other"),
        QSpec("e2-q1", "redis", "persistence", 2, "basic_concept"),
        QSpec("e2-q2", "redis", "replication", 4, "mechanism"),
        QSpec("e3-q1", "redis", "persistence", 2, "basic_concept"),
        QSpec("e3-q2", "redis", "replication", 4, "mechanism"),
        QSpec("e3-q3", "redis", "persistence", 4, "mechanism"),
        QSpec("e3-q4", "redis", "replication", 4, "mechanism"),
        QSpec("e3-q5", "redis", "persistence", 4, "mechanism"),
    ]
    analyses = {
        "e1": analysis(experiences[0], [q for q in questions if q.experience_id == "e1"], specs, [
            RSpec("e1-q1", "e1-q2", "EXPLICIT", 2),
            RSpec("e1-q2", "e1-q3", "INFERRED", 1, relation_type="semantic_followup"),
            RSpec("e1-q3", "e1-q4", "RELATED", 0),
            RSpec("e1-q4", "e1-q5", "UNKNOWN", 0),
        ]),
        "e2": analysis(experiences[1], [q for q in questions if q.experience_id == "e2"],
                       [spec for spec in specs if spec.question_id.startswith("e2")], [
                           RSpec("e2-q1", "e2-q2", "EXPLICIT", 2),
                       ]),
        "e3": analysis(experiences[2], [q for q in questions if q.experience_id == "e3"],
                       [spec for spec in specs if spec.question_id.startswith("e3")], [
                           RSpec("e3-q1", "e3-q2", "EXPLICIT", 2),
                           RSpec("e3-q2", "e3-q3", "EXPLICIT", 2),
                           RSpec("e3-q3", "e3-q4", "EXPLICIT", 2),
                           RSpec("e3-q4", "e3-q5", "EXPLICIT", 2),
                       ]),
    }
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=2)
    profile = profile_service.get_profile("字节")

    redis_to_redis = next(item for item in profile.observed_follow_up_patterns
                          if item.path == ["redis", "redis"])
    assert redis_to_redis.supporting_experience_count == 3
    assert redis_to_redis.explicit_evidence_count == 3
    assert redis_to_redis.inferred_evidence_count == 0
    assert redis_to_redis.eligible_experience_count == 3

    redis_to_mysql = next(item for item in profile.observed_follow_up_patterns
                          if item.path == ["redis", "mysql"])
    assert redis_to_mysql.supporting_experience_count == 1
    assert redis_to_mysql.explicit_evidence_count == 0
    assert redis_to_mysql.inferred_evidence_count == 1
    assert redis_to_mysql.confidence_level == "weak"
    assert "inferred_evidence_only" in redis_to_mysql.warnings

    assert all(item.path[0] != "kafka" for item in profile.observed_follow_up_patterns)
    assert profile.follow_up_focus[0].technology == "redis"
    assert profile.follow_up_focus[0].supporting_experience_count == 3


def test_one_experience_with_many_follow_ups_is_not_company_wide_evidence():
    item = experience("e1", "字节")
    questions = [question("e1", f"q{index}", f"Redis 追问 {index}", order=index,
                          parent=None if index == 1 else f"q{index - 1}")
                 for index in range(1, 9)]
    specs = [QSpec(f"q{index}", "redis", "persistence", 3, "mechanism")
             for index in range(1, 9)]
    relations = [RSpec(f"q{index}", f"q{index + 1}", "EXPLICIT", 1)
                 for index in range(1, 8)]
    profile_service, _ = service([item], questions,
                                 {"e1": analysis(item, questions, specs, relations)},
                                 min_scope_samples=1)
    profile = profile_service.get_profile("字节")
    longest = max(profile.observed_follow_up_patterns, key=lambda row: len(row.path))
    assert longest.supporting_experience_count == 1
    assert longest.confidence_level == "weak"
    assert "single_experience_support" in longest.warnings


def test_company_only_shell_without_questions_or_feeling_is_not_a_sample():
    experiences = [experience("e1", "字节"), experience("e2", "字节"),
                   experience("shell", "字节")]
    questions = [question("e1", "q1", "Redis 持久化"),
                 question("e2", "q2", "Redis 持久化")]
    analyses = {
        "e1": analysis(experiences[0], [questions[0]], _redis_specs("e1", 1, "q")),
        "e2": analysis(experiences[1], [questions[1]], _redis_specs("e2", 1, "q")),
    }
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=1)
    profile = profile_service.get_profile("字节")
    assert profile.sample_count == 2
    assert "shell" not in profile.source_experience_ids


def test_recruitment_type_filter_and_distribution():
    experiences = [
        experience("i1", "字节", position="后端开发实习", round_value="一面"),
        experience("i2", "字节", position="后端开发日常实习", round_value="一面"),
        experience("c1", "字节", position="后端开发校招", round_value="一面"),
    ]
    questions = [question(item.id, f"{item.id}-q", "Redis 持久化")
                 for item in experiences]
    analyses = {
        item.id: analysis(item, [questions[index]],
                          _redis_specs(item.id, 1, f"{item.id}-q"))
        for index, item in enumerate(experiences)
    }
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=1)
    overall = profile_service.get_profile("字节")
    assert overall.recruitment_type_distribution == {"campus": 1, "internship": 2}

    interns = profile_service.get_profile("字节", role="后端开发", recruitment="实习")
    assert interns.recruitment_scope == "实习"
    assert interns.sample_count == 2
    assert interns.preferred_topics[0].independent_experience_count == 2
    assert interns.preferred_topics[0].eligible_experience_count == 2
    assert interns.recruitment_type_distribution == {"internship": 2}

    campus = profile_service.get_profile("字节", role="后端开发", recruitment="校招")
    assert campus.recruitment_scope == "校招"
    assert campus.sample_count == 1
    assert campus.recruitment_type_distribution == {"campus": 1}


def test_scope_degrades_company_round_to_company_role_then_cross_company():
    experiences = [
        experience("b1", "字节", round_value="一面", day_offset=0),
        experience("b2", "字节", round_value="二面", day_offset=1),
        experience("b3", "字节", round_value="二面", day_offset=2),
        experience("b4", "字节", round_value="二面", day_offset=3),
        experience("t1", "腾讯", round_value="一面", day_offset=4),
        experience("t2", "腾讯", round_value="一面", day_offset=5),
        experience("t3", "腾讯", round_value="一面", day_offset=6),
    ]
    questions, analyses = [], {}
    for index, item in enumerate(experiences, 1):
        q = question(item.id, f"{item.id}-q", "Redis 持久化")
        questions.append(q)
        analyses[item.id] = analysis(item, [q], _redis_specs(item.id, 1, f"{item.id}-q"))
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=3)
    profile = profile_service.get_profile("字节", role="后端开发", round="一面")
    assert profile.profile_scope == "company_same_role"
    assert profile.degraded_from == "company_role_round"
    assert profile.requested_scope == "company_role_round"
    assert profile.requested_scope_sample_count == 1
    assert profile.sample_count == 4

    exact = profile_service.get_profile("字节", role="后端开发", round="一面",
                                        allow_degrade=False)
    assert exact.profile_scope == "company_role_round"
    assert exact.requested_scope == "company_role_round"
    assert exact.requested_scope_sample_count == 1
    assert exact.sample_count == 1
    assert exact.confidence_level == "weak"

    degraded = profile_service.get_degraded_profile("字节", role="后端开发", round="一面")
    assert degraded.profile_scope == "company_same_role"

    role_only = profile_service.get_profile("字节", role="后端开发")
    assert role_only.profile_scope == "company_same_role"
    assert role_only.requested_scope == "company_same_role"
    assert role_only.degraded_from is None
    # The degraded round query must not reuse the role-only snapshot's audit scope.
    assert profile.requested_scope == "company_role_round"
    assert profile.requested_scope_sample_count == 1


def test_cross_company_and_generic_scopes_are_marked_and_never_claim_target_evidence():
    experiences = [
        experience("t1", "腾讯", round_value="一面", day_offset=0),
        experience("t2", "腾讯", round_value="一面", day_offset=1),
        experience("t3", "腾讯", round_value="一面", day_offset=2),
    ]
    questions, analyses = [], {}
    for index, item in enumerate(experiences, 1):
        q = question(item.id, f"{item.id}-q", "Redis 持久化")
        questions.append(q)
        analyses[item.id] = analysis(item, [q], _redis_specs(item.id, 1, f"{item.id}-q"))
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=3)
    profile = profile_service.get_profile("字节", role="后端开发", round="一面")
    assert profile.profile_scope == "cross_company_same_role"
    assert profile.degraded_from == "company_role_round"
    assert profile.requested_scope_sample_count == 0
    assert profile.confidence_level == "preliminary"
    assert "cross_company_scope_not_target_evidence" in profile.warnings
    assert "不代表目标公司的真实考察偏好" in profile.scope_note

    empty_service, _ = service([], [], {}, min_scope_samples=3)
    generic = empty_service.get_profile("未知公司", role="后端开发")
    assert generic.profile_scope == "generic_fundamentals"
    assert generic.sample_count == 0
    assert generic.confidence_level == "insufficient"
    assert generic.requires_resume_context is True
    assert "generic_fundamentals_requires_resume" in generic.warnings


def test_private_experiences_never_enter_the_public_profile():
    public = [experience("e1", "字节", day_offset=0),
              experience("e2", "字节", day_offset=1),
              experience("e3", "字节", day_offset=2)]
    private = experience("private", "字节", day_offset=3, is_public=False)
    questions = [question("e1", "q1", "Redis 持久化"),
                 question("e2", "q2", "Redis 持久化"),
                 question("e3", "q3", "Redis 持久化"),
                 question("private", "pq", "Kafka 消息顺序")]
    analyses = {
        "e1": analysis(public[0], [questions[0]], _redis_specs("e1", 1, "q")),
        "e2": analysis(public[1], [questions[1]], _redis_specs("e2", 1, "q")),
        "e3": analysis(public[2], [questions[2]], _redis_specs("e3", 1, "q")),
        "private": analysis(private, [questions[3]],
                            [QSpec("pq", "kafka", "ordering", 3, "mechanism")]),
    }
    profile_service, _ = service(public + [private], questions, analyses, min_scope_samples=3)
    profile = profile_service.get_profile("字节")
    assert "private" not in profile.source_experience_ids
    assert "kafka" not in {item.technology for item in profile.preferred_topics}
    assert profile.sample_count == 3


def test_turning_public_experience_private_invalidates_the_cached_profile():
    public = [experience("e1", "字节", day_offset=0),
              experience("e2", "字节", day_offset=1),
              experience("e3", "字节", day_offset=2)]
    questions = [question("e1", "q1", "Redis 持久化"),
                 question("e2", "q2", "Redis 持久化"),
                 question("e3", "q3", "Redis 持久化")]
    analyses = {
        "e1": analysis(public[0], [questions[0]], _redis_specs("e1", 1, "q")),
        "e2": analysis(public[1], [questions[1]], _redis_specs("e2", 1, "q")),
        "e3": analysis(public[2], [questions[2]], _redis_specs("e3", 1, "q")),
    }
    profile_service, _ = service(public, questions, analyses, min_scope_samples=1)
    first = profile_service.get_profile("字节")
    assert first.sample_count == 3
    assert first.generated_at is not None

    public[2].is_public = False
    public[2].updated_at = public[2].updated_at + timedelta(seconds=1)
    profile_service.experience_mapper.save_experience(public[2])
    second = profile_service.get_profile("字节")
    assert second.sample_count == 2
    assert "e3" not in second.source_experience_ids
    assert second.generated_at != first.generated_at


def test_representative_questions_are_unique_per_experience_and_skip_reverse():
    experiences = [experience("e1", "字节"), experience("e2", "字节")]
    questions = [
        question("e1", "q1", "Redis 持久化", order=1),
        question("e1", "q2", "你还有什么问题问我？", category="reverse", order=2),
        question("e2", "q3", "MySQL 索引", order=1),
    ]
    analyses = {
        "e1": analysis(experiences[0], questions[:2], [
            QSpec("q1", "redis", "persistence", 3, "mechanism"),
            QSpec("q2", "general", "general", 1, "other", category="reverse"),
        ]),
        "e2": analysis(experiences[1], [questions[2]], [
            QSpec("q3", "mysql", "index", 4, "source_detail"),
        ]),
    }
    profile_service, _ = service(experiences, questions, analyses, min_scope_samples=1)
    profile = profile_service.get_profile("字节")
    assert len(profile.representative_question_ids) <= 2
    details = profile_service.representative_question_details(profile)
    assert {item["experience_id"] for item in details} == {"e1", "e2"}
    assert all("还有什么问题" not in item["question_text"] for item in details)
