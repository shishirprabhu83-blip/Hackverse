import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Ear,
  Loader2,
  Maximize2,
  MessageSquare,
  Mic,
  MicOff,
  Minimize2,
  Plus,
  Send,
  Settings,
  Sparkles,
  Square,
  VolumeX,
  X,
} from "lucide-react";
import { agentApi } from "../../api/agent";
import { extractApiErrorMessage } from "../../api/client";
import { useAgent } from "../../context/AgentContext";
import { AgentVisualState, AssistantChatTurn } from "../../types/api";
import { AgentAvatar } from "./AgentAvatar";
import { VoiceWaveform } from "./VoiceWaveform";

const STATE_BADGE: Record<
  AgentVisualState,
  { label: string; cls: string }
> = {
  idle: {
    label: "Idle",
    cls: "border-[var(--border-glass)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]",
  },
  listening: {
    label: "Listening",
    cls: "border-[#49A995]/40 bg-[#49A995]/15 text-[#2C7B6B] dark:text-[#7AD4C1]",
  },
  processing: {
    label: "Processing",
    cls: "border-[#D5C9F5] bg-[#D5C9F5]/35 text-[#5E4899] dark:border-[#D5C9F5]/30 dark:text-[#D5C9F5]",
  },
  executing: {
    label: "Executing",
    cls: "border-[#EBDCC4] bg-[#EBDCC4]/55 text-[#8A6123] dark:border-[#D6A45C]/30 dark:text-[#EBDCC4]",
  },
  speaking: {
    label: "Speaking",
    cls: "border-[#B8E8F2] bg-[#B8E8F2]/40 text-[#266982] dark:border-[#83B8D1]/30 dark:text-[#B8E8F2]",
  },
  completed: {
    label: "Completed",
    cls: "border-[#49A995]/40 bg-[#49A995]/15 text-[#2C7B6B] dark:text-[#7AD4C1]",
  },
  error: {
    label: "Error",
    cls: "border-[#D77983]/45 bg-[#D77983]/15 text-[#9B3B45] dark:text-[#F4B4BA]",
  },
};

