"""Interview report: coverage, denominator, hints, project and sample insufficiency."""

from app.model.interview_quality import TechnicalEvaluation
from app.service.interviewer.evaluator import InterviewEvaluator
from tests.c2_fixtures import (
    make_bundle, make_project_question, make_question, make_session, make_turn,
)


def _representative_session():
    bundle = make_bundle()
    correct = make_turn(1, make_question(), "RDB 是全量快照，AOF 是追加日志。",
                        action="ASK_NEW")
    partial = make_turn(2, make_question(), "RDB 是全量快照。")
    incorrect = make_turn(3, make_question(), "Redis 只有 RDB 一种持久化。", hint=True)
    insufficient = make_turn(4, make_question(), "我了解 Redis。")
    unverifiable_question = make_question(
        question_text="请说明一个没有可核验卡片的技术点。",
        target_topic="unknown-topic", factual_claims=[], evidence_refs=[],
        question_card_id=None)
    unverifiable = make_turn(5, unverifiable_question, "我大概知道一点。")
    project = make_turn(
        6, make_project_question(),
        "我负责日程工作台后端。因为要支持跨端同步，我选择增量同步；"
        "首先设计游标，然后实现冲突合并。网络超时会重试并降级，最后用压测指标验证。",
        action="ASK_NEW")
    return make_session([correct, partial, incorrect, insufficient, unverifiable, project]), bundle


def test_representative_report_uses_actual_counts_and_excludes_unverifiable():
    session, bundle = _representative_session()
    report = InterviewEvaluator().evaluate(session, bundle)
    assert report.actual_question_count == 6
    assert report.category_ratio.fundamentals == 5
    assert report.category_ratio.project == 1
    assert report.category_ratio.actual_fundamentals_share == 5 / 6
    assert "persistence" in report.assessed_topics
    assert "redis" in report.assessed_technologies
    assert report.assessed_intents["mechanism"] >= 1
    assert "target" in report.category_ratio.note
    assert report.technical.technical_questions == 5
    assert report.technical.correct == 1
    assert report.technical.partially_correct == 1
    assert report.technical.incorrect == 1
    assert report.technical.insufficient == 1
    assert report.technical.unverifiable == 1
    assert report.technical.valid_correctness_denominator == 3
    assert report.technical.correctness_rate == 0.5
    assert report.technical.verification_coverage == 0.8
    assert len(report.weak_points) == 2
    hinted_weak = next(item for item in report.weak_points
                       if item.verdict == "INCORRECT")
    assert hinted_weak.hint_used
    assert hinted_weak.independent_mastery is False
    assert any("提示使用轮次" in " ".join(item.observations)
               for item in report.competencies)
    assert len(report.insufficient_items) == 1
    assert len(report.unverifiable_items) == 1
    assert len(report.hint_usage) == 1
    assert report.hint_usage[0].treated_as_independent_mastery is False
    assert report.project_summary.project_turns == 1
    assert report.project_summary.responsibilities_clear == 1
    assert report.project_summary.edge_cases == 1
    assert report.project_summary.result_validation == 1
    assert "共 6 轮" in report.summary
    assert "## 技术评价" in report.text_review
    assert "## 无法验证" in report.text_review
    assert report.evidence_refs


def test_competency_dimensions_with_one_turn_are_marked_sample_insufficient():
    session, bundle = _representative_session()
    report = InterviewEvaluator().evaluate(session, bundle)
    project = next(item for item in report.competencies
                   if item.competency == "project_understanding")
    assert project.status == "insufficient_samples"
    assert project.level is None
    assert "样本不足" in "".join(project.observations)
    expression = next(item for item in report.competencies
                      if item.competency == "expression_completeness")
    assert expression.status == "observed"
    assert expression.level in {"strong", "adequate", "weak"}
    assert expression.evidence_refs
    assert expression.sample_turn_ids


def test_degraded_or_unknown_technical_items_do_not_enter_correctness_denominator():
    session, bundle = _representative_session()
    report = InterviewEvaluator().evaluate(session, bundle)
    assert report.technical.valid_correctness_denominator == (
        report.technical.correct + report.technical.partially_correct
        + report.technical.incorrect)
    assert report.technical.unverifiable not in {
        report.technical.valid_correctness_denominator, 0}
    assert "UNVERIFIABLE" in report.technical.denominator_policy


def test_explicit_technical_evaluations_are_consumed():
    session, bundle = _representative_session()
    override = TechnicalEvaluation(
        turn_id=5, verdict="CORRECT", counts_toward_correctness=True,
        verification_eligible=True, reason="人工覆盖")
    report = InterviewEvaluator().evaluate(
        session, bundle, technical_evaluations={5: override})
    assert report.technical.correct == 2
    assert report.technical.unverifiable == 0
    assert report.technical.valid_correctness_denominator == 4


def test_empty_interview_report_does_not_invent_scores():
    session, bundle = _representative_session()
    session.turn_records = []
    report = InterviewEvaluator().evaluate(session, bundle)
    assert report.actual_question_count == 0
    assert report.technical.correctness_rate is None
    assert report.technical.verification_coverage == 0.0
    assert report.summary == "本次面试没有可评价的轮次。"
    assert all(item.status == "insufficient_samples" for item in report.competencies)
