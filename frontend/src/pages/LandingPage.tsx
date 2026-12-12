import React from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bot,
  Bug,
  Cpu,
  FileText,
  FlaskConical,
  GitCompare,
  GraduationCap,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
} from "lucide-react";
import { FloatingAgentWidget } from "../components/agent/FloatingAgentWidget";
import { IridescentHeroVisual } from "../components/common/DesignSystem";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

const FEATURES = [
  {
    icon: FlaskConical,
    accent: "from-[#B8E8F2]/60 to-[#C7E3EE]/60",
    title: "EEE Virtual Laboratory & SPICE MNA",
    desc: "Simulate resistors, capacitors, inductors, diodes, Zeners, BJTs, MOSFETs, op-amps, 555 timers, Buck/Boost converters, induction motors & virtual oscilloscopes.",
  },
  {
    icon: Cpu,
    accent: "from-[#D5C9F5]/60 to-[#E3D9F4]/60",
    title: "Visual Digital Logic Netlist Designer",
    desc: "Build combinational circuits with AND, OR, NOT, NAND, NOR, XOR, and XNOR gates, editable pins, zoom/pan, and live wire signal tracing.",
  },
  {
    icon: ShieldCheck,
    accent: "from-[#C8D5F2]/60 to-[#B8E8F2]/60",
    title: "Automated Verification & Truth Tables",
    desc: "Generate exhaustive 2^N truth tables with NumPy and verify circuits against Boolean formulas, truth rows, or golden reference netlists.",
  },
  {
    icon: Bug,
    accent: "from-[#F2D5E5]/60 to-[#D5C9F5]/60",
    title: "ATPG & Fault Coverage Analysis",
    desc: "Inject Stuck-at-0/1, gate mutation, and bridging faults. Generate SAT-based ATPG vectors and compact redundant patterns via set cover.",
  },
  {
    icon: GitCompare,
    accent: "from-[#EBDCC4]/65 to-[#F2D5E5]/55",
    title: "SymPy Simplification & SAT Equivalence",
    desc: "Minimize Boolean expressions into DNF/CNF forms, synthesize optimized netlists, and formally prove equivalence with counterexamples.",
  },
  {
    icon: BarChart3,
    accent: "from-[#C7E3EE]/60 to-[#EBDCC4]/55",
    title: "AC Bode, Transient & Critical Timing",
    desc: "Inspect Bode magnitude/phase plots, -3 dB cutoffs, FFT THD, logic depth, fan-out loads, and estimated critical-path delay.",
  },
  {
    icon: FileText,
    accent: "from-[#D5C9F5]/60 to-[#B8E8F2]/60",
    title: "Audit-Ready ReportLab PDF Reports",
    desc: "Export structured verification & electrical engineering PDF reports containing truth tables, DC/AC summaries, SPICE decks, and proofs.",
  },
  {
    icon: GraduationCap,
    accent: "from-[#F2D5E5]/55 to-[#EBDCC4]/60",
    title: "11-Subject Guided Learning Lab",
    desc: "Explore structured Beginner to Advanced experiments with theory, equations, expected targets, and one-click loading into the simulator.",
  },
  {
    icon: Bot,
    accent: "from-[#B8E8F2]/65 to-[#D5C9F5]/65",
    title: "Autonomous AI Voice Agent (Nova)",
    desc: "Activate Nova with your customizable wake name, voice, speed & language to synthesize circuits, run verifications, diagnose faults, and export PDFs.",
  },
];

