import React, { useCallback, useEffect, useState } from "react";
import { FileDown, Filter, History as HistoryIcon } from "lucide-react";
import { analysisApi } from "../api/analysis";
import { circuitsApi } from "../api/circuits";
import { extractApiErrorMessage } from "../api/client";
import { reportsApi } from "../api/reports";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { StatusPill } from "../components/common/DesignSystem";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { useAgent } from "../context/AgentContext";
import {
  CircuitResponse,
  ReportMetadataResponse,
  VerificationRunHistoryItem,
} from "../types/api";

export const HistoryPage: React.FC = () => {
  const { registerUIHandlers } = useAgent();
  const [runs, setRuns] = useState<VerificationRunHistoryItem[]>([]);
  const [reports, setReports] = useState<ReportMetadataResponse[]>([]);
  const [circuits, setCircuits] = useState<CircuitResponse[]>([]);
  const [circuitFilter, setCircuitFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "passed" | "failed">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [runsRes, reportsRes, circuitsRes] = await Promise.all([
        analysisApi.listRuns({
          circuit_id: circuitFilter || undefined,
          run_type: typeFilter || undefined,
          limit: 100,
        }),
        reportsApi.listAllReports({ limit: 50 }),
        circuitsApi.list({ limit: 100 }),
      ]);
      setRuns(runsRes.items);
      setReports(reportsRes.items);
      setCircuits(circuitsRes.items);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [circuitFilter, typeFilter]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    return registerUIHandlers("history", {
      reloadHistory: loadHistory,
      setHistoryFilter: (filter) => {
        if (
          filter.status === "all" ||
          filter.status === "passed" ||
          filter.status === "failed"
        ) {
          setStatusFilter(filter.status);
        }
        if (filter.run_type !== undefined) setTypeFilter(filter.run_type);
        if (filter.circuit_id !== undefined) setCircuitFilter(filter.circuit_id);
      },
    });
  }, [loadHistory, registerUIHandlers]);

  const filteredRuns = runs.filter((r) => {
    if (statusFilter === "passed") return r.passed === true;
    if (statusFilter === "failed") return r.passed === false;
    return true;
  });

  const handleRegeneratePdf = async (report: ReportMetadataResponse) => {
    setError(null);
    try {
      const { blob, fileName } = await reportsApi.downloadPdfReport(
        report.circuit_id,
        {
          title: report.title,
          include_truth_table: true,
          include_fault_analysis: true,
          include_simplification: true,
          include_timing_analysis: true,
          max_truth_table_rows: 64,
        }
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fileName;
      a.click();
      URL.revokeObjectURL(url);
      setNotice(`Generated and downloaded "${fileName}".`);
      void loadHistory();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  return (
    <AppShell title="Verification History & PDF Reports">
      <div className="space-y-6">
        {error && (
          <AlertBanner
            variant="error"
            message={error}
            onDismiss={() => setError(null)}
          />
        )}
        {notice && (
          <AlertBanner
            variant="success"
            message={notice}
            onDismiss={() => setNotice(null)}
          />
        )}

        {/* Filters */}
        <div className="glass-panel flex flex-wrap items-center gap-3 rounded-2xl p-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)]">
            <Filter className="h-3.5 w-3.5" />
            Filters:
          </div>
          <select
            value={circuitFilter}
            onChange={(e) => setCircuitFilter(e.target.value)}
            className="pearl-input px-3 py-1.5 text-xs"
          >
            <option value="">All Circuits</option>
            {circuits.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="pearl-input px-3 py-1.5 text-xs"
          >
            <option value="">All Run Types</option>
            <option value="simulation">Simulation</option>
            <option value="truth_table">Truth Table</option>
            <option value="automated_verification">Automated Verification</option>
            <option value="equivalence_check">Equivalence Check</option>
            <option value="fault_simulation">Fault Simulation</option>
            <option value="test_vector_generation">ATPG Vectors</option>
            <option value="boolean_simplification">Simplification</option>
          </select>

          <div className="ml-auto flex items-center gap-1 rounded-xl border border-[var(--border-glass)] bg-[var(--bg-subtle)] p-1 text-xs">
            {(
              [
                ["all", "All Statuses"],
                ["passed", "Passed"],
                ["failed", "Failed"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setStatusFilter(key)}
                className={`rounded-lg px-2.5 py-1 font-medium transition ${
                  statusFilter === key
                    ? "iridescent-sheen text-[var(--text-primary)] shadow-sm"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {loading ? (
          <LoadingSpinner label="Loading verification history..." />
        ) : (
          <>
            {/* Verification Runs Table */}
            <div className="glass-panel rounded-2xl p-5">
              <div className="mb-4 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                <HistoryIcon className="h-4 w-4 text-[#2C7A94] dark:text-[#B8E8F2]" />
                Verification Audit Log ({filteredRuns.length})
              </div>
              {filteredRuns.length === 0 ? (
                <p className="py-6 text-center text-xs text-[var(--text-muted)]">
                  No verification runs match the current filters.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[var(--border-glass)] text-[var(--text-secondary)]">
                        <th className="py-2.5 pr-3 font-semibold">Circuit</th>
                        <th className="px-2 py-2.5 font-semibold">Operation</th>
                        <th className="px-2 py-2.5 font-semibold">Status</th>
                        <th className="px-2 py-2.5 font-semibold">Summary</th>
                        <th className="px-2 py-2.5 font-semibold">Duration</th>
                        <th className="py-2.5 pl-2 font-semibold">Date</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredRuns.map((run) => (
                        <tr
                          key={run.id}
                          className="border-b border-[var(--border-glass)]/60 transition hover:bg-[var(--surface-hover)]"
                        >
                          <td className="py-2.5 pr-3 font-semibold text-[var(--text-primary)]">
                            {run.circuit_name}
                          </td>
                          <td className="px-2 py-2.5 font-mono text-[#2C7A94] dark:text-[#B8E8F2]">
                            {run.run_type}
                          </td>
                          <td className="px-2 py-2.5">
                            <StatusPill
                              tone={
                                run.passed === true
                                  ? "success"
                                  : run.passed === false
                                  ? "error"
                                  : "neutral"
                              }
                            >
                              {run.passed === true
                                ? "PASS"
                                : run.passed === false
                                ? "FAIL"
                                : "INFO"}
                            </StatusPill>
                          </td>
                          <td className="px-2 py-2.5 text-[var(--text-secondary)]">
                            {run.summary}
                          </td>
                          <td className="px-2 py-2.5 font-mono text-[var(--text-secondary)]">
                            {run.execution_time_ms} ms
                          </td>
                          <td className="py-2.5 pl-2 text-[var(--text-muted)]">
                            {new Date(run.created_at).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* PDF Reports Archive */}
            <div className="glass-panel rounded-2xl p-5">
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Generated PDF Reports ({reports.length})
              </h3>
              {reports.length === 0 ? (
                <p className="py-6 text-center text-xs text-[var(--text-muted)]">
                  No PDF verification reports generated yet. Open any circuit workbench and click Export PDF.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {reports.map((rep) => (
                    <div
                      key={rep.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 px-4 py-3 text-xs"
                    >
                      <div>
                        <div className="font-semibold text-[var(--text-primary)]">
                          {rep.title}
                        </div>
                        <div className="mt-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
                          {rep.file_name} • {(rep.byte_size / 1024).toFixed(1)} KB •{" "}
                          {new Date(rep.created_at).toLocaleString()}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleRegeneratePdf(rep)}
                        className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-1.5 font-semibold"
                      >
                        <FileDown className="h-3.5 w-3.5 text-[#8A6123] dark:text-[#EBDCC4]" />
                        Download PDF
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
};
