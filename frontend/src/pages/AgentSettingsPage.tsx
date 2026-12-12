import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bot,
  CheckCircle2,
  Ear,
  History,
  KeyRound,
  Languages,
  Loader2,
  MessageSquare,
  Mic,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  Trash2,
  Volume2,
  XCircle,
} from "lucide-react";
import { agentApi } from "../api/agent";
import { extractApiErrorMessage } from "../api/client";
import { AlertBanner } from "../components/common/AlertBanner";
import { AppShell } from "../components/common/AppShell";
import { StatusPill } from "../components/common/DesignSystem";
import { LoadingSpinner } from "../components/common/LoadingSpinner";
import { isNoveltySystemVoice, useAgent } from "../context/AgentContext";
import {
  AgentExecutionLogResponse,
  AgentMemoryResponse,
} from "../types/api";

type AgentPersonality =
  | "professional_helpful"
  | "friendly_mentor"
  | "concise_technical"
  | "analytical_auditor"
  | "custom";

const PERSONALITY_OPTIONS: Array<{
  value: AgentPersonality;
  label: string;
  desc: string;
}> = [
  {
    value: "professional_helpful",
    label: "Professional & Helpful",
    desc: "Precise engineering terminology, collaborative and clear.",
  },
  {
    value: "friendly_mentor",
    label: "Friendly Mentor",
    desc: "Encouraging, educational explanations for logic & verification.",
  },
  {
    value: "concise_technical",
    label: "Concise Technical",
    desc: "Ultra-short spoken confirmations for rapid hands-free use.",
  },
  {
    value: "analytical_auditor",
    label: "Analytical Auditor",
    desc: "Systematic audit focus highlighting edge cases and coverage gaps.",
  },
];

const LANGUAGE_OPTIONS = [
  { code: "en-US", label: "English (United States)" },
  { code: "en-GB", label: "English (United Kingdom)" },
  { code: "en-IN", label: "English (India)" },
  { code: "en-AU", label: "English (Australia)" },
  { code: "es-ES", label: "Spanish (Spain)" },
  { code: "fr-FR", label: "French (France)" },
  { code: "de-DE", label: "German (Germany)" },
  { code: "hi-IN", label: "Hindi (India)" },
  { code: "ja-JP", label: "Japanese (Japan)" },
  { code: "zh-CN", label: "Chinese (Mandarin)" },
];

