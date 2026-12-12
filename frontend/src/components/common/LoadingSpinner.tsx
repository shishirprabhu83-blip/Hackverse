import React from "react";
import { Loader2 } from "lucide-react";

interface LoadingSpinnerProps {
  label?: string;
  fullScreen?: boolean;
}

export const LoadingSpinner: React.FC<LoadingSpinnerProps> = ({
  label = "Loading...",
  fullScreen = false,
}) => {
  const content = (
    <div className="glass-panel flex flex-col items-center justify-center gap-3 rounded-2xl px-8 py-6 text-[var(--text-secondary)]">
      <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-[#B8E8F2]/50 via-[#D5C9F5]/50 to-[#F2D5E5]/50">
        <Loader2 className="h-5 w-5 animate-spin text-[#343A40] dark:text-[#B8E8F2]" />
      </div>
      <span className="text-xs font-medium tracking-wide text-[var(--text-primary)]">
        {label}
      </span>
    </div>
  );

  if (fullScreen) {
    return (
      <div className="iridescent-backdrop flex min-h-screen items-center justify-center p-6">
        {content}
      </div>
    );
  }

  return <div className="flex items-center justify-center py-12">{content}</div>;
};
