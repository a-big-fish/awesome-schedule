"""In-memory annotation store for tests and local mode."""

from datetime import datetime
from threading import Lock

from app.mapper.base_bagu_annotation_mapper import BaseBaguAnnotationMapper
from app.model.bagu_annotation import BaguAnnotation


class MemoryBaguAnnotationMapper(BaseBaguAnnotationMapper):
    def __init__(self) -> None:
        self._lock = Lock()
        self._items: dict[tuple[str, str], BaguAnnotation] = {}

    def ensure_schema(self) -> None:
        return None

    def get(self, owner_id: str, card_id: str) -> BaguAnnotation | None:
        with self._lock:
            item = self._items.get((owner_id, card_id))
            return item.model_copy() if item else None

    def list_for_owner(self, owner_id: str) -> list[BaguAnnotation]:
        with self._lock:
            return [item.model_copy() for (owner, _), item in self._items.items() if owner == owner_id]

    def save(self, annotation: BaguAnnotation) -> BaguAnnotation:
        with self._lock:
            self._items[(annotation.owner_id, annotation.card_id)] = annotation.model_copy()
        return annotation

    def set_marked_batch(self, owner_id: str, changes: dict[str, bool], updated_at: datetime) -> None:
        with self._lock:
            updated = {}
            for card_id, marked in changes.items():
                key = owner_id, card_id
                item = self._items.get(key)
                if item is None:
                    updated[key] = BaguAnnotation(
                        owner_id=owner_id, card_id=card_id, marked=marked, updated_at=updated_at,
                    )
                elif item.marked != marked:
                    updated[key] = item.model_copy(update={"marked": marked, "updated_at": updated_at})
            self._items.update(updated)
