import React, { useEffect, useState } from "react";
import { Play, Zap } from "lucide-react";
import { extractApiErrorMessage } from "../../api/client";
import { verificationApi } from "../../api/verification";
import { SimulateResponse } from "../../types/api";
import { AlertBanner } from "../common/AlertBanner";

interface SimulationPanelProps {
  circuitId: string;
  inputNames: string[];
  outputNames: string[];
  onLiveSignals: (signals: Record<string, number> | undefined) => void;
}

export const SimulationPanel: React.FC<SimulationPanelProps> = ({
  circuitId,
  inputNames,
  outputNames,
  onLiveSignals,
}) => {
  const [vector, setVector] = useState<Record<string, number>>({});
  const [batchText, setBatchText] = useState("");
  const [mode, setMode] = useState<"interactive" | "batch">("interactive");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SimulateResponse | null>(null);

  useEffect(() => {
    const initial: Record<string, number> = {};
    inputNames.forEach((name) => {
      initial[name] = vector[name] ?? 0;
    });
    setVector(initial);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [circuitId, inputNames.join(",")]);

  const toggleBit = (name: string) => {
    setVector((prev) => ({ ...prev, [name]: prev[name] === 1 ? 0 : 1 }));
  };

  const runSimulation = async () => {
    setLoading(true);
    setError(null);
    try {
      if (mode === "interactive") {
        const res = await verificationApi.simulate(circuitId, {
          inputs: vector,
        });
        setResult(res);
        if (res.results[0]) {
          onLiveSignals(res.results[0].node_values);
        }
      } else {
        const parsed = JSON.parse(batchText) as Record<string, number>[];
        if (!Array.isArray(parsed) || parsed.length === 0) {
          throw new Error("Batch payload must be a non-empty JSON array.");
        }
        const res = await verificationApi.simulate(circuitId, {
          vectors: parsed,
        });
        setResult(res);
        if (res.results[0]) {
          onLiveSignals(res.results[0].node_values);
        }
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-[var(--text-primary)]">
            Live Boolean Simulation
          </h3>
          <p className="text-xs text-[var(--text-secondary)]">
            Toggle primary inputs and inspect live gate outputs and canvas signal propagation.
          </p>
        </div>
        <div className="glass-panel flex rounded-xl p-1 text-xs">
          <button
            type="button"
            onClick={() => setMode("interactive")}
            className={`rounded-lg px-3 py-1.5 font-medium transition ${
              mode === "interactive"
                ? "iridescent-sheen text-[var(--text-primary)] shadow-sm"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            Interactive Pins
          </button>
          <button
            type="button"
            onClick={() => setMode("batch")}
            className={`rounded-lg px-3 py-1.5 font-medium transition ${
              mode === "batch"
                ? "iridescent-sheen text-[var(--text-primary)] shadow-sm"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            Batch Vectors
          </button>
        </div>
      </div>

      {error && (
        <AlertBanner
          variant="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {mode === "interactive" ? (
        <div className="glass-panel flex flex-wrap items-center gap-3 rounded-2xl p-4">
          {inputNames.map((name) => {
            const val = vector[name] ?? 0;
            return (
              <button
                key={name}
                type="button"
                onClick={() => toggleBit(name)}
                className={`flex items-center gap-2.5 rounded-xl border px-3 py-2 font-mono text-sm transition ${
                  val === 1
                    ? "border-emerald-500/45 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                    : "border-[var(--border-glass)] bg-[var(--surface-glass-strong)] text-[var(--text-primary)] hover:border-[#83B8D1]"
                }`}
              >
                <span className="font-semibold">{name}</span>
                <span
                  className={`rounded-md px-2 py-0.5 text-xs font-bold ${
                    val === 1
                      ? "bg-emerald-600 text-white"
                      : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                  }`}
                >
                  {val}
                </span>
              </button>
            );
          })}

          <button
            type="button"
            onClick={() => void runSimulation()}
            disabled={loading}
            className="btn-pearl-primary ml-auto inline-flex items-center gap-2 px-4 py-2 text-sm font-semibold disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {loading ? "Simulating..." : "Simulate Vector"}
          </button>
        </div>
      ) : (
        <div className="glass-panel space-y-3 rounded-2xl p-4">
          <label className="block text-xs font-medium text-[var(--text-secondary)]">
            Input Vectors JSON Array (keys: {inputNames.join(", ")})
          </label>
          <textarea
            rows={4}
            value={batchText}
            onChange={(e) => setBatchText(e.target.value)}
            placeholder={JSON.stringify(
              [Object.fromEntries(inputNames.map((n) => [n, 0]))],
              null,
              2
            )}
            className="pearl-input w-full p-3 font-mono text-xs"
          />
          <button
            type="button"
            onClick={() => void runSimulation()}
            disabled={loading}
            className="btn-pearl-primary inline-flex items-center gap-2 px-4 py-2 text-sm font-semibold disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {loading ? "Running Batch..." : "Run Batch Simulation"}
          </button>
        </div>
      )}

      {result && (
        <div className="glass-panel space-y-3 rounded-2xl p-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1.5 font-semibold text-sky-700 dark:text-[#B8E8F2]">
              <Zap className="h-4 w-4" />
              Simulation Output ({result.results.length} vector
              {result.results.length > 1 ? "s" : ""})
            </span>
            <span className="font-mono">{result.execution_time_ms} ms</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left font-mono text-xs">
              <thead>
                <tr className="border-b border-[var(--border-glass)] text-[var(--text-secondary)]">
                  <th className="py-2 pr-3">#</th>
                  {inputNames.map((inp) => (
                    <th key={inp} className="px-2 py-2 text-emerald-700 dark:text-emerald-400">
                      {inp}
                    </th>
                  ))}
                  {outputNames.map((out) => (
                    <th key={out} className="px-2 py-2 text-amber-700 dark:text-amber-400">
                      {out}
                    </th>
                  ))}
                  <th className="py-2 pl-3 text-[var(--text-secondary)]">Internal Nets</th>
                </tr>
              </thead>
              <tbody>
                {result.results.map((row, idx) => (
                  <tr
                    key={idx}
                    className="border-b border-[var(--border-glass)]/60 hover:bg-[var(--surface-hover)]"
                  >
                    <td className="py-2 pr-3 text-[var(--text-muted)]">{idx + 1}</td>
                    {inputNames.map((inp) => (
                      <td key={inp} className="px-2 py-2 text-[var(--text-primary)]">
                        {row.inputs[inp]}
                      </td>
                    ))}
                    {outputNames.map((out) => (
                      <td key={out} className="px-2 py-2">
                        <span
                          className={`inline-block rounded-md px-2 py-0.5 font-bold ${
                            row.outputs[out] === 1
                              ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                              : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                          }`}
                        >
                          {row.outputs[out]}
                        </span>
                      </td>
                    ))}
                    <td className="py-2 pl-3 text-[var(--text-secondary)]">
                      {Object.entries(row.node_values)
                        .filter(
                          ([k]) =>
                            !inputNames.includes(k) && !outputNames.includes(k)
                        )
                        .map(([k, v]) => `${k}=${v}`)
                        .join(", ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
