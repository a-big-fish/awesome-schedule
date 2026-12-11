"""Per-account spaced-repetition state for the standard 八股 cards."""

from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class BaguReviewState(BaseModel):
    """One account's Ebbinghaus/SM-2 schedule for a globally shared card.

    The card content stays global; only the schedule is private to ``user_id``.
    ``interval_days`` is the current gap in whole days and ``next_review_at`` is
    the moment the card becomes due again.
    """

    model_config = ConfigDict(extra="ignore")

    card_id: str
    user_id: str
    review_count: int = Field(default=0, ge=0)
    last_reviewed_at: datetime | None = None
    next_review_at: datetime | None = None
    ease: float = Field(default=2.5, ge=1.3, le=3.0)
    interval_days: int = Field(default=0, ge=0)
    updated_at: datetime = Field(default_factory=_now)
