"""In-memory annotation store for tests and local mode."""

from app.mapper.base_bagu_annotation_mapper import BaseBaguAnnotationMapper
from app.model.bagu_annotation import BaguAnnotation


class MemoryBaguAnnotationMapper(BaseBaguAnnotationMapper):
    def __init__(self) -> None:
        self._items: dict[tuple[str, str], BaguAnnotation] = {}

    def ensure_schema(self) -> None:
        return None

    def get(self, owner_id: str, card_id: str) -> BaguAnnotation | None:
        return self._items.get((owner_id, card_id))

    def list_for_owner(self, owner_id: str) -> list[BaguAnnotation]:
        return [item for (owner, _), item in self._items.items() if owner == owner_id]

    def save(self, annotation: BaguAnnotation) -> BaguAnnotation:
        self._items[(annotation.owner_id, annotation.card_id)] = annotation
        return annotation
