"""Read and annotate the standard 八股 card plaza."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from app.mapper.base_bagu_annotation_mapper import BaseBaguAnnotationMapper
from app.mapper.base_bagu_card_mapper import BaseBaguCardMapper
from app.model.bagu_annotation import BaguAnnotation
from app.model.bagu_card import BaguCard


class BaguPlazaService:
    def __init__(self, cards: BaseBaguCardMapper,
                 annotations: BaseBaguAnnotationMapper, owner_id: str) -> None:
        self.cards = cards
        self.annotations = annotations
        self.owner_id = owner_id

    def list_cards(self, *, q: str = "", technology: str = "", topic: str = "",
                   status: str = "", depth: int | None = None, marked_only: bool = False,
                   page: int = 1, page_size: int = 24) -> tuple[list[dict], int, int]:
        all_cards = self.cards.all_cards(limit=5000)
        annotation_map = {item.card_id: item for item in self.annotations.list_for_owner(self.owner_id)}
        query = q.strip().casefold()
        items: list[tuple[BaguCard, BaguAnnotation | None]] = []
        for card in all_cards:
            annotation = annotation_map.get(card.card_id)
            if marked_only and not (annotation and annotation.marked):
                continue
            if technology and card.technology != technology:
                continue
            if topic and card.topic != topic:
                continue
            if status and card.verification_status != status:
                continue
            if depth is not None and card.technical_depth != depth:
                continue
            haystack = f"{card.question}\n{card.reference_answer}\n{card.technology}\n{card.topic}".casefold()
            if query and query not in haystack:
                continue
            items.append((card, annotation))
        items.sort(key=lambda row: (not (row[1] and row[1].marked), row[0].technology,
                                    row[0].technical_depth, row[0].question))
        total = len(items)
        start = (max(1, page) - 1) * page_size
        return [{"card": card, "annotation": annotation}
                for card, annotation in items[start:start + page_size]], total, len(annotation_map)

    def get(self, card_id: str) -> tuple[BaguCard, BaguAnnotation | None] | None:
        card = self.cards.get(card_id)
        if not card:
            return None
        return card, self.annotations.get(self.owner_id, card_id)

    def annotate(self, card_id: str, *, marked: bool, note: str = "") -> BaguAnnotation:
        if not self.cards.get(card_id):
            raise LookupError("八股卡片不存在")
        annotation = self.annotations.get(self.owner_id, card_id) or BaguAnnotation(
            owner_id=self.owner_id, card_id=card_id)
        annotation.marked = marked
        annotation.note = (note or "").strip()[:2000]
        annotation.updated_at = datetime.now(ZoneInfo("Asia/Shanghai"))
        return self.annotations.save(annotation)

    def filters(self) -> dict:
        cards = self.cards.all_cards(limit=5000)
        technologies = sorted({card.technology for card in cards})
        topics = sorted({card.topic for card in cards})
        annotations = self.annotations.list_for_owner(self.owner_id)
        return {
            "technologies": technologies,
            "topics": topics,
            "marked_count": sum(1 for item in annotations if item.marked),
            "card_count": len(cards),
            "verified_count": sum(1 for card in cards if card.verification_status == "VERIFIED"),
        }
