"""Persistence boundary for private 八股 review schedules."""

from abc import ABC, abstractmethod

from app.model.bagu_review_state import BaguReviewState


class BaseBaguReviewMapper(ABC):
    @abstractmethod
    def ensure_schema(self) -> None: ...

    @abstractmethod
    def get(self, user_id: str, card_id: str) -> BaguReviewState | None: ...

    @abstractmethod
    def list_for_user(self, user_id: str) -> list[BaguReviewState]: ...

    @abstractmethod
    def save(self, state: BaguReviewState) -> BaguReviewState: ...
