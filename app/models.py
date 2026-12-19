"""Request, response and storage models."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Message(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    sources: list[str] = []
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=4000)


class Session(BaseModel):
    session_id: str


class Reply(BaseModel):
    text: str
    sources: list[str]
    quality_flags: list[str]
