"""Persistence boundary for private 八股 annotations."""

from abc import ABC, abstractmethod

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
