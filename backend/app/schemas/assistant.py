from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class AssistantChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("content")
    @classmethod
    def reject_blank_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("History message content cannot be blank.")
        return value.strip()


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(default=None, max_length=64)
    history: List[AssistantChatTurn] = Field(default_factory=list, max_length=20)
    context: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("message")
    @classmethod
    def validate_non_empty_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or whitespace only.")
        return cleaned


class AssistantChatResponse(BaseModel):
    reply: str
    provider: str
    model: str
    conversation_id: Optional[str] = None
    execution_time_ms: float = 0.0
    created_at: datetime


class AssistantStatusResponse(BaseModel):
    provider: str
    model: str
    is_configured: bool
    max_message_chars: int
    timeout_seconds: float
    configuration_message: str
