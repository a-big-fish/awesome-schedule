"""Stable query service and aggregation orchestrator for company profiles (B2)."""

from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from threading import RLock
from typing import Iterable

from app.mapper.base_company_profile_mapper import BaseCompanyProfileMapper
from app.mapper.base_interview_experience_mapper import BaseInterviewExperienceMapper
from app.mapper.experience_analysis_reader import (
    B1ExperienceAnalysisReader, empty_analysis,
)
from app.model.company_profile import (
    AssessmentIntentPreference, CompanyMatch, CompanyProfile, ProfileRefreshReport,
    ProfileScope, ProfileSnapshot,
)
from app.model.interview_experience import InterviewExperience
from app.service.bagu_taxonomy import detect_technology, estimate_depth
from app.service.company_profile.aggregation import (
    ProfileExperience, ScopeSpec, build_company_profile, depth_bucket,
    profile_fingerprint, question_topic, select_groups,
)
from app.service.company_profile.config import CompanyProfileConfig
from app.service.company_profile.names import normalize_company_key
from app.service.company_profile.normalization import CompanyNormalizationService
from app.service.company_profile.scope import (
    extract_department, normalize_recruitment_type, normalize_role_family,
    normalize_round_family,
)


class CompanyProfileService:
    """Deterministic profile queries for the later Interview Planner.

    The service is intentionally synchronous and offline: no network search, no
    embedding store, and no LLM-generated statistics. A summary layer may later
    verbalise these numbers, but must not invent new ones.
    """

    def __init__(self, experience_mapper: BaseInterviewExperienceMapper,
                 profile_mapper: BaseCompanyProfileMapper,
                 normalization: CompanyNormalizationService,
                 analysis_reader: B1ExperienceAnalysisReader | object | None = None,
                 config: CompanyProfileConfig | None = None) -> None:
        self.experience_mapper = experience_mapper
        self.profile_mapper = profile_mapper
        self.normalization = normalization
        self.analysis_reader = analysis_reader or B1ExperienceAnalysisReader(None)
        self.config = config or CompanyProfileConfig()
        self._cache: list[ProfileExperience] | None = None
        self._cache_key: str | None = None
        self._analysis_warnings: list[str] = []
        self._load_lock = RLock()

    # ------------------------------------------------------------------ loading
    def invalidate_cache(self) -> None:
        self._cache = None
        self._cache_key = None

    def reload_aliases(self) -> None:
        self.normalization.reload()
        self.invalidate_cache()

    def _load_public_experiences(self) -> list[InterviewExperience]:
        seen: set[str] = set()
        items: list[InterviewExperience] = []
        for item in self.experience_mapper.list_public_experiences():
            if not item.is_public or not (item.company or "").strip() or item.id in seen:
                continue
            seen.add(item.id)
            items.append(item)
        return items

    def _revision(self, experiences: list[InterviewExperience]) -> str:
        counts = self.experience_mapper.count_public_questions()
        reader_revision = getattr(self.analysis_reader, "revision", lambda: "none")()
        payload = {
            "experiences": sorted(
                (item.id, item.updated_at.isoformat(), item.company, item.position or "",
                 item.interview_round or "", counts.get(item.id, 0))
                for item in experiences),
            "analysis": reader_revision,
            "normalization": self.normalization.revision(),
        }
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False,
                                         sort_keys=True).encode("utf-8")).hexdigest()

    def _load_profile_experiences(self, *, force: bool = False) -> list[ProfileExperience]:
        with self._load_lock:
            experiences = self._load_public_experiences()
            self.normalization.ensure_seeded({item.company for item in experiences
                                              if item.company})
            revision = self._revision(experiences)
            if not force and self._cache is not None and self._cache_key == revision:
                return self._cache
            questions_by_experience = self.experience_mapper.list_public_questions_bulk(
                [item.id for item in experiences])
            # Match the PostgreSQL public reader's "effective experience" rule:
            # company-only shells without questions or a written feeling are not
            # useful profile samples.
            experiences = [
                item for item in experiences
                if questions_by_experience.get(item.id)
                or (item.feeling or "").strip() or (item.note_text or "").strip()
            ]
            snapshot = self.analysis_reader.load(experiences, questions_by_experience)
            self._analysis_warnings = list(snapshot.warnings)
            items: list[ProfileExperience] = []
            for experience in experiences:
                match = self.normalization.resolve(experience.company or "",
                                                   register_pending=True)
                record = snapshot.for_experience(experience.id)
                analysis = record.analysis if record else empty_analysis(experience.id)
                source = record.source if record else "none"
                quality = analysis.quality
                duplicate_group_id = (quality.duplicate_group_id or "").strip() or \
                    f"unique:{experience.id}"
                role_family = normalize_role_family(experience.position)
                round_family = normalize_round_family(experience.interview_round)
                recruitment_type = normalize_recruitment_type(
                    experience.position or experience.title)
                department = extract_department(match.department_annotation,
                                                experience.position)
                usable = quality.analysis_status == "ANALYZED" and any(
                    question.analysis_status == "ANALYZED" for question in analysis.questions)
                question_text_by_id = {
                    question.id: question.question_text
                    for question in questions_by_experience.get(experience.id, [])
                }
                items.append(ProfileExperience(
                    experience=experience,
                    match=match,
                    analysis=analysis,
                    source=source,
                    role_family=role_family,
                    round_family=round_family,
                    recruitment_type=recruitment_type,
                    department=department,
                    duplicate_group_id=duplicate_group_id,
                    usable=usable,
                    question_text_by_id=question_text_by_id,
                ))
            self._cache = items
            self._cache_key = revision
            return items

    def _entity_versions(self, company_ids: Iterable[str]) -> dict[str, str]:
        versions: dict[str, str] = {}
        for company_id in sorted(set(company_ids)):
            entity = self.normalization.get_entity(company_id)
            versions[company_id] = entity.updated_at.isoformat() if entity else "missing"
        return versions

    # ------------------------------------------------------------------ scopes
    @staticmethod
    def _candidates(match: CompanyMatch, role: str | None, round_value: str | None,
                    department: str | None, recruitment: str | None) -> list[ScopeSpec]:
        company_id = match.company_id
        role = role.strip() if role and role.strip() else None
        round_value = round_value.strip() if round_value and round_value.strip() else None
        if role and role.casefold() in {"all", "全部", "不限"}:
            role = None
        if round_value and round_value.casefold() in {"all", "全部", "不限"}:
            round_value = None
        recruitment = recruitment.strip() if recruitment and recruitment.strip() else None
        if recruitment and recruitment.casefold() in {"all", "全部", "不限"}:
            recruitment = None
        role_family = normalize_role_family(role) if role else "all"
        round_family = normalize_round_family(round_value) if round_value else "all"
        recruitment_type = normalize_recruitment_type(recruitment) if recruitment else "all"
        company = frozenset({company_id})
        department = (department or "").strip() or None
        candidates: list[ScopeSpec] = []
        if role and round_value:
            candidates.append(ScopeSpec("company_role_round", company, role_family,
                                        round_family, recruitment_type, department))
            candidates.append(ScopeSpec("company_same_role", company, role_family,
                                        "all", recruitment_type, department))
            candidates.append(ScopeSpec("cross_company_same_role", None, role_family,
                                        "all", recruitment_type, None))
        elif role:
            candidates.append(ScopeSpec("company_same_role", company, role_family,
                                        "all", recruitment_type, department))
            candidates.append(ScopeSpec("cross_company_same_role", None, role_family,
                                        "all", recruitment_type, None))
        elif round_value:
            candidates.append(ScopeSpec("company_round", company, "all",
                                        round_family, recruitment_type, department))
            candidates.append(ScopeSpec("company_all", company, "all", "all",
                                        recruitment_type, department))
            candidates.append(ScopeSpec("cross_company_all", None, "all", "all",
                                        recruitment_type, None))
        else:
            candidates.append(ScopeSpec("company_all", company, "all", "all",
                                        recruitment_type, department))
            candidates.append(ScopeSpec("cross_company_all", None, "all", "all",
                                        recruitment_type, None))
        candidates.append(ScopeSpec("generic_fundamentals", None, "all", "all",
                                    recruitment_type, None, generic=True))
        deduped: list[ScopeSpec] = []
        seen: set[tuple] = set()
        for item in candidates:
            key = (item.profile_scope, item.company_ids, item.role_family,
                   item.round_family, item.recruitment_type, item.department, item.generic)
            if key not in seen:
                seen.add(key)
                deduped.append(item)
        return deduped

    def _select_scope(self, profile_experiences: list[ProfileExperience],
                      candidates: list[ScopeSpec], *, allow_degrade: bool,
                      degraded: bool) -> tuple[ScopeSpec, list[ProfileExperience], list[str],
                                               ProfileScope | None]:
        first_scope = candidates[0].profile_scope
        start = 1 if degraded and len(candidates) > 1 else 0
        scoped = candidates[start:]
        if not allow_degrade and not degraded:
            spec = candidates[0]
            groups, excluded = select_groups(profile_experiences, spec)
            return spec, groups, excluded, None
        selected: tuple[ScopeSpec, list[ProfileExperience], list[str]] | None = None
        fallback_any: tuple[ScopeSpec, list[ProfileExperience], list[str]] | None = None
        fallback_analyzed: tuple[ScopeSpec, list[ProfileExperience], list[str]] | None = None
        for spec in scoped:
            groups, excluded = select_groups(profile_experiences, spec)
            analyzed = sum(1 for group in groups if group.usable)
            if len(groups) >= self.config.min_scope_samples and analyzed > 0:
                selected = (spec, groups, excluded)
                break
            if groups and fallback_any is None:
                fallback_any = (spec, groups, excluded)
            if analyzed > 0 and fallback_analyzed is None:
                fallback_analyzed = (spec, groups, excluded)
        if selected is None:
            selected = fallback_analyzed or fallback_any
        if selected is None:
            spec = scoped[-1] if scoped else candidates[0]
            selected = (spec, [], [])
        spec, groups, excluded = selected
        degraded_from: ProfileScope | None = None
        if degraded or spec.profile_scope != first_scope:
            degraded_from = first_scope
        return spec, groups, excluded, degraded_from

    @staticmethod
    def _snapshot_key(company_id: str, role_family: str, round_family: str,
                      department: str | None, profile_scope: str,
                      requested_scope: str, recruitment_type: str,
                      profile_version: str) -> str:
        return "|".join((
            company_id, role_family or "all", round_family or "all",
            recruitment_type or "all",
            normalize_company_key(department) if department else "",
            profile_scope, requested_scope or "all", profile_version,
        ))

    @staticmethod
    def _scope_display(value: str | None) -> str:
        return value.strip() if value and value.strip() else "all"

    # ------------------------------------------------------------------ diagnostics
    def dataset_stats(self) -> dict:
        """Aggregate read-only corpus diagnostics for the ops report."""
        items = self._load_profile_experiences()
        evidence = Counter()
        sources = Counter()
        duplicates: set[str] = set()
        topics: set[str] = set()
        for item in items:
            sources[item.source] += 1
            if item.duplicate_group_id and not item.duplicate_group_id.startswith("unique:"):
                duplicates.add(item.dedup_key)
            if item.usable:
                for relation in item.analysis.relations:
                    evidence[relation.evidence_level] += 1
                for question in item.analysis.questions:
                    topic = question_topic(question)
                    if topic:
                        topics.add(topic)
        return {
            "experiences": len(items),
            "analyzed_experiences": sum(1 for item in items if item.usable),
            "unanalyzed_experiences": sum(1 for item in items if not item.usable),
            "companies": len({item.match.company_id for item in items}),
            "pending_company_entities": len({item.match.company_id for item in items
                                             if item.match.status == "pending"}),
            "duplicate_groups": len(duplicates),
            "analysis_sources": dict(sources),
            "relations": dict(evidence),
            "technical_tags": sorted(topics),
        }

    # ------------------------------------------------------------------ queries
    def resolve_company(self, company: str) -> CompanyMatch:
        self.normalization.ensure_seeded()
        return self.normalization.resolve(company, register_pending=True)

    def list_companies(self) -> list:
        self.normalization.ensure_seeded()
        return self.normalization.list_entities()

    def _profile(self, company: str, *, role: str | None, round_value: str | None,
                 department: str | None, recruitment: str | None,
                 allow_degrade: bool, degraded: bool,
                 force: bool) -> CompanyProfile:
        self.normalization.ensure_seeded()
        match = self.normalization.resolve(company, register_pending=True)
        profile_experiences = self._load_profile_experiences(force=force)
        candidates = self._candidates(match, role, round_value, department, recruitment)
        requested_groups, _ = select_groups(profile_experiences, candidates[0])
        requested_analyzed = sum(1 for group in requested_groups if group.usable)
        spec, groups, excluded, degraded_from = self._select_scope(
            profile_experiences, candidates, allow_degrade=allow_degrade, degraded=degraded)
        fingerprint = profile_fingerprint(
            groups=groups, excluded_ids=excluded, match=match, scope=spec,
            config=self.config,
            entity_updated_at=self._entity_versions(
                [match.company_id, *[group.match.company_id for group in groups]]),
        )
        profile_key = self._snapshot_key(
            match.company_id, spec.role_family, spec.round_family, spec.department,
            spec.profile_scope, candidates[0].profile_scope, spec.recruitment_type,
            self.config.profile_version)
        role_scope = self._scope_display(role) if spec.role_family != "all" else "all"
        round_scope = self._scope_display(round_value) if spec.round_family != "all" else "all"
        recruitment_scope = (self._scope_display(recruitment)
                             if spec.recruitment_type != "all" else "all")
        if not force:
            cached = self.profile_mapper.get_profile(profile_key)
            if cached and cached.source_fingerprint == fingerprint:
                profile = cached.profile.model_copy(deep=True)
                # The cached statistics are alias-agnostic; keep the current
                # query's display alias without rebuilding the aggregate.
                profile.company_alias = match.matched_alias
                profile.company_name = match.canonical_name
                profile.role_scope = role_scope
                profile.round_scope = round_scope
                profile.recruitment_scope = recruitment_scope
                profile.department_scope = spec.department
                return profile
        requested_department = (department or "").strip() or None
        actual_department = spec.department
        extra_warnings: list[str] = list(self._analysis_warnings)
        if requested_department and not actual_department:
            extra_warnings.append("department_filter_dropped_for_broader_scope")
        profile = build_company_profile(
            match=match, scope=spec, groups=groups, excluded_duplicate_ids=excluded,
            config=self.config, role_scope=role_scope, round_scope=round_scope,
            recruitment_scope=recruitment_scope,
            department_scope=actual_department, degraded_from=degraded_from,
            requested_scope=candidates[0].profile_scope,
            requested_scope_sample_count=len(requested_groups),
            requested_scope_analyzed_count=requested_analyzed,
            extra_warnings=extra_warnings,
        )
        self.profile_mapper.save_profile(ProfileSnapshot(
            profile_key=profile_key, company_id=match.company_id,
            role_family=spec.role_family, round_family=spec.round_family,
            department=spec.department, profile_scope=spec.profile_scope,
            profile_version=self.config.profile_version,
            source_fingerprint=fingerprint, generated_at=profile.generated_at,
            profile=profile,
        ))
        return profile

    def get_profile(self, company: str, *, role: str | None = None,
                    round: str | None = None, department: str | None = None,
                    recruitment: str | None = None,
                    allow_degrade: bool = True, force: bool = False) -> CompanyProfile:
        """Return the best available profile for one company and optional scope."""
        return self._profile(company, role=role, round_value=round,
                             department=department, recruitment=recruitment,
                             allow_degrade=allow_degrade, degraded=False, force=force)

    def get_cached_profile(self, company: str, *, role: str | None = None,
                           round: str | None = None,
                           department: str | None = None,
                           recruitment: str | None = None) -> CompanyProfile | None:
        """Fast persisted-snapshot read for online interview startup.

        The full ``get_profile`` path recomputes the dataset revision and can be
        expensive on a cold process. A previously generated snapshot is safe to
        use for interview *direction*; callers should still refresh/rebuild in
        the background when they need authoritative profile statistics.
        """
        match = self.normalization.resolve(company, register_pending=False)
        scopes = self._candidates(match, role, round, department, recruitment)
        order = {
            (scope.profile_scope, scope.role_family, scope.round_family): index
            for index, scope in enumerate(scopes) if scope.company_ids
        }
        order.setdefault(("company_all", "all", "all"), len(order))
        order.update({
            (scope.profile_scope, scope.role_family, scope.round_family): len(scopes) + index
            for index, scope in enumerate(scopes) if not scope.company_ids
        })
        compatible = [item for item in self.profile_mapper.list_profiles(match.company_id)
                      if item.profile_version == self.config.profile_version
                      and item.profile.sample_count > 0
                      and (item.profile_scope, item.role_family, item.round_family) in order]
        if not compatible:
            return None
        snapshot = min(
            compatible,
            key=lambda item: (order[(item.profile_scope, item.role_family, item.round_family)],
                              -item.generated_at.timestamp()),
        )
        profile = snapshot.profile.model_copy(deep=True)
        profile.company_alias = match.matched_alias
        profile.company_name = match.canonical_name
        if role and profile.role_scope not in {"all", self._scope_display(role)}:
            profile.warnings.append("cached_profile_scope_mismatch")
        if round and profile.round_scope not in {"all", self._scope_display(round)}:
            profile.warnings.append("cached_profile_scope_mismatch")
        return profile

    def get_degraded_profile(self, company: str, *, role: str | None = None,
                             round: str | None = None,
                             department: str | None = None,
                             recruitment: str | None = None) -> CompanyProfile:
        """Force the next lower scope instead of returning the most specific one."""
        return self._profile(company, role=role, round_value=round,
                             department=department, recruitment=recruitment,
                             allow_degrade=True, degraded=True, force=False)

    def get_assessment_focus(self, company: str, *, role: str | None = None,
                             round: str | None = None, department: str | None = None,
                             recruitment: str | None = None
                             ) -> list[AssessmentIntentPreference]:
        return self.get_profile(company, role=role, round=round,
                                department=department,
                                recruitment=recruitment).preferred_assessment_intents

    def get_follow_up_preferences(self, company: str, *, role: str | None = None,
                                  round: str | None = None, department: str | None = None,
                                  recruitment: str | None = None) -> dict:
        profile = self.get_profile(company, role=role, round=round,
                                   department=department, recruitment=recruitment)
        return {
            "profile_scope": profile.profile_scope,
            "confidence_level": profile.confidence_level,
            "sample_count": profile.sample_count,
            "analysis_coverage": profile.analysis_coverage,
            "patterns": profile.observed_follow_up_patterns,
            "focus": profile.follow_up_focus,
            "warnings": profile.warnings,
        }

    def get_representative_questions(self, company: str, *, role: str | None = None,
                                     round: str | None = None, department: str | None = None,
                                     recruitment: str | None = None,
                                     limit: int | None = None) -> list[dict]:
        profile = self.get_profile(company, role=role, round=round,
                                   department=department, recruitment=recruitment)
        return self.representative_question_details(profile, limit=limit)

    def representative_question_details(self, profile: CompanyProfile,
                                        *, limit: int | None = None) -> list[dict]:
        ids = profile.representative_question_ids
        if limit is not None:
            ids = ids[:max(0, limit)]
        if not ids:
            return []
        questions = self.experience_mapper.list_public_questions_bulk(
            profile.source_experience_ids)
        by_id = {question.id: question for items in questions.values() for question in items}
        selected = [by_id[question_id] for question_id in ids if question_id in by_id]
        relevant = {question.experience_id for question in selected}
        analysis_by_question = {
            analysis.question_id: analysis
            for item in self._cache or () if item.experience.id in relevant
            for analysis in item.analysis.questions
        }
        missing = {question.experience_id for question in selected
                   if question.id not in analysis_by_question}
        if missing:
            experiences = [experience for experience_id in sorted(missing)
                           if (experience := self.experience_mapper.find_public_experience(experience_id))]
            analyzed = self.analysis_reader.load(experiences, questions)
            analysis_by_question.update(
                (question.question_id, question)
                for record in analyzed.records.values()
                for question in record.analysis.questions
            )
        result = []
        for question_id in ids:
            question = by_id.get(question_id)
            if not question:
                continue
            analysis = analysis_by_question.get(question_id)
            text = " ".join((question.question_text or "").split())
            result.append({
                "question_id": question.id,
                "experience_id": question.experience_id,
                "question_text": text[:160],
                "category": question.category,
                "asked_order": question.asked_order,
                "technology": question_topic(analysis) if analysis else None,
                "technical_depth": depth_bucket(analysis.technical_depth) if analysis else None,
            })
        return result

    def plaza_reference_directions(self, company: str, *, role: str | None = None,
                                   round: str | None = None, limit: int = 12) -> list[dict]:
        """Read a small public-plaza batch without building a company profile."""
        if limit <= 0:
            return []
        companies = [company.strip()]
        match = None
        if companies[0]:
            match = self.normalization.resolve(company, register_pending=False)
            if match.canonical_name not in companies:
                companies.append(match.canonical_name)
        elif not role:
            return []

        candidates = {}
        for name in companies:
            rows, _ = self.experience_mapper.list_public_batch(
                name, "newest", 0, 12, q=(role or "") if not name else "")
            for row in rows:
                item = row["experience"]
                if row["question_count"] and item.is_public and (
                        match is None or self.normalization.resolve(
                            item.company or "", register_pending=False).company_id == match.company_id):
                    candidates[item.id] = item

        role_family, round_family = normalize_role_family(role), normalize_round_family(round)
        ordered = sorted(candidates.values(), key=lambda item: (
            bool(role and normalize_role_family(item.position) == role_family),
            bool(round and normalize_round_family(item.interview_round) == round_family),
            item.interviewed_at or item.updated_at,
        ), reverse=True)[:6]
        questions = self.experience_mapper.list_public_questions_bulk([item.id for item in ordered])
        directions = []
        seen = set()
        for item in ordered:
            for question in questions.get(item.id, ()):
                _, technology = detect_technology(question.question_text, None)
                if question.category == "reverse" or technology == "general" or technology in seen:
                    continue
                seen.add(technology)
                directions.append({
                    "question_id": question.id, "experience_id": item.id, "technology": technology,
                    "technical_depth": depth_bucket(estimate_depth(question.question_text)),
                })
                if len(directions) >= limit:
                    return directions
        return directions

    def build_planner_context(self, company: str, *, role: str | None = None,
                              round: str | None = None,
                              department: str | None = None,
                              recruitment: str | None = None) -> dict:
        """Compact, prompt-safe context; never injects raw experiences or notes."""
        profile = self.get_profile(company, role=role, round=round,
                                   department=department, recruitment=recruitment)
        questions = self.representative_question_details(profile, limit=8)
        return {
            "profile_version": profile.profile_version,
            "generated_at": profile.generated_at.isoformat(),
            "company": {
                "company_id": profile.company_id, "company_name": profile.company_name,
                "company_alias": profile.company_alias, "match_status": profile.match_status,
            },
            "scope": {
                "profile_scope": profile.profile_scope, "role_scope": profile.role_scope,
                "round_scope": profile.round_scope,
                "recruitment_scope": profile.recruitment_scope,
                "department_scope": profile.department_scope,
                "requested_scope": profile.requested_scope,
                "requested_scope_sample_count": profile.requested_scope_sample_count,
                "requested_scope_analyzed_count": profile.requested_scope_analyzed_count,
                "degraded_from": profile.degraded_from,
                "scope_note": profile.scope_note,
            },
            "sample_count": profile.sample_count,
            "analysis_coverage": profile.analysis_coverage,
            "confidence_level": profile.confidence_level,
            "confidence_basis": profile.confidence_basis,
            "analysis_source": profile.analysis_source,
            "analysis_versions": profile.analysis_versions,
            "preferred_topics": [
                {"technology": item.technology,
                 "independent_experience_count": item.independent_experience_count,
                 "question_count": item.question_count,
                 "confidence_level": item.confidence_level,
                 "applicable_scope": item.applicable_scope}
                for item in profile.preferred_topics[:10]
            ],
            "preferred_assessment_intents": [
                {"assessment_intent": item.assessment_intent, "label": item.label,
                 "independent_experience_count": item.independent_experience_count,
                 "confidence_level": item.confidence_level,
                 "applicable_scope": item.applicable_scope}
                for item in profile.preferred_assessment_intents[:6]
            ],
            "observed_follow_up_patterns": [
                {"path": item.path,
                 "supporting_experience_count": item.supporting_experience_count,
                 "explicit_evidence_count": item.explicit_evidence_count,
                 "inferred_evidence_count": item.inferred_evidence_count,
                 "depth_gain_distribution": item.depth_gain_distribution,
                 "confidence_level": item.confidence_level,
                 "applicable_scope": item.applicable_scope}
                for item in profile.observed_follow_up_patterns[:8]
            ],
            "representative_questions": questions,
            "warnings": profile.warnings,
        }

    # ------------------------------------------------------------------ refresh
    def _resolve_company_id(self, value: str) -> str:
        entity = self.normalization.get_entity(value)
        if entity:
            return entity.company_id
        return self.normalization.resolve(value, register_pending=True).company_id

    def _canonical_match(self, company_id: str) -> CompanyMatch:
        entity = self.normalization.get_entity(company_id)
        if not entity:
            return CompanyMatch(
                raw_name=company_id, normalized_name=normalize_company_key(company_id),
                company_id=company_id, canonical_name=company_id, match_type="exact",
                status="pending", merge_policy="same_company",
                warnings=["company_entity_missing"],
            )
        return CompanyMatch(
            raw_name=entity.canonical_name,
            normalized_name=normalize_company_key(entity.canonical_name),
            company_id=entity.company_id, canonical_name=entity.canonical_name,
            matched_alias=entity.canonical_name, match_type="exact",
            status=entity.status, merge_policy=entity.merge_policy,
            alias_type="full_name",
            warnings=([w for w in (
                "company_entity_pending" if entity.status != "confirmed" else None,
                "company_alias_pending" if entity.status != "confirmed" else None,
                "separate_recruiting_entity" if entity.merge_policy == "separate_entity" else None,
            ) if w]),
        )

    def refresh(self, company_ids: list[str] | None = None, *,
                force: bool = False) -> ProfileRefreshReport:
        """Incrementally rebuild company-level snapshots, or force a full rebuild.

        Scoped role/round snapshots are rebuilt lazily by ``get_profile`` after the
        underlying public sample fingerprint changes.
        """
        started = time.perf_counter()
        self.invalidate_cache()
        profile_experiences = self._load_profile_experiences(force=True)
        all_company_ids = sorted({item.match.company_id for item in profile_experiences})
        if company_ids is None:
            targets = all_company_ids
        else:
            targets = sorted({self._resolve_company_id(value) for value in company_ids})
        report = ProfileRefreshReport(
            profile_version=self.config.profile_version,
            checked_companies=len(targets),
        )
        if company_ids is None:
            known = set(all_company_ids)
            existing = {item.company_id for item in self.profile_mapper.list_profiles()}
            orphans = sorted(existing - known)
            if orphans:
                report.deleted_snapshots += self.profile_mapper.delete_profiles(orphans)
                report.warnings.append(f"deleted_orphan_company_snapshots={len(orphans)}")
        if force:
            report.deleted_snapshots += self.profile_mapper.delete_profiles(targets)

        for company_id in targets:
            try:
                spec = ScopeSpec("company_all", frozenset({company_id}),
                                 "all", "all", "all", None)
                groups, excluded = select_groups(profile_experiences, spec)
                if not groups:
                    report.deleted_snapshots += self.profile_mapper.delete_profiles([company_id])
                    continue
                match = self._canonical_match(company_id)
                key = self._snapshot_key(company_id, "all", "all", None,
                                         "company_all", "company_all", "all",
                                         self.config.profile_version)
                fingerprint = profile_fingerprint(
                    groups=groups, excluded_ids=excluded, match=match, scope=spec,
                    config=self.config,
                    entity_updated_at=self._entity_versions(
                        [company_id, *[group.match.company_id for group in groups]]),
                )
                cached = self.profile_mapper.get_profile(key)
                if cached and cached.source_fingerprint == fingerprint and not force:
                    report.skipped_companies += 1
                    continue
                profile = build_company_profile(
                    match=match, scope=spec, groups=groups,
                    excluded_duplicate_ids=excluded, config=self.config,
                    role_scope="all", round_scope="all",
                    recruitment_scope="all", department_scope=None,
                    requested_scope="company_all",
                    requested_scope_sample_count=len(groups),
                    requested_scope_analyzed_count=sum(1 for group in groups if group.usable),
                    extra_warnings=list(self._analysis_warnings),
                )
                self.profile_mapper.save_profile(ProfileSnapshot(
                    profile_key=key, company_id=company_id,
                    role_family="all", round_family="all", department=None,
                    profile_scope="company_all",
                    profile_version=self.config.profile_version,
                    source_fingerprint=fingerprint,
                    generated_at=profile.generated_at, profile=profile,
                ))
                report.rebuilt_companies += 1
                if profile.analysis_source in {"b1_on_the_fly", "mixed"}:
                    report.warnings.append("b1_on_the_fly_analysis_used")
            except Exception as exc:  # keep one bad company from blocking the rest
                report.failed_companies.append(f"{company_id}:{type(exc).__name__}")
        report.duration_ms = round((time.perf_counter() - started) * 1000, 1)
        report.warnings.extend(self._analysis_warnings)
        report.warnings = list(dict.fromkeys(report.warnings))
        return report

    def invalidate(self, company_ids: list[str] | None = None) -> int:
        self.invalidate_cache()
        return self.profile_mapper.delete_profiles(company_ids)