export const LandingPage: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="iridescent-backdrop min-h-screen text-[var(--text-primary)]">
      {/* Floating Minimal Navbar */}
      <header className="sticky top-0 z-30 px-4 pt-4 sm:px-6">
        <div className="glass-panel-strong mx-auto flex h-16 max-w-7xl items-center justify-between rounded-2xl px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-[#20252B] shadow-sm">
              <Activity className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-bold tracking-tight text-[var(--text-primary)] sm:text-base">
                The Logic Detective
              </span>
              <span className="ml-2 hidden rounded-full border border-[var(--border-glass)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)] sm:inline-block">
                EEE &amp; Digital Suite
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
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

            {isAuthenticated ? (
              <>
                <Link
                  to="/dashboard"
                  className="btn-pearl-secondary hidden px-3.5 py-2 text-xs font-semibold sm:inline-flex"
                >
                  Dashboard
                </Link>
                <Link
                  to="/eee-lab"
                  className="btn-pearl-primary inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold sm:text-sm"
                >
                  Open EEE Lab
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  className="btn-pearl-secondary px-3.5 py-2 text-xs font-semibold sm:text-sm"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="btn-pearl-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold sm:text-sm"
                >
                  Get Started
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Spacious Iridescent Pearl Hero Container */}
      <section className="mx-auto max-w-7xl px-4 pt-8 sm:px-6 lg:pt-12">
        <div className="glass-panel iridescent-sheen relative overflow-hidden rounded-3xl p-8 sm:p-12 lg:p-16">
          <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <div className="inline-flex items-center gap-2 rounded-full border border-white/60 bg-white/75 px-3.5 py-1.5 text-[11px] font-semibold uppercase tracking-widest text-[#343A40] shadow-sm backdrop-blur-md dark:border-white/10 dark:bg-white/10 dark:text-[#B8E8F2]">
                <Sparkles className="h-3.5 w-3.5 text-[#7B61B8] dark:text-[#D5C9F5]" />
                AI-Powered Software Simulation Platform
              </div>

              <h1 className="mt-6 text-3xl font-bold tracking-tight text-[var(--text-primary)] sm:text-5xl sm:leading-[1.12]">
                Intelligent Circuit Verification &amp;{" "}
                <span className="bg-gradient-to-r from-[#2D7A96] via-[#6F5BB5] to-[#B05C84] bg-clip-text text-transparent dark:from-[#B8E8F2] dark:via-[#D5C9F5] dark:to-[#F2D5E5]">
                  EEE Virtual Lab
                </span>
              </h1>

              <p className="mt-5 max-w-2xl text-base leading-relaxed text-[var(--text-secondary)] sm:text-lg">
                Design combinational digital networks and analog/power circuits visually, solve real MNA &amp; Boolean equations, inspect Bode plots and fault coverage, and command your customizable AI voice assistant hands-free.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3.5">
                <Link
                  to={isAuthenticated ? "/eee-lab" : "/register"}
                  className="btn-pearl-primary inline-flex items-center gap-2 px-6 py-3 text-sm font-semibold"
                >
                  {isAuthenticated
                    ? "Launch EEE Virtual Lab"
                    : "Create Engineer Account"}
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to={isAuthenticated ? "/designer" : "/login"}
                  className="btn-pearl-secondary inline-flex items-center gap-2 px-6 py-3 text-sm font-semibold"
                >
                  {isAuthenticated ? "Digital Logic Designer" : "Sign In"}
                </Link>
              </div>
            </div>

            <div className="lg:col-span-5">
              <IridescentHeroVisual />
            </div>
          </div>
        </div>
      </section>

      {/* Capabilities Grid */}
      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:py-20">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-widest text-[var(--text-secondary)]">
              Unified Engineering Architecture
            </p>
            <h2 className="mt-1.5 text-2xl font-bold tracking-tight text-[var(--text-primary)] sm:text-3xl">
              Built for Modern Digital &amp; Electrical Workflows
            </h2>
          </div>
          <p className="max-w-md text-xs leading-relaxed text-[var(--text-secondary)] sm:text-sm">
            Powered by FastAPI, NumPy MNA &amp; Newton-Raphson solvers, SymPy SAT simplification, ReportLab PDFs, React Flow, and Ollama/Gemini tool automation.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feat) => {
            const Icon = feat.icon;
            return (
              <div
                key={feat.title}
                className="glass-panel rounded-2xl p-6 transition duration-200 hover:-translate-y-0.5 hover:shadow-glass-hover"
              >
                <div
                  className={`flex h-11 w-11 items-center justify-center rounded-2xl border border-white/70 bg-gradient-to-br ${feat.accent} text-[#20252B] shadow-sm dark:border-white/10 dark:text-white`}
                >
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-base font-semibold tracking-tight text-[var(--text-primary)]">
                  {feat.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
                  {feat.desc}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      {isAuthenticated && <FloatingAgentWidget />}
    </div>
  );
};
