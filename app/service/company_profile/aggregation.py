"""Deterministic aggregation of public interview experiences into company profiles (B2).

Weighting rules:
* every independent experience contributes at most one unit to a topic / intent /
  follow-up path, regardless of how many questions it contains;
* duplicate groups from B1 quality are collapsed to one representative;
* unanalyzed experiences are excluded from denominators rather than treated as
  "topic absent";
* EXPLICIT and INFERRED follow-up relations are counted separately, while RELATED
  and UNKNOWN never enter real follow-up statistics.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.model.company_profile import (
    AssessmentIntentPreference, CompanyMatch, CompanyProfile, FollowUpFocus,
    FollowUpPattern, PreferredTopic, ProfileScope,
)
from app.model.interview_analysis import ExperienceAnalysis, FollowUpRelation, QuestionAnalysis
from app.model.interview_experience import InterviewExperience
from app.service.company_profile.config import (
    SCOPE_LABELS, CompanyProfileConfig, cap_level, confidence_for_support,
)
from app.service.company_profile.names import normalize_company_key
from app.service.company_profile.scope import department_matches


GENERAL_TAGS = {"general", "unknown", "none", "-", ""}
INTENT_LABELS = {
    "basic_concept": "基础概念",
    "usage": "使用方式",
    "mechanism": "原理机制",
    "source_detail": "源码/底层细节",
    "technology_choice": "技术选型",
    "architecture": "架构设计",
    "project_authenticity": "项目真实性",
    "error_handling": "异常与故障处理",
    "performance": "性能优化",
    "result_validation": "结果验证",
    "other": "其他",
}


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


@dataclass
class ProfileExperience:
    """One public experience plus the B1 analysis and scope metadata."""

    experience: InterviewExperience
    match: CompanyMatch
    analysis: ExperienceAnalysis
    source: str
    role_family: str
    round_family: str
    recruitment_type: str
    department: str | None
    duplicate_group_id: str
    usable: bool
    question_text_by_id: dict[str, str] = field(default_factory=dict)

    @property
    def dedup_key(self) -> str:
        # Keep the same duplicate signature in different companies/roles separate:
        # a copied question list is not evidence that a company shares another's data.
        return f"{self.match.company_id}:{self.duplicate_group_id}"

    @property
    def event_at(self) -> datetime:
        return self.experience.interviewed_at or self.experience.created_at


@dataclass(frozen=True)
class ScopeSpec:
    profile_scope: ProfileScope
    company_ids: frozenset[str] | None
    role_family: str = "all"
    round_family: str = "all"
    recruitment_type: str = "all"
    department: str | None = None
    generic: bool = False


@dataclass
class _PatternAccumulator:
    supporting_groups: set[str] = field(default_factory=set)
    source_experience_ids: set[str] = field(default_factory=set)
    explicit_evidence_count: int = 0
    inferred_evidence_count: int = 0
    approved_evidence_count: int = 0
    pending_evidence_count: int = 0
    occurrence_count: int = 0
    depth_gains: Counter = field(default_factory=Counter)
    relation_types: set[str] = field(default_factory=set)
    evidence_refs: set[str] = field(default_factory=set)


@dataclass
class _FocusAccumulator:
    supporting_groups: set[str] = field(default_factory=set)
    source_experience_ids: set[str] = field(default_factory=set)
    explicit_evidence_count: int = 0
    inferred_evidence_count: int = 0
    depth_gains: list[int] = field(default_factory=list)


def question_topic(question: QuestionAnalysis) -> str | None:
    for value in (question.technology, question.topic):
        cleaned = (value or "").strip()
        if cleaned and cleaned.casefold() not in GENERAL_TAGS:
            return cleaned
    return None


def depth_bucket(depth: int | None) -> str:
    if depth is None:
        return "unknown"
    if depth <= 2:
        return "basic"
    if depth == 3:
        return "intermediate"
    return "advanced"


def depth_rank(depth: int | None) -> int:
    return {"unknown": 0, "basic": 1, "intermediate": 2, "advanced": 3}.get(
        depth_bucket(depth), 0)


def _is_fundamentals(question: QuestionAnalysis) -> bool:
    return question.inferred_category == "fundamentals" or question.original_category == "fundamentals"


def included_questions(profile_experience: ProfileExperience, generic: bool) -> list[QuestionAnalysis]:
    if not profile_experience.usable:
        return []
    questions = [question for question in profile_experience.analysis.questions
                 if question.analysis_status == "ANALYZED"]
    if generic:
        return [question for question in questions if _is_fundamentals(question)]
    return questions


def _completeness_rank(profile_experience: ProfileExperience) -> int:
    quality = profile_experience.analysis.quality
    return {"complete": 3, "partial": 2, "sparse": 1, "unknown": 0}.get(
        quality.completeness, 0)


def _representative_key(profile_experience: ProfileExperience) -> tuple:
    return (
        0 if profile_experience.usable else 1,
        -_completeness_rank(profile_experience),
        -len(profile_experience.analysis.questions),
        profile_experience.event_at,
        profile_experience.experience.id,
    )


def select_groups(profile_experiences: list[ProfileExperience], scope: ScopeSpec
                  ) -> tuple[list[ProfileExperience], list[str]]:
    """Filter to one scope and collapse duplicate groups to representatives."""
    filtered = []
    for item in profile_experiences:
        if not item.experience.is_public:
            continue
        if scope.company_ids is not None and item.match.company_id not in scope.company_ids:
            continue
        if scope.role_family != "all" and item.role_family != scope.role_family:
            continue
        if scope.round_family != "all" and item.round_family != scope.round_family:
            continue
        if scope.recruitment_type != "all" and item.recruitment_type != scope.recruitment_type:
            continue
        if scope.department and not scope.generic and not department_matches(
                scope.department, item.department):
            continue
        filtered.append(item)
    grouped: dict[str, list[ProfileExperience]] = defaultdict(list)
    for item in filtered:
        grouped[item.dedup_key].append(item)
    representatives: list[ProfileExperience] = []
    excluded: list[str] = []
    for group in grouped.values():
        chosen = min(group, key=_representative_key)
        representatives.append(chosen)
        excluded.extend(item.experience.id for item in group if item is not chosen)
    representatives.sort(key=lambda item: (item.event_at, item.experience.id), reverse=True)
    return representatives, sorted(excluded)


def _stale_ratio(groups: list[ProfileExperience], stale_after_days: int,
                 now: datetime) -> float:
    cutoff = now - timedelta(days=stale_after_days)
    dated = [item for item in groups if item.event_at]
    if not dated:
        return 0.0
    stale = sum(1 for item in dated if item.event_at < cutoff)
    return stale / len(dated)


def _aggregate_source(groups: list[ProfileExperience]) -> tuple[str, str]:
    sources = {item.source for item in groups if item.usable}
    if not sources:
        return "none", "none"
    if len(sources) == 1:
        source = next(iter(sources))
    else:
        source = "mixed"
    if "b1_on_the_fly" in sources:
        return source, "b1_on_the_fly"
    if "fixture" in sources:
        return source, "fixture"
    return source, source


def _topic_confidence(count: int, *, coverage: float, source: str, scope: ProfileScope,
                      config: CompanyProfileConfig, stale_ratio: float,
                      alias_pending: bool) -> str:
    level, _ = confidence_for_support(
        count, coverage=coverage, source=source, scope=scope, config=config,
        stale_ratio=stale_ratio, alias_pending=alias_pending)
    return level


def _depth_gain_bucket(value: int | None) -> str:
    if value is None:
        return "unknown"
    if value <= 0:
        return "0"
    if value >= 3:
        return "3+"
    return str(value)


def _relation_edge(relation: FollowUpRelation) -> bool:
    return relation.evidence_level in {"EXPLICIT", "INFERRED"} and \
        relation.review_status != "rejected"


def _collect_follow_up_paths(
    group: ProfileExperience,
    questions: list[QuestionAnalysis],
    patterns: dict[tuple[str, ...], _PatternAccumulator],
    focus: dict[str, _FocusAccumulator],
    counters: dict[str, int],
    *,
    generic: bool = False,
) -> None:
    by_id = {question.question_id: question for question in questions}
    all_ids = {question.question_id for question in group.analysis.questions}
    topic_by_id = {question.question_id: question_topic(question)
                   for question in questions if question_topic(question)}
    relations = [relation for relation in group.analysis.relations
                 if _relation_edge(relation)]
    for relation in relations:
        parent_known = relation.parent_question_id in by_id
        child_known = relation.child_question_id in by_id
        if not parent_known or not child_known:
            # In a generic-fundamentals scope, project/algorithm relations are
            # intentionally out of scope, not "unresolved".
            if generic and (relation.parent_question_id in all_ids
                            or relation.child_question_id in all_ids):
                continue
            counters["unresolved"] += 1
            continue
        parent_topic = topic_by_id.get(relation.parent_question_id)
        child_topic = topic_by_id.get(relation.child_question_id)
        if not parent_topic or not child_topic:
            counters["unresolved"] += 1
            continue
        parent_focus = focus.setdefault(parent_topic, _FocusAccumulator())
        parent_focus.supporting_groups.add(group.experience.id)
        parent_focus.source_experience_ids.add(group.experience.id)
        if relation.evidence_level == "EXPLICIT":
            parent_focus.explicit_evidence_count += 1
        else:
            parent_focus.inferred_evidence_count += 1
        parent_focus.depth_gains.append(int(relation.depth_gain or 0))

    usable_edges = [relation for relation in relations
                    if relation.parent_question_id in topic_by_id
                    and relation.child_question_id in topic_by_id]
    children: dict[str, list[FollowUpRelation]] = defaultdict(list)
    child_ids: set[str] = set()
    for relation in usable_edges:
        children[relation.parent_question_id].append(relation)
        child_ids.add(relation.child_question_id)
    roots = [question_id for question_id in children if question_id not in child_ids]
    if not roots:
        roots = list(children)

    seen_paths: set[tuple[str, ...]] = set()

    def record(path: list[str], edges: list[FollowUpRelation]) -> None:
        key = tuple(path)
        if len(key) < 2 or key in seen_paths:
            return
        seen_paths.add(key)
        accumulator = patterns.setdefault(key, _PatternAccumulator())
        accumulator.supporting_groups.add(group.experience.id)
        accumulator.source_experience_ids.add(group.experience.id)
        accumulator.occurrence_count += 1
        for edge in edges:
            if edge.evidence_level == "EXPLICIT":
                accumulator.explicit_evidence_count += 1
            else:
                accumulator.inferred_evidence_count += 1
            if edge.review_status == "approved":
                accumulator.approved_evidence_count += 1
            elif edge.review_status == "pending":
                accumulator.pending_evidence_count += 1
            accumulator.depth_gains[_depth_gain_bucket(edge.depth_gain)] += 1
            accumulator.relation_types.add(edge.relation_type)
            accumulator.evidence_refs.update(edge.evidence_refs[:4])

    # Every observed edge is a two-topic path on its own. The walk below adds
    # longer progression chains without replacing the local edge evidence.
    for relation in usable_edges:
        record([topic_by_id[relation.parent_question_id],
                topic_by_id[relation.child_question_id]], [relation])

    def walk(question_id: str, path: list[str], edges: list[FollowUpRelation]) -> None:
        if len(edges) >= 3:
            return
        for relation in children.get(question_id, []):
            child_topic = topic_by_id.get(relation.child_question_id)
            if not child_topic:
                continue
            next_path = [*path, child_topic]
            next_edges = [*edges, relation]
            record(next_path, next_edges)
            walk(relation.child_question_id, next_path, next_edges)

    for root in roots:
        topic = topic_by_id.get(root)
        if topic:
            walk(root, [topic], [])


def profile_fingerprint(*, groups: list[ProfileExperience], excluded_ids: list[str],
                        match: CompanyMatch, scope: ScopeSpec,
                        config: CompanyProfileConfig, entity_updated_at: dict[str, str]) -> str:
    """Hash every input that can change the generated profile."""
    payload = {
        "profile_version": config.profile_version,
        "config": config.as_dict(),
        "company": {
            "id": match.company_id, "canonical_name": match.canonical_name,
            "status": match.status, "merge_policy": match.merge_policy,
            # Query-time alias spelling must not invalidate statistics; alias
            # confirmation status does affect confidence and is kept here.
            "alias_confirmed": "company_alias_pending" not in match.warnings,
        },
        "scope": {
            "profile_scope": scope.profile_scope, "company_ids": sorted(scope.company_ids)
            if scope.company_ids is not None else None,
            "role_family": scope.role_family, "round_family": scope.round_family,
            "recruitment_type": scope.recruitment_type,
            "department": scope.department, "generic": scope.generic,
        },
        "entities": entity_updated_at,
        "groups": [
            {
                "experience_id": group.experience.id,
                "company_id": group.match.company_id,
                "updated_at": group.experience.updated_at.isoformat(),
                "duplicate_group_id": group.duplicate_group_id,
                "dedup_key": group.dedup_key,
                "source": group.source,
                "role_family": group.role_family,
                "round_family": group.round_family,
                "department": group.department,
                "quality_hash": group.analysis.quality.content_hash,
                "questions": sorted(
                    (question.question_id, question.content_hash,
                     question.analysis_version, question.analysis_status)
                    for question in group.analysis.questions),
                "relations": sorted(
                    (relation.relation_id, relation.content_hash, relation.evidence_level,
                     relation.review_status, relation.analysis_version)
                    for relation in group.analysis.relations),
            }
            for group in groups
        ],
        "excluded_duplicate_ids": sorted(excluded_ids),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def build_company_profile(
    *,
    match: CompanyMatch,
    scope: ScopeSpec,
    groups: list[ProfileExperience],
    excluded_duplicate_ids: list[str],
    config: CompanyProfileConfig,
    role_scope: str,
    round_scope: str,
    recruitment_scope: str,
    department_scope: str | None,
    degraded_from: ProfileScope | None = None,
    requested_scope: ProfileScope | None = None,
    requested_scope_sample_count: int = 0,
    requested_scope_analyzed_count: int = 0,
    extra_warnings: list[str] | None = None,
) -> CompanyProfile:
    now = _now()
    sample_count = len(groups)
    analyzed = [group for group in groups if group.usable]
    analyzed_count = len(analyzed)
    coverage = analyzed_count / sample_count if sample_count else 0.0
    # Generic fundamentals exclude questions outside that scope; experiences with
    # no in-scope question are "not applicable", not a zero-topic denominator.
    topic_eligible_count = sum(
        1 for group in analyzed if included_questions(group, scope.generic))
    stale_ratio = _stale_ratio(groups, config.stale_after_days, now)
    alias_pending = (match.status == "pending" or "company_alias_pending" in match.warnings)
    analysis_source, confidence_source = _aggregate_source(groups)

    # ---------------------------------------------------------------- topics
    topic_groups: dict[str, set[str]] = defaultdict(set)
    topic_questions: Counter = Counter()
    topic_depths: dict[str, Counter] = defaultdict(Counter)
    depth_distribution: Counter = Counter()
    domains: set[str] = set()
    intent_groups: dict[str, set[str]] = defaultdict(set)
    intent_questions: Counter = Counter()

    for group in analyzed:
        questions = included_questions(group, scope.generic)
        group_topics: set[str] = set()
        group_intents: set[str] = set()
        for question in questions:
            depth_distribution[depth_bucket(question.technical_depth)] += 1
            domain = (question.domain or "").strip()
            if domain and domain.casefold() not in GENERAL_TAGS:
                domains.add(domain)
            topic = question_topic(question)
            if topic:
                group_topics.add(topic)
                topic_questions[topic] += 1
                topic_depths[topic][depth_bucket(question.technical_depth)] += 1
            intent = (question.assessment_intent or "other").strip()
            if intent:
                group_intents.add(intent)
                intent_questions[intent] += 1
        for topic in group_topics:
            topic_groups[topic].add(group.experience.id)
        for intent in group_intents:
            intent_groups[intent].add(group.experience.id)

    preferred_topics = [
        PreferredTopic(
            technology=topic,
            independent_experience_count=len(ids),
            eligible_experience_count=topic_eligible_count,
            question_count=topic_questions[topic],
            applicable_scope=scope.profile_scope,
            confidence_level=_topic_confidence(
                len(ids), coverage=coverage, source=confidence_source,
                scope=scope.profile_scope, config=config, stale_ratio=stale_ratio,
                alias_pending=alias_pending),
            depth_distribution=dict(topic_depths[topic]),
            source_experience_ids=sorted(ids),
        )
        for topic, ids in topic_groups.items()
    ]
    preferred_topics.sort(key=lambda item: (
        -item.independent_experience_count, -item.question_count,
        item.technology.casefold()))
    preferred_topics = preferred_topics[:config.max_topics]

    preferred_intents = [
        AssessmentIntentPreference(
            assessment_intent=intent,
            label=INTENT_LABELS.get(intent, intent),
            independent_experience_count=len(ids),
            eligible_experience_count=topic_eligible_count,
            question_count=intent_questions[intent],
            applicable_scope=scope.profile_scope,
            confidence_level=_topic_confidence(
                len(ids), coverage=coverage, source=confidence_source,
                scope=scope.profile_scope, config=config, stale_ratio=stale_ratio,
                alias_pending=alias_pending),
            source_experience_ids=sorted(ids),
        )
        for intent, ids in intent_groups.items()
    ]
    preferred_intents.sort(key=lambda item: (
        -item.independent_experience_count, -item.question_count,
        str(item.assessment_intent)))

    # ---------------------------------------------------------------- follow-up
    patterns: dict[tuple[str, ...], _PatternAccumulator] = {}
    focus: dict[str, _FocusAccumulator] = {}
    counters = {"unresolved": 0}
    for group in analyzed:
        questions = included_questions(group, scope.generic)
        if questions:
            _collect_follow_up_paths(group, questions, patterns, focus, counters,
                                     generic=scope.generic)

    observed_patterns: list[FollowUpPattern] = []
    for path, accumulator in patterns.items():
        support_count = len(accumulator.supporting_groups)
        explicit = accumulator.explicit_evidence_count
        inferred = accumulator.inferred_evidence_count
        total_evidence = explicit + inferred
        explicit_ratio = explicit / total_evidence if total_evidence else None
        level, _ = confidence_for_support(
            support_count, coverage=coverage, source=confidence_source,
            scope=scope.profile_scope, config=config, stale_ratio=stale_ratio,
            alias_pending=alias_pending,
            inferred_only=explicit == 0 and inferred > 0,
            explicit_ratio=explicit_ratio)
        warnings: list[str] = []
        if explicit == 0 and inferred > 0:
            warnings.append("inferred_evidence_only")
        if support_count <= 1:
            warnings.append("single_experience_support")
        observed_patterns.append(FollowUpPattern(
            path=list(path),
            relation_type="mixed" if len(accumulator.relation_types) > 1 else
            next(iter(accumulator.relation_types), "unknown"),
            supporting_experience_count=support_count,
            eligible_experience_count=topic_eligible_count,
            explicit_evidence_count=explicit,
            inferred_evidence_count=inferred,
            approved_evidence_count=accumulator.approved_evidence_count,
            pending_evidence_count=accumulator.pending_evidence_count,
            occurrence_count=accumulator.occurrence_count,
            depth_gain_distribution=dict(accumulator.depth_gains),
            applicable_scope=scope.profile_scope,
            confidence_level=level,
            source_experience_ids=sorted(accumulator.source_experience_ids),
            evidence_refs=sorted(accumulator.evidence_refs)[:config.max_evidence_refs],
            warnings=warnings,
        ))
    observed_patterns.sort(key=lambda item: (
        -item.supporting_experience_count, -item.explicit_evidence_count,
        -item.occurrence_count, tuple(item.path)))
    all_pattern_count = len(observed_patterns)
    all_has_explicit = any(item.explicit_evidence_count for item in observed_patterns)
    all_has_inferred = any(item.inferred_evidence_count for item in observed_patterns)
    observed_patterns = observed_patterns[:config.max_patterns]

    follow_up_focus: list[FollowUpFocus] = []
    for technology, accumulator in focus.items():
        support_count = len(accumulator.supporting_groups)
        explicit = accumulator.explicit_evidence_count
        inferred = accumulator.inferred_evidence_count
        total = explicit + inferred
        explicit_ratio = explicit / total if total else None
        level, _ = confidence_for_support(
            support_count, coverage=coverage, source=confidence_source,
            scope=scope.profile_scope, config=config, stale_ratio=stale_ratio,
            alias_pending=alias_pending,
            inferred_only=explicit == 0 and inferred > 0,
            explicit_ratio=explicit_ratio)
        follow_up_focus.append(FollowUpFocus(
            technology=technology,
            supporting_experience_count=support_count,
            eligible_experience_count=topic_eligible_count,
            explicit_evidence_count=explicit,
            inferred_evidence_count=inferred,
            average_depth_gain=(sum(accumulator.depth_gains) / len(accumulator.depth_gains)
                                if accumulator.depth_gains else None),
            applicable_scope=scope.profile_scope,
            confidence_level=level,
            source_experience_ids=sorted(accumulator.source_experience_ids),
        ))
    follow_up_focus.sort(key=lambda item: (
        -item.supporting_experience_count, -item.explicit_evidence_count,
        item.technology.casefold()))
    follow_up_focus = follow_up_focus[:config.max_topics]

    # ------------------------------------------------------- representative questions
    topic_support = {topic: len(ids) for topic, ids in topic_groups.items()}
    representative_pool: list[tuple[tuple, str]] = []
    for group in analyzed:
        candidates = []
        for question in included_questions(group, scope.generic):
            question_text = group.question_text_by_id.get(question.question_id, "")
            if question.inferred_category == "reverse" or not question_text.strip():
                continue
            topic = question_topic(question)
            if not topic:
                continue
            candidates.append(((
                topic_support.get(topic, 0),
                depth_rank(question.technical_depth),
                question.question_id,
            ), question.question_id))
        if candidates:
            representative_pool.append(max(candidates))
        elif included_questions(group, scope.generic):
            # Fall back to the deepest available non-reverse question.
            fallback = [
                question for question in included_questions(group, scope.generic)
                if question.inferred_category != "reverse"
                and group.question_text_by_id.get(question.question_id, "").strip()
            ]
            if fallback:
                best = max(fallback, key=lambda question: depth_rank(question.technical_depth))
                representative_pool.append((
                    (0, depth_rank(best.technical_depth), best.question_id),
                    best.question_id,
                ))
    representative_pool.sort(key=lambda item: item[0], reverse=True)
    representative_question_ids = [question_id for _, question_id in
                                   representative_pool[:config.max_questions]]

    # ---------------------------------------------------------------- time
    time_distribution: Counter = Counter()
    recruitment_distribution: Counter = Counter()
    for group in groups:
        time_distribution[group.event_at.astimezone(
            ZoneInfo("Asia/Shanghai")).strftime("%Y-%m")] += 1
        recruitment_distribution[group.recruitment_type] += 1
    latest = max((group.event_at for group in groups), default=None)

    # ---------------------------------------------------------------- confidence
    level, basis = confidence_for_support(
        sample_count, coverage=coverage, source=confidence_source,
        scope=scope.profile_scope, config=config, stale_ratio=stale_ratio,
        alias_pending=alias_pending)
    if analyzed_count == 0:
        level = "insufficient"
        basis.append("no_analyzed_experiences")
    elif 0 < sample_count < config.min_scope_samples:
        level = cap_level(level, "weak")
        basis.append("sample_below_scope_threshold")
    if degraded_from:
        basis.append(f"degraded_from={degraded_from}")

    # ---------------------------------------------------------------- warnings
    warnings = list(extra_warnings or [])
    warnings.extend(match.warnings)
    if analysis_source == "mixed":
        warnings.append("mixed_analysis_sources")
    if "b1_on_the_fly" in analysis_source or confidence_source == "b1_on_the_fly":
        warnings.append("b1_analysis_not_persisted")
    if sample_count and coverage < config.coverage_floor:
        warnings.append("analysis_coverage_low")
    if sample_count < config.min_scope_samples:
        warnings.append("sample_below_scope_threshold")
    if scope.profile_scope.startswith("cross_company"):
        warnings.append("cross_company_scope_not_target_evidence")
    if scope.profile_scope == "generic_fundamentals":
        warnings.append("generic_fundamentals_requires_resume")
    if degraded_from:
        warnings.append("degraded_scope")
    if all_has_inferred:
        warnings.append("inferred_follow_up_evidence_present")
    if analyzed_count and all_pattern_count == 0:
        warnings.append("no_follow_up_evidence")
    if all_pattern_count and not all_has_explicit:
        warnings.append("no_explicit_follow_up_evidence")
    if analyzed_count and not preferred_topics:
        warnings.append("no_technical_tags")
    if excluded_duplicate_ids:
        warnings.append("duplicate_experiences_excluded")
    if sample_count == 0:
        warnings.append("no_public_samples")
    warnings = list(dict.fromkeys(warnings))

    scope_note = f"画像范围：{SCOPE_LABELS.get(scope.profile_scope, scope.profile_scope)}。"
    if scope.profile_scope.startswith("cross_company"):
        scope_note += " 这是跨公司聚合，不代表目标公司的真实考察偏好。"
    elif scope.profile_scope == "generic_fundamentals":
        scope_note += " 这是通用八股画像，需结合候选人简历个性化，不代表任何目标公司偏好。"
    if department_scope:
        scope_note += f" 部门/事业群筛选：{department_scope}。"
    if recruitment_scope and recruitment_scope != "all":
        scope_note += f" 招聘类型筛选：{recruitment_scope}。"
    if degraded_from and requested_scope:
        if requested_scope_sample_count < config.min_scope_samples:
            scope_note += (
                f" 目标层级（{SCOPE_LABELS.get(requested_scope, requested_scope)}）"
                f"独立样本 {requested_scope_sample_count} 篇，低于工程门槛 "
                f"{config.min_scope_samples} 篇，已按顺序降级。")
        else:
            scope_note += (
                f" 目标层级（{SCOPE_LABELS.get(requested_scope, requested_scope)}）"
                f"已有 {requested_scope_sample_count} 篇样本；本次按调用方要求返回下一级范围。")
    if sample_count < config.min_scope_samples:
        scope_note += f" 当前层级独立样本仅 {sample_count} 篇，低于工程门槛 {config.min_scope_samples} 篇。"

    return CompanyProfile(
        company_id=match.company_id,
        company_name=match.canonical_name,
        role_scope=role_scope or "all",
        round_scope=round_scope or "all",
        recruitment_scope=recruitment_scope or "all",
        department_scope=department_scope,
        sample_count=sample_count,
        analysis_coverage=round(coverage, 4),
        profile_scope=scope.profile_scope,
        confidence_level=level,
        preferred_topics=preferred_topics,
        preferred_assessment_intents=preferred_intents,
        observed_follow_up_patterns=observed_patterns,
        representative_question_ids=representative_question_ids,
        source_experience_ids=sorted(group.experience.id for group in groups),
        generated_at=now,
        profile_version=config.profile_version,
        requested_scope=requested_scope,
        requested_scope_sample_count=requested_scope_sample_count,
        requested_scope_analyzed_count=requested_scope_analyzed_count,
        company_alias=match.matched_alias,
        match_status=match.status,
        role_family=scope.role_family,
        round_family=scope.round_family,
        analysis_source=analysis_source,
        analysis_versions=sorted({group.analysis.quality.analysis_version
                                  for group in analyzed if group.analysis.quality.analysis_version}),
        analyzed_experience_count=analyzed_count,
        unanalyzed_experience_count=max(0, sample_count - analyzed_count),
        domain_coverage_count=len(domains),
        technical_depth_distribution={
            key: depth_distribution[key] for key in ("basic", "intermediate", "advanced")
            if depth_distribution[key]
        },
        time_distribution=dict(sorted(time_distribution.items())),
        recruitment_type_distribution=dict(sorted(recruitment_distribution.items())),
        latest_experience_at=latest,
        follow_up_focus=follow_up_focus,
        excluded_duplicate_experience_ids=sorted(excluded_duplicate_ids),
        unresolved_follow_up_relation_count=counters["unresolved"],
        warnings=warnings,
        scope_note=scope_note,
        requires_resume_context=scope.profile_scope == "generic_fundamentals",
        degraded_from=degraded_from,
        confidence_basis=basis,
    )
