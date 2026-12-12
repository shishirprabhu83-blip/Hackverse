import React, { useEffect, useState } from "react";
import { Activity, Bug, Clock, Cpu, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { analysisApi } from "../api/analysis";
import { circuitsApi } from "../api/circuits";
import { extractApiErrorMessage } from "../api/client";
import { eeeApi } from "../api/eee";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { StatusPill } from "../components/common/DesignSystem";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { MetricCard } from "../components/common/MetricCard";
import { useAgent } from "../context/AgentContext";
import { useTheme } from "../context/ThemeContext";
import {
  AnalyticsOverviewResponse,
  CircuitResponse,
  EEECircuitResponse,
} from "../types/api";

export const AnalyticsPage: React.FC = () => {
  const { registerUIHandlers } = useAgent();
  const { theme } = useTheme();
  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(
    null
  );
  const [circuits, setCircuits] = useState<CircuitResponse[]>([]);
  const [eeeCircuits, setEeeCircuits] = useState<EEECircuitResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, circs, eees] = await Promise.all([
        analysisApi.overview(),
        circuitsApi.list({ limit: 50 }),
        eeeApi.listCircuits().catch(() => ({ total: 0, items: [] })),
      ]);
      setOverview(ov);
      setCircuits(circs.items);
      setEeeCircuits(eees.items);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAnalytics();
  }, []);

  useEffect(() => {
    return registerUIHandlers("analytics", {
      reloadAnalytics: loadAnalytics,
    });
  }, [registerUIHandlers]);

  const gateChartData = overview
    ? Object.entries(overview.gate_type_totals).map(([gate, count]) => ({
        gate,
        count,
      }))
    : [];

  const circuitComplexityData = circuits.map((c) => ({
    name: c.name.length > 14 ? `${c.name.slice(0, 14)}…` : c.name,
    gates: c.gate_count,
    delay_ns: Number(c.estimated_delay_ns.toFixed(2)),
    depth: c.logic_depth,
  }));

  const isDark = theme === "dark";
  const gridStroke = isDark ? "rgba(255,255,255,0.08)" : "#E3E7EC";
  const axisColor = isDark ? "#A6B0BD" : "#737D89";
  const tooltipStyle = {
    backgroundColor: isDark ? "rgba(24,28,37,0.94)" : "rgba(255,255,255,0.96)",
    borderColor: isDark ? "rgba(255,255,255,0.12)" : "#E3E7EC",
    borderRadius: "12px",
    color: isDark ? "#F1F3F6" : "#20252B",
    fontSize: "12px",
  };

  return (
    <AppShell title="Engineering Analytics">
      {loading ? (
        <LoadingSpinner label="Computing portfolio analytics..." />
      ) : (
        <div className="space-y-6">
          {error && (
            <AlertBanner
              variant="error"
              message={error}
              onDismiss={() => setError(null)}
            />
          )}

          {overview && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <MetricCard
                  label="Total Circuits"
                  value={overview.total_circuits}
                  sublabel={`Avg gates: ${overview.average_gate_count}`}
                  icon={<Cpu className="h-5 w-5" />}
                  accent="cyan"
                />
                <MetricCard
                  label="Verification Pass Rate"
                  value={`${overview.verification_pass_rate_pct}%`}
                  sublabel={`${overview.total_verification_runs} total runs`}
                  icon={<ShieldCheck className="h-5 w-5" />}
                  accent="emerald"
                />
                <MetricCard
                  label="Average Fault Coverage"
                  value={`${overview.average_fault_coverage_pct}%`}
                  sublabel={`${overview.total_fault_simulations} simulations`}
                  icon={<Bug className="h-5 w-5" />}
                  accent="violet"
                />
                <MetricCard
                  label="Avg Critical Path"
                  value={`${overview.average_critical_path_delay_ns.toFixed(3)} ns`}
                  sublabel={`Avg depth: ${overview.average_logic_depth}`}
                  icon={<Clock className="h-5 w-5" />}
                  accent="amber"
                />
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <div className="glass-panel rounded-2xl p-5">
                  <h3 className="mb-4 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Gate Usage Across Portfolio
                  </h3>
                  {gateChartData.length === 0 ? (
                    <div className="py-12 text-center text-xs text-[var(--text-muted)]">
                      Create circuits to visualize gate distribution.
                    </div>
                  ) : (
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={gateChartData}>
                          <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                          <XAxis
                            dataKey="gate"
                            stroke={axisColor}
                            tick={{ fontSize: 11 }}
                          />
                          <YAxis
                            allowDecimals={false}
                            stroke={axisColor}
                            tick={{ fontSize: 11 }}
                          />
                          <Tooltip contentStyle={tooltipStyle} />
                          <Bar
                            dataKey="count"
                            name="Gate Count"
                            fill="#83B8D1"
                            radius={[6, 6, 0, 0]}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>

                <div className="glass-panel rounded-2xl p-5">
                  <h3 className="mb-4 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Circuit Complexity &amp; Delay Comparison
                  </h3>
                  {circuitComplexityData.length === 0 ? (
                    <div className="py-12 text-center text-xs text-[var(--text-muted)]">
                      No circuits saved yet.
                    </div>
                  ) : (
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={circuitComplexityData}>
                          <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                          <XAxis
                            dataKey="name"
                            stroke={axisColor}
                            tick={{ fontSize: 11 }}
                          />
                          <YAxis stroke={axisColor} tick={{ fontSize: 11 }} />
                          <Tooltip contentStyle={tooltipStyle} />
                          <Bar
                            dataKey="gates"
                            name="Gates"
                            fill="#49A995"
                            radius={[6, 6, 0, 0]}
                          />
                          <Bar
                            dataKey="delay_ns"
                            name="Delay (ns)"
                            fill="#D6A45C"
                            radius={[6, 6, 0, 0]}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
              </div>

              {/* EEE Virtual Laboratory Schematics */}
              <div className="glass-panel rounded-2xl p-5">
                <div className="mb-3 flex items-center justify-between">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    <Cpu className="h-4 w-4 text-[#49A995]" />
                    EEE Virtual Laboratory Portfolio ({eeeCircuits.length})
                  </div>
                </div>
                {eeeCircuits.length === 0 ? (
                  <p className="text-xs text-[var(--text-muted)]">
                    No EEE Virtual Lab schematics saved yet. Build or synthesize one in the EEE Lab.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {eeeCircuits.map((ec) => (
                      <div
                        key={ec.id}
                        className="rounded-xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-3 text-xs"
                      >
                        <div className="font-semibold text-[var(--text-primary)]">
                          {ec.name}
                        </div>
                        <div className="mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
                          {ec.domain_mode} • {ec.component_count} parts • {ec.wire_count} wires
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Recent Runs */}
              <div className="glass-panel rounded-2xl p-5">
                <div className="mb-4 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  <Activity className="h-4 w-4 text-[#2C7A94] dark:text-[#B8E8F2]" />
                  Latest Verification Runs
                </div>
                {overview.recent_runs.length === 0 ? (
                  <p className="text-xs text-[var(--text-muted)]">
                    No verification or simulation runs recorded yet.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[var(--border-glass)] text-[var(--text-secondary)]">
                          <th className="py-2.5 pr-3 font-semibold">Run Type</th>
                          <th className="px-2 py-2.5 font-semibold">Verdict</th>
                          <th className="px-2 py-2.5 font-semibold">Summary</th>
                          <th className="px-2 py-2.5 font-semibold">Time</th>
                          <th className="py-2.5 pl-2 font-semibold">Timestamp</th>
                        </tr>
                      </thead>
                      <tbody>
                        {overview.recent_runs.map((r) => (
                          <tr
                            key={r.id}
                            className="border-b border-[var(--border-glass)]/60 transition hover:bg-[var(--surface-hover)]"
                          >
                            <td className="py-2.5 pr-3 font-mono font-medium text-[var(--text-primary)]">
                              {r.run_type}
                            </td>
                            <td className="px-2 py-2.5">
                              <StatusPill
                                tone={
                                  r.passed === true
                                    ? "success"
                                    : r.passed === false
                                    ? "error"
                                    : "neutral"
                                }
                              >
                                {r.passed === true
                                  ? "PASS"
                                  : r.passed === false
                                  ? "FAIL"
                                  : "INFO"}
                              </StatusPill>
                            </td>
                            <td className="px-2 py-2.5 text-[var(--text-secondary)]">
                              {r.summary}
                            </td>
                            <td className="px-2 py-2.5 font-mono text-[var(--text-secondary)]">
                              {r.execution_time_ms} ms
                            </td>
                            <td className="py-2.5 pl-2 text-[var(--text-muted)]">
                              {new Date(r.created_at).toLocaleString()}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </AppShell>
  );
};
