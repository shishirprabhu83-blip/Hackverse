import React, { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  FileCode2,
  GitBranch,
  Info,
  Radio,
  Sliders,
  Zap,
} from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import { EEESimulationResponse } from "../../types/api";

export type AnalysisTab =
  | "oscilloscope"
  | "dc"
  | "ac"
  | "power_machine"
  | "topology"
  | "diagnostics";

const TRACE_COLORS = [
  "#2C7A94",
  "#49A995",
  "#D6A45C",
  "#8A72C8",
  "#D77983",
  "#5B9BD5",
];

interface EEEOscilloscopeAndAnalysisProps {
  simResult: EEESimulationResponse | null;
  playIndex?: number;
  activeTab?: AnalysisTab;
  onTabChange?: (tab: AnalysisTab) => void;
}

export const EEEOscilloscopeAndAnalysis: React.FC<
  EEEOscilloscopeAndAnalysisProps
> = ({ simResult, playIndex, activeTab, onTabChange }) => {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const gridStroke = isDark ? "rgba(255,255,255,0.08)" : "#E3E7EC";
  const axisStroke = isDark ? "#A6B0BD" : "#737D89";
  const chartTooltipStyle = {
    backgroundColor: isDark ? "#181C25" : "#FFFFFF",
    borderColor: isDark ? "rgba(255,255,255,0.12)" : "#E3E7EC",
    color: isDark ? "#F1F3F6" : "#20252B",
    fontSize: "11px",
    borderRadius: "12px",
  };
  const [internalTab, setInternalTab] = useState<AnalysisTab>("oscilloscope");
  const tab = activeTab ?? internalTab;
  const setTab = (next: AnalysisTab) => {
    setInternalTab(next);
    onTabChange?.(next);
  };
  const [scopeSource, setScopeSource] = useState<
    "voltages" | "currents" | "power" | "pe" | "digital"
  >("voltages");
  const [cursorAPct, setCursorAPct] = useState(20);
  const [cursorBPct, setCursorBPct] = useState(70);
  const [zoomPct, setZoomPct] = useState(100);
  const [hiddenTraces, setHiddenTraces] = useState<Record<string, boolean>>({});

  // Build active oscilloscope data rows cleanly from real simulation results
  const { scopeKeys, scopeRows, xAxisLabel } = useMemo(() => {
    if (!simResult) {
      return { scopeKeys: [] as string[], scopeRows: [] as Array<Record<string, number>>, xAxisLabel: "Time (ms)" };
    }

    if (scopeSource === "pe" && simResult.power_electronics) {
      const primary = simResult.power_electronics.primary as
        | { time_s?: number[]; traces?: Record<string, number[]> }
        | undefined;
      if (primary?.time_s && primary?.traces) {
        const keys = Object.keys(primary.traces);
        const maxLen = Math.max(2, Math.floor((primary.time_s.length * zoomPct) / 100));
        const rows = primary.time_s.slice(0, maxLen).map((t, idx) => {
          const row: Record<string, number> = { x: Number((t * 1000).toFixed(4)) };
          keys.forEach((k) => {
            row[k] = primary.traces![k][idx] ?? 0;
          });
          return row;
        });
        return { scopeKeys: keys, scopeRows: rows, xAxisLabel: "Time (ms)" };
      }
    }

    if (scopeSource === "digital" && simResult.digital_sequential) {
      const wf = (simResult.digital_sequential.waveforms || {}) as Record<
        string,
        number[]
      >;
      const keys = Object.keys(wf);
      if (keys.length > 0) {
        const len = wf[keys[0]].length;
        const rows = Array.from({ length: len }, (_, idx) => {
          const row: Record<string, number> = { x: Number((idx * 0.5).toFixed(1)) };
          keys.forEach((k, kIdx) => {
            // Offset digital waveforms vertically on Logic Analyzer stack
            row[k] = (wf[k][idx] ?? 0) * 0.8 + kIdx * 1.4;
          });
          return row;
        });
        return { scopeKeys: keys, scopeRows: rows, xAxisLabel: "Clock Cycle" };
      }
    }

    const tr = simResult.transient;
    if (!tr || tr.time_s.length === 0) {
      return { scopeKeys: [], scopeRows: [], xAxisLabel: "Time (ms)" };
    }

    const map =
      scopeSource === "currents"
        ? tr.component_currents
        : scopeSource === "power"
        ? tr.component_powers
        : tr.node_voltages;
    const keys = Object.keys(map);
    const fullLen =
      playIndex !== undefined && playIndex > 2
        ? Math.min(tr.time_s.length, playIndex)
        : Math.max(2, Math.floor((tr.time_s.length * zoomPct) / 100));

    const rows = tr.time_s.slice(0, fullLen).map((t, idx) => {
      const row: Record<string, number> = { x: Number((t * 1000).toFixed(4)) };
      keys.forEach((k) => {
        row[k] = map[k][idx] ?? 0;
      });
      return row;
    });
    return { scopeKeys: keys, scopeRows: rows, xAxisLabel: "Time (ms)" };
  }, [playIndex, scopeSource, simResult, zoomPct]);

  // Cursor delta calculation
  const cursorMetrics = useMemo(() => {
    if (scopeRows.length < 2 || scopeKeys.length === 0) return null;
    const idxA = Math.min(
      scopeRows.length - 1,
      Math.floor(((scopeRows.length - 1) * cursorAPct) / 100)
    );
    const idxB = Math.min(
      scopeRows.length - 1,
      Math.floor(((scopeRows.length - 1) * cursorBPct) / 100)
    );
    const activeKey = scopeKeys.find((k) => !hiddenTraces[k]) || scopeKeys[0];
    const tA = scopeRows[idxA].x;
    const tB = scopeRows[idxB].x;
    const vA = scopeRows[idxA][activeKey] ?? 0;
    const vB = scopeRows[idxB][activeKey] ?? 0;
    const dtMs = Math.abs(tB - tA);
    return {
      trace: activeKey,
      tA,
      tB,
      vA,
      vB,
      dtMs: Number(dtMs.toFixed(4)),
      dv: Number((vB - vA).toFixed(4)),
      freqEstHz: dtMs > 1e-6 ? Number((1000.0 / dtMs).toFixed(2)) : 0,
    };
  }, [cursorAPct, cursorBPct, hiddenTraces, scopeKeys, scopeRows]);

  const scopeStats = useMemo(() => {
    if (scopeRows.length < 2 || scopeKeys.length === 0) return [];
    return scopeKeys.slice(0, 4).map((k) => {
      const vals = scopeRows.map((r) => r[k] ?? 0);
      const vmin = Math.min(...vals);
      const vmax = Math.max(...vals);
      const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
      const rms = Math.sqrt(vals.reduce((a, b) => a + b * b, 0) / vals.length);
      return {
        name: k,
        vpp: (vmax - vmin).toFixed(4),
        vrms: rms.toFixed(4),
        vavg: avg.toFixed(4),
      };
    });
  }, [scopeKeys, scopeRows]);

  const exportWaveCsv = () => {
    if (scopeRows.length === 0) return;
    const headers = [xAxisLabel, ...scopeKeys];
    const lines = [headers.join(",")];
    scopeRows.forEach((r) => {
      lines.push([r.x, ...scopeKeys.map((k) => r[k] ?? 0)].join(","));
    });
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "eee_oscilloscope_waveform.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!simResult) {
    return (
      <section className="glass-panel rounded-3xl p-6 text-center text-xs text-[var(--text-secondary)]">
        Click <strong className="font-semibold text-[var(--text-primary)]">RUN</strong> in the top toolbar to calculate real Modified Nodal Analysis DC Operating Point, AC Bode Frequency Response, Time-Domain Waveforms, Virtual Instrument readouts, and Topology Insights.
      </section>
    );
  }

  return (
    <section className="glass-panel overflow-hidden rounded-3xl">
      {/* Safety notice */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 px-4 py-2 text-[11px] text-amber-700 dark:text-amber-300">
        <span className="flex items-center gap-1.5">
          <Info className="h-3.5 w-3.5 shrink-0" />
          {simResult.safety_disclaimer}
        </span>
        <span className="font-mono text-[var(--text-secondary)]">
          Solved in {simResult.execution_time_ms} ms
        </span>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-[var(--border-glass)] bg-[var(--surface-glass-strong)] px-3 py-2.5">
        {[
          { id: "oscilloscope", label: "Oscilloscope & Waveforms", icon: Activity },
          { id: "dc", label: "DC Operating Point & Sensitivity", icon: Zap },
          { id: "ac", label: "AC Bode & Impedance", icon: Radio },
          { id: "power_machine", label: "Power Electronics & Machines", icon: Cpu },
          { id: "topology", label: "Auto-Topology & Equations", icon: GitBranch },
          {
            id: "diagnostics",
            label: `Diagnostics & SPICE (${simResult.validation.issues.length})`,
            icon: FileCode2,
          },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id as AnalysisTab)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                active
                  ? "iridescent-sheen text-[var(--text-primary)] ring-1 ring-[var(--border-strong)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text-primary)]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      <div className="p-4">
        {/* TAB 1: OSCILLOSCOPE */}
        {tab === "oscilloscope" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {[
                  { id: "voltages", label: "Node Voltages (V)" },
                  { id: "currents", label: "Branch Currents (A)" },
                  { id: "power", label: "Power (W)" },
                  ...(simResult.power_electronics ? [{ id: "pe", label: "Power Electronics Switching" }] : []),
                  ...(simResult.digital_sequential ? [{ id: "digital", label: "Logic Analyzer" }] : []),
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setScopeSource(opt.id as typeof scopeSource)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium ${
                      scopeSource === opt.id
                        ? "border-cyan-500/50 bg-cyan-500/15 text-cyan-300"
                        : "border-slate-700 bg-slate-950 text-slate-400 hover:text-white"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-3 text-xs">
                <label className="flex items-center gap-1.5 text-slate-300">
                  <Sliders className="h-3.5 w-3.5 text-cyan-400" />
                  Window:
                  <input
                    type="range"
                    min={15}
                    max={100}
                    value={zoomPct}
                    onChange={(e) => setZoomPct(Number(e.target.value))}
                    className="w-24 accent-cyan-500"
                  />
                  <span className="font-mono text-cyan-300">{zoomPct}%</span>
                </label>

                <button
                  type="button"
                  onClick={exportWaveCsv}
                  disabled={scopeRows.length === 0}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:border-cyan-500/40 disabled:opacity-40"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export CSV
                </button>
              </div>
            </div>

            {scopeRows.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-xs text-slate-500">
                No time-domain traces in this mode. Select a waveform source above or ensure transient/power/digital mode is active.
              </div>
            ) : (
              <>
                <div className="flex flex-wrap gap-2">
                  {scopeKeys.map((k, idx) => (
                    <label
                      key={k}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1 text-xs"
                    >
                      <input
                        type="checkbox"
                        checked={!hiddenTraces[k]}
                        onChange={(e) =>
                          setHiddenTraces((p) => ({ ...p, [k]: !e.target.checked }))
                        }
                        className="accent-cyan-500"
                      />
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: TRACE_COLORS[idx % TRACE_COLORS.length] }}
                      />
                      <span className="font-mono text-slate-200">{k}</span>
                    </label>
                  ))}
                </div>

                <div className="h-72 w-full rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-3">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={scopeRows}>
                      <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" />
                      <XAxis dataKey="x" stroke={axisStroke} fontSize={11} />
                      <YAxis stroke={axisStroke} fontSize={11} />
                      <Tooltip contentStyle={chartTooltipStyle} />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      {scopeKeys.map((k, idx) =>
                        hiddenTraces[k] ? null : (
                          <Line
                            key={k}
                            type="monotone"
                            dataKey={k}
                            stroke={TRACE_COLORS[idx % TRACE_COLORS.length]}
                            strokeWidth={2}
                            dot={false}
                            isAnimationActive={false}
                          />
                        )
                      )}
                    </LineChart>
                  </ResponsiveContainer>
                </div>

                {/* Cursor Measurements + Summary Measurements + FFT */}
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs space-y-2">
                    <div className="font-semibold text-cyan-300">
                      Dual Cursor Measurements ({cursorMetrics?.trace})
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <label className="block">
                        <span className="text-slate-400">Cursor A ({cursorMetrics?.tA} ms)</span>
                        <input
                          type="range"
                          min={0}
                          max={100}
                          value={cursorAPct}
                          onChange={(e) => setCursorAPct(Number(e.target.value))}
                          className="w-full accent-cyan-400"
                        />
                      </label>
                      <label className="block">
                        <span className="text-slate-400">Cursor B ({cursorMetrics?.tB} ms)</span>
                        <input
                          type="range"
                          min={0}
                          max={100}
                          value={cursorBPct}
                          onChange={(e) => setCursorBPct(Number(e.target.value))}
                          className="w-full accent-emerald-400"
                        />
                      </label>
                    </div>
                    {cursorMetrics && (
                      <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-900 p-2 font-mono text-[11px] sm:grid-cols-4">
                        <div>Va: {cursorMetrics.vA}</div>
                        <div>Vb: {cursorMetrics.vB}</div>
                        <div>ΔV: {cursorMetrics.dv}</div>
                        <div>Δt: {cursorMetrics.dtMs} ms ({cursorMetrics.freqEstHz} Hz)</div>
                      </div>
                    )}
                    <div className="grid grid-cols-1 gap-1.5 pt-1 font-mono text-[11px] sm:grid-cols-2">
                      {scopeStats.map((s) => (
                        <div key={s.name} className="rounded bg-slate-900 px-2 py-1 text-slate-300">
                          <span className="text-cyan-300">{s.name}:</span> Vpp={s.vpp} | RMS={s.vrms} | Avg={s.vavg}
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* FFT Harmonic Spectrum */}
                  {simResult.advanced_analysis &&
                    simResult.advanced_analysis.fft_frequencies_hz.length > 0 && (
                      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
                        <div className="mb-2 flex items-center justify-between">
                          <span className="font-semibold text-violet-300">
                            FFT Frequency Spectrum
                          </span>
                          <span className="font-mono text-slate-300">
                            THD:{" "}
                            {simResult.advanced_analysis.thd_pct !== null &&
                            simResult.advanced_analysis.thd_pct !== undefined
                              ? `${simResult.advanced_analysis.thd_pct}%`
                              : "DC/N/A"}
                          </span>
                        </div>
                        <div className="h-36">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart
                              data={simResult.advanced_analysis.fft_frequencies_hz.map(
                                (f, i) => ({
                                  freq: `${Math.round(f)}Hz`,
                                  mag: simResult.advanced_analysis!.fft_magnitudes_v[i] ?? 0,
                                })
                              )}
                            >
                              <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" />
                              <XAxis dataKey="freq" stroke={axisStroke} fontSize={10} />
                              <YAxis stroke={axisStroke} fontSize={10} />
                              <Tooltip contentStyle={chartTooltipStyle} />
                              <Bar dataKey="mag" fill="#9D88D9" name="Amplitude (V)" />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}
                </div>
              </>
            )}
          </div>
        )}

        {/* TAB 2: DC OP & SENSITIVITY */}
        {tab === "dc" && (
          <div className="space-y-4">
            {!simResult.dc_op ? (
              <div className="text-xs text-slate-500">No analog DC operating point data.</div>
            ) : (
              <>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(simResult.dc_op.node_voltages).map(([node, v]) => (
                    <div
                      key={node}
                      className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-1.5 font-mono text-xs"
                    >
                      <span className="text-slate-400">V({node}): </span>
                      <span className="font-bold text-cyan-300">{v.toFixed(4)} V</span>
                    </div>
                  ))}
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 font-mono text-xs text-emerald-300">
                    Supplied: {simResult.dc_op.total_power_supplied_w} W | Dissipated:{" "}
                    {simResult.dc_op.total_power_dissipated_w} W
                  </div>
                </div>

                <div className="overflow-x-auto rounded-xl border border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 bg-slate-950 text-[11px] uppercase text-slate-400">
                      <tr>
                        <th className="px-3 py-2">Component</th>
                        <th className="px-3 py-2">Drop (V)</th>
                        <th className="px-3 py-2">Current (A)</th>
                        <th className="px-3 py-2">Conv / Electron</th>
                        <th className="px-3 py-2">Power (W)</th>
                        <th className="px-3 py-2">Region / Model</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800 bg-slate-950/40 font-mono">
                      {simResult.dc_op.components.map((c) => (
                        <tr key={c.component_id} className={c.overloaded ? "bg-rose-950/30" : ""}>
                          <td className="px-3 py-2 font-sans font-semibold text-white">
                            {c.label}
                          </td>
                          <td className="px-3 py-2 text-cyan-300">{c.voltage_drop_v.toFixed(4)}</td>
                          <td className="px-3 py-2 text-emerald-300">{c.current_a.toFixed(5)}</td>
                          <td className="px-3 py-2 text-[10px] text-slate-400">
                            {c.conventional_current_dir} | e-: {c.electron_flow_dir}
                          </td>
                          <td className="px-3 py-2 text-amber-300">{c.power_w.toFixed(5)}</td>
                          <td className="px-3 py-2">
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px]">
                              {c.operating_region}
                            </span>
                            {c.overloaded && (
                              <span className="ml-1 rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-300">
                                OVERLOAD
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {simResult.advanced_analysis && (
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs space-y-1.5">
                      <div className="font-semibold text-cyan-300">
                        Noise, Sensitivity & Efficiency
                      </div>
                      <div className="font-mono text-slate-300">
                        Johnson Thermal Noise Est:{" "}
                        {simResult.advanced_analysis.estimated_thermal_noise_uv_rms ?? "N/A"} µV RMS
                      </div>
                      <div className="font-mono text-slate-300">
                        Power Dissipation Efficiency:{" "}
                        {simResult.advanced_analysis.efficiency_pct ?? "N/A"}%
                      </div>
                      {simResult.advanced_analysis.sensitivities.length > 0 && (
                        <div className="pt-1 space-y-1">
                          {simResult.advanced_analysis.sensitivities.map((s) => (
                            <div
                              key={`${s.component}_${s.parameter}`}
                              className="flex justify-between font-mono text-[11px] text-slate-300"
                            >
                              <span>
                                {s.component}.{s.parameter}
                              </span>
                              <span className="text-amber-300">
                                S = {s.normalized_sensitivity}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    {simResult.dc_sweep && simResult.dc_sweep.sweep_values.length > 0 && (
                      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
                        <div className="mb-1.5 font-semibold text-emerald-300">
                          DC Parameter Sweep ({simResult.dc_sweep.component_id}.
                          {simResult.dc_sweep.param})
                        </div>
                        <div className="h-44">
                          <ResponsiveContainer width="100%" height="100%">
                            <LineChart
                              data={simResult.dc_sweep.sweep_values.map((v, i) => {
                                const row: Record<string, number> = { x: v };
                                Object.keys(simResult.dc_sweep!.node_traces).forEach((k) => {
                                  row[k] = simResult.dc_sweep!.node_traces[k][i] ?? 0;
                                });
                                return row;
                              })}
                            >
                              <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" />
                              <XAxis dataKey="x" stroke={axisStroke} fontSize={10} />
                              <YAxis stroke={axisStroke} fontSize={10} />
                              <Tooltip contentStyle={chartTooltipStyle} />
                              {Object.keys(simResult.dc_sweep.node_traces).map((k, idx) => (
                                <Line
                                  key={k}
                                  dataKey={k}
                                  stroke={TRACE_COLORS[idx % TRACE_COLORS.length]}
                                  dot={false}
                                />
                              ))}
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {/* TAB 3: AC BODE */}
        {tab === "ac" && (
          <div className="space-y-4">
            {!simResult.ac_sweep ? (
              <div className="text-xs text-slate-500">
                AC Frequency Response requires at least one excitation source and valid AC network.
              </div>
            ) : (
              <>
                <div className="flex flex-wrap gap-3 font-mono text-xs">
                  <span className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-cyan-300">
                    Transfer: {simResult.ac_sweep.input_node} -&gt; {simResult.ac_sweep.output_node}
                  </span>
                  <span className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-emerald-300">
                    Peak Gain: {simResult.ac_sweep.max_gain_db} dB
                  </span>
                  <span className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-amber-300">
                    -3 dB Cutoff: {simResult.ac_sweep.cutoff_3db_hz ?? "N/A"} Hz
                  </span>
                  <span className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 text-violet-300">
                    Resonance Peak: {simResult.ac_sweep.resonance_hz ?? "N/A"} Hz
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="h-64 rounded-xl border border-slate-800 bg-slate-950 p-2">
                    <div className="mb-1 px-2 text-[11px] font-semibold text-cyan-300">
                      Bode Magnitude (dB) vs Frequency (Hz)
                    </div>
                    <ResponsiveContainer width="100%" height="90%">
                      <LineChart
                        data={simResult.ac_sweep.frequencies_hz.map((f, i) => ({
                          freq: f >= 1000 ? `${(f / 1000).toFixed(1)}k` : `${Math.round(f)}`,
                          gain_db: simResult.ac_sweep!.gain_db[i],
                          phase_deg: simResult.ac_sweep!.phase_deg[i],
                        }))}
                      >
                        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" />
                        <XAxis dataKey="freq" stroke={axisStroke} fontSize={10} />
                        <YAxis stroke={axisStroke} fontSize={10} />
                        <Tooltip contentStyle={chartTooltipStyle} />
                        <Line dataKey="gain_db" name="Magnitude (dB)" stroke="#2C7A94" dot={false} strokeWidth={2} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>

                  <div className="h-64 rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-3">
                    <div className="mb-1 px-2 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
                      Phase Response (deg) vs Frequency (Hz)
                    </div>
                    <ResponsiveContainer width="100%" height="90%">
                      <LineChart
                        data={simResult.ac_sweep.frequencies_hz.map((f, i) => ({
                          freq: f >= 1000 ? `${(f / 1000).toFixed(1)}k` : `${Math.round(f)}`,
                          phase_deg: simResult.ac_sweep!.phase_deg[i],
                          z_in: simResult.ac_sweep!.input_impedance_ohm[i],
                        }))}
                      >
                        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" />
                        <XAxis dataKey="freq" stroke={axisStroke} fontSize={10} />
                        <YAxis stroke={axisStroke} fontSize={10} />
                        <Tooltip contentStyle={chartTooltipStyle} />
                        <Line dataKey="phase_deg" name="Phase (deg)" stroke="#D6A45C" dot={false} strokeWidth={2} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </>
            )}
          </div>
        )}

        {/* TAB 4: POWER ELECTRONICS & MACHINES */}
        {tab === "power_machine" && (
          <div className="space-y-4 text-xs">
            {!simResult.power_electronics &&
            !simResult.machine_analysis &&
            !simResult.digital_sequential ? (
              <div className="text-slate-500">
                Add components from Category E (Digital/Sequential), F (Electrical Machines), or G (Power Electronics) to view domain-specific characteristics here.
              </div>
            ) : (
              <>
                {simResult.power_electronics && (
                  <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                    <div className="font-bold text-cyan-300">
                      Power Electronics Converters &amp; Inverters
                    </div>
                    {((simResult.power_electronics.converters || []) as Array<Record<string, unknown>>).map(
                      (conv, idx) => (
                        <div key={idx} className="rounded-lg border border-slate-800 bg-slate-900 p-3 space-y-2">
                          <div className="font-semibold text-white">
                            {String(conv.label || conv.topology)}
                          </div>
                          <div className="grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4">
                            {Object.entries(conv)
                              .filter(([k]) => k !== "traces" && k !== "time_s" && k !== "component_id" && k !== "label")
                              .map(([k, v]) => (
                                <div key={k} className="rounded bg-slate-950 px-2 py-1">
                                  <span className="text-slate-400">{k}: </span>
                                  <span className="text-emerald-300">{String(v)}</span>
                                </div>
                              ))}
                          </div>
                        </div>
                      )
                    )}
                  </div>
                )}

                {simResult.machine_analysis && (
                  <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-violet-300">
                        Electrical Machines (Educational Mathematical Model)
                      </span>
                      <span className="text-[11px] text-amber-300">
                        {String(simResult.machine_analysis.support_note || "")}
                      </span>
                    </div>
                    {((simResult.machine_analysis.machines || []) as Array<Record<string, unknown>>).map(
                      (mach, idx) => {
                        const curveRpm = (mach.curve_rpm || []) as number[];
                        const curveTorque = (mach.curve_torque_nm || []) as number[];
                        return (
                          <div key={idx} className="rounded-lg border border-slate-800 bg-slate-900 p-3 space-y-3">
                            <div className="font-semibold text-white">
                              {String(mach.label || mach.machine_type)}
                            </div>
                            <div className="grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4">
                              {Object.entries(mach)
                                .filter(([k]) => !["traces", "time_s", "curve_rpm", "curve_torque_nm", "component_id", "label", "params"].includes(k))
                                .map(([k, v]) => (
                                  <div key={k} className="rounded bg-slate-950 px-2 py-1">
                                    <span className="text-slate-400">{k}: </span>
                                    <span className="text-cyan-300">
                                      {typeof v === "object" && v !== null ? JSON.stringify(v) : String(v)}
                                    </span>
                                  </div>
                                ))}
                            </div>
                            {curveRpm.length > 0 && (
                              <div className="h-52 w-full rounded bg-slate-950 p-2">
                                <div className="mb-1 text-[10px] font-semibold text-violet-300">
                                  Torque (N·m) vs Rotor Speed (RPM)
                                </div>
                                <ResponsiveContainer width="100%" height="90%">
                                  <LineChart
                                    data={curveRpm.map((rpm, i) => ({
                                      rpm,
                                      torque: curveTorque[i] ?? 0,
                                    }))}
                                  >
                                    <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" />
                                    <XAxis dataKey="rpm" stroke={axisStroke} fontSize={10} />
                                    <YAxis stroke={axisStroke} fontSize={10} />
                                    <Tooltip contentStyle={chartTooltipStyle} />
                                    <Line dataKey="torque" name="Torque (N·m)" stroke="#8A72C8" dot={false} strokeWidth={2} />
                                  </LineChart>
                                </ResponsiveContainer>
                              </div>
                            )}
                          </div>
                        );
                      }
                    )}
                  </div>
                )}

                {simResult.digital_sequential && (
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
                    <div className="font-bold text-emerald-300">
                      Digital &amp; Sequential Summary
                    </div>
                    <div className="font-mono text-slate-300">
                      Simulated {String(simResult.digital_sequential.cycles)} clock cycles | Final Register States:{" "}
                      {JSON.stringify(simResult.digital_sequential.final_states)}
                    </div>
                    {Array.isArray(simResult.digital_sequential.seven_segment_history) &&
                      simResult.digital_sequential.seven_segment_history.length > 0 && (
                        <div className="font-mono text-amber-300">
                          7-Segment Sequence:{" "}
                          {(simResult.digital_sequential.seven_segment_history as string[]).join(" -> ")}
                        </div>
                      )}
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {/* TAB 5: AUTO TOPOLOGY */}
        {tab === "topology" && (
          <div className="space-y-3">
            {simResult.auto_topology.length === 0 ? (
              <div className="text-xs text-slate-500">
                No named circuit pattern automatically matched; general MNA simulation results remain valid.
              </div>
            ) : (
              simResult.auto_topology.map((topo, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 text-xs space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-bold text-cyan-300">
                      {topo.detected_type}
                    </h4>
                    <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                      Detected
                    </span>
                  </div>
                  <p className="text-slate-300">{topo.summary}</p>
                  <div className="rounded-lg bg-slate-900 p-2.5 font-mono text-[11px] text-amber-200 space-y-1">
                    {topo.equations.map((eq, ei) => (
                      <div key={ei}>{eq}</div>
                    ))}
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 font-mono text-[11px]">
                    <div className="rounded bg-slate-900/80 p-2 text-slate-300">
                      <span className="text-cyan-400 font-semibold">Theory: </span>
                      {JSON.stringify(topo.theoretical_metrics)}
                    </div>
                    <div className="rounded bg-slate-900/80 p-2 text-slate-300">
                      <span className="text-emerald-400 font-semibold">Simulated: </span>
                      {JSON.stringify(topo.simulated_comparison)}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* TAB 6: DIAGNOSTICS & SPICE */}
        {tab === "diagnostics" && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="space-y-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Circuit Validation &amp; Fault Diagnostics
              </h4>
              {simResult.validation.issues.length === 0 ? (
                <div className="flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  Zero electrical errors, floating nodes, or component overloads detected.
                </div>
              ) : (
                simResult.validation.issues.map((iss, idx) => (
                  <div
                    key={idx}
                    className={`rounded-xl border p-3 text-xs ${
                      iss.severity === "error"
                        ? "border-rose-500/40 bg-rose-500/10 text-rose-200"
                        : iss.severity === "warning"
                        ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
                        : "border-cyan-500/40 bg-cyan-500/10 text-cyan-200"
                    }`}
                  >
                    <div className="flex items-center gap-1.5 font-bold">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                      [{iss.code}]
                    </div>
                    <p className="mt-1">{iss.message}</p>
                    {iss.suggestion && (
                      <p className="mt-1 text-[11px] opacity-90">
                        Suggested Fix: {iss.suggestion}
                      </p>
                    )}
                  </div>
                ))
              )}
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                  SPICE-Compatible Netlist (.cir)
                </h4>
                <span className="font-mono text-[10px] text-slate-400">
                  Engine: Internal NumPy MNA{" "}
                  {simResult.validation.ngspice_available ? "+ ngspice" : ""}
                </span>
              </div>
              <pre className="max-h-72 overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-cyan-200">
                {simResult.spice_netlist}
              </pre>
            </div>
          </div>
        )}
      </div>
    </section>
  );
};
