from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional

import httpx

from app.agent.providers.base import (
    BaseLLMProvider,
    LLMConfigurationError,
    LLMHistoryMessage,
    LLMProviderError,
    LLMResponse,
    LLMToolCall,
    LLMToolDefinition,
    LLMToolResult,
)
from app.core.sanitize import redact_secrets

try:
    from google import genai  # type: ignore

    HAS_GOOGLE_GENAI_SDK = True
except ImportError:  # pragma: no cover - Python 3.9 or optional install fallback uses httpx REST
    genai = None
    HAS_GOOGLE_GENAI_SDK = False


def _to_gemini_tools(tools: List[LLMToolDefinition]) -> List[Dict[str, Any]]:
    return [
        {
            "type": "function",
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        }
        for tool in tools
    ]


def _format_transcript_input(
    history: List[LLMHistoryMessage], user_input: str
) -> str:
    if not history:
        return user_input
    lines = ["Conversation history for context:"]
    for msg in history[-12:]:
        speaker = "User" if msg.role == "user" else "Assistant"
        lines.append(f"{speaker}: {msg.content}")
    lines.append("")
    lines.append(f"Current user message: {user_input}")
    return "\n".join(lines)


def _extract_from_steps(steps: Any) -> tuple[str, List[LLMToolCall]]:
    text_parts: List[str] = []
    tool_calls: List[LLMToolCall] = []

    if not steps:
        return "", []

    for step in steps:
        if isinstance(step, dict):
            step_type = step.get("type")
            if step_type == "function_call":
                raw_args = step.get("arguments") or {}
                if isinstance(raw_args, str):
                    try:
                        raw_args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        raw_args = {}
                tool_calls.append(
                    LLMToolCall(
                        call_id=str(step.get("id") or f"call_{uuid.uuid4().hex[:10]}"),
                        name=str(step.get("name") or ""),
                        arguments=dict(raw_args) if isinstance(raw_args, dict) else {},
                    )
                )
            elif step_type == "model_output":
                for part in step.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "text":
                        txt = part.get("text")
                        if txt:
                            text_parts.append(str(txt))
        else:
            step_type = getattr(step, "type", None)
            if step_type == "function_call":
                raw_args = getattr(step, "arguments", None) or {}
                if isinstance(raw_args, str):
                    try:
                        raw_args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        raw_args = {}
                elif hasattr(raw_args, "model_dump"):
                    raw_args = raw_args.model_dump()
                tool_calls.append(
                    LLMToolCall(
                        call_id=str(
                            getattr(step, "id", None) or f"call_{uuid.uuid4().hex[:10]}"
                        ),
                        name=str(getattr(step, "name", "") or ""),
                        arguments=dict(raw_args) if isinstance(raw_args, dict) else {},
                    )
                )
            elif step_type == "model_output":
                for part in getattr(step, "content", None) or []:
                    if getattr(part, "type", None) == "text":
                        txt = getattr(part, "text", None)
                        if txt:
                            text_parts.append(str(txt))

    return "\n".join(text_parts).strip(), tool_calls


