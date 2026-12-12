from __future__ import annotations

import json
from typing import Any, Dict, List

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.orchestrator import strip_markdown_for_speech, task_registry
from app.agent.providers.base import (
    BaseLLMProvider,
    LLMHistoryMessage,
    LLMResponse,
    LLMToolCall,
    LLMToolDefinition,
    LLMToolResult,
)
from app.agent.providers.gemini_provider import GeminiProvider
from app.agent.providers.openai_compatible_provider import OpenAICompatibleProvider
from app.agent.tools import sanitize_args_for_log
from app.api.v1.agent import get_agent_llm_provider
from app.core.config import get_settings
from app.main import app


class ScriptedLLMProvider(BaseLLMProvider):
    """Deterministic multi-turn LLM double for testing real orchestrator & tools."""

    provider_name = "scripted_test"

    def __init__(self, responses: List[LLMResponse]) -> None:
        self._responses = list(responses)
        self.calls: List[Dict[str, Any]] = []

    def start_turn(
        self,
        *,
        system_instruction: str,
        history: List[LLMHistoryMessage],
        user_input: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        self.calls.append(
            {
                "phase": "start_turn",
                "system_instruction": system_instruction,
                "history": history,
                "user_input": user_input,
                "tool_names": [t.name for t in tools],
            }
        )
        return self._responses.pop(0)

    def continue_with_tool_results(
        self,
        *,
        provider_state: Dict[str, Any],
        tool_results: List[LLMToolResult],
        system_instruction: str,
        tools: List[LLMToolDefinition],
    ) -> LLMResponse:
        self.calls.append(
            {
                "phase": "continue",
                "tool_results": [
                    {"name": tr.name, "output": tr.output} for tr in tool_results
                ],
                "system_instruction": system_instruction,
            }
        )
        return self._responses.pop(0)


HALF_ADDER_JSON = {
    "inputs": ["A", "B"],
    "outputs": ["Sum", "Carry"],
    "gates": [
        {"id": "G_XOR", "type": "XOR", "inputs": ["A", "B"], "output": "Sum"},
        {"id": "G_AND", "type": "AND", "inputs": ["A", "B"], "output": "Carry"},
    ],
}


def test_agent_unconfigured_status_and_503_without_secret_leak(
    client: TestClient, auth_headers: Dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    get_settings.cache_clear()

    try:
        status_res = client.get("/api/v1/agent/status", headers=auth_headers)
        assert status_res.status_code == 200
        sdata = status_res.json()
        assert sdata["provider"] == "gemini"
        assert sdata["is_configured"] is False
        assert sdata["agent_name"] == "Nova"
        assert "GEMINI_API_KEY" in sdata["configuration_message"]

        cmd_res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Open my dashboard", "input_mode": "text"},
        )
        assert cmd_res.status_code == 503
        cdata = cmd_res.json()
        assert cdata["error"]["code"] == "LLM_NOT_CONFIGURED"
    finally:
        get_settings.cache_clear()


def test_agent_settings_customization_and_availability_guard(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    # Default agent identity is Nova
    default_res = client.get("/api/v1/agent/settings", headers=auth_headers)
    assert default_res.status_code == 200
    assert default_res.json()["agent_name"] == "Nova"
    assert default_res.json()["wake_word_enabled"] is True

    # Customize name, voice, speed, accent, language, personality & availability
    upd_res = client.put(
        "/api/v1/agent/settings",
        headers=auth_headers,
        json={
            "agent_name": "Atlas",
            "voice_name": "Google UK English Male",
            "voice_accent": "en-GB",
            "speaking_speed": 1.35,
            "personality": "concise_technical",
            "custom_personality_prompt": "Always report critical path nanoseconds.",
            "language": "en-GB",
            "wake_word_enabled": False,
            "auto_respond": True,
            "memory_enabled": True,
            "is_available": False,
        },
    )
    assert upd_res.status_code == 200
    upd = upd_res.json()
    assert upd["agent_name"] == "Atlas"
    assert upd["speaking_speed"] == 1.35
    assert upd["language"] == "en-GB"
    assert upd["is_available"] is False

    # Disabled agent rejects command cleanly with 409 AGENT_UNAVAILABLE
    mock_llm = ScriptedLLMProvider([LLMResponse(text="Should not run")])
    app.dependency_overrides[get_agent_llm_provider] = lambda: mock_llm
    try:
        paused_res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Hello Atlas", "input_mode": "voice"},
        )
        assert paused_res.status_code == 409
        assert paused_res.json()["error"]["code"] == "AGENT_UNAVAILABLE"
        assert len(mock_llm.calls) == 0
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)

    # Re-enable availability and verify persisted customization
    re_enable = client.put(
        "/api/v1/agent/settings",
        headers=auth_headers,
        json={"is_available": True},
    )
    assert re_enable.status_code == 200
    assert re_enable.json()["agent_name"] == "Atlas"
    assert re_enable.json()["is_available"] is True


