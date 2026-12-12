"""Persistence boundary for private 八股 annotations."""

from abc import ABC, abstractmethod
from datetime import datetime

from app.model.bagu_annotation import BaguAnnotation


class BaseBaguAnnotationMapper(ABC):
    @abstractmethod
    def ensure_schema(self) -> None: ...

    @abstractmethod
    def get(self, owner_id: str, card_id: str) -> BaguAnnotation | None: ...

    @abstractmethod
    def list_for_owner(self, owner_id: str) -> list[BaguAnnotation]: ...

    def marked_ids(self, owner_id: str) -> list[str]:
        return [item.card_id for item in self.list_for_owner(owner_id) if item.marked]

    def for_cards(self, owner_id: str, card_ids: list[str]) -> list[BaguAnnotation]:
        ids = set(card_ids)
        return [item for item in self.list_for_owner(owner_id) if item.card_id in ids]

    @abstractmethod
    def save(self, annotation: BaguAnnotation) -> BaguAnnotation: ...

    @abstractmethod
    def set_marked_batch(self, owner_id: str, changes: dict[str, bool], updated_at: datetime) -> None:
        """Atomically set bookmark state while preserving existing notes."""
