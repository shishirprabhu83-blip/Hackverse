import { apiClient } from "./client";
import {
  FaultModelType,
  FaultSimulationListResponse,
  FaultSimulationResponse,
  TestGenStrategy,
  TestVectorGenResponse,
} from "../types/api";

export const faultsApi = {
  generateTestVectors: async (
    circuitId: string,
    payload: {
      strategy: TestGenStrategy;
      fault_models: FaultModelType[];
      max_vectors: number;
      seed?: number;
      reduce_vectors: boolean;
    }
  ): Promise<TestVectorGenResponse> => {
    const { data } = await apiClient.post<TestVectorGenResponse>(
      `/circuits/${circuitId}/test-vectors/generate`,
      payload
    );
    return data;
  },

  reduceTestVectors: async (
    circuitId: string,
    payload: {
      vectors: Record<string, number>[];
      fault_models: FaultModelType[];
    }
  ): Promise<TestVectorGenResponse> => {
    const { data } = await apiClient.post<TestVectorGenResponse>(
      `/circuits/${circuitId}/test-vectors/reduce`,
      payload
    );
    return data;
  },

  runFaultSimulation: async (
    circuitId: string,
    payload: {
      test_vectors?: Record<string, number>[];
      fault_models: FaultModelType[];
      max_bridging_pairs: number;
    }
  ): Promise<FaultSimulationResponse> => {
    const { data } = await apiClient.post<FaultSimulationResponse>(
      `/circuits/${circuitId}/fault-simulation`,
      payload
    );
    return data;
  },

  listHistory: async (
    circuitId: string
  ): Promise<FaultSimulationListResponse> => {
    const { data } = await apiClient.get<FaultSimulationListResponse>(
      `/circuits/${circuitId}/fault-simulations`
    );
    return data;
  },
};
