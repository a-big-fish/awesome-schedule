"""Optional AI Provider adapters for the C1 interview engine.

The online interview path has no web/search tool: these adapters only receive
the current interview context and conversation, never search results.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.model.ai_interview import AIInterviewMessage, AIModelConfig
from app.model.interview_engine import AnswerAnalysis, InterviewDecision, InterviewSession, QuestionDraft
from app.service.ai_providers.base import AIInterviewProvider
from app.service.interview_engine import HeuristicAnswerAnalyzer, TemplateInterviewer


class ProviderAnswerAnalyzer:
    def __init__(self, provider: AIInterviewProvider, model_config: AIModelConfig | None = None,
                 fallback: HeuristicAnswerAnalyzer | None = None) -> None:
        self.provider = provider
        self.model_config = model_config
        self.fallback = fallback or HeuristicAnswerAnalyzer()

    async def analyze(self, session: InterviewSession, question: QuestionDraft,
                      answer: str) -> AnswerAnalysis:
        prompt = (
            "只输出 JSON，不要 Markdown。字段：turn_id, response_relevance(0-1), "
            "completeness(0-1), covered_points, missing_points, candidate_claims"
            "(text/quote 必须来自候选人原话), contradictions, follow_up_opportunities"
            "(每条说明追问原因), suggested_action(ASK_NEW/FOLLOW_UP/PROBE/CLARIFY/"
            "CHALLENGE/GIVE_HINT/SWITCH_TOPIC/END_INTERVIEW), suggested_topic, "
            "suggested_depth(1-5), technical_verdict, evidence_refs。"
            "没有可靠标准依据时 technical_verdict 必须是 unverifiable。"
            "follow_up_opportunities 必须具体到候选人回答里的一个对象、数字、动作或假设，"
            "不能只写“继续深挖/补充细节”；candidate_claims.quote 必须逐字来自回答。"
        )
        recent = []
        for record in session.turn_records[-2:]:
            recent.append({"question": record.question.question_text,
                           "answer": record.candidate_answer[-500:]})
        user = (
            f"公司：{session.setup.company}\n岗位：{session.setup.role}\n"
            f"当前问题：{question.question_text}\n类别：{question.category}\n"
            f"技术方向：{question.target_topic}\n候选人回答：{answer}\n"
            f"近期问答：{json.dumps(recent, ensure_ascii=False)}"
        )
        try:
            text = await _collect(self.provider, [
                AIInterviewMessage(role="system", content=prompt),
                AIInterviewMessage(role="user", content=user),
            ], self.model_config)
            payload = _json_object(text)
            analysis = AnswerAnalysis.model_validate(payload)
            analysis.turn_id = session.current_turn + 1
            # C1 must not certify correctness from an LLM alone; C2 evaluates with grounding.
            analysis.technical_verdict = "unverifiable"
            return analysis
        except Exception:
            return await self.fallback.analyze(session, question, answer)


class ProviderInterviewer:
    def __init__(self, provider: AIInterviewProvider, model_config: AIModelConfig | None = None,
                 fallback: TemplateInterviewer | None = None) -> None:
        self.provider = provider
        self.model_config = model_config
        self.fallback = fallback or TemplateInterviewer()

    async def ask(self, session: InterviewSession, decision: InterviewDecision) -> QuestionDraft:
        system = (
            "你是面试官。只输出一个核心问题，可带紧密关联的子问；必须承接候选人上一轮回答；"
            "不改变给定 action/category/target_topic；不提前给答案；不虚构候选人的项目、技术栈或数据；"
            "不自行结束面试；不使用任何联网搜索。"
            "硬性要求：问题中必须明确引用上一轮回答里的至少一个具体对象、数字、动作或假设；"
            "追问必须针对 missing_points/follow_up_opportunities 中的一点，不能只复述回答或改写语序；"
            "不得引入上一轮回答、简历项目和当前目标之外的新系统、新角色、新指标或新事实；"
            "如果上一轮回答已经充分，改问当前目标方向的下一层或新问题，不要硬编故事。"
        )
        recent = []
        for record in session.turn_records[-3:]:
            recent.append({"q": record.question.question_text,
                           "a": record.candidate_answer[-700:]})
        last = session.turn_records[-1].answer_analysis if session.turn_records else None
        analysis = {}
        if last:
            analysis = {
                "missing_points": last.missing_points[:4],
                "follow_up_opportunities": last.follow_up_opportunities[:4],
                "candidate_claims": [claim.quote[:160] for claim in last.candidate_claims[:4]],
                "contradictions": last.contradictions[:3],
                "completeness": last.completeness,
            }
        projects = [project.name for project in session.context.projects[:5]]
        resume_excerpt = "\n".join(session.context.resume_pages.values())[:1800]
        reference_directions = [
            {"technology": item.get("technology", ""),
             "question": (item.get("question_text") or "")[:120]}
            for item in session.context.reference_questions[:6]
        ]
        user = (
            f"公司/岗位：{session.setup.company}/{session.setup.role}\n"
            f"决策：{decision.action}；类别：{decision.category}；"
            f"方向：{decision.target_topic}；深度：{decision.target_depth}\n"
            f"简历项目：{projects}\n"
            f"简历片段（仅作事实边界）：{resume_excerpt}\n"
            f"公司面经方向（只作方向参考，不得照抄或当作候选人事实）："
            f"{json.dumps(reference_directions, ensure_ascii=False)}\n"
            f"近期问答：{json.dumps(recent, ensure_ascii=False)}\n"
            f"上一轮分析：{json.dumps(analysis, ensure_ascii=False)}\n"
            f"行为原因：{decision.reason}\n请直接给出问题。"
        )
        try:
            text = await _collect(self.provider, [
                AIInterviewMessage(role="system", content=system),
                AIInterviewMessage(role="user", content=user),
            ], self.model_config)
            text = text.strip()
            if len(text) < 6:
                raise ValueError("empty question")
            return QuestionDraft(
                question_text=text, category=decision.category,
                assessment_intent=decision.assessment_intent,
                target_topic=decision.target_topic, target_depth=decision.target_depth,
                factual_claims=[], evidence_refs=decision.source_refs,
                question_card_id=decision.question_card_id, source_type="follow_up",
            )
        except Exception:
            return await self.fallback.ask(session, decision)


async def _collect(provider: AIInterviewProvider, messages: list[AIInterviewMessage],
                   model_config: AIModelConfig | None) -> str:
    parts: list[str] = []
    async for chunk in provider.stream(messages, model_config):
        if chunk:
            parts.append(chunk)
    return "".join(parts)


def _json_object(text: str) -> dict[str, Any]:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.I | re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object")
    return json.loads(text[start:end + 1])
