"""In-memory review schedule store for tests and local mode."""

from app.mapper.base_bagu_review_mapper import BaseBaguReviewMapper
from app.model.bagu_review_state import BaguReviewState


class MemoryBaguReviewMapper(BaseBaguReviewMapper):
    def __init__(self) -> None:
        self._items: dict[tuple[str, str], BaguReviewState] = {}

    def ensure_schema(self) -> None:
        return None

    def get(self, user_id: str, card_id: str) -> BaguReviewState | None:
        return self._items.get((user_id, card_id))

    def list_for_user(self, user_id: str) -> list[BaguReviewState]:
        return [item for (owner, _), item in self._items.items() if owner == user_id]

    def save(self, state: BaguReviewState) -> BaguReviewState:
        self._items[(state.user_id, state.card_id)] = state
        return state
