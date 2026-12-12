import React, { useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  Cpu,
  FlaskConical,
  GraduationCap,
  History,
  LayoutGrid,
  LogOut,
  Menu,
  Moon,
  Search,
  Sparkles,
  Sun,
  User,
  X,
} from "lucide-react";
import { useAgent } from "../../context/AgentContext";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";
import { FloatingAgentWidget } from "../agent/FloatingAgentWidget";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Circuits", icon: LayoutGrid },
  { to: "/designer", label: "Logic Designer", icon: Cpu },
  { to: "/eee-lab", label: "EEE Virtual Lab", icon: FlaskConical },
  { to: "/eee-learning", label: "EEE Learning", icon: GraduationCap },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/history", label: "History & PDFs", icon: History },
  { to: "/agent-settings", label: "AI Agent", icon: Sparkles },
  { to: "/profile", label: "Profile", icon: User },
];

export const AppShell: React.FC<{
  title?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}> = ({ title, actions, children }) => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { registerUIHandlers, settings, status, openPanel } = useAgent();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [quickQuery, setQuickQuery] = useState("");

  useEffect(() => {
    return registerUIHandlers("shell", {
      setMobileDrawerOpen: setMobileOpen,
    });
  }, [registerUIHandlers]);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const handleQuickSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = quickQuery.trim();
    if (!q) {
      navigate("/dashboard");
      return;
    }
    navigate(`/dashboard?search=${encodeURIComponent(q)}`);
    setQuickQuery("");
  };

  const navLinkClass = (isActive: boolean) =>
    `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-[13px] font-medium transition-all duration-150 ${
      isActive
        ? "bg-gradient-to-r from-[#B8E8F2]/50 via-[#D5C9F5]/45 to-[#F2D5E5]/35 text-[#20252B] shadow-sm ring-1 ring-[#C7E3EE]/70 dark:from-[#B8E8F2]/18 dark:via-[#D5C9F5]/16 dark:to-[#F2D5E5]/12 dark:text-white dark:ring-white/15"
        : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text-primary)]"
    }`;

  return (
    <div className="iridescent-backdrop flex min-h-screen text-[var(--text-primary)]">
      {/* Desktop Frosted Glass Sidebar */}
      <aside className="hidden w-64 shrink-0 p-4 pr-0 lg:flex">
        <div className="glass-panel-strong flex w-full flex-col rounded-3xl overflow-hidden">
          <div className="flex h-16 items-center gap-3 border-b border-[var(--border-glass)] px-5">
            <Link to="/dashboard" className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-[#20252B] shadow-sm">
                <Activity className="h-4 w-4" />
              </div>
              <div>
                <div className="text-sm font-bold tracking-tight text-[var(--text-primary)]">
                  The Logic Detective
                </div>
                <div className="text-[10px] font-semibold uppercase tracking-widest text-[var(--text-secondary)]">
                  Iridescent EDA
                </div>
              </div>
            </Link>
          </div>

          <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) => navLinkClass(isActive)}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>

          <div className="border-t border-[var(--border-glass)] p-3.5">
            <Link
              to="/profile"
              className="mb-2.5 flex items-center gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-2.5 transition hover:border-[#C7E3EE]"
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#B8E8F2] to-[#D5C9F5] text-xs font-bold uppercase text-[#20252B]">
                {user?.username.slice(0, 2) || "LD"}
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-semibold text-[var(--text-primary)]">
                  {user?.full_name || user?.username}
                </div>
                <div className="truncate text-[11px] text-[var(--text-secondary)]">
                  {user?.email}
                </div>
              </div>
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass)] px-3 py-2 text-xs font-medium text-[var(--text-secondary)] transition hover:border-[#D77983]/50 hover:bg-[#D77983]/10 hover:text-[#B44956] dark:hover:text-[#F4B4BA]"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </aside>

      {/* Adaptive Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#20252B]/25 backdrop-blur-sm dark:bg-black/60"
            onClick={() => setMobileOpen(false)}
          />
          <div className="glass-panel-strong relative z-10 flex w-72 flex-col rounded-r-3xl p-4">
            <div className="mb-4 flex items-center justify-between border-b border-[var(--border-glass)] pb-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-[#20252B]">
                  <Activity className="h-4 w-4" />
                </div>
                <span className="text-sm font-bold text-[var(--text-primary)]">
                  The Logic Detective
                </span>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded-xl p-1.5 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
                aria-label="Close navigation drawer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 overflow-y-auto">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) => navLinkClass(isActive)}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </NavLink>
                );
              })}
            </nav>
            <button
              type="button"
              onClick={handleLogout}
              className="btn-pearl-secondary mt-4 flex items-center justify-center gap-2 px-3 py-2.5 text-xs font-medium text-[var(--text-secondary)]"
            >
              <LogOut className="h-4 w-4" />
              Sign Out
            </button>
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 px-4 pt-4 sm:px-6">
          <div className="glass-panel-strong flex h-16 items-center justify-between gap-3 rounded-2xl px-4 sm:px-5">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="btn-pearl-secondary p-2 lg:hidden"
                aria-label="Open menu"
              >
                <Menu className="h-4 w-4" />
              </button>
              <h1 className="truncate text-base font-bold tracking-tight text-[var(--text-primary)] sm:text-lg">
                {title || "Workspace"}
              </h1>
            </div>

            <div className="flex items-center gap-2">
              <form
                onSubmit={handleQuickSearch}
                className="relative hidden md:block"
              >
                <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
                <input
                  type="text"
                  value={quickQuery}
                  onChange={(e) => setQuickQuery(e.target.value)}
                  placeholder="Search circuits..."
                  className="pearl-input h-9 w-44 pl-8 pr-3 text-xs lg:w-56"
                />
              </form>

              {actions}

              <div className="relative">
                <button
                  type="button"
                  onClick={() => setNotifOpen((o) => !o)}
                  title="System & AI status"
                  className="btn-pearl-secondary relative p-2"
                  aria-label="Notifications"
                >
                  <Bell className="h-4 w-4 text-[var(--text-secondary)]" />
                  <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[#49A995]" />
                </button>
                {notifOpen && (
                  <div className="glass-panel-strong absolute right-0 mt-2 w-72 rounded-2xl p-4 text-xs shadow-glass-hover">
                    <div className="mb-1.5 flex items-center justify-between font-semibold text-[var(--text-primary)]">
                      <span>Platform Status</span>
                      <button
                        type="button"
                        onClick={() => setNotifOpen(false)}
                        className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <p className="text-[var(--text-secondary)] leading-relaxed">
                      AI Agent ({settings?.agent_name || "Nova"}):{" "}
                      {status?.configuration_message || "Ready"}
                    </p>
                    <button
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        openPanel();
                      }}
                      className="mt-2.5 w-full rounded-xl bg-gradient-to-r from-[#B8E8F2]/55 to-[#D5C9F5]/55 py-1.5 font-semibold text-[#20252B] transition hover:brightness-105 dark:text-white"
                    >
                      Open {settings?.agent_name || "Nova"} Assistant
                    </button>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={toggleTheme}
                title={`Switch to ${theme === "dark" ? "light pearl" : "charcoal dark"} theme`}
                className="btn-pearl-secondary p-2"
                aria-label="Toggle theme"
              >
                {theme === "dark" ? (
                  <Sun className="h-4 w-4 text-[#EBDCC4]" />
                ) : (
                  <Moon className="h-4 w-4 text-[#343A40]" />
                )}
              </button>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>

      <FloatingAgentWidget />
    </div>
  );
};