def test_multi_step_circuit_creation_fault_sim_pdf_and_navigation(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    # Store a preference memory and custom agent settings to verify injection into system prompt
    client.put(
        "/api/v1/agent/settings",
        headers=auth_headers,
        json={
            "agent_name": "Nova",
            "language": "en-US",
            "personality": "analytical_auditor",
            "custom_personality_prompt": "Mention exact percentage coverage.",
        },
    )
    client.post(
        "/api/v1/agent/memory",
        headers=auth_headers,
        json={
            "memory_key": "preferred_report_scope",
            "memory_value": "Always include fault coverage and timing",
            "category": "workflow",
        },
    )

    mock_llm = ScriptedLLMProvider(
        [
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="c1",
                        name="create_circuit",
                        arguments={
                            "name": "Voice Half Adder",
                            "description": "Created via Nova",
                            "circuit_json": HALF_ADDER_JSON,
                            "open_in_designer": True,
                        },
                    )
                ]
            ),
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="c2",
                        name="simulate_circuit",
                        arguments={
                            "circuit_name": "Voice Half Adder",
                            "inputs": {"A": 1, "B": 1},
                        },
                    ),
                    LLMToolCall(
                        call_id="c3",
                        name="run_fault_simulation",
                        arguments={"circuit_name": "Voice Half Adder"},
                    ),
                ]
            ),
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="c4",
                        name="generate_and_download_pdf_report",
                        arguments={"circuit_name": "Voice Half Adder"},
                    ),
                    LLMToolCall(
                        call_id="c5",
                        name="control_ui",
                        arguments={"workbench_tab": "faults"},
                    ),
                ]
            ),
            LLMResponse(
                text="**Half Adder** created with `Sum=0`, `Carry=1` for A=1, B=1, achieving **100% fault coverage** and downloading your PDF report."
            ),
        ]
    )

    app.dependency_overrides[get_agent_llm_provider] = lambda: mock_llm
    try:
        res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={
                "command": "Create a Half Adder, simulate A=1 B=1, inject faults, download PDF, and open faults tab",
                "input_mode": "voice",
                "ui_context": {"current_route": "/dashboard"},
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["status"] == "completed"
        assert len(data["steps"]) == 5
        assert [s["tool_name"] for s in data["steps"]] == [
            "create_circuit",
            "simulate_circuit",
            "run_fault_simulation",
            "generate_and_download_pdf_report",
            "control_ui",
        ]

        ui_types = [a["type"] for a in data["ui_actions"]]
        assert "navigate" in ui_types
        assert "set_live_signals" in ui_types
        assert "switch_workbench_tab" in ui_types
        assert "download_pdf" in ui_types

        # Verify Markdown stripped cleanly for speech output
        assert "**" not in data["spoken_text"]
        assert "`" not in data["spoken_text"]
        assert "100% fault coverage" in data["spoken_text"]

        # Verify system instruction included identity, custom note & memory
        sys_inst = mock_llm.calls[0]["system_instruction"]
        assert "You are Nova" in sys_inst
        assert "Always include fault coverage and timing" in sys_inst
        assert "Mention exact percentage coverage." in sys_inst

        # Verify real DB side effects across all modules
        circuits = client.get("/api/v1/circuits", headers=auth_headers).json()["items"]
        assert any(c["name"] == "Voice Half Adder" for c in circuits)

        runs = client.get("/api/v1/runs", headers=auth_headers).json()["items"]
        assert any(r["run_type"] == "simulation" for r in runs)

        reports = client.get("/api/v1/reports", headers=auth_headers).json()["items"]
        assert len(reports) == 1

        logs = client.get("/api/v1/agent/logs", headers=auth_headers).json()["items"]
        assert len(logs) == 5

        msgs = client.get(
            f"/api/v1/agent/conversations/{data['conversation_id']}/messages",
            headers=auth_headers,
        ).json()["messages"]
        assert len(msgs) == 2
        assert msgs[0]["role"] == "user"
        assert msgs[0]["input_mode"] == "voice"
        assert msgs[1]["role"] == "assistant"
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)


