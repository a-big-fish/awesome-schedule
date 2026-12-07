"""Per-user annotations for the standard 八股 card plaza."""

from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


class BaguAnnotation(BaseModel):
    """A private bookmark/note attached to a globally shared card."""

    model_config = ConfigDict(extra="ignore")

    owner_id: str
    card_id: str
    marked: bool = False
    note: str = Field(default="", max_length=2000)
    updated_at: datetime = Field(default_factory=_now)
