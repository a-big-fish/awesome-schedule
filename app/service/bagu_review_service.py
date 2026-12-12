"""Spaced-repetition scheduling for the standard 八股 card plaza."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.mapper.base_bagu_review_mapper import BaseBaguReviewMapper
from app.model.bagu_review_state import BaguReviewState

RATINGS = ("again", "hard", "good", "easy")
EASE_INITIAL = 2.5
EASE_MIN = 1.3
EASE_MAX = 3.0


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class BaguReviewService:
    """Keep one account's Ebbinghaus schedule for shared cards.

    The first review of a card starts from ``interval_days = 0``; every rating
    then grows from at least one day, so a card never stays due immediately.
    Whole days are rounded up, which keeps ``hard`` from stalling at one day.
    Only ``again`` lowers ``ease`` today; the 3.0 ceiling is reserved for a
    later promotion rule.
    """

    def __init__(self, reviews: BaseBaguReviewMapper, owner_id: str) -> None:
        self.reviews = reviews
        self.owner_id = owner_id

    def state(self, card_id: str) -> BaguReviewState | None:
        return self.reviews.get(self.owner_id, card_id)

    def list_states(self, *, due_only: bool = False) -> dict[str, BaguReviewState]:
        """Return reviewed cards for this account, optionally limited to due cards."""
        now = _now()
        return {
            state.card_id: state for state in self.reviews.list_for_user(self.owner_id)
            if state.review_count > 0
            and (not due_only or state.next_review_at is not None and state.next_review_at <= now)
        }

    def review(self, card_id: str, rating: str) -> BaguReviewState:
        """Record one review and return the updated schedule."""
        if rating not in RATINGS:
            raise ValueError("复习评分必须是 again、hard、good 或 easy")
        state = self.reviews.get(self.owner_id, card_id) or BaguReviewState(
            card_id=card_id, user_id=self.owner_id, ease=EASE_INITIAL)
        now = _now()
        base = max(1, state.interval_days)
        ease = state.ease
        if rating == "again":
            interval = 1
            ease = ease - 0.2
        elif rating == "hard":
            interval = math.ceil(base * 1.2)
        elif rating == "good":
            interval = math.ceil(base * ease)
        else:
            interval = math.ceil(base * ease * 1.3)
        state.review_count += 1
        state.last_reviewed_at = now
        state.interval_days = max(1, int(interval))
        state.ease = min(EASE_MAX, max(EASE_MIN, ease))
        state.next_review_at = now + timedelta(days=state.interval_days)
        state.updated_at = now
        return self.reviews.save(state)
