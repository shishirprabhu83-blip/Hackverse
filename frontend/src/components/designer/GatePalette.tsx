import React from "react";
import { GateType } from "../../types/api";
import { GateSymbolSvg } from "./GateNodes";

const GATES: GateType[] = ["AND", "OR", "NOT", "NAND", "NOR", "XOR", "XNOR"];

interface GatePaletteProps {
  onQuickAdd: (kind: "INPUT" | "OUTPUT" | "GATE", gateType?: GateType) => void;
}

export const GatePalette: React.FC<GatePaletteProps> = ({ onQuickAdd }) => {
  const handleDragStart = (
    event: React.DragEvent,
    kind: "INPUT" | "OUTPUT" | "GATE",
    gateType?: GateType
  ) => {
    event.dataTransfer.setData(
      "application/logic-detective-node",
      JSON.stringify({ kind, gateType })
    );
    event.dataTransfer.effectAllowed = "move";
  };

  return (
    <div className="glass-panel flex flex-col gap-3 rounded-2xl p-3.5">
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          I/O Terminals
        </h3>
        <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
          Drag onto canvas or click to insert
        </p>
        <div className="mt-2 grid grid-cols-2 gap-2">
          <button
            type="button"
            draggable
            onDragStart={(e) => handleDragStart(e, "INPUT")}
            onClick={() => onQuickAdd("INPUT")}
            className="flex items-center justify-center rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-2 font-mono text-xs font-semibold text-emerald-700 transition hover:border-emerald-500/60 hover:bg-emerald-500/15 dark:text-emerald-300"
          >
            + INPUT
          </button>
          <button
            type="button"
            draggable
            onDragStart={(e) => handleDragStart(e, "OUTPUT")}
            onClick={() => onQuickAdd("OUTPUT")}
            className="flex items-center justify-center rounded-xl border border-amber-500/30 bg-amber-500/10 px-2.5 py-2 font-mono text-xs font-semibold text-amber-700 transition hover:border-amber-500/60 hover:bg-amber-500/15 dark:text-amber-300"
          >
            + OUTPUT
          </button>
        </div>
      </div>

      <div className="border-t border-[var(--border-glass)] pt-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Logic Gate Palette
        </h3>
        <div className="mt-2 grid grid-cols-2 gap-2 lg:grid-cols-1">
          {GATES.map((gate) => (
            <button
              key={gate}
              type="button"
              draggable
              onDragStart={(e) => handleDragStart(e, "GATE", gate)}
              onClick={() => onQuickAdd("GATE", gate)}
              className="flex items-center gap-2.5 rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] px-2.5 py-2 text-left transition hover:border-[#83B8D1] hover:bg-[var(--surface-hover)]"
            >
              <span className="text-sky-700 dark:text-[#B8E8F2]">
                <GateSymbolSvg type={gate} className="h-5 w-8" />
              </span>
              <span className="font-mono text-xs font-semibold text-[var(--text-primary)]">
                {gate}
              </span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
