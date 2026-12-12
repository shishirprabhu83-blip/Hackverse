import React from "react";
import { Handle, NodeProps, Position } from "@xyflow/react";
import { AlertTriangle } from "lucide-react";
import {
  EEEComponentTelemetry,
  EEEPinSpec,
  EEESupportLevel,
} from "../../types/api";

export interface EEENodeData extends Record<string, unknown> {
  componentType: string;
  label: string;
  category: string;
  pins: EEEPinSpec[];
  rotation: number;
  params: Record<string, unknown>;
  supportLevel: EEESupportLevel;
  telemetry?: EEEComponentTelemetry;
  pinVoltages?: Record<string, number>;
}

function rotatePos(base: Position, rotation: number): Position {
  const order = [Position.Left, Position.Top, Position.Right, Position.Bottom];
  const steps = ((Math.round(rotation / 90) % 4) + 4) % 4;
  const idx = order.indexOf(base);
  return order[(idx + steps) % 4];
}

export const EEESymbolSvg: React.FC<{
  type: string;
  params?: Record<string, unknown>;
  telemetry?: EEEComponentTelemetry;
}> = ({ type, params, telemetry }) => {
  const stroke = "currentColor";
  if (type === "resistor" || type === "potentiometer") {
    return (
      <svg viewBox="0 0 80 36" className="h-8 w-16" fill="none">
        <path
          d="M4 18 H16 L20 8 L28 28 L36 8 L44 28 L52 8 L58 28 L64 18 H76"
          stroke={stroke}
          strokeWidth="2.4"
          strokeLinejoin="round"
        />
        {type === "potentiometer" && (
          <path d="M40 2 V12 M36 8 L40 13 L44 8" stroke="#22d3ee" strokeWidth="2" />
        )}
      </svg>
    );
  }
  if (type === "capacitor" || type === "polarized_capacitor") {
    return (
      <svg viewBox="0 0 80 36" className="h-8 w-16" fill="none">
        <path d="M4 18 H34 M34 6 V30 M46 6 V30 M46 18 H76" stroke={stroke} strokeWidth="2.6" />
        {type === "polarized_capacitor" && (
          <text x="20" y="13" fill="#22d3ee" fontSize="11" fontWeight="bold">+</text>
        )}
      </svg>
    );
  }
  if (type === "inductor") {
    return (
      <svg viewBox="0 0 80 36" className="h-8 w-16" fill="none">
        <path
          d="M4 22 H16 A7 8 0 0 1 30 22 A7 8 0 0 1 44 22 A7 8 0 0 1 58 22 H76"
          stroke={stroke}
          strokeWidth="2.4"
        />
      </svg>
    );
  }
  if (type === "ground") {
    return (
      <svg viewBox="0 0 60 36" className="h-8 w-12" fill="none">
        <path d="M30 4 V16 M14 16 H46 M20 22 H40 M25 28 H35" stroke="#10b981" strokeWidth="2.6" strokeLinecap="round" />
      </svg>
    );
  }
  if (type === "switch_spst" || type === "push_button" || type === "fuse" || type === "circuit_breaker") {
    const isClosed =
      type === "fuse"
        ? !params?.blown
        : type === "push_button"
        ? Boolean(params?.pressed ?? true)
        : Boolean(params?.closed ?? true);
    return (
      <svg viewBox="0 0 80 36" className="h-8 w-16" fill="none">
        <circle cx="20" cy="20" r="3.5" stroke={stroke} strokeWidth="2" />
        <circle cx="60" cy="20" r="3.5" stroke={stroke} strokeWidth="2" />
        <path d="M4 20 H16 M64 20 H76" stroke={stroke} strokeWidth="2.2" />
        {type === "fuse" ? (
          <path d="M23 20 Q32 8 40 20 Q48 32 57 20" stroke={isClosed ? "#f59e0b" : "#f43f5e"} strokeWidth="2.4" />
        ) : (
          <line
            x1="22"
            y1="19"
            x2={isClosed ? "58" : "52"}
            y2={isClosed ? "19" : "7"}
            stroke={isClosed ? "#10b981" : "#f59e0b"}
            strokeWidth="2.6"
          />
        )}
      </svg>
    );
  }
  if (
    type === "dc_voltage" ||
    type === "battery" ||
    type === "ac_voltage" ||
    type === "dc_current" ||
    type === "ac_current" ||
    type.endsWith("_generator") ||
    type === "oscillator_wien" ||
    type === "pwm_controller"
  ) {
    const isAc = type.startsWith("ac") || type.includes("sine") || type.includes("function") || type.includes("oscillator");
    return (
      <svg viewBox="0 0 70 44" className="h-9 w-14" fill="none">
        <circle cx="35" cy="22" r="16" stroke={stroke} strokeWidth="2.3" />
        <path d="M4 22 H19 M51 22 H66" stroke={stroke} strokeWidth="2.2" />
        {isAc ? (
          <path d="M25 22 Q30 12 35 22 Q40 32 45 22" stroke="#22d3ee" strokeWidth="2.2" />
        ) : type.includes("current") ? (
          <path d="M26 22 H44 M38 17 L44 22 L38 27" stroke="#f59e0b" strokeWidth="2.2" />
        ) : (
          <path d="M25 22 H33 M29 18 V26 M39 22 H45" stroke="#10b981" strokeWidth="2.2" />
        )}
      </svg>
    );
  }
  if (type === "diode" || type === "zener_diode" || type === "schottky_diode" || type === "led" || type === "photodiode") {
    const isLit = type === "led" && telemetry?.operating_region === "illuminated";
    return (
      <svg viewBox="0 0 80 36" className="h-8 w-16" fill="none">
        <path d="M4 18 H26 M50 18 H76" stroke={stroke} strokeWidth="2.2" />
        <polygon points="26,8 50,18 26,28" stroke={stroke} fill={isLit ? "#ef4444" : "none"} strokeWidth="2.3" />
        <path d={type === "zener_diode" ? "M46 7 L50 10 V26 L54 29" : "M50 8 V28"} stroke={stroke} strokeWidth="2.4" />
        {type === "led" && (
          <path d="M40 5 L46 1 M46 8 L52 4" stroke={isLit ? "#facc15" : "#64748b"} strokeWidth="2" />
        )}
      </svg>
    );
  }
  if (type === "npn_bjt" || type === "pnp_bjt" || type === "nmos" || type === "pmos" || type === "njfet" || type === "igbt") {
    return (
      <svg viewBox="0 0 64 48" className="h-9 w-12" fill="none">
        <circle cx="34" cy="24" r="18" stroke={stroke} strokeWidth="2" opacity="0.45" />
        <path d="M6 24 H24 M24 12 V36 M24 18 L46 8 M24 30 L46 40" stroke={stroke} strokeWidth="2.3" />
        <polygon points={type.startsWith("p") ? "28,28 34,35 25,35" : "42,35 35,34 40,28"} fill="#22d3ee" />
      </svg>
    );
  }
  if (type === "opamp" || type === "comparator" || type.includes("amp") || type.includes("filter")) {
    return (
      <svg viewBox="0 0 80 48" className="h-9 w-16" fill="none">
        <polygon points="18,6 64,24 18,42" stroke={stroke} strokeWidth="2.3" />
        <path d="M6 16 H18 M6 32 H18 M64 24 H76" stroke={stroke} strokeWidth="2" />
        <text x="22" y="19" fill="#10b981" fontSize="10" fontWeight="bold">+</text>
        <text x="23" y="35" fill="#f43f5e" fontSize="12" fontWeight="bold">-</text>
      </svg>
    );
  }
  if (type === "transformer" || type === "transformer_1ph" || type === "transformer_3ph") {
    return (
      <svg viewBox="0 0 80 44" className="h-9 w-16" fill="none">
        <path d="M16 8 C24 12 24 18 16 22 C24 26 24 32 16 36" stroke={stroke} strokeWidth="2.3" />
        <path d="M64 8 C56 12 56 18 64 22 C56 26 56 32 64 36" stroke={stroke} strokeWidth="2.3" />
        <line x1="37" y1="6" x2="37" y2="38" stroke="#22d3ee" strokeWidth="2" />
        <line x1="43" y1="6" x2="43" y2="38" stroke="#22d3ee" strokeWidth="2" />
      </svg>
    );
  }
  if (type.includes("motor") || type.includes("generator") || type.includes("synchronous")) {
    return (
      <svg viewBox="0 0 64 44" className="h-9 w-14" fill="none">
        <circle cx="32" cy="22" r="16" stroke="#a855f7" strokeWidth="2.4" />
        <text x="25" y="27" fill="currentColor" fontSize="14" fontWeight="bold">
          {type.includes("generator") ? "G" : "M"}
        </text>
      </svg>
    );
  }
  // Power converters / bridge / IC / Digital / Instruments
  return (
    <svg viewBox="0 0 72 40" className="h-8 w-14" fill="none">
      <rect x="10" y="6" width="52" height="28" rx="6" stroke={stroke} strokeWidth="2" />
      <path d="M18 20 H28 L34 12 L40 28 L46 20 H54" stroke="#22d3ee" strokeWidth="2" />
    </svg>
  );
};

