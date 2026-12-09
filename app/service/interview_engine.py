"""Planner, policy and session engine for the mock interview (task C1)."""

from __future__ import annotations

import hashlib
import re
import uuid
from collections import Counter
from datetime import datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from app.model.interview_engine import (
    AgendaItem,
    AnswerAnalysis,
    CandidateClaim,
    InterviewAgenda,
    InterviewBudget,
    InterviewContext,
    InterviewDecision,
    InterviewSession,
    InterviewSetup,
    PersonaConfig,
    ProfileTopic,
    ProjectRef,
    QuestionDraft,
    QuestionSource,
    TurnRecord,
)


class SessionConflict(RuntimeError):
    """Another request committed the session first."""


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


def _hash(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", "", text).casefold().encode("utf-8")).hexdigest()


class InterviewContextBuilder:
    def build(self, setup: InterviewSetup, *, resume_pages: dict[int, str] | None = None,
              profile_topics: list[ProfileTopic] | None = None,
              question_cards: list[dict] | None = None,
              profile_version: str = "", profile_confidence: float = 0.0) -> InterviewContext:
        projects = _extract_projects(resume_pages or {})
        topics = list(profile_topics or [])
        if not topics:
            topics = [
                ProfileTopic(technology="mysql", topic="index", technical_depth=2, confidence=0.0),
                ProfileTopic(technology="network", topic="http", technical_depth=2, confidence=0.0),
                ProfileTopic(technology="os", topic="process_thread", technical_depth=2, confidence=0.0),
            ]
        if not profile_confidence and topics:
            profile_confidence = max(topic.confidence for topic in topics)
        return InterviewContext(
            projects=projects, profile_topics=topics[:12],
            question_cards=list(question_cards or [])[:20],
            profile_version=profile_version, profile_confidence=profile_confidence,
            resume_page_count=len(resume_pages or {}), resume_pages=dict(resume_pages or {}),
        )


def _extract_projects(pages: dict[int, str]) -> list[ProjectRef]:
    projects: list[ProjectRef] = []
    seen: set[str] = set()
    for page, text in sorted(pages.items()):
        for line in text.splitlines():
            candidate = line.strip(" -·•\t")
            if not candidate or len(candidate) > 60 or len(candidate) < 2:
                continue
            if not re.search(r"项目|系统|平台|工具|应用|服务", candidate):
                continue
            if candidate in seen:
                continue
            seen.add(candidate)
            projects.append(ProjectRef(name=candidate, source_ref=f"resume:page:{page}",
                                       evidence=candidate))
            if len(projects) >= 5:
                return projects
    return projects or [ProjectRef(name="候选人简历中的项目", source_ref="resume", evidence="")]


class InterviewPlanner:
    def plan(self, setup: InterviewSetup, context: InterviewContext) -> InterviewAgenda:
        total = setup.question_budget
        knowledge_target = max(1, round(total * setup.knowledge_ratio))
        project_target = total - knowledge_target
        items: list[AgendaItem] = []

        projects = context.projects or [ProjectRef(name="候选人项目经历", source_ref="resume")]
        aspects = [
            ("职责与结果", "project_authenticity"),
            ("技术选型", "technology_choice"),
            ("实现与异常", "error_handling"),
            ("验证与优化", "result_validation"),
            ("架构与扩展", "architecture"),
            ("协作与取舍", "project_authenticity"),
            ("复盘与改进", "result_validation"),
        ]
        for index in range(project_target):
            project = projects[index % len(projects)]
            aspect, intent = aspects[index % len(aspects)]
            items.append(AgendaItem(
                item_id=f"project-{index + 1}", category="project",
                target_topic=f"{project.name}·{aspect}", technology="",
                target_depth=2 if index < project_target / 2 else 3,
                assessment_intent=intent,
                source_refs=[project.source_ref], priority=total - index,
            ))

        knowledge_topics = context.profile_topics
        knowledge_aspects = [
            ("核心原理", "mechanism"), ("使用场景", "usage"),
            ("异常边界", "error_handling"), ("性能优化", "performance"),
            ("版本差异", "usage"), ("选型取舍", "technology_choice"),
        ]
        for index in range(knowledge_target):
            if knowledge_topics:
                topic = knowledge_topics[index % len(knowledge_topics)]
                technology, name, depth = topic.technology, topic.topic, topic.technical_depth
                confidence = topic.confidence
            else:
                technology, name, depth = "general", "基础技术", 2
                confidence = 0.0
            aspect, intent = knowledge_aspects[index % len(knowledge_aspects)]
            provenance = topic.provenance if knowledge_topics else "template"
            refs = [f"direction:{provenance}", f"confidence:{confidence:.2f}"]
            items.append(AgendaItem(
                item_id=f"knowledge-{index + 1}", category="fundamentals",
                target_topic=f"{name}·{aspect}", technology=technology, target_depth=depth,
                assessment_intent=intent,
                source_refs=refs,
                priority=knowledge_target - index,
            ))

        projects = iter(items[:project_target])
        fundamentals = iter(items[project_target:])
        items = []
        for slot in range(1, total + 1):
            # Spread fundamentals across the interview without changing the quota.
            if slot * knowledge_target // total > (slot - 1) * knowledge_target // total:
                items.append(next(fundamentals))
            else:
                items.append(next(projects))
        max_followups = min(4, max(0, setup.max_followups))
        if context.profile_confidence >= 0.5 and context.profile_topics:
            preference = max((topic.followup_preference for topic in context.profile_topics), default=0)
            if preference >= 0.6:
                max_followups = min(4, max_followups + 1)
        max_turns = setup.max_turns or (total + total * max_followups + setup.max_clarifications + 4)
        return InterviewAgenda(
            items=items, total_main_questions=total,
            knowledge_target=knowledge_target, project_target=project_target,
            max_followups=max_followups, max_clarifications=setup.max_clarifications,
            max_turns=max_turns,
            end_conditions=["budget_exhausted", "turn_limit", "candidate_ends", "no_agenda_items"],
        )


class AnswerAnalyzer(Protocol):
    async def analyze(self, session: InterviewSession, question: QuestionDraft,
                      answer: str) -> AnswerAnalysis: ...


class Interviewer(Protocol):
    async def ask(self, session: InterviewSession, decision: InterviewDecision) -> QuestionDraft: ...


class HeuristicAnswerAnalyzer:
    """Offline fallback; deliberately never claims technical correctness."""

    async def analyze(self, session: InterviewSession, question: QuestionDraft,
                      answer: str) -> AnswerAnalysis:
        text = answer.strip()
        question_tokens = set(re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2,}",
                                         question.question_text.casefold()))
        answer_tokens = set(re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2,}", text.casefold()))
        overlap = len(question_tokens & answer_tokens) / max(1, len(question_tokens))
        completeness = min(1.0, len(text) / 240)
        claims = []
        for sentence in re.split(r"[。；;\n]+", text):
            sentence = sentence.strip()
            if len(sentence) >= 8 and re.search(r"我|负责|实现|项目|优化|提升", sentence):
                claims.append(CandidateClaim(
                    claim_id=f"claim-{session.current_turn + 1}-{len(claims) + 1}",
                    text=sentence, quote=sentence,
                    source_turn_id=session.current_turn + 1,
                ))
        missing = [] if completeness >= 0.6 else ["回答较短，缺少背景、做法或结果"]
        followups = []
        if completeness < 0.8:
            if claims:
                followups = [f"围绕“{claims[0].text[:60]}”追问具体做法、边界和验证方式"]
            else:
                followups = ["回答可以继续追问具体做法、指标或边界"]
        return AnswerAnalysis(
            turn_id=session.current_turn + 1,
            response_relevance=min(1.0, 0.3 + overlap),
            completeness=completeness,
            missing_points=missing,
            candidate_claims=claims,
            follow_up_opportunities=followups,
            suggested_action="FOLLOW_UP" if completeness < 0.5 else None,
            technical_verdict="unverifiable",
            evidence_refs=[f"answer_chars:{len(text)}"],
        )


