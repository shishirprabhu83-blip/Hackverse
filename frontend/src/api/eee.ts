import { apiClient } from "./client";
import {
  EEECatalogResponse,
  EEECircuitDefinition,
  EEECircuitResponse,
  EEECurriculumExperiment,
  EEEProjectResponse,
  EEESimulationResponse,
  EEEValidationResponse,
} from "../types/api";

export const eeeApi = {
  getCatalog: async (): Promise<EEECatalogResponse> => {
    const { data } = await apiClient.get<EEECatalogResponse>("/eee/catalog");
    return data;
  },

  getCurriculum: async (params?: {
    subject?: string;
    difficulty?: string;
  }): Promise<{
    total: number;
    subjects: string[];
    items: EEECurriculumExperiment[];
  }> => {
    const { data } = await apiClient.get("/eee/curriculum", { params });
    return data;
  },

  validate: async (
    circuit: EEECircuitDefinition
  ): Promise<EEEValidationResponse> => {
    const { data } = await apiClient.post<EEEValidationResponse>(
      "/eee/validate",
      circuit
    );
    return data;
  },

  simulate: async (
    circuit: EEECircuitDefinition
  ): Promise<EEESimulationResponse> => {
    const { data } = await apiClient.post<EEESimulationResponse>(
      "/eee/simulate",
      circuit
    );
    return data;
  },

  importSpice: async (spiceNetlist: string): Promise<EEECircuitDefinition> => {
    const { data } = await apiClient.post<EEECircuitDefinition>(
      "/eee/spice/import",
      { spice_netlist: spiceNetlist }
    );
    return data;
  },

  downloadPdfReport: async (payload: {
    title: string;
    circuit_name: string;
    circuit_json: EEECircuitDefinition;
  }): Promise<{ blob: Blob; fileName: string }> => {
    const response = await apiClient.post("/eee/report/pdf", payload, {
      responseType: "blob",
    });
    const disposition = response.headers["content-disposition"] as
      | string
      | undefined;
    let fileName = "eee_lab_report.pdf";
    const match = disposition?.match(/filename="?([^"]+)"?/i);
    if (match?.[1]) fileName = match[1];
    return { blob: response.data as Blob, fileName };
  },

  listProjects: async (): Promise<EEEProjectResponse[]> => {
    const { data } = await apiClient.get<EEEProjectResponse[]>("/eee/projects");
    return data;
  },

  createProject: async (payload: {
    name: string;
    description?: string;
  }): Promise<EEEProjectResponse> => {
    const { data } = await apiClient.post<EEEProjectResponse>(
      "/eee/projects",
      payload
    );
    return data;
  },

  listCircuits: async (params?: {
    folder_name?: string;
    search?: string;
  }): Promise<{ total: number; items: EEECircuitResponse[] }> => {
    const { data } = await apiClient.get("/eee/circuits", { params });
    return data;
  },

  createCircuit: async (payload: {
    name: string;
    description?: string;
    folder_name?: string;
    project_id?: string | null;
    circuit_json: EEECircuitDefinition;
  }): Promise<EEECircuitResponse> => {
    const { data } = await apiClient.post<EEECircuitResponse>(
      "/eee/circuits",
      payload
    );
    return data;
  },

  getCircuit: async (circuitId: string): Promise<EEECircuitResponse> => {
    const { data } = await apiClient.get<EEECircuitResponse>(
      `/eee/circuits/${circuitId}`
    );
    return data;
  },

  updateCircuit: async (
    circuitId: string,
    payload: {
      name?: string;
      description?: string;
      folder_name?: string;
      is_shared?: boolean;
      circuit_json?: EEECircuitDefinition;
    }
  ): Promise<EEECircuitResponse> => {
    const { data } = await apiClient.put<EEECircuitResponse>(
      `/eee/circuits/${circuitId}`,
      payload
    );
    return data;
  },

  deleteCircuit: async (circuitId: string): Promise<void> => {
    await apiClient.delete(`/eee/circuits/${circuitId}`);
  },

  getSharedCircuit: async (shareToken: string): Promise<EEECircuitResponse> => {
    const { data } = await apiClient.get<EEECircuitResponse>(
      `/eee/shared/${shareToken}`
    );
    return data;
  },
};
