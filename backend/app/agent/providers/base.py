from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from fastapi import status

from app.core.exceptions import LogicDetectiveError


class LLMConfigurationError(LogicDetectiveError):
    """Raised when the configured LLM provider lacks required credentials or URL."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="LLM_NOT_CONFIGURED",
            details=details,
        )


class LLMProviderError(LogicDetectiveError):
    """Raised when an upstream LLM API call fails."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status_code,
            error_code="LLM_PROVIDER_ERROR",
            details=details,
        )


@dataclass
class LLMToolDefinition:
    """Provider-agnostic function tool schema."""

    name: str
    description: str
    parameters: Dict[str, Any]


@dataclass
class LLMToolCall:
    """Normalized tool/function call emitted by an LLM."""

    call_id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMToolResult:
    """Result returned to the LLM after executing a tool."""

    call_id: str
    name: str
    output: Dict[str, Any]


@dataclass
class LLMHistoryMessage:
    """Normalized persisted conversation turn passed as LLM context."""

    role: str  # "user" or "assistant"
    content: str


@dataclass
class LLMResponse:
    """Normalized response from any LLM provider."""

    text: str = ""
    tool_calls: List[LLMToolCall] = field(default_factory=list)
    provider_state: Dict[str, Any] = field(default_factory=dict)
    raw_model: str = ""


class BaseLLMProvider(ABC):
    """Abstract interface allowing hot-swappable LLM providers with tool calling."""

    provider_name: str = "base"

    @abstractmethod
    def start_turn(
        self,
        *,
        system_instruction: str,
        history: List[LLMHistoryMessage],
        user_input: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        """Send an initial conversation turn with prior history and tool definitions."""

    @abstractmethod
    def continue_with_tool_results(
        self,
        *,
        provider_state: Dict[str, Any],
        tool_results: List[LLMToolResult],
        system_instruction: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        """Supply tool execution outputs back to the model for next planning/reply step."""
