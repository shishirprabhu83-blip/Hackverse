import React, { useEffect, useState } from "react";
import { CheckCircle2, ShieldAlert, ShieldCheck } from "lucide-react";
import { circuitsApi } from "../../api/circuits";
import { extractApiErrorMessage } from "../../api/client";
import { verificationApi } from "../../api/verification";
import {
  CircuitResponse,
  ExpectedTruthRow,
  VerifySpecResponse,
} from "../../types/api";
import { AlertBanner } from "../common/AlertBanner";

interface VerificationPanelProps {
  circuitId: string;
  inputNames: string[];
  outputNames: string[];
}

export const VerificationPanel: React.FC<VerificationPanelProps> = ({
  circuitId,
  inputNames,
  outputNames,
}) => {
  const [mode, setMode] = useState<"expressions" | "truth_table" | "reference">(
    "expressions"
  );
  const [exprMap, setExprMap] = useState<Record<string, string>>({});
  const [truthJson, setTruthJson] = useState("");
  const [otherCircuits, setOtherCircuits] = useState<CircuitResponse[]>([]);
  const [refCircuitId, setRefCircuitId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<VerifySpecResponse | null>(null);

  useEffect(() => {
    const defaults: Record<string, string> = {};
    outputNames.forEach((o) => {
      defaults[o] = exprMap[o] || "";
    });
    setExprMap(defaults);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [circuitId, outputNames.join(",")]);

  useEffect(() => {
    void circuitsApi
      .list({ limit: 100 })
      .then((res) => {
        const candidates = res.items.filter((c) => c.id !== circuitId);
        setOtherCircuits(candidates);
        if (candidates[0] && !refCircuitId) {
          setRefCircuitId(candidates[0].id);
        }
      })
      .catch(() => {});
  }, [circuitId, refCircuitId]);

  const handleVerify = async () => {
    setLoading(true);
    setError(null);
    try {
      if (mode === "expressions") {
        const cleaned = Object.fromEntries(
          Object.entries(exprMap).filter(([, v]) => v.trim().length > 0)
        );
        if (Object.keys(cleaned).length === 0) {
          throw new Error("Enter at least one expected Boolean expression.");
        }
        const res = await verificationApi.verify(circuitId, {
          expected_expressions: cleaned,
        });
        setResult(res);
      } else if (mode === "truth_table") {
        const parsed = JSON.parse(truthJson) as ExpectedTruthRow[];
        const res = await verificationApi.verify(circuitId, {
          expected_truth_table: parsed,
        });
        setResult(res);
      } else {
        const target = otherCircuits.find((c) => c.id === refCircuitId);
        if (!target) {
          throw new Error("Select a saved reference circuit to compare against.");
        }
        const res = await verificationApi.verify(circuitId, {
          reference_circuit: target.circuit_json,
        });
        setResult(res);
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
            Automated Circuit Verification
          </h3>
          <p className="text-xs text-[var(--text-secondary)]">
            Verify circuit behavior exhaustively against Boolean formulas, expected truth rows, or a golden circuit.
          </p>
        </div>
        <div className="glass-panel flex rounded-xl p-1 text-xs">
          {(
            [
              ["expressions", "Boolean Specs"],
              ["truth_table", "Truth Rows"],
              ["reference", "Golden Circuit"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setMode(key)}
              className={`rounded-lg px-3 py-1.5 font-medium transition ${
                mode === key
                  ? "iridescent-sheen text-[var(--text-primary)] shadow-sm"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <AlertBanner
          variant="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      <div className="glass-panel space-y-3 rounded-2xl p-4">
        {mode === "expressions" && (
          <div className="space-y-3">
            <p className="text-xs text-[var(--text-secondary)]">
              Allowed variables:{" "}
              <span className="font-mono font-semibold text-emerald-700 dark:text-emerald-300">
                {inputNames.join(", ")}
              </span>{" "}
              (operators: <code>&amp;</code>, <code>|</code>, <code>~</code>,{" "}
              <code>^</code>, <code>AND</code>, <code>OR</code>,{" "}
              <code>NOT</code>, <code>XOR</code>)
            </p>
            {outputNames.map((out) => (
              <div key={out} className="flex flex-col gap-1 sm:flex-row sm:items-center">
                <label className="w-28 shrink-0 font-mono text-xs font-semibold text-amber-700 dark:text-amber-300">
                  {out} =
                </label>
                <input
                  type="text"
                  value={exprMap[out] ?? ""}
                  onChange={(e) =>
                    setExprMap((prev) => ({ ...prev, [out]: e.target.value }))
                  }
                  placeholder={`e.g. ${inputNames.slice(0, 2).join(" ^ ") || "A & B"}`}
                  className="pearl-input flex-1 px-3 py-2 font-mono text-xs"
                />
              </div>
            ))}
          </div>
        )}

        {mode === "truth_table" && (
          <div>
            <label className="mb-1.5 block text-xs text-[var(--text-secondary)]">
              Expected Truth Table Rows JSON
            </label>
            <textarea
              rows={5}
              value={truthJson}
              onChange={(e) => setTruthJson(e.target.value)}
              placeholder={JSON.stringify(
                [
                  {
                    inputs: Object.fromEntries(inputNames.map((i) => [i, 0])),
                    expected_outputs: Object.fromEntries(
                      outputNames.map((o) => [o, 0])
                    ),
                  },
                ],
                null,
                2
              )}
              className="pearl-input w-full p-3 font-mono text-xs"
            />
          </div>
        )}

        {mode === "reference" && (
          <div>
            <label className="mb-1.5 block text-xs text-[var(--text-secondary)]">
              Select Golden Reference Circuit
            </label>
            {otherCircuits.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">
                Save another circuit with matching inputs/outputs to use as a golden reference.
              </p>
            ) : (
              <select
                value={refCircuitId}
                onChange={(e) => setRefCircuitId(e.target.value)}
                className="pearl-input w-full px-3 py-2 text-sm"
              >
                {otherCircuits.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.input_names.join(", ")} →{" "}
                    {c.output_names.join(", ")})
                  </option>
                ))}
              </select>
            )}
          </div>
        )}

        <button
          type="button"
          onClick={() => void handleVerify()}
          disabled={loading}
          className="btn-pearl-primary inline-flex items-center gap-2 px-4 py-2 text-sm font-semibold disabled:opacity-50"
        >
          <ShieldCheck className="h-4 w-4" />
          {loading ? "Verifying..." : "Run Automated Verification"}
        </button>
      </div>

      {result && (
        <div
          className={`space-y-4 rounded-2xl border p-4 backdrop-blur-md ${
            result.passed
              ? "border-emerald-500/35 bg-emerald-500/10"
              : "border-rose-500/35 bg-rose-500/10"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {result.passed ? (
                <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <ShieldAlert className="h-5 w-5 text-rose-600 dark:text-rose-400" />
              )}
              <div>
                <div className="font-semibold text-[var(--text-primary)]">
                  {result.passed ? "VERIFICATION PASSED" : "VERIFICATION FAILED"}
                </div>
                <div className="text-xs text-[var(--text-secondary)]">{result.summary}</div>
              </div>
            </div>
            <div className="flex gap-4 font-mono text-xs text-[var(--text-secondary)]">
              <div>
                Accuracy:{" "}
                <strong className="text-[var(--text-primary)]">{result.accuracy_pct}%</strong>
              </div>
              <div>
                Cases:{" "}
                <strong className="text-[var(--text-primary)]">
                  {result.passed_cases}/{result.total_cases_checked}
                </strong>
              </div>
              <div className="text-[var(--text-muted)]">{result.execution_time_ms} ms</div>
            </div>
          </div>

          {result.mismatches.length > 0 && (
            <div className="glass-panel overflow-x-auto rounded-xl border-rose-500/30 p-3">
              <div className="mb-2 text-xs font-semibold text-rose-600 dark:text-rose-300">
                Counterexample Mismatches
              </div>
              <table className="w-full text-left font-mono text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-glass)] text-[var(--text-secondary)]">
                    <th className="py-1.5 pr-3">Input Vector</th>
                    <th className="px-3 py-1.5">Expected</th>
                    <th className="py-1.5 pl-3">Actual</th>
                  </tr>
                </thead>
                <tbody>
                  {result.mismatches.map((m, i) => (
                    <tr key={i} className="border-b border-[var(--border-glass)]/50">
                      <td className="py-1.5 pr-3 text-emerald-700 dark:text-emerald-300">
                        {JSON.stringify(m.inputs)}
                      </td>
                      <td className="px-3 py-1.5 text-sky-700 dark:text-cyan-300">
                        {JSON.stringify(m.expected)}
                      </td>
                      <td className="py-1.5 pl-3 text-rose-600 dark:text-rose-300">
                        {JSON.stringify(m.actual)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
