import { apiClient } from "./client";
import {
  CircuitDefinition,
  CircuitListResponse,
  CircuitResponse,
  CircuitValidationResult,
} from "../types/api";

export const circuitsApi = {
  validate: async (
    circuit: CircuitDefinition
  ): Promise<CircuitValidationResult> => {
    const { data } = await apiClient.post<CircuitValidationResult>(
      "/circuits/validate",
      circuit
    );
    return data;
  },

  create: async (payload: {
    name: string;
    description: string;
    circuit_json: CircuitDefinition;
  }): Promise<CircuitResponse> => {
    const { data } = await apiClient.post<CircuitResponse>("/circuits", payload);
    return data;
  },

  list: async (params?: {
    skip?: number;
    limit?: number;
    search?: string;
  }): Promise<CircuitListResponse> => {
    const { data } = await apiClient.get<CircuitListResponse>("/circuits", {
      params,
    });
    return data;
  },

  getById: async (circuitId: string): Promise<CircuitResponse> => {
    const { data } = await apiClient.get<CircuitResponse>(`/circuits/${circuitId}`);
    return data;
  },

  update: async (
    circuitId: string,
    payload: {
      name?: string;
      description?: string;
      circuit_json?: CircuitDefinition;
    }
  ): Promise<CircuitResponse> => {
    const { data } = await apiClient.put<CircuitResponse>(
      `/circuits/${circuitId}`,
      payload
    );
    return data;
  },

  remove: async (circuitId: string): Promise<void> => {
    await apiClient.delete(`/circuits/${circuitId}`);
  },
};
