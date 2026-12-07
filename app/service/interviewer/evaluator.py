"""Structured interview report and legacy text review (task C2)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Iterable
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from app.model.interview_engine import InterviewSession, TurnRecord
from app.model.interview_quality import (
    CategoryRatio, CompetencyEvaluation, EvidenceBundle, EvidenceRef, FollowUpSummary,
    HintUsage, InterviewReport, PracticeSuggestion, ProjectEvaluation, ProjectSummary,
    TechnicalEvaluation, TechnicalSummary, UnverifiableItem, WeakKnowledgePoint,
)
from app.service.interviewer.technical_eval import (
    ProjectEvaluator, TechnicalEvaluator, TECHNICAL_CATEGORIES,
)
from app.service.interviewer.text import extract_technologies


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


def _unique_refs(refs: Iterable[EvidenceRef]) -> list[EvidenceRef]:
    result: dict[str, EvidenceRef] = {}
    for ref in refs:
        result.setdefault(ref.ref_id, ref)
    return list(result.values())


def _truncate(text: str, limit: int = 120) -> str:
    value = " ".join((text or "").split())
    return value if len(value) <= limit else value[:limit] + "…"


class InterviewEvaluator:
    def __init__(self, technical: TechnicalEvaluator | None = None,
                 project: ProjectEvaluator | None = None) -> None:
        self.technical_evaluator = technical or TechnicalEvaluator()
        self.project_evaluator = project or ProjectEvaluator()

    def evaluate(
        self,
        session: InterviewSession,
        bundle: EvidenceBundle,
        *,
        technical_evaluations: dict[int, TechnicalEvaluation] | None = None,
    ) -> InterviewReport:
        turns = list(session.turn_records)
        technical: dict[int, TechnicalEvaluation] = {}
        projects: dict[int, ProjectEvaluation] = {}
        for turn in turns:
            evaluation = None
            if technical_evaluations and turn.turn_id in technical_evaluations:
                evaluation = technical_evaluations[turn.turn_id]
            elif turn.technical_evaluation:
                try:
                    evaluation = TechnicalEvaluation.model_validate(
                        turn.technical_evaluation)
                except ValidationError:
                    evaluation = None
            if evaluation is None:
                evaluation = self.technical_evaluator.evaluate(
                    turn.question, turn.candidate_answer, bundle,
                    answer_analysis=turn.answer_analysis, turn_id=turn.turn_id)
            technical[turn.turn_id] = evaluation
            if turn.question.category in {"project", "behavioral"}:
                projects[turn.turn_id] = self.project_evaluator.evaluate(
                    turn.question, turn.candidate_answer,
                    answer_analysis=turn.answer_analysis, turn_id=turn.turn_id)

        category_counts = Counter(turn.question.category for turn in turns)
        assessed_topics = sorted({turn.question.target_topic for turn in turns
                                  if turn.question.target_topic})
        assessed_technologies = sorted({
            technology for turn in turns
            for technology in extract_technologies(
                f"{turn.question.question_text} {turn.question.target_topic}")
        })
        assessed_intents = dict(Counter(turn.question.assessment_intent for turn in turns))
        ratio = self._category_ratio(category_counts)
        follow_up = self._follow_up_summary(turns)
        if session.setup.round.strip():
            follow_up.rounds = [session.setup.round.strip()]
        tech_summary = self._technical_summary(turns, technical)
        project_summary = self._project_summary(projects, turns)
        competencies = self._competencies(turns, technical, projects)
        weak, insufficient = self._weak_points(turns, technical)
        unverifiable = [
            UnverifiableItem(
                turn_id=turn.turn_id, topic=turn.question.target_topic,
                question=_truncate(turn.question.question_text),
                reason=technical[turn.turn_id].reason,
                card_status=technical[turn.turn_id].card_status,
            )
            for turn in turns
            if technical[turn.turn_id].verdict == "UNVERIFIABLE"
        ]
        hints = [
            HintUsage(turn_id=turn.turn_id, question=_truncate(turn.question.question_text),
                      hint_used=True, treated_as_independent_mastery=False)
            for turn in turns if turn.hint_used
        ]
        suggestions = self._suggestions(weak, insufficient, unverifiable, project_summary)
        warnings = self._warnings(tech_summary, project_summary, hints, competencies)
        evidence_refs = _unique_refs(
            ref for evaluation in [*technical.values(), *projects.values()]
            for ref in evaluation.evidence_refs)
        report = InterviewReport(
            session_id=session.session_id,
            generated_at=_now(),
            actual_question_count=len(turns),
            category_ratio=ratio,
            assessed_topics=assessed_topics,
            assessed_technologies=assessed_technologies,
            assessed_intents=assessed_intents,
            follow_up=follow_up,
            technical=tech_summary,
            competencies=competencies,
            project_summary=project_summary,
            weak_points=weak,
            insufficient_items=insufficient,
            unverifiable_items=unverifiable,
            hint_usage=hints,
            practice_suggestions=suggestions,
            warnings=warnings,
            source_turn_ids=[turn.turn_id for turn in turns],
            evidence_refs=evidence_refs,
        )
        report.summary = self._summary(report)
        report.text_review = self.render_text_review(report)
        return report

    # ------------------------------------------------------------------ summaries
    @staticmethod
    def _category_ratio(counts: Counter) -> CategoryRatio:
        fundamental = counts.get("fundamentals", 0)
        project = counts.get("project", 0)
        denominator = fundamental + project
        return CategoryRatio(
            fundamentals=fundamental, project=project,
            algorithm=counts.get("algorithm", 0),
            behavioral=counts.get("behavioral", 0),
            reverse=counts.get("reverse", 0),
            other=counts.get("other", 0),
            actual_fundamentals_share=(fundamental / denominator if denominator else None),
        )

    @staticmethod
    def _follow_up_summary(turns: list[TurnRecord]) -> FollowUpSummary:
        actions = Counter(turn.interview_decision.action for turn in turns)
        main = sum(actions[action] for action in ("ASK_NEW", "SWITCH_TOPIC"))
        return FollowUpSummary(
            main_questions=main,
            follow_up_questions=max(0, len(turns) - main),
            max_observed_depth=max((turn.question.target_depth for turn in turns), default=0),
            rounds=[], by_action=dict(actions),
        )

    @staticmethod
    def _technical_summary(turns: list[TurnRecord],
                           technical: dict[int, TechnicalEvaluation]) -> TechnicalSummary:
        technical_turns = [turn for turn in turns
                           if turn.question.category in TECHNICAL_CATEGORIES]
        counts = Counter(technical[turn.turn_id].verdict for turn in technical_turns)
        correct = counts["CORRECT"]
        partial = counts["PARTIALLY_CORRECT"]
        incorrect = counts["INCORRECT"]
        denominator = correct + partial + incorrect
        eligible = correct + partial + incorrect + counts["INSUFFICIENT"]
        return TechnicalSummary(
            technical_questions=len(technical_turns),
            correct=correct, partially_correct=partial, incorrect=incorrect,
            insufficient=counts["INSUFFICIENT"],
            unverifiable=counts["UNVERIFIABLE"],
            not_applicable=counts["NOT_APPLICABLE"],
            valid_correctness_denominator=denominator,
            correctness_rate=((correct + 0.5 * partial) / denominator
                              if denominator else None),
            verification_coverage=(eligible / len(technical_turns)
                                   if technical_turns else 0.0),
        )

    @staticmethod
    def _project_summary(projects: dict[int, ProjectEvaluation],
                         turns: list[TurnRecord]) -> ProjectSummary:
        selected = list(projects.values())
        counts = Counter(item.authenticity_assessment for item in selected)
        return ProjectSummary(
            project_turns=len(selected),
            answered=sum(1 for item in selected if item.answered_question),
            responsibilities_clear=sum(1 for item in selected
                                       if item.responsibilities_clear),
            design_rationale=sum(1 for item in selected if item.design_rationale),
            implementation_detail=sum(1 for item in selected
                                      if item.implementation_detail),
            edge_cases=sum(1 for item in selected if item.edge_cases),
            result_validation=sum(1 for item in selected if item.result_validation),
            contradictions=sum(1 for item in selected if item.contradictions),
            authenticity_counts=dict(counts),
        )

    # ------------------------------------------------------------------ competencies
    def _competencies(self, turns: list[TurnRecord],
                      technical: dict[int, TechnicalEvaluation],
                      projects: dict[int, ProjectEvaluation]
                      ) -> list[CompetencyEvaluation]:
        result: list[CompetencyEvaluation] = []
        project_turns = [turn for turn in turns if turn.turn_id in projects]
        project_values = [projects[turn.turn_id] for turn in project_turns]
        project_dimensions = sum(item.dimension_count() for item in project_values)
        project_level = ("strong" if project_turns and
                         project_dimensions >= 4 * len(project_turns)
                         else "adequate" if project_values and
                         project_dimensions >= 2 * len(project_values)
                         else "weak")
        result.append(self._competency(
            "project_understanding", "项目理解能力", project_turns,
            ["按职责、设计依据、实现、边界、验证维度观察自述具体性，不判定造假。"],
            project_level,
            refs=[ref for item in project_values for ref in item.evidence_refs],
        ))

        engineering_turns = [
            turn for turn in turns
            if turn.question.assessment_intent in {
                "error_handling", "performance", "result_validation"}
            or (turn.turn_id in projects and (
                projects[turn.turn_id].edge_cases
                or projects[turn.turn_id].result_validation))
        ]
        result.append(self._competency(
            "engineering_practice", "工程实践能力", engineering_turns,
            ["观察异常、性能、验证相关追问与回答。"],
            self._level_from_verdicts(engineering_turns, technical),
            refs=self._turn_refs(engineering_turns, technical),
        ))

        architecture_turns = [
            turn for turn in turns
            if turn.question.assessment_intent in {"architecture", "technology_choice"}]
        result.append(self._competency(
            "architecture_tradeoffs", "架构设计与技术权衡", architecture_turns,
            ["观察选型依据、取舍、适用条件和替代方案。"],
            self._level_from_verdicts(architecture_turns, technical),
            refs=self._turn_refs(architecture_turns, technical),
        ))

        boundary_turns = [
            turn for turn in turns
            if turn.question.assessment_intent == "error_handling"
            or (turn.turn_id in projects and projects[turn.turn_id].edge_cases)]
        result.append(self._competency(
            "error_boundary_handling", "异常及边界处理能力", boundary_turns,
            ["观察失败、超时、降级、重试、容量等边界讨论。"],
            self._level_from_verdicts(boundary_turns, technical),
            refs=self._turn_refs(boundary_turns, technical),
        ))

        expression_turns = list(turns)
        completeness = [turn.answer_analysis.completeness for turn in expression_turns
                        if turn.answer_analysis]
        level = ("strong" if completeness and sum(completeness) / len(completeness) >= 0.75
                 else "adequate" if completeness and sum(completeness) / len(completeness) >= 0.5
                 else "weak" if completeness else "unknown")
        result.append(self._competency(
            "expression_completeness", "表达及回答完整度", expression_turns,
            ["按 C1 AnswerAnalysis 的完整性/相关性观察，不单独作为技术判错依据。"],
            level if len(expression_turns) >= 2 else "unknown",
            refs=self._turn_refs(expression_turns, technical),
        ))
        return result

    @staticmethod
    def _turn_refs(turns: list[TurnRecord],
                   technical: dict[int, TechnicalEvaluation]) -> list[EvidenceRef]:
        refs: list[EvidenceRef] = []
        for turn in turns:
            refs.extend(technical[turn.turn_id].evidence_refs)
            answer = " ".join((turn.candidate_answer or "").split())
            if answer:
                refs.append(EvidenceRef(
                    source_type="CANDIDATE_MESSAGE",
                    source_id=f"turn:{turn.turn_id}",
                    anchor=answer[:80], supporting_text=answer[:500],
                ))
        return _unique_refs(refs)

    @staticmethod
    def _competency(competency: str, label: str, turns: list[TurnRecord],
                    observations: list[str], level: str,
                    *, refs: list[EvidenceRef] | None = None) -> CompetencyEvaluation:
        hinted = [turn.turn_id for turn in turns if turn.hint_used]
        if hinted:
            observations = [*observations,
                            f"提示使用轮次：{', '.join(map(str, hinted))}；"
                            f"提示后的回答不作为独立掌握证据。"]
        if len(turns) < 2:
            return CompetencyEvaluation(
                competency=competency, label=label, status="insufficient_samples",
                level=None, sample_turn_ids=[turn.turn_id for turn in turns],
                evidence_refs=_unique_refs(refs or []),
                observations=[*observations, "样本不足，不生成能力等级。"],
            )
        return CompetencyEvaluation(
            competency=competency, label=label, status="observed",
            level=level if level in {"strong", "adequate", "weak"} else "unknown",
            sample_turn_ids=[turn.turn_id for turn in turns],
            evidence_refs=_unique_refs(refs or []),
            observations=observations,
        )

    @staticmethod
    def _level_from_verdicts(turns: list[TurnRecord],
                             technical: dict[int, TechnicalEvaluation]) -> str:
        verdicts = [technical[turn.turn_id].verdict for turn in turns]
        valid = [verdict for verdict in verdicts
                 if verdict not in {"UNVERIFIABLE", "NOT_APPLICABLE"}]
        if not valid:
            return "unknown"
        good = sum(1 for verdict in valid
                   if verdict in {"CORRECT", "PARTIALLY_CORRECT"})
        if good >= max(2, len(valid) * 0.7):
            return "strong"
        if good >= max(1, len(valid) * 0.4):
            return "adequate"
        return "weak"

    # ------------------------------------------------------------------ weak items
    @staticmethod
    def _weak_points(turns: list[TurnRecord],
                     technical: dict[int, TechnicalEvaluation]
                     ) -> tuple[list[WeakKnowledgePoint], list[WeakKnowledgePoint]]:
        weak: list[WeakKnowledgePoint] = []
        insufficient: list[WeakKnowledgePoint] = []
        for turn in turns:
            evaluation = technical[turn.turn_id]
            if evaluation.verdict in {"PARTIALLY_CORRECT", "INCORRECT"}:
                weak.append(WeakKnowledgePoint(
                    topic=turn.question.target_topic or "综合",
                    turn_ids=[turn.turn_id], verdict=evaluation.verdict,
                    reason=evaluation.reason, evidence_refs=evaluation.evidence_refs,
                    hint_used=turn.hint_used,
                    independent_mastery=not turn.hint_used,
                ))
            elif evaluation.verdict == "INSUFFICIENT":
                insufficient.append(WeakKnowledgePoint(
                    topic=turn.question.target_topic or "综合",
                    turn_ids=[turn.turn_id], verdict="INSUFFICIENT",
                    reason=evaluation.reason, evidence_refs=evaluation.evidence_refs,
                    hint_used=turn.hint_used,
                    independent_mastery=not turn.hint_used,
                ))
        return weak, insufficient

    @staticmethod
    def _suggestions(weak: list[WeakKnowledgePoint],
                     insufficient: list[WeakKnowledgePoint],
                     unverifiable: list[UnverifiableItem],
                     project: ProjectSummary) -> list[PracticeSuggestion]:
        suggestions: list[PracticeSuggestion] = []
        for item in weak[:5]:
            suggestions.append(PracticeSuggestion(
                topic=item.topic,
                reason=f"技术评价为 {item.verdict}，按证据化答案点补强。",
                priority="high" if item.verdict == "INCORRECT" else "medium",
                turn_ids=item.turn_ids, evidence_refs=item.evidence_refs,
            ))
        for item in insufficient[:3]:
            suggestions.append(PracticeSuggestion(
                topic=item.topic, reason="回答信息不足，练习按要点分层表达。",
                priority="medium", turn_ids=item.turn_ids,
                evidence_refs=item.evidence_refs,
            ))
        if unverifiable:
            suggestions.append(PracticeSuggestion(
                topic="可验证性",
                reason="部分技术题缺少可核验证据，复盘时补充版本和出处。",
                priority="low", turn_ids=[item.turn_id for item in unverifiable[:5]],
            ))
        if project.project_turns and (project.edge_cases < project.project_turns
                                      or project.result_validation < project.project_turns):
            suggestions.append(PracticeSuggestion(
                topic="项目表达",
                reason="项目回答补充异常/边界处理和结果验证，不把未提供的细节当成事实。",
                priority="medium",
            ))
        deduped: dict[tuple[str, str], PracticeSuggestion] = {}
        for item in suggestions:
            deduped.setdefault((item.topic, item.reason), item)
        return list(deduped.values())[:8]

    @staticmethod
    def _warnings(tech: TechnicalSummary, project: ProjectSummary,
                  hints: list[HintUsage],
                  competencies: list[CompetencyEvaluation]) -> list[str]:
        warnings: list[str] = []
        if tech.technical_questions and tech.verification_coverage < 0.5:
            warnings.append("技术题验证覆盖率低于 50%，正确率只覆盖可验证子集。")
        if tech.valid_correctness_denominator == 0 and tech.technical_questions:
            warnings.append("没有可进入正确率分母的技术评价。")
        if project.project_turns == 0:
            warnings.append("没有项目题样本，项目能力维度标记为样本不足。")
        if hints:
            warnings.append("存在提示使用；提示后的回答不作为独立掌握证据。")
        if any(item.status == "insufficient_samples" for item in competencies):
            warnings.append("部分能力维度样本不足，未生成能力等级。")
        return warnings

    # ------------------------------------------------------------------ text
    @staticmethod
    def _summary(report: InterviewReport) -> str:
        tech = report.technical
        if report.actual_question_count == 0:
            return "本次面试没有可评价的轮次。"
        rate = ("未生成（可验证分母为 0）" if tech.correctness_rate is None
                else f"{tech.correctness_rate:.0%}")
        return (
            f"本次面试共 {report.actual_question_count} 轮；八股 {report.category_ratio.fundamentals} 道、"
            f"项目 {report.category_ratio.project} 道、算法 {report.category_ratio.algorithm} 道。"
            f"技术题 {tech.technical_questions} 道，其中可验证 {tech.valid_correctness_denominator} 道，"
            f"技术正确率 {rate}，验证覆盖率 {tech.verification_coverage:.0%}。"
            f"项目题 {report.project_summary.project_turns} 道；提示使用 {len(report.hint_usage)} 次；"
            f"无法验证 {len(report.unverifiable_items)} 道。"
        )

    @staticmethod
    def render_text_review(report: InterviewReport) -> str:
        """Preserve the existing text review while the structured report rolls out."""
        lines = ["# 面试复盘", "", report.summary, "", "## 技术评价"]
        tech = report.technical
        lines.append(
            f"- 技术题 {tech.technical_questions} 道；正确 {tech.correct}、部分正确 "
            f"{tech.partially_correct}、错误 {tech.incorrect}、信息不足 {tech.insufficient}、"
            f"无法验证 {tech.unverifiable}。")
        if tech.correctness_rate is not None:
            lines.append(f"- 技术正确率 {tech.correctness_rate:.0%}（仅以可验证技术题为分母）。")
        lines.append(f"- 技术判断覆盖率 {tech.verification_coverage:.0%}。")
        lines.append("")
        lines.append("## 已考察方向")
        lines.append(f"- 主题：{'、'.join(report.assessed_topics) or '无'}。")
        lines.append(f"- 技术标签：{'、'.join(report.assessed_technologies) or '无'}。")
        lines.append("")
        lines.append("## 项目表现")
        project = report.project_summary
        lines.append(
            f"- 项目题 {project.project_turns} 道；职责说明 {project.responsibilities_clear}、"
            f"设计依据 {project.design_rationale}、实现细节 {project.implementation_detail}、"
            f"异常边界 {project.edge_cases}、结果验证 {project.result_validation}。")
        lines.append(f"- {project.note}")
        lines.append("")
        lines.append("## 能力维度")
        for item in report.competencies:
            if item.status == "insufficient_samples":
                lines.append(f"- {item.label}：样本不足。")
            else:
                lines.append(f"- {item.label}：{item.level or 'unknown'}（轮次 "
                             f"{', '.join(map(str, item.sample_turn_ids))}）。")
        lines.append("")
        lines.append("## 薄弱知识点")
        if report.weak_points:
            for item in report.weak_points:
                hint = "；该轮使用过提示，不计为独立掌握" if item.hint_used else ""
                lines.append(f"- {item.topic}：{item.verdict}；轮次 "
                             f"{', '.join(map(str, item.turn_ids))}；{item.reason}{hint}")
        else:
            lines.append("- 没有可归因到已验证证据的薄弱知识点。")
        lines.append("")
        lines.append("## 提示使用")
        if report.hint_usage:
            for item in report.hint_usage:
                lines.append(f"- 轮次 {item.turn_id}：使用过提示。{item.note}")
        else:
            lines.append("- 未使用提示。")
        lines.append("")
        lines.append("## 无法验证")
        if report.unverifiable_items:
            for item in report.unverifiable_items:
                lines.append(f"- 轮次 {item.turn_id} {item.topic}：{item.reason}")
        else:
            lines.append("- 没有记录到无法验证的技术题。")
        lines.append("")
        lines.append("## 后续练习建议")
        for item in report.practice_suggestions:
            lines.append(f"- [{item.priority}] {item.topic}：{item.reason}")
        if not report.practice_suggestions:
            lines.append("- 暂无可执行建议。")
        return "\n".join(lines)
