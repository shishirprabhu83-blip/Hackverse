import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  FlaskConical,
  GraduationCap,
  Play,
} from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { eeeApi } from "../api/eee";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { useAgent } from "../context/AgentContext";
import {
  EEECurriculumExperiment,
  EEESimulationResponse,
} from "../types/api";

export const EEELearningPage: React.FC = () => {
  const navigate = useNavigate();
  const { registerUIHandlers } = useAgent();
  const [subjects, setSubjects] = useState<string[]>([]);
  const [experiments, setExperiments] = useState<EEECurriculumExperiment[]>([]);
  const [subjectFilter, setSubjectFilter] = useState("");
  const [diffFilter, setDiffFilter] = useState("");
  const [activeId, setActiveId] = useState<string>("");

  const [inlineResult, setInlineResult] = useState<EEESimulationResponse | null>(
    null
  );
  const [runningInline, setRunningInline] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const res = await eeeApi.getCurriculum();
        setSubjects(res.subjects);
        setExperiments(res.items);
        if (res.items[0]) setActiveId(res.items[0].id);
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, []);

  const filtered = useMemo(() => {
    return experiments.filter((e) => {
      if (subjectFilter && e.subject !== subjectFilter) return false;
      if (diffFilter && e.difficulty !== diffFilter) return false;
      return true;
    });
  }, [diffFilter, experiments, subjectFilter]);

  const activeExp = useMemo(
    () => filtered.find((e) => e.id === activeId) || filtered[0] || null,
    [activeId, filtered]
  );

  const handleRunInline = async () => {
    if (!activeExp) return;
    setRunningInline(true);
    setError(null);
    try {
      const res = await eeeApi.simulate(activeExp.circuit_json);
      setInlineResult(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setRunningInline(false);
    }
  };

  useEffect(() => {
    return registerUIHandlers("eee_learning", {
      setLearningFilter: (filter) => {
        if (filter.subject !== undefined) setSubjectFilter(filter.subject);
        if (filter.experiment_id) {
          setActiveId(filter.experiment_id);
          const matched = experiments.find((e) => e.id === filter.experiment_id);
          if (matched && filter.run_inline) {
            void eeeApi
              .simulate(matched.circuit_json)
              .then((res) => setInlineResult(res))
              .catch(() => {});
          }
        }
      },
    });
  }, [experiments, registerUIHandlers]);

  return (
    <AppShell title="Engineering Learning & Guided Experiments">
      {loading ? (
        <LoadingSpinner label="Loading EEE Laboratory Curriculum..." />
      ) : (
        <div className="space-y-5">
          {error && (
            <AlertBanner
              variant="error"
              message={error}
              onDismiss={() => setError(null)}
            />
          )}

          {/* Filter Strip */}
          <div className="glass-panel flex flex-wrap items-center justify-between gap-3 rounded-3xl p-4">
            <div className="flex items-center gap-3">
              <div className="iridescent-sheen flex h-10 w-10 items-center justify-center rounded-2xl border border-[var(--border-glass)] text-[var(--text-primary)]">
                <GraduationCap className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-[var(--text-primary)]">
                  11-Subject Electrical &amp; Electronics Lab Curriculum
                </h2>
                <p className="text-xs text-[var(--text-secondary)]">
                  Real MNA/ODE experiment verification with theory, formulas, and instant lab loading
                </p>
              </div>
            </div>

            <div className="flex flex-wrap gap-2 text-xs">
              <select
                value={subjectFilter}
                onChange={(e) => setSubjectFilter(e.target.value)}
                className="pearl-input px-3 py-2"
              >
                <option value="">All 11 Engineering Subjects</option>
                {subjects.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <select
                value={diffFilter}
                onChange={(e) => setDiffFilter(e.target.value)}
                className="pearl-input px-3 py-2"
              >
                <option value="">All Levels</option>
                <option value="Beginner">Beginner</option>
                <option value="Intermediate">Intermediate</option>
                <option value="Advanced">Advanced</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Experiment List */}
            <div className="space-y-2 lg:col-span-4">
              {filtered.map((exp) => (
                <button
                  key={exp.id}
                  type="button"
                  onClick={() => {
                    setActiveId(exp.id);
                    setInlineResult(null);
                  }}
                  className={`w-full rounded-2xl border p-3.5 text-left transition ${
                    activeExp?.id === exp.id
                      ? "iridescent-sheen border-[#83B8D1] shadow-sm"
                      : "glass-panel hover:border-[#83B8D1]/60"
                  }`}
                >
                  <div className="flex items-center justify-between text-[10px]">
                    <span className="font-semibold uppercase tracking-wider text-sky-700 dark:text-[#B8E8F2]">
                      {exp.subject}
                    </span>
                    <span
                      className={`rounded-md px-1.5 py-0.5 font-semibold ${
                        exp.difficulty === "Beginner"
                          ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                          : exp.difficulty === "Intermediate"
                          ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                          : "bg-rose-500/15 text-rose-700 dark:text-rose-300"
                      }`}
                    >
                      {exp.difficulty}
                    </span>
                  </div>
                  <div className="mt-1 text-sm font-bold text-[var(--text-primary)]">
                    {exp.title}
                  </div>
                </button>
              ))}
            </div>

            {/* Active Experiment Bench Sheet */}
            {activeExp && (
              <div className="glass-panel space-y-4 rounded-3xl p-6 lg:col-span-8">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-glass)] pb-4">
                  <div>
                    <div className="flex items-center gap-2 text-xs text-sky-700 dark:text-[#B8E8F2]">
                      <BookOpen className="h-4 w-4" />
                      {activeExp.subject} • {activeExp.difficulty}
                    </div>
                    <h3 className="mt-1 text-xl font-bold text-[var(--text-primary)]">
                      {activeExp.title}
                    </h3>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => void handleRunInline()}
                      disabled={runningInline}
                      className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-[#49A995] disabled:opacity-50"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {runningInline ? "Solving..." : "Run & Verify Here"}
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        navigate("/eee-lab", {
                          state: {
                            circuit: activeExp.circuit_json,
                            title: activeExp.title,
                          },
                        })
                      }
                      className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-bold"
                    >
                      <FlaskConical className="h-3.5 w-3.5" />
                      Open in Interactive Lab
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
                  <div className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-4 space-y-2">
                    <div className="font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                      Objective &amp; Theory
                    </div>
                    <p className="text-[var(--text-primary)]">{activeExp.objective}</p>
                    <p className="text-[var(--text-secondary)]">{activeExp.theory}</p>
                  </div>

                  <div className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-4 space-y-2">
                    <div className="font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                      Engineering Formulas
                    </div>
                    <div className="space-y-1 font-mono text-[11px] text-amber-700 dark:text-amber-200">
                      {activeExp.formulas.map((f, i) => (
                        <div key={i} className="rounded-lg bg-[var(--surface-glass-strong)] px-2.5 py-1">
                          {f}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
                  <div className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-4 space-y-2">
                    <div className="font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                      Required Components
                    </div>
                    <ul className="list-disc pl-4 text-[var(--text-primary)] space-y-1">
                      {activeExp.required_components.map((rc) => (
                        <li key={rc}>{rc}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-4 space-y-2">
                    <div className="font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                      Procedure &amp; Expected Conclusion
                    </div>
                    <ol className="list-decimal pl-4 text-[var(--text-primary)] space-y-1">
                      {activeExp.instructions.map((ins, i) => (
                        <li key={i}>{ins}</li>
                      ))}
                    </ol>
                    <div className="mt-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-2 font-mono text-[11px] text-emerald-700 dark:text-emerald-300">
                      Expected: {activeExp.expected_results}
                    </div>
                  </div>
                </div>

                {/* Live Calculated Solver Verification inside Learning Mode */}
                {inlineResult && (
                  <div className="rounded-2xl border border-[#83B8D1]/50 bg-[var(--surface-glass-strong)] p-4 text-xs space-y-2">
                    <div className="flex items-center gap-2 font-bold text-sky-700 dark:text-[#B8E8F2]">
                      <CheckCircle2 className="h-4 w-4 text-[#49A995]" />
                      Live Calculated Results ({inlineResult.execution_time_ms} ms)
                    </div>
                    {inlineResult.dc_op && (
                      <div className="font-mono text-[11px] text-[var(--text-primary)]">
                        Node Voltages: {JSON.stringify(inlineResult.dc_op.node_voltages)}
                      </div>
                    )}
                    {inlineResult.ac_sweep && (
                      <div className="font-mono text-[11px] text-amber-700 dark:text-amber-300">
                        AC Cutoff (-3dB): {inlineResult.ac_sweep.cutoff_3db_hz ?? "N/A"} Hz | Resonance:{" "}
                        {inlineResult.ac_sweep.resonance_hz ?? "N/A"} Hz
                      </div>
                    )}
                    {inlineResult.auto_topology.map((t, idx) => (
                      <div key={idx} className="font-mono text-[11px] text-emerald-700 dark:text-emerald-300">
                        Auto Analysis ({t.detected_type}): {t.summary}
                      </div>
                    ))}
                    {Boolean(inlineResult.power_electronics?.primary) && (
                      <div className="font-mono text-[11px] text-violet-700 dark:text-violet-300">
                        Power Electronics:{" "}
                        {JSON.stringify(
                          Object.fromEntries(
                            Object.entries(
                              inlineResult.power_electronics!.primary as Record<string, unknown>
                            ).filter(([k]) => k !== "traces" && k !== "time_s")
                          )
                        )}
                      </div>
                    )}
                    {Boolean(inlineResult.machine_analysis?.primary) && (
                      <div className="font-mono text-[11px] text-violet-700 dark:text-violet-300">
                        Machine Analysis:{" "}
                        {JSON.stringify(
                          Object.fromEntries(
                            Object.entries(
                              inlineResult.machine_analysis!.primary as Record<string, unknown>
                            ).filter(([k]) => !["traces", "time_s", "curve_rpm", "curve_torque_nm"].includes(k))
                          )
                        )}
                      </div>
                    )}
                    {inlineResult.digital_sequential && (
                      <div className="font-mono text-[11px] text-emerald-700 dark:text-emerald-300">
                        Sequential 7-Seg: {JSON.stringify(inlineResult.digital_sequential.seven_segment_history)}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
};
