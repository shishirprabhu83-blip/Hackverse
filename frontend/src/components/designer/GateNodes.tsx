import React from "react";
import { Handle, NodeProps, Position } from "@xyflow/react";
import { GateType } from "../../types/api";
import {
  GateNodeData,
  InputNodeData,
  OutputNodeData,
} from "../../utils/circuitGraph";

const SignalBadge: React.FC<{ signal?: number }> = ({ signal }) => {
  if (signal === undefined || signal === null) return null;
  return (
    <span
      className={`ml-1.5 inline-flex h-5 w-5 items-center justify-center rounded-md font-mono text-[11px] font-bold ${
        signal === 1
          ? "bg-emerald-500/20 text-emerald-700 ring-1 ring-emerald-500/45 dark:text-emerald-300"
          : "bg-[var(--bg-subtle)] text-[var(--text-secondary)] ring-1 ring-[var(--border-glass)]"
      }`}
    >
      {signal}
    </span>
  );
};

export const GateSymbolSvg: React.FC<{ type: GateType; className?: string }> = ({
  type,
  className = "h-7 w-10",
}) => {
  const stroke = "currentColor";
  switch (type) {
    case "AND":
      return (
        <svg viewBox="0 0 64 40" className={className} fill="none">
          <path
            d="M12 6 H32 A14 14 0 0 1 32 34 H12 Z"
            stroke={stroke}
            strokeWidth="2.5"
          />
        </svg>
      );
    case "NAND":
      return (
        <svg viewBox="0 0 64 40" className={className} fill="none">
          <path
            d="M10 6 H30 A14 14 0 0 1 30 34 H10 Z"
            stroke={stroke}
            strokeWidth="2.5"
          />
          <circle cx="49" cy="20" r="4" stroke={stroke} strokeWidth="2.5" />
        </svg>
      );
    case "OR":
      return (
        <svg viewBox="0 0 64 40" className={className} fill="none">
          <path
            d="M10 6 Q22 20 10 34 Q34 34 48 20 Q34 6 10 6 Z"
            stroke={stroke}
            strokeWidth="2.5"
          />
        </svg>
      );
    case "NOR":
      return (
        <svg viewBox="0 0 64 40" className={className} fill="none">
          <path
            d="M8 6 Q20 20 8 34 Q32 34 44 20 Q32 6 8 6 Z"
            stroke={stroke}
            strokeWidth="2.5"
          />
          <circle cx="50" cy="20" r="4" stroke={stroke} strokeWidth="2.5" />
        </svg>
      );
    case "XOR":
      return (
        <svg viewBox="0 0 64 40" className={className} fill="none">
          <path
            d="M8 6 Q18 20 8 34"
            stroke={stroke}
            strokeWidth="2.5"
            strokeLinecap="round"
          />
          <path
            d="M15 6 Q25 20 15 34 Q38 34 50 20 Q38 6 15 6 Z"
            stroke={stroke}
            strokeWidth="2.5"
          />
        </svg>
      );
    case "XNOR":
      return (
        <svg viewBox="0 0 64 40" className={className} fill="none">
          <path
            d="M6 6 Q16 20 6 34"
            stroke={stroke}
            strokeWidth="2.5"
            strokeLinecap="round"
          />
          <path
            d="M13 6 Q23 20 13 34 Q34 34 45 20 Q34 6 13 6 Z"
            stroke={stroke}
            strokeWidth="2.5"
          />
          <circle cx="51" cy="20" r="4" stroke={stroke} strokeWidth="2.5" />
        </svg>
      );
    case "NOT":
      return (
        <svg viewBox="0 0 64 40" className={className} fill="none">
          <path d="M12 6 L44 20 L12 34 Z" stroke={stroke} strokeWidth="2.5" />
          <circle cx="49" cy="20" r="4" stroke={stroke} strokeWidth="2.5" />
        </svg>
      );
  }
};

