from __future__ import annotations

import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agent.providers.base import (
    BaseLLMProvider,
    LLMHistoryMessage,
    LLMToolCall,
    LLMToolResult,
)
from app.agent.tools import (
    DESTRUCTIVE_TOOLS,
    TOOL_DEFINITIONS,
    execute_tool,
    get_or_create_agent_settings,
    request_confirmation_for_tool,
    sanitize_args_for_log,
)
from app.core.config import Settings
from app.core.exceptions import LogicDetectiveError, ResourceNotFoundError
from app.models.agent import (
    AgentConversation,
    AgentExecutionLog,
    AgentMemory,
    AgentMessage,
    AgentSettings,
)
from app.models.user import User
from app.schemas.agent import (
    AgentCommandRequest,
    AgentCommandResponse,
    AgentPendingConfirmation,
    AgentStepSummary,
    AgentUIAction,
    AgentUIContext,
)


class _TaskCancellationRegistry:
    """Thread-safe cancellation tracker for in-flight autonomous agent tasks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancelled: set[str] = set()

    def mark_cancelled(self, task_id: str) -> None:
        with self._lock:
            self._cancelled.add(task_id)

    def is_cancelled(self, task_id: str) -> bool:
        with self._lock:
            return task_id in self._cancelled

    def clear(self, task_id: str) -> None:
        with self._lock:
            self._cancelled.discard(task_id)


task_registry = _TaskCancellationRegistry()


def strip_markdown_for_speech(text: str) -> str:
    """Convert markdown formatted text into clean, natural spoken phrasing."""
    if not text:
        return ""
    cleaned = re.sub(r"```[\s\S]*?```", ". ", text)
    # Remove markdown horizontal rules & table separator lines
    cleaned = re.sub(r"^[\s|:-]+$", " ", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\|", ", ", cleaned)
    cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)
    # Pronounce common electrical & timing units cleanly
    unit_replacements = [
        (r"µF|uF\b", " microfarads"),
        (r"nF\b", " nanofarads"),
        (r"pF\b", " picofarads"),
        (r"mH\b", " millihenries"),
        (r"µH|uH\b", " microhenries"),
        (r"MΩ", " megohms"),
        (r"kΩ", " kilohms"),
        (r"Ω", " ohms"),
        (r"MHz\b", " megahertz"),
        (r"kHz\b", " kilohertz"),
        (r"Hz\b", " hertz"),
        (r"mA\b", " milliamps"),
        (r"µA|uA\b", " microamps"),
        (r"mV\b", " millivolts"),
        (r"N·m", " newton meters"),
        (r"→|->", " to "),
        (r"≈", " approximately "),
        (r"±", " plus or minus "),
    ]
    for pattern, repl in unit_replacements:
        cleaned = re.sub(pattern, repl, cleaned)

    cleaned = re.sub(r"[*_#`]+", " ", cleaned)
    cleaned = re.sub(r"^\s*[-•]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\n+", " ", cleaned)
    cleaned = re.sub(r"\s*,\s*,+", ",", cleaned)
    cleaned = re.sub(r"\.\s*\.+", ".", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    # Keep spoken audio crisp while preserving full detailed markdown in chat UI
    if len(cleaned) > 520:
        truncated = cleaned[:520]
        last_dot = max(truncated.rfind(". "), truncated.rfind("! "), truncated.rfind("? "))
        if last_dot > 180:
            cleaned = truncated[: last_dot + 1].strip()
        else:
            cleaned = truncated.rstrip(" ,;:-") + "."
    return cleaned


_PERSONALITY_DESCRIPTIONS = {
    "professional_helpful": "Be articulate, warm, collaborative, and engineering-accurate.",
    "concise_technical": "Be ultra-concise, technical, and to the point like a senior RTL verification lead.",
    "friendly_mentor": "Be encouraging, clear, and educational when explaining digital logic concepts.",
    "analytical_auditor": "Be systematic, detail-oriented, and proactive about highlighting edge cases and coverage gaps.",
}


def build_system_instruction(
    *,
    agent_settings: AgentSettings,
    memories: List[AgentMemory],
    current_user: User,
    ui_context: Optional[AgentUIContext],
) -> str:
    """Construct context-aware, personality-aligned system instructions."""
    persona_desc = _PERSONALITY_DESCRIPTIONS.get(
        agent_settings.personality,
        _PERSONALITY_DESCRIPTIONS["professional_helpful"],
    )
    custom_note = (agent_settings.custom_personality_prompt or "").strip()
    if agent_settings.personality == "custom" and custom_note:
        persona_desc = custom_note
    elif custom_note:
        persona_desc = f"{persona_desc} Additional user style instruction: {custom_note}"

    ctx_lines = [
        f"You are {agent_settings.agent_name}, an autonomous AI voice & electrical engineering assistant built inside 'The Logic Detective & EEE Virtual Laboratory'.",
        "IMPORTANT: This platform performs 100% software-based simulation & verification across Digital Logic (gates, truth tables, ATPG, SymPy) AND the Electrical & Electronics Engineering (EEE) Virtual Lab (Modified Nodal Analysis, AC/Transient, Power Electronics, Electrical Machines, Instruments, and Student Experiments).",
        f"Current authenticated user: {current_user.full_name or current_user.username} (@{current_user.username}).",
        f"Preferred response language: {agent_settings.language}. Always respond in this language unless the user explicitly speaks/requests another language.",
        f"Personality style: {persona_desc}",
        "",
        "Operational Capabilities & Rules:",
        "1. Break multi-step commands into tool calls and ALWAYS execute tools to mutate UI/data rather than merely describing what you would do.",
        "2. For standard EEE topologies (rc_low_pass, rc_high_pass, voltage_divider, bridge_rectifier, half_wave_rectifier, zener_regulator, inverting_amp, non_inverting_amp, buck_converter, boost_converter, buck_boost_converter, inverter_spwm, controlled_rectifier, dc_motor, induction_motor, rlc_series, counter_4bit), call design_eee_template_circuit.",
        "3. When the user requests specific parts or custom combinations not matching a template (e.g., resistor + potentiometer + capacitor, or LED + switch + resistor), call build_custom_eee_circuit. To modify component values, toggle switches, or add missing ground/components on the open EEE Lab schematic, call update_eee_circuit.",
        "4. When on '/eee-lab' and the user says 'calculate current', 'simulate this', or 'why is this circuit not working', call simulate_eee_circuit or validate_eee_circuit directly — it automatically inspects the active live canvas (even if unsaved!).",
        "5. Use control_ui to switch Digital workbench tabs OR EEE analysis tabs (eee_tab: oscilloscope, dc, ac, power_machine, topology, diagnostics), filter history runs (history_filter), search Dashboard (dashboard_search), toggle theme (dark/light), or change EEE current flow mode.",
        "6. get_analytics_summary supports BOTH Digital Logic circuits AND EEE Lab schematics — pass circuit_name or circuit_id (or omit for portfolio overview).",
        "7. Always report real tool outputs without fabricating voltages, currents, or frequencies.",
        "8. Keep replies concise, natural, and speech-friendly without markdown clutter when speaking is enabled.",
    ]

    if ui_context:
        ctx_lines.append("")
        ctx_lines.append("Current Live UI Context:")
        ctx_lines.append(f"- Active Route: {ui_context.current_route}")
        if ui_context.active_circuit_id:
            ctx_lines.append(
                f"- Active Saved Circuit/Schematic ID: {ui_context.active_circuit_id}"
            )
        if ui_context.active_circuit_name:
            ctx_lines.append(
                f"- Active Circuit/Schematic Name: {ui_context.active_circuit_name}"
            )
        if ui_context.active_workbench_tab:
            ctx_lines.append(f"- Active Digital Workbench Tab: {ui_context.active_workbench_tab}")
        if ui_context.active_eee_analysis_tab:
            ctx_lines.append(f"- Active EEE Analysis Tab: {ui_context.active_eee_analysis_tab}")
        if ui_context.active_eee_circuit_json:
            comps = ui_context.active_eee_circuit_json.get("components") or []
            wires = ui_context.active_eee_circuit_json.get("wires") or []
            comp_desc = ", ".join(
                f"{c.get('id')}({c.get('type')}: {c.get('label', '')})"
                for c in comps[:18]
            )
            ctx_lines.append(
                f"- Active EEE Canvas ({len(comps)} parts, {len(wires)} wires): {comp_desc}"
            )
        if ui_context.active_circuit_json:
            ins = ui_context.active_circuit_json.get("inputs") or []
            outs = ui_context.active_circuit_json.get("outputs") or []
            gates = ui_context.active_circuit_json.get("gates") or []
            ctx_lines.append(
                f"- Active Digital Canvas: inputs={ins}, outputs={outs}, {len(gates)} gate(s)"
            )

    if agent_settings.memory_enabled and memories:
        ctx_lines.append("")
        ctx_lines.append("User Preferences & Long-Term Memory:")
        for mem in memories[:15]:
            ctx_lines.append(f"- [{mem.category}] {mem.memory_key}: {mem.memory_value}")

    return "\n".join(ctx_lines)


def _summarize_tool_result(tool_name: str, result: Dict[str, Any]) -> str:
    if "error" in result:
        return f"Error: {result['error']}"
    if tool_name == "navigate_page":
        return f"Navigated to {result.get('navigated_to')}"
    if tool_name == "control_ui":
        return f"UI action: {', '.join(result.get('actions') or ['updated'])}"
    if tool_name == "list_circuits":
        return f"Listed {len(result.get('circuits', []))} circuit(s)"
    if tool_name == "create_circuit":
        return f"Created '{result.get('name')}' ({result.get('gate_count')} gates)"
    if tool_name == "simulate_circuit":
        return f"Simulated {result.get('circuit_name')} in {result.get('execution_time_ms')} ms"
    if tool_name == "run_fault_simulation":
        return f"Fault coverage {result.get('fault_coverage_pct')}% ({result.get('detected_faults')}/{result.get('total_faults')})"
    if tool_name == "generate_truth_table":
        return f"Generated {result.get('total_rows')}-row truth table"
    if tool_name == "simplify_circuit_boolean":
        return f"Simplified outputs ({result.get('overall_reduction_pct')}% literal reduction)"
    if tool_name == "generate_and_download_pdf_report":
        return f"Generated PDF report {result.get('file_name')}"
    if tool_name == "get_analytics_summary":
        return "Fetched digital & EEE analytics"
    if tool_name == "list_verification_history":
        return f"Queried {len(result.get('runs', []))} verification run(s)"
    if tool_name == "design_eee_template_circuit":
        return f"Synthesized & simulated {result.get('name')}"
    if tool_name == "build_custom_eee_circuit":
        return f"Built & simulated {result.get('name')}"
    if tool_name == "update_eee_circuit":
        return f"Updated & simulated {result.get('name')}"
    if tool_name == "simulate_eee_circuit":
        return f"Simulated EEE circuit '{result.get('name')}'"
    if tool_name == "validate_eee_circuit":
        return f"Validated EEE circuit ({'Valid' if result.get('is_valid') else 'Issues detected'})"
    if tool_name == "load_eee_experiment":
        return "Loaded EEE engineering experiment"
    return f"Executed {tool_name}"


def process_agent_command(
    *,
    db: Session,
    app_settings: Settings,
    provider: BaseLLMProvider,
    current_user: User,
    payload: AgentCommandRequest,
) -> AgentCommandResponse:
    """Execute the full autonomous plan-act-monitor-report pipeline for a command."""
    t0 = time.perf_counter()
    task_id = payload.task_id or str(uuid.uuid4())
    agent_settings = get_or_create_agent_settings(db, current_user.id)

    if not agent_settings.is_available:
        raise LogicDetectiveError(
            f"{agent_settings.agent_name} is currently paused in AI Agent Settings. Enable Agent Availability to send commands.",
            status_code=409,
            error_code="AGENT_UNAVAILABLE",
        )

    # Resolve or create conversation belonging strictly to current user
    conversation: Optional[AgentConversation] = None
    if payload.conversation_id:
        conversation = (
            db.query(AgentConversation)
            .filter(
                AgentConversation.id == payload.conversation_id,
                AgentConversation.user_id == current_user.id,
            )
            .first()
        )
        if conversation is None:
            raise ResourceNotFoundError("AgentConversation", payload.conversation_id)
    else:
        title_snippet = payload.command.strip()[:60] or "Assistant Session"
        conversation = AgentConversation(user_id=current_user.id, title=title_snippet)
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    # Load recent conversation history BEFORE inserting current user turn
    past_msgs = (
        db.query(AgentMessage)
        .filter(
            AgentMessage.conversation_id == conversation.id,
            AgentMessage.role.in_(["user", "assistant"]),
        )
        .order_by(AgentMessage.created_at.asc())
        .all()
    )
    history = [
        LLMHistoryMessage(role=m.role, content=m.content)
        for m in past_msgs[-14:]
        if m.content.strip()
    ]

    user_msg = AgentMessage(
        conversation_id=conversation.id,
        user_id=current_user.id,
        role="user",
        content=payload.command.strip(),
        input_mode=payload.input_mode,
        tool_calls_json=[],
        ui_actions_json=[],
    )
    db.add(user_msg)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()

    memories: List[AgentMemory] = []
    if agent_settings.memory_enabled:
        memories = (
            db.query(AgentMemory)
            .filter(AgentMemory.user_id == current_user.id)
            .order_by(AgentMemory.updated_at.desc())
            .limit(20)
            .all()
        )

    system_instruction = build_system_instruction(
        agent_settings=agent_settings,
        memories=memories,
        current_user=current_user,
        ui_context=payload.ui_context,
    )

    executed_steps: List[AgentStepSummary] = []
    recorded_tool_calls: List[Dict[str, Any]] = []
    ui_actions: List[Dict[str, Any]] = []
    pending_confirmations: List[AgentPendingConfirmation] = []

    try:
        llm_response = provider.start_turn(
            system_instruction=system_instruction,
            history=history,
            user_input=payload.command.strip(),
            tools=TOOL_DEFINITIONS,
        )

        max_steps = max(1, min(20, app_settings.LLM_MAX_TOOL_STEPS))
        iteration = 0
        was_cancelled = False
        nudged_missing_tool = False
        consecutive_error_sig: Optional[str] = None
        consecutive_error_count = 0

        # If a smaller LLM replies with fake "I created / built" claims instead of calling a tool, nudge once
        while iteration < max_steps:
            if not llm_response.tool_calls:
                reply_preview = (llm_response.text or "").lower()
                user_lower = payload.command.strip().lower()
                wants_action = any(
                    kw in user_lower
                    for kw in (
                        "build",
                        "create",
                        "make",
                        "design",
                        "simulate",
                        "verify",
                        "open",
                        "go to",
                        "navigate",
                        "show",
                        "filter",
                        "download",
                        "delete",
                        "analyze",
                        "calculate",
                    )
                )
                if (
                    not nudged_missing_tool
                    and not executed_steps
                    and wants_action
                    and any(
                        claim in reply_preview
                        for claim in ("created", "built", "navigated", "opened", "simulated", "filtered")
                    )
                ):
                    nudged_missing_tool = True
                    iteration += 1
                    llm_response = provider.continue_with_tool_results(
                        provider_state=llm_response.provider_state,
                        tool_results=[],
                        system_instruction=(
                            system_instruction
                            + "\nURGENT SYSTEM ENFORCEMENT: Do NOT claim you created, built, navigated, or simulated without invoking the real tool function. Call the matching tool NOW."
                        ),
                        tools=TOOL_DEFINITIONS,
                    )
                    if llm_response.tool_calls:
                        continue
                break

            if task_registry.is_cancelled(task_id):
                was_cancelled = True
                break

            iteration += 1
            tool_results: List[LLMToolResult] = []

            for call in llm_response.tool_calls:
                if task_registry.is_cancelled(task_id):
                    was_cancelled = True
                    break

                step_num = len(executed_steps) + 1
                step_t0 = time.perf_counter()
                sanitized_args = sanitize_args_for_log(call.arguments)

                if call.name in DESTRUCTIVE_TOOLS:
                    try:
                        log_row, pending_info = request_confirmation_for_tool(
                            db,
                            current_user=current_user,
                            task_id=task_id,
                            conversation_id=conversation.id,
                            user_command=payload.command.strip(),
                            tool_name=call.name,
                            args=call.arguments,
                            fallback_circuit_id=(
                                payload.ui_context.active_circuit_id
                                if payload.ui_context
                                else None
                            ),
                        )
                        pending_confirmations.append(AgentPendingConfirmation(**pending_info))
                        out_dict = {
                            "status": "confirmation_required",
                            "confirmation_token": pending_info["confirmation_token"],
                            "message": (
                                "Explicit user confirmation is required before executing this destructive action: "
                                f"{pending_info['action_description']}"
                            ),
                        }
                        executed_steps.append(
                            AgentStepSummary(
                                step_number=step_num,
                                tool_name=call.name,
                                status="pending_confirmation",
                                summary=pending_info["action_description"],
                                execution_time_ms=round(
                                    (time.perf_counter() - step_t0) * 1000.0, 3
                                ),
                            )
                        )
                        recorded_tool_calls.append(
                            {
                                "tool": call.name,
                                "args": sanitized_args,
                                "status": "pending_confirmation",
                            }
                        )
                    except Exception as exc:
                        out_dict = {"error": str(exc)}
                        executed_steps.append(
                            AgentStepSummary(
                                step_number=step_num,
                                tool_name=call.name,
                                status="failed",
                                summary=str(exc),
                            )
                        )
                    tool_results.append(
                        LLMToolResult(call_id=call.call_id, name=call.name, output=out_dict)
                    )
                    continue

                # Execute non-destructive authorized tool with transient error handling
                tool_status = "completed"
                error_msg = ""
                out_dict: Dict[str, Any]
                try:
                    out_dict = execute_tool(
                        db=db,
                        current_user=current_user,
                        tool_name=call.name,
                        args=call.arguments,
                        ui_context=payload.ui_context,
                        ui_actions_out=ui_actions,
                    )
                    consecutive_error_sig = None
                    consecutive_error_count = 0
                except Exception as exc:
                    db.rollback()
                    tool_status = "failed"
                    error_msg = str(exc)
                    sig = f"{call.name}:{error_msg}"
                    if sig == consecutive_error_sig:
                        consecutive_error_count += 1
                    else:
                        consecutive_error_sig = sig
                        consecutive_error_count = 1
                    out_dict = {
                        "error": error_msg,
                        "hint": "Fix parameters/arguments or inform the user clearly if unrecoverable.",
                    }

                step_ms = round((time.perf_counter() - step_t0) * 1000.0, 3)
                summary = _summarize_tool_result(call.name, out_dict)

                log_entry = AgentExecutionLog(
                    user_id=current_user.id,
                    conversation_id=conversation.id,
                    task_id=task_id,
                    user_command=payload.command.strip(),
                    planned_steps_json=[],
                    tool_name=call.name,
                    tool_args_json=sanitized_args,
                    status=tool_status,
                    requires_confirmation=False,
                    result_summary=summary,
                    error_message=error_msg,
                    execution_time_ms=step_ms,
                )
                db.add(log_entry)
                db.commit()

                executed_steps.append(
                    AgentStepSummary(
                        step_number=step_num,
                        tool_name=call.name,
                        status=tool_status,
                        summary=summary,
                        execution_time_ms=step_ms,
                    )
                )
                recorded_tool_calls.append(
                    {"tool": call.name, "args": sanitized_args, "status": tool_status}
                )
                tool_results.append(
                    LLMToolResult(call_id=call.call_id, name=call.name, output=out_dict)
                )

            if was_cancelled or not tool_results:
                break
            if consecutive_error_count >= 2:
                # Break identical failing tool loops quickly and let LLM summarize clearly
                llm_response = provider.continue_with_tool_results(
                    provider_state=llm_response.provider_state,
                    tool_results=tool_results,
                    system_instruction=system_instruction,
                    tools=[],
                )
                break

            llm_response = provider.continue_with_tool_results(
                provider_state=llm_response.provider_state,
                tool_results=tool_results,
                system_instruction=system_instruction,
                tools=TOOL_DEFINITIONS,
            )

        if was_cancelled or task_registry.is_cancelled(task_id):
            cancel_log = AgentExecutionLog(
                user_id=current_user.id,
                conversation_id=conversation.id,
                task_id=task_id,
                user_command=payload.command.strip(),
                tool_name="task_control",
                tool_args_json={},
                status="cancelled",
                result_summary="Task cancelled immediately by user.",
            )
            db.add(cancel_log)
            reply = "Stopped the active task as requested."
            assistant_msg = AgentMessage(
                conversation_id=conversation.id,
                user_id=current_user.id,
                role="assistant",
                content=reply,
                input_mode=payload.input_mode,
                tool_calls_json=recorded_tool_calls,
                ui_actions_json=ui_actions,
            )
            db.add(assistant_msg)
            db.commit()
            return AgentCommandResponse(
                task_id=task_id,
                conversation_id=conversation.id,
                status="cancelled",
                reply_text=reply,
                spoken_text=reply,
                steps=executed_steps,
                ui_actions=[AgentUIAction(**a) for a in ui_actions],
                pending_confirmations=pending_confirmations,
                execution_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            )

        final_text = (llm_response.text or "").strip()
        if not final_text:
            if pending_confirmations:
                final_text = f"Confirmation needed: {pending_confirmations[0].action_description}"
            elif executed_steps:
                final_text = "; ".join(s.summary for s in executed_steps)
            else:
                final_text = f"I'm {agent_settings.agent_name}, ready to help with your digital circuits."

        if not executed_steps:
            # Record lightweight reasoning/chat audit entry for complete observability
            db.add(
                AgentExecutionLog(
                    user_id=current_user.id,
                    conversation_id=conversation.id,
                    task_id=task_id,
                    user_command=payload.command.strip(),
                    planned_steps_json=[],
                    tool_name="conversational_reply",
                    tool_args_json={},
                    status="completed",
                    result_summary=final_text[:250],
                    execution_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                )
            )

        assistant_msg = AgentMessage(
            conversation_id=conversation.id,
            user_id=current_user.id,
            role="assistant",
            content=final_text,
            input_mode=payload.input_mode,
            tool_calls_json=recorded_tool_calls,
            ui_actions_json=ui_actions,
        )
        db.add(assistant_msg)
        conversation.updated_at = datetime.now(timezone.utc)
        db.commit()

        final_status = "requires_confirmation" if pending_confirmations else "completed"
        return AgentCommandResponse(
            task_id=task_id,
            conversation_id=conversation.id,
            status=final_status,
            reply_text=final_text,
            spoken_text=strip_markdown_for_speech(final_text),
            steps=executed_steps,
            ui_actions=[AgentUIAction(**a) for a in ui_actions],
            pending_confirmations=pending_confirmations,
            execution_time_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        )
    finally:
        task_registry.clear(task_id)
