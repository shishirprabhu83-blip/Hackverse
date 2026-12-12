from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class AgentSettingsResponse(BaseModel):
    id: str
    user_id: str
    agent_name: str
    voice_name: str
    voice_accent: str
    speaking_speed: float
    personality: str
    custom_personality_prompt: str
    language: str
    wake_word_enabled: bool
    auto_respond: bool
    memory_enabled: bool
    is_available: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AgentSettingsUpdate(BaseModel):
    agent_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    voice_name: Optional[str] = Field(default=None, max_length=160)
    voice_accent: Optional[str] = Field(default=None, min_length=2, max_length=40)
    speaking_speed: Optional[float] = Field(default=None, ge=0.5, le=2.0)
    personality: Optional[str] = Field(default=None, min_length=1, max_length=64)
    custom_personality_prompt: Optional[str] = Field(default=None, max_length=2000)
    language: Optional[str] = Field(default=None, min_length=2, max_length=32)
    wake_word_enabled: Optional[bool] = None
    auto_respond: Optional[bool] = None
    memory_enabled: Optional[bool] = None
    is_available: Optional[bool] = None

    @field_validator("agent_name")
    @classmethod
    def clean_agent_name(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Agent name cannot be blank.")
            return cleaned
        return value


class AgentStatusResponse(BaseModel):
    provider: str
    model: str
    is_configured: bool
    configuration_message: str
    agent_available: bool
    agent_name: str


class AgentConversationResponse(BaseModel):
    id: str
    user_id: str
    title: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AgentConversationCreate(BaseModel):
    title: str = Field(default="Assistant Session", min_length=1, max_length=200)


class AgentConversationListResponse(BaseModel):
    total: int
    items: List[AgentConversationResponse]


class AgentMessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    input_mode: str
    tool_calls_json: List[Dict[str, Any]]
    ui_actions_json: List[Dict[str, Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class AgentMessageListResponse(BaseModel):
    conversation: AgentConversationResponse
    messages: List[AgentMessageResponse]


class AgentMemoryCreate(BaseModel):
    memory_key: str = Field(..., min_length=1, max_length=120)
    memory_value: str = Field(..., min_length=1, max_length=2000)
    category: str = Field(default="preference", min_length=1, max_length=50)


class AgentMemoryResponse(BaseModel):
    id: str
    user_id: str
    memory_key: str
    memory_value: str
    category: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AgentMemoryListResponse(BaseModel):
    total: int
    items: List[AgentMemoryResponse]


class AgentExecutionLogResponse(BaseModel):
    id: str
    user_id: str
    conversation_id: Optional[str] = None
    task_id: str
    user_command: str
    planned_steps_json: List[Dict[str, Any]]
    tool_name: str
    tool_args_json: Dict[str, Any]
    status: str
    requires_confirmation: bool
    confirmation_token: Optional[str] = None
    result_summary: str
    error_message: str
    execution_time_ms: float
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AgentExecutionLogListResponse(BaseModel):
    total: int
    items: List[AgentExecutionLogResponse]


class AgentUIContext(BaseModel):
    current_route: str = Field(default="/dashboard", max_length=300)
    active_circuit_id: Optional[str] = Field(default=None, max_length=64)
    active_circuit_name: Optional[str] = Field(default=None, max_length=200)
    active_workbench_tab: Optional[str] = Field(default=None, max_length=64)
    active_eee_analysis_tab: Optional[str] = Field(default=None, max_length=64)
    active_circuit_json: Optional[Dict[str, Any]] = None
    active_eee_circuit_json: Optional[Dict[str, Any]] = None


class AgentCommandRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = Field(default=None, max_length=64)
    input_mode: str = Field(default="text", pattern="^(text|voice)$")
    ui_context: Optional[AgentUIContext] = None
    task_id: Optional[str] = Field(default=None, max_length=64)


class AgentUIAction(BaseModel):
    type: str
    payload: Dict[str, Any] = Field(default_factory=dict)


class AgentStepSummary(BaseModel):
    step_number: int
    tool_name: str
    status: str
    summary: str
    execution_time_ms: float = 0.0


class AgentPendingConfirmation(BaseModel):
    confirmation_token: str
    tool_name: str
    action_description: str
    target_summary: str


class AgentCommandResponse(BaseModel):
    task_id: str
    conversation_id: str
    status: str
    reply_text: str
    spoken_text: str
    steps: List[AgentStepSummary] = Field(default_factory=list)
    ui_actions: List[AgentUIAction] = Field(default_factory=list)
    pending_confirmations: List[AgentPendingConfirmation] = Field(default_factory=list)
    execution_time_ms: float = 0.0


class AgentConfirmationRequest(BaseModel):
    confirmation_token: str = Field(..., min_length=8, max_length=120)
    approved: bool
    conversation_id: Optional[str] = Field(default=None, max_length=64)


class AgentConfirmationResponse(BaseModel):
    confirmation_token: str
    status: str
    tool_name: str
    message: str
    spoken_text: str
    ui_actions: List[AgentUIAction] = Field(default_factory=list)
