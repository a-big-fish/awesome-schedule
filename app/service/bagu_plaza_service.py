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
                   page: int = 1, page_size: int = 24, offset: int | None = None,
                   seed: int | None = None, eligible_ids: set[str] | None = None) -> tuple[list[dict], int, int]:
        annotations = self.annotations.list_for_owner(self.owner_id)
        annotation_map = {item.card_id: item for item in annotations}
        marked_ids = [item.card_id for item in annotations if item.marked]
        if marked_only:
            eligible_ids = set(marked_ids) if eligible_ids is None else eligible_ids.intersection(marked_ids)
        if eligible_ids is not None and not eligible_ids:
            return [], 0, len(marked_ids)
        start = (max(1, page) - 1) * page_size if offset is None else offset
        cards, total = self.cards.search_page(
            q=q.strip(), technology=technology, topic=topic, status=status,
            depth=depth, marked_ids=list(eligible_ids) if eligible_ids is not None else None,
            limit=page_size, offset=start, seed=seed,
        )
        return [{"card": card, "annotation": annotation_map.get(card.card_id)}
                for card in cards], total, len(marked_ids)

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

    def sync_favorites(self, changes: dict[str, bool]) -> dict[str, list[str]]:
        """Apply the account's final bookmark states and report absent cards."""
        existing = self.cards.existing_ids(list(changes))
        applied = {card_id: marked for card_id, marked in changes.items() if card_id in existing}
        self.annotations.set_marked_batch(self.owner_id, applied, datetime.now(ZoneInfo("Asia/Shanghai")))
        return {"applied": list(applied), "missing": [card_id for card_id in changes if card_id not in existing]}

    def filters(self) -> dict:
        facets = self.cards.facets()
        annotations = self.annotations.list_for_owner(self.owner_id)
        return {
            "technologies": facets["technologies"],
            "topics": facets["topics"],
            "marked_count": sum(1 for item in annotations if item.marked),
            "card_count": facets["card_count"],
            "verified_count": facets["verified_count"],
        }