export const EEEComponentNode: React.FC<NodeProps> = ({ data, selected }) => {
  const nd = data as EEENodeData;
  const rot = nd.rotation || 0;
  const tele = nd.telemetry;
  const overloaded = Boolean(tele?.overloaded);
  const pins = nd.pins || [];

  // Place handles neatly across left/right/top/bottom by pin role & index
  const leftPins = pins.filter((_, idx) => idx % 2 === 0);
  const rightPins = pins.filter((_, idx) => idx % 2 === 1);

  return (
    <div
      className={`glass-panel-strong relative min-w-[150px] rounded-2xl px-3 py-2.5 transition ${
        overloaded
          ? "!border-rose-500/70 bg-rose-500/10 ring-2 ring-rose-500/35"
          : selected
          ? "!border-[#83B8D1] ring-2 ring-[#B8E8F2]/60"
          : "hover:border-[#83B8D1]"
      }`}
    >
      {/* Left/Side Pins */}
      {leftPins.map((pin, idx) => {
        const pct = leftPins.length === 1 ? 50 : 25 + (idx * 50) / Math.max(1, leftPins.length - 1);
        const pos = rotatePos(Position.Left, rot);
        const style =
          pos === Position.Left || pos === Position.Right
            ? { top: `${pct}%` }
            : { left: `${pct}%` };
        return (
          <Handle
            key={pin.id}
            id={pin.id}
            type="source"
            position={pos}
            style={style}
            title={`${pin.label} (${pin.id})`}
            className="!h-3 !w-3 !border-2 !border-white !bg-[#83B8D1] dark:!border-slate-900"
          />
        );
      })}

      {/* Right/Opposite Pins */}
      {rightPins.map((pin, idx) => {
        const pct = rightPins.length === 1 ? 50 : 25 + (idx * 50) / Math.max(1, rightPins.length - 1);
        const pos = rotatePos(Position.Right, rot);
        const style =
          pos === Position.Left || pos === Position.Right
            ? { top: `${pct}%` }
            : { left: `${pct}%` };
        return (
          <Handle
            key={pin.id}
            id={pin.id}
            type="source"
            position={pos}
            style={style}
            title={`${pin.label} (${pin.id})`}
            className="!h-3 !w-3 !border-2 !border-white !bg-[#49A995] dark:!border-slate-900"
          />
        );
      })}

      <div className="flex flex-col items-center gap-1 text-center">
        <div className="flex w-full items-center justify-between text-[10px]">
          <span className="truncate font-mono font-semibold text-sky-700 dark:text-[#B8E8F2]">
            {nd.label || nd.componentType}
          </span>
          {overloaded && (
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-[#D77983]" />
          )}
        </div>

        <div
          className="text-[var(--text-primary)] transition-transform"
          style={{ transform: `rotate(${rot}deg)` }}
        >
          <EEESymbolSvg type={nd.componentType} params={nd.params} telemetry={tele} />
        </div>

        <div className="flex flex-wrap items-center justify-center gap-1.5 font-mono text-[9px] text-[var(--text-secondary)]">
          {pins.slice(0, 4).map((p) => {
            const v = nd.pinVoltages?.[p.id];
            return (
              <span key={p.id} className="rounded-md bg-[var(--bg-subtle)] px-1.5 py-0.5">
                {p.label}
                {v !== undefined ? `:${v.toFixed(2)}V` : ""}
              </span>
            );
          })}
        </div>

        {tele && (
          <div className="mt-0.5 w-full rounded-lg bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[9px] text-emerald-700 dark:text-emerald-300">
            I={tele.current_a.toFixed(4)}A | P={tele.power_w.toFixed(3)}W
          </div>
        )}
      </div>
    </div>
  );
};
