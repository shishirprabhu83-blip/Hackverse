import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import {
  addEdge,
  Connection,
  Edge,
  Node,
  useEdgesState,
  useNodesState,
} from "@xyflow/react";
import {
  ClipboardCopy,
  ClipboardPaste,
  Copy,
  FileDown,
  FolderOpen,
  Pause,
  Play,
  Redo2,
  RotateCw,
  Save,
  Share2,
  ShieldCheck,
  Square,
  Trash2,
  Undo2,
  Upload,
  Zap,
} from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { eeeApi } from "../api/eee";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { EEENodeData } from "../components/eee/EEECanvasNodes";
import { EEEComponentPalette } from "../components/eee/EEEComponentPalette";
import { EEEOscilloscopeAndAnalysis } from "../components/eee/EEEOscilloscopeAndAnalysis";
import { EEEPropertiesAndMeters } from "../components/eee/EEEPropertiesAndMeters";
import { EEEWorkspaceCanvas } from "../components/eee/EEEWorkspaceCanvas";
import { useAgent } from "../context/AgentContext";
import {
  EEECatalogItem,
  EEECircuitDefinition,
  EEECircuitResponse,
  EEESimMode,
  EEESimulationResponse,
  EEESimulationSettings,
} from "../types/api";

const DEFAULT_SIM_SETTINGS: EEESimulationSettings = {
  mode: "all",
  t_stop_s: 0.02,
  t_step_s: 0.0001,
  f_start_hz: 10.0,
  f_stop_hz: 100000.0,
  points_per_decade: 12,
  sweep_param: "voltage_v",
  sweep_start: 0.0,
  sweep_stop: 12.0,
  sweep_steps: 25,
  ambient_temp_c: 25.0,
  load_torque_nm: 10.0,
  clock_cycles: 16,
  include_advanced_analysis: true,
};

function defaultStarterCircuit(): EEECircuitDefinition {
  return {
    domain_mode: "analog",
    components: [
      {
        id: "v1",
        type: "dc_voltage",
        label: "Vin (12V)",
        position: { x: 90, y: 150 },
        rotation: 0,
        params: { voltage_v: 12.0, internal_resistance_ohm: 0.0 },
      },
      {
        id: "r1",
        type: "resistor",
        label: "R1 (1kΩ)",
        position: { x: 290, y: 90 },
        rotation: 0,
        params: { resistance_ohm: 1000.0 },
      },
      {
        id: "r2",
        type: "resistor",
        label: "R2 (2kΩ)",
        position: { x: 480, y: 180 },
        rotation: 90,
        params: { resistance_ohm: 2000.0 },
      },
      {
        id: "dmm1",
        type: "digital_multimeter",
        label: "DMM Vout",
        position: { x: 670, y: 150 },
        rotation: 0,
        params: { mode: "dc_v" },
      },
      {
        id: "gnd",
        type: "ground",
        label: "GND",
        position: { x: 290, y: 310 },
        rotation: 0,
        params: {},
      },
    ],
    wires: [
      { id: "w1", source_component: "v1", source_pin: "p", target_component: "r1", target_pin: "p", net_name: "Vin" },
      { id: "w2", source_component: "r1", source_pin: "n", target_component: "r2", target_pin: "p", net_name: "Vout" },
      { id: "w3", source_component: "r2", source_pin: "p", target_component: "dmm1", target_pin: "p" },
      { id: "w4", source_component: "dmm1", source_pin: "n", target_component: "gnd", target_pin: "gnd" },
      { id: "w5", source_component: "r2", source_pin: "n", target_component: "gnd", target_pin: "gnd" },
      { id: "w6", source_component: "v1", source_pin: "n", target_component: "gnd", target_pin: "gnd" },
    ],
    sim_settings: DEFAULT_SIM_SETTINGS,
  };
}

