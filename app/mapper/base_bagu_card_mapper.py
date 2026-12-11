"""Storage boundary for standard 八股 cards."""

from abc import ABC, abstractmethod
from hashlib import md5

from app.model.bagu_card import BaguCard, BaguReviewRecord
from app.service.bagu_taxonomy import LEGACY_TAXONOMY_TOPICS, repair_card_taxonomy


class BaseBaguCardMapper(ABC):
    @abstractmethod
    def ensure_schema(self) -> None: ...

    @abstractmethod
    def upsert(self, card: BaguCard) -> BaguCard: ...

    @abstractmethod
    def get(self, card_id: str) -> BaguCard | None: ...

    def existing_ids(self, card_ids: list[str]) -> set[str]:
        return {card_id for card_id in card_ids if self.get(card_id) is not None}

    @abstractmethod
    def get_by_hash(self, content_hash: str) -> BaguCard | None: ...

    @abstractmethod
    def query(self, *, category: str | None = None, technology: str | None = None,
              topic: str | None = None, min_depth: int | None = None,
              max_depth: int | None = None, status: str | None = None,
              limit: int = 50, offset: int = 0) -> list[BaguCard]: ...

    @abstractmethod
    def technologies(self) -> list[dict]: ...

    @abstractmethod
    def progress(self) -> dict: ...

    @abstractmethod
    def add_review(self, review: BaguReviewRecord) -> None: ...

    @abstractmethod
    def reviews(self, card_id: str) -> list[BaguReviewRecord]: ...

    @abstractmethod
    def all_cards(self, limit: int = 500) -> list[BaguCard]: ...

    def search_page(self, *, q: str = "", technology: str = "", topic: str = "",
                    status: str = "", depth: int | None = None,
                    marked_ids: list[str] | None = None,
                    limit: int = 24, offset: int = 0,
                    seed: int | None = None) -> tuple[list[BaguCard], int]:
        """Filtered page for the plaza without loading every card payload."""
        cards = self.all_cards(limit=5000)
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
            haystack = f"{card.question}\n{card.reference_answer}".casefold()
            if needle and needle not in haystack:
                continue
            selected.append(card)
        self._sort_plaza(selected, seed)
        return selected[offset:offset + limit], len(selected)

    def _plaza_card(self, card: BaguCard) -> BaguCard:
        if card.topic not in LEGACY_TAXONOMY_TOPICS:
            return card
        source_review_only = card.manual_edited and {
            review.actor for review in self.reviews(card.card_id)
        } == {"user_provided_source"}
        return repair_card_taxonomy(card, source_review_only=source_review_only)

    @staticmethod
    def _sort_plaza(cards: list[BaguCard], seed: int | None) -> None:
        if seed is None:
            cards.sort(key=lambda card: (card.technology, card.technical_depth, card.question))
        else:
            cards.sort(key=lambda card: (
                md5(f"{seed}:{card.card_id}".encode(), usedforsecurity=False).hexdigest(), card.card_id,
            ))

    def facets(self) -> dict:
        cards = self.all_cards(limit=5000)
        return {
            "technologies": sorted({card.technology for card in cards}),
            "topics": sorted({card.topic for card in cards}),
            "card_count": len(cards),
            "verified_count": sum(1 for card in cards if card.verification_status == "VERIFIED"),
        }
