"""Deterministic offline analysis for interview experiences (task B1)."""

from __future__ import annotations

import hashlib
import re
import uuid
from collections import Counter

from app.model.bagu_card import BaguAnswerPoint  # noqa: F401 - keeps model import surface stable
from app.model.interview_analysis import (
    AssessmentIntent,
    ExperienceAnalysis,
    ExperienceQuality,
    FollowUpRelation,
    QuestionAnalysis,
)
from app.model.interview_experience import InterviewExperience, InterviewQuestion
from app.service.bagu_taxonomy import detect_technology, detect_topic, estimate_depth

ANALYSIS_VERSION = "b1-v1"
RELATION_NAMESPACE = uuid.UUID("8f6f7a7c-2ef1-4c3a-9b1d-3f5a2c6e8d41")
FOLLOWUP_CUES = re.compile(
    r"^(?:那|然后|所以|另外)|继续|接着|如果|你说|你刚|你提到|为什么|怎么解决|如何解决|还有|其他|"
    r"深入|具体|展开|再讲|进一步|追问|这个场景|这种情况",
    re.I,
)
ALGO = re.compile(r"手撕|算法|代码|编程|leetcode|力扣|复杂度|写一个|实现(?:一个)?(?:函数|方法)|"
                  r"动态规划|回溯|二分|排序|链表|二叉树|图论", re.I)
REVERSE = re.compile(r"反问|想问面试官|有什么问题问|给点建议", re.I)
BEHAVIORAL = re.compile(r"自我介绍|职业规划|为什么选择|为什么投递|优缺点|最有成就感|失败经历|"
                         r"团队冲突|如何学习|学习方法|未来规划|为什么现在|为什么离职|为什么跳槽", re.I)
PROJECT = re.compile(r"你的项目|你做的|你负责|你实现|你们项目|实习|项目里|项目中|项目背景|"
                     r"技术选型|为什么用|为什么选择|介绍.*项目|亮点|难点|架构", re.I)


def _normalize(text: str) -> str:
    return re.sub(r"[\s\u3000·•:：,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+", "", (text or "").casefold())


