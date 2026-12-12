import React, { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Edge, useEdgesState, useNodesState } from "@xyflow/react";
import {
  Bug,
  Clock,
  Code2,
  FileDown,
  Play,
  Save,
  ShieldCheck,
  Sparkles,
  Table as TableIcon,
} from "lucide-react";
import { circuitsApi } from "../api/circuits";
import { extractApiErrorMessage } from "../api/client";
import { reportsApi } from "../api/reports";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { CircuitCanvas } from "../components/designer/CircuitCanvas";
import { useAgent } from "../context/AgentContext";
import { FaultPanel } from "../components/workbench/FaultPanel";
import { OptimizationPanel } from "../components/workbench/OptimizationPanel";
import { SimulationPanel } from "../components/workbench/SimulationPanel";
import { TimingPanel } from "../components/workbench/TimingPanel";
import { TruthTablePanel } from "../components/workbench/TruthTablePanel";
import { VerificationPanel } from "../components/workbench/VerificationPanel";
import { CircuitDefinition, CircuitResponse } from "../types/api";
import {
  circuitDefinitionToFlow,
  DesignerNode,
  flowToCircuitDefinition,
} from "../utils/circuitGraph";

type WorkbenchTab =
  | "simulate"
  | "truth_table"
  | "verify"
  | "faults"
  | "optimize"
  | "timing";

const WORKBENCH_TABS: Array<{
  id: WorkbenchTab;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: "simulate", label: "Live Simulation", icon: Play },
  { id: "truth_table", label: "Truth Table", icon: TableIcon },
  { id: "verify", label: "Verify Spec", icon: ShieldCheck },
  { id: "faults", label: "Faults & ATPG", icon: Bug },
  { id: "optimize", label: "Optimize & Equivalence", icon: Sparkles },
  { id: "timing", label: "Timing & Depth", icon: Clock },
];

