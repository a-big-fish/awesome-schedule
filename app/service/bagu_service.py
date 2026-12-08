"""Service layer for standard 八股 Q&A cards."""

from __future__ import annotations

from datetime import datetime
import uuid
from zoneinfo import ZoneInfo

from app.mapper.base_bagu_card_mapper import BaseBaguCardMapper
from app.model.bagu_card import BaguCard, BaguReviewRecord
from app.service.bagu_parser import ParsedDocument


class BaguCardService:
    def __init__(self, mapper: BaseBaguCardMapper) -> None:
        self.mapper = mapper

    def ingest(self, documents: list[ParsedDocument], limit: int | None = None) -> dict:
        seen: dict[str, BaguCard] = {}
        duplicates = 0
        new_cards = 0
        for document in documents:
            for card in document.cards:
                if limit is not None and len(seen) >= limit:
                    break
                existing = seen.get(card.content_hash) or self.mapper.get_by_hash(card.content_hash)
                if existing:
                    duplicates += 1
                    for source in card.source_refs:
                        if source not in existing.source_refs:
                            existing.source_refs.append(source)
                    if not existing.manual_edited:
                        # A verbose secondary-source answer may be longer than a
                        # verified card; never replace verified content with DRAFT.
                        replace_answer = (
                            existing.verification_status != "VERIFIED"
                            or card.verification_status == "VERIFIED"
                        ) and len(card.reference_answer) >= len(existing.reference_answer)
                        if replace_answer:
                            existing.reference_answer = card.reference_answer
                            existing.answer_points = card.answer_points
                        existing.category = card.category
                        existing.domain = card.domain
                        existing.technology = card.technology
                        existing.topic = card.topic
                        existing.subtopic = card.subtopic
                        existing.technical_depth = card.technical_depth
                        existing.difficulty = card.difficulty
                        existing.technical_version = card.technical_version
                    seen[existing.content_hash] = existing
                    continue
                new_cards += 1
                seen[card.content_hash] = card
        inserted = 0
        for card in seen.values():
            self.mapper.upsert(card)
            inserted += 1
        return {"inserted": new_cards, "updated": max(0, inserted - new_cards),
                "duplicates": duplicates, "cards": len(seen),
                "documents": [document.name for document in documents]}

    def get(self, card_id: str) -> BaguCard | None:
        return self.mapper.get(card_id)

    def query(self, **filters) -> list[BaguCard]:
        return self.mapper.query(**filters)

    def technologies(self) -> list[dict]:
        return self.mapper.technologies()

    def progress(self) -> dict:
        return self.mapper.progress()

    def review(self, card_id: str, status: str, reason: str, actor: str = "manual") -> BaguCard:
        card = self.mapper.get(card_id)
        if not card:
            raise LookupError("八股卡片不存在")
        previous = card.verification_status
        card.verification_status = status
        card.manual_edited = True
        card.updated_at = datetime.now(ZoneInfo("Asia/Shanghai"))
        saved = self.mapper.upsert(card)
        self.mapper.add_review(BaguReviewRecord(
            review_id=f"{card_id}-{uuid.uuid4().hex}",
            card_id=card_id, from_status=previous, to_status=status,
            reason=reason, actor=actor,
        ))
        return saved

    def reviews(self, card_id: str) -> list[BaguReviewRecord]:
        return self.mapper.reviews(card_id)

    def save_verified(self, card: BaguCard) -> BaguCard:
        card.updated_at = datetime.now(ZoneInfo("Asia/Shanghai"))
        return self.mapper.upsert(card)
