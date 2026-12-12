from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agent.providers.base import (
    BaseLLMProvider,
    LLMConfigurationError,
    LLMHistoryMessage,
    LLMProviderError,
)
from app.agent.providers.factory import get_llm_provider, get_provider_status
from app.core.config import Settings, get_settings
from app.core.exceptions import ResourceNotFoundError
from app.core.sanitize import redact_secrets
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.agent import AgentConversation, AgentMessage
from app.models.user import User
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantStatusResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])


def get_assistant_llm_provider(
    app_settings: Settings = Depends(get_settings),
) -> BaseLLMProvider:
    """Resolve the active backend LLM provider (dependency-overridable in tests)."""
    return get_llm_provider(app_settings)


def _build_assistant_system_instruction(
    *,
    current_user: User,
    extra_context: str | None,
) -> str:
    parts = [
        "You are Nova, the engineering AI assistant inside The Logic Detective "
        "(Digital Combinational Circuit Verification & EEE Virtual Laboratory).",
        f"Active verified user: {current_user.username}.",
        "Answer clearly, concisely, and accurately about digital logic, Boolean simplification, "
        "truth tables, fault coverage, electrical circuits, electronics, and using this workspace.",
        "Never fabricate circuit simulation results or claim unverified measurements.",
    ]
    if extra_context and extra_context.strip():
        parts.append(f"Workspace context:\n{extra_context.strip()[:1000]}")
    return "\n\n".join(parts)


@router.get(
    "/status",
    response_model=AssistantStatusResponse,
    summary="Inspect configured backend AI assistant status without exposing credentials",
)
def get_assistant_status(
    _current_user: User = Depends(get_current_user),
    app_settings: Settings = Depends(get_settings),
) -> AssistantStatusResponse:
    st = get_provider_status(app_settings)
    return AssistantStatusResponse(
        provider=str(st["provider"]),
        model=str(st["model"]),
        is_configured=bool(st["is_configured"]),
        max_message_chars=app_settings.ASSISTANT_MAX_MESSAGE_CHARS,
        timeout_seconds=app_settings.LLM_TIMEOUT_SECONDS,
        configuration_message=str(st["configuration_message"]),
    )


@router.post(
    "/chat",
    response_model=AssistantChatResponse,
    summary="Send a validated chat prompt to the backend AI assistant provider",
)
def chat_with_assistant(
    payload: AssistantChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    app_settings: Settings = Depends(get_settings),
    provider: BaseLLMProvider = Depends(get_assistant_llm_provider),
) -> AssistantChatResponse:
    t0 = time.perf_counter()
    clean_message = payload.message.strip()

    if len(clean_message) > app_settings.ASSISTANT_MAX_MESSAGE_CHARS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "MESSAGE_TOO_LONG",
                "message": (
                    f"Message exceeds maximum allowed length of "
                    f"{app_settings.ASSISTANT_MAX_MESSAGE_CHARS} characters."
                ),
            },
        )

    history: List[LLMHistoryMessage] = []
    conversation: AgentConversation | None = None
    max_history = max(0, app_settings.ASSISTANT_MAX_HISTORY_MESSAGES)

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
        past_msgs = (
            db.query(AgentMessage)
            .filter(
                AgentMessage.conversation_id == conversation.id,
                AgentMessage.role.in_(["user", "assistant"]),
            )
            .order_by(AgentMessage.created_at.asc())
            .all()
        )
        for msg in past_msgs[-max_history:]:
            if msg.content.strip():
                history.append(
                    LLMHistoryMessage(role=msg.role, content=msg.content.strip())
                )
    elif payload.history:
        for item in payload.history[-max_history:]:
            history.append(
                LLMHistoryMessage(role=item.role, content=item.content.strip())
            )

    system_instruction = _build_assistant_system_instruction(
        current_user=current_user,
        extra_context=payload.context,
    )

    configured_secrets = [
        app_settings.GEMINI_API_KEY,
        app_settings.GOOGLE_API_KEY,
        app_settings.OPENAI_API_KEY,
    ]

    try:
        llm_response = provider.start_turn(
            system_instruction=system_instruction,
            history=history,
            user_input=clean_message,
            tools=[],
        )
    except LLMConfigurationError as exc:
        logger.warning(
            "AI assistant configuration unavailable: %s",
            redact_secrets(exc.message, configured_secrets),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "AI_PROVIDER_NOT_CONFIGURED",
                "message": "AI assistant is not configured on the server yet.",
            },
        ) from exc
    except LLMProviderError as exc:
        safe_detail = redact_secrets(exc.message, configured_secrets)
        logger.warning(
            "AI assistant provider request failed (status=%s): %s",
            exc.status_code,
            safe_detail,
        )
        if exc.status_code == status.HTTP_504_GATEWAY_TIMEOUT:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail={
                    "code": "AI_PROVIDER_TIMEOUT",
                    "message": "The AI assistant request timed out. Please try again.",
                },
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "AI_PROVIDER_ERROR",
                "message": "The AI assistant could not complete your request right now. Please try again shortly.",
            },
        ) from exc
    except Exception as exc:
        logger.warning(
            "Unexpected AI assistant failure (%s)", type(exc).__name__
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "AI_PROVIDER_ERROR",
                "message": "The AI assistant encountered a temporary issue. Please try again shortly.",
            },
        ) from exc

    reply_text = (llm_response.text or "").strip()
    if not reply_text:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "AI_EMPTY_RESPONSE",
                "message": "The AI assistant returned an empty response. Please rephrase and retry.",
            },
        )

    now = datetime.now(timezone.utc)
    if conversation is not None:
        db.add(
            AgentMessage(
                conversation_id=conversation.id,
                user_id=current_user.id,
                role="user",
                content=clean_message,
                input_mode="text",
                tool_calls_json=[],
                ui_actions_json=[],
            )
        )
        db.add(
            AgentMessage(
                conversation_id=conversation.id,
                user_id=current_user.id,
                role="assistant",
                content=reply_text,
                input_mode="text",
                tool_calls_json=[],
                ui_actions_json=[],
            )
        )
        conversation.updated_at = now
        db.commit()

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return AssistantChatResponse(
        reply=reply_text,
        provider=getattr(provider, "provider_name", app_settings.LLM_PROVIDER),
        model=llm_response.raw_model or app_settings.LLM_MODEL,
        conversation_id=conversation.id if conversation else None,
        execution_time_ms=elapsed_ms,
        created_at=now,
    )
