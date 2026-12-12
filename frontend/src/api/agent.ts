import { apiClient } from "./client";
import {
  AgentCommandResponse,
  AgentConfirmationResponse,
  AgentConversationResponse,
  AgentExecutionLogResponse,
  AgentMemoryResponse,
  AgentMessageResponse,
  AgentSettingsResponse,
  AgentSettingsUpdatePayload,
  AgentStatusResponse,
  AssistantChatRequest,
  AssistantChatResponse,
  AssistantStatusResponse,
} from "../types/api";

export const agentApi = {
  getStatus: async (): Promise<AgentStatusResponse> => {
    const { data } = await apiClient.get<AgentStatusResponse>("/agent/status");
    return data;
  },

  getSettings: async (): Promise<AgentSettingsResponse> => {
    const { data } = await apiClient.get<AgentSettingsResponse>("/agent/settings");
    return data;
  },

  updateSettings: async (
    payload: AgentSettingsUpdatePayload
  ): Promise<AgentSettingsResponse> => {
    const { data } = await apiClient.put<AgentSettingsResponse>(
      "/agent/settings",
      payload
    );
    return data;
  },

  listConversations: async (): Promise<{
    total: number;
    items: AgentConversationResponse[];
  }> => {
    const { data } = await apiClient.get<{
      total: number;
      items: AgentConversationResponse[];
    }>("/agent/conversations");
    return data;
  },

  createConversation: async (
    title?: string
  ): Promise<AgentConversationResponse> => {
    const { data } = await apiClient.post<AgentConversationResponse>(
      "/agent/conversations",
      { title: title || "Assistant Session" }
    );
    return data;
  },

  getMessages: async (
    conversationId: string
  ): Promise<{
    conversation: AgentConversationResponse;
    messages: AgentMessageResponse[];
  }> => {
    const { data } = await apiClient.get<{
      conversation: AgentConversationResponse;
      messages: AgentMessageResponse[];
    }>(`/agent/conversations/${conversationId}/messages`);
    return data;
  },

  deleteConversation: async (conversationId: string): Promise<void> => {
    await apiClient.delete(`/agent/conversations/${conversationId}`);
  },

  listMemories: async (): Promise<{
    total: number;
    items: AgentMemoryResponse[];
  }> => {
    const { data } = await apiClient.get<{
      total: number;
      items: AgentMemoryResponse[];
    }>("/agent/memory");
    return data;
  },

  upsertMemory: async (payload: {
    memory_key: string;
    memory_value: string;
    category?: string;
  }): Promise<AgentMemoryResponse> => {
    const { data } = await apiClient.post<AgentMemoryResponse>(
      "/agent/memory",
      payload
    );
    return data;
  },

  deleteMemory: async (memoryId: string): Promise<void> => {
    await apiClient.delete(`/agent/memory/${memoryId}`);
  },

  clearMemories: async (): Promise<void> => {
    await apiClient.delete("/agent/memory");
  },

  listLogs: async (params?: {
    limit?: number;
    status_filter?: string;
  }): Promise<{ total: number; items: AgentExecutionLogResponse[] }> => {
    const { data } = await apiClient.get<{
      total: number;
      items: AgentExecutionLogResponse[];
    }>("/agent/logs", { params });
    return data;
  },

  sendCommand: async (
    payload: {
      command: string;
      conversation_id?: string | null;
      input_mode?: "text" | "voice";
      task_id?: string;
      ui_context?: {
        current_route: string;
        active_circuit_id?: string | null;
        active_circuit_name?: string | null;
        active_workbench_tab?: string | null;
        active_eee_analysis_tab?: string | null;
        active_circuit_json?: Record<string, unknown> | null;
        active_eee_circuit_json?: Record<string, unknown> | null;
      };
    },
    signal?: AbortSignal
  ): Promise<AgentCommandResponse> => {
    const { data } = await apiClient.post<AgentCommandResponse>(
      "/agent/command",
      payload,
      { signal, timeout: 125000 }
    );
    return data;
  },

  confirmAction: async (payload: {
    confirmation_token: string;
    approved: boolean;
    conversation_id?: string | null;
  }): Promise<AgentConfirmationResponse> => {
    const { data } = await apiClient.post<AgentConfirmationResponse>(
      "/agent/confirm",
      payload
    );
    return data;
  },

  cancelTask: async (taskId: string): Promise<void> => {
    await apiClient.post(`/agent/tasks/${taskId}/cancel`);
  },

  getAssistantStatus: async (): Promise<AssistantStatusResponse> => {
    const { data } = await apiClient.get<AssistantStatusResponse>(
      "/assistant/status"
    );
    return data;
  },

  chatAssistant: async (
    payload: AssistantChatRequest,
    signal?: AbortSignal
  ): Promise<AssistantChatResponse> => {
    const { data } = await apiClient.post<AssistantChatResponse>(
      "/assistant/chat",
      payload,
      { signal, timeout: 125000 }
    );
    return data;
  },
};
