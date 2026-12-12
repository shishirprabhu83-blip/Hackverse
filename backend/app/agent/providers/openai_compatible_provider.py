from __future__ import annotations

import json
import re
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


class OpenAICompatibleProvider(BaseLLMProvider):
    """Modular adapter supporting OpenAI, Groq, OpenRouter, vLLM, and local Ollama."""

    def __init__(
        self,
        *,
        provider_name: str,
        base_url: str,
        model: str,
        api_key: Optional[str] = None,
        require_api_key: bool = True,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = (api_key or "").strip()
        self.require_api_key = require_api_key
        self.timeout_seconds = timeout_seconds

        if self.require_api_key and not self.api_key:
            raise LLMConfigurationError(
                f"{provider_name} API key is not configured. Set OPENAI_API_KEY in backend/.env."
            )
        if not self.base_url:
            raise LLMConfigurationError(
                f"{provider_name} base URL is not configured."
            )

    def _to_openai_tools(self, tools: List[LLMToolDefinition]) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in tools
        ]

    def _request_chat_completions(
        self,
        *,
        messages: List[Dict[str, Any]],
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        endpoint = f"{self.base_url}/chat/completions"
        headers: Dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = self._to_openai_tools(tools)
            payload["tool_choice"] = "auto"
        if self.provider_name == "ollama":
            # Disable multi-second hidden reasoning trace on small local models for snappy real-time voice response
            payload["reasoning_effort"] = "none"

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(endpoint, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise LLMProviderError(
                f"{self.provider_name} request timed out. Please try again.",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            hint = (
                f" Ensure Ollama is running ('ollama serve') and model '{self.model}' is pulled."
                if self.provider_name == "ollama"
                else ""
            )
            safe_err = redact_secrets(str(exc), [self.api_key])
            raise LLMProviderError(
                f"Unable to reach {self.provider_name} endpoint ({self.base_url}): {safe_err}.{hint}"
            ) from exc

        if resp.status_code >= 400:
            try:
                err_data = resp.json()
                err_msg = err_data.get("error", {}).get("message") or resp.text
            except ValueError:
                err_msg = resp.text
            safe_err = redact_secrets(str(err_msg)[:240], [self.api_key])
            raise LLMProviderError(
                f"{self.provider_name} API returned HTTP {resp.status_code}: {safe_err}",
                status_code=502,
            )

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError(f"{self.provider_name} returned empty choices list.")

        message = choices[0].get("message") or {}
        raw_content = str(message.get("content") or "")
        # Strip accidental <think>...</think> blocks emitted by local reasoning models
        content = re.sub(r"<think>[\s\S]*?</think>", "", raw_content, flags=re.IGNORECASE).strip()
        raw_tool_calls = message.get("tool_calls") or []

        parsed_calls: List[LLMToolCall] = []
        for tc in raw_tool_calls:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args)
                except json.JSONDecodeError:
                    parsed_args = {}
            elif isinstance(raw_args, dict):
                parsed_args = raw_args
            else:
                parsed_args = {}

            parsed_calls.append(
                LLMToolCall(
                    call_id=str(tc.get("id") or f"call_{uuid.uuid4().hex[:10]}"),
                    name=str(fn.get("name") or ""),
                    arguments=parsed_args,
                )
            )

        replay_msg: Dict[str, Any] = {
            "role": message.get("role") or "assistant",
            "content": content,
        }
        if raw_tool_calls:
            replay_msg["tool_calls"] = raw_tool_calls

        updated_messages = list(messages)
        updated_messages.append(replay_msg)

        return LLMResponse(
            text=content,
            tool_calls=parsed_calls,
            provider_state={"messages": updated_messages},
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
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": system_instruction}
        ]
        for msg in history[-12:]:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_input})

        return self._request_chat_completions(messages=messages, tools=tools)

    def continue_with_tool_results(
        self,
        *,
        provider_state: Dict[str, Any],
        tool_results: List[LLMToolResult],
        system_instruction: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        messages = list(provider_state.get("messages") or [])
        if not messages:
            messages = [{"role": "system", "content": system_instruction}]

        for tr in tool_results:
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tr.call_id,
                    "name": tr.name,
                    "content": json.dumps(tr.output),
                }
            )

        return self._request_chat_completions(messages=messages, tools=tools)
