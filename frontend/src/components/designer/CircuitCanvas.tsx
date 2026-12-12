import React, { useCallback, useMemo, useRef, useState } from "react";
import {
  addEdge,
  Background,
  BackgroundVariant,
  Connection,
  Controls,
  Edge,
  MarkerType,
  MiniMap,
  OnEdgesChange,
  OnNodesChange,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  CheckCircle2,
  LayoutTemplate,
  ShieldCheck,
  Trash2,
  XCircle,
} from "lucide-react";
import { circuitsApi } from "../../api/circuits";
import { extractApiErrorMessage } from "../../api/client";
import { useTheme } from "../../context/ThemeContext";
import {
  CircuitDefinition,
  CircuitValidationResult,
  GateType,
} from "../../types/api";
import {
  circuitDefinitionToFlow,
  DesignerNode,
  flowToCircuitDefinition,
} from "../../utils/circuitGraph";
import { InputPinNode, LogicGateNode, OutputPinNode } from "./GateNodes";
import { GatePalette } from "./GatePalette";

interface CircuitCanvasInnerProps {
  nodes: DesignerNode[];
  edges: Edge[];
  setNodes: React.Dispatch<React.SetStateAction<DesignerNode[]>>;
  setEdges: React.Dispatch<React.SetStateAction<Edge[]>>;
  onNodesChange: OnNodesChange<DesignerNode>;
  onEdgesChange: OnEdgesChange<Edge>;
  liveNodeSignals?: Record<string, number>;
}

const nodeTypes = {
  inputPin: InputPinNode,
  outputPin: OutputPinNode,
  logicGate: LogicGateNode,
};

