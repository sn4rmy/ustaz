from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AgentName = Literal["teacher", "examiner", "mentor"]


# Admin view of an item: the only response in the API that has the answer key.
class AdminItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic_id: int
    type: str
    prompt: str
    answer_key: str
    difficulty: int
    ordered: bool
    source: Literal["bank", "generated"]


class GenerateItemsIn(BaseModel):
    count: int = Field(ge=1, le=5)
    difficulty: int = Field(ge=1, le=3)


class GenerateItemsOut(BaseModel):
    created: list[AdminItemOut]
    # Proposed by the model but failed the check in the sandbox.
    rejected: int


# Calls outside a study session (item generation) have no session and user.
class TraceOut(BaseModel):
    id: int
    session_id: int | None
    user_email: str | None
    agent: str
    model: str | None
    tokens_in: int
    tokens_out: int
    latency_ms: int
    created_at: datetime
    input: dict
    output: dict
