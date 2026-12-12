import React from "react";

interface GlassCardProps {
  children: React.ReactNode;
  className?: string;
  strong?: boolean;
  sheen?: boolean;
}

export const GlassCard: React.FC<GlassCardProps> = ({
  children,
  className = "",
  strong = false,
  sheen = false,
}) => {
  return (
    <div
      className={`rounded-2xl transition-all duration-200 ${
        strong ? "glass-panel-strong" : "glass-panel"
      } ${sheen ? "iridescent-sheen" : ""} ${className}`}
    >
      {children}
    </div>
  );
};

interface StatusPillProps {
  tone?: "success" | "warning" | "error" | "info" | "neutral";
  children: React.ReactNode;
  className?: string;
}

export const StatusPill: React.FC<StatusPillProps> = ({
  tone = "neutral",
  children,
  className = "",
}) => {
  const styles = {
    success:
      "border-[#49A995]/30 bg-[#49A995]/12 text-[#2E7A6A] dark:text-[#7AD4C1]",
    warning:
      "border-[#D6A45C]/35 bg-[#EBDCC4]/45 text-[#8A6123] dark:bg-[#D6A45C]/15 dark:text-[#EBDCC4]",
    error:
      "border-[#D77983]/35 bg-[#D77983]/14 text-[#A0414B] dark:text-[#F0A4AC]",
    info:
      "border-[#83B8D1]/35 bg-[#B8E8F2]/35 text-[#2C6C86] dark:bg-[#B8E8F2]/15 dark:text-[#B8E8F2]",
    neutral:
      "border-[var(--border-glass)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]",
  }[tone];

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-tight ${styles} ${className}`}
    >
      {children}
    </span>
  );
};

/**
 * Refined translucent opal & frosted glass 3D abstract orbital prism sculpture
 * matching the Apple / Framer / Stripe iridescent pearl aesthetic without WebGL cost.
 */
export const IridescentHeroVisual: React.FC = () => {
  return (
    <div
      className="relative mx-auto flex h-[320px] w-full max-w-[380px] items-center justify-center sm:h-[380px] sm:max-w-[440px]"
      aria-hidden="true"
    >
      {/* Soft Pastel Halo Blooms */}
      <div className="pointer-events-none absolute -left-4 top-6 h-52 w-52 rounded-full bg-[#B8E8F2]/50 blur-3xl dark:bg-[#B8E8F2]/18" />
      <div className="pointer-events-none absolute -right-4 bottom-8 h-56 w-56 rounded-full bg-[#D5C9F5]/55 blur-3xl dark:bg-[#D5C9F5]/20" />
      <div className="pointer-events-none absolute left-1/4 top-1/3 h-40 w-40 rounded-full bg-[#F2D5E5]/50 blur-3xl dark:bg-[#F2D5E5]/15" />

      {/* Outer Tilted Frosted Torus & Translucent Opal Spheres */}
      <div className="animate-orb-slow relative h-72 w-72 sm:h-80 sm:w-80">
        <svg viewBox="0 0 360 360" className="h-full w-full drop-shadow-[0_24px_40px_rgba(120,138,175,0.22)]">
          <defs>
            <linearGradient id="opalRing" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.96" />
              <stop offset="28%" stopColor="#B8E8F2" stopOpacity="0.88" />
              <stop offset="58%" stopColor="#D5C9F5" stopOpacity="0.88" />
              <stop offset="82%" stopColor="#F2D5E5" stopOpacity="0.86" />
              <stop offset="100%" stopColor="#EBDCC4" stopOpacity="0.9" />
            </linearGradient>
            <radialGradient id="glassCore" cx="35%" cy="30%" r="70%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.98" />
              <stop offset="35%" stopColor="#C7E3EE" stopOpacity="0.72" />
              <stop offset="72%" stopColor="#E3D9F4" stopOpacity="0.68" />
              <stop offset="100%" stopColor="#F2D5E5" stopOpacity="0.58" />
            </radialGradient>
            <linearGradient id="glassFacet" x1="15%" y1="10%" x2="90%" y2="95%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.85" />
              <stop offset="50%" stopColor="#C8D5F2" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#EBDCC4" stopOpacity="0.65" />
            </linearGradient>
          </defs>

          {/* Back Frosted Orbital Arc */}
          <ellipse
            cx="180"
            cy="182"
            rx="132"
            ry="58"
            transform="rotate(-24 180 182)"
            fill="none"
            stroke="url(#opalRing)"
            strokeWidth="22"
            strokeLinecap="round"
            opacity="0.72"
          />

          {/* Central Luminous Opal Sphere */}
          <circle cx="180" cy="180" r="88" fill="url(#glassCore)" stroke="#FFFFFF" strokeOpacity="0.85" strokeWidth="1.5" />

          {/* Internal Specular Gloss Highlight */}
          <ellipse
            cx="148"
            cy="138"
            rx="38"
            ry="20"
            transform="rotate(-28 148 138)"
            fill="#FFFFFF"
            opacity="0.65"
          />

          {/* Glass Logic Prism Ring Accent */}
          <ellipse
            cx="180"
            cy="180"
            rx="116"
            ry="44"
            transform="rotate(28 180 180)"
            fill="none"
            stroke="url(#glassFacet)"
            strokeWidth="12"
            opacity="0.9"
          />

          {/* Orbiting Iridescent Satellite Nodes */}
          <circle cx="72" cy="134" r="14" fill="#B8E8F2" stroke="#FFFFFF" strokeWidth="2" opacity="0.92" />
          <circle cx="282" cy="228" r="18" fill="#D5C9F5" stroke="#FFFFFF" strokeWidth="2" opacity="0.9" />
          <circle cx="264" cy="96" r="10" fill="#EBDCC4" stroke="#FFFFFF" strokeWidth="1.5" opacity="0.92" />
        </svg>

        {/* Floating Frosted Glass Micro-Readout Badges */}
        <div className="glass-panel-strong absolute -left-2 bottom-10 rounded-2xl px-3.5 py-2 text-[11px] font-medium shadow-glass">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-[#49A995]" />
            <span className="text-[var(--text-primary)]">MNA &amp; Logic Verified</span>
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[var(--text-secondary)]">
            101 EEE Models • 7 Gates
          </div>
        </div>

        <div className="glass-panel-strong absolute -right-2 top-8 rounded-2xl px-3.5 py-2 text-[11px] font-medium shadow-glass">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-[#83B8D1]" />
            <span className="text-[var(--text-primary)]">Nova AI Voice Ready</span>
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[var(--text-secondary)]">
            Autonomous Synthesis
          </div>
        </div>
      </div>
    </div>
  );
};
