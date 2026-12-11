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

    @abstractmethod
    def save(self, annotation: BaguAnnotation) -> BaguAnnotation: ...

    @abstractmethod
    def set_marked_batch(self, owner_id: str, changes: dict[str, bool], updated_at: datetime) -> None:
        """Atomically set bookmark state while preserving existing notes."""
