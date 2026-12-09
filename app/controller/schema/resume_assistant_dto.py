from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator, model_validator


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
TurnText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]


class PracticeTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: TurnText


class ResumeAssistantInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Annotated[str, StringConstraints(max_length=128)] = ""
    action: Literal["start", "answer", "review", "optimize"]
    stream_suggestions: bool = False
    position: ShortText = ""
    focus: ShortText = ""
    reference_experiences: bool = False
    history: list[PracticeTurn] = Field(default_factory=list, max_length=12)
    answer: Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)] = ""
    model_ids: list[Annotated[str, StringConstraints(min_length=1, max_length=64)]] | None = Field(
        default=None, min_length=1, max_length=2,
    )
    mode: Literal["practice", "mock_interview"] = "practice"
    session_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=128)] | None = None
    request_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=128)] | None = None
    mock_config: "MockInterviewConfig | None" = None

    @model_validator(mode="after")
    def validate_model_selection(self):
        if not self.version and (self.mode != "mock_interview" or self.action == "start"):
            raise ValueError("缺少简历版本。")
        if self.stream_suggestions and self.model_ids is None:
            raise ValueError("逐条输出需要选择分析模型。")
        if self.model_ids is not None and (
            self.action != "optimize" or len(set(self.model_ids)) != len(self.model_ids)
        ):
            raise ValueError("简历优化只接受不同的模型配置。")
        if self.mode == "mock_interview":
            if self.action not in {"start", "answer", "review"}:
                raise ValueError("模拟面试只支持 start、answer、review。")
            if self.action == "start" and self.mock_config is None:
                raise ValueError("开始模拟面试需要面试配置。")
            if self.action in {"answer", "review"} and not self.session_id:
                raise ValueError("模拟面试缺少 session_id。")
            if self.action == "answer" and not self.answer:
                raise ValueError("模拟面试回答不能为空。")
        return self


class MockInterviewConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company: ShortText = ""
    role: ShortText = ""
    round: ShortText = ""
    focus: ShortText = ""
    persona_preset: Literal["warm", "robotic", "mismatched"] = "warm"
    question_budget: int = Field(default=20, ge=4, le=60)
    knowledge_ratio: float = Field(default=0.3, gt=0, lt=1)
    max_followups: int = Field(default=2, ge=0, le=5)
    max_clarifications: int = Field(default=2, ge=0, le=5)
    include_algorithm: bool = False
    duration_minutes: int | None = Field(default=None, ge=10, le=180)
    use_llm: bool = True
    reference_experiences: bool = True


class ResumeModelCredentials(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    base_url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]
    api_key: SecretStr

    @field_validator("api_key")
    @classmethod
    def validate_api_key(cls, secret: SecretStr) -> SecretStr:
        key = secret.get_secret_value().strip()
        if not 0 < len(key) <= 4096 or not all(33 <= ord(char) <= 126 for char in key):
            raise ValueError("请填写有效的 API Key。")
        return SecretStr(key)


class ResumeModelInput(ResumeModelCredentials):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

ResumeAssistantInput.model_rebuild()
