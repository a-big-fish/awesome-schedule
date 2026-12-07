"""Storage boundary for standard 八股 cards."""

from abc import ABC, abstractmethod

from app.model.bagu_card import BaguCard, BaguReviewRecord


class BaseBaguCardMapper(ABC):
    @abstractmethod
    def ensure_schema(self) -> None: ...

    @abstractmethod
    def upsert(self, card: BaguCard) -> BaguCard: ...

    @abstractmethod
    def get(self, card_id: str) -> BaguCard | None: ...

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
