import { Edge, Node } from "@xyflow/react";
import { CircuitDefinition, GateNodeDef, GateType } from "../types/api";

export interface InputNodeData extends Record<string, unknown> {
  kind: "INPUT";
  label: string;
  signal?: number;
}

export interface OutputNodeData extends Record<string, unknown> {
  kind: "OUTPUT";
  label: string;
  signal?: number;
}

export interface GateNodeData extends Record<string, unknown> {
  kind: "GATE";
  gateType: GateType;
  label: string;
  outputNet: string;
  inputCount: number;
  signal?: number;
}

export type DesignerNodeData = InputNodeData | OutputNodeData | GateNodeData;
export type DesignerNode = Node<DesignerNodeData>;

export function circuitDefinitionToFlow(
  def: CircuitDefinition
): { nodes: DesignerNode[]; edges: Edge[] } {
  const nodes: DesignerNode[] = [];
  const edges: Edge[] = [];

  const netToNodeId = new Map<string, string>();
  const levelMap = new Map<string, number>();

  def.inputs.forEach((inp, idx) => {
    const nodeId = `in_${inp}`;
    netToNodeId.set(inp, nodeId);
    levelMap.set(inp, 0);
    nodes.push({
      id: nodeId,
      type: "inputPin",
      position: { x: 60, y: 80 + idx * 110 },
      data: { kind: "INPUT", label: inp },
    });
  });

  // Compute topological levels for gates iteratively
  const remaining = [...def.gates];
  let safety = 0;
  while (remaining.length > 0 && safety < def.gates.length + 5) {
    safety += 1;
    for (let i = remaining.length - 1; i >= 0; i -= 1) {
      const gate = remaining[i];
      const allResolved = gate.inputs.every(
        (src) => src === "0" || src === "1" || levelMap.has(src)
      );
      if (allResolved || safety >= def.gates.length + 2) {
        const maxSrcLvl = gate.inputs.reduce((acc, src) => {
          return Math.max(acc, levelMap.get(src) ?? 0);
        }, 0);
        const outNet = gate.output || gate.id;
        levelMap.set(outNet, maxSrcLvl + 1);
        remaining.splice(i, 1);
      }
    }
  }

  const gatesByLevel = new Map<number, GateNodeDef[]>();
  def.gates.forEach((gate) => {
    const outNet = gate.output || gate.id;
    const lvl = levelMap.get(outNet) ?? 1;
    const list = gatesByLevel.get(lvl) ?? [];
    list.push(gate);
    gatesByLevel.set(lvl, list);
    netToNodeId.set(outNet, `gate_${gate.id}`);
  });

  let maxLevel = 1;
  gatesByLevel.forEach((lvlGates, lvl) => {
    maxLevel = Math.max(maxLevel, lvl);
    lvlGates.forEach((gate, rowIdx) => {
      const outNet = gate.output || gate.id;
      nodes.push({
        id: `gate_${gate.id}`,
        type: "logicGate",
        position: { x: 80 + lvl * 240, y: 70 + rowIdx * 125 },
        data: {
          kind: "GATE",
          gateType: gate.type,
          label: gate.id,
          outputNet: outNet,
          inputCount: gate.type === "NOT" ? 1 : Math.max(2, gate.inputs.length),
        },
      });
    });
  });

  def.outputs.forEach((outName, idx) => {
    const outNodeId = `out_${outName}`;
    nodes.push({
      id: outNodeId,
      type: "outputPin",
      position: { x: 100 + (maxLevel + 1) * 240, y: 80 + idx * 115 },
      data: { kind: "OUTPUT", label: outName },
    });

    const sourceNodeId = netToNodeId.get(outName);
    if (sourceNodeId) {
      edges.push({
        id: `e_${sourceNodeId}_to_${outNodeId}`,
        source: sourceNodeId,
        target: outNodeId,
        targetHandle: "in0",
      });
    }
  });

  def.gates.forEach((gate) => {
    const targetNodeId = `gate_${gate.id}`;
    gate.inputs.forEach((srcNet, pinIdx) => {
      const srcNodeId = netToNodeId.get(srcNet);
      if (srcNodeId) {
        edges.push({
          id: `e_${srcNodeId}_to_${targetNodeId}_in${pinIdx}`,
          source: srcNodeId,
          target: targetNodeId,
          targetHandle: `in${pinIdx}`,
        });
      }
    });
  });

  return { nodes, edges };
}

