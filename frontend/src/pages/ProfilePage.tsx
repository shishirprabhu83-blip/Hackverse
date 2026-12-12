import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Mail, ShieldCheck, Sparkles, User as UserIcon } from "lucide-react";
import { analysisApi } from "../api/analysis";
import { extractApiErrorMessage } from "../api/client";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { useAgent } from "../context/AgentContext";
import { useAuth } from "../context/AuthContext";
import { AnalyticsOverviewResponse } from "../types/api";

export const ProfilePage: React.FC = () => {
  const { user, refreshProfile } = useAuth();
  const { settings: agentSettings } = useAgent();
  const [overview, setOverview] = useState<AnalyticsOverviewResponse | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        await refreshProfile();
        const ov = await analysisApi.overview();
        setOverview(ov);
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [refreshProfile]);

  return (
    <AppShell title="Engineer Profile">
      {loading && !user ? (
        <LoadingSpinner label="Loading profile..." />
      ) : (
        <div className="mx-auto max-w-3xl space-y-6">
          {error && (
            <AlertBanner
              variant="error"
              message={error}
              onDismiss={() => setError(null)}
            />
          )}

          <div className="glass-panel iridescent-sheen rounded-3xl p-6 sm:p-7">
            <div className="flex flex-wrap items-center gap-4">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-xl font-bold uppercase text-[#20252B] shadow-sm">
                {user?.username.slice(0, 2) || "LD"}
              </div>
              <div>
                <h2 className="text-xl font-bold tracking-tight text-[var(--text-primary)]">
                  {user?.full_name || user?.username}
                </h2>
                <p className="font-mono text-xs text-[#2C7A94] dark:text-[#B8E8F2]">
                  @{user?.username}
                </p>
              </div>
            </div>

            <div className="mt-6 grid grid-cols-1 gap-3.5 border-t border-[var(--border-glass)] pt-5 sm:grid-cols-2">
              <div className="flex items-center gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-3.5">
                <Mail className="h-4 w-4 text-[#2C7A94] dark:text-[#B8E8F2]" />
                <div>
                  <div className="text-[11px] text-[var(--text-muted)]">Email</div>
                  <div className="text-sm font-medium text-[var(--text-primary)]">
                    {user?.email}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-3.5">
                <ShieldCheck className="h-4 w-4 text-[#49A995]" />
                <div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    Account Status
                  </div>
                  <div className="text-sm font-medium text-[#2E7A6A] dark:text-[#7AD4C1]">
                    {user?.is_active ? "Active (JWT Verified)" : "Disabled"}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-3.5">
                <UserIcon className="h-4 w-4 text-[#6B53A6] dark:text-[#D5C9F5]" />
                <div className="min-w-0">
                  <div className="text-[11px] text-[var(--text-muted)]">
                    User ID
                  </div>
                  <div className="truncate font-mono text-xs text-[var(--text-primary)]">
                    {user?.id}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-3.5">
                <ShieldCheck className="h-4 w-4 text-[#D6A45C]" />
                <div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    Member Since
                  </div>
                  <div className="text-sm font-medium text-[var(--text-primary)]">
                    {user?.created_at
                      ? new Date(user.created_at).toLocaleDateString()
                      : "—"}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {overview && (
            <div className="glass-panel rounded-2xl p-6">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Verification Activity Summary
              </h3>
              <div className="mt-4 grid grid-cols-2 gap-4 font-mono sm:grid-cols-4">
                <div>
                  <div className="text-xs text-[var(--text-muted)]">Circuits</div>
                  <div className="text-xl font-bold text-[var(--text-primary)]">
                    {overview.total_circuits}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-[var(--text-muted)]">Runs</div>
                  <div className="text-xl font-bold text-[#2C7A94] dark:text-[#B8E8F2]">
                    {overview.total_verification_runs}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-[var(--text-muted)]">Pass Rate</div>
                  <div className="text-xl font-bold text-[#2F8573] dark:text-[#7AD4C1]">
                    {overview.verification_pass_rate_pct}%
                  </div>
                </div>
                <div>
                  <div className="text-xs text-[var(--text-muted)]">
                    Avg Coverage
                  </div>
                  <div className="text-xl font-bold text-[#6B53A6] dark:text-[#D5C9F5]">
                    {overview.average_fault_coverage_pct}%
                  </div>
                </div>
              </div>
            </div>
          )}

          <div className="glass-panel flex flex-wrap items-center justify-between gap-4 rounded-2xl p-6">
            <div className="flex items-center gap-3.5">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-[#20252B] shadow-sm">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-[var(--text-primary)]">
                  AI Voice Agent ({agentSettings?.agent_name || "Nova"})
                </h3>
                <p className="text-xs text-[var(--text-secondary)]">
                  {agentSettings
                    ? `${agentSettings.personality} persona • ${agentSettings.language} • ${agentSettings.speaking_speed.toFixed(2)}x speed • ${
                        agentSettings.wake_word_enabled
                          ? `Wake word "Hey ${agentSettings.agent_name}"`
                          : "Wake word off"
                      }`
                    : "Customize name, voice, language, personality, wake-word activation, memory, and audit logs."}
                </p>
              </div>
            </div>
            <Link
              to="/agent-settings"
              className="btn-pearl-primary px-4 py-2 text-xs font-semibold"
            >
              Configure {agentSettings?.agent_name || "Nova"}
            </Link>
          </div>
        </div>
      )}
    </AppShell>
  );
};
