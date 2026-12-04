"""Bounded numeric performance reports with optional anonymous chain IDs."""

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.performance import CLIENT_METRICS, DRAFT_CORRECTION, NODE_LABELS, TRACE_ID_PATTERN


class PerformanceSample(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    node: str
    metric: str
    duration: float = Field(ge=0, le=600000)
    status: int = Field(default=200, ge=0, le=599)
    correction_mask: int | None = Field(default=None, ge=0, le=7)
    trace_id: str | None = Field(default=None, pattern=TRACE_ID_PATTERN)

    @model_validator(mode="after")
    def validate_correction(self):
        if self.duration > 120000 and (self.node, self.metric) != ("windows_update", "update_download"):
            raise ValueError("性能样本超过允许的时长")
        if self.metric == DRAFT_CORRECTION:
            if (self.correction_mask is None or self.duration != 0 or self.status != 200
                    or self.node not in {"voice_interpret", "event_interpret"}):
                raise ValueError("日程修正样本无效")
        elif self.correction_mask is not None:
            raise ValueError("日程修正只能用于草稿指标")
        return self

    @field_validator("node")
    @classmethod
    def known_node(cls, value):
        if value not in NODE_LABELS:
            raise ValueError("未知性能节点")
        return value

    @field_validator("metric")
    @classmethod
    def known_metric(cls, value):
        if value not in CLIENT_METRICS:
            raise ValueError("未知性能指标")
        return value

    @field_validator("status")
    @classmethod
    def valid_status(cls, value):
        if 0 < value < 100:
            raise ValueError("状态码无效")
        return value


class PerformanceBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    samples: list[PerformanceSample] = Field(min_length=1, max_length=20)
