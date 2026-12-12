import React from "react";
import { Activity, Gauge, Info, RotateCw, ShieldAlert } from "lucide-react";
import {
  EEECatalogItem,
  EEEComponentSpec,
  EEEComponentTelemetry,
  EEEInstrumentReadout,
} from "../../types/api";

interface EEEPropertiesAndMetersProps {
  selectedComponent: EEEComponentSpec | null;
  catalogMap: Record<string, EEECatalogItem>;
  telemetry?: EEEComponentTelemetry;
  instruments: EEEInstrumentReadout[];
  onChangeComponent: (updated: EEEComponentSpec) => void;
  onRotateSelected: () => void;
}

export const EEEPropertiesAndMeters: React.FC<EEEPropertiesAndMetersProps> = ({
  selectedComponent,
  catalogMap,
  telemetry,
  instruments,
  onChangeComponent,
  onRotateSelected,
}) => {
  const cat = selectedComponent ? catalogMap[selectedComponent.type] : null;
  const paramKeys = selectedComponent
    ? Object.keys({ ...(cat?.default_params || {}), ...selectedComponent.params })
    : [];

  const updateParam = (key: string, val: unknown) => {
    if (!selectedComponent) return;
    onChangeComponent({
      ...selectedComponent,
      params: { ...selectedComponent.params, [key]: val },
    });
  };

  return (
    <aside className="glass-panel flex h-[580px] flex-col gap-3 overflow-y-auto rounded-3xl p-3.5">
      {/* Properties Section */}
      <div>
        <div className="mb-2 flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
            Component Properties
          </h3>
          {selectedComponent && (
            <button
              type="button"
              onClick={onRotateSelected}
              className="btn-pearl-secondary inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[10px] font-semibold"
              title="Rotate 90°"
            >
              <RotateCw className="h-3 w-3" />
              {selectedComponent.rotation || 0}°
            </button>
          )}
        </div>

        {!selectedComponent ? (
          <div className="rounded-2xl border border-dashed border-[var(--border-strong)] p-4 text-center text-xs text-[var(--text-muted)]">
            Select any component on the canvas to inspect/edit values, toggle switches, rotate, or view ratings.
          </div>
        ) : (
          <div className="space-y-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-3 text-xs">
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-[var(--text-secondary)]">
                Label ({cat?.name || selectedComponent.type})
              </label>
              <input
                type="text"
                value={selectedComponent.label}
                onChange={(e) =>
                  onChangeComponent({ ...selectedComponent, label: e.target.value })
                }
                className="pearl-input w-full px-2.5 py-1.5 font-mono text-xs"
              />
            </div>

            {paramKeys.map((key) => {
              const rawVal =
                selectedComponent.params[key] !== undefined
                  ? selectedComponent.params[key]
                  : cat?.default_params[key];

              if (typeof rawVal === "boolean") {
                return (
                  <label
                    key={key}
                    className="flex cursor-pointer items-center justify-between rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] px-2.5 py-2"
                  >
                    <span className="font-mono text-[11px] text-[var(--text-primary)]">{key}</span>
                    <input
                      type="checkbox"
                      checked={rawVal}
                      onChange={(e) => updateParam(key, e.target.checked)}
                      className="h-4 w-4 accent-[#49A995]"
                    />
                  </label>
                );
              }

              if (typeof rawVal === "number") {
                return (
                  <div key={key}>
                    <label className="mb-1 block font-mono text-[10px] text-[var(--text-secondary)]">
                      {key}
                    </label>
                    <input
                      type="number"
                      step="any"
                      value={rawVal}
                      onChange={(e) => {
                        const parsed = parseFloat(e.target.value);
                        if (!Number.isNaN(parsed)) updateParam(key, parsed);
                      }}
                      className="pearl-input w-full px-2.5 py-1.5 font-mono text-xs"
                    />
                  </div>
                );
              }

              return (
                <div key={key}>
                  <label className="mb-1 block font-mono text-[10px] text-[var(--text-secondary)]">
                    {key}
                  </label>
                  <input
                    type="text"
                    value={String(rawVal ?? "")}
                    onChange={(e) => updateParam(key, e.target.value)}
                    className="pearl-input w-full px-2.5 py-1.5 font-mono text-xs"
                  />
                </div>
              );
            })}

            {cat && (
              <div className="rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-2.5 text-[10px] text-[var(--text-secondary)]">
                <div className="flex items-center gap-1 font-semibold text-sky-700 dark:text-[#B8E8F2]">
                  <Info className="h-3 w-3" />
                  Solver Fidelity: {cat.support_level.replace(/_/g, " ")}
                </div>
                <p className="mt-1">{cat.model_notes}</p>
              </div>
            )}

            {telemetry && (
              <div className="space-y-1 rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-2.5 font-mono text-[11px]">
                <div className="font-semibold text-[#49A995]">
                  Live Telemetry ({telemetry.operating_region})
                </div>
                <div className="text-[var(--text-primary)]">Drop: {telemetry.voltage_drop_v} V</div>
                <div className="text-[var(--text-primary)]">Current: {telemetry.current_a} A</div>
                <div className="text-[var(--text-primary)]">Power: {telemetry.power_w} W</div>
                <div className="text-[10px] text-sky-700 dark:text-[#B8E8F2]">
                  Conv: {telemetry.conventional_current_dir}
                </div>
                <div className="text-[10px] text-emerald-700 dark:text-emerald-400">
                  Electron: {telemetry.electron_flow_dir}
                </div>
                {telemetry.overloaded && telemetry.limit_warning && (
                  <div className="mt-1 flex items-start gap-1 text-[#D77983]">
                    <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{telemetry.limit_warning}</span>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Live Instruments Readout Rack */}
      <div className="border-t border-[var(--border-glass)] pt-3">
        <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
          <Gauge className="h-3.5 w-3.5 text-[#83B8D1]" />
          Virtual Instrument Rack ({instruments.length})
        </div>

        {instruments.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-[var(--border-strong)] p-3 text-center text-[11px] text-[var(--text-muted)]">
            Add DMM, Voltmeter, Ammeter, Ohmmeter, Wattmeter, or Oscilloscope from Category H to read live values.
          </div>
        ) : (
          <div className="space-y-2">
            {instruments.map((ins) => (
              <div
                key={ins.instrument_id}
                className="rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-2.5 text-xs"
              >
                <div className="flex items-center justify-between text-[10px] text-[var(--text-secondary)]">
                  <span className="font-semibold text-[var(--text-primary)]">{ins.label}</span>
                  <span className="font-mono uppercase text-sky-700 dark:text-[#B8E8F2]">
                    {ins.instrument_type.replace(/_/g, " ")}
                  </span>
                </div>
                <div className="mt-1 flex items-baseline gap-1.5 font-mono text-lg font-bold text-[#49A995]">
                  <Activity className="h-3.5 w-3.5 text-[#49A995]" />
                  {ins.primary_value}
                  <span className="text-xs font-normal text-[var(--text-secondary)]">{ins.unit}</span>
                </div>
                {ins.oscilloscope_stats.length > 0 && (
                  <div className="mt-1.5 space-y-1 border-t border-[var(--border-glass)] pt-1.5 font-mono text-[10px] text-[var(--text-secondary)]">
                    {ins.oscilloscope_stats.map((st) => (
                      <div key={st.trace_name}>
                        <span className="text-sky-700 dark:text-[#B8E8F2]">{st.trace_name}:</span> Vpp={st.v_pp}V, Vrms={st.v_rms}V, f={st.frequency_hz}Hz
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
};
