from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.agent.orchestrator import (
    process_agent_command,
    strip_markdown_for_speech,
    task_registry,
)
from app.agent.providers.base import BaseLLMProvider
from app.agent.providers.factory import get_llm_provider, get_provider_status
from app.agent.tools import (
    execute_confirmed_destructive_tool,
    get_or_create_agent_settings,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import LogicDetectiveError, ResourceNotFoundError
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.agent import (
    AgentConversation,
    AgentExecutionLog,
    AgentMemory,
    AgentMessage,
)
from app.models.user import User
from app.schemas.agent import (
    AgentCommandRequest,
    AgentCommandResponse,
    AgentConfirmationRequest,
    AgentConfirmationResponse,
    AgentConversationCreate,
    AgentConversationListResponse,
    AgentConversationResponse,
    AgentExecutionLogListResponse,
    AgentExecutionLogResponse,
    AgentMemoryCreate,
    AgentMemoryListResponse,
    AgentMemoryResponse,
    AgentMessageListResponse,
    AgentMessageResponse,
    AgentSettingsResponse,
    AgentSettingsUpdate,
    AgentStatusResponse,
    AgentUIAction,
)

router = APIRouter(prefix="/agent", tags=["AI Voice Agent"])


def get_agent_llm_provider(
    settings: Settings = Depends(get_settings),
) -> BaseLLMProvider:
    """FastAPI dependency returning the configured modular LLM provider."""
    return get_llm_provider(settings)


@router.get(
    "/status",
    response_model=AgentStatusResponse,
    summary="Inspect AI agent availability and configured LLM provider status",
)
def agent_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> AgentStatusResponse:
    agent_cfg = get_or_create_agent_settings(db, current_user.id)
    pstatus = get_provider_status(settings)
    return AgentStatusResponse(
        provider=pstatus["provider"],
        model=pstatus["model"],
        is_configured=pstatus["is_configured"],
        configuration_message=pstatus["configuration_message"],
        agent_available=agent_cfg.is_available,
        agent_name=agent_cfg.agent_name,
    )


@router.get(
    "/settings",
    response_model=AgentSettingsResponse,
    summary="Get customizable AI Voice Agent identity, voice, language, and behavior settings",
)
def get_agent_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentSettingsResponse:
    cfg = get_or_create_agent_settings(db, current_user.id)
    return AgentSettingsResponse.model_validate(cfg)


@router.put(
    "/settings",
    response_model=AgentSettingsResponse,
    summary="Update customizable AI Voice Agent preferences",
)
def update_agent_settings(
    payload: AgentSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentSettingsResponse:
    cfg = get_or_create_agent_settings(db, current_user.id)
    updates = payload.model_dump(exclude_unset=True)
    for key, val in updates.items():
        setattr(cfg, key, val)
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return AgentSettingsResponse.model_validate(cfg)


@router.get(
    "/conversations",
    response_model=AgentConversationListResponse,
    summary="List user's AI assistant conversation sessions",
)
def list_conversations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentConversationListResponse:
    query = db.query(AgentConversation).filter(
        AgentConversation.user_id == current_user.id
    )
    total = query.count()
    items = (
        query.order_by(AgentConversation.updated_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return AgentConversationListResponse(
        total=total,
        items=[AgentConversationResponse.model_validate(c) for c in items],
    )


@router.post(
    "/conversations",
    response_model=AgentConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a fresh AI assistant conversation thread",
)
def create_conversation(
    payload: AgentConversationCreate = AgentConversationCreate(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentConversationResponse:
    conv = AgentConversation(user_id=current_user.id, title=payload.title)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return AgentConversationResponse.model_validate(conv)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=AgentMessageListResponse,
    summary="Get persisted message history for a conversation",
)
def get_conversation_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentMessageListResponse:
    conv = (
        db.query(AgentConversation)
        .filter(
            AgentConversation.id == conversation_id,
            AgentConversation.user_id == current_user.id,
        )
        .first()
    )
    if conv is None:
        raise ResourceNotFoundError("AgentConversation", conversation_id)

    msgs = (
        db.query(AgentMessage)
        .filter(AgentMessage.conversation_id == conv.id)
        .order_by(AgentMessage.created_at.asc())
        .all()
    )
    return AgentMessageListResponse(
        conversation=AgentConversationResponse.model_validate(conv),
        messages=[AgentMessageResponse.model_validate(m) for m in msgs],
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a single AI conversation thread",
)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    conv = (
        db.query(AgentConversation)
        .filter(
            AgentConversation.id == conversation_id,
            AgentConversation.user_id == current_user.id,
        )
        .first()
    )
    if conv is None:
        raise ResourceNotFoundError("AgentConversation", conversation_id)
    db.delete(conv)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/memory",
    response_model=AgentMemoryListResponse,
    summary="List saved user preferences and agent memories",
)
def list_memories(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentMemoryListResponse:
    items = (
        db.query(AgentMemory)
        .filter(AgentMemory.user_id == current_user.id)
        .order_by(AgentMemory.updated_at.desc())
        .all()
    )
    return AgentMemoryListResponse(
        total=len(items),
        items=[AgentMemoryResponse.model_validate(m) for m in items],
    )


@router.post(
    "/memory",
    response_model=AgentMemoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add or update a user preference memory entry",
)
def upsert_memory(
    payload: AgentMemoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentMemoryResponse:
    existing = (
        db.query(AgentMemory)
        .filter(
            AgentMemory.user_id == current_user.id,
            AgentMemory.memory_key == payload.memory_key.strip(),
        )
        .first()
    )
    if existing:
        existing.memory_value = payload.memory_value.strip()
        existing.category = payload.category.strip()
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return AgentMemoryResponse.model_validate(existing)

    mem = AgentMemory(
        user_id=current_user.id,
        memory_key=payload.memory_key.strip(),
        memory_value=payload.memory_value.strip(),
        category=payload.category.strip(),
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)
    return AgentMemoryResponse.model_validate(mem)


@router.delete(
    "/memory/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a single agent memory entry",
)
def delete_memory(
    memory_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    mem = (
        db.query(AgentMemory)
        .filter(
            AgentMemory.id == memory_id,
            AgentMemory.user_id == current_user.id,
        )
        .first()
    )
    if mem is None:
        raise ResourceNotFoundError("AgentMemory", memory_id)
    db.delete(mem)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/memory",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear all saved agent memories for the current user",
)
def clear_all_memories(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    db.query(AgentMemory).filter(AgentMemory.user_id == current_user.id).delete()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/logs",
    response_model=AgentExecutionLogListResponse,
    summary="Inspect audit execution logs of autonomous AI agent actions",
)
def list_execution_logs(
    limit: int = Query(default=50, ge=1, le=200),
    status_filter: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentExecutionLogListResponse:
    query = db.query(AgentExecutionLog).filter(
        AgentExecutionLog.user_id == current_user.id
    )
    if status_filter:
        query = query.filter(AgentExecutionLog.status == status_filter)
    total = query.count()
    items = (
        query.order_by(AgentExecutionLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return AgentExecutionLogListResponse(
        total=total,
        items=[AgentExecutionLogResponse.model_validate(i) for i in items],
    )


@router.post(
    "/command",
    response_model=AgentCommandResponse,
    summary="Send a natural language voice transcript or text prompt for autonomous planning & execution",
)
def execute_command(
    payload: AgentCommandRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    app_settings: Settings = Depends(get_settings),
    provider: BaseLLMProvider = Depends(get_agent_llm_provider),
) -> AgentCommandResponse:
    return process_agent_command(
        db=db,
        app_settings=app_settings,
        provider=provider,
        current_user=current_user,
        payload=payload,
    )


@router.post(
    "/confirm",
    response_model=AgentConfirmationResponse,
    summary="Approve or cancel a pending destructive agent action",
)
def confirm_pending_action(
    payload: AgentConfirmationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentConfirmationResponse:
    log = (
        db.query(AgentExecutionLog)
        .filter(
            AgentExecutionLog.confirmation_token == payload.confirmation_token,
            AgentExecutionLog.user_id == current_user.id,
        )
        .first()
    )
    if log is None:
        raise ResourceNotFoundError("AgentConfirmation", payload.confirmation_token)
    if log.status != "pending_confirmation":
        raise LogicDetectiveError(
            f"Confirmation token has already been resolved with status '{log.status}'."
        )

    ui_actions: list[dict] = []
    if not payload.approved:
        log.status = "cancelled"
        log.result_summary = "Cancelled by user prior to execution."
        log.updated_at = datetime.now(timezone.utc)
        db.add(log)
        msg = "Cancelled that action. Nothing was deleted or modified."
        if log.conversation_id:
            db.add(
                AgentMessage(
                    conversation_id=log.conversation_id,
                    user_id=current_user.id,
                    role="assistant",
                    content=msg,
                    input_mode="text",
                    tool_calls_json=[{"tool": log.tool_name, "status": "cancelled"}],
                    ui_actions_json=[],
                )
            )
        db.commit()
        return AgentConfirmationResponse(
            confirmation_token=payload.confirmation_token,
            status="cancelled",
            tool_name=log.tool_name,
            message=msg,
            spoken_text=msg,
            ui_actions=[],
        )

    summary, ui_actions = execute_confirmed_destructive_tool(
        db=db, current_user=current_user, log=log
    )
    log.status = "completed"
    log.result_summary = summary
    log.updated_at = datetime.now(timezone.utc)
    db.add(log)
    if log.conversation_id:
        db.add(
            AgentMessage(
                conversation_id=log.conversation_id,
                user_id=current_user.id,
                role="assistant",
                content=summary,
                input_mode="text",
                tool_calls_json=[{"tool": log.tool_name, "status": "completed"}],
                ui_actions_json=ui_actions,
            )
        )
    db.commit()
    return AgentConfirmationResponse(
        confirmation_token=payload.confirmation_token,
        status="completed",
        tool_name=log.tool_name,
        message=summary,
        spoken_text=strip_markdown_for_speech(summary),
        ui_actions=[AgentUIAction(**a) for a in ui_actions],
    )


@router.post(
    "/tasks/{task_id}/cancel",
    summary="Immediately cancel an ongoing autonomous agent task",
)
def cancel_task(
    task_id: str,
    _current_user: User = Depends(get_current_user),
) -> Dict[str, str]:
    task_registry.mark_cancelled(task_id)
    return {"task_id": task_id, "status": "cancellation_requested"}