export const EEELabPage: React.FC = () => {
  const { circuitId, shareToken } = useParams<{
    circuitId?: string;
    shareToken?: string;
  }>();
  const location = useLocation();
  const navigate = useNavigate();
  const { registerUIHandlers } = useAgent();

  const [catalogCats, setCatalogCats] = useState<Array<{ id: string; name: string }>>([]);
  const [catalogItems, setCatalogItems] = useState<EEECatalogItem[]>([]);
  const catalogMap = useMemo(
    () => Object.fromEntries(catalogItems.map((i) => [i.type, i])),
    [catalogItems]
  );

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<EEENodeData>>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [simSettings, setSimSettings] = useState<EEESimulationSettings>(DEFAULT_SIM_SETTINGS);

  const [savedRecord, setSavedRecord] = useState<EEECircuitResponse | null>(null);
  const [savedList, setSavedList] = useState<EEECircuitResponse[]>([]);
  const [circuitName, setCircuitName] = useState("12V Voltage Divider Bench");
  const [folderName, setFolderName] = useState("General Lab");

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);

  const [simResult, setSimResult] = useState<EEESimulationResponse | null>(null);
  const [analysisTab, setAnalysisTab] = useState<
    "oscilloscope" | "dc" | "ac" | "power_machine" | "topology" | "diagnostics"
  >("oscilloscope");
  const [flowMode, setFlowMode] = useState<"conventional" | "electron">("conventional");
  const [running, setRunning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [speedMult, setSpeedMult] = useState(1);
  const [playIndex, setPlayIndex] = useState<number | undefined>(undefined);

  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [savedDrawerOpen, setSavedDrawerOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [importText, setImportText] = useState("");
  const [clipboardNodes, setClipboardNodes] = useState<Node<EEENodeData>[]>([]);

  // Undo / Redo snapshots
  const undoStackRef = useRef<Array<{ nodes: Node<EEENodeData>[]; edges: Edge[] }>>([]);
  const redoStackRef = useRef<Array<{ nodes: Node<EEENodeData>[]; edges: Edge[] }>>([]);

  const pushHistory = useCallback(() => {
    undoStackRef.current.push({
      nodes: JSON.parse(JSON.stringify(nodes)),
      edges: JSON.parse(JSON.stringify(edges)),
    });
    if (undoStackRef.current.length > 30) undoStackRef.current.shift();
    redoStackRef.current = [];
  }, [edges, nodes]);

  const applyDefinitionToCanvas = useCallback(
    (def: EEECircuitDefinition, cmap: Record<string, EEECatalogItem>) => {
      const flowNodes: Node<EEENodeData>[] = def.components.map((c) => {
        const cat = cmap[c.type];
        return {
          id: c.id,
          type: "eeeComponent",
          position: c.position || { x: 120, y: 120 },
          data: {
            componentType: c.type,
            label: c.label || cat?.name || c.type,
            category: cat?.category || "A",
            pins: cat?.pins || [
              { id: "p", label: "+", role: "terminal" },
              { id: "n", label: "-", role: "terminal" },
            ],
            rotation: c.rotation || 0,
            params: { ...(cat?.default_params || {}), ...(c.params || {}) },
            supportLevel: cat?.support_level || "full_spice_mna",
          },
        };
      });
      const flowEdges: Edge[] = def.wires.map((w) => ({
        id: w.id,
        source: w.source_component,
        sourceHandle: w.source_pin,
        target: w.target_component,
        targetHandle: w.target_pin,
        label: w.net_name || undefined,
      }));
      setNodes(flowNodes);
      setEdges(flowEdges);
      setSimSettings({ ...DEFAULT_SIM_SETTINGS, ...(def.sim_settings || {}) });
    },
    [setEdges, setNodes]
  );

  const exportDefinition = useCallback((): EEECircuitDefinition => {
    const components = nodes.map((n) => ({
      id: n.id,
      type: n.data.componentType,
      label: n.data.label,
      position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
      rotation: n.data.rotation || 0,
      params: n.data.params || {},
      state: {},
    }));
    const wires = edges.map((e) => ({
      id: e.id,
      source_component: e.source,
      source_pin: e.sourceHandle || "p",
      target_component: e.target,
      target_pin: e.targetHandle || "p",
      net_name: typeof e.label === "string" ? e.label : undefined,
    }));
    return {
      domain_mode: "mixed",
      components,
      wires,
      sim_settings: simSettings,
    };
  }, [edges, nodes, simSettings]);

  // Initial load: catalog + circuit (route ID, shared token, curriculum state, or starter bench)
  useEffect(() => {
    const init = async () => {
      setLoading(true);
      setError(null);
      try {
        const [catRes, listRes] = await Promise.all([
          eeeApi.getCatalog(),
          eeeApi.listCircuits().catch(() => ({ total: 0, items: [] })),
        ]);
        setCatalogCats(catRes.categories);
        setCatalogItems(catRes.items);
        setSavedList(listRes.items);
        const cmap = Object.fromEntries(catRes.items.map((i) => [i.type, i]));

        const routeState = location.state as {
          circuit?: EEECircuitDefinition;
          title?: string;
          simResult?: EEESimulationResponse;
        } | null;
        const stateCdef = routeState?.circuit;
        const stateTitle = routeState?.title;
        const stateSim = routeState?.simResult;

        if (shareToken) {
          const shared = await eeeApi.getSharedCircuit(shareToken);
          setCircuitName(`${shared.name} (Shared)`);
          applyDefinitionToCanvas(shared.circuit_json, cmap);
        } else if (circuitId) {
          const rec = await eeeApi.getCircuit(circuitId);
          setSavedRecord(rec);
          setCircuitName(rec.name);
          setFolderName(rec.folder_name);
          applyDefinitionToCanvas(rec.circuit_json, cmap);
          if (stateSim) {
            setSimResult(stateSim);
            setRunning(true);
            setPaused(false);
          } else {
            const autoSim = await eeeApi.simulate(rec.circuit_json).catch(() => null);
            if (autoSim) {
              setSimResult(autoSim);
              setRunning(true);
              setPaused(false);
            }
          }
        } else if (stateCdef) {
          setCircuitName(stateTitle || "Loaded Experiment");
          applyDefinitionToCanvas(stateCdef, cmap);
          if (stateSim) {
            setSimResult(stateSim);
            setRunning(true);
            setPaused(false);
          }
        } else {
          applyDefinitionToCanvas(defaultStarterCircuit(), cmap);
        }
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    };
    void init();
  }, [applyDefinitionToCanvas, circuitId, location.state, shareToken]);

  useEffect(() => {
    return registerUIHandlers("eee_lab", {
      activeCircuitId: savedRecord?.id || circuitId || null,
      activeCircuitName: circuitName,
      activeEEEAnalysisTab: analysisTab,
      getEEECircuitJson: exportDefinition,
      applyEEECircuitToCanvas: (def, title, _eeeId, nextSim) => {
        applyDefinitionToCanvas(def, catalogMap);
        if (title) setCircuitName(title);
        if (nextSim) {
          setSimResult(nextSim);
          setRunning(true);
          setPaused(false);
        }
      },
      setEEESimResult: (nextSim) => {
        setSimResult(nextSim);
        if (nextSim) {
          setRunning(true);
          setPaused(false);
          setPlayIndex(undefined);
        }
      },
      setEEEAnalysisTab: (tab) => {
        if (
          tab === "oscilloscope" ||
          tab === "dc" ||
          tab === "ac" ||
          tab === "power_machine" ||
          tab === "topology" ||
          tab === "diagnostics"
        ) {
          setAnalysisTab(tab);
        }
      },
      setEEEFlowMode: (mode) => {
        if (mode === "toggle") {
          setFlowMode((f) => (f === "conventional" ? "electron" : "conventional"));
        } else {
          setFlowMode(mode);
        }
      },
      setSavedDrawerOpen,
      setImportModalOpen: setImportOpen,
    });
  }, [
    analysisTab,
    applyDefinitionToCanvas,
    catalogMap,
    circuitId,
    circuitName,
    exportDefinition,
    registerUIHandlers,
    savedRecord?.id,
  ]);

  // Animated transient waveform playback cursor when Running & Unpaused
  useEffect(() => {
    if (!running || paused || !simResult?.transient?.time_s.length) return;
    const total = simResult.transient.time_s.length;
    const intervalMs = Math.max(25, Math.round(90 / speedMult));
    const timer = setInterval(() => {
      setPlayIndex((prev) => {
        const cur = prev ?? 5;
        return cur >= total ? 5 : cur + Math.max(1, Math.round(total / 35));
      });
    }, intervalMs);
    return () => clearInterval(timer);
  }, [paused, running, simResult, speedMult]);

  // Overlay calculated DC telemetry & pin voltages back onto canvas nodes
  const displayNodes = useMemo(() => {
    if (!simResult?.dc_op) return nodes;
    const pinMap = simResult.validation.pin_node_map || {};
    const nodeVoltages = simResult.dc_op.node_voltages || {};
    const teleMap = new Map(simResult.dc_op.components.map((t) => [t.component_id, t]));

    return nodes.map((n) => {
      const pvs: Record<string, number> = {};
      n.data.pins.forEach((p) => {
        const net = pinMap[`${n.id}:${p.id}`];
        if (net !== undefined && nodeVoltages[net] !== undefined) {
          pvs[p.id] = nodeVoltages[net];
        }
      });
      return {
        ...n,
        data: {
          ...n.data,
          telemetry: teleMap.get(n.id),
          pinVoltages: pvs,
        },
      };
    });
  }, [nodes, simResult]);

  const handleRunSimulation = async () => {
    setSimulating(true);
    setError(null);
    setNotice(null);
    try {
      const def = exportDefinition();
      const res = await eeeApi.simulate(def);
      setSimResult(res);
      setRunning(true);
      setPaused(false);
      setPlayIndex(undefined);
      if (!res.validation.is_valid) {
        setNotice("Validation issues detected — inspect Diagnostics tab for suggested fixes.");
      } else {
        setNotice(`Simulation completed (${res.execution_time_ms} ms).`);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSimulating(false);
    }
  };

  const handleValidateOnly = async () => {
    setError(null);
    setNotice(null);
    try {
      const res = await eeeApi.validate(exportDefinition());
      setSimResult((prev) =>
        prev
          ? { ...prev, validation: res }
          : {
              validation: res,
              spice_netlist: res.spice_netlist,
              instruments: [],
              auto_topology: [],
              safety_disclaimer: "Educational simulation only.",
              execution_time_ms: 0,
            }
      );
      setNotice(
        res.is_valid
          ? `Circuit valid (${res.node_count} electrical nodes).`
          : `${res.issues.length} validation issue(s) found.`
      );
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const addCatalogItem = (
    item: EEECatalogItem,
    pos?: { x: number; y: number }
  ) => {
    pushHistory();
    const uid = `${item.type.slice(0, 6)}_${Date.now().toString(36).slice(-4)}${nodes.length}`;
    const count = nodes.filter((n) => n.data.componentType === item.type).length + 1;
    const nodePos = pos || {
      x: 160 + (nodes.length % 5) * 65,
      y: 120 + (nodes.length % 4) * 55,
    };
    const newNode: Node<EEENodeData> = {
      id: uid,
      type: "eeeComponent",
      position: nodePos,
      data: {
        componentType: item.type,
        label: `${item.spice_prefix}${count} ${item.name.split(" ")[0]}`,
        category: item.category,
        pins: item.pins,
        rotation: 0,
        params: { ...item.default_params },
        supportLevel: item.support_level,
      },
    };
    setNodes((prev) => [...prev, newNode]);
    setSelectedNodeId(uid);
  };

  const onConnectPins = useCallback(
    (conn: Connection) => {
      if (!conn.source || !conn.target || conn.source === conn.target) return;
      pushHistory();
      setEdges((eds) =>
        addEdge(
          {
            ...conn,
            id: `w_${Date.now().toString(36)}_${eds.length}`,
          },
          eds
        )
      );
    },
    [pushHistory, setEdges]
  );

  const handleSaveCircuit = async () => {
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const def = exportDefinition();
      if (savedRecord) {
        const upd = await eeeApi.updateCircuit(savedRecord.id, {
          name: circuitName,
          folder_name: folderName,
          circuit_json: def,
        });
        setSavedRecord(upd);
        setNotice(`Saved '${upd.name}' in folder '${upd.folder_name}'.`);
      } else {
        const created = await eeeApi.createCircuit({
          name: circuitName,
          folder_name: folderName,
          circuit_json: def,
        });
        setSavedRecord(created);
        setNotice(`Created '${created.name}'.`);
        navigate(`/eee-lab/${created.id}`, { replace: true });
      }
      const l = await eeeApi.listCircuits();
      setSavedList(l.items);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handleShareToggle = async () => {
    if (!savedRecord) {
      setError("Save your circuit first before creating a share link.");
      return;
    }
    try {
      const upd = await eeeApi.updateCircuit(savedRecord.id, {
        is_shared: !savedRecord.is_shared,
      });
      setSavedRecord(upd);
      if (upd.is_shared) {
        const url = `${window.location.origin}/eee-lab/shared/${upd.share_token}`;
        await navigator.clipboard?.writeText(url).catch(() => {});
        setNotice(`Sharing enabled! Link copied: ${url}`);
      } else {
        setNotice("Circuit sharing disabled.");
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleDownloadPdf = async () => {
    try {
      const { blob, fileName } = await eeeApi.downloadPdfReport({
        title: `${circuitName} — EEE Engineering Report`,
        circuit_name: circuitName,
        circuit_json: exportDefinition(),
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fileName;
      a.click();
      URL.revokeObjectURL(url);
      setNotice(`Downloaded PDF report (${fileName}).`);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(exportDefinition(), null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${circuitName.replace(/\s+/g, "_").toLowerCase()}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportSubmit = async () => {
    const trimmed = importText.trim();
    if (!trimmed) return;
    setError(null);
    try {
      pushHistory();
      if (trimmed.startsWith("{")) {
        const parsed = JSON.parse(trimmed) as EEECircuitDefinition;
        applyDefinitionToCanvas(parsed, catalogMap);
      } else {
        const parsed = await eeeApi.importSpice(trimmed);
        applyDefinitionToCanvas(parsed, catalogMap);
      }
      setImportOpen(false);
      setNotice("Imported schematic onto EEE canvas.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleUndo = () => {
    const prev = undoStackRef.current.pop();
    if (!prev) return;
    redoStackRef.current.push({ nodes, edges });
    setNodes(prev.nodes);
    setEdges(prev.edges);
  };

  const handleRedo = () => {
    const nxt = redoStackRef.current.pop();
    if (!nxt) return;
    undoStackRef.current.push({ nodes, edges });
    setNodes(nxt.nodes);
    setEdges(nxt.edges);
  };

  const handleCopy = () => {
    const sel = nodes.filter((n) => n.selected || n.id === selectedNodeId);
    if (sel.length > 0) {
      setClipboardNodes(JSON.parse(JSON.stringify(sel)));
      setNotice(`Copied ${sel.length} component(s).`);
    }
  };

  const handlePaste = () => {
    if (clipboardNodes.length === 0) return;
    pushHistory();
    const cloned = clipboardNodes.map((n, idx) => ({
      ...n,
      id: `${n.id}_cp_${Date.now().toString(36).slice(-3)}${idx}`,
      position: { x: n.position.x + 50, y: n.position.y + 50 },
      selected: false,
    }));
    setNodes((prev) => [...prev, ...cloned]);
  };

  const handleDeleteSelected = () => {
    pushHistory();
    const selIds = new Set(
      nodes.filter((n) => n.selected || n.id === selectedNodeId).map((n) => n.id)
    );
    if (selIds.size > 0) {
      setNodes((prev) => prev.filter((n) => !selIds.has(n.id)));
      setEdges((prev) =>
        prev.filter((e) => !selIds.has(e.source) && !selIds.has(e.target))
      );
      setSelectedNodeId(null);
    } else if (selectedEdgeId) {
      setEdges((prev) => prev.filter((e) => e.id !== selectedEdgeId));
      setSelectedEdgeId(null);
    }
  };

  const selectedSpec = useMemo(() => {
    const found = nodes.find((n) => n.id === selectedNodeId);
    if (!found) return null;
    return {
      id: found.id,
      type: found.data.componentType,
      label: found.data.label,
      position: found.position,
      rotation: found.data.rotation || 0,
      params: found.data.params || {},
      state: {},
    };
  }, [nodes, selectedNodeId]);

  const selectedTelemetry = useMemo(
    () =>
      simResult?.dc_op?.components.find((c) => c.component_id === selectedNodeId),
    [selectedNodeId, simResult]
  );

  return (
    <AppShell
      title="EEE Virtual Engineering Laboratory"
      actions={
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => void handleRunSimulation()}
            disabled={simulating}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#49A995] px-3.5 py-2 text-xs font-bold text-white shadow-sm transition hover:brightness-105 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            {simulating ? "Solving..." : "RUN"}
          </button>
          {running && (
            <>
              <button
                type="button"
                onClick={() => setPaused((p) => !p)}
                className="btn-pearl-secondary inline-flex items-center gap-1 px-2.5 py-2 text-xs font-semibold text-amber-700 dark:text-amber-300"
              >
                {paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
                {paused ? "Resume" : "Pause"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setRunning(false);
                  setPaused(false);
                  setPlayIndex(undefined);
                }}
                className="inline-flex items-center gap-1 rounded-xl border border-rose-500/35 bg-rose-500/10 px-2.5 py-2 text-xs font-semibold text-rose-700 dark:text-rose-300"
              >
                <Square className="h-3 w-3 fill-current" />
                Stop
              </button>
            </>
          )}
          <button
            type="button"
            onClick={() => void handleDownloadPdf()}
            className="btn-pearl-secondary inline-flex items-center gap-1 px-3 py-2 text-xs font-semibold text-amber-700 dark:text-amber-300"
          >
            <FileDown className="h-3.5 w-3.5" />
            PDF
          </button>
          <button
            type="button"
            onClick={() => void handleSaveCircuit()}
            disabled={saving}
            className="btn-pearl-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "Saving..." : "Save"}
          </button>
        </div>
      }
    >
      {loading ? (
        <LoadingSpinner label="Booting MNA Engine & EEE Component Catalog..." />
      ) : (
        <div className="space-y-4">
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

          {/* Top Metadata + Simulation Control Strip */}
          <div className="glass-panel flex flex-wrap items-center justify-between gap-2 rounded-2xl p-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                value={circuitName}
                onChange={(e) => setCircuitName(e.target.value)}
                className="pearl-input w-56 px-2.5 py-1.5 font-semibold"
                placeholder="Circuit Name"
              />
              <input
                type="text"
                value={folderName}
                onChange={(e) => setFolderName(e.target.value)}
                className="pearl-input w-32 px-2.5 py-1.5"
                placeholder="Folder"
              />
              <select
                value={simSettings.mode}
                onChange={(e) =>
                  setSimSettings((s) => ({
                    ...s,
                    mode: e.target.value as EEESimMode,
                  }))
                }
                className="pearl-input px-2.5 py-1.5 font-medium"
              >
                <option value="all">All Analyses (DC/AC/Transient)</option>
                <option value="dc_op">DC Operating Point</option>
                <option value="dc_sweep">DC Parameter Sweep</option>
                <option value="ac_sweep">AC Frequency Bode</option>
                <option value="transient">Time-Domain Transient</option>
                <option value="power_electronics">Power Electronics</option>
                <option value="machine">Electrical Machines</option>
                <option value="digital_sequential">Digital &amp; Sequential</option>
              </select>

              <button
                type="button"
                onClick={() =>
                  setFlowMode((f) =>
                    f === "conventional" ? "electron" : "conventional"
                  )
                }
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-[11px] text-emerald-300"
                title="Toggle Conventional (+ -> -) vs Electron Flow (- -> +)"
              >
                <Zap className="h-3.5 w-3.5" />
                {flowMode === "conventional" ? "Conventional I (+→-)" : "Electron Flow (-→+)"}
              </button>

              <select
                value={speedMult}
                onChange={(e) => setSpeedMult(Number(e.target.value))}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 font-mono text-[11px] text-slate-300"
              >
                <option value={0.5}>0.5x Speed</option>
                <option value={1}>1x Speed</option>
                <option value={2}>2x Speed</option>
                <option value={4}>4x Speed</option>
              </select>
            </div>

            <div className="flex flex-wrap items-center gap-1">
              <button
                type="button"
                onClick={handleUndo}
                title="Undo"
                className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-300 hover:text-cyan-300"
              >
                <Undo2 className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={handleRedo}
                title="Redo"
                className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-300 hover:text-cyan-300"
              >
                <Redo2 className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={handleCopy}
                title="Copy Selected"
                className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-300 hover:text-cyan-300"
              >
                <ClipboardCopy className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={handlePaste}
                title="Paste"
                className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-300 hover:text-cyan-300"
              >
                <ClipboardPaste className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  if (!selectedSpec) return;
                  const cat = catalogMap[selectedSpec.type];
                  if (cat) {
                    addCatalogItem(cat, {
                      x: selectedSpec.position.x + 40,
                      y: selectedSpec.position.y + 40,
                    });
                  }
                }}
                title="Duplicate Selected"
                className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-300 hover:text-cyan-300"
              >
                <Copy className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  if (!selectedNodeId) return;
                  pushHistory();
                  setNodes((nds) =>
                    nds.map((n) =>
                      n.id === selectedNodeId
                        ? {
                            ...n,
                            data: {
                              ...n.data,
                              rotation: ((n.data.rotation || 0) + 90) % 360,
                            },
                          }
                        : n
                    )
                  );
                }}
                title="Rotate 90°"
                className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-slate-300 hover:text-cyan-300"
              >
                <RotateCw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={handleDeleteSelected}
                title="Delete Selected"
                className="rounded-lg border border-slate-800 bg-slate-950 p-1.5 text-rose-400 hover:bg-rose-500/15"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => void handleValidateOnly()}
                className="ml-1 inline-flex items-center gap-1 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1.5 font-semibold text-cyan-300"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                Validate
              </button>
              <button
                type="button"
                onClick={() => setSavedDrawerOpen((o) => !o)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200 hover:border-cyan-500/40"
              >
                <FolderOpen className="h-3.5 w-3.5" />
                Lab Files ({savedList.length})
              </button>
              <button
                type="button"
                onClick={() => setImportOpen(true)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              >
                <Upload className="h-3.5 w-3.5" />
                Import
              </button>
              <button
                type="button"
                onClick={handleExportJson}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              >
                <FileDown className="h-3.5 w-3.5" />
                JSON
              </button>
              <button
                type="button"
                onClick={() => void handleShareToggle()}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-200"
              >
                <Share2 className="h-3.5 w-3.5" />
                {savedRecord?.is_shared ? "Shared" : "Share"}
              </button>
            </div>
          </div>

          {/* Saved Lab Files Bar */}
          {savedDrawerOpen && (
            <div className="glass-panel-strong rounded-2xl p-3.5 text-xs">
              <div className="mb-2 flex items-center justify-between font-bold text-sky-700 dark:text-[#B8E8F2]">
                <span>Saved EEE Schematics ({savedList.length})</span>
                <button
                  type="button"
                  onClick={() => {
                    setSavedRecord(null);
                    setCircuitName("New EEE Schematic");
                    applyDefinitionToCanvas(defaultStarterCircuit(), catalogMap);
                    setSavedDrawerOpen(false);
                  }}
                  className="btn-pearl-secondary px-2.5 py-1 text-[11px]"
                >
                  + Reset Starter Bench
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {savedList.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 p-2"
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setSavedRecord(item);
                        setCircuitName(item.name);
                        setFolderName(item.folder_name);
                        applyDefinitionToCanvas(item.circuit_json, catalogMap);
                        setSavedDrawerOpen(false);
                        navigate(`/eee-lab/${item.id}`);
                      }}
                      className="min-w-0 flex-1 text-left"
                    >
                      <div className="truncate font-semibold text-white hover:text-cyan-300">
                        {item.name}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        {item.folder_name} • {item.component_count} parts
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        if (!window.confirm(`Delete '${item.name}'?`)) return;
                        await eeeApi.deleteCircuit(item.id);
                        setSavedList((prev) => prev.filter((x) => x.id !== item.id));
                      }}
                      className="ml-2 p-1 text-slate-500 hover:text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Main 3-Column Engineering Lab Grid */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="lg:col-span-3">
              <EEEComponentPalette
                categories={catalogCats}
                items={catalogItems}
                onQuickAdd={(item) => addCatalogItem(item)}
              />
            </div>

            <div className="lg:col-span-6">
              <EEEWorkspaceCanvas
                nodes={displayNodes}
                edges={edges}
                onNodesChange={onNodesChange}
                onEdgesChange={onEdgesChange}
                onConnectPins={onConnectPins}
                onDropCatalogItem={addCatalogItem}
                onSelectNode={setSelectedNodeId}
                onSelectEdge={setSelectedEdgeId}
                flowMode={flowMode}
                running={running && !paused}
              />
            </div>

            <div className="lg:col-span-3">
              <EEEPropertiesAndMeters
                selectedComponent={selectedSpec}
                catalogMap={catalogMap}
                telemetry={selectedTelemetry}
                instruments={simResult?.instruments || []}
                onChangeComponent={(updated) => {
                  setNodes((nds) =>
                    nds.map((n) =>
                      n.id === updated.id
                        ? {
                            ...n,
                            data: {
                              ...n.data,
                              label: updated.label,
                              params: updated.params,
                            },
                          }
                        : n
                    )
                  );
                }}
                onRotateSelected={() => {
                  if (!selectedNodeId) return;
                  setNodes((nds) =>
                    nds.map((n) =>
                      n.id === selectedNodeId
                        ? {
                            ...n,
                            data: {
                              ...n.data,
                              rotation: ((n.data.rotation || 0) + 90) % 360,
                            },
                          }
                        : n
                    )
                  );
                }}
              />
            </div>
          </div>

          {/* Bottom Oscilloscope & Advanced Analysis */}
          <EEEOscilloscopeAndAnalysis
            simResult={simResult}
            playIndex={playIndex}
            activeTab={analysisTab}
            onTabChange={setAnalysisTab}
          />

          {/* Import Modal */}
          {importOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm">
              <div className="glass-panel-strong w-full max-w-xl space-y-3 rounded-3xl p-5">
                <h3 className="text-sm font-bold text-[var(--text-primary)]">
                  Import SPICE (.cir) Netlist or EEE Lab JSON
                </h3>
                <textarea
                  rows={10}
                  value={importText}
                  onChange={(e) => setImportText(e.target.value)}
                  placeholder={`* Example SPICE deck:\nV1 in 0 DC 12\nR1 in out 1k\nR2 out 0 2k`}
                  className="pearl-input w-full p-3 font-mono text-xs"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setImportOpen(false)}
                    className="btn-pearl-secondary px-3.5 py-1.5 text-xs"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleImportSubmit()}
                    className="btn-pearl-primary px-4 py-1.5 text-xs font-semibold"
                  >
                    Load into Canvas
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
};