export const AgentSettingsPage: React.FC = () => {
  const {
    settings,
    status,
    conversations,
    micPermission,
    speechSupported,
    availableVoices,
    wakeListening,
    refreshAgentState,
    updateAgentSettings,
    requestMicPermission,
    toggleWakeWordListener,
    previewVoice,
    selectConversation,
    deleteConversation,
    startNewConversation,
    openPanel,
  } = useAgent();

  const [agentName, setAgentName] = useState("Nova");
  const [voiceName, setVoiceName] = useState("");
  const [voiceAccent, setVoiceAccent] = useState("en-US");
  const [speakingSpeed, setSpeakingSpeed] = useState(1.0);
  const [personality, setPersonality] = useState<string>("professional_helpful");
  const [customPrompt, setCustomPrompt] = useState("");
  const [language, setLanguage] = useState("en-US");
  const [wakeWordEnabled, setWakeWordEnabled] = useState(true);
  const [autoRespond, setAutoRespond] = useState(true);
  const [memoryEnabled, setMemoryEnabled] = useState(true);
  const [isAvailable, setIsAvailable] = useState(true);

  const [memories, setMemories] = useState<AgentMemoryResponse[]>([]);
  const [logs, setLogs] = useState<AgentExecutionLogResponse[]>([]);
  const [logStatusFilter, setLogStatusFilter] = useState("");

  const [memKey, setMemKey] = useState("");
  const [memValue, setMemValue] = useState("");
  const [memCategory, setMemCategory] = useState("preference");

  const [saving, setSaving] = useState(false);
  const [loadingExtras, setLoadingExtras] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!settings) return;
    setAgentName(settings.agent_name);
    setVoiceName(settings.voice_name);
    setVoiceAccent(settings.voice_accent);
    setSpeakingSpeed(settings.speaking_speed);
    setPersonality(settings.personality);
    setCustomPrompt(settings.custom_personality_prompt);
    setLanguage(settings.language);
    setWakeWordEnabled(settings.wake_word_enabled);
    setAutoRespond(settings.auto_respond);
    setMemoryEnabled(settings.memory_enabled);
    setIsAvailable(settings.is_available);
  }, [settings]);

  const loadMemoriesAndLogs = useCallback(async (filterStatus?: string) => {
    setLoadingExtras(true);
    try {
      const [memRes, logRes] = await Promise.all([
        agentApi.listMemories(),
        agentApi.listLogs({
          limit: 40,
          status_filter: filterStatus || undefined,
        }),
      ]);
      setMemories(memRes.items);
      setLogs(logRes.items);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoadingExtras(false);
    }
  }, []);

  useEffect(() => {
    void refreshAgentState();
    void loadMemoriesAndLogs(logStatusFilter);
  }, [loadMemoriesAndLogs, logStatusFilter, refreshAgentState]);

  const groupedVoices = useMemo(() => {
    const langPrefix = (language || "en-US").split("-")[0].toLowerCase();
    return [...availableVoices].sort((a, b) => {
      const aNov = isNoveltySystemVoice(a.name) ? 1 : 0;
      const bNov = isNoveltySystemVoice(b.name) ? 1 : 0;
      if (aNov !== bNov) return aNov - bNov;
      const aMatch = a.lang.toLowerCase().startsWith(langPrefix) ? 0 : 1;
      const bMatch = b.lang.toLowerCase().startsWith(langPrefix) ? 0 : 1;
      if (aMatch !== bMatch) return aMatch - bMatch;
      return a.name.localeCompare(b.name);
    });
  }, [availableVoices, language]);

  const handleSaveSettings = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateAgentSettings({
        agent_name: agentName.trim() || "Nova",
        voice_name: voiceName,
        voice_accent: voiceAccent,
        speaking_speed: Number(speakingSpeed),
        personality,
        custom_personality_prompt: customPrompt,
        language,
        wake_word_enabled: wakeWordEnabled,
        auto_respond: autoRespond,
        memory_enabled: memoryEnabled,
        is_available: isAvailable,
      });
      setNotice(
        `Saved ${updated.agent_name}'s voice, personality, and automation preferences.`
      );
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handlePreviewVoice = () => {
    previewVoice(
      `Hello! I am ${agentName.trim() || "Nova"}. Say Hey ${
        agentName.trim() || "Nova"
      } whenever you want me to simulate circuits, inject faults, or download reports.`,
      {
        agent_name: agentName.trim() || "Nova",
        voice_name: voiceName,
        voice_accent: voiceAccent,
        speaking_speed: Number(speakingSpeed),
        language,
      }
    );
  };

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memKey.trim() || !memValue.trim()) return;
    setError(null);
    try {
      await agentApi.upsertMemory({
        memory_key: memKey.trim(),
        memory_value: memValue.trim(),
        category: memCategory,
      });
      setMemKey("");
      setMemValue("");
      setNotice("Saved persistent preference memory.");
      await loadMemoriesAndLogs(logStatusFilter);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleDeleteMemory = async (id: string) => {
    try {
      await agentApi.deleteMemory(id);
      setMemories((prev) => prev.filter((m) => m.id !== id));
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleClearMemories = async () => {
    if (!window.confirm("Clear all saved AI agent memories?")) return;
    try {
      await agentApi.clearMemories();
      setMemories([]);
      setNotice("Cleared all agent preference memories.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleOpenConversation = async (id: string) => {
    await selectConversation(id);
    openPanel();
  };

  const handleDeleteConversation = async (id: string) => {
    if (!window.confirm("Delete this conversation thread and its messages?")) {
      return;
    }
    try {
      await deleteConversation(id);
      setNotice("Deleted conversation thread.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleMicTest = async () => {
    const perm = await requestMicPermission();
    if (perm === "granted") {
      setNotice("Microphone permission granted and ready for voice commands.");
    } else if (perm === "denied") {
      setError(
        "Microphone access is blocked by your browser. Allow microphone permission in your browser site settings."
      );
    } else {
      setError("Audio capture is unavailable in this browser context.");
    }
  };

  if (!settings) {
    return (
      <AppShell title="AI Voice Agent Settings">
        <LoadingSpinner label="Loading AI agent profile and settings..." />
      </AppShell>
    );
  }

  return (
    <AppShell
      title="AI Voice Agent Settings"
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={openPanel}
            className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold"
          >
            <MessageSquare className="h-3.5 w-3.5" />
            Open {agentName || "Nova"}
          </button>
          <button
            type="button"
            onClick={() => void handleSaveSettings()}
            disabled={saving}
            className="btn-pearl-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold disabled:opacity-50"
          >
            {saving ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Save className="h-3.5 w-3.5" />
            )}
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>
      }
    >
      <div className="mx-auto max-w-6xl space-y-6">
        {error && (
          <AlertBanner
            variant="error"
            message={error}
            onDismiss={() => setError(null)}
          />
        )}
        {notice && (
          <AlertBanner
            variant="success"
            message={notice}
            onDismiss={() => setNotice(null)}
          />
        )}

        {/* Top Grid: Identity + Voice */}
        <form
          onSubmit={(e) => void handleSaveSettings(e)}
          className="grid grid-cols-1 gap-6 lg:grid-cols-2"
        >
          <section className="glass-panel space-y-5 rounded-3xl p-6">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-[#B8E8F2] via-[#D5C9F5] to-[#F2D5E5] text-[#20252B] shadow-sm">
                  <Bot className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-[var(--text-primary)]">
                    Agent Identity &amp; Personality
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Customize the wake name and engineering persona
                  </p>
                </div>
              </div>

              <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--text-primary)]">
                <input
                  type="checkbox"
                  checked={isAvailable}
                  onChange={(e) => setIsAvailable(e.target.checked)}
                  className="h-4 w-4 rounded accent-[#343A40] dark:accent-[#B8E8F2]"
                />
                Active
              </label>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
                AI Agent Name
              </label>
              <input
                type="text"
                maxLength={40}
                value={agentName}
                onChange={(e) => setAgentName(e.target.value)}
                placeholder="Nova"
                className="pearl-input w-full px-3.5 py-2.5 text-sm"
              />
              <p className="mt-1.5 text-[11px] text-[var(--text-muted)]">
                Say{" "}
                <span className="font-mono text-[#2C7A94] dark:text-[#B8E8F2]">
                  &ldquo;Hey {agentName || "Nova"}&rdquo;
                </span>
                ,{" "}
                <span className="font-mono text-[#2C7A94] dark:text-[#B8E8F2]">
                  &ldquo;Hello {agentName || "Nova"}&rdquo;
                </span>
                , or{" "}
                <span className="font-mono text-[#2C7A94] dark:text-[#B8E8F2]">
                  &ldquo;{agentName || "Nova"}, build an RC filter&rdquo;
                </span>
                .
              </p>
            </div>

            <div>
              <label className="mb-2 block text-xs font-semibold text-[var(--text-secondary)]">
                Personality Style
              </label>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {PERSONALITY_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setPersonality(opt.value)}
                    className={`rounded-2xl border p-3 text-left transition ${
                      personality === opt.value
                        ? "border-[#83B8D1] bg-gradient-to-br from-[#B8E8F2]/30 to-[#D5C9F5]/30 shadow-sm dark:from-[#B8E8F2]/15 dark:to-[#D5C9F5]/15"
                        : "border-[var(--border-glass)] bg-[var(--bg-subtle)]/70 hover:border-[#C7E3EE]"
                    }`}
                  >
                    <div className="text-xs font-bold text-[var(--text-primary)]">
                      {opt.label}
                    </div>
                    <div className="mt-0.5 text-[11px] text-[var(--text-secondary)]">
                      {opt.desc}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
                Custom Behavior Instructions (Optional)
              </label>
              <textarea
                rows={3}
                maxLength={1000}
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                placeholder="e.g., Always explain truth table results briefly and automatically run timing analysis after building a circuit."
                className="pearl-input w-full px-3.5 py-2.5 text-xs"
              />
            </div>
          </section>

          <section className="glass-panel space-y-5 rounded-3xl p-6">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-br from-[#C7E3EE] to-[#AEE0D4] text-[#20252B] shadow-sm">
                  <Volume2 className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-[var(--text-primary)]">
                    Voice, Language &amp; Activation
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Speech synthesis voice, speaking speed &amp; wake word
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={handlePreviewVoice}
                className="btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold"
              >
                <Volume2 className="h-3.5 w-3.5 text-[#49A995]" />
                Preview
              </button>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)]">
                  <Languages className="h-3.5 w-3.5" />
                  Preferred Language
                </label>
                <select
                  value={language}
                  onChange={(e) => {
                    setLanguage(e.target.value);
                    setVoiceAccent(e.target.value);
                  }}
                  className="pearl-input w-full px-3 py-2 text-xs"
                >
                  {LANGUAGE_OPTIONS.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
                  Voice Accent Locale
                </label>
                <input
                  type="text"
                  maxLength={40}
                  value={voiceAccent}
                  onChange={(e) => setVoiceAccent(e.target.value)}
                  placeholder="en-US"
                  className="pearl-input w-full px-3 py-2 font-mono text-xs"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-[var(--text-secondary)]">
                Browser Speech Voice ({availableVoices.length} detected)
              </label>
              <select
                value={voiceName}
                onChange={(e) => setVoiceName(e.target.value)}
                className="pearl-input w-full px-3 py-2 text-xs"
              >
                <option value="">
                  Auto-select best natural voice for {voiceAccent || language}
                </option>
                {groupedVoices.map((v) => (
                  <option key={`${v.name}_${v.lang}`} value={v.name}>
                    {v.name} ({v.lang})
                    {isNoveltySystemVoice(v.name) ? " [Effect]" : ""}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs font-semibold text-[var(--text-secondary)]">
                <span>Speaking Speed</span>
                <span className="font-mono text-[#2C7A94] dark:text-[#B8E8F2]">
                  {Number(speakingSpeed).toFixed(2)}x
                </span>
              </div>
              <input
                type="range"
                min={0.5}
                max={2.0}
                step={0.05}
                value={speakingSpeed}
                onChange={(e) => setSpeakingSpeed(parseFloat(e.target.value))}
                className="w-full accent-[#83B8D1]"
              />
              <div className="mt-1 flex justify-between text-[10px] text-[var(--text-muted)]">
                <span>0.5x Slower</span>
                <span>1.0x Natural</span>
                <span>2.0x Faster</span>
              </div>
            </div>

            <div className="space-y-2.5 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-3.5 text-xs">
              <label className="flex cursor-pointer items-center justify-between">
                <span className="text-[var(--text-primary)]">
                  Wake-Word Activation (&ldquo;Hey {agentName || "Nova"}&rdquo;)
                </span>
                <input
                  type="checkbox"
                  checked={wakeWordEnabled}
                  onChange={(e) => setWakeWordEnabled(e.target.checked)}
                  className="h-4 w-4 accent-[#343A40] dark:accent-[#B8E8F2]"
                />
              </label>
              <label className="flex cursor-pointer items-center justify-between">
                <span className="text-[var(--text-primary)]">
                  Automatic Spoken Replies &amp; Follow-Up Listening
                </span>
                <input
                  type="checkbox"
                  checked={autoRespond}
                  onChange={(e) => setAutoRespond(e.target.checked)}
                  className="h-4 w-4 accent-[#343A40] dark:accent-[#B8E8F2]"
                />
              </label>
              <label className="flex cursor-pointer items-center justify-between">
                <span className="text-[var(--text-primary)]">
                  Long-Term Preference Memory
                </span>
                <input
                  type="checkbox"
                  checked={memoryEnabled}
                  onChange={(e) => setMemoryEnabled(e.target.checked)}
                  className="h-4 w-4 accent-[#343A40] dark:accent-[#B8E8F2]"
                />
              </label>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-3 text-xs">
              <div className="space-y-0.5">
                <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                  <Mic className="h-3.5 w-3.5 text-[#49A995]" />
                  Microphone: <span className="font-mono">{micPermission}</span>
                </div>
                <div className="text-[11px] text-[var(--text-muted)]">
                  Speech API:{" "}
                  {speechSupported ? "Supported" : "Unavailable (use text chat)"}
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void handleMicTest()}
                  className="btn-pearl-secondary px-3 py-1.5 text-xs font-medium"
                >
                  Check Mic
                </button>
                {speechSupported && (
                  <button
                    type="button"
                    onClick={toggleWakeWordListener}
                    className={`btn-pearl-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold ${
                      wakeListening ? "border-[#49A995] text-[#2F8573]" : ""
                    }`}
                  >
                    <Ear className="h-3.5 w-3.5" />
                    {wakeListening ? "Wake Active" : "Start Wake Listener"}
                  </button>
                )}
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="btn-pearl-primary inline-flex items-center gap-1.5 px-5 py-2 text-xs font-semibold disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                {saving ? "Saving..." : "Save Preferences"}
              </button>
            </div>
          </section>
        </form>

        {/* Middle Grid: Memory & Conversations */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="glass-panel space-y-4 rounded-3xl p-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[#6B53A6] dark:text-[#D5C9F5]" />
                <h2 className="text-base font-bold text-[var(--text-primary)]">
                  Long-Term Preference Memory
                </h2>
              </div>
              {memories.length > 0 && (
                <button
                  type="button"
                  onClick={() => void handleClearMemories()}
                  className="text-xs font-semibold text-[#D77983] hover:underline"
                >
                  Clear All
                </button>
              )}
            </div>

            <form
              onSubmit={(e) => void handleAddMemory(e)}
              className="grid grid-cols-1 gap-2 sm:grid-cols-12"
            >
              <input
                type="text"
                value={memKey}
                onChange={(e) => setMemKey(e.target.value)}
                placeholder="Key (e.g., preferred_unit)"
                className="pearl-input px-3 py-2 text-xs sm:col-span-4"
              />
              <input
                type="text"
                value={memValue}
                onChange={(e) => setMemValue(e.target.value)}
                placeholder="Preference value"
                className="pearl-input px-3 py-2 text-xs sm:col-span-5"
              />
              <select
                value={memCategory}
                onChange={(e) => setMemCategory(e.target.value)}
                className="pearl-input px-2.5 py-2 text-xs sm:col-span-3"
              >
                <option value="preference">preference</option>
                <option value="workflow">workflow</option>
                <option value="note">note</option>
              </select>
              <button
                type="submit"
                disabled={!memKey.trim() || !memValue.trim()}
                className="btn-pearl-secondary inline-flex items-center justify-center gap-1.5 py-2 text-xs font-semibold disabled:opacity-40 sm:col-span-12"
              >
                <Plus className="h-3.5 w-3.5" />
                Save Memory Item
              </button>
            </form>

            {memories.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-[var(--border-glass)] p-4 text-center text-xs text-[var(--text-muted)]">
                No memories stored yet. {agentName || "Nova"} also saves preferences automatically when you ask!
              </p>
            ) : (
              <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                {memories.map((m) => (
                  <div
                    key={m.id}
                    className="flex items-start justify-between gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-3 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-[#2C7A94] dark:text-[#B8E8F2]">
                          {m.memory_key}
                        </span>
                        <StatusPill>{m.category}</StatusPill>
                      </div>
                      <p className="mt-1 text-[var(--text-primary)]">
                        {m.memory_value}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleDeleteMemory(m.id)}
                      className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[#D77983]/15 hover:text-[#D77983]"
                      title="Delete memory"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="glass-panel space-y-4 rounded-3xl p-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <History className="h-4 w-4 text-[#2C7A94] dark:text-[#B8E8F2]" />
                <h2 className="text-base font-bold text-[var(--text-primary)]">
                  Conversation Sessions ({conversations.length})
                </h2>
              </div>
              <button
                type="button"
                onClick={() => {
                  void startNewConversation().then(openPanel);
                }}
                className="btn-pearl-secondary inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium"
              >
                <Plus className="h-3.5 w-3.5" />
                New Session
              </button>
            </div>

            {conversations.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-[var(--border-glass)] p-4 text-center text-xs text-[var(--text-muted)]">
                No past assistant sessions yet. Open {agentName || "Nova"} to begin.
              </p>
            ) : (
              <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {conversations.map((conv) => (
                  <div
                    key={conv.id}
                    className="flex items-center justify-between gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-3 text-xs"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-semibold text-[var(--text-primary)]">
                        {conv.title}
                      </div>
                      <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                        {conv.is_archived ? "Archived" : "Active"} • Updated{" "}
                        {new Date(conv.updated_at).toLocaleString()}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => void handleOpenConversation(conv.id)}
                        className="btn-pearl-secondary px-2.5 py-1 text-xs font-semibold"
                      >
                        Resume
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDeleteConversation(conv.id)}
                        className="rounded-lg p-1.5 text-[var(--text-muted)] hover:bg-[#D77983]/15 hover:text-[#D77983]"
                        title="Delete conversation"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Bottom Section: LLM Backend Health + Audit Logs */}
        <section className="glass-panel space-y-4 rounded-3xl p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <KeyRound className="h-4 w-4 text-[#D6A45C]" />
              <div>
                <h2 className="text-base font-bold text-[var(--text-primary)]">
                  LLM Provider Status &amp; Automation Audit Logs
                </h2>
                <p className="text-xs text-[var(--text-secondary)]">
                  Provider configuration is read securely from backend environment variables
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <select
                value={logStatusFilter}
                onChange={(e) => setLogStatusFilter(e.target.value)}
                className="pearl-input px-2.5 py-1.5 text-xs"
              >
                <option value="">All Statuses</option>
                <option value="completed">Completed</option>
                <option value="requires_confirmation">Requires Confirmation</option>
                <option value="failed">Failed</option>
                <option value="rejected">Rejected</option>
                <option value="cancelled">Cancelled</option>
              </select>
              <button
                type="button"
                onClick={() => void loadMemoriesAndLogs(logStatusFilter)}
                className="btn-pearl-secondary inline-flex items-center gap-1 px-2.5 py-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
            </div>
          </div>

          {status && (
            <div className="grid grid-cols-1 gap-3 rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/75 p-4 text-xs sm:grid-cols-4">
              <div>
                <div className="text-[11px] text-[var(--text-muted)]">
                  Configured Provider
                </div>
                <div className="mt-0.5 font-mono font-semibold text-[var(--text-primary)]">
                  {status.provider}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-[var(--text-muted)]">Model</div>
                <div className="mt-0.5 font-mono font-semibold text-[#2C7A94] dark:text-[#B8E8F2]">
                  {status.model}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-[var(--text-muted)]">
                  Runtime Readiness
                </div>
                <div className="mt-0.5 flex items-center gap-1.5 font-semibold">
                  {status.is_configured ? (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#49A995]" />
                      <span className="text-[#2E7A6A] dark:text-[#7AD4C1]">
                        Ready
                      </span>
                    </>
                  ) : (
                    <>
                      <XCircle className="h-3.5 w-3.5 text-[#D6A45C]" />
                      <span className="text-[#8A6123] dark:text-[#EBDCC4]">
                        API Key Required
                      </span>
                    </>
                  )}
                </div>
              </div>
              <div>
                <div className="text-[11px] text-[var(--text-muted)]">
                  Agent Availability
                </div>
                <div className="mt-0.5 font-mono font-semibold text-[var(--text-primary)]">
                  {status.agent_available ? "Active" : "Paused"} ({status.agent_name})
                </div>
              </div>
              <div className="border-t border-[var(--border-glass)] pt-2 text-[var(--text-secondary)] sm:col-span-4">
                {status.configuration_message}
              </div>
            </div>
          )}

          {loadingExtras ? (
            <LoadingSpinner label="Loading execution audit logs..." />
          ) : logs.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[var(--border-glass)] p-6 text-center text-xs text-[var(--text-muted)]">
              No automation audit logs recorded yet.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-[var(--border-glass)]">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[var(--border-glass)] bg-[var(--bg-subtle)] text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
                  <tr>
                    <th className="px-3.5 py-2.5">Timestamp</th>
                    <th className="px-3.5 py-2.5">Tool</th>
                    <th className="px-3.5 py-2.5">Summary</th>
                    <th className="px-3.5 py-2.5">Duration</th>
                    <th className="px-3.5 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-glass)]/70">
                  {logs.map((log) => (
                    <tr
                      key={log.id}
                      className="transition hover:bg-[var(--surface-hover)]"
                    >
                      <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-[11px] text-[var(--text-muted)]">
                        {new Date(log.created_at).toLocaleString()}
                      </td>
                      <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-[#2C7A94] dark:text-[#B8E8F2]">
                        {log.tool_name}
                      </td>
                      <td className="max-w-md px-3.5 py-2.5 text-[var(--text-primary)]">
                        <div>{log.result_summary || log.user_command}</div>
                        {log.error_message && (
                          <div className="mt-0.5 text-[11px] text-[#D77983]">
                            {log.error_message}
                          </div>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-[var(--text-secondary)]">
                        {log.execution_time_ms.toFixed(1)} ms
                      </td>
                      <td className="whitespace-nowrap px-3.5 py-2.5">
                        <StatusPill
                          tone={
                            log.status === "completed"
                              ? "success"
                              : log.status === "requires_confirmation"
                              ? "warning"
                              : log.status === "failed"
                              ? "error"
                              : "neutral"
                          }
                        >
                          <Activity className="h-2.5 w-2.5" />
                          {log.status}
                        </StatusPill>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
};
