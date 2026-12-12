import React, { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw, Table as TableIcon } from "lucide-react";
import { extractApiErrorMessage } from "../../api/client";
import { verificationApi } from "../../api/verification";
import { TruthTableResponse } from "../../types/api";
import { AlertBanner } from "../common/AlertBanner";
import { LoadingSpinner } from "../common/LoadingSpinner";

interface TruthTablePanelProps {
  circuitId: string;
  circuitUpdatedAt?: string;
  refreshSignal?: number;
  hasUnsavedChanges?: boolean;
}

export const TruthTablePanel: React.FC<TruthTablePanelProps> = ({
  circuitId,
  circuitUpdatedAt,
  refreshSignal = 0,
  hasUnsavedChanges = false,
}) => {
  const [table, setTable] = useState<TruthTableResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchTruthTable = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await verificationApi.truthTable(circuitId);
      setTable(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [circuitId]);

  useEffect(() => {
    let cancelled = false;
    setTable(null);
    setLoading(true);
    setError(null);
    verificationApi
      .truthTable(circuitId)
      .then((res) => {
        if (!cancelled) {
          setTable(res);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(extractApiErrorMessage(err));
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [circuitId, circuitUpdatedAt, refreshSignal]);

  const exportCsv = () => {
    if (!table) return;
    const headers = [...table.input_names, ...table.output_names];
    const lines = [
      headers.join(","),
      ...table.rows.map((r) =>
        [
          ...table.input_names.map((i) => r.inputs[i]),
          ...table.output_names.map((o) => r.outputs[o]),
        ].join(",")
      ),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `truth_table_${circuitId}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-[var(--text-primary)]">
            Exhaustive Truth Table Generator
          </h3>
          <p className="text-xs text-[var(--text-secondary)]">
            Compute all 2^N input combinations using vectorized NumPy simulation.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {table && (
            <button
              type="button"
              onClick={exportCsv}
              className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </button>
          )}
          <button
            type="button"
            onClick={() => void fetchTruthTable()}
            disabled={loading}
            className="btn-pearl-primary inline-flex items-center gap-2 px-4 py-2 text-sm font-semibold disabled:opacity-50"
          >
            {table ? (
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            ) : (
              <TableIcon className="h-4 w-4" />
            )}
            {loading
              ? "Generating..."
              : table
              ? "Regenerate Truth Table"
              : "Generate Truth Table"}
          </button>
        </div>
      </div>

      {hasUnsavedChanges && (
        <AlertBanner
          variant="info"
          message="Your canvas has unsaved edits. Click Save Changes above to include them in the generated truth table."
        />
      )}

      {error && (
        <AlertBanner
          variant="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {loading && !table && (
        <LoadingSpinner label="Generating exhaustive truth table..." />
      )}

      {table && (
        <div className="glass-panel rounded-2xl p-4">
          <div className="mb-3 flex items-center justify-between text-xs text-[var(--text-secondary)]">
            <span>
              Total combinations:{" "}
              <strong className="font-mono text-[var(--text-primary)]">{table.total_rows}</strong>
            </span>
            <span className="font-mono">{table.execution_time_ms} ms</span>
          </div>

          <div className="max-h-96 overflow-auto rounded-xl border border-[var(--border-glass)]">
            <table className="w-full border-collapse text-left font-mono text-xs">
              <thead className="sticky top-0 bg-[var(--surface-glass-strong)] backdrop-blur-md">
                <tr className="border-b border-[var(--border-glass)]">
                  <th className="px-3 py-2 text-[var(--text-muted)]">#</th>
                  {table.input_names.map((inp) => (
                    <th key={inp} className="px-3 py-2 text-emerald-700 dark:text-emerald-300">
                      {inp}
                    </th>
                  ))}
                  {table.output_names.map((out) => (
                    <th key={out} className="px-3 py-2 text-amber-700 dark:text-amber-300">
                      {out}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((row, idx) => (
                  <tr
                    key={idx}
                    className="border-b border-[var(--border-glass)]/60 hover:bg-[var(--surface-hover)]"
                  >
                    <td className="px-3 py-1.5 text-[var(--text-muted)]">{idx}</td>
                    {table.input_names.map((inp) => (
                      <td key={inp} className="px-3 py-1.5 text-[var(--text-primary)]">
                        {row.inputs[inp]}
                      </td>
                    ))}
                    {table.output_names.map((out) => (
                      <td key={out} className="px-3 py-1.5">
                        <span
                          className={`inline-block rounded-md px-2 py-0.5 font-semibold ${
                            row.outputs[out] === 1
                              ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                              : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                          }`}
                        >
                          {row.outputs[out]}
                        </span>
                      </td>
                    ))}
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
