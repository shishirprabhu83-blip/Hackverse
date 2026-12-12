from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.providers.base import (
    BaseLLMProvider,
    LLMConfigurationError,
    LLMHistoryMessage,
    LLMProviderError,
    LLMResponse,
    LLMToolDefinition,
    LLMToolResult,
)
from app.agent.providers.gemini_provider import GeminiProvider
from app.api.v1.assistant import get_assistant_llm_provider
from app.core.config import Settings, get_settings
from app.main import app


class StubChatProvider(BaseLLMProvider):
    provider_name = "gemini"

    def __init__(self, reply_text: str = "Ohm's Law is V = I * R.") -> None:
        self.reply_text = reply_text
        self.seen_inputs: List[Dict[str, Any]] = []

    def start_turn(
        self,
        *,
        system_instruction: str,
        history: List[LLMHistoryMessage],
        user_input: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        self.seen_inputs.append(
            {
                "system_instruction": system_instruction,
                "history": history,
                "user_input": user_input,
                "tools": tools,
            }
        )
        return LLMResponse(text=self.reply_text, raw_model="gemini-3.8-flash")

    def continue_with_tool_results(
        self,
        *,
        provider_state: Dict[str, Any],
        tool_results: List[LLMToolResult],
        system_instruction: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        return LLMResponse(text=self.reply_text, raw_model="gemini-3.8-flash")


class FailingProvider(BaseLLMProvider):
    provider_name = "gemini"

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def start_turn(self, **kwargs: Any) -> LLMResponse:
        raise self._exc

    def continue_with_tool_results(self, **kwargs: Any) -> LLMResponse:
        raise self._exc


def test_assistant_requires_auth_and_validates_message_bounds(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    unauth = client.post("/api/v1/assistant/chat", json={"message": "Hello"})
    assert unauth.status_code == 401

    blank = client.post(
        "/api/v1/assistant/chat",
        headers=auth_headers,
        json={"message": "    "},
    )
    assert blank.status_code == 422

    too_long = client.post(
        "/api/v1/assistant/chat",
        headers=auth_headers,
        json={"message": "X" * 2001},
    )
    assert too_long.status_code == 422


def test_assistant_chat_success_history_and_status_hide_secrets(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    fake_secret = "AQ" + ".FakeTestSecretTokenNotReal1234567890"
    test_settings = Settings(
        LLM_PROVIDER="gemini",
        LLM_MODEL="gemini-3.5-flash-lite",
        GEMINI_API_KEY=fake_secret,
    )
    stub = StubChatProvider("A half adder uses an XOR gate for Sum and an AND gate for Carry.")

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_assistant_llm_provider] = lambda: stub
    try:
        st = client.get("/api/v1/assistant/status", headers=auth_headers)
        assert st.status_code == 200
        assert fake_secret not in st.text
        assert st.json()["provider"] == "gemini"
        assert st.json()["max_message_chars"] == 2000

        res = client.post(
            "/api/v1/assistant/chat",
            headers=auth_headers,
            json={
                "message": "Explain how a half adder works",
                "history": [{"role": "user", "content": "Hi"}],
                "context": "Active route: /designer",
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert "XOR" in body["reply"]
        assert body["provider"] == "gemini"
        assert body["model"] == "gemini-3.8-flash"
        assert len(stub.seen_inputs) == 1
        assert stub.seen_inputs[0]["history"][0].content == "Hi"
    finally:
        app.dependency_overrides.pop(get_settings, None)
        app.dependency_overrides.pop(get_assistant_llm_provider, None)


def test_assistant_provider_errors_never_leak_secrets_or_internal_details(
    client: TestClient,
    auth_headers: Dict[str, str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake_secret = "AQ" + ".SecretLeakCheckValue9988776655"
    test_settings = Settings(
        LLM_PROVIDER="gemini",
        LLM_MODEL="gemini-3.8-flash",
        GEMINI_API_KEY=fake_secret,
    )
    caplog.set_level(logging.WARNING)
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        # 1. Provider HTTP error containing accidental key must be scrubbed and hidden from client
        app.dependency_overrides[get_assistant_llm_provider] = lambda: FailingProvider(
            LLMProviderError(
                f"Upstream internal traceback at https://internal.host?key={fake_secret}",
                status_code=502,
            )
        )
        err_res = client.post(
            "/api/v1/assistant/chat",
            headers=auth_headers,
            json={"message": "Hello"},
        )
        assert err_res.status_code == 502
        assert fake_secret not in err_res.text
        assert "internal.host" not in err_res.text
        assert err_res.json()["error"]["code"] == "AI_PROVIDER_ERROR"

        # 2. Timeout returns clean 504
        app.dependency_overrides[get_assistant_llm_provider] = lambda: FailingProvider(
            LLMProviderError("Timed out", status_code=504)
        )
        timeout_res = client.post(
            "/api/v1/assistant/chat",
            headers=auth_headers,
            json={"message": "Hello"},
        )
        assert timeout_res.status_code == 504
        assert timeout_res.json()["error"]["code"] == "AI_PROVIDER_TIMEOUT"

        # 3. Missing API key returns clean 503
        app.dependency_overrides[get_assistant_llm_provider] = lambda: FailingProvider(
            LLMConfigurationError("GEMINI_API_KEY missing")
        )
        unconf_res = client.post(
            "/api/v1/assistant/chat",
            headers=auth_headers,
            json={"message": "Hello"},
        )
        assert unconf_res.status_code == 503
        assert unconf_res.json()["error"]["code"] == "AI_PROVIDER_NOT_CONFIGURED"

        logs_joined = "\n".join(r.getMessage() for r in caplog.records)
        assert fake_secret not in logs_joined
    finally:
        app.dependency_overrides.pop(get_settings, None)
        app.dependency_overrides.pop(get_assistant_llm_provider, None)


def test_gemini_provider_rest_transport_and_secret_redaction() -> None:
    fake_secret = "AQ" + ".UnitTestKeySecretValue1234567"

    def _ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == fake_secret
        assert str(request.url).endswith("/v1beta/interactions")
        return httpx.Response(
            200,
            json={
                "id": "int_test_1",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "KVL states sum of voltages is zero."}],
                    }
                ],
            },
        )

    orig_client = httpx.Client

    def _client_ok(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(_ok_handler)
        return orig_client(*args, **kwargs)

    provider = GeminiProvider(
        api_key=fake_secret,
        model="gemini-3.8-flash",
        api_version="v1beta",
        timeout_seconds=15.0,
    )
    with patch("app.agent.providers.gemini_provider.HAS_GOOGLE_GENAI_SDK", False), patch(
        "app.agent.providers.gemini_provider.httpx.Client", side_effect=_client_ok
    ):
        resp = provider.start_turn(
            system_instruction="Help user",
            history=[],
            user_input="Explain KVL",
            tools=[],
        )
        assert resp.text == "KVL states sum of voltages is zero."
        assert resp.raw_model == "gemini-3.8-flash"

    # Verify HTTP error from Gemini scrubs API key
    def _fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text=f"Rejected key {fake_secret} in header")

    def _client_fail(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(_fail_handler)
        return orig_client(*args, **kwargs)

    with patch("app.agent.providers.gemini_provider.HAS_GOOGLE_GENAI_SDK", False), patch(
        "app.agent.providers.gemini_provider.httpx.Client", side_effect=_client_fail
    ):
        with pytest.raises(LLMProviderError) as err:
            provider.start_turn(
                system_instruction="Help user",
                history=[],
                user_input="Explain KVL",
                tools=[],
            )
        assert fake_secret not in str(err.value)


def test_no_secrets_in_frontend_or_committed_config_templates() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    secret_re = re.compile(r"(AIza[0-9A-Za-z\-_]{16,}|AQ\.[0-9A-Za-z\-_]{12,}|re_[0-9A-Za-z\-_]{12,})")

    files_to_scan = [
        repo_root / ".env.example",
        repo_root / "backend" / ".env.example",
        repo_root / "frontend" / ".env.example",
        repo_root / "docker-compose.yml",
        repo_root / ".gitignore",
    ]
    files_to_scan.extend((repo_root / "frontend" / "src").rglob("*.ts*"))

    frontend_src = repo_root / "frontend" / "src"
    for path in files_to_scan:
        content = path.read_text(encoding="utf-8")
        assert not secret_re.search(content), f"Potential secret found in {path}"
        is_frontend_file = frontend_src in path.parents or path == (repo_root / "frontend" / ".env.example")
        if is_frontend_file:
            assert "GEMINI_API_KEY" not in content
            assert "OPENAI_API_KEY" not in content
            assert "VITE_GEMINI" not in content
            assert "VITE_OPENAI" not in content