export const DesignerWorkspacePage: React.FC = () => {
  const { circuitId } = useParams<{ circuitId?: string }>();
  const navigate = useNavigate();
  const { registerUIHandlers } = useAgent();

  const [nodes, setNodes, onNodesChange] = useNodesState<DesignerNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);

  const [circuit, setCircuit] = useState<CircuitResponse | null>(null);
  const [name, setName] = useState("Untitled Combinational Circuit");
  const [description, setDescription] = useState("");
  const [activeTab, setActiveTab] = useState<WorkbenchTab>("simulate");
  const [truthTableRefreshCount, setTruthTableRefreshCount] = useState(0);
  const [liveSignals, setLiveSignals] = useState<
    Record<string, number> | undefined
  >(undefined);

  const [loading, setLoading] = useState(Boolean(circuitId));
  const [saving, setSaving] = useState(false);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [savedSnapshot, setSavedSnapshot] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [jsonModalOpen, setJsonModalOpen] = useState(false);
  const [rawJsonDraft, setRawJsonDraft] = useState("");

  const applyNetlistToCanvas = useCallback(
    (def: CircuitDefinition) => {
      const flow = circuitDefinitionToFlow(def);
      setNodes(flow.nodes);
      setEdges(flow.edges);
      setLiveSignals(undefined);
    },
    [setEdges, setNodes]
  );

  const openJsonModal = useCallback(() => {
    const def = flowToCircuitDefinition(nodes, edges);
    setRawJsonDraft(JSON.stringify(def, null, 2));
    setJsonModalOpen(true);
  }, [edges, nodes]);

  useEffect(() => {
    return registerUIHandlers("designer", {
      activeCircuitId: circuit?.id || circuitId || null,
      activeCircuitName: circuit?.name || name,
      activeWorkbenchTab: activeTab,
      getDigitalCircuitJson: () => flowToCircuitDefinition(nodes, edges),
      setActiveWorkbenchTab: (tab: string) => {
        if (WORKBENCH_TABS.some((t) => t.id === tab)) {
          setActiveTab(tab as WorkbenchTab);
          if (tab === "truth_table") {
            setTruthTableRefreshCount((prev) => prev + 1);
          }
        }
      },
      applyNetlistToCanvas,
      setLiveSignals,
      setJsonModalOpen: (open: boolean) => {
        if (open) {
          openJsonModal();
        } else {
          setJsonModalOpen(false);
        }
      },
      autoLayoutCanvas: () => {
        const def = flowToCircuitDefinition(nodes, edges);
        applyNetlistToCanvas(def);
      },
      validateCanvas: async () => {
        try {
          const def = flowToCircuitDefinition(nodes, edges);
          const res = await circuitsApi.validate(def);
          if (res.is_valid) {
            setNotice(
              `Netlist is valid (${res.gate_count} gates, ${res.input_count} inputs, ${res.output_count} outputs).`
            );
          } else {
            setError(res.errors.join("; ") || "Circuit validation failed.");
          }
        } catch (err) {
          setError(extractApiErrorMessage(err));
        }
      },
    });
  }, [
    activeTab,
    applyNetlistToCanvas,
    circuit?.id,
    circuit?.name,
    circuitId,
    edges,
    name,
    nodes,
    openJsonModal,
    registerUIHandlers,
  ]);

  useEffect(() => {
    if (!circuitId) {
      setCircuit(null);
      setName("Untitled Combinational Circuit");
      setDescription("");
      setNodes([
        {
          id: "in_A",
          type: "inputPin",
          position: { x: 80, y: 100 },
          data: { kind: "INPUT", label: "A" },
        },
        {
          id: "in_B",
          type: "inputPin",
          position: { x: 80, y: 220 },
          data: { kind: "INPUT", label: "B" },
        },
        {
          id: "gate_G1",
          type: "logicGate",
          position: { x: 340, y: 155 },
          data: {
            kind: "GATE",
            gateType: "AND",
            label: "G1",
            outputNet: "Y",
            inputCount: 2,
          },
        },
        {
          id: "out_Y",
          type: "outputPin",
          position: { x: 610, y: 160 },
          data: { kind: "OUTPUT", label: "Y" },
        },
      ]);
      setEdges([
        { id: "e_A_G1", source: "in_A", target: "gate_G1", targetHandle: "in0" },
        { id: "e_B_G1", source: "in_B", target: "gate_G1", targetHandle: "in1" },
        { id: "e_G1_Y", source: "gate_G1", target: "out_Y", targetHandle: "in0" },
      ]);
      setLoading(false);
      return;
    }

    const loadCircuit = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await circuitsApi.getById(circuitId);
        setCircuit(res);
        setName(res.name);
        setDescription(res.description);
        applyNetlistToCanvas(res.circuit_json);
        setSavedSnapshot(
          JSON.stringify({
            name: res.name,
            description: res.description,
            def: res.circuit_json,
          })
        );
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    };
    void loadCircuit();
  }, [circuitId, applyNetlistToCanvas, setEdges, setNodes]);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const def = flowToCircuitDefinition(nodes, edges);
      if (circuit) {
        const updated = await circuitsApi.update(circuit.id, {
          name,
          description,
          circuit_json: def,
        });
        setCircuit(updated);
        setSavedSnapshot(
          JSON.stringify({
            name: updated.name,
            description: updated.description,
            def: updated.circuit_json,
          })
        );
        setNotice("Circuit saved and validated in PostgreSQL.");
      } else {
        const created = await circuitsApi.create({
          name,
          description,
          circuit_json: def,
        });
        setCircuit(created);
        setSavedSnapshot(
          JSON.stringify({
            name: created.name,
            description: created.description,
            def: created.circuit_json,
          })
        );
        setNotice("Circuit created and validated.");
        navigate(`/designer/${created.id}`, { replace: true });
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!circuit) return;
    setDownloadingPdf(true);
    setError(null);
    try {
      const { blob, fileName } = await reportsApi.downloadPdfReport(
        circuit.id,
        {
          title: `${circuit.name} — Verification Audit Report`,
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
      setNotice(`Generated and downloaded PDF report (${fileName}).`);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setDownloadingPdf(false);
    }
  };

  const applyJsonDraft = () => {
    try {
      const parsed = JSON.parse(rawJsonDraft) as CircuitDefinition;
      applyNetlistToCanvas(parsed);
      setJsonModalOpen(false);
      setNotice("Applied JSON netlist to designer canvas. Click Save to persist.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const currentSnapshot = JSON.stringify({
    name,
    description,
    def: flowToCircuitDefinition(nodes, edges),
  });
  const hasUnsavedChanges = Boolean(circuit && savedSnapshot && currentSnapshot !== savedSnapshot);

  return (
    <AppShell
      title={circuit ? `Workbench: ${circuit.name}` : "New Circuit Designer"}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {hasUnsavedChanges && (
            <span className="rounded-full border border-amber-500/35 bg-amber-500/10 px-2.5 py-1 text-[11px] font-semibold text-amber-700 dark:text-amber-300">
              Unsaved changes
            </span>
          )}
          <button
            type="button"
            onClick={openJsonModal}
            className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium"
          >
            <Code2 className="h-3.5 w-3.5" />
            JSON Netlist
          </button>
          {circuit && (
            <button
              type="button"
              onClick={() => void handleDownloadPdf()}
              disabled={downloadingPdf}
              className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-amber-700 disabled:opacity-50 dark:text-amber-300"
            >
              <FileDown className="h-3.5 w-3.5" />
              {downloadingPdf ? "Generating PDF..." : "Export PDF"}
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={saving}
            className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Saving..." : circuit ? "Save Changes" : "Save Circuit"}
          </button>
        </div>
      }
    >
      {loading ? (
        <LoadingSpinner label="Loading circuit netlist..." />
      ) : (
        <div className="space-y-5">
          {error && (
            <AlertBanner
              variant="error"
              message={error}
              onDismiss={() => setError(null)}
            />
          )}
          {notice && (
            <AlertBanner
              variant="success"
              message={notice}
              onDismiss={() => setNotice(null)}
            />
          )}

          {/* Metadata Header */}
          <div className="glass-panel grid grid-cols-1 gap-3 rounded-2xl p-4 md:grid-cols-12">
            <div className="md:col-span-5">
              <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Circuit Name
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="pearl-input w-full px-3 py-2 text-sm font-medium"
              />
            </div>
            <div className="md:col-span-7">
              <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Description
              </label>
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe circuit functionality..."
                className="pearl-input w-full px-3 py-2 text-sm"
              />
            </div>
          </div>

          {/* React Flow Drag-and-Drop Designer */}
          <CircuitCanvas
            nodes={nodes}
            edges={edges}
            setNodes={setNodes}
            setEdges={setEdges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            liveNodeSignals={liveSignals}
          />

          {/* Tabbed Verification Workbench */}
          <div className="glass-panel rounded-3xl p-4 sm:p-5">
            {!circuit ? (
              <div className="space-y-3 py-6 text-center text-sm text-[var(--text-secondary)]">
                <p>
                  Save your circuit to unlock live simulation, truth tables, automated verification, fault injection, optimization, timing analysis, and PDF reports.
                </p>
                <button
                  type="button"
                  onClick={() => void handleSave()}
                  disabled={saving}
                  className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  {saving ? "Saving..." : "Save Circuit & Open Workbench"}
                </button>
              </div>
            ) : (
              <>
                <div className="mb-5 flex flex-wrap gap-1.5 border-b border-[var(--border-glass)] pb-3">
                  {WORKBENCH_TABS.map((tab) => {
                    const Icon = tab.icon;
                    const active = activeTab === tab.id;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => setActiveTab(tab.id)}
                        className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                          active
                            ? "iridescent-sheen text-[var(--text-primary)] ring-1 ring-[var(--border-strong)] shadow-sm"
                            : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        {tab.label}
                      </button>
                    );
                  })}
                </div>

                {activeTab === "simulate" && (
                  <SimulationPanel
                    circuitId={circuit.id}
                    inputNames={circuit.input_names}
                    outputNames={circuit.output_names}
                    onLiveSignals={setLiveSignals}
                  />
                )}
                {activeTab === "truth_table" && (
                  <TruthTablePanel
                    circuitId={circuit.id}
                    circuitUpdatedAt={circuit.updated_at}
                    refreshSignal={truthTableRefreshCount}
                    hasUnsavedChanges={hasUnsavedChanges}
                  />
                )}
                {activeTab === "verify" && (
                  <VerificationPanel
                    circuitId={circuit.id}
                    inputNames={circuit.input_names}
                    outputNames={circuit.output_names}
                  />
                )}
                {activeTab === "faults" && (
                  <FaultPanel circuitId={circuit.id} />
                )}
                {activeTab === "optimize" && (
                  <OptimizationPanel
                    circuitId={circuit.id}
                    inputNames={circuit.input_names}
                    outputNames={circuit.output_names}
                    onLoadSimplifiedNetlist={(netlist) => {
                      applyNetlistToCanvas(netlist);
                      setNotice(
                        "Loaded simplified netlist onto canvas. Click Save Changes to update."
                      );
                    }}
                  />
                )}
                {activeTab === "timing" && (
                  <TimingPanel circuitId={circuit.id} />
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* JSON Netlist Editor Modal */}
      {jsonModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
          <div className="glass-panel-strong w-full max-w-2xl rounded-3xl p-6">
            <h3 className="text-base font-bold text-[var(--text-primary)]">
              Circuit Netlist JSON
            </h3>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Inspect or directly edit the JSON representation synchronized with the React Flow canvas.
            </p>
            <textarea
              rows={14}
              value={rawJsonDraft}
              onChange={(e) => setRawJsonDraft(e.target.value)}
              className="pearl-input mt-3 w-full p-3 font-mono text-xs"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setJsonModalOpen(false)}
                className="btn-pearl-secondary px-4 py-2 text-xs font-medium"
              >
                Close
              </button>
              <button
                type="button"
                onClick={applyJsonDraft}
                className="btn-pearl-primary px-4 py-2 text-xs font-semibold"
              >
                Apply to Canvas
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
};
