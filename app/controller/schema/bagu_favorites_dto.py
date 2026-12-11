"""Write contract for synchronizing mobile 八股 favorites."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BaguFavoriteChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_id: str = Field(min_length=1, max_length=200)
    marked: bool = Field(strict=True)


class BaguFavoritesSyncInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    changes: list[BaguFavoriteChange] = Field(max_length=50)

    @model_validator(mode="after")
    def unique_cards(self):
        if len({change.card_id for change in self.changes}) != len(self.changes):
            raise ValueError("每张八股卡片只能提交一次收藏状态")
        return self
