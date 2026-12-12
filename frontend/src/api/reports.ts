import { apiClient } from "./client";
import { ReportListResponse } from "../types/api";

export interface PdfReportOptions {
  title: string;
  include_truth_table: boolean;
  include_fault_analysis: boolean;
  include_simplification: boolean;
  include_timing_analysis: boolean;
  max_truth_table_rows: number;
}

export const reportsApi = {
  downloadPdfReport: async (
    circuitId: string,
    options: PdfReportOptions
  ): Promise<{ blob: Blob; fileName: string }> => {
    const response = await apiClient.post(
      `/circuits/${circuitId}/report/pdf`,
      options,
      { responseType: "blob" }
    );

    const disposition = response.headers["content-disposition"] as
      | string
      | undefined;
    let fileName = `circuit_${circuitId}_report.pdf`;
    if (disposition) {
      const match = disposition.match(/filename="?([^"]+)"?/i);
      if (match?.[1]) {
        fileName = match[1];
      }
    }

    return {
      blob: response.data as Blob,
      fileName,
    };
  },

  listAllReports: async (params?: {
    skip?: number;
    limit?: number;
  }): Promise<ReportListResponse> => {
    const { data } = await apiClient.get<ReportListResponse>("/reports", {
      params,
    });
    return data;
  },

  listCircuitReports: async (circuitId: string): Promise<ReportListResponse> => {
    const { data } = await apiClient.get<ReportListResponse>(
      `/circuits/${circuitId}/reports`
    );
    return data;
  },
};