def _hash(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def infer_category(question: InterviewQuestion) -> str:
    text = question.question_text
    if REVERSE.search(text):
        return "reverse"
    if ALGO.search(text):
        return "algorithm"
    if BEHAVIORAL.search(text):
        return "behavioral"
    if PROJECT.search(text):
        return "project"
    if question.category in {"project", "algorithm", "reverse", "fundamentals"}:
        return question.category
    return "other" if len(_normalize(text)) < 6 else "fundamentals"


def assessment_intent(question: str, depth: int) -> AssessmentIntent:
    text = question.casefold()
    if re.search(r"为什么|选型|对比|选择|优缺点", text):
        return "technology_choice"
    if re.search(r"架构|设计|方案|拆分|扩展", text):
        return "architecture"
    if re.search(r"排查|异常|失败|边界|超时|死锁|故障", text):
        return "error_handling"
    if re.search(r"优化|性能|qps|延迟|并发|压力", text):
        return "performance"
    if re.search(r"验证|结果|指标|数据|真实|落地|效果", text):
        return "result_validation"
    if re.search(r"源码|底层|具体实现|内部", text):
        return "source_detail"
    if re.search(r"原理|机制|流程|如何实现", text):
        return "mechanism"
    if re.search(r"怎么用|使用|参数|配置|区别|场景", text):
        return "usage"
    if re.search(r"项目|实习|负责|你做的", text):
        return "project_authenticity"
    return "basic_concept" if depth <= 2 else "mechanism"


def analyze_experience(experience: InterviewExperience,
                       questions: list[InterviewQuestion]) -> ExperienceAnalysis:
    ordered = sorted(questions, key=lambda item: (item.asked_order, item.sibling_order or 0, item.id))
    by_id = {question.id: question for question in ordered}
    analyses: dict[str, QuestionAnalysis] = {}
    for question in ordered:
        domain, technology = detect_technology(question.question_text, None)
        topic, subtopic = detect_topic(question.question_text, technology)
        depth = estimate_depth(question.question_text)
        analyses[question.id] = QuestionAnalysis(
            experience_id=experience.id,
            question_id=question.id,
            original_category=question.category,
            inferred_category=infer_category(question),
            domain=domain,
            technology=technology,
            topic=topic,
            subtopic=subtopic,
            technical_depth=depth,
            assessment_intent=assessment_intent(question.question_text, depth),
            content_hash=_hash(ANALYSIS_VERSION, experience.id, question.id,
                               question.question_text, question.category),
        )

    answers = sum(1 for question in ordered
                  if question.on_site_answer or question.review_answer or question.interviewer_answer)
    orders = [question.asked_order for question in ordered]
    explicit_candidates = sum(
        1 for question in ordered
        if question.parent_question_id in by_id and question.parent_question_id != question.id
    )
    if not ordered or not any(order > 0 for order in orders):
        sequence_quality = "unordered"
    elif len(set(orders)) != len(orders):
        sequence_quality = "partially_ordered"
    elif answers or explicit_candidates:
        sequence_quality = "ordered"
    else:
        # A flat list without answers or explicit relations cannot prove interview order.
        sequence_quality = "unknown"

    categories = Counter(analysis.inferred_category for analysis in analyses.values())
    if len(ordered) >= 8 and answers >= 2 and (categories["reverse"] or categories["algorithm"]):
        completeness = "complete"
    elif len(ordered) >= 3:
        completeness = "partial"
    elif ordered:
        completeness = "sparse"
    else:
        completeness = "unknown"

    duplicate_signature = _hash(*sorted(_normalize(question.question_text) for question in ordered))
    duplicate_group_id = f"dup-{duplicate_signature[:12]}" if ordered else ""

    relations: list[FollowUpRelation] = []
    explicit_parents: set[str] = set()
    for question in ordered:
        parent_id = question.parent_question_id
        if not parent_id or parent_id not in by_id or parent_id == question.id:
            continue
        parent = by_id[parent_id]
        if _creates_cycle(question.id, parent_id, by_id):
            continue
        explicit_parents.add(question.id)
        relations.append(_relation(experience.id, parent, question, "EXPLICIT",
                                   "explicit_parent", ["parent_question_id"],
                                   analyses[question.id].technical_depth - analyses[parent.id].technical_depth,
                                   analyses))

    inferred = related = 0
    unresolved = 0
    for parent, child in zip(ordered, ordered[1:]):
        if child.id in explicit_parents or parent.id == child.id:
            continue
        parent_analysis = analyses[parent.id]
        child_analysis = analyses[child.id]
        same_tech = (parent_analysis.technology == child_analysis.technology
                     and parent_analysis.technology != "general")
        cue = FOLLOWUP_CUES.search(child.question_text)
        depth_gain = child_analysis.technical_depth - parent_analysis.technical_depth
        if same_tech and (cue or depth_gain > 0):
            refs = ["adjacent_order", f"order:{parent.asked_order}->{child.asked_order}",
                    f"topic:{child_analysis.topic}", f"depth_gain:{depth_gain}"]
            if cue:
                refs.append(f"cue:{cue.group(0)}")
            relation_type = "clarification" if depth_gain <= 0 else "semantic_followup"
            relations.append(_relation(experience.id, parent, child, "INFERRED", relation_type,
                                       refs, depth_gain, analyses))
            inferred += 1
        elif same_tech:
            relations.append(_relation(experience.id, parent, child, "RELATED",
                                       "same_topic_adjacent", ["adjacent_order", "same_technology"],
                                       depth_gain, analyses))
            related += 1
        else:
            unresolved += 1

    explicit = sum(1 for relation in relations if relation.evidence_level == "EXPLICIT")
    quality = ExperienceQuality(
        experience_id=experience.id,
        sequence_quality=sequence_quality,
        completeness=completeness,
        duplicate_group_id=duplicate_group_id,
        question_count=len(ordered),
        answer_count=answers,
        explicit_relation_count=explicit,
        inferred_relation_count=inferred,
        related_relation_count=related,
        unresolved_adjacent_count=unresolved,
        reasons=[f"questions={len(ordered)}", f"answers={answers}",
                 f"inferred_requires_cue_or_depth_gain"],
        content_hash=_hash(ANALYSIS_VERSION, experience.id, experience.title or "",
                           *[question.id for question in ordered]),
    )
    return ExperienceAnalysis(quality=quality, questions=list(analyses.values()), relations=relations)


def _creates_cycle(child_id: str, parent_id: str, by_id: dict[str, InterviewQuestion]) -> bool:
    seen = set()
    current = parent_id
    while current:
        if current == child_id or current in seen:
            return True
        seen.add(current)
        question = by_id.get(current)
        current = question.parent_question_id if question else None
    return False


def _relation(experience_id: str, parent: InterviewQuestion, child: InterviewQuestion,
              level: str, relation_type: str, evidence_refs: list[str], depth_gain: int,
              analyses: dict[str, QuestionAnalysis]) -> FollowUpRelation:
    key = _hash(ANALYSIS_VERSION, experience_id, parent.id, child.id, level)
    return FollowUpRelation(
        relation_id=str(uuid.uuid5(RELATION_NAMESPACE, key)),
        experience_id=experience_id,
        parent_question_id=parent.id,
        child_question_id=child.id,
        evidence_level=level,
        evidence_refs=evidence_refs,
        relation_type=relation_type,
        depth_gain=depth_gain,
        content_hash=key,
    )