class GeminiProvider(BaseLLMProvider):
    """Gemini provider backed by the official Interactions API (google-genai SDK or REST)."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: Optional[str],
        model: str = "gemini-3.5-flash-lite",
        api_version: str = "v1beta",
        timeout_seconds: float = 60.0,
    ) -> None:
        self.api_key = (api_key or "").strip()
        if not self.api_key:
            raise LLMConfigurationError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in backend/.env to enable live AI reasoning."
            )
        self.model = model
        self.api_version = api_version
        self.timeout_seconds = timeout_seconds

    def _call_interactions(
        self,
        *,
        input_payload: Any,
        system_instruction: str,
        tools: List[LLMToolDefinition],
        previous_interaction_id: Optional[str] = None,
    ) -> LLMResponse:
        gemini_tools = _to_gemini_tools(tools)

        if HAS_GOOGLE_GENAI_SDK and genai is not None:
            try:
                client = genai.Client(
                    api_key=self.api_key,
                    http_options={
                        "api_version": self.api_version,
                        "timeout": int(max(1.0, self.timeout_seconds)),
                    },
                )
                kwargs: Dict[str, Any] = {
                    "model": self.model,
                    "input": input_payload,
                    "system_instruction": system_instruction,
                }
                if gemini_tools:
                    kwargs["tools"] = gemini_tools
                if previous_interaction_id:
                    kwargs["previous_interaction_id"] = previous_interaction_id
                interaction = client.interactions.create(**kwargs)
                text, tool_calls = _extract_from_steps(getattr(interaction, "steps", []))
                if not text and getattr(interaction, "output_text", None):
                    text = str(interaction.output_text).strip()
                return LLMResponse(
                    text=text,
                    tool_calls=tool_calls,
                    provider_state={"interaction_id": getattr(interaction, "id", None)},
                    raw_model=self.model,
                )
            except Exception as exc:
                safe_msg = redact_secrets(str(exc), [self.api_key])
                raise LLMProviderError(
                    f"Gemini AI provider request failed: {safe_msg}"
                ) from exc

        # REST API via httpx matching official Interactions API specification
        url = f"https://generativelanguage.googleapis.com/{self.api_version}/interactions"
        body: Dict[str, Any] = {
            "model": self.model,
            "input": input_payload,
            "system_instruction": system_instruction,
        }
        if self.model.startswith(("gemini-4", "gemini-3.8")):
            body["generation_config"] = {"thinking_level": "low"}
        if gemini_tools:
            body["tools"] = gemini_tools
        if previous_interaction_id:
            body["previous_interaction_id"] = previous_interaction_id

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(
                    url,
                    headers={
                        "x-goog-api-key": self.api_key,
                        "Content-Type": "application/json",
                    },
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise LLMProviderError(
                "Gemini AI provider request timed out. Please try again.",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            safe_err = redact_secrets(str(exc), [self.api_key])
            raise LLMProviderError(
                f"Network error contacting Gemini AI provider: {safe_err}"
            ) from exc

        if resp.status_code >= 400:
            try:
                err_data = resp.json()
                raw_msg = err_data.get("error", {}).get("message") or resp.text
            except ValueError:
                raw_msg = resp.text
            safe_msg = redact_secrets(str(raw_msg)[:240], [self.api_key])
            raise LLMProviderError(
                f"Gemini AI provider returned HTTP {resp.status_code}: {safe_msg}",
                status_code=502 if resp.status_code >= 500 else 502,
            )

        data = resp.json()
        steps = data.get("steps") or []
        text, tool_calls = _extract_from_steps(steps)
        if not text and isinstance(data.get("output_text"), str):
            text = data["output_text"].strip()

        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            provider_state={"interaction_id": data.get("id")},
            raw_model=self.model,
        )

    def start_turn(
        self,
        *,
        system_instruction: str,
        history: List[LLMHistoryMessage],
        user_input: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        prompt_input = _format_transcript_input(history, user_input)
        return self._call_interactions(
            input_payload=prompt_input,
            system_instruction=system_instruction,
            tools=tools,
        )

    def continue_with_tool_results(
        self,
        *,
        provider_state: Dict[str, Any],
        tool_results: List[LLMToolResult],
        system_instruction: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        prev_id = provider_state.get("interaction_id")
        if not prev_id:
            raise LLMProviderError(
                "Gemini continuation missing previous interaction ID."
            )

        result_steps = [
            {
                "type": "function_result",
                "name": tr.name,
                "call_id": tr.call_id,
                "result": [{"type": "text", "text": json.dumps(tr.output)}],
            }
            for tr in tool_results
        ]
        return self._call_interactions(
            input_payload=result_steps,
            system_instruction=system_instruction,
            tools=tools,
            previous_interaction_id=str(prev_id),
        )
