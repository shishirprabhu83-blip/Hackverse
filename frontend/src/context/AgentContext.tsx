import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { agentApi } from "../api/agent";
import { extractApiErrorMessage } from "../api/client";
import { PdfReportOptions, reportsApi } from "../api/reports";
import {
  AgentCommandResponse,
  AgentConversationResponse,
  AgentMessageResponse,
  AgentPendingConfirmation,
  AgentSettingsResponse,
  AgentSettingsUpdatePayload,
  AgentStatusResponse,
  AgentStepSummary,
  AgentUIAction,
  AgentVisualState,
  CircuitDefinition,
  EEECircuitDefinition,
  EEESimulationResponse,
} from "../types/api";
import { useAuth } from "./AuthContext";
import { useTheme } from "./ThemeContext";

interface BrowserSpeechRecognitionAlternative {
  transcript: string;
  confidence: number;
}

interface BrowserSpeechRecognitionResult {
  isFinal: boolean;
  length: number;
  [index: number]: BrowserSpeechRecognitionAlternative;
}

interface BrowserSpeechRecognitionEvent extends Event {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: BrowserSpeechRecognitionResult;
  };
}

interface BrowserSpeechRecognitionErrorEvent extends Event {
  error: string;
  message?: string;
}

interface BrowserSpeechRecognition extends EventTarget {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onaudiostart?: (() => void) | null;
  onsoundstart?: (() => void) | null;
  onspeechstart?: (() => void) | null;
  onspeechend?: (() => void) | null;
  onresult: ((ev: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((ev: BrowserSpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

const NOVELTY_VOICE_RE =
  /^(albert|bad news|bahh|bells|boing|bubbles|cellos|deranged|eddy|flo|fred|good news|grandma|grandpa|hysterical|jester|junior|kathy|organ|pipe organ|princess|ralph|reed|rocko|sandy|shelley|superstar|trinoids|whisper|wobble|zarvox)\b/i;

const PREFERRED_HUMAN_VOICES = [
  "google us english",
  "google uk english female",
  "google uk english male",
  "samantha",
  "ava",
  "allison",
  "alex",
  "daniel",
  "karen",
  "moira",
  "rishi",
  "nicky",
  "aaron",
  "serena",
  "tessa",
  "victoria",
  "lekha",
  "mónica",
  "anna",
  "kyoko",
];

export function isNoveltySystemVoice(name: string): boolean {
  return NOVELTY_VOICE_RE.test(name.trim());
}

function splitSpeechChunks(text: string, maxLen = 170): string[] {
  const clean = text.replace(/\s+/g, " ").trim();
  if (!clean) return [];
  if (clean.length <= maxLen) return [clean];
  const sentences = clean.match(/[^.!?]+[.!?]*\s*/g) || [clean];
  const chunks: string[] = [];
  let buf = "";
  for (const raw of sentences) {
    const s = raw.trim();
    if (!s) continue;
    if (buf && buf.length + s.length + 1 > maxLen) {
      chunks.push(buf);
      buf = s;
    } else if (s.length > maxLen) {
      if (buf) {
        chunks.push(buf);
        buf = "";
      }
      const words = s.split(" ");
      let cur = "";
      for (const w of words) {
        if (cur && cur.length + w.length + 1 > maxLen) {
          chunks.push(cur);
          cur = w;
        } else {
          cur = cur ? `${cur} ${w}` : w;
        }
      }
      if (cur) chunks.push(cur);
    } else {
      buf = buf ? `${buf} ${s}` : s;
    }
  }
  if (buf) chunks.push(buf);
  return chunks;
}

type SpeechRecognitionConstructor = new () => BrowserSpeechRecognition;

function getSpeechRecognitionCtor(): SpeechRecognitionConstructor | null {
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return win.SpeechRecognition || win.webkitSpeechRecognition || null;
}

export interface UIAutomationHandlers {
  activeCircuitId?: string | null;
  activeCircuitName?: string | null;
  activeWorkbenchTab?: string | null;
  activeEEEAnalysisTab?: string | null;
  setActiveWorkbenchTab?: (tab: string) => void;
  applyNetlistToCanvas?: (netlist: CircuitDefinition) => void;
  getDigitalCircuitJson?: () => CircuitDefinition | null;
  getEEECircuitJson?: () => EEECircuitDefinition | null;
  applyEEECircuitToCanvas?: (
    def: EEECircuitDefinition,
    title?: string,
    eeeCircuitId?: string | null,
    simResult?: EEESimulationResponse | null
  ) => void;
  setEEESimResult?: (simResult: EEESimulationResponse | null) => void;
  setEEEAnalysisTab?: (tab: string) => void;
  setEEEFlowMode?: (mode: "conventional" | "electron" | "toggle") => void;
  setSavedDrawerOpen?: (open: boolean) => void;
  setLiveSignals?: (signals: Record<string, number> | undefined) => void;
  setJsonModalOpen?: (open: boolean) => void;
  setImportModalOpen?: (open: boolean) => void;
  setMobileDrawerOpen?: (open: boolean) => void;
  setHistoryFilter?: (filter: {
    status?: string;
    run_type?: string;
    circuit_id?: string;
  }) => void;
  setDashboardSearch?: (query: string) => void;
  setLearningFilter?: (filter: {
    subject?: string;
    experiment_id?: string;
    run_inline?: boolean;
  }) => void;
  autoLayoutCanvas?: () => void;
  validateCanvas?: () => Promise<void> | void;
  reloadDashboard?: () => Promise<void> | void;
  reloadHistory?: () => Promise<void> | void;
  reloadAnalytics?: () => Promise<void> | void;
}

export type MicPermissionState = "granted" | "prompt" | "denied" | "unsupported";

interface AgentContextValue {
  settings: AgentSettingsResponse | null;
  status: AgentStatusResponse | null;
  visualState: AgentVisualState;
  statusDetail: string;
  panelOpen: boolean;
  panelMinimized: boolean;
  conversations: AgentConversationResponse[];
  activeConversationId: string | null;
  messages: AgentMessageResponse[];
  steps: AgentStepSummary[];
  pendingConfirmations: AgentPendingConfirmation[];
  errorMessage: string | null;
  interimTranscript: string;
  isListening: boolean;
  wakeListening: boolean;
  audioLevel: number;
  speechSupported: boolean;
  micPermission: MicPermissionState;
  availableVoices: SpeechSynthesisVoice[];
  openPanel: () => void;
  closePanel: () => void;
  toggleMinimize: () => void;
  refreshAgentState: () => Promise<void>;
  updateAgentSettings: (
    payload: AgentSettingsUpdatePayload
  ) => Promise<AgentSettingsResponse>;
  sendCommand: (text: string, mode?: "text" | "voice") => Promise<void>;
  confirmPending: (token: string, approved: boolean) => Promise<void>;
  stopCurrentTask: () => Promise<void>;
  interruptSpeech: () => void;
  startListening: () => void;
  stopListening: () => void;
  toggleWakeWordListener: () => void;
  requestMicPermission: () => Promise<MicPermissionState>;
  previewVoice: (
    sampleText?: string,
    override?: Partial<AgentSettingsResponse>
  ) => void;
  selectConversation: (conversationId: string) => Promise<void>;
  startNewConversation: () => Promise<void>;
  deleteConversation: (conversationId: string) => Promise<void>;
  clearError: () => void;
  registerUIHandlers: (
    key: string,
    handlers: UIAutomationHandlers
  ) => () => void;
}

const AgentContext = createContext<AgentContextValue | undefined>(undefined);

function escapeRegex(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function parseWakePhrase(
  transcript: string,
  agentName: string
): { triggered: boolean; trailingCommand: string } {
  const cleanName = (agentName || "Nova").trim() || "Nova";
  const escaped = escapeRegex(cleanName);
  const directRegex = new RegExp(
    `(?:^|\\b)(?:hey|hi|hello|ok|okay|hola|bonjour|namaste)?\\s*${escaped}(?:[\\s,!?.:-]+(.*))?$`,
    "i"
  );
  const match = transcript.trim().match(directRegex);
  if (!match) {
    return { triggered: false, trailingCommand: "" };
  }
  return {
    triggered: true,
    trailingCommand: (match[1] || "").trim(),
  };
}

export const AgentProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { isAuthenticated } = useAuth();
  const { setTheme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();

  const [settings, setSettings] = useState<AgentSettingsResponse | null>(null);
  const [status, setStatus] = useState<AgentStatusResponse | null>(null);
  const [visualState, setVisualState] = useState<AgentVisualState>("idle");
  const [statusDetail, setStatusDetail] = useState("Ready");
  const [panelOpen, setPanelOpen] = useState(false);
  const [panelMinimized, setPanelMinimized] = useState(false);

  const [conversations, setConversations] = useState<
    AgentConversationResponse[]
  >([]);
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [messages, setMessages] = useState<AgentMessageResponse[]>([]);
  const [steps, setSteps] = useState<AgentStepSummary[]>([]);
  const [pendingConfirmations, setPendingConfirmations] = useState<
    AgentPendingConfirmation[]
  >([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [interimTranscript, setInterimTranscript] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [wakeListening, setWakeListening] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);
  const [micPermission, setMicPermission] =
    useState<MicPermissionState>("prompt");
  const [availableVoices, setAvailableVoices] = useState<
    SpeechSynthesisVoice[]
  >([]);

  const speechSupported = Boolean(getSpeechRecognitionCtor());

  // Registry of mounted page UI callbacks
  const uiHandlersMapRef = useRef<Map<string, UIAutomationHandlers>>(new Map());
  const abortControllerRef = useRef<AbortController | null>(null);
  const activeTaskIdRef = useRef<string | null>(null);
  const activeConvIdRef = useRef<string | null>(null);
  activeConvIdRef.current = activeConversationId;

  const settingsRef = useRef<AgentSettingsResponse | null>(null);
  settingsRef.current = settings;

  const pendingConfirmRef = useRef<AgentPendingConfirmation[]>([]);
  pendingConfirmRef.current = pendingConfirmations;

  const visualStateRef = useRef<AgentVisualState>("idle");
  visualStateRef.current = visualState;

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const listeningModeRef = useRef<"off" | "wake" | "command">("off");
  const wakeActiveDesiredRef = useRef(false);
  const speechSessionIdRef = useRef(0);
  const speechTimerRef = useRef<number | null>(null);
  const speechAnimRef = useRef<number | null>(null);

  const getMergedHandlers = useCallback((): UIAutomationHandlers => {
    const merged: UIAutomationHandlers = {};
    uiHandlersMapRef.current.forEach((h) => {
      Object.assign(merged, h);
    });
    return merged;
  }, []);

  const registerUIHandlers = useCallback(
    (key: string, handlers: UIAutomationHandlers) => {
      uiHandlersMapRef.current.set(key, handlers);
      return () => {
        uiHandlersMapRef.current.delete(key);
      };
    },
    []
  );

  // Stop microphone audio telemetry cleanly
  const stopAudioMeter = useCallback(() => {
    if (speechAnimRef.current !== null) {
      window.clearInterval(speechAnimRef.current);
      speechAnimRef.current = null;
    }
    setAudioLevel(0);
  }, []);

  // Subtle reactive meter during active SpeechRecognition without locking CoreAudio mic hardware
  const startSpeechPulse = useCallback((base = 0.35) => {
    if (speechAnimRef.current !== null) {
      window.clearInterval(speechAnimRef.current);
    }
    speechAnimRef.current = window.setInterval(() => {
      setAudioLevel(Math.min(1, base + Math.random() * 0.45));
    }, 90);
  }, []);

  // Load SpeechSynthesis voices cleanly (retrying briefly for Chromium async population)
  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const updateVoices = () => {
      const list = window.speechSynthesis.getVoices();
      if (list.length > 0) {
        setAvailableVoices(list);
      }
    };
    updateVoices();
    const t1 = window.setTimeout(updateVoices, 250);
    const t2 = window.setTimeout(updateVoices, 900);
    window.speechSynthesis.onvoiceschanged = updateVoices;
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.speechSynthesis.onvoiceschanged = null;
    };
  }, []);

  // Inspect browser mic permission
  useEffect(() => {
    if (typeof navigator === "undefined" || !navigator.mediaDevices) {
      setMicPermission("unsupported");
      return;
    }
    if (navigator.permissions?.query) {
      navigator.permissions
        .query({ name: "microphone" as PermissionName })
        .then((perm) => {
          setMicPermission(perm.state as MicPermissionState);
          perm.onchange = () => {
            setMicPermission(perm.state as MicPermissionState);
          };
        })
        .catch(() => {});
    }
  }, []);

  const refreshAgentState = useCallback(async () => {
    if (!isAuthenticated) {
      setSettings(null);
      setStatus(null);
      setConversations([]);
      setMessages([]);
      return;
    }
    try {
      const [cfg, st, convs] = await Promise.all([
        agentApi.getSettings(),
        agentApi.getStatus(),
        agentApi.listConversations(),
      ]);
      setSettings(cfg);
      setStatus(st);
      setConversations(convs.items);

      const currentId = activeConvIdRef.current;
      if (!currentId && convs.items[0]) {
        setActiveConversationId(convs.items[0].id);
        const msgRes = await agentApi.getMessages(convs.items[0].id);
        setMessages(msgRes.messages);
      } else if (currentId) {
        try {
          const msgRes = await agentApi.getMessages(currentId);
          setMessages(msgRes.messages);
        } catch {
          setActiveConversationId(null);
          setMessages([]);
        }
      }
    } catch {
      // Initial background load failures handled gracefully when opening panel
    }
  }, [isAuthenticated]);

  useEffect(() => {
    void refreshAgentState();
  }, [refreshAgentState]);

  const stopRecognitionEngine = useCallback(() => {
    listeningModeRef.current = "off";
    setIsListening(false);
    setWakeListening(false);
    setInterimTranscript("");
    if (recognitionRef.current) {
      try {
        recognitionRef.current.onend = null;
        recognitionRef.current.onresult = null;
        recognitionRef.current.onerror = null;
        recognitionRef.current.abort();
      } catch {
        // Ignore teardown errors
      }
      recognitionRef.current = null;
    }
    stopAudioMeter();
  }, [stopAudioMeter]);

  // Cleanup on logout or unmount
  useEffect(() => {
    if (!isAuthenticated) {
      stopRecognitionEngine();
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
      setPanelOpen(false);
      setVisualState("idle");
    }
  }, [isAuthenticated, stopRecognitionEngine]);

  const interruptSpeech = useCallback(() => {
    speechSessionIdRef.current += 1;
    if (speechTimerRef.current !== null) {
      window.clearTimeout(speechTimerRef.current);
      speechTimerRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (visualStateRef.current === "speaking") {
      setVisualState("idle");
      setStatusDetail("Interrupted");
    }
  }, []);

  const pickSpeechVoice = useCallback(
    (override?: Partial<AgentSettingsResponse>) => {
      const cfg = { ...settingsRef.current, ...override };
      const fresh =
        typeof window !== "undefined" && "speechSynthesis" in window
          ? window.speechSynthesis.getVoices()
          : [];
      const voices = fresh.length > 0 ? fresh : availableVoices;
      if (voices.length === 0) return null;

      if (cfg.voice_name) {
        const byName = voices.find(
          (v) => v.name === cfg.voice_name || v.voiceURI === cfg.voice_name
        );
        if (byName) return byName;
      }

      const targetLang = (
        cfg.voice_accent ||
        cfg.language ||
        "en-US"
      )
        .replace("_", "-")
        .toLowerCase();
      const targetPrefix = targetLang.split("-")[0];

      // Score candidate voices so natural human voices always win over macOS novelty voices like Albert/Fred
      let best: SpeechSynthesisVoice | null = null;
      let bestScore = -1e9;
      for (const v of voices) {
        const vNameLower = v.name.toLowerCase();
        const vLangLower = v.lang.replace("_", "-").toLowerCase();
        const vPrefix = vLangLower.split("-")[0];

        let score = 0;
        if (vLangLower === targetLang) score += 120;
        else if (vPrefix === targetPrefix) score += 70;
        else if (vPrefix === "en") score += 10;

        if (isNoveltySystemVoice(v.name)) {
          score -= 1000;
        }
        const prefIdx = PREFERRED_HUMAN_VOICES.findIndex((p) =>
          vNameLower.includes(p)
        );
        if (prefIdx !== -1) {
          score += 200 - prefIdx * 3;
        }
        if (
          vNameLower.includes("natural") ||
          vNameLower.includes("neural") ||
          vNameLower.includes("enhanced") ||
          vNameLower.includes("premium") ||
          vNameLower.includes("siri")
        ) {
          score += 85;
        }
        if (v.localService) score += 15;
        if (v.default && !isNoveltySystemVoice(v.name)) score += 20;

        if (score > bestScore) {
          bestScore = score;
          best = v;
        }
      }
      return best;
    },
    [availableVoices]
  );

  // Forward ref so speakText & startRecognitionEngine can chain continuously
  const startListeningInternalRef = useRef<(mode: "wake" | "command") => void>(
    () => {}
  );

  const speakText = useCallback(
    (
      text: string,
      opts?: {
        followUpListen?: boolean;
        override?: Partial<AgentSettingsResponse>;
        forceSpeak?: boolean;
      }
    ) => {
      const cfg = { ...settingsRef.current, ...opts?.override };
      const shouldSpeak =
        opts?.forceSpeak || (cfg.auto_respond !== false && Boolean(text.trim()));

      if (
        !shouldSpeak ||
        typeof window === "undefined" ||
        !("speechSynthesis" in window)
      ) {
        if (opts?.followUpListen) {
          startListeningInternalRef.current("command");
        } else if (wakeActiveDesiredRef.current && cfg.wake_word_enabled) {
          startListeningInternalRef.current("wake");
        }
        return;
      }

      const chunks = splitSpeechChunks(text, 170);
      if (chunks.length === 0) {
        if (opts?.followUpListen) {
          startListeningInternalRef.current("command");
        }
        return;
      }

      // Pause recognition during TTS so the mic never loops on the speaker output
      if (recognitionRef.current) {
        try {
          recognitionRef.current.onend = null;
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
        recognitionRef.current = null;
      }
      setIsListening(false);
      stopAudioMeter();

      const synth = window.speechSynthesis;
      const mySession = ++speechSessionIdRef.current;
      if (speechTimerRef.current !== null) {
        window.clearTimeout(speechTimerRef.current);
        speechTimerRef.current = null;
      }

      const finishSpeech = (errored = false) => {
        if (speechSessionIdRef.current !== mySession) return;
        if (speechTimerRef.current !== null) {
          window.clearTimeout(speechTimerRef.current);
          speechTimerRef.current = null;
        }
        setVisualState(errored ? "idle" : "completed");
        setStatusDetail(errored ? "Ready" : "Completed");

        if (opts?.followUpListen && cfg.auto_respond !== false) {
          startListeningInternalRef.current("command");
        } else if (cfg.wake_word_enabled && wakeActiveDesiredRef.current) {
          startListeningInternalRef.current("wake");
        } else {
          speechTimerRef.current = window.setTimeout(() => {
            if (speechSessionIdRef.current === mySession && visualStateRef.current === "completed") {
              setVisualState("idle");
              setStatusDetail("Ready");
            }
          }, 2200);
        }
      };

      const speakChunk = (index: number) => {
        if (speechSessionIdRef.current !== mySession) return;
        if (index >= chunks.length) {
          finishSpeech(false);
          return;
        }

        const chunk = chunks[index];
        const utterance = new SpeechSynthesisUtterance(chunk);
        const voice = pickSpeechVoice(opts?.override);
        if (voice) {
          utterance.voice = voice;
          utterance.lang = voice.lang || cfg.voice_accent || cfg.language || "en-US";
        } else {
          utterance.lang = (cfg.voice_accent || cfg.language || "en-US").replace("_", "-");
        }
        utterance.rate = Math.max(
          0.6,
          Math.min(1.85, Number(cfg.speaking_speed || 1.0))
        );
        utterance.pitch = 1.0;

        let settled = false;
        const safetyMs = Math.max(4500, Math.round((chunk.length * 95) / utterance.rate) + 3000);
        const watchdog = window.setTimeout(() => {
          if (settled || speechSessionIdRef.current !== mySession) return;
          settled = true;
          speakChunk(index + 1);
        }, safetyMs);

        utterance.onend = () => {
          if (settled || speechSessionIdRef.current !== mySession) return;
          settled = true;
          window.clearTimeout(watchdog);
          speakChunk(index + 1);
        };

        utterance.onerror = (ev) => {
          if (settled || speechSessionIdRef.current !== mySession) return;
          settled = true;
          window.clearTimeout(watchdog);
          if (ev.error === "canceled" || ev.error === "interrupted") {
            finishSpeech(true);
            return;
          }
          speakChunk(index + 1);
        };

        synth.speak(utterance);
      };

      setVisualState("speaking");
      setStatusDetail("Speaking response...");

      const needCancel = synth.speaking || synth.pending;
      if (needCancel) {
        synth.cancel();
        // Brief yield prevents Chromium from swallowing the immediately queued utterance
        speechTimerRef.current = window.setTimeout(() => speakChunk(0), 60);
      } else {
        speakChunk(0);
      }
    },
    [pickSpeechVoice, stopAudioMeter]
  );

  const previewVoice = useCallback(
    (sampleText?: string, override?: Partial<AgentSettingsResponse>) => {
      const name =
        override?.agent_name || settingsRef.current?.agent_name || "Nova";
      const text =
        sampleText ||
        `Hello! I am ${name}, ready to simulate, verify, and analyze your digital logic circuits.`;
      speakText(text, { override, forceSpeak: true });
    },
    [speakText]
  );

  const applyUIActions = useCallback(
    async (actions: AgentUIAction[]) => {
      if (!actions || actions.length === 0) return;

      for (let idx = 0; idx < actions.length; idx += 1) {
        const action = actions[idx];
        const payload = action.payload || {};

        if (action.type === "navigate" && typeof payload.path === "string") {
          navigate(payload.path, payload.state ? { state: payload.state } : undefined);
          // Allow destination route component to mount and register handlers cleanly
          await new Promise((r) => setTimeout(r, 260));
          continue;
        }

        const handlers = getMergedHandlers();

        if (
          action.type === "switch_workbench_tab" &&
          typeof payload.tab === "string"
        ) {
          handlers.setActiveWorkbenchTab?.(payload.tab);
        } else if (
          action.type === "switch_eee_tab" &&
          typeof payload.tab === "string"
        ) {
          handlers.setEEEAnalysisTab?.(payload.tab);
        } else if (
          action.type === "load_netlist_to_canvas" &&
          payload.circuit_json
        ) {
          handlers.applyNetlistToCanvas?.(
            payload.circuit_json as CircuitDefinition
          );
        } else if (
          action.type === "load_eee_circuit_to_canvas" &&
          payload.circuit_json
        ) {
          handlers.applyEEECircuitToCanvas?.(
            payload.circuit_json as EEECircuitDefinition,
            typeof payload.title === "string" ? payload.title : undefined,
            typeof payload.eee_circuit_id === "string"
              ? payload.eee_circuit_id
              : null,
            (payload.sim_result as EEESimulationResponse | undefined) || null
          );
        } else if (
          action.type === "set_eee_simulation_result" &&
          payload.sim_result
        ) {
          handlers.setEEESimResult?.(payload.sim_result as EEESimulationResponse);
        } else if (
          action.type === "set_eee_flow_mode" &&
          typeof payload.mode === "string"
        ) {
          handlers.setEEEFlowMode?.(
            payload.mode as "conventional" | "electron" | "toggle"
          );
        } else if (action.type === "filter_history") {
          handlers.setHistoryFilter?.({
            status: typeof payload.status === "string" ? payload.status : undefined,
            run_type:
              typeof payload.run_type === "string" ? payload.run_type : undefined,
            circuit_id:
              typeof payload.circuit_id === "string" ? payload.circuit_id : undefined,
          });
        } else if (
          action.type === "search_dashboard" &&
          typeof payload.query === "string"
        ) {
          handlers.setDashboardSearch?.(payload.query);
        } else if (action.type === "filter_eee_learning") {
          handlers.setLearningFilter?.({
            subject:
              typeof payload.subject === "string" ? payload.subject : undefined,
            experiment_id:
              typeof payload.experiment_id === "string"
                ? payload.experiment_id
                : undefined,
            run_inline: Boolean(payload.run_inline),
          });
        } else if (action.type === "set_live_signals" && payload.node_values) {
          handlers.setLiveSignals?.(
            payload.node_values as Record<string, number>
          );
        } else if (action.type === "set_theme") {
          if (payload.theme === "dark" || payload.theme === "light") {
            setTheme(payload.theme);
          } else {
            toggleTheme();
          }
        } else if (action.type === "modal_action") {
          if (payload.action === "open_json_modal") {
            handlers.setJsonModalOpen?.(true);
          } else if (payload.action === "close_json_modal") {
            handlers.setJsonModalOpen?.(false);
          } else if (payload.action === "open_import_modal") {
            handlers.setImportModalOpen?.(true);
          } else if (payload.action === "close_import_modal") {
            handlers.setImportModalOpen?.(false);
          }
        } else if (action.type === "canvas_action") {
          if (payload.action === "auto_layout") {
            handlers.autoLayoutCanvas?.();
          } else if (payload.action === "validate_canvas") {
            await handlers.validateCanvas?.();
          }
        } else if (action.type === "menu_action") {
          handlers.setMobileDrawerOpen?.(payload.action === "open");
        } else if (action.type === "download_pdf" && payload.circuit_id) {
          try {
            const rawBody = (payload.request_body || {}) as Partial<PdfReportOptions>;
            const reqBody: PdfReportOptions = {
              title: rawBody.title || "Circuit Verification Audit Report",
              include_truth_table: rawBody.include_truth_table ?? true,
              include_fault_analysis: rawBody.include_fault_analysis ?? true,
              include_simplification: rawBody.include_simplification ?? true,
              include_timing_analysis: rawBody.include_timing_analysis ?? true,
              max_truth_table_rows: rawBody.max_truth_table_rows ?? 64,
            };
            const { blob, fileName } = await reportsApi.downloadPdfReport(
              String(payload.circuit_id),
              reqBody
            );
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = fileName;
            a.click();
            URL.revokeObjectURL(url);
          } catch {
            // Ignored if popup blocked; report was already generated in DB
          }
        } else if (
          action.type === "download_csv" &&
          typeof payload.content === "string"
        ) {
          const blob = new Blob([payload.content], {
            type: "text/csv;charset=utf-8;",
          });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = String(payload.file_name || "truth_table.csv");
          a.click();
          URL.revokeObjectURL(url);
        } else if (action.type === "refresh_agent_settings") {
          await refreshAgentState();
        } else if (action.type === "refresh_data") {
          await Promise.all([
            handlers.reloadDashboard?.(),
            handlers.reloadHistory?.(),
            handlers.reloadAnalytics?.(),
          ]);
        } else if (action.type === "conversation_cleared") {
          setMessages([]);
          await refreshAgentState();
        }
      }
    },
    [
      getMergedHandlers,
      navigate,
      refreshAgentState,
      setTheme,
      toggleTheme,
    ]
  );

  const confirmPending = useCallback(
    async (token: string, approved: boolean) => {
      setVisualState("executing");
      setStatusDetail(approved ? "Executing confirmed action..." : "Cancelling action...");
      setErrorMessage(null);
      try {
        const res = await agentApi.confirmAction({
          confirmation_token: token,
          approved,
          conversation_id: activeConvIdRef.current,
        });
        setPendingConfirmations((prev) =>
          prev.filter((p) => p.confirmation_token !== token)
        );
        await applyUIActions(res.ui_actions);
        await refreshAgentState();
        setVisualState("completed");
        setStatusDetail(res.message);
        if (res.spoken_text) {
          speakText(res.spoken_text);
        }
      } catch (err) {
        const msg = extractApiErrorMessage(err);
        setErrorMessage(msg);
        setVisualState("error");
        setStatusDetail("Confirmation failed");
      }
    },
    [applyUIActions, refreshAgentState, speakText]
  );

  const sendCommand = useCallback(
    async (rawText: string, mode: "text" | "voice" = "text") => {
      const text = rawText.trim();
      if (!text) return;

      // Interrupt any active TTS immediately when a new command arrives
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }

      // Check verbal confirmation / cancellation if a confirmation prompt is waiting
      const pendingList = pendingConfirmRef.current;
      if (pendingList.length > 0) {
        const lower = text.toLowerCase();
        if (/^(yes|confirm|approve|proceed|delete it|do it)\b/.test(lower)) {
          await confirmPending(pendingList[0].confirmation_token, true);
          return;
        }
        if (/^(no|cancel|abort|nevermind|don't|stop)\b/.test(lower)) {
          await confirmPending(pendingList[0].confirmation_token, false);
          return;
        }
      }

      setPanelOpen(true);
      setPanelMinimized(false);
      setErrorMessage(null);
      setSteps([]);

      const taskId = `task_${Date.now().toString(36)}_${Math.random()
        .toString(36)
        .slice(2, 8)}`;
      activeTaskIdRef.current = taskId;

      const controller = new AbortController();
      abortControllerRef.current = controller;

      // Optimistically show user message in conversation feed
      const tempUserMsg: AgentMessageResponse = {
        id: `temp_user_${Date.now()}`,
        conversation_id: activeConvIdRef.current || "pending",
        role: "user",
        content: text,
        input_mode: mode,
        tool_calls_json: [],
        ui_actions_json: [],
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, tempUserMsg]);

      setVisualState("processing");
      setStatusDetail("Understanding command & planning actions...");

      const handlers = getMergedHandlers();
      const liveDigital = handlers.getDigitalCircuitJson?.();
      const liveEEE = handlers.getEEECircuitJson?.();
      try {
        const res: AgentCommandResponse = await agentApi.sendCommand(
          {
            command: text,
            conversation_id: activeConvIdRef.current,
            input_mode: mode,
            task_id: taskId,
            ui_context: {
              current_route: location.pathname,
              active_circuit_id: handlers.activeCircuitId || null,
              active_circuit_name: handlers.activeCircuitName || null,
              active_workbench_tab: handlers.activeWorkbenchTab || null,
              active_eee_analysis_tab: handlers.activeEEEAnalysisTab || null,
              active_circuit_json:
                (liveDigital as unknown as Record<string, unknown>) || null,
              active_eee_circuit_json:
                (liveEEE as unknown as Record<string, unknown>) || null,
            },
          },
          controller.signal
        );

        activeTaskIdRef.current = null;
        abortControllerRef.current = null;
        setActiveConversationId(res.conversation_id);
        setSteps(res.steps);
        setPendingConfirmations(res.pending_confirmations);

        if (res.ui_actions.length > 0) {
          setVisualState("executing");
          setStatusDetail("Operating website workspace...");
          await applyUIActions(res.ui_actions);
        }

        // Refresh full persisted message list & conversations
        const msgRes = await agentApi.getMessages(res.conversation_id);
        setMessages(msgRes.messages);
        const convList = await agentApi.listConversations();
        setConversations(convList.items);

        setVisualState("completed");
        setStatusDetail(
          res.steps.length > 0
            ? `Completed ${res.steps.length} step(s)`
            : "Completed"
        );

        speakText(res.spoken_text, {
          followUpListen: mode === "voice" && res.pending_confirmations.length === 0,
        });
      } catch (err) {
        activeTaskIdRef.current = null;
        abortControllerRef.current = null;
        if ((err as { name?: string })?.name === "CanceledError") {
          setVisualState("idle");
          setStatusDetail("Task cancelled");
          return;
        }
        const msg = extractApiErrorMessage(err);
        setErrorMessage(msg);
        setVisualState("error");
        setStatusDetail("Action encountered an error");
        if (mode === "voice") {
          speakText(msg);
        }
      }
    },
    [
      applyUIActions,
      confirmPending,
      getMergedHandlers,
      location.pathname,
      speakText,
    ]
  );

  const startRecognitionEngine = useCallback(
    (mode: "wake" | "command") => {
      const Ctor = getSpeechRecognitionCtor();
      if (!Ctor) {
        setErrorMessage(
          "Speech Recognition is not supported in this browser. Try Chrome/Edge or use text input."
        );
        return;
      }

      speechSessionIdRef.current += 1;
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }

      if (recognitionRef.current) {
        try {
          recognitionRef.current.onend = null;
          recognitionRef.current.onresult = null;
          recognitionRef.current.onerror = null;
          recognitionRef.current.abort();
        } catch {
          // ignore
        }
        recognitionRef.current = null;
      }

      listeningModeRef.current = mode;
      const rec = new Ctor();
      recognitionRef.current = rec;
      rec.continuous = mode === "wake";
      rec.interimResults = true;
      rec.lang = (settingsRef.current?.language || "en-US").replace("_", "-");

      let receivedFinal = false;

      if (mode === "command") {
        setIsListening(true);
        setWakeListening(false);
        setVisualState("listening");
        setStatusDetail("Listening for your command...");
        startSpeechPulse(0.28);
      } else {
        setIsListening(false);
        setWakeListening(true);
        startSpeechPulse(0.14);
        if (visualStateRef.current === "idle" || visualStateRef.current === "completed") {
          setStatusDetail(
            `Listening for wake phrase "Hey ${settingsRef.current?.agent_name || "Nova"}"`
          );
        }
      }

      rec.onaudiostart = () => {
        setMicPermission("granted");
      };
      rec.onspeechstart = () => {
        startSpeechPulse(0.5);
      };
      rec.onspeechend = () => {
        startSpeechPulse(0.15);
      };

      rec.onresult = (event: BrowserSpeechRecognitionEvent) => {
        let interim = "";
        let finalChunk = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const piece = event.results[i][0]?.transcript || "";
          if (event.results[i].isFinal) {
            finalChunk += `${piece} `;
          } else {
            interim += piece;
          }
        }
        setInterimTranscript(interim.trim());

        const cleanedFinal = finalChunk.trim();
        if (!cleanedFinal) return;

        receivedFinal = true;
        setInterimTranscript("");
        const cfg = settingsRef.current;
        const agentName = cfg?.agent_name || "Nova";

        if (listeningModeRef.current === "wake") {
          const parsed = parseWakePhrase(cleanedFinal, agentName);
          if (!parsed.triggered) return;

          setPanelOpen(true);
          setPanelMinimized(false);
          if (!parsed.trailingCommand) {
            const greet = `Hello! I am ${agentName}. How can I help you today?`;
            setMessages((prev) => [
              ...prev,
              {
                id: `wake_u_${Date.now()}`,
                conversation_id: activeConvIdRef.current || "wake",
                role: "user",
                content: cleanedFinal,
                input_mode: "voice",
                tool_calls_json: [],
                ui_actions_json: [],
                created_at: new Date().toISOString(),
              },
              {
                id: `wake_a_${Date.now()}`,
                conversation_id: activeConvIdRef.current || "wake",
                role: "assistant",
                content: greet,
                input_mode: "voice",
                tool_calls_json: [],
                ui_actions_json: [],
                created_at: new Date().toISOString(),
              },
            ]);
            speakText(greet, { followUpListen: true, forceSpeak: true });
          } else {
            void sendCommand(parsed.trailingCommand, "voice");
          }
          return;
        }

        if (listeningModeRef.current === "command") {
          const lower = cleanedFinal.toLowerCase();
          if (/^(stop listening|go to sleep|goodbye|exit voice)$/.test(lower)) {
            wakeActiveDesiredRef.current = false;
            stopRecognitionEngine();
            setVisualState("idle");
            setStatusDetail("Ready");
            return;
          }
          setIsListening(false);
          stopAudioMeter();
          try {
            rec.onend = null;
            rec.stop();
          } catch {
            // ignore
          }
          recognitionRef.current = null;
          void sendCommand(cleanedFinal, "voice");
        }
      };

      rec.onerror = (event: BrowserSpeechRecognitionErrorEvent) => {
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          wakeActiveDesiredRef.current = false;
          setMicPermission("denied");
          setErrorMessage(
            "Microphone permission was denied. Allow microphone access in browser settings or use text input."
          );
          stopRecognitionEngine();
          setVisualState("error");
          return;
        }
        if (event.error === "audio-capture") {
          wakeActiveDesiredRef.current = false;
          setErrorMessage(
            "No active microphone input device was captured. Check macOS Sound Input permissions and retry."
          );
          stopRecognitionEngine();
          setVisualState("error");
          return;
        }
        if (event.error === "network") {
          setErrorMessage(
            "Browser speech recognition service could not connect. Verify internet access or use Chrome/Edge."
          );
          stopRecognitionEngine();
          setVisualState("error");
          return;
        }
        if (event.error === "no-speech" && listeningModeRef.current === "command") {
          if (settingsRef.current?.wake_word_enabled && wakeActiveDesiredRef.current) {
            startRecognitionEngine("wake");
          } else {
            stopRecognitionEngine();
            setVisualState("idle");
            setStatusDetail("Ready");
          }
        }
      };

      rec.onend = () => {
        if (listeningModeRef.current === "wake") {
          setTimeout(() => {
            if (
              listeningModeRef.current === "wake" &&
              wakeActiveDesiredRef.current &&
              visualStateRef.current !== "speaking"
            ) {
              startRecognitionEngine("wake");
            }
          }, 260);
        } else if (listeningModeRef.current === "command") {
          setIsListening(false);
          stopAudioMeter();
          if (!receivedFinal) {
            if (settingsRef.current?.wake_word_enabled && wakeActiveDesiredRef.current) {
              startRecognitionEngine("wake");
            } else {
              listeningModeRef.current = "off";
              if (visualStateRef.current === "listening") {
                setVisualState("idle");
                setStatusDetail("Ready");
              }
            }
          }
        }
      };

      try {
        rec.start();
      } catch {
        stopAudioMeter();
      }
    },
    [sendCommand, speakText, startSpeechPulse, stopAudioMeter, stopRecognitionEngine]
  );

  startListeningInternalRef.current = startRecognitionEngine;

  const startListening = useCallback(() => {
    setErrorMessage(null);
    interruptSpeech();
    startRecognitionEngine("command");
  }, [interruptSpeech, startRecognitionEngine]);

  const stopListening = useCallback(() => {
    if (settingsRef.current?.wake_word_enabled && wakeActiveDesiredRef.current) {
      startRecognitionEngine("wake");
    } else {
      wakeActiveDesiredRef.current = false;
      stopRecognitionEngine();
      setVisualState("idle");
      setStatusDetail("Ready");
    }
  }, [startRecognitionEngine, stopRecognitionEngine]);

  const toggleWakeWordListener = useCallback(() => {
    if (wakeListening || wakeActiveDesiredRef.current) {
      wakeActiveDesiredRef.current = false;
      stopRecognitionEngine();
      setVisualState("idle");
      setStatusDetail("Wake-word listener paused");
    } else {
      wakeActiveDesiredRef.current = true;
      startRecognitionEngine("wake");
    }
  }, [startRecognitionEngine, stopRecognitionEngine, wakeListening]);

  const stopCurrentTask = useCallback(async () => {
    interruptSpeech();
    stopRecognitionEngine();
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (activeTaskIdRef.current) {
      const tid = activeTaskIdRef.current;
      activeTaskIdRef.current = null;
      try {
        await agentApi.cancelTask(tid);
      } catch {
        // ignore cancel network error
      }
    }
    setVisualState("idle");
    setStatusDetail("Stopped by user");
  }, [interruptSpeech, stopRecognitionEngine]);

  const requestMicPermission = useCallback(async (): Promise<MicPermissionState> => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setMicPermission("unsupported");
      return "unsupported";
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
      setMicPermission("granted");
      return "granted";
    } catch {
      setMicPermission("denied");
      return "denied";
    }
  }, []);

