import React, { useCallback, useRef } from "react";
import {
  Background,
  BackgroundVariant,
  Connection,
  ConnectionMode,
  Controls,
  Edge,
  MarkerType,
  MiniMap,
  Node,
  OnEdgesChange,
  OnNodesChange,
  ReactFlow,
  ReactFlowProvider,
  SelectionMode,
  useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useTheme } from "../../context/ThemeContext";
import { EEECatalogItem } from "../../types/api";
import { EEEComponentNode, EEENodeData } from "./EEECanvasNodes";

const nodeTypes = {
  eeeComponent: EEEComponentNode,
};

interface EEEWorkspaceCanvasInnerProps {
  nodes: Node<EEENodeData>[];
  edges: Edge[];
  onNodesChange: OnNodesChange<Node<EEENodeData>>;
  onEdgesChange: OnEdgesChange<Edge>;
  onConnectPins: (conn: Connection) => void;
  onDropCatalogItem: (
    item: EEECatalogItem,
    position: { x: number; y: number }
  ) => void;
  onSelectNode: (id: string | null) => void;
  onSelectEdge: (id: string | null) => void;
  flowMode: "conventional" | "electron";
  running: boolean;
}

const EEEWorkspaceCanvasInner: React.FC<EEEWorkspaceCanvasInnerProps> = ({
  nodes,
  edges,
  onNodesChange,
  onEdgesChange,
  onConnectPins,
  onDropCatalogItem,
  onSelectNode,
  onSelectEdge,
  flowMode,
  running,
}) => {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const { screenToFlowPosition } = useReactFlow();

  const onDragOver = useCallback((ev: React.DragEvent) => {
    ev.preventDefault();
    ev.dataTransfer.dropEffect = "move";
  }, []);

  const onDrop = useCallback(
    (ev: React.DragEvent) => {
      ev.preventDefault();
      const raw = ev.dataTransfer.getData("application/eee-lab-component");
      if (!raw) return;
      try {
        const item = JSON.parse(raw) as EEECatalogItem;
        const pos = screenToFlowPosition({ x: ev.clientX, y: ev.clientY });
        onDropCatalogItem(item, pos);
      } catch {
        // Ignore malformed drop
      }
    },
    [onDropCatalogItem, screenToFlowPosition]
  );

  const styledEdges = edges.map((e) => {
    const srcNode = nodes.find((n) => n.id === e.source);
    const cur = srcNode?.data.telemetry?.current_a ?? 0;
    const isActive = running && Math.abs(cur) > 1e-6;
    const color =
      flowMode === "electron"
        ? isActive
          ? "#49A995"
          : "#5EA6C7"
        : isActive
        ? "#D6A45C"
        : "#6FA7C4";

    return {
      ...e,
      animated: isActive,
      markerEnd:
        flowMode === "conventional"
          ? { type: MarkerType.ArrowClosed, color }
          : undefined,
      markerStart:
        flowMode === "electron"
          ? { type: MarkerType.ArrowClosed, color }
          : undefined,
      style: {
        stroke: color,
        strokeWidth: isActive ? 2.6 : 1.9,
        ...e.style,
      },
    };
  });

  return (
    <div
      ref={wrapperRef}
      className="h-[580px] w-full overflow-hidden rounded-3xl border border-[var(--border-glass)] bg-[var(--bg-subtle)] shadow-inner"
    >
      <ReactFlow
        nodes={nodes}
        edges={styledEdges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnectPins}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onNodeClick={(_, n) => {
          onSelectNode(n.id);
          onSelectEdge(null);
        }}
        onEdgeClick={(_, e) => {
          onSelectEdge(e.id);
          onSelectNode(null);
        }}
        onPaneClick={() => {
          onSelectNode(null);
          onSelectEdge(null);
        }}
        nodeTypes={nodeTypes}
        connectionMode={ConnectionMode.Loose}
        snapToGrid
        snapGrid={[15, 15]}
        selectionOnDrag
        selectionMode={SelectionMode.Partial}
        fitView
        deleteKeyCode={["Backspace", "Delete"]}
      >
        <Background
          variant={BackgroundVariant.Lines}
          gap={20}
          size={1}
          color={isDark ? "#232939" : "#E3E7EC"}
        />
        <Controls />
        <MiniMap
          nodeColor={(n) => {
            const cat = (n.data as EEENodeData)?.category;
            if (cat === "B") return "#49A995";
            if (cat === "H") return "#D6A45C";
            if (cat === "F" || cat === "G") return "#9D88D9";
            return "#83B8D1";
          }}
          maskColor={isDark ? "rgba(17, 19, 24, 0.72)" : "rgba(241, 243, 246, 0.74)"}
        />
      </ReactFlow>
    </div>
  );
};

export const EEEWorkspaceCanvas: React.FC<EEEWorkspaceCanvasInnerProps> = (
  props
) => (
  <ReactFlowProvider>
    <EEEWorkspaceCanvasInner {...props} />
  </ReactFlowProvider>
);
