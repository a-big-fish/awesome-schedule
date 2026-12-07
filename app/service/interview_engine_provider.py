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
        )
        user = (
            f"公司：{session.setup.company}\n岗位：{session.setup.role}\n"
            f"当前问题：{question.question_text}\n类别：{question.category}\n"
            f"技术方向：{question.target_topic}\n候选人回答：{answer}\n"
            f"近期回答：{[record.candidate_answer[-200:] for record in session.turn_records[-2:]]}"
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
        )
        last_answer = session.turn_records[-1].candidate_answer if session.turn_records else "（首题）"
        user = (
            f"公司/岗位：{session.setup.company}/{session.setup.role}\n"
            f"决策：{decision.action}；类别：{decision.category}；"
            f"方向：{decision.target_topic}；深度：{decision.target_depth}\n"
            f"候选人上一轮回答：{last_answer[-1000:]}\n"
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
