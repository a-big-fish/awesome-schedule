"""Project evaluation is specificity/consistency based, never a fake authenticity verdict."""

from app.service.interviewer.technical_eval import ProjectEvaluator
from tests.c2_fixtures import make_answer_analysis, make_project_question


def test_project_answer_dimensions_and_authenticity_boundary():
    evaluator = ProjectEvaluator()
    answer = (
        "我负责日程工作台后端。因为要支持跨端同步，我选择增量同步而不是全量覆盖，"
        "首先设计同步游标，然后实现冲突合并。遇到网络超时会重试并降级为本地优先，"
        "最后用压测和同步耗时指标验证，P95 延迟下降。"
    )
    result = evaluator.evaluate(make_project_question(), answer)
    assert result.answered_question
    assert result.responsibilities_clear
    assert result.design_rationale
    assert result.implementation_detail
    assert result.edge_cases
    assert result.result_validation
    assert result.specificity_level == "high"
    assert result.authenticity_assessment == "specific_and_consistent"
    assert result.authenticity_confirmed is False
    assert result.external_verification == "not_available"


def test_missing_details_are_insufficient_not_fabrication():
    result = ProjectEvaluator().evaluate(
        make_project_question(), "我参与了一个项目。", turn_id=1)
    assert result.answered_question
    assert result.specificity_level in {"low", "insufficient"}
    assert result.authenticity_assessment == "insufficient_evidence"
    assert result.authenticity_confirmed is False
    assert "missing_details_are_not_fabrication" in result.notes


def test_contradictions_mark_self_report_as_contradictory_not_fake():
    result = ProjectEvaluator().evaluate(
        make_project_question(),
        "我负责后端，也负责前端，时间完全够。",
        answer_analysis=make_answer_analysis(1, contradictions=["前后端职责描述冲突"]))
    assert result.contradictions
    assert result.authenticity_assessment == "contradictory"
    assert result.authenticity_confirmed is False


def test_empty_answer_is_not_marked_as_project_fraud():
    result = ProjectEvaluator().evaluate(make_project_question(), "")
    assert not result.answered_question
    assert result.authenticity_assessment == "insufficient_evidence"
    assert result.authenticity_confirmed is False
