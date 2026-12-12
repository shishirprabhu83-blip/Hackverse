import { apiClient } from "./client";
import {
  AnalyticsOverviewResponse,
  CircuitAnalyticsResponse,
  SimplifyResponse,
  TimingAnalysisResponse,
  VerificationRunListResponse,
} from "../types/api";

export const analysisApi = {
  simplify: async (
    circuitId: string,
    payload: {
      form: "dnf" | "cnf" | "both";
      synthesize_netlist: boolean;
    }
  ): Promise<SimplifyResponse> => {
    const { data } = await apiClient.post<SimplifyResponse>(
      `/circuits/${circuitId}/simplify`,
      payload
    );
    return data;
  },

  timing: async (circuitId: string): Promise<TimingAnalysisResponse> => {
    const { data } = await apiClient.get<TimingAnalysisResponse>(
      `/circuits/${circuitId}/timing`
    );
    return data;
  },

  overview: async (): Promise<AnalyticsOverviewResponse> => {
    const { data } = await apiClient.get<AnalyticsOverviewResponse>(
      "/analytics/overview"
    );
    return data;
  },

  circuitAnalytics: async (
    circuitId: string
  ): Promise<CircuitAnalyticsResponse> => {
    const { data } = await apiClient.get<CircuitAnalyticsResponse>(
      `/analytics/circuits/${circuitId}`
    );
    return data;
  },

  listRuns: async (params?: {
    circuit_id?: string;
    run_type?: string;
    skip?: number;
    limit?: number;
  }): Promise<VerificationRunListResponse> => {
    const { data } = await apiClient.get<VerificationRunListResponse>("/runs", {
      params,
    });
    return data;
  },
};