def test_agent_generate_truth_table_emits_navigation_and_tab_switch(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    created = client.post(
        "/api/v1/circuits",
        headers=auth_headers,
        json={"name": "TT Target", "circuit_json": HALF_ADDER_JSON},
    ).json()

    mock_llm = ScriptedLLMProvider(
        [
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="tt1",
                        name="generate_truth_table",
                        arguments={"circuit_name": "TT Target"},
                    )
                ]
            ),
            LLMResponse(text="Generated the 4-row truth table for TT Target."),
        ]
    )
    app.dependency_overrides[get_agent_llm_provider] = lambda: mock_llm
    try:
        res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={
                "command": "Generate truth table for TT Target",
                "ui_context": {"current_route": "/dashboard"},
            },
        )
        assert res.status_code == 200, res.text
        actions = res.json()["ui_actions"]
        assert {"type": "navigate", "payload": {"path": f"/designer/{created['id']}"}} in actions
        assert {"type": "switch_workbench_tab", "payload": {"tab": "truth_table"}} in actions
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)


def test_destructive_confirmation_gate_approve_reject_and_idor(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    created = client.post(
        "/api/v1/circuits",
        headers=auth_headers,
        json={"name": "Protected Target", "circuit_json": HALF_ADDER_JSON},
    ).json()
    cid = created["id"]

    # Register separate attacker user B
    user_b = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "username": "attacker_b",
            "password": "StrongPassword123!",
            "full_name": "User B",
        },
    ).json()
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    mock_llm = ScriptedLLMProvider(
        [
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="del1",
                        name="delete_circuit",
                        arguments={"circuit_name": "Protected Target"},
                    )
                ]
            ),
            LLMResponse(text="Waiting for your confirmation before deleting Protected Target."),
            # Second command attempt after rejection
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="del2",
                        name="delete_circuit",
                        arguments={"circuit_id": cid},
                    )
                ]
            ),
            LLMResponse(text="Please confirm deletion of Protected Target."),
        ]
    )

    app.dependency_overrides[get_agent_llm_provider] = lambda: mock_llm
    try:
        # Step 1: Agent triggers destructive tool -> must pause with pending confirmation
        cmd1 = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Delete circuit Protected Target", "input_mode": "text"},
        )
        assert cmd1.status_code == 200
        d1 = cmd1.json()
        assert d1["status"] == "requires_confirmation"
        assert len(d1["pending_confirmations"]) == 1
        token1 = d1["pending_confirmations"][0]["confirmation_token"]

        # Circuit must still exist!
        still_there = client.get(f"/api/v1/circuits/{cid}", headers=auth_headers)
        assert still_there.status_code == 200

        # IDOR Check 1: User B cannot approve User A's confirmation token
        idor_confirm = client.post(
            "/api/v1/agent/confirm",
            headers=headers_b,
            json={"confirmation_token": token1, "approved": True},
        )
        assert idor_confirm.status_code == 404

        # IDOR Check 2: User B cannot inspect User A's conversation thread
        idor_conv = client.get(
            f"/api/v1/agent/conversations/{d1['conversation_id']}/messages",
            headers=headers_b,
        )
        assert idor_conv.status_code == 404

        # Step 2: Reject confirmation -> circuit remains intact
        reject_res = client.post(
            "/api/v1/agent/confirm",
            headers=auth_headers,
            json={"confirmation_token": token1, "approved": False},
        )
        assert reject_res.status_code == 200
        assert reject_res.json()["status"] == "cancelled"
        assert client.get(f"/api/v1/circuits/{cid}", headers=auth_headers).status_code == 200

        # Step 3: Trigger delete again and approve -> circuit deleted from DB
        cmd2 = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Delete it now", "conversation_id": d1["conversation_id"]},
        )
        token2 = cmd2.json()["pending_confirmations"][0]["confirmation_token"]

        approve_res = client.post(
            "/api/v1/agent/confirm",
            headers=auth_headers,
            json={"confirmation_token": token2, "approved": True},
        )
        assert approve_res.status_code == 200
        assert approve_res.json()["status"] == "completed"
        assert client.get(f"/api/v1/circuits/{cid}", headers=auth_headers).status_code == 404
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)


