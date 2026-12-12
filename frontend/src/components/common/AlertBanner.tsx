import React from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

interface AlertBannerProps {
  variant?: "error" | "success" | "info";
  title?: string;
  message: string;
  onDismiss?: () => void;
}

export const AlertBanner: React.FC<AlertBannerProps> = ({
  variant = "error",
  title,
  message,
  onDismiss,
}) => {
  const styles = {
    error:
      "border-[#D77983]/40 bg-[#D77983]/12 text-[#8F3740] dark:bg-[#D77983]/15 dark:text-[#F4B4BA]",
    success:
      "border-[#49A995]/40 bg-[#49A995]/12 text-[#236B5B] dark:bg-[#49A995]/15 dark:text-[#96DDD0]",
    info:
      "border-[#83B8D1]/45 bg-[#B8E8F2]/30 text-[#225E78] dark:bg-[#83B8D1]/15 dark:text-[#B8E8F2]",
  }[variant];

  const Icon =
    variant === "error"
      ? AlertCircle
      : variant === "success"
      ? CheckCircle2
      : Info;

  return (
    <div
      className={`glass-panel flex items-start gap-3 rounded-2xl border px-4 py-3 text-sm ${styles}`}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="flex-1">
        {title && <div className="font-semibold">{title}</div>}
        <div className="leading-relaxed">{message}</div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="rounded-lg p-1 opacity-70 transition hover:bg-black/5 hover:opacity-100 dark:hover:bg-white/10"
          aria-label="Dismiss"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
};
