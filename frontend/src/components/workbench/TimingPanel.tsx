import React, { useEffect, useState } from "react";
import { Clock, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { analysisApi } from "../../api/analysis";
import { extractApiErrorMessage } from "../../api/client";
import { useTheme } from "../../context/ThemeContext";
import { TimingAnalysisResponse } from "../../types/api";
import { AlertBanner } from "../common/AlertBanner";
import { LoadingSpinner } from "../common/LoadingSpinner";

export const TimingPanel: React.FC<{ circuitId: string }> = ({ circuitId }) => {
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
  const [data, setData] = useState<TimingAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadTiming = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await analysisApi.timing(circuitId);
      setData(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadTiming();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [circuitId]);

  if (loading && !data) {
    return <LoadingSpinner label="Analyzing logic depth & critical path..." />;
  }

  const gateDistData = data
    ? Object.entries(data.gate_type_distribution).map(([type, count]) => ({
        type,
        count,
      }))
    : [];

  const levelWidthData = data
    ? Object.entries(data.level_width_distribution).map(([level, gates]) => ({
        level: `L${level}`,
        gates,
      }))
    : [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-base font-semibold text-[var(--text-primary)]">
            Logic Depth & Critical-Path Timing Analysis
          </h3>
          <p className="text-xs text-[var(--text-secondary)]">
            Estimated combinational propagation delay based on gate intrinsic delays and fan-out load.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadTiming()}
          disabled={loading}
          className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium disabled:opacity-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <AlertBanner
          variant="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="glass-panel rounded-2xl p-3.5">
              <div className="text-xs text-[var(--text-secondary)]">Logic Depth</div>
              <div className="mt-1 font-mono text-xl font-bold text-[#83B8D1]">
                {data.logic_depth} levels
              </div>
            </div>
            <div className="glass-panel rounded-2xl p-3.5">
              <div className="text-xs text-[var(--text-secondary)]">Critical Path Delay</div>
              <div className="mt-1 font-mono text-xl font-bold text-[#D6A45C]">
                {data.estimated_critical_path_delay_ns.toFixed(3)} ns
              </div>
            </div>
            <div className="glass-panel rounded-2xl p-3.5">
              <div className="text-xs text-[var(--text-secondary)]">Max Fan-out</div>
              <div className="mt-1 font-mono text-xl font-bold text-[var(--text-primary)]">
                {data.max_fanout}
              </div>
            </div>
            <div className="glass-panel rounded-2xl p-3.5">
              <div className="text-xs text-[var(--text-secondary)]">Avg Fan-out</div>
              <div className="mt-1 font-mono text-xl font-bold text-[#49A995]">
                {data.average_fanout}
              </div>
            </div>
          </div>

          <div className="glass-panel rounded-2xl p-4">
            <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              <Clock className="h-4 w-4 text-[#D6A45C]" />
              Estimated Critical Path Sequence
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {data.critical_path.map((node, idx) => (
                <React.Fragment key={node.node_id}>
                  <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 font-mono text-xs">
                    <div className="font-bold text-[var(--text-primary)]">
                      {node.node_id}{" "}
                      <span className="text-amber-700 dark:text-amber-300">({node.node_type})</span>
                    </div>
                    <div className="text-[11px] text-[var(--text-secondary)]">
                      +{node.node_delay_ns} ns | arr: {node.cumulative_arrival_ns} ns
                    </div>
                  </div>
                  {idx < data.critical_path.length - 1 && (
                    <span className="font-mono text-[var(--text-muted)]">→</span>
                  )}
                </React.Fragment>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="glass-panel rounded-2xl p-4">
              <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Gate Type Distribution
              </h4>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={gateDistData}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="type" stroke={axisStroke} tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} stroke={axisStroke} tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="count" fill="#83B8D1" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-panel rounded-2xl p-4">
              <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Gates Per Logic Level
              </h4>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={levelWidthData}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="level" stroke={axisStroke} tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} stroke={axisStroke} tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="gates" fill="#49A995" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
