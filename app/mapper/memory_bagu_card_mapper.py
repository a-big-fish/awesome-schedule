"""In-memory 八股 card store for tests and local dry runs."""

from app.mapper.base_bagu_card_mapper import BaseBaguCardMapper
from app.model.bagu_card import BaguCard, BaguReviewRecord


class MemoryBaguCardMapper(BaseBaguCardMapper):
    def __init__(self) -> None:
        self.cards: dict[str, BaguCard] = {}
        self.hashes: dict[str, str] = {}
        self.review_rows: list[BaguReviewRecord] = []

    def ensure_schema(self) -> None:
        return None

    def upsert(self, card: BaguCard) -> BaguCard:
        existing = self.get_by_hash(card.content_hash)
        if existing:
            if existing.manual_edited and not card.manual_edited:
                return existing
            card.created_at = existing.created_at
            self.cards[existing.card_id] = card
            return card
        self.cards[card.card_id] = card
        self.hashes[card.content_hash] = card.card_id
        return card

    def get(self, card_id: str) -> BaguCard | None:
        return self.cards.get(card_id)

    def get_by_hash(self, content_hash: str) -> BaguCard | None:
        card_id = self.hashes.get(content_hash)
        return self.cards.get(card_id) if card_id else None

    def query(self, *, category=None, technology=None, topic=None, min_depth=None,
              max_depth=None, status=None, limit=50, offset=0) -> list[BaguCard]:
        cards = sorted(self.cards.values(), key=lambda card: (card.technology, card.technical_depth, card.question))
        for field, value in (("category", category), ("technology", technology),
                             ("topic", topic), ("verification_status", status)):
            if value:
                cards = [card for card in cards if getattr(card, field) == value]
        if min_depth is not None:
            cards = [card for card in cards if card.technical_depth >= min_depth]
        if max_depth is not None:
            cards = [card for card in cards if card.technical_depth <= max_depth]
        return cards[offset:offset + limit]

    def technologies(self) -> list[dict]:
        counts: dict[str, int] = {}
        for card in self.cards.values():
            counts[card.technology] = counts.get(card.technology, 0) + 1
        return [{"technology": key, "count": value} for key, value in sorted(counts.items())]

    def progress(self) -> dict:
        statuses: dict[str, int] = {}
        for card in self.cards.values():
            statuses[card.verification_status] = statuses.get(card.verification_status, 0) + 1
        return {"total": len(self.cards), "by_status": statuses,
                "technologies": {item["technology"]: item["count"] for item in self.technologies()}}

    def add_review(self, review: BaguReviewRecord) -> None:
        self.review_rows.append(review)

    def reviews(self, card_id: str) -> list[BaguReviewRecord]:
        return [review for review in self.review_rows if review.card_id == card_id]

    def all_cards(self, limit: int = 500) -> list[BaguCard]:
        return list(self.cards.values())[:limit]

    def search_page(self, *, q="", technology="", topic="", status="",
                    depth=None, marked_ids=None, limit=24, offset=0, seed=None):
        cards = list(self.cards.values())
        needle = q.casefold()
        selected = []
        marked = set(marked_ids or [])
        for stored_card in cards:
            card = self._plaza_card(stored_card) if seed is not None else stored_card
            if technology and card.technology != technology:
                continue
            if topic and card.topic != topic:
                continue
            if status:
                if card.verification_status != status:
                    continue
            elif card.verification_status == "REJECTED":
                continue
            if depth is not None and card.technical_depth != depth:
                continue
            if marked_ids is not None and card.card_id not in marked:
                continue
            if needle and needle not in f"{card.question}\n{card.reference_answer}".casefold():
                continue
            selected.append(card)
        self._sort_plaza(selected, seed)
        return selected[offset:offset + limit], len(selected)

    def facets(self):
        cards = list(self.cards.values())
        return {
            "technologies": sorted({card.technology for card in cards}),
            "topics": sorted({card.topic for card in cards}),
            "card_count": len(cards),
            "verified_count": sum(1 for card in cards if card.verification_status == "VERIFIED"),
        }