def test_memory_crud_tool_error_recovery_and_secret_redaction(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    # Secret sanitization verification
    sanitized = sanitize_args_for_log(
        {
            "circuit_name": "ALU",
            "api_key": "super_secret_123",
            "nested": {"password": "pw", "keep": "ok"},
        }
    )
    assert sanitized["api_key"] == "[REDACTED]"
    assert sanitized["nested"]["password"] == "[REDACTED]"
    assert sanitized["nested"]["keep"] == "ok"
    assert sanitized["circuit_name"] == "ALU"

    # Error recovery: LLM first asks for nonexistent circuit, observes error + hint, then lists circuits
    mock_llm = ScriptedLLMProvider(
        [
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="err1",
                        name="get_circuit_details",
                        arguments={"circuit_name": "PhantomGate999"},
                    )
                ]
            ),
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="rec2",
                        name="list_circuits",
                        arguments={},
                    )
                ]
            ),
            LLMResponse(
                text="I could not find PhantomGate999, and I checked your workspace — you currently have 0 saved circuits."
            ),
        ]
    )

    app.dependency_overrides[get_agent_llm_provider] = lambda: mock_llm
    try:
        res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Inspect PhantomGate999"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["steps"][0]["status"] == "failed"
        assert data["steps"][1]["tool_name"] == "list_circuits"
        assert data["steps"][1]["status"] == "completed"
        assert "could not find PhantomGate999" in data["reply_text"]

        # Verify failed tool passed error + recovery hint back to LLM
        first_tool_result = mock_llm.calls[1]["tool_results"][0]["output"]
        assert "error" in first_tool_result
        assert "hint" in first_tool_result
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)


def test_task_cancellation_and_speech_sanitization(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    assert strip_markdown_for_speech("### Title\n- Use `XOR` **gate** [link](https://example.com)") == "Title Use XOR gate link"

    custom_task_id = "cancel_me_task_42"

    class CancellingProvider(BaseLLMProvider):
        provider_name = "cancelling"

        def start_turn(
            self,
            *,
            system_instruction: str,
            history: List[LLMHistoryMessage],
            user_input: str,
            tools: List[LLMToolDefinition],
        ) -> LLMResponse:
            return LLMResponse(
                tool_calls=[
                    LLMToolCall(call_id="t1", name="list_circuits", arguments={})
                ]
            )

        def continue_with_tool_results(
            self,
            *,
            provider_state: Dict[str, Any],
            tool_results: List[LLMToolResult],
            system_instruction: str,
            tools: List[LLMToolDefinition],
        ) -> LLMResponse:
            # Simulate user clicking Stop button right before next step
            task_registry.mark_cancelled(custom_task_id)
            return LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="t2",
                        name="navigate_page",
                        arguments={"page": "analytics"},
                    )
                ]
            )

    # Also test REST cancel endpoint
    cancel_ep = client.post(
        f"/api/v1/agent/tasks/{custom_task_id}_rest/cancel",
        headers=auth_headers,
    )
    assert cancel_ep.status_code == 200
    assert task_registry.is_cancelled(f"{custom_task_id}_rest") is True
    task_registry.clear(f"{custom_task_id}_rest")

    app.dependency_overrides[get_agent_llm_provider] = lambda: CancellingProvider()
    try:
        res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Run a long workflow", "task_id": custom_task_id},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "cancelled"
        assert "Stopped" in body["reply_text"]
        assert all(s["tool_name"] != "navigate_page" for s in body["steps"])
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)