export const FloatingAgentWidget: React.FC = () => {
  const location = useLocation();
  const {
    settings,
    status,
    visualState,
    statusDetail,
    panelOpen,
    panelMinimized,
    messages,
    steps,
    pendingConfirmations,
    errorMessage,
    interimTranscript,
    isListening,
    wakeListening,
    audioLevel,
    speechSupported,
    openPanel,
    closePanel,
    toggleMinimize,
    sendCommand,
    confirmPending,
    stopCurrentTask,
    interruptSpeech,
    startListening,
    stopListening,
    toggleWakeWordListener,
    startNewConversation,
    clearError,
  } = useAgent();

  const [inputText, setInputText] = useState("");
  const [panelMode, setPanelMode] = useState<"autonomous" | "chat">("autonomous");
  const [chatHistory, setChatHistory] = useState<
    Array<{
      id: string;
      role: "user" | "assistant";
      content: string;
      model?: string;
      created_at: string;
    }>
  >([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const scrollEndRef = useRef<HTMLDivElement | null>(null);

  const agentName = settings?.agent_name || "Nova";
  const badge = STATE_BADGE[visualState];
  const MAX_MESSAGE_CHARS = 2000;

  useEffect(() => {
    if (panelOpen && !panelMinimized) {
      scrollEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [
    messages.length,
    chatHistory.length,
    chatLoading,
    steps.length,
    pendingConfirmations.length,
    panelOpen,
    panelMinimized,
    panelMode,
  ]);

  const suggestedCommands = useMemo(() => {
    if (location.pathname.startsWith("/eee-lab")) {
      return [
        "Build an RC low-pass filter with a cutoff frequency of 1 kHz",
        "Create a full-wave bridge rectifier with a 12V AC input",
        "Calculate the current flowing through this circuit",
        "Explain why this circuit is not working",
      ];
    }
    if (location.pathname.startsWith("/designer")) {
      return [
        "Generate the truth table for this circuit",
        "Run fault simulation and download the PDF report",
        "Simulate this circuit and show live signals",
        "Simplify the Boolean logic and check timing",
      ];
    }
    if (location.pathname.startsWith("/history")) {
      return [
        "Show only failed verification runs",
        "Go to analytics overview",
        "Export a PDF report for my latest circuit",
      ];
    }
    return [
      "Build an RC low-pass filter with a cutoff frequency of 1 kHz",
      "Create a buck converter and analyze its output",
      "List my saved circuits sorted by gate count",
      "Open EEE Learning experiments",
    ];
  }, [location.pathname]);

  const sendChatMessage = async (rawMessage: string) => {
    const cleaned = rawMessage.trim();
    if (!cleaned) return;
    if (cleaned.length > MAX_MESSAGE_CHARS) {
      setChatError(`Message must be ${MAX_MESSAGE_CHARS} characters or fewer.`);
      return;
    }

    setChatError(null);
    const userEntry = {
      id: `chat-user-${Date.now()}`,
      role: "user" as const,
      content: cleaned,
      created_at: new Date().toISOString(),
    };
    const priorHistory: AssistantChatTurn[] = chatHistory
      .slice(-16)
      .map((m) => ({ role: m.role, content: m.content }));

    setChatHistory((prev) => [...prev, userEntry]);
    setInputText("");
    setChatLoading(true);
    try {
      const res = await agentApi.chatAssistant({
        message: cleaned,
        history: priorHistory,
        context: `Active route: ${location.pathname}`,
      });
      setChatHistory((prev) => [
        ...prev,
        {
          id: `chat-ai-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          model: res.model,
          created_at: res.created_at || new Date().toISOString(),
        },
      ]);
    } catch (err) {
      setChatError(extractApiErrorMessage(err));
    } finally {
      setChatLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim()) return;
    if (panelMode === "chat") {
      await sendChatMessage(inputText);
      return;
    }
    const text = inputText;
    setInputText("");
    await sendCommand(text, "text");
  };

  if (!panelOpen) {
    return (
      <div className="fixed bottom-4 right-4 z-40 flex items-center gap-2 sm:bottom-6 sm:right-6">
        {speechSupported && settings?.wake_word_enabled && (
          <button
            type="button"
            onClick={toggleWakeWordListener}
            title={
              wakeListening
                ? `Wake-word listening active ("Hey ${agentName}")`
                : `Enable passive "Hey ${agentName}" listener`
            }
            className={`glass-panel-strong hidden items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-medium transition sm:inline-flex ${
              wakeListening
                ? "border-[#49A995]/50 text-[#2C7B6B] dark:text-[#7AD4C1]"
                : "text-[var(--text-secondary)] hover:border-[#C7E3EE]"
            }`}
          >
            <Ear className="h-3.5 w-3.5" />
            {wakeListening ? `Listening: "Hey ${agentName}"` : `Say "Hey ${agentName}"`}
          </button>
        )}

        <button
          type="button"
          onClick={openPanel}
          aria-label={`Open ${agentName} AI Assistant`}
          className="glass-panel-strong iridescent-sheen group flex items-center gap-2.5 rounded-full py-2 pl-2 pr-4 text-left shadow-glass-hover transition hover:scale-[1.03]"
        >
          <AgentAvatar state={visualState} size="sm" />
          <div>
            <div className="flex items-center gap-1.5 text-xs font-bold text-[var(--text-primary)]">
              <span>{agentName}</span>
              <span className="rounded-full bg-white/70 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-[#343A40] dark:bg-white/15 dark:text-[#B8E8F2]">
                AI
              </span>
            </div>
            <div className="text-[10px] text-[var(--text-secondary)]">
              {visualState === "idle" ? "Voice & Engineering" : badge.label}
            </div>
          </div>
        </button>
      </div>
    );
  }

  if (panelMinimized) {
    return (
      <div className="glass-panel-strong fixed bottom-4 right-4 z-50 flex w-[min(92vw,350px)] items-center justify-between gap-2 rounded-2xl p-3 shadow-glass-hover sm:bottom-6 sm:right-6">
        <div className="flex min-w-0 items-center gap-2.5">
          <AgentAvatar state={visualState} size="sm" />
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="truncate text-sm font-bold text-[var(--text-primary)]">
                {agentName}
              </span>
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}
              >
                {badge.label}
              </span>
            </div>
            <div className="truncate text-[11px] text-[var(--text-secondary)]">
              {statusDetail}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          {speechSupported && (
            <button
              type="button"
              onClick={isListening ? stopListening : startListening}
              className={`rounded-xl p-1.5 transition ${
                isListening
                  ? "bg-[#49A995] text-white"
                  : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
              }`}
              title={isListening ? "Stop listening" : "Speak command"}
            >
              {isListening ? (
                <MicOff className="h-4 w-4" />
              ) : (
                <Mic className="h-4 w-4" />
              )}
            </button>
          )}
          <button
            type="button"
            onClick={toggleMinimize}
            className="rounded-xl p-1.5 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
            title="Expand panel"
          >
            <Maximize2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={closePanel}
            className="rounded-xl p-1.5 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
            title="Close panel"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>
    );
  }

  return (
    <section
      aria-label={`${agentName} AI Voice Assistant Panel`}
      className="glass-panel-strong fixed bottom-3 right-3 z-50 flex h-[min(84vh,660px)] w-[calc(100vw-1.5rem)] flex-col overflow-hidden rounded-3xl shadow-glass-hover sm:bottom-6 sm:right-6 sm:w-[435px]"
    >
      {/* Header */}
      <header className="iridescent-sheen flex items-center justify-between gap-2 border-b border-[var(--border-glass)] px-4 py-3.5">
        <div className="flex min-w-0 items-center gap-3">
          <AgentAvatar state={visualState} size="md" />
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="truncate text-sm font-bold text-[var(--text-primary)]">
                {agentName}
              </h2>
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}
              >
                {badge.label}
              </span>
            </div>
            <p className="truncate text-[11px] text-[var(--text-secondary)]">
              {statusDetail} • {settings?.language || "en-US"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => void startNewConversation()}
            title="New conversation"
            className="rounded-xl p-1.5 text-[var(--text-secondary)] transition hover:bg-white/50 dark:hover:bg-white/10"
          >
            <Plus className="h-4 w-4" />
          </button>
          <Link
            to="/agent-settings"
            title="AI Agent Settings"
            className="rounded-xl p-1.5 text-[var(--text-secondary)] transition hover:bg-white/50 dark:hover:bg-white/10"
          >
            <Settings className="h-4 w-4" />
          </Link>
          <button
            type="button"
            onClick={toggleMinimize}
            title="Minimize"
            className="rounded-xl p-1.5 text-[var(--text-secondary)] transition hover:bg-white/50 dark:hover:bg-white/10"
          >
            <Minimize2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={closePanel}
            title="Close"
            className="rounded-xl p-1.5 text-[var(--text-secondary)] transition hover:bg-[#D77983]/15 hover:text-[#B44956]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Mode Switcher: Autonomous Agent vs Direct Assistant Chat */}
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-glass)] bg-[var(--bg-subtle)]/65 px-4 py-2">
        <div className="inline-flex rounded-xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-0.5 text-[11px] font-semibold">
          <button
            type="button"
            onClick={() => setPanelMode("autonomous")}
            className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 transition ${
              panelMode === "autonomous"
                ? "bg-[#343A40] text-white dark:bg-[#B8E8F2] dark:text-[#161922]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            <Sparkles className="h-3 w-3" />
            Autonomous
          </button>
          <button
            type="button"
            onClick={() => setPanelMode("chat")}
            className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 transition ${
              panelMode === "chat"
                ? "bg-[#343A40] text-white dark:bg-[#B8E8F2] dark:text-[#161922]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            <MessageSquare className="h-3 w-3" />
            AI Chat
          </button>
        </div>
        <span className="font-mono text-[10px] text-[var(--text-muted)]">
          {panelMode === "chat"
            ? `${status?.model || "gemini"} • ${inputText.length}/${MAX_MESSAGE_CHARS}`
            : "Voice + Tools"}
        </span>
      </div>

      {/* Configuration / Availability Notices */}
      {settings && !settings.is_available && (
        <div className="border-b border-[#D6A45C]/30 bg-[#EBDCC4]/45 px-4 py-2 text-xs text-[#8A6123] dark:bg-[#D6A45C]/15 dark:text-[#EBDCC4]">
          {agentName} is currently paused.{" "}
          <Link to="/agent-settings" className="font-semibold underline">
            Enable availability
          </Link>{" "}
          to resume commands.
        </div>
      )}

      {status && !status.is_configured && (
        <div className="border-b border-[#D6A45C]/30 bg-[#EBDCC4]/45 px-4 py-2 text-[11px] text-[#8A6123] dark:bg-[#D6A45C]/15 dark:text-[#EBDCC4]">
          <strong className="font-semibold">LLM Key Needed:</strong>{" "}
          {status.configuration_message}
        </div>
      )}

      {/* Task Execution Progress Card */}
      {(visualState === "processing" ||
        visualState === "executing" ||
        steps.length > 0) && (
        <div className="border-b border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 px-4 py-2.5 text-xs">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-semibold text-[#2C7A94] dark:text-[#B8E8F2]">
              {(visualState === "processing" ||
                visualState === "executing") && (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              )}
              Autonomous Execution Steps
            </span>
            <span className="font-mono text-[10px] text-[var(--text-muted)]">
              {steps.length} step(s)
            </span>
          </div>
          {(visualState === "processing" || visualState === "executing") && (
            <div className="mb-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-silver)]">
              <div className="h-full w-2/3 animate-pulse rounded-full bg-gradient-to-r from-[#83B8D1] via-[#D5C9F5] to-[#49A995]" />
            </div>
          )}
          {steps.length > 0 && (
            <div className="max-h-24 space-y-1 overflow-y-auto pr-1">
              {steps.map((st) => (
                <div
                  key={`${st.step_number}_${st.tool_name}`}
                  className="flex items-center justify-between gap-2 text-[11px]"
                >
                  <span className="flex min-w-0 items-center gap-1.5 truncate text-[var(--text-secondary)]">
                    <CheckCircle2
                      className={`h-3 w-3 shrink-0 ${
                        st.status === "failed"
                          ? "text-[#D77983]"
                          : st.status === "pending_confirmation"
                          ? "text-[#D6A45C]"
                          : "text-[#49A995]"
                      }`}
                    />
                    <span className="truncate">{st.summary}</span>
                  </span>
                  <span className="shrink-0 font-mono text-[10px] text-[var(--text-muted)]">
                    {st.execution_time_ms.toFixed(0)}ms
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Confirmation Gate Banner */}
      {pendingConfirmations.map((conf) => (
        <div
          key={conf.confirmation_token}
          className="border-b border-[#D6A45C]/35 bg-[#EBDCC4]/40 px-4 py-3 text-xs dark:bg-[#D6A45C]/15"
        >
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D6A45C]" />
            <div className="flex-1">
              <div className="font-semibold text-[#8A6123] dark:text-[#EBDCC4]">
                Confirmation Required
              </div>
              <p className="mt-0.5 text-[var(--text-primary)]">
                {conf.action_description}
              </p>
              <div className="mt-2.5 flex gap-2">
                <button
                  type="button"
                  onClick={() =>
                    void confirmPending(conf.confirmation_token, true)
                  }
                  className="rounded-xl bg-[#D77983] px-3 py-1.5 text-xs font-semibold text-white hover:brightness-95"
                >
                  Confirm &amp; Execute
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void confirmPending(conf.confirmation_token, false)
                  }
                  className="btn-pearl-secondary px-3 py-1.5 text-xs font-medium"
                >
                  Cancel
                </button>
              </div>
            </div>
          </div>
        </div>
      ))}

      {/* Conversation History Stream */}
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {panelMode === "chat" ? (
          <>
            {chatError && (
              <div className="flex items-start justify-between gap-2 rounded-2xl border border-[#D77983]/45 bg-[#D77983]/12 p-3 text-xs text-[#9B3B45] dark:text-[#F4B4BA]">
                <span>{chatError}</span>
                <button
                  type="button"
                  onClick={() => setChatError(null)}
                  className="opacity-70 hover:opacity-100"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            {chatHistory.length === 0 ? (
              <div className="space-y-3 pt-2">
                <div className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/80 p-4 text-center">
                  <p className="text-sm font-semibold text-[var(--text-primary)]">
                    Direct Gemini Engineering Q&amp;A
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                    Ask questions about Boolean algebra, circuit debugging, Ohm&apos;s/Kirchhoff&apos;s laws, SPICE simulations, or verification workflows.
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    "Explain Karnaugh map simplification step by step",
                    "Why might a common-emitter amplifier clip output peaks?",
                    "How do I calculate RC filter cutoff frequency?",
                  ].map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      disabled={chatLoading}
                      onClick={() => void sendChatMessage(prompt)}
                      className="btn-pearl-secondary px-2.5 py-1.5 text-left text-[11px] disabled:opacity-50"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              chatHistory.map((item) => {
                const isUser = item.role === "user";
                return (
                  <div
                    key={item.id}
                    className={`flex flex-col ${
                      isUser ? "items-end" : "items-start"
                    }`}
                  >
                    <div
                      className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                        isUser
                          ? "bg-[#343A40] font-medium text-white shadow-sm dark:bg-gradient-to-r dark:from-[#C7E3EE] dark:to-[#D5C9F5] dark:text-[#161922]"
                          : "border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] text-[var(--text-primary)] shadow-sm"
                      }`}
                    >
                      <div className="whitespace-pre-wrap">{item.content}</div>
                    </div>
                    <span className="mt-1 px-1 text-[10px] text-[var(--text-muted)]">
                      {isUser ? "You" : item.model || agentName} •{" "}
                      {new Date(item.created_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>
                );
              })
            )}

            {chatLoading && (
              <div className="flex items-center gap-2 rounded-2xl border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-[#2C7A94] dark:text-[#B8E8F2]" />
                <span>Waiting for AI response...</span>
              </div>
            )}
            <div ref={scrollEndRef} />
          </>
        ) : (
          <>
            {errorMessage && (
              <div className="flex items-start justify-between gap-2 rounded-2xl border border-[#D77983]/45 bg-[#D77983]/12 p-3 text-xs text-[#9B3B45] dark:text-[#F4B4BA]">
                <span>{errorMessage}</span>
                <button
                  type="button"
                  onClick={clearError}
                  className="opacity-70 hover:opacity-100"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            {messages.length === 0 ? (
              <div className="space-y-4 pt-2">
                <div className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/80 p-4 text-center">
                  <p className="text-sm font-semibold text-[var(--text-primary)]">
                    Hi! I&apos;m {agentName}, your engineering &amp; voice assistant.
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                    Speak via microphone, say &ldquo;Hey {agentName}&rdquo;, or type any request to build filters/rectifiers, run MNA or gate verification, diagnose errors, or export PDF reports.
                  </p>
                </div>

                <div>
                  <div className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-[var(--text-muted)]">
                    Suggested Prompts
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {suggestedCommands.map((cmd) => (
                      <button
                        key={cmd}
                        type="button"
                        onClick={() => void sendCommand(cmd, "text")}
                        className="btn-pearl-secondary px-2.5 py-1.5 text-left text-[11px]"
                      >
                        {cmd}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              messages.map((msg) => {
                const isUser = msg.role === "user";
                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${
                      isUser ? "items-end" : "items-start"
                    }`}
                  >
                    <div
                      className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                        isUser
                          ? "bg-[#343A40] font-medium text-white shadow-sm dark:bg-gradient-to-r dark:from-[#C7E3EE] dark:to-[#D5C9F5] dark:text-[#161922]"
                          : "border border-[var(--border-glass)] bg-[var(--surface-glass-strong)] text-[var(--text-primary)] shadow-sm"
                      }`}
                    >
                      <div className="whitespace-pre-wrap">{msg.content}</div>
                      {!isUser &&
                        Array.isArray(msg.tool_calls_json) &&
                        msg.tool_calls_json.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1 border-t border-[var(--border-glass)] pt-1.5">
                            {msg.tool_calls_json.map((tc, idx) => (
                              <span
                                key={idx}
                                className="rounded-md bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[10px] text-[#2C7A94] dark:text-[#B8E8F2]"
                              >
                                {String(tc.tool || "action")}
                              </span>
                            ))}
                          </div>
                        )}
                    </div>
                    <span className="mt-1 px-1 text-[10px] text-[var(--text-muted)]">
                      {isUser
                        ? msg.input_mode === "voice"
                          ? "Voice"
                          : "You"
                        : agentName}{" "}
                      •{" "}
                      {new Date(msg.created_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>
                );
              })
            )}

            {messages.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {suggestedCommands.slice(0, 2).map((cmd) => (
                  <button
                    key={cmd}
                    type="button"
                    onClick={() => void sendCommand(cmd, "text")}
                    className="rounded-xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 px-2.5 py-1 text-[10px] text-[var(--text-secondary)] hover:border-[#C7E3EE] hover:text-[var(--text-primary)]"
                  >
                    {cmd}
                  </button>
                ))}
              </div>
            )}
            <div ref={scrollEndRef} />
          </>
        )}
      </div>

      {/* Bottom Voice & Text Interaction Bar */}
      <footer className="border-t border-[var(--border-glass)] bg-[var(--surface-glass-strong)] p-3">
        <div className="mb-2 flex items-center justify-between gap-2 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/80 px-2.5 py-1.5">
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <VoiceWaveform
              state={visualState}
              audioLevel={audioLevel}
              wakeListening={wakeListening}
            />
            <span className="truncate text-[11px] text-[var(--text-secondary)]">
              {interimTranscript
                ? `"${interimTranscript}"`
                : isListening
                ? "Speak your command..."
                : wakeListening
                ? `Wake active ("Hey ${agentName}")`
                : visualState === "speaking"
                ? `${agentName} is speaking...`
                : "Voice ready"}
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {visualState === "speaking" && (
              <button
                type="button"
                onClick={interruptSpeech}
                title="Interrupt speaking"
                className="inline-flex items-center gap-1 rounded-xl border border-[#83B8D1]/45 bg-[#B8E8F2]/35 px-2 py-1 text-[11px] font-semibold text-[#225E78] dark:text-[#B8E8F2]"
              >
                <VolumeX className="h-3.5 w-3.5" />
                Interrupt
              </button>
            )}

            {(visualState === "processing" || visualState === "executing") && (
              <button
                type="button"
                onClick={() => void stopCurrentTask()}
                title="Stop ongoing task immediately"
                className="inline-flex items-center gap-1 rounded-xl border border-[#D77983]/50 bg-[#D77983]/18 px-2 py-1 text-[11px] font-semibold text-[#A0414B] dark:text-[#F4B4BA]"
              >
                <Square className="h-3 w-3 fill-current" />
                Stop
              </button>
            )}

            {speechSupported && settings?.wake_word_enabled && (
              <button
                type="button"
                onClick={toggleWakeWordListener}
                title={`Toggle passive wake-word listener for "Hey ${agentName}"`}
                className={`rounded-xl border p-1.5 transition ${
                  wakeListening
                    ? "border-[#49A995]/50 bg-[#49A995]/15 text-[#2C7B6B] dark:text-[#7AD4C1]"
                    : "border-[var(--border-glass)] bg-[var(--surface-glass-strong)] text-[var(--text-secondary)]"
                }`}
              >
                <Ear className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="flex items-center gap-2"
        >
          {speechSupported && (
            <button
              type="button"
              onClick={isListening ? stopListening : startListening}
              disabled={settings?.is_available === false}
              title={isListening ? "Stop microphone" : "Speak voice command"}
              className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition ${
                isListening
                  ? "bg-[#49A995] text-white shadow-[0_0_16px_rgba(73,169,149,0.5)]"
                  : "btn-pearl-secondary"
              } disabled:opacity-40`}
            >
              {isListening ? (
                <MicOff className="h-4 w-4" />
              ) : (
                <Mic className="h-4 w-4" />
              )}
            </button>
          )}

          <input
            type="text"
            value={inputText}
            maxLength={panelMode === "chat" ? MAX_MESSAGE_CHARS : 4000}
            onChange={(e) => setInputText(e.target.value)}
            placeholder={
              panelMode === "chat"
                ? "Ask the AI engineering assistant (max 2000 chars)..."
                : `Ask ${agentName} to design, simulate, or analyze...`
            }
            disabled={
              panelMode === "chat"
                ? chatLoading
                : settings?.is_available === false
            }
            className="pearl-input h-9 flex-1 px-3 text-xs disabled:opacity-50"
          />

          <button
            type="submit"
            disabled={
              !inputText.trim() ||
              (panelMode === "chat"
                ? chatLoading
                : visualState === "processing" ||
                  visualState === "executing" ||
                  settings?.is_available === false)
            }
            className="btn-pearl-primary flex h-9 w-9 shrink-0 items-center justify-center rounded-xl disabled:opacity-40"
            title={panelMode === "chat" ? "Send chat message" : "Send command"}
          >
            {panelMode === "chat" && chatLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </button>
        </form>
      </footer>
    </section>
  );
};
