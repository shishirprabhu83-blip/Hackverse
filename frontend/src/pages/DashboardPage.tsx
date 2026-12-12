import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Activity,
  Cpu,
  FileDown,
  FlaskConical,
  Layers,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { analysisApi } from "../api/analysis";
import { circuitsApi } from "../api/circuits";
import { extractApiErrorMessage } from "../api/client";
import { eeeApi } from "../api/eee";
import { reportsApi } from "../api/reports";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { StatusPill } from "../components/common/DesignSystem";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { MetricCard } from "../components/common/MetricCard";
import { useAgent } from "../context/AgentContext";
import { useAuth } from "../context/AuthContext";
import {
  AnalyticsOverviewResponse,
  CircuitDefinition,
  CircuitResponse,
  EEECircuitResponse,
} from "../types/api";

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { user } = useAuth();
  const { registerUIHandlers, openPanel, settings } = useAgent();

  const [circuits, setCircuits] = useState<CircuitResponse[]>([]);
  const [eeeCircuits, setEeeCircuits] = useState<EEECircuitResponse[]>([]);
  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(
    null
  );
  const [search, setSearch] = useState(searchParams.get("search") || "");
  const [loading, setLoading] = useState(true);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  // Import JSON Modal State
  const [importOpen, setImportOpen] = useState(false);
  const [importName, setImportName] = useState("");
  const [importDesc, setImportDesc] = useState("");
  const [importJson, setImportJson] = useState("");
  const [importing, setImporting] = useState(false);

  const loadDashboard = useCallback(async (searchTerm?: string) => {
    setLoading(true);
    setError(null);
    try {
      const q = searchTerm?.trim() || undefined;
      const [circuitRes, overviewRes, eeeRes] = await Promise.all([
        circuitsApi.list({ limit: 100, search: q }),
        analysisApi.overview(),
        eeeApi.listCircuits({ search: q }).catch(() => ({ total: 0, items: [] })),
      ]);
      setCircuits(circuitRes.items);
      setOverview(overviewRes);
      setEeeCircuits(eeeRes.items);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const paramQ = searchParams.get("search") || "";
    setSearch(paramQ);
    void loadDashboard(paramQ);
  }, [loadDashboard, searchParams]);

  useEffect(() => {
    return registerUIHandlers("dashboard", {
      setImportModalOpen: setImportOpen,
      setDashboardSearch: (q) => {
        setSearch(q);
        void loadDashboard(q);
      },
      reloadDashboard: () => loadDashboard(search),
    });
  }, [loadDashboard, registerUIHandlers, search]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void loadDashboard(search);
  };

  const handleDelete = async (circuit: CircuitResponse) => {
    if (!window.confirm(`Delete circuit "${circuit.name}"?`)) return;
    try {
      await circuitsApi.remove(circuit.id);
      setActionMessage(`Deleted circuit "${circuit.name}".`);
      void loadDashboard(search);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleDownloadPdf = async (circuit: CircuitResponse) => {
    setDownloadingId(circuit.id);
    setError(null);
    try {
      const { blob, fileName } = await reportsApi.downloadPdfReport(
        circuit.id,
        {
          title: `${circuit.name} — Verification Report`,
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
      setActionMessage(`Downloaded PDF report "${fileName}".`);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setDownloadingId(null);
    }
  };

  const handleImportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setImporting(true);
    setError(null);
    try {
      const parsed = JSON.parse(importJson) as CircuitDefinition;
      const created = await circuitsApi.create({
        name: importName,
        description: importDesc,
        circuit_json: parsed,
      });
      setImportOpen(false);
      setImportName("");
      setImportDesc("");
      setImportJson("");
      navigate(`/designer/${created.id}`);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setImporting(false);
    }
  };

  return (
    <AppShell
      title="Engineering Workspace"
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setImportOpen(true)}
            className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold"
          >
            <Upload className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Import JSON</span>
          </button>
          <Link
            to="/eee-lab"
            className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold"
          >
            <FlaskConical className="h-3.5 w-3.5 text-[#2C7A94] dark:text-[#B8E8F2]" />
            EEE Lab
          </Link>
          <Link
            to="/designer"
            className="btn-pearl-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold"
          >
            <Plus className="h-4 w-4" />
            New Logic Circuit
          </Link>
        </div>
      }
    >
      <div className="space-y-6">
        {error && (
          <AlertBanner
            variant="error"
            message={error}
            onDismiss={() => setError(null)}
          />
        )}
        {actionMessage && (
          <AlertBanner
            variant="success"
            message={actionMessage}
            onDismiss={() => setActionMessage(null)}
          />
        )}

        {/* Iridescent Welcome & Quick Action Header */}
        <section className="glass-panel iridescent-sheen rounded-3xl p-6 sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="max-w-xl">
              <StatusPill tone="info" className="mb-2.5">
                <Sparkles className="h-3 w-3" />
                Unified Verification &amp; EEE Laboratory
              </StatusPill>
              <h2 className="text-xl font-bold tracking-tight text-[var(--text-primary)] sm:text-2xl">
                Welcome back, {user?.full_name || user?.username}
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)] sm:text-sm">
                Manage saved combinational circuits, jump straight into SPICE MNA electrical simulations, or ask{" "}
                <span className="font-semibold text-[var(--text-primary)]">
                  {settings?.agent_name || "Nova"}
                </span>{" "}
                by voice.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <Link
                to="/eee-lab"
                className="btn-pearl-primary inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold"
              >
                <FlaskConical className="h-4 w-4" />
                Open EEE Virtual Lab
              </Link>
              <Link
                to="/eee-learning"
                className="btn-pearl-secondary inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold"
              >
                Guided Experiments
              </Link>
              <button
                type="button"
                onClick={openPanel}
                className="btn-pearl-secondary inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold"
              >
                <Sparkles className="h-3.5 w-3.5 text-[#6B53A6] dark:text-[#D5C9F5]" />
                Ask {settings?.agent_name || "Nova"}
              </button>
            </div>
          </div>
        </section>

        {/* Portfolio Summary Metrics */}
        {overview && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              label="Digital Circuits"
              value={overview.total_circuits}
              sublabel={`${overview.valid_circuits} validated netlists`}
              icon={<Cpu className="h-5 w-5" />}
              accent="cyan"
            />
            <MetricCard
              label="Verification Pass Rate"
              value={`${overview.verification_pass_rate_pct}%`}
              sublabel={`${overview.total_verification_runs} recorded runs`}
              icon={<ShieldCheck className="h-5 w-5" />}
              accent="emerald"
            />
            <MetricCard
              label="Avg Fault Coverage"
              value={`${overview.average_fault_coverage_pct}%`}
              sublabel={`${overview.total_fault_simulations} ATPG fault sims`}
              icon={<Activity className="h-5 w-5" />}
              accent="violet"
            />
            <MetricCard
              label="Avg Critical Path"
              value={`${overview.average_critical_path_delay_ns.toFixed(2)} ns`}
              sublabel={`Avg depth: ${overview.average_logic_depth} | EEE saved: ${eeeCircuits.length}`}
              icon={<Layers className="h-5 w-5" />}
              accent="amber"
            />
          </div>
        )}

        {/* Search & Filter Strip */}
        <form
          onSubmit={handleSearchSubmit}
          className="glass-panel flex flex-wrap items-center gap-2.5 rounded-2xl p-3"
        >
          <div className="relative flex-1 min-w-[200px]">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search logic circuits & EEE lab schematics..."
              className="pearl-input w-full py-2 pl-9 pr-3 text-sm"
            />
          </div>
          <button
            type="submit"
            className="btn-pearl-primary px-4 py-2 text-xs font-semibold"
          >
            Search
          </button>
        </form>

        {/* Saved Digital Circuits + Recent Activity Split */}
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          <div className="xl:col-span-8 space-y-6">
            <div>
              <h3 className="mb-3 text-xs font-semibold uppercase tracking-widest text-[var(--text-secondary)]">
                Digital Combinational Circuits ({circuits.length})
              </h3>
              {loading ? (
                <LoadingSpinner label="Loading saved circuits..." />
              ) : circuits.length === 0 ? (
                <div className="glass-panel rounded-3xl border border-dashed p-10 text-center">
                  <Cpu className="mx-auto h-9 w-9 text-[var(--text-muted)]" />
                  <h4 className="mt-3 text-base font-semibold text-[var(--text-primary)]">
                    No digital circuits saved yet
                  </h4>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">
                    Build your first gate netlist in the visual designer or import JSON.
                  </p>
                  <div className="mt-5 flex flex-wrap justify-center gap-2.5">
                    <Link
                      to="/designer"
                      className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold"
                    >
                      <Plus className="h-4 w-4" />
                      Open Logic Designer
                    </Link>
                    <button
                      type="button"
                      onClick={() => setImportOpen(true)}
                      className="btn-pearl-secondary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold"
                    >
                      <Upload className="h-4 w-4" />
                      Import JSON
                    </button>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {circuits.map((c) => (
                    <div
                      key={c.id}
                      className="glass-panel flex flex-col justify-between rounded-2xl p-5 transition hover:-translate-y-0.5 hover:shadow-glass-hover"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <h4 className="text-base font-semibold text-[var(--text-primary)]">
                            {c.name}
                          </h4>
                          <StatusPill tone={c.is_valid ? "success" : "error"}>
                            {c.is_valid ? "Valid" : "Invalid"}
                          </StatusPill>
                        </div>
                        <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">
                          {c.description || "Combinational digital netlist"}
                        </p>

                        <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/80 p-2.5 font-mono text-xs">
                          <div>
                            <div className="text-[10px] text-[var(--text-muted)]">Gates</div>
                            <div className="font-bold text-[var(--text-primary)]">
                              {c.gate_count}
                            </div>
                          </div>
                          <div>
                            <div className="text-[10px] text-[var(--text-muted)]">Depth</div>
                            <div className="font-bold text-[var(--text-primary)]">
                              {c.logic_depth}
                            </div>
                          </div>
                          <div>
                            <div className="text-[10px] text-[var(--text-muted)]">Delay</div>
                            <div className="font-bold text-[#2C7A94] dark:text-[#B8E8F2]">
                              {c.estimated_delay_ns.toFixed(2)}ns
                            </div>
                          </div>
                        </div>

                        <div className="mt-3 flex flex-wrap gap-1.5 font-mono text-[11px]">
                          <StatusPill tone="success">
                            IN: {c.input_names.join(", ")}
                          </StatusPill>
                          <StatusPill tone="warning">
                            OUT: {c.output_names.join(", ")}
                          </StatusPill>
                        </div>
                      </div>

                      <div className="mt-5 flex items-center justify-between gap-2 border-t border-[var(--border-glass)] pt-3.5">
                        <Link
                          to={`/designer/${c.id}`}
                          className="btn-pearl-primary flex-1 py-2 text-center text-xs font-semibold"
                        >
                          Open Workbench
                        </Link>
                        <button
                          type="button"
                          onClick={() => void handleDownloadPdf(c)}
                          disabled={downloadingId === c.id}
                          title="Download PDF Report"
                          className="btn-pearl-secondary p-2 disabled:opacity-50"
                        >
                          <FileDown className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDelete(c)}
                          title="Delete Circuit"
                          className="btn-pearl-secondary p-2 hover:border-[#D77983] hover:text-[#B44956]"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Saved EEE Lab Schematics */}
            {eeeCircuits.length > 0 && (
              <div>
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-widest text-[var(--text-secondary)]">
                  EEE Virtual Lab Schematics ({eeeCircuits.length})
                </h3>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {eeeCircuits.slice(0, 6).map((ec) => (
                    <div
                      key={ec.id}
                      className="glass-panel flex items-center justify-between gap-3 rounded-2xl p-4 transition hover:-translate-y-0.5 hover:shadow-glass-hover"
                    >
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-[var(--text-primary)]">
                          {ec.name}
                        </div>
                        <div className="mt-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
                          {ec.folder_name} • {ec.component_count} parts • {ec.domain_mode}
                        </div>
                      </div>
                      <Link
                        to={`/eee-lab/${ec.id}`}
                        className="btn-pearl-secondary shrink-0 px-3 py-1.5 text-xs font-semibold"
                      >
                        Open Lab
                      </Link>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Real Recent Activity Timeline Column */}
          <aside className="xl:col-span-4">
            <div className="glass-panel rounded-3xl p-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-widest text-[var(--text-secondary)]">
                  Recent Activity
                </h3>
                <Link
                  to="/history"
                  className="text-xs font-semibold text-[#2C7A94] hover:underline dark:text-[#B8E8F2]"
                >
                  View all
                </Link>
              </div>

              {!overview || overview.recent_runs.length === 0 ? (
                <p className="rounded-2xl border border-dashed border-[var(--border-glass)] p-6 text-center text-xs text-[var(--text-muted)]">
                  Run a simulation, verification, or fault injection to see activity here.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {overview.recent_runs.slice(0, 6).map((run) => (
                    <div
                      key={run.id}
                      className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[var(--text-primary)]">
                          {run.run_type}
                        </span>
                        <StatusPill
                          tone={
                            run.passed === true
                              ? "success"
                              : run.passed === false
                              ? "error"
                              : "info"
                          }
                        >
                          {run.passed === true
                            ? "PASS"
                            : run.passed === false
                            ? "FAIL"
                            : "INFO"}
                        </StatusPill>
                      </div>
                      <p className="mt-1 line-clamp-2 text-[11px] text-[var(--text-secondary)]">
                        {run.summary}
                      </p>
                      <div className="mt-1.5 font-mono text-[10px] text-[var(--text-muted)]">
                        {run.execution_time_ms} ms •{" "}
                        {new Date(run.created_at).toLocaleString()}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>
        </div>
      </div>

      {/* Import JSON Modal */}
      {importOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#20252B]/30 p-4 backdrop-blur-sm dark:bg-black/65">
          <div className="glass-panel-strong w-full max-w-lg rounded-3xl p-6 shadow-glass-hover">
            <h2 className="text-lg font-bold text-[var(--text-primary)]">
              Import Circuit JSON Netlist
            </h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Paste a valid JSON circuit definition with <code>inputs</code>,{" "}
              <code>outputs</code>, and <code>gates</code>.
            </p>
            <form
              onSubmit={(e) => void handleImportSubmit(e)}
              className="mt-4 space-y-3"
            >
              <input
                type="text"
                required
                value={importName}
                onChange={(e) => setImportName(e.target.value)}
                placeholder="Circuit Name (e.g. 1-Bit Full Adder)"
                className="pearl-input w-full px-3.5 py-2 text-sm"
              />
              <input
                type="text"
                value={importDesc}
                onChange={(e) => setImportDesc(e.target.value)}
                placeholder="Optional description"
                className="pearl-input w-full px-3.5 py-2 text-sm"
              />
              <textarea
                required
                rows={7}
                value={importJson}
                onChange={(e) => setImportJson(e.target.value)}
                placeholder='{"inputs":["A","B"],"outputs":["Y"],"gates":[{"id":"G1","type":"XOR","inputs":["A","B"],"output":"Y"}]}'
                className="pearl-input w-full p-3 font-mono text-xs"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setImportOpen(false)}
                  className="btn-pearl-secondary px-4 py-2 text-xs font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={importing}
                  className="btn-pearl-primary px-4 py-2 text-xs font-semibold disabled:opacity-50"
                >
                  {importing ? "Validating & Saving..." : "Import Circuit"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
};
