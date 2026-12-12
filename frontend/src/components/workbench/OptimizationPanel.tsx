import React, { useEffect, useState } from "react";
import { GitCompare, Sparkles, Upload } from "lucide-react";
import { analysisApi } from "../../api/analysis";
import { circuitsApi } from "../../api/circuits";
import { extractApiErrorMessage } from "../../api/client";
import { verificationApi } from "../../api/verification";
import {
  CircuitDefinition,
  CircuitResponse,
  EquivalenceResponse,
  SimplifyResponse,
} from "../../types/api";
import { AlertBanner } from "../common/AlertBanner";

interface OptimizationPanelProps {
  circuitId: string;
  inputNames: string[];
  outputNames: string[];
  onLoadSimplifiedNetlist: (netlist: CircuitDefinition) => void;
}

export const OptimizationPanel: React.FC<OptimizationPanelProps> = ({
  circuitId,
  inputNames,
  outputNames,
  onLoadSimplifiedNetlist,
}) => {
  const [form, setForm] = useState<"dnf" | "cnf" | "both">("dnf");
  const [simpLoading, setSimpLoading] = useState(false);
  const [simpResult, setSimpResult] = useState<SimplifyResponse | null>(null);

  const [eqMode, setEqMode] = useState<"circuit" | "expressions">("circuit");
  const [otherCircuits, setOtherCircuits] = useState<CircuitResponse[]>([]);
  const [targetCircuitId, setTargetCircuitId] = useState("");
  const [exprMap, setExprMap] = useState<Record<string, string>>({});
  const [eqLoading, setEqLoading] = useState(false);
  const [eqResult, setEqResult] = useState<EquivalenceResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void circuitsApi
      .list({ limit: 100 })
      .then((res) => {
        const candidates = res.items.filter((c) => c.id !== circuitId);
        setOtherCircuits(candidates);
        if (candidates[0]) setTargetCircuitId(candidates[0].id);
      })
      .catch(() => {});
  }, [circuitId]);

  const handleSimplify = async () => {
    setSimpLoading(true);
    setError(null);
    try {
      const res = await analysisApi.simplify(circuitId, {
        form,
        synthesize_netlist: true,
      });
      setSimpResult(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSimpLoading(false);
    }
  };

  const handleEquivalence = async () => {
    setEqLoading(true);
    setError(null);
    try {
      if (eqMode === "circuit") {
        if (!targetCircuitId) {
          throw new Error("Select another saved circuit to check equivalence.");
        }
        const res = await verificationApi.checkEquivalence(circuitId, {
          target_circuit_id: targetCircuitId,
        });
        setEqResult(res);
      } else {
        const cleaned = Object.fromEntries(
          Object.entries(exprMap).filter(([, v]) => v.trim().length > 0)
        );
        if (Object.keys(cleaned).length === 0) {
          throw new Error("Enter at least one target Boolean expression.");
        }
        const res = await verificationApi.checkEquivalence(circuitId, {
          target_expressions: cleaned,
        });
        setEqResult(res);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setEqLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <AlertBanner
          variant="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {/* SymPy Boolean Simplification */}
      <div className="glass-panel space-y-4 rounded-2xl p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold text-[var(--text-primary)]">
              Boolean Optimization (SymPy)
            </h3>
            <p className="text-xs text-[var(--text-secondary)]">
              Minimize Sum-of-Products (DNF) or Product-of-Sums (CNF) logic and synthesize an optimized netlist.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={form}
              onChange={(e) =>
                setForm(e.target.value as "dnf" | "cnf" | "both")
              }
              className="pearl-input px-3 py-2 text-xs"
            >
              <option value="dnf">DNF (SOP)</option>
              <option value="cnf">CNF (POS)</option>
              <option value="both">Best of DNF/CNF</option>
            </select>
            <button
              type="button"
              onClick={() => void handleSimplify()}
              disabled={simpLoading}
              className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {simpLoading ? "Optimizing..." : "Optimize Circuit"}
            </button>
          </div>
        </div>

        {simpResult && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs">
              <span className="text-emerald-700 dark:text-emerald-200">
                Literals:{" "}
                <strong className="font-mono">
                  {simpResult.total_original_literals} →{" "}
                  {simpResult.total_simplified_literals}
                </strong>{" "}
                ({simpResult.overall_reduction_pct}% reduction)
              </span>
              {simpResult.simplified_circuit_json && (
                <button
                  type="button"
                  onClick={() =>
                    onLoadSimplifiedNetlist(simpResult.simplified_circuit_json)
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white transition hover:bg-emerald-500"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Load Optimized Netlist ({simpResult.simplified_gate_count}{" "}
                  gates)
                </button>
              )}
            </div>

            <div className="space-y-2">
              {simpResult.outputs.map((out) => (
                <div
                  key={out.output_name}
                  className="glass-panel rounded-xl p-3 font-mono text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-amber-700 dark:text-amber-300">
                      Output: {out.output_name}
                    </span>
                    <span className="text-sky-700 dark:text-cyan-300">
                      {out.literal_reduction_pct}% literal reduction
                    </span>
                  </div>
                  <div className="mt-1.5 text-[var(--text-secondary)]">
                    Original: <span className="text-[var(--text-primary)]">{out.original_expression}</span>
                  </div>
                  <div className="mt-1 text-emerald-700 dark:text-emerald-300">
                    Simplified DNF: {out.simplified_dnf}
                  </div>
                  <div className="mt-1 text-sky-700 dark:text-sky-300">
                    Simplified CNF: {out.simplified_cnf}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Formal SAT Equivalence Checking */}
      <div className="glass-panel space-y-4 rounded-2xl p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold text-[var(--text-primary)]">
              Formal Circuit Equivalence Checking (SymPy SAT)
            </h3>
            <p className="text-xs text-[var(--text-secondary)]">
              Prove functional equivalence across all outputs or find an exact counterexample vector.
            </p>
          </div>
          <div className="glass-panel flex rounded-xl p-1 text-xs">
            <button
              type="button"
              onClick={() => setEqMode("circuit")}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                eqMode === "circuit"
                  ? "iridescent-sheen text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              Saved Circuit
            </button>
            <button
              type="button"
              onClick={() => setEqMode("expressions")}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                eqMode === "expressions"
                  ? "iridescent-sheen text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              Expressions
            </button>
          </div>
        </div>

        {eqMode === "circuit" ? (
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={targetCircuitId}
              onChange={(e) => setTargetCircuitId(e.target.value)}
              className="pearl-input flex-1 px-3 py-2 text-sm"
            >
              {otherCircuits.length === 0 ? (
                <option value="">No other saved circuits available</option>
              ) : (
                otherCircuits.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.gate_count} gates)
                  </option>
                ))
              )}
            </select>
            <button
              type="button"
              onClick={() => void handleEquivalence()}
              disabled={eqLoading || otherCircuits.length === 0}
              className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              <GitCompare className="h-3.5 w-3.5" />
              {eqLoading ? "Checking..." : "Check Equivalence"}
            </button>
          </div>
        ) : (
          <div className="space-y-2">
            {outputNames.map((out) => (
              <div key={out} className="flex items-center gap-2">
                <span className="w-24 font-mono text-xs font-semibold text-amber-700 dark:text-amber-300">
                  {out} ≡
                </span>
                <input
                  type="text"
                  value={exprMap[out] ?? ""}
                  onChange={(e) =>
                    setExprMap((prev) => ({ ...prev, [out]: e.target.value }))
                  }
                  placeholder={`Target expression using ${inputNames.join(", ")}`}
                  className="pearl-input flex-1 px-3 py-2 font-mono text-xs"
                />
              </div>
            ))}
            <button
              type="button"
              onClick={() => void handleEquivalence()}
              disabled={eqLoading}
              className="btn-pearl-primary mt-2 inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              <GitCompare className="h-3.5 w-3.5" />
              {eqLoading ? "Checking..." : "Check Formal Equivalence"}
            </button>
          </div>
        )}

        {eqResult && (
          <div
            className={`rounded-xl border p-3 text-xs ${
              eqResult.equivalent
                ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-200"
                : "border-rose-500/35 bg-rose-500/10 text-rose-700 dark:text-rose-200"
            }`}
          >
            <div className="font-semibold">{eqResult.summary}</div>
            <div className="mt-2 space-y-1 font-mono">
              {eqResult.checked_outputs.map((detail) => (
                <div key={detail.output_name}>
                  {detail.output_name}:{" "}
                  {detail.equivalent
                    ? "EQUIVALENT"
                    : `NOT EQUIVALENT — Counterexample ${JSON.stringify(
                        detail.counterexample
                      )} (actual=${detail.actual_value_at_counterexample}, expected=${detail.expected_value_at_counterexample})`}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
