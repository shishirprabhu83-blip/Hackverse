import React, { useEffect, useState } from "react";
import { Bug, Cpu, Minimize2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { extractApiErrorMessage } from "../../api/client";
import { faultsApi } from "../../api/faults";
import { useTheme } from "../../context/ThemeContext";
import {
  FaultModelType,
  FaultSimulationHistoryItem,
  FaultSimulationResponse,
  TestGenStrategy,
  TestVectorGenResponse,
} from "../../types/api";
import { AlertBanner } from "../common/AlertBanner";

const ALL_FAULT_MODELS: Array<{ id: FaultModelType; label: string }> = [
  { id: "SA0", label: "Stuck-at-0 (SA0)" },
  { id: "SA1", label: "Stuck-at-1 (SA1)" },
  { id: "GATE_MUTATION", label: "Gate Mutation" },
  { id: "BRIDGING_AND", label: "Bridging (Wired-AND)" },
  { id: "BRIDGING_OR", label: "Bridging (Wired-OR)" },
];

export const FaultPanel: React.FC<{ circuitId: string }> = ({ circuitId }) => {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const gridStroke = isDark ? "rgba(255,255,255,0.08)" : "#E3E7EC";
  const axisStroke = isDark ? "#A6B0BD" : "#737D89";
  const tooltipStyle = {
    backgroundColor: isDark ? "#181C25" : "#FFFFFF",
    borderColor: isDark ? "rgba(255,255,255,0.12)" : "#E3E7EC",
    color: isDark ? "#F1F3F6" : "#20252B",
    borderRadius: "12px",
  };
  const [selectedModels, setSelectedModels] = useState<FaultModelType[]>([
    "SA0",
    "SA1",
    "GATE_MUTATION",
    "BRIDGING_AND",
  ]);
  const [strategy, setStrategy] = useState<TestGenStrategy>("atpg");
  const [reduceVectors, setReduceVectors] = useState(true);
  const [atpgResult, setAtpgResult] = useState<TestVectorGenResponse | null>(
    null
  );
  const [faultResult, setFaultResult] =
    useState<FaultSimulationResponse | null>(null);
  const [history, setHistory] = useState<FaultSimulationHistoryItem[]>([]);
  const [filterStatus, setFilterStatus] = useState<
    "all" | "detected" | "undetected"
  >("all");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void faultsApi
      .listHistory(circuitId)
      .then((res) => setHistory(res.items))
      .catch(() => {});
  }, [circuitId]);

  const toggleModel = (model: FaultModelType) => {
    setSelectedModels((prev) =>
      prev.includes(model)
        ? prev.length > 1
          ? prev.filter((m) => m !== model)
          : prev
        : [...prev, model]
    );
  };

  const handleGenerateVectors = async () => {
    setLoading(true);
    setError(null);
    try {
      const atpgModels = selectedModels.filter(
        (m) => m === "SA0" || m === "SA1" || m === "GATE_MUTATION"
      );
      const res = await faultsApi.generateTestVectors(circuitId, {
        strategy,
        fault_models: atpgModels.length > 0 ? atpgModels : ["SA0", "SA1"],
        max_vectors: 64,
        reduce_vectors: reduceVectors,
      });
      setAtpgResult(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleCompactVectors = async () => {
    if (!atpgResult || atpgResult.vectors.length === 0) return;
    setLoading(true);
    setError(null);
    try {
      const res = await faultsApi.reduceTestVectors(circuitId, {
        vectors: atpgResult.vectors,
        fault_models: ["SA0", "SA1"],
      });
      setAtpgResult(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleFaultSimulation = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await faultsApi.runFaultSimulation(circuitId, {
        test_vectors: atpgResult?.vectors,
        fault_models: selectedModels,
        max_bridging_pairs: 15,
      });
      setFaultResult(res);
      const hist = await faultsApi.listHistory(circuitId);
      setHistory(hist.items);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const filteredFaults =
    faultResult?.faults.filter((f) => {
      if (filterStatus === "detected") return f.detected;
      if (filterStatus === "undetected") return !f.detected;
      return true;
    }) ?? [];

  const pieData = faultResult
    ? [
        { name: "Detected", value: faultResult.detected_faults },
        { name: "Undetected", value: faultResult.undetected_faults },
      ]
    : [];

  return (
    <div className="space-y-5">
      <div>
        <h3 className="text-base font-semibold text-[var(--text-primary)]">
          Fault Injection, ATPG & Coverage Analysis
        </h3>
        <p className="text-xs text-[var(--text-secondary)]">
          Generate SAT-based ATPG test patterns, compact redundant vectors, and inject SA0/SA1, gate mutation, and bridging faults.
        </p>
      </div>

      {error && (
        <AlertBanner
          variant="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {/* Configuration Controls */}
      <div className="glass-panel space-y-4 rounded-2xl p-4">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
            Fault Models
          </span>
          <div className="mt-2 flex flex-wrap gap-2">
            {ALL_FAULT_MODELS.map((m) => {
              const active = selectedModels.includes(m.id);
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => toggleModel(m.id)}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "iridescent-sheen border-[#83B8D1] text-[var(--text-primary)] shadow-sm"
                      : "border-[var(--border-glass)] bg-[var(--surface-glass-strong)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {m.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-glass)] pt-3">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as TestGenStrategy)}
              className="pearl-input px-3 py-2 text-xs"
            >
              <option value="atpg">ATPG (SymPy SAT)</option>
              <option value="exhaustive">Exhaustive</option>
              <option value="random">Random</option>
            </select>

            <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
              <input
                type="checkbox"
                checked={reduceVectors}
                onChange={(e) => setReduceVectors(e.target.checked)}
                className="rounded border-[var(--border-strong)] accent-[#49A995]"
              />
              Auto-Compact Vectors (Set Cover)
            </label>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void handleGenerateVectors()}
              disabled={loading}
              className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold disabled:opacity-50"
            >
              <Cpu className="h-3.5 w-3.5" />
              Generate Test Vectors
            </button>
            {atpgResult && (
              <button
                type="button"
                onClick={() => void handleCompactVectors()}
                disabled={loading}
                className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-violet-700 disabled:opacity-50 dark:text-violet-300"
              >
                <Minimize2 className="h-3.5 w-3.5" />
                Reduce Vectors
              </button>
            )}
            <button
              type="button"
              onClick={() => void handleFaultSimulation()}
              disabled={loading}
              className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              <Bug className="h-3.5 w-3.5" />
              {loading ? "Simulating..." : "Run Fault Simulation"}
            </button>
          </div>
        </div>
      </div>

      {/* ATPG Vector Summary */}
      {atpgResult && (
        <div className="glass-panel rounded-2xl p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-sky-700 dark:text-[#B8E8F2]">
              Test Vectors ({atpgResult.strategy.toUpperCase()}):{" "}
              {atpgResult.reduced_count} vectors (compacted from{" "}
              {atpgResult.original_count}, {atpgResult.reduction_pct}% reduction)
            </span>
            <span className="font-mono text-emerald-700 dark:text-emerald-300">
              Target Coverage: {atpgResult.fault_coverage_pct}% (
              {atpgResult.detected_faults}/{atpgResult.total_faults})
            </span>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {atpgResult.vectors.map((vec, idx) => (
              <span
                key={idx}
                className="rounded-lg border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] px-2 py-1 font-mono text-[11px] text-[var(--text-primary)]"
              >
                T{idx + 1}: {JSON.stringify(vec)}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Fault Coverage Charts & Diagnostics */}
      {faultResult && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[var(--text-secondary)]">Fault Coverage</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#49A995]">
                {faultResult.fault_coverage_pct}%
              </div>
            </div>
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[var(--text-secondary)]">Total Faults</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[var(--text-primary)]">
                {faultResult.total_faults}
              </div>
            </div>
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[var(--text-secondary)]">Detected</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#83B8D1]">
                {faultResult.detected_faults}
              </div>
            </div>
            <div className="glass-panel rounded-2xl p-4">
              <div className="text-xs text-[var(--text-secondary)]">Undetected</div>
              <div className="mt-1 font-mono text-2xl font-bold text-[#D77983]">
                {faultResult.undetected_faults}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="glass-panel rounded-2xl p-4">
              <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Coverage by Fault Model (%)
              </h4>
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={faultResult.breakdown_by_type}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis
                      dataKey="fault_type"
                      stroke={axisStroke}
                      tick={{ fontSize: 11 }}
                    />
                    <YAxis
                      domain={[0, 100]}
                      stroke={axisStroke}
                      tick={{ fontSize: 11 }}
                    />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar
                      dataKey="coverage_pct"
                      name="Coverage %"
                      fill="#83B8D1"
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-panel rounded-2xl p-4">
              <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Detected vs Undetected Faults
              </h4>
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={pieData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={52}
                      outerRadius={82}
                      paddingAngle={4}
                    >
                      <Cell fill="#49A995" />
                      <Cell fill="#D77983" />
                    </Pie>
                    <Tooltip contentStyle={tooltipStyle} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Fault List */}
          <div className="glass-panel rounded-2xl p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Injected Fault Diagnostics ({filteredFaults.length})
              </h4>
              <div className="flex gap-1 text-xs">
                {(["all", "detected", "undetected"] as const).map((status) => (
                  <button
                    key={status}
                    type="button"
                    onClick={() => setFilterStatus(status)}
                    className={`rounded-lg px-2.5 py-1 capitalize transition ${
                      filterStatus === status
                        ? "iridescent-sheen text-[var(--text-primary)] shadow-sm"
                        : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {status}
                  </button>
                ))}
              </div>
            </div>

            <div className="max-h-72 overflow-auto">
              <table className="w-full text-left font-mono text-xs">
                <thead className="sticky top-0 bg-[var(--surface-glass-strong)] text-[var(--text-secondary)] backdrop-blur-md">
                  <tr className="border-b border-[var(--border-glass)]">
                    <th className="py-2 pr-3">Fault ID</th>
                    <th className="px-2 py-2">Type</th>
                    <th className="px-2 py-2">Status</th>
                    <th className="px-2 py-2">Detecting Vector</th>
                    <th className="py-2 pl-2">Observed At</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredFaults.map((f) => (
                    <tr
                      key={f.fault_id}
                      className="border-b border-[var(--border-glass)]/60 hover:bg-[var(--surface-hover)]"
                    >
                      <td className="py-1.5 pr-3 text-[var(--text-primary)]">{f.fault_id}</td>
                      <td className="px-2 py-1.5 text-[var(--text-secondary)]">
                        {f.fault_type}
                      </td>
                      <td className="px-2 py-1.5">
                        <span
                          className={`rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${
                            f.detected
                              ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                              : "bg-rose-500/15 text-rose-700 dark:text-rose-300"
                          }`}
                        >
                          {f.detected ? "DETECTED" : "UNDETECTED"}
                        </span>
                      </td>
                      <td className="px-2 py-1.5 text-sky-700 dark:text-cyan-300">
                        {f.detecting_vector
                          ? JSON.stringify(f.detecting_vector)
                          : "—"}
                      </td>
                      <td className="py-1.5 pl-2 text-amber-700 dark:text-amber-300">
                        {f.affected_outputs.join(", ") || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Historical Fault Simulations */}
      {history.length > 0 && (
        <div className="glass-panel rounded-2xl p-4">
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Recent Fault Simulation Runs
          </h4>
          <div className="space-y-1.5 text-xs">
            {history.slice(0, 5).map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] px-3 py-2 font-mono"
              >
                <span className="text-[var(--text-secondary)]">
                  {new Date(item.created_at).toLocaleString()}
                </span>
                <span className="text-emerald-700 dark:text-emerald-300">
                  {item.fault_coverage_pct}% ({item.detected_faults}/
                  {item.total_faults} faults, {item.test_vectors_count} vectors)
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
