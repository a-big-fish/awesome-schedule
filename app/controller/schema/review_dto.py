"""Request contract for the resume review endpoint."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

VersionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
JdText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
RequirementsText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
ModelId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: VersionText
    jd: JdText = ""
    company: ShortText = ""
    role: ShortText = ""
    requirements: RequirementsText = ""
    use_skill: bool = False
    use_experiences: bool = True
    model_id: ModelId | None = None