const CircuitCanvasInner: React.FC<CircuitCanvasInnerProps> = ({
  nodes,
  edges,
  setNodes,
  setEdges,
  onNodesChange,
  onEdgesChange,
  liveNodeSignals,
}) => {
  const reactFlowWrapper = useRef<HTMLDivElement | null>(null);
  const { screenToFlowPosition, fitView } = useReactFlow();
  const { theme } = useTheme();
  const isDark = theme === "dark";

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [validation, setValidation] = useState<CircuitValidationResult | null>(
    null
  );
  const [validating, setValidating] = useState(false);
  const [valError, setValError] = useState<string | null>(null);

  const nextCounter = useMemo(() => {
    return nodes.length + 1;
  }, [nodes.length]);

  const createNodeAtPosition = useCallback(
    (
      kind: "INPUT" | "OUTPUT" | "GATE",
      position: { x: number; y: number },
      gateType?: GateType
    ) => {
      const uid = `${Date.now().toString(36).slice(-4)}${nextCounter}`;
      if (kind === "INPUT") {
        const existingInputs = nodes.filter((n) => n.data.kind === "INPUT");
        const label = `IN${existingInputs.length + 1}`;
        const newNode: DesignerNode = {
          id: `in_${uid}`,
          type: "inputPin",
          position,
          data: { kind: "INPUT", label },
        };
        setNodes((nds) => [...nds, newNode]);
        return;
      }

      if (kind === "OUTPUT") {
        const existingOutputs = nodes.filter((n) => n.data.kind === "OUTPUT");
        const label = `OUT${existingOutputs.length + 1}`;
        const newNode: DesignerNode = {
          id: `out_${uid}`,
          type: "outputPin",
          position,
          data: { kind: "OUTPUT", label },
        };
        setNodes((nds) => [...nds, newNode]);
        return;
      }

      const gType: GateType = gateType || "AND";
      const existingGates = nodes.filter((n) => n.data.kind === "GATE");
      const gateName = `G${existingGates.length + 1}`;
      const netName = `n${existingGates.length + 1}`;
      const newNode: DesignerNode = {
        id: `gate_${uid}`,
        type: "logicGate",
        position,
        data: {
          kind: "GATE",
          gateType: gType,
          label: gateName,
          outputNet: netName,
          inputCount: gType === "NOT" ? 1 : 2,
        },
      };
      setNodes((nds) => [...nds, newNode]);
    },
    [nextCounter, nodes, setNodes]
  );

  const handleQuickAdd = useCallback(
    (kind: "INPUT" | "OUTPUT" | "GATE", gateType?: GateType) => {
      const offset = (nodes.length % 6) * 28;
      const baseX = kind === "INPUT" ? 80 : kind === "OUTPUT" ? 640 : 320;
      createNodeAtPosition(
        kind,
        { x: baseX + offset, y: 100 + offset },
        gateType
      );
    },
    [createNodeAtPosition, nodes.length]
  );

  const onDragOver = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      const raw = event.dataTransfer.getData("application/logic-detective-node");
      if (!raw) return;

      const parsed = JSON.parse(raw) as {
        kind: "INPUT" | "OUTPUT" | "GATE";
        gateType?: GateType;
      };
      const position = screenToFlowPosition({
        x: event.clientX,
        y: event.clientY,
      });
      createNodeAtPosition(parsed.kind, position, parsed.gateType);
    },
    [createNodeAtPosition, screenToFlowPosition]
  );

  const onConnect = useCallback(
    (connection: Connection) => {
      if (connection.source === connection.target) return;
      setEdges((eds) => {
        // Replace existing wire on the same target pin so pins stay single-driver
        const filtered = eds.filter(
          (e) =>
            !(
              e.target === connection.target &&
              (e.targetHandle || "in0") === (connection.targetHandle || "in0")
            )
        );
        return addEdge(
          {
            ...connection,
            markerEnd: { type: MarkerType.ArrowClosed, color: "#22d3ee" },
            style: { stroke: "#22d3ee", strokeWidth: 2 },
          },
          filtered
        );
      });
    },
    [setEdges]
  );

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) || null,
    [nodes, selectedNodeId]
  );

  const updateSelectedLabel = (newLabel: string) => {
    if (!selectedNode) return;
    setNodes((nds) =>
      nds.map((n) =>
        n.id === selectedNode.id
          ? { ...n, data: { ...n.data, label: newLabel } }
          : n
      )
    );
  };

  const updateSelectedOutputNet = (newOut: string) => {
    if (!selectedNode || selectedNode.data.kind !== "GATE") return;
    setNodes((nds) =>
      nds.map((n) =>
        n.id === selectedNode.id && n.data.kind === "GATE"
          ? { ...n, data: { ...n.data, outputNet: newOut } }
          : n
      )
    );
  };

  const updateSelectedPinCount = (delta: number) => {
    if (!selectedNode || selectedNode.data.kind !== "GATE") return;
    if (selectedNode.data.gateType === "NOT") return;
    const nextCount = Math.max(
      2,
      Math.min(4, selectedNode.data.inputCount + delta)
    );
    setNodes((nds) =>
      nds.map((n) =>
        n.id === selectedNode.id && n.data.kind === "GATE"
          ? { ...n, data: { ...n.data, inputCount: nextCount } }
          : n
      )
    );
    if (nextCount < selectedNode.data.inputCount) {
      setEdges((eds) =>
        eds.filter((e) => {
          if (e.target !== selectedNode.id) return true;
          const idx = Number((e.targetHandle || "in0").replace("in", ""));
          return Number.isNaN(idx) || idx < nextCount;
        })
      );
    }
  };

  const deleteSelected = () => {
    if (selectedNodeId) {
      setNodes((nds) => nds.filter((n) => n.id !== selectedNodeId));
      setEdges((eds) =>
        eds.filter(
          (e) => e.source !== selectedNodeId && e.target !== selectedNodeId
        )
      );
      setSelectedNodeId(null);
    } else if (selectedEdgeId) {
      setEdges((eds) => eds.filter((e) => e.id !== selectedEdgeId));
      setSelectedEdgeId(null);
    }
  };

  const handleAutoLayout = () => {
    const def: CircuitDefinition = flowToCircuitDefinition(nodes, edges);
    const laidOut = circuitDefinitionToFlow(def);
    setNodes(laidOut.nodes);
    setEdges(
      laidOut.edges.map((e) => ({
        ...e,
        markerEnd: { type: MarkerType.ArrowClosed, color: "#22d3ee" },
        style: { stroke: "#22d3ee", strokeWidth: 2 },
      }))
    );
    setTimeout(() => void fitView({ padding: 0.2 }), 50);
  };

  const handleValidate = async () => {
    setValidating(true);
    setValError(null);
    try {
      const def = flowToCircuitDefinition(nodes, edges);
      const res = await circuitsApi.validate(def);
      setValidation(res);
    } catch (err) {
      setValError(extractApiErrorMessage(err));
    } finally {
      setValidating(false);
    }
  };

  // Overlay live simulation signals onto nodes & edges when available
  const displayNodes = useMemo(() => {
    if (!liveNodeSignals) return nodes;
    return nodes.map((n) => {
      const key =
        n.data.kind === "GATE"
          ? n.data.outputNet || n.data.label
          : n.data.label;
      const sig = liveNodeSignals[key];
      return {
        ...n,
        data: { ...n.data, signal: sig },
      };
    });
  }, [nodes, liveNodeSignals]);

  const displayEdges = useMemo(() => {
    return edges.map((e) => {
      const srcNode = nodes.find((n) => n.id === e.source);
      const key =
        srcNode?.data.kind === "GATE"
          ? srcNode.data.outputNet || srcNode.data.label
          : srcNode?.data.label;
      const sig = key && liveNodeSignals ? liveNodeSignals[key] : undefined;
      const isHigh = sig === 1;
      const isSelected = e.id === selectedEdgeId;
      return {
        ...e,
        animated: isHigh,
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: isSelected ? "#f43f5e" : isHigh ? "#10b981" : "#22d3ee",
        },
        style: {
          stroke: isSelected ? "#f43f5e" : isHigh ? "#10b981" : "#22d3ee",
          strokeWidth: isHigh || isSelected ? 2.8 : 2,
        },
      };
    });
  }, [edges, liveNodeSignals, nodes, selectedEdgeId]);

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Left Gate Palette */}
      <div className="lg:col-span-3 xl:col-span-2">
        <GatePalette onQuickAdd={handleQuickAdd} />
      </div>

      {/* Main React Flow Canvas */}
      <div className="flex flex-col gap-3 lg:col-span-9 xl:col-span-10">
        {/* Canvas Toolbar */}
        <div className="glass-panel flex flex-wrap items-center justify-between gap-2 rounded-2xl px-3.5 py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleAutoLayout}
              className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium"
            >
              <LayoutTemplate className="h-3.5 w-3.5" />
              Auto-Layout
            </button>
            <button
              type="button"
              onClick={() => void handleValidate()}
              disabled={validating}
              className="btn-pearl-primary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold disabled:opacity-50"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {validating ? "Validating..." : "Validate Netlist"}
            </button>
            {(selectedNodeId || selectedEdgeId) && (
              <button
                type="button"
                onClick={deleteSelected}
                className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/35 bg-rose-500/10 px-3 py-1.5 text-xs font-semibold text-rose-600 transition hover:bg-rose-500/20 dark:text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete Selected
              </button>
            )}
          </div>

          {/* Selected Node Quick Inspector */}
          {selectedNode && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-[var(--text-secondary)]">
                {selectedNode.data.kind === "GATE" ? "Gate ID:" : "Pin Name:"}
              </span>
              <input
                type="text"
                value={selectedNode.data.label}
                onChange={(e) => updateSelectedLabel(e.target.value)}
                className="pearl-input w-24 px-2 py-1 font-mono text-xs"
              />
              {selectedNode.data.kind === "GATE" && (
                <>
                  <span className="text-[var(--text-secondary)]">Out Net:</span>
                  <input
                    type="text"
                    value={selectedNode.data.outputNet}
                    onChange={(e) => updateSelectedOutputNet(e.target.value)}
                    className="pearl-input w-24 px-2 py-1 font-mono text-xs"
                  />
                  {selectedNode.data.gateType !== "NOT" && (
                    <div className="flex items-center gap-1 rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] px-2 py-0.5">
                      <span className="text-[var(--text-secondary)]">Pins:</span>
                      <button
                        type="button"
                        onClick={() => updateSelectedPinCount(-1)}
                        className="px-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        -
                      </button>
                      <span className="font-mono font-semibold text-[var(--text-primary)]">
                        {selectedNode.data.inputCount}
                      </span>
                      <button
                        type="button"
                        onClick={() => updateSelectedPinCount(1)}
                        className="px-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        +
                      </button>
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </div>

        {/* Validation Feedback */}
        {valError && (
          <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-xs text-rose-700 dark:text-rose-200">
            {valError}
          </div>
        )}
        {validation && (
          <div
            className={`rounded-xl border px-3 py-2 text-xs ${
              validation.is_valid
                ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-200"
                : "border-rose-500/35 bg-rose-500/10 text-rose-700 dark:text-rose-200"
            }`}
          >
            <div className="flex items-center gap-2 font-semibold">
              {validation.is_valid ? (
                <>
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                  Netlist is valid ({validation.gate_count} gates,{" "}
                  {validation.input_count} inputs, {validation.output_count}{" "}
                  outputs)
                </>
              ) : (
                <>
                  <XCircle className="h-4 w-4 text-rose-600 dark:text-rose-400" />
                  Validation failed: {validation.errors.join(" | ")}
                </>
              )}
            </div>
            {validation.warnings.length > 0 && (
              <div className="mt-1 text-amber-700 dark:text-amber-300">
                Warnings: {validation.warnings.join(" | ")}
              </div>
            )}
          </div>
        )}

        {/* Flow Canvas */}
        <div
          ref={reactFlowWrapper}
          className="h-[480px] w-full overflow-hidden rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)] shadow-inner"
        >
          <ReactFlow
            nodes={displayNodes}
            edges={displayEdges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onDrop={onDrop}
            onDragOver={onDragOver}
            onNodeClick={(_, node) => {
              setSelectedNodeId(node.id);
              setSelectedEdgeId(null);
            }}
            onEdgeClick={(_, edge) => {
              setSelectedEdgeId(edge.id);
              setSelectedNodeId(null);
            }}
            onPaneClick={() => {
              setSelectedNodeId(null);
              setSelectedEdgeId(null);
            }}
            nodeTypes={nodeTypes}
            fitView
            deleteKeyCode={["Backspace", "Delete"]}
          >
            <Background
              variant={BackgroundVariant.Dots}
              gap={18}
              size={1.2}
              color={isDark ? "#2d3446" : "#cfd7e0"}
            />
            <Controls />
            <MiniMap
              nodeColor={(n) => {
                if (n.type === "inputPin") return "#49A995";
                if (n.type === "outputPin") return "#D6A45C";
                return "#83B8D1";
              }}
              maskColor={isDark ? "rgba(17, 19, 24, 0.72)" : "rgba(241, 243, 246, 0.72)"}
            />
          </ReactFlow>
        </div>
      </div>
    </div>
  );
};

export const CircuitCanvas: React.FC<CircuitCanvasInnerProps> = (props) => {
  return (
    <ReactFlowProvider>
      <CircuitCanvasInner {...props} />
    </ReactFlowProvider>
  );
};
