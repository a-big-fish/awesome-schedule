"""Evidence resolution with source-type trust boundaries (task C2)."""

from __future__ import annotations

import json
from typing import Iterable

from app.model.interview_quality import (
    CompanyEvidence, EvidenceBundle, EvidenceRef, ResolvedEvidence,
)
from app.service.interviewer.text import compact, contains_text, extract_version


def _card_text(card) -> str:
    points = "\n".join(f"{point.point_id} {point.text}" for point in card.answer_points)
    return "\n".join(filter(None, [card.question, card.reference_answer, points,
                                   "\n".join(card.accepted_alternatives)]))


def _company_text(company: CompanyEvidence) -> str:
    return json.dumps(company.model_dump(mode="json"), ensure_ascii=False)


class EvidenceResolver:
    """Resolve IDs and verify that the cited text really supports the claim."""

    def resolve(self, ref: EvidenceRef, bundle: EvidenceBundle) -> ResolvedEvidence:
        resolved = ResolvedEvidence(ref=ref)
        if ref.source_type == "RESUME":
            page = None
            if str(ref.source_id).isdigit():
                page = int(ref.source_id)
            text = bundle.resume_text(page)
            resolved.exists = bool(text)
            resolved.source_version = bundle.resume_version
            resolved.anchor_ok = contains_text(text, ref.anchor, min_chars=4)
            resolved.supporting_text_ok = contains_text(text, ref.supporting_text, min_chars=6)
            resolved.self_reported_ok = resolved.anchor_ok or resolved.supporting_text_ok
            if not resolved.exists:
                resolved.notes.append("resume_page_missing")
        elif ref.source_type == "CANDIDATE_MESSAGE":
            claim = bundle.find_claim(ref.source_id)
            text = f"{claim.text}\n{claim.quote}" if claim else ""
            resolved.exists = claim is not None
            resolved.source_version = f"turn:{claim.source_turn_id}" if claim else ""
            resolved.anchor_ok = contains_text(text, ref.anchor, min_chars=4)
            resolved.supporting_text_ok = contains_text(text, ref.supporting_text, min_chars=6)
            resolved.self_reported_ok = resolved.anchor_ok or resolved.supporting_text_ok
            if not claim:
                resolved.notes.append("candidate_claim_missing")
        elif ref.source_type == "COMPANY_PROFILE":
            company = bundle.find_company(ref.source_id)
            text = _company_text(company) if company else ""
            resolved.exists = company is not None
            resolved.source_version = company.profile_scope if company else ""
            resolved.anchor_ok = contains_text(text, ref.anchor, min_chars=2)
            resolved.supporting_text_ok = contains_text(text, ref.supporting_text, min_chars=6)
            resolved.directional_ok = company is not None and (
                resolved.anchor_ok or resolved.supporting_text_ok)
            if company and not company.is_target_company_scope:
                resolved.notes.append("company_profile_degraded_scope")
            if company and company.sample_count < 3:
                resolved.notes.append("company_profile_small_sample")
            if company and company.confidence_level in {"insufficient", "weak"}:
                resolved.notes.append("company_profile_low_confidence")
        elif ref.source_type == "EXPERIENCE":
            experience = bundle.find_experience(ref.source_id)
            text = "\n".join(experience.questions) if experience else ""
            resolved.exists = experience is not None
            resolved.source_version = experience.source if experience else ""
            resolved.anchor_ok = contains_text(text, ref.anchor, min_chars=4)
            resolved.supporting_text_ok = contains_text(text, ref.supporting_text, min_chars=6)
            resolved.directional_ok = experience is not None and (
                resolved.anchor_ok or resolved.supporting_text_ok)
            if not experience:
                resolved.notes.append("experience_missing")
        elif ref.source_type == "VERIFIED_QUESTION_CARD":
            card = bundle.find_card(ref.source_id)
            text = _card_text(card) if card else ""
            resolved.exists = card is not None
            resolved.source_version = (card.technical_version or card.processing_version
                                       if card else "")
            resolved.anchor_ok = contains_text(text, ref.anchor, min_chars=2)
            resolved.supporting_text_ok = contains_text(text, ref.supporting_text, min_chars=6)
            verified = card is not None and card.verification_status == "VERIFIED"
            if card and card.verification_status != "VERIFIED":
                resolved.notes.append(f"card_status_{card.verification_status.lower()}")
            resolved.technical_ok = bool(verified and (resolved.anchor_ok
                                                       or resolved.supporting_text_ok))
            resolved.directional_ok = card is not None
        elif ref.source_type == "VERIFIED_TECHNICAL_EVIDENCE":
            evidence = bundle.find_technical_evidence(ref.source_id)
            text = (f"{evidence.claim}\n{evidence.supporting_text}" if evidence else "")
            resolved.exists = evidence is not None
            resolved.source_version = (evidence.technical_version or evidence.source_version
                                       if evidence else "")
            resolved.anchor_ok = contains_text(text, ref.anchor, min_chars=2)
            resolved.supporting_text_ok = contains_text(text, ref.supporting_text, min_chars=6)
            verified = evidence is not None and evidence.verification_status == "VERIFIED"
            if evidence and evidence.verification_status != "VERIFIED":
                resolved.notes.append(
                    f"technical_evidence_status_{evidence.verification_status.lower()}")
            resolved.technical_ok = bool(verified and (resolved.anchor_ok
                                                       or resolved.supporting_text_ok))
        elif ref.source_type == "HYPOTHETICAL":
            resolved.exists = bool(ref.supporting_text)
            resolved.hypothetical_ok = bool(ref.supporting_text)
            resolved.source_version = ref.source_version
        return resolved

    def resolve_all(self, refs: Iterable[EvidenceRef],
                    bundle: EvidenceBundle) -> list[ResolvedEvidence]:
        return [self.resolve(ref, bundle) for ref in refs]

    @staticmethod
    def refs_from_ids(ids: Iterable[str], bundle: EvidenceBundle, *,
                      question: str = "", topic: str = "") -> list[EvidenceRef]:
        index = bundle.index()
        known = {"RESUME", "CANDIDATE_MESSAGE", "COMPANY_PROFILE", "EXPERIENCE",
                 "VERIFIED_QUESTION_CARD", "VERIFIED_TECHNICAL_EVIDENCE", "HYPOTHETICAL"}
        refs: list[EvidenceRef] = []
        for raw in ids:
            value = str(raw or "").strip()
            if not value:
                continue
            ref = index.get(value)
            if ref is None and ":" in value:
                source_type, source_id = value.split(":", 1)
                if source_type.upper() in known:
                    ref = EvidenceRef(source_type=source_type.upper(),  # type: ignore[arg-type]
                                      source_id=source_id)
            if ref is None:
                card = bundle.find_card(value)
                evidence = bundle.find_technical_evidence(value)
                company = bundle.find_company(value)
                experience = bundle.find_experience(value)
                if card:
                    ref = EvidenceRef(source_type="VERIFIED_QUESTION_CARD",
                                      source_id=card.card_id)
                elif evidence:
                    ref = EvidenceRef(source_type="VERIFIED_TECHNICAL_EVIDENCE",
                                      source_id=evidence.evidence_id)
                elif company:
                    ref = EvidenceRef(source_type="COMPANY_PROFILE",
                                      source_id=company.company_id)
                elif experience:
                    ref = EvidenceRef(source_type="EXPERIENCE",
                                      source_id=experience.experience_id)
            if ref is None:
                # C1 uses auxiliary refs such as profile:..., analyzer:..., and
                # confidence:...; they are not evidence and must not be treated as
                # unresolved factual sources.
                continue
            refs.append(EvidenceResolver._hydrate(ref, bundle, question=question, topic=topic))
        return refs

    @staticmethod
    def _hydrate(ref: EvidenceRef, bundle: EvidenceBundle, *, question: str = "",
                 topic: str = "") -> EvidenceRef:
        """Fill missing anchor/support from the cited source, never from guesswork."""
        if ref.source_type == "COMPANY_PROFILE":
            company = bundle.find_company(ref.source_id)
            if company:
                topic_value = topic or ref.anchor
                technology = topic_value
                if not technology:
                    technology = next((str(item.get("technology") or "")
                                       for item in company.preferred_topics
                                       if item.get("technology")), "")
                return ref.model_copy(update={
                    "anchor": ref.anchor or technology or company.company_name,
                    "supporting_text": ref.supporting_text or technology
                    or company.company_name,
                })
        elif ref.source_type == "EXPERIENCE":
            experience = bundle.find_experience(ref.source_id)
            if experience:
                anchor = ref.anchor or topic or (experience.questions[0]
                                                 if experience.questions else "")
                return ref.model_copy(update={
                    "anchor": anchor,
                    "supporting_text": ref.supporting_text
                    or (experience.questions[0] if experience.questions else anchor),
                })
        elif ref.source_type == "VERIFIED_QUESTION_CARD":
            card = bundle.find_card(ref.source_id)
            if card:
                point = next((item for item in card.answer_points
                              if item.status == "supported"), None)
                return ref.model_copy(update={
                    "source_version": ref.source_version or card.technical_version
                    or card.processing_version,
                    "anchor": ref.anchor or topic or (point.point_id if point else card.topic),
                    "supporting_text": ref.supporting_text
                    or (point.text if point else card.question),
                })
        elif ref.source_type == "VERIFIED_TECHNICAL_EVIDENCE":
            evidence = bundle.find_technical_evidence(ref.source_id)
            if evidence:
                return ref.model_copy(update={
                    "source_version": ref.source_version or evidence.technical_version
                    or evidence.source_version,
                    "anchor": ref.anchor or topic or evidence.topic,
                    "supporting_text": ref.supporting_text or evidence.claim,
                })
        elif ref.source_type == "RESUME":
            if not ref.anchor and topic:
                return ref.model_copy(update={"anchor": topic})
        elif ref.source_type == "CANDIDATE_MESSAGE":
            claim = bundle.find_claim(ref.source_id)
            if claim and not ref.supporting_text:
                return ref.model_copy(update={
                    "anchor": ref.anchor or claim.quote[:80],
                    "supporting_text": claim.quote[:500],
                })
        return ref

    @staticmethod
    def version_for(ref: EvidenceRef, bundle: EvidenceBundle) -> str:
        if ref.source_type == "VERIFIED_QUESTION_CARD":
            card = bundle.find_card(ref.source_id)
            return (card.technical_version or card.processing_version) if card else ""
        if ref.source_type == "VERIFIED_TECHNICAL_EVIDENCE":
            evidence = bundle.find_technical_evidence(ref.source_id)
            return (evidence.technical_version or evidence.source_version) if evidence else ""
        if ref.source_type == "RESUME":
            return bundle.resume_version
        return ref.source_version

    @staticmethod
    def question_version(question: str) -> str | None:
        return extract_version(question)

    @staticmethod
    def version_matches(question_version: str | None, source_version: str | None) -> bool:
        if not question_version or not source_version:
            return True
        return compact(question_version) == compact(source_version)
