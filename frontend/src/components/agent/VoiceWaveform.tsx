import React, { useEffect, useState } from "react";
import { AgentVisualState } from "../../types/api";

interface VoiceWaveformProps {
  state: AgentVisualState;
  audioLevel: number;
  wakeListening: boolean;
}

const BAR_WEIGHTS = [0.35, 0.65, 0.9, 0.5, 1.0, 0.75, 0.85, 0.45, 0.95, 0.6, 0.7, 0.4];

export const VoiceWaveform: React.FC<VoiceWaveformProps> = ({
  state,
  audioLevel,
  wakeListening,
}) => {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const active =
      state === "listening" ||
      state === "speaking" ||
      state === "processing" ||
      state === "executing" ||
      wakeListening;
    if (!active) return;
    const id = window.setInterval(() => {
      setTick((t) => (t + 1) % 60);
    }, 90);
    return () => window.clearInterval(id);
  }, [state, wakeListening]);

  const barColor =
    state === "listening"
      ? "bg-[#49A995]"
      : state === "speaking"
      ? "bg-[#83B8D1]"
      : state === "processing"
      ? "bg-[#9E84E0]"
      : state === "executing"
      ? "bg-[#D6A45C]"
      : state === "error"
      ? "bg-[#D77983]"
      : wakeListening
      ? "bg-[#83B8D1]/80"
      : "bg-[#A0A8B2]/50";

  return (
    <div
      className="flex h-6 items-center justify-center gap-0.5 px-1"
      aria-label="Voice activity waveform"
    >
      {BAR_WEIGHTS.map((weight, idx) => {
        let heightPct = 18;
        if (state === "listening") {
          const dynamicWave = Math.abs(Math.sin((tick + idx * 1.4) * 0.45));
          const levelBoost = Math.max(0.2, audioLevel * 1.25);
          heightPct = Math.min(100, Math.round(22 + 78 * weight * dynamicWave * levelBoost));
        } else if (state === "speaking") {
          const wave = Math.abs(Math.sin((tick + idx * 1.1) * 0.55));
          heightPct = Math.round(24 + 72 * weight * wave);
        } else if (state === "processing" || state === "executing") {
          const pulse = Math.abs(Math.sin(tick * 0.35 + idx * 0.5));
          heightPct = Math.round(22 + 48 * pulse);
        } else if (wakeListening) {
          const ripple = Math.abs(Math.sin(tick * 0.2 + idx * 0.6));
          heightPct = Math.round(16 + 24 * ripple);
        }

        return (
          <span
            key={idx}
            className={`w-1 rounded-full transition-all duration-75 ${barColor}`}
            style={{ height: `${heightPct}%` }}
          />
        );
      })}
    </div>
  );
};