def planned_question_source(decision: InterviewDecision) -> QuestionSource:
    """Identify the evidence that set the question direction, independent of generator."""
    if decision.action not in {"ASK_NEW", "SWITCH_TOPIC"}:
        return "follow_up"
    if "direction:experience" in decision.source_refs:
        return "experience"
    if "direction:profile" in decision.source_refs:
        return "profile"
    if any(ref.startswith("resume:page:") for ref in decision.source_refs):
        return "resume"
    return "template"


class TemplateInterviewer:
    """Deterministic fallback interviewer; never invents candidate facts."""

    async def ask(self, session: InterviewSession, decision: InterviewDecision) -> QuestionDraft:
        topic = decision.target_topic or "简历中的经历"
        last = session.turn_records[-1].answer_analysis if session.turn_records else None
        quote = ""
        if last and last.candidate_claims:
            quote = last.candidate_claims[0].quote.strip()
        elif session.turn_records:
            quote = session.turn_records[-1].candidate_answer.strip()[:80]
        opportunity = ""
        if last and last.follow_up_opportunities:
            opportunity = last.follow_up_opportunities[0]
        elif last and last.missing_points:
            opportunity = last.missing_points[0]

        if decision.action == "CLARIFY":
            text = f"我想确认一下：你刚才提到的“{quote or topic}”具体是指哪一部分？能简单展开吗？"
        elif decision.action == "CHALLENGE":
            text = f"你刚才说到了“{quote or topic}”，这里可能缺少依据，能说明具体数据和你的个人贡献吗？"
        elif decision.action == "GIVE_HINT":
            text = f"可以从原理、实现和边界三个层面想一想“{topic}”。先说说你已经确定的部分。"
        elif decision.action in {"FOLLOW_UP", "PROBE"} and quote:
            focus = opportunity or "这个结论怎么验证、边界在哪里"
            text = f"你刚才提到“{quote[:70]}”。请围绕它具体说明：{focus}？不要泛泛重复背景。"
        elif decision.action in {"FOLLOW_UP", "PROBE"}:
            text = (f"接着刚才的“{topic}”，如果要做深一层，你会怎么处理其中的异常或性能边界？"
                    if decision.category != "project"
                    else f"再具体一点：在“{topic}”里，你个人负责了什么，结果怎么验证？")
        elif decision.category == "project":
            text = f"先介绍“{topic}”：你负责的部分是什么，遇到过什么难点，结果如何验证？"
        else:
            text = f"请讲一下“{topic}”的核心原理或使用场景。"
        return QuestionDraft(
            question_text=text, category=decision.category,
            assessment_intent=decision.assessment_intent, target_topic=topic,
            target_depth=decision.target_depth, factual_claims=[],
            evidence_refs=decision.source_refs, question_card_id=decision.question_card_id,
            source_type=planned_question_source(decision),
        )


