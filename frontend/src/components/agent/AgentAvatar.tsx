import React from "react";
import { Sparkles } from "lucide-react";
import { AgentVisualState } from "../../types/api";

interface AgentAvatarProps {
  state: AgentVisualState;
  size?: "sm" | "md" | "lg";
}

const STATE_STYLES: Record<
  AgentVisualState,
  { ring: string; core: string; glow: string; anim: string }
> = {
  idle: {
    ring: "border-[#C7E3EE] dark:border-[#B8E8F2]/40",
    core: "bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-[#20252B]",
    glow: "shadow-[0_4px_18px_rgba(131,184,209,0.35)]",
    anim: "",
  },
  listening: {
    ring: "border-[#49A995]",
    core: "bg-gradient-to-br from-[#B8E8F2] to-[#96DDD0] text-[#1A4D43]",
    glow: "shadow-[0_0_22px_rgba(73,169,149,0.45)]",
    anim: "animate-pulse",
  },
  processing: {
    ring: "border-[#9E84E0] border-dashed",
    core: "bg-gradient-to-br from-[#D5C9F5] via-[#C8D5F2] to-[#F2D5E5] text-[#20252B]",
    glow: "shadow-[0_0_20px_rgba(213,201,245,0.65)]",
    anim: "animate-spin",
  },
  executing: {
    ring: "border-[#D6A45C] border-dotted",
    core: "bg-gradient-to-br from-[#EBDCC4] via-[#F2D5E5] to-[#C7E3EE] text-[#20252B]",
    glow: "shadow-[0_0_20px_rgba(235,220,196,0.7)]",
    anim: "animate-spin",
  },
  speaking: {
    ring: "border-[#83B8D1]",
    core: "bg-gradient-to-br from-[#B8E8F2] via-[#C8D5F2] to-[#D5C9F5] text-[#20252B]",
    glow: "shadow-[0_0_24px_rgba(184,232,242,0.7)]",
    anim: "animate-pulse",
  },
  completed: {
    ring: "border-[#49A995]",
    core: "bg-gradient-to-br from-[#C7E3EE] to-[#AEE0D4] text-[#1A4D43]",
    glow: "shadow-[0_4px_18px_rgba(73,169,149,0.35)]",
    anim: "",
  },
  error: {
    ring: "border-[#D77983]",
    core: "bg-gradient-to-br from-[#F2D5E5] to-[#E9A6AD] text-[#6B1F27]",
    glow: "shadow-[0_0_20px_rgba(215,121,131,0.45)]",
    anim: "",
  },
};

export const AgentAvatar: React.FC<AgentAvatarProps> = ({
  state,
  size = "md",
}) => {
  const s = STATE_STYLES[state];
  const dims =
    size === "sm"
      ? "h-8 w-8"
      : size === "lg"
      ? "h-12 w-12"
      : "h-10 w-10";
  const iconDim =
    size === "sm" ? "h-4 w-4" : size === "lg" ? "h-5 w-5" : "h-4 w-4";

  return (
    <div
      className={`relative flex shrink-0 items-center justify-center rounded-full ${dims} ${s.glow}`}
    >
      <div
        className={`absolute inset-0 rounded-full border-2 ${s.ring} ${s.anim}`}
      />
      {(state === "listening" || state === "speaking") && (
        <div
          className={`absolute -inset-1 animate-ping rounded-full border opacity-30 ${s.ring}`}
        />
      )}
      <div
        className={`relative flex h-full w-full items-center justify-center rounded-full ring-1 ring-white/70 ${s.core}`}
      >
        <Sparkles className={iconDim} />
      </div>
    </div>
  );
};