def test_gemini_and_openai_provider_rest_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_requests: List[Dict[str, Any]] = []

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(
            {
                "url": str(request.url),
                "headers": dict(request.headers),
                "json": json.loads(request.content.decode("utf-8")),
            }
        )
        payload = json.loads(request.content.decode("utf-8"))
        if "previous_interaction_id" not in payload:
            return httpx.Response(
                200,
                json={
                    "id": "inter_001",
                    "steps": [
                        {
                            "type": "function_call",
                            "id": "fc_1",
                            "name": "list_circuits",
                            "arguments": {"limit": 5},
                        }
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "id": "inter_002",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "Listed 5 circuits."}],
                    }
                ],
            },
        )

    transport = httpx.MockTransport(gemini_handler)
    real_client_cls = httpx.Client

    def patched_gemini_client(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = transport
        return real_client_cls(*args, **kwargs)

    monkeypatch.setattr("app.agent.providers.gemini_provider.HAS_GOOGLE_GENAI_SDK", False)
    monkeypatch.setattr("app.agent.providers.gemini_provider.httpx.Client", patched_gemini_client)

    gem = GeminiProvider(api_key="test-key", model="gemini-4-hydrogen")
    tools = [
        LLMToolDefinition(
            name="list_circuits",
            description="List saved circuits",
            parameters={"type": "object", "properties": {"limit": {"type": "integer"}}},
        )
    ]
    r1 = gem.start_turn(
        system_instruction="Be concise",
        history=[],
        user_input="List circuits",
        tools=tools,
    )
    assert r1.tool_calls[0].name == "list_circuits"
    assert r1.provider_state["interaction_id"] == "inter_001"

    r2 = gem.continue_with_tool_results(
        provider_state=r1.provider_state,
        tool_results=[LLMToolResult(call_id="fc_1", name="list_circuits", output={"total": 5})],
        system_instruction="Be concise",
        tools=tools,
    )
    assert r2.text == "Listed 5 circuits."
    assert captured_requests[0]["headers"]["x-goog-api-key"] == "test-key"
    assert captured_requests[1]["json"]["previous_interaction_id"] == "inter_001"
    assert captured_requests[1]["json"]["input"][0]["type"] == "function_result"

    # Now test OpenAI-compatible (Ollama local mode with no API key)
    def openai_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if len(body["messages"]) == 2:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_oa_1",
                                        "type": "function",
                                        "function": {
                                            "name": "list_circuits",
                                            "arguments": json.dumps({"limit": 10}),
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "Done with Ollama."}}
                ]
            },
        )

    oa_transport = httpx.MockTransport(openai_handler)

    def patched_oa_client(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs["transport"] = oa_transport
        return real_client_cls(*args, **kwargs)

    monkeypatch.setattr(
        "app.agent.providers.openai_compatible_provider.httpx.Client",
        patched_oa_client,
    )
    ollama = OpenAICompatibleProvider(
        provider_name="ollama",
        base_url="http://localhost:11434/v1",
        model="llama3.1",
        require_api_key=False,
    )
    o1 = ollama.start_turn(
        system_instruction="Be helpful",
        history=[],
        user_input="Show circuits",
        tools=tools,
    )
    assert o1.tool_calls[0].name == "list_circuits"
    o2 = ollama.continue_with_tool_results(
        provider_state=o1.provider_state,
        tool_results=[LLMToolResult(call_id="call_oa_1", name="list_circuits", output={"total": 0})],
        system_instruction="Be helpful",
        tools=tools,
    )
    assert o2.text == "Done with Ollama."