def _category_exhausted(session: InterviewSession, category: str) -> bool:
    if category == "project":
        return session.budget.project_asked >= session.agenda.project_target
    if category == "fundamentals":
        return session.budget.knowledge_asked >= session.agenda.knowledge_target
    return False


class InterviewPolicyEngine:
    def decide(self, session: InterviewSession, analysis: AnswerAnalysis) -> InterviewDecision:
        budget = session.budget
        agenda = session.agenda
        if session.phase != "INTERVIEWING":
            return self._end(session, "面试不在进行中")
        if budget.turn_count >= agenda.max_turns:
            return self._end(session, "达到全局轮次上限")
        if budget.effective_asked >= agenda.total_main_questions:
            return self._end(session, "有效考察问题预算已用完")
        if budget.main_asked >= agenda.total_main_questions and not self._has_next_item(session):
            return self._end(session, "主问题预算已用完")

        current = session.current_decision or InterviewDecision(
            action="ASK_NEW", category="project", target_topic="项目经历")
        project_ratio = (budget.project_asked / max(1, agenda.project_target))
        knowledge_ratio = (budget.knowledge_asked / max(1, agenda.knowledge_target))
        preferred = "project" if project_ratio <= knowledge_ratio else "fundamentals"
        next_item = self._next_item(session)

        if analysis.suggested_action == "CLARIFY" and session.clarification_count < agenda.max_clarifications \
                and analysis.response_relevance < 0.65:
            return InterviewDecision(
                action="CLARIFY", category=current.category, target_topic=current.target_topic,
                target_depth=current.target_depth, assessment_intent=current.assessment_intent,
                source_refs=["analyzer:clarify"], reason="回答相关性不足，先澄清再判断",
            )
        if analysis.contradictions and session.persona_config.challenge_level != "low":
            return InterviewDecision(
                action="CHALLENGE", category=current.category, target_topic=current.target_topic,
                target_depth=current.target_depth, assessment_intent=current.assessment_intent,
                source_refs=["analyzer:contradiction"], reason="回答存在有依据的矛盾点",
            )
        if analysis.follow_up_opportunities and session.follow_up_count < agenda.max_followups \
                and analysis.completeness < 0.8 and not _category_exhausted(session, current.category):
            action = "PROBE" if current.category == "project" else "FOLLOW_UP"
            return InterviewDecision(
                action=action, category=current.category, target_topic=current.target_topic,
                target_depth=min(5, current.target_depth + 1),
                assessment_intent=current.assessment_intent, source_refs=["analyzer:follow_up"],
                reason="回答仍有可深挖的具体点：" + "；".join(analysis.follow_up_opportunities[:2]),
            )
        if analysis.technical_verdict in {"incorrect", "partial"} \
                and session.persona_config.hint_policy != "none" and budget.hint_count < 1:
            return InterviewDecision(
                action="GIVE_HINT", category=current.category, target_topic=current.target_topic,
                target_depth=current.target_depth, assessment_intent=current.assessment_intent,
                source_refs=["analyzer:verdict"], reason="回答不完整，给一次有限提示",
            )
        if next_item is None:
            return self._end(session, "没有可继续的议程项")
        category = next_item.category
        if category == "project" and budget.project_asked >= agenda.project_target and budget.knowledge_asked < agenda.knowledge_target:
            category = "fundamentals"
            next_item = self._next_item(session, category="fundamentals") or next_item
        if category == "fundamentals" and budget.knowledge_asked >= agenda.knowledge_target and budget.project_asked < agenda.project_target:
            category = "project"
            next_item = self._next_item(session, category="project") or next_item
        return InterviewDecision(
            action="ASK_NEW", category=category, target_topic=next_item.target_topic,
            target_depth=next_item.target_depth, assessment_intent=next_item.assessment_intent,
            source_refs=next_item.source_refs, question_card_id=None,
            reason=f"按预算切换到{category}",
        )

    @staticmethod
    def _has_next_item(session: InterviewSession) -> bool:
        return session.budget.main_asked < len(session.agenda.items)

    @staticmethod
    def _next_item(session: InterviewSession, category: str | None = None) -> AgendaItem | None:
        for item in session.agenda.items:
            if item.target_topic in session.assessed_topics:
                continue
            if category is None or item.category == category:
                return item
        return None

    @staticmethod
    def _end(session: InterviewSession, reason: str) -> InterviewDecision:
        return InterviewDecision(
            action="END_INTERVIEW", category="other", target_topic="",
            target_depth=1, assessment_intent="other", reason=reason,
        )