  const updateAgentSettings = useCallback(
    async (payload: AgentSettingsUpdatePayload) => {
      const updated = await agentApi.updateSettings(payload);
      setSettings(updated);
      const st = await agentApi.getStatus();
      setStatus(st);
      if (!updated.wake_word_enabled && listeningModeRef.current === "wake") {
        stopRecognitionEngine();
      }
      return updated;
    },
    [stopRecognitionEngine]
  );

  const selectConversation = useCallback(async (conversationId: string) => {
    setActiveConversationId(conversationId);
    const res = await agentApi.getMessages(conversationId);
    setMessages(res.messages);
  }, []);

  const startNewConversation = useCallback(async () => {
    const conv = await agentApi.createConversation("Assistant Session");
    setActiveConversationId(conv.id);
    setMessages([]);
    setSteps([]);
    setPendingConfirmations([]);
    const list = await agentApi.listConversations();
    setConversations(list.items);
  }, []);

  const deleteConversation = useCallback(
    async (conversationId: string) => {
      await agentApi.deleteConversation(conversationId);
      const list = await agentApi.listConversations();
      setConversations(list.items);
      if (activeConvIdRef.current === conversationId) {
        const next = list.items[0]?.id || null;
        setActiveConversationId(next);
        if (next) {
          const msgRes = await agentApi.getMessages(next);
          setMessages(msgRes.messages);
        } else {
          setMessages([]);
        }
      }
    },
    []
  );