export function flowToCircuitDefinition(
  nodes: DesignerNode[],
  edges: Edge[]
): CircuitDefinition {
  const inputs: string[] = [];
  const outputs: string[] = [];
  const gates: GateNodeDef[] = [];

  const nodeOutputNet = new Map<string, string>();
  const outputNodes: DesignerNode[] = [];
  const gateNodes: DesignerNode[] = [];
  const inputLabelByNodeId = new Map<string, string>();

  nodes.forEach((node) => {
    if (node.data.kind === "INPUT") {
      const cleanLabel = node.data.label.trim() || node.id;
      inputs.push(cleanLabel);
      inputLabelByNodeId.set(node.id, cleanLabel);
      nodeOutputNet.set(node.id, cleanLabel);
    } else if (node.data.kind === "GATE") {
      gateNodes.push(node);
    } else if (node.data.kind === "OUTPUT") {
      outputNodes.push(node);
    }
  });

  // Determine which output pins are driven by which source nodes
  const primaryGateOutputMap = new Map<string, string>();
  const extraOutputBuffers: Array<{
    sourceNodeId: string;
    targetOutLabel: string;
  }> = [];

  outputNodes.forEach((outNode) => {
    const outLabel = outNode.data.label.trim() || outNode.id;
    outputs.push(outLabel);
    const incoming = edges.find((e) => e.target === outNode.id);
    if (!incoming) return;

    if (inputLabelByNodeId.has(incoming.source)) {
      // Direct primary input -> primary output connection
      const inLabel = inputLabelByNodeId.get(incoming.source)!;
      if (inLabel !== outLabel) {
        extraOutputBuffers.push({
          sourceNodeId: incoming.source,
          targetOutLabel: outLabel,
        });
      }
    } else if (!primaryGateOutputMap.has(incoming.source)) {
      primaryGateOutputMap.set(incoming.source, outLabel);
    } else {
      // Same gate wired to an additional output pin
      extraOutputBuffers.push({
        sourceNodeId: incoming.source,
        targetOutLabel: outLabel,
      });
    }
  });

  // Resolve final driven net name for every gate BEFORE wiring gate inputs
  const resolvedGateOutput = new Map<string, string>();
  gateNodes.forEach((gNode) => {
    if (gNode.data.kind !== "GATE") return;
    const effectiveOut =
      primaryGateOutputMap.get(gNode.id) ||
      gNode.data.outputNet.trim() ||
      gNode.data.label.trim() ||
      gNode.id;
    resolvedGateOutput.set(gNode.id, effectiveOut);
    nodeOutputNet.set(gNode.id, effectiveOut);
  });

  gateNodes.forEach((gNode) => {
    if (gNode.data.kind !== "GATE") return;
    const gateData = gNode.data;
    const pinCount = gateData.gateType === "NOT" ? 1 : gateData.inputCount;
    const incomingEdges = edges.filter((e) => e.target === gNode.id);

    const orderedInputs: string[] = [];
    for (let i = 0; i < pinCount; i += 1) {
      const handleId = `in${i}`;
      const match = incomingEdges.find(
        (e) => (e.targetHandle || "in0") === handleId
      );
      if (match) {
        orderedInputs.push(nodeOutputNet.get(match.source) || match.source);
      }
    }

    if (orderedInputs.length === 0 && incomingEdges.length > 0) {
      incomingEdges.forEach((e) => {
        orderedInputs.push(nodeOutputNet.get(e.source) || e.source);
      });
    }

    gates.push({
      id: gateData.label.trim() || gNode.id,
      type: gateData.gateType,
      inputs: orderedInputs,
      output: resolvedGateOutput.get(gNode.id) || gateData.label,
    });
  });

  // Emit pass-through OR(X, X) buffer gates for direct IN->OUT or multi-output fanout
  extraOutputBuffers.forEach((buf, idx) => {
    const srcNet = nodeOutputNet.get(buf.sourceNodeId);
    if (srcNet) {
      gates.push({
        id: `BUF_OUT_${idx + 1}`,
        type: "OR",
        inputs: [srcNet, srcNet],
        output: buf.targetOutLabel,
      });
    }
  });

  return { inputs, outputs, gates };
}