class InterviewEngine:
    def __init__(self, store, planner: InterviewPlanner | None = None,
                 policy: InterviewPolicyEngine | None = None,
                 analyzer: AnswerAnalyzer | None = None,
                 interviewer: Interviewer | None = None) -> None:
        self.store = store
        self.planner = planner or InterviewPlanner()
        self.policy = policy or InterviewPolicyEngine()
        self.analyzer = analyzer or HeuristicAnswerAnalyzer()
        self.interviewer = interviewer or TemplateInterviewer()

    async def start(self, owner_id: str, setup: InterviewSetup,
                    context: InterviewContext, session_id: str | None = None) -> InterviewSession:
        agenda = self.planner.plan(setup, context)
        session = InterviewSession(
            session_id=session_id or str(uuid.uuid4()), owner_id=owner_id,
            phase="INTERVIEWING", agenda=agenda,
            budget=InterviewBudget(
                total_main=agenda.total_main_questions,
                knowledge_target=agenda.knowledge_target,
                project_target=agenda.project_target,
            ),
            persona_config=setup.persona, setup=setup,
            profile_version=context.profile_version,
            context=context,
        )
        decision = self.policy.decide(session, AnswerAnalysis(turn_id=1))
        draft = await self.interviewer.ask(session, decision)
        self._consume_main(session, decision)
        self._set_question(session, decision, draft)
        session.phase = "INTERVIEWING"
        self.store.create(session)
        return session

    async def answer(self, owner_id: str, session_id: str, answer: str,
                     request_id: str = "") -> InterviewSession:
        session = self.store.get(session_id, owner_id)
        if not session:
            raise LookupError("面试会话不存在")
        if request_id and session.last_request_id == request_id:
            return session
        if session.phase != "INTERVIEWING":
            raise ValueError("面试已结束，不能继续回答")
        question = session.current_question
        if not question:
            raise ValueError("当前没有待回答的问题")
        analysis = await self.analyzer.analyze(session, question, answer)
        session.candidate_claims.extend(analysis.candidate_claims)
        session.budget.turn_count += 1
        decision = self.policy.decide(session, analysis)
        record = TurnRecord(
            turn_id=session.current_turn + 1, question=question, candidate_answer=answer,
            answer_analysis=analysis, interview_decision=decision,
            request_id=request_id, hint_used=decision.action == "GIVE_HINT",
        )
        session.turn_records.append(record)
        session.last_committed_turn = record.turn_id
        session.current_turn = record.turn_id
        session.last_request_id = request_id

        if decision.action == "END_INTERVIEW":
            session.phase = "FINISHED"
            session.current_question = None
            session.current_decision = decision
        else:
            if decision.action in {"CLARIFY"}:
                session.clarification_count += 1
            elif decision.action in {"FOLLOW_UP", "PROBE", "CHALLENGE"}:
                session.follow_up_count += 1
                self._consume_effective(session, decision)
            elif decision.action == "GIVE_HINT":
                session.budget.hint_count += 1
            if decision.action in {"ASK_NEW", "SWITCH_TOPIC"}:
                self._consume_main(session, decision)
                session.follow_up_count = 0
                session.clarification_count = 0
            draft = await self.interviewer.ask(session, decision)
            digest = _hash(draft.question_text)
            if digest in session.asked_question_hashes and decision.action in {
                    "ASK_NEW", "SWITCH_TOPIC"}:
                decision = self.policy._end(session, "检测到重复问题，提前结束")
                session.phase = "FINISHED"
                session.current_question = None
            else:
                self._set_question(session, decision, draft)
        session.updated_at = _now()
        if not self.store.save(session, expected_version=session.version):
            raise SessionConflict("面试状态已被其他请求更新，请刷新后重试")
        return session

    async def finish(self, owner_id: str, session_id: str) -> InterviewSession:
        session = self.store.get(session_id, owner_id)
        if not session:
            raise LookupError("面试会话不存在")
        session.phase = "FINISHED"
        if session.current_question:
            session.unanswered_question = session.current_question
            session.current_question = None
        session.updated_at = _now()
        if not self.store.save(session, expected_version=session.version):
            raise SessionConflict("面试状态已被其他请求更新")
        return session

    def get(self, owner_id: str, session_id: str) -> InterviewSession | None:
        return self.store.get(session_id, owner_id)

    @staticmethod
    def _set_question(session: InterviewSession, decision: InterviewDecision,
                      draft: QuestionDraft) -> None:
        session.current_decision = decision
        session.current_question = draft
        session.current_topic = draft.target_topic
        digest = _hash(draft.question_text)
        if digest not in session.asked_question_hashes:
            session.asked_question_hashes.append(digest)
        if draft.target_topic and draft.target_topic not in session.assessed_topics:
            session.assessed_topics.append(draft.target_topic)

    @staticmethod
    def _consume_main(session: InterviewSession, decision: InterviewDecision) -> None:
        session.budget.main_asked += 1
        session.budget.effective_asked += 1
        session.agenda_cursor = min(len(session.agenda.items), session.agenda_cursor + 1)
        if decision.category == "project":
            session.budget.project_asked += 1
        elif decision.category == "fundamentals":
            session.budget.knowledge_asked += 1

    @staticmethod
    def _consume_effective(session: InterviewSession, decision: InterviewDecision) -> None:
        """A follow-up with a new assessment target consumes the effective budget."""
        session.budget.effective_asked += 1
        if decision.category == "project":
            session.budget.project_asked += 1
        elif decision.category == "fundamentals":
            session.budget.knowledge_asked += 1