  return (
    <AgentContext.Provider
      value={{
        settings,
        status,
        visualState,
        statusDetail,
        panelOpen,
        panelMinimized,
        conversations,
        activeConversationId,
        messages,
        steps,
        pendingConfirmations,
        errorMessage,
        interimTranscript,
        isListening,
        wakeListening,
        audioLevel,
        speechSupported,
        micPermission,
        availableVoices,
        openPanel: () => {
          setPanelOpen(true);
          setPanelMinimized(false);
        },
        closePanel: () => setPanelOpen(false),
        toggleMinimize: () => setPanelMinimized((prev) => !prev),
        refreshAgentState,
        updateAgentSettings,
        sendCommand,
        confirmPending,
        stopCurrentTask,
        interruptSpeech,
        startListening,
        stopListening,
        toggleWakeWordListener,
        requestMicPermission,
        previewVoice,
        selectConversation,
        startNewConversation,
        deleteConversation,
        clearError: () => setErrorMessage(null),
        registerUIHandlers,
      }}
    >
      {children}
    </AgentContext.Provider>
  );
};

export function useAgent(): AgentContextValue {
  const ctx = useContext(AgentContext);
  if (!ctx) {
    throw new Error("useAgent must be used inside an AgentProvider");
  }
  return ctx;
}
