import React from "react";

interface MetricCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: React.ReactNode;
  accent?: "cyan" | "emerald" | "amber" | "violet" | "rose";
}

export const MetricCard: React.FC<MetricCardProps> = ({
  label,
  value,
  sublabel,
  icon,
  accent = "cyan",
}) => {
  const accentRing = {
    cyan: "border-[#B8E8F2]/60 bg-[#B8E8F2]/30 text-[#2C728D] dark:border-[#B8E8F2]/25 dark:bg-[#B8E8F2]/12 dark:text-[#B8E8F2]",
    emerald:
      "border-[#49A995]/35 bg-[#49A995]/15 text-[#2F8573] dark:border-[#49A995]/25 dark:bg-[#49A995]/15 dark:text-[#7AD4C1]",
    amber:
      "border-[#EBDCC4]/80 bg-[#EBDCC4]/45 text-[#8A6222] dark:border-[#D6A45C]/30 dark:bg-[#D6A45C]/15 dark:text-[#EBDCC4]",
    violet:
      "border-[#D5C9F5]/70 bg-[#D5C9F5]/35 text-[#5E4899] dark:border-[#D5C9F5]/25 dark:bg-[#D5C9F5]/14 dark:text-[#D5C9F5]",
    rose:
      "border-[#F2D5E5]/80 bg-[#F2D5E5]/45 text-[#9C4450] dark:border-[#D77983]/30 dark:bg-[#D77983]/15 dark:text-[#F0A4AC]",
  }[accent];

  return (
    <div className="glass-panel rounded-2xl p-5 transition duration-200 hover:-translate-y-0.5 hover:shadow-glass-hover">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            {label}
          </p>
          <p className="mt-2 font-mono text-2xl font-bold tracking-tight text-[var(--text-primary)]">
            {value}
          </p>
          {sublabel && (
            <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
              {sublabel}
            </p>
          )}
        </div>
        {icon && (
          <div className={`shrink-0 rounded-2xl border p-2.5 ${accentRing}`}>
            {icon}
          </div>
        )}
      </div>
    </div>
  );
};
