import { apiClient } from "./client";
import {
  CircuitDefinition,
  EquivalenceResponse,
  ExpectedTruthRow,
  SimulateResponse,
  TruthTableResponse,
  VerifySpecResponse,
} from "../types/api";

export const verificationApi = {
  simulate: async (
    circuitId: string,
    payload: {
      inputs?: Record<string, number>;
      vectors?: Record<string, number>[];
    }
  ): Promise<SimulateResponse> => {
    const { data } = await apiClient.post<SimulateResponse>(
      `/circuits/${circuitId}/simulate`,
      payload
    );
    return data;
  },

  truthTable: async (circuitId: string): Promise<TruthTableResponse> => {
    const { data } = await apiClient.get<TruthTableResponse>(
      `/circuits/${circuitId}/truth-table`
    );
    return data;
  },

  verify: async (
    circuitId: string,
    payload: {
      expected_expressions?: Record<string, string>;
      expected_truth_table?: ExpectedTruthRow[];
      reference_circuit?: CircuitDefinition;
    }
  ): Promise<VerifySpecResponse> => {
    const { data } = await apiClient.post<VerifySpecResponse>(
      `/circuits/${circuitId}/verify`,
      payload
    );
    return data;
  },

  checkEquivalence: async (
    circuitId: string,
    payload: {
      target_circuit_id?: string;
      target_circuit_json?: CircuitDefinition;
      target_expressions?: Record<string, string>;
    }
  ): Promise<EquivalenceResponse> => {
    const { data } = await apiClient.post<EquivalenceResponse>(
      `/circuits/${circuitId}/equivalence`,
      payload
    );
    return data;
  },
};