export const InputPinNode: React.FC<NodeProps> = ({ data, selected }) => {
  const nodeData = data as InputNodeData;
  return (
    <div
      className={`glass-panel-strong flex min-w-[118px] items-center justify-between rounded-xl px-3 py-2 transition ${
        selected
          ? "!border-[#83B8D1] ring-2 ring-[#B8E8F2]/60"
          : "border-emerald-500/35 hover:border-emerald-500/60"
      }`}
    >
      <div>
        <div className="text-[9px] font-semibold uppercase tracking-widest text-emerald-700 dark:text-emerald-400">
          Primary In
        </div>
        <div className="font-mono text-sm font-bold text-[var(--text-primary)]">
          {nodeData.label}
        </div>
      </div>
      <SignalBadge signal={nodeData.signal} />
      <Handle
        type="source"
        position={Position.Right}
        className="!h-3 !w-3 !border-2 !border-white !bg-emerald-500 dark:!border-slate-900"
      />
    </div>
  );
};

export const OutputPinNode: React.FC<NodeProps> = ({ data, selected }) => {
  const nodeData = data as OutputNodeData;
  return (
    <div
      className={`glass-panel-strong flex min-w-[122px] items-center justify-between rounded-xl px-3 py-2 transition ${
        selected
          ? "!border-[#83B8D1] ring-2 ring-[#B8E8F2]/60"
          : "border-amber-500/35 hover:border-amber-500/60"
      }`}
    >
      <Handle
        type="target"
        id="in0"
        position={Position.Left}
        className="!h-3 !w-3 !border-2 !border-white !bg-amber-500 dark:!border-slate-900"
      />
      <div>
        <div className="text-[9px] font-semibold uppercase tracking-widest text-amber-700 dark:text-amber-400">
          Primary Out
        </div>
        <div className="font-mono text-sm font-bold text-[var(--text-primary)]">
          {nodeData.label}
        </div>
      </div>
      <SignalBadge signal={nodeData.signal} />
    </div>
  );
};

const GATE_COLORS: Record<GateType, string> = {
  AND: "text-sky-700 dark:text-cyan-300 border-sky-400/35",
  OR: "text-cyan-700 dark:text-sky-300 border-cyan-400/35",
  NOT: "text-rose-700 dark:text-rose-300 border-rose-400/35",
  NAND: "text-violet-700 dark:text-violet-300 border-violet-400/35",
  NOR: "text-fuchsia-700 dark:text-fuchsia-300 border-fuchsia-400/35",
  XOR: "text-amber-700 dark:text-amber-300 border-amber-400/35",
  XNOR: "text-emerald-700 dark:text-emerald-300 border-emerald-400/35",
};

export const LogicGateNode: React.FC<NodeProps> = ({ data, selected }) => {
  const nodeData = data as GateNodeData;
  const pinCount = nodeData.gateType === "NOT" ? 1 : nodeData.inputCount;
  const colorClasses = GATE_COLORS[nodeData.gateType];

  return (
    <div
      className={`glass-panel-strong relative min-w-[146px] rounded-2xl px-3 py-2.5 transition ${
        selected
          ? "!border-[#83B8D1] ring-2 ring-[#B8E8F2]/60"
          : `${colorClasses} hover:brightness-[1.03]`
      }`}
    >
      {/* Input Handles */}
      {Array.from({ length: pinCount }).map((_, idx) => {
        const topPct =
          pinCount === 1 ? 50 : 24 + (idx * 52) / Math.max(1, pinCount - 1);
        return (
          <Handle
            key={`in${idx}`}
            type="target"
            id={`in${idx}`}
            position={Position.Left}
            style={{ top: `${topPct}%` }}
            className="!h-2.5 !w-2.5 !border-2 !border-white !bg-[#83B8D1] dark:!border-slate-900"
          />
        );
      })}

      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className={colorClasses.split(" ").slice(0, 2).join(" ")}>
            <GateSymbolSvg type={nodeData.gateType} className="h-6 w-9" />
          </div>
          <div>
            <div className="text-xs font-bold tracking-wide text-[var(--text-primary)]">
              {nodeData.gateType}
            </div>
            <div className="font-mono text-[10px] text-[var(--text-secondary)]">
              {nodeData.label} → {nodeData.outputNet}
            </div>
          </div>
        </div>
        <SignalBadge signal={nodeData.signal} />
      </div>

      {/* Output Handle */}
      <Handle
        type="source"
        position={Position.Right}
        className="!h-3 !w-3 !border-2 !border-white !bg-[#83B8D1] dark:!border-slate-900"
      />
    </div>
  );
};
