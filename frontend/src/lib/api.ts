export const BASE_PATH = (process.env.NEXT_PUBLIC_BASE_PATH || "").replace(
  /\/+$/,
  ""
);

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

export interface SourceItem {
  message_id: number;
  year: number;
  date_iso: string;
  telegram_url: string;
  content_types: string[];
  external_urls: string[];
  snippet: string;
  relevance_pct?: number | null;
  matched_excerpt?: string | null;
}

export interface QuotaStatus {
  mode: "free" | "byok" | "owner" | "telegram";
  limit: number | null;
  used: number;
  remaining: number | null;
  reset_at_iso: string;
  reset_in_seconds: number;
  owner_valid: boolean;
}

export interface GeminiModelOption {
  id: string;
  display_name: string;
  description?: string;
  input_token_limit?: number | null;
  output_token_limit?: number | null;
}

export interface PostReplyItem {
  message_id: number;
  date_iso: string;
  clean_text: string;
}

export interface PostDetail {
  message_id: number;
  year: number;
  date_iso: string;
  telegram_url: string;
  reply_to_message_id: number | null;
  child_reply_ids: number[];
  replies: PostReplyItem[];
  forwarded_from: string | null;
  hashtags: string[];
  external_urls: string[];
  content_types: string[];
  reaction_score: number;
  clean_text: string;
  reply_context: string;
  correction_notes: string;
}

export interface QueryMetadata {
  intent?: string;
  standalone_query?: string;
  abstained?: boolean;
  top_rerank_score?: number;
  reranker_used?: string;
  query_analysis_ms?: number;
  retrieval_ms?: number;
  ttft_ms?: number;
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceItem[];
  metadata?: QueryMetadata;
  isError?: boolean;
  appliedFilters?: ChatFilters;
}

export interface StoredSessionSummary {
  sessionId: string;
  title: string;
  updatedAt: string;
  pinned?: boolean;
  messages: ChatMessageItem[];
}

export interface ArchiveStats {
  total_posts: number;
  years: Array<{ year: number; count: number }>;
  content_types: Record<string, number>;
  last_sync_at: string | null;
}

export interface PopularQuestionItem {
  query: string;
  label: string;
  count: number;
}

export interface ChatFilters {
  year?: number | null;
  years?: number[];
  content_types?: string[];
}

export type KeyStorageMode = "local" | "session";

const SESSION_KEY = "devtwitter_session_id";
const HISTORY_KEY = "devtwitter_recent_sessions_v1";
const PREFS_KEY = "devtwitter_ui_prefs_v2";
const BYOK_KEY_NAME = "devtwitter_gemini_key";
const BYOK_MODEL_NAME = "devtwitter_gemini_model";
const BYOK_STORAGE_MODE = "devtwitter_byok_storage";
const OWNER_KEY_NAME = "devtwitter_owner_key";

export function getOrCreateSessionId(): string {
  if (typeof window === "undefined") return "";
  let sid = window.localStorage.getItem(SESSION_KEY);
  if (!sid) {
    sid = crypto.randomUUID();
    window.localStorage.setItem(SESSION_KEY, sid);
  }
  return sid;
}

export function setActiveSessionId(sid: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(SESSION_KEY, sid);
}

export function resetSessionId(): string {
  const sid = crypto.randomUUID();
  if (typeof window !== "undefined") {
    window.localStorage.setItem(SESSION_KEY, sid);
  }
  return sid;
}

export function formatResetTimeFa(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const hrsFa = String(hrs).padStart(2, "0").replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
  const minsFa = String(mins).padStart(2, "0").replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);
  return `${hrsFa}:${minsFa}`;
}

function _persistSessions(list: StoredSessionSummary[]): StoredSessionSummary[] {
  const sorted = [...list].sort((a, b) => {
    if (Boolean(a.pinned) !== Boolean(b.pinned)) return a.pinned ? -1 : 1;
    return b.updatedAt.localeCompare(a.updatedAt);
  });
  const trimmed = sorted.slice(0, 30);
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(HISTORY_KEY, JSON.stringify(trimmed));
    } catch {
      /* Ignore storage quota errors */
    }
  }
  return trimmed;
}

export function loadStoredSessions(): StoredSessionSummary[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(HISTORY_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    return [...parsed].sort((a, b) => {
      if (Boolean(a.pinned) !== Boolean(b.pinned)) return a.pinned ? -1 : 1;
      return String(b.updatedAt || "").localeCompare(String(a.updatedAt || ""));
    });
  } catch {
    return [];
  }
}

export function saveStoredSession(summary: StoredSessionSummary): StoredSessionSummary[] {
  if (typeof window === "undefined") return [];
  const current = loadStoredSessions();
  const existing = current.find((s) => s.sessionId === summary.sessionId);
  const merged: StoredSessionSummary = {
    ...summary,
    title: existing?.title && existing.title !== summary.title ? existing.title : summary.title,
    pinned: summary.pinned ?? existing?.pinned ?? false,
  };
  const rest = current.filter((s) => s.sessionId !== summary.sessionId);
  return _persistSessions([merged, ...rest]);
}

export function togglePinStoredSession(sessionId: string): StoredSessionSummary[] {
  const current = loadStoredSessions();
  return _persistSessions(
    current.map((s) => (s.sessionId === sessionId ? { ...s, pinned: !s.pinned } : s))
  );
}

export function renameStoredSession(sessionId: string, newTitle: string): StoredSessionSummary[] {
  const clean = newTitle.trim();
  if (!clean) return loadStoredSessions();
  const current = loadStoredSessions();
  return _persistSessions(
    current.map((s) => (s.sessionId === sessionId ? { ...s, title: clean } : s))
  );
}

export function deleteStoredSession(sessionId: string): StoredSessionSummary[] {
  const current = loadStoredSessions();
  return _persistSessions(current.filter((s) => s.sessionId !== sessionId));
}

export function clearAllStoredSessions(): StoredSessionSummary[] {
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(HISTORY_KEY);
  }
  return [];
}

export function exportChatToMarkdown(title: string, messages: ChatMessageItem[]): string {
  const lines: string[] = [`# ${title || "DevTwitter AI Conversation"}`, ""];
  for (const msg of messages) {
    if (msg.role === "user") {
      lines.push(`## سوال کاربر`, "", msg.content, "");
    } else {
      lines.push(`## پاسخ DevTwitter AI`, "", msg.content, "");
      if (msg.sources && msg.sources.length > 0) {
        lines.push("### منابع");
        for (const s of msg.sources) {
          lines.push(`- [Post #${s.message_id}](${s.telegram_url}) (${s.date_iso.slice(0, 10)})`);
        }
        lines.push("");
      }
    }
    lines.push("---", "");
  }
  return lines.join("\n");
}

export function loadUiPrefs(): { theme: "dark" | "light"; sidebarCollapsed: boolean } {
  if (typeof window === "undefined") {
    return { theme: "dark", sidebarCollapsed: false };
  }
  try {
    const raw = window.localStorage.getItem(PREFS_KEY);
    if (!raw) return { theme: "dark", sidebarCollapsed: false };
    const parsed = JSON.parse(raw);
    return {
      theme: parsed.theme === "light" ? "light" : "dark",
      sidebarCollapsed: Boolean(parsed.sidebarCollapsed),
    };
  } catch {
    return { theme: "dark", sidebarCollapsed: false };
  }
}

export function saveUiPrefs(prefs: { theme: "dark" | "light"; sidebarCollapsed: boolean }): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
  } catch {
    /* Ignore */
  }
}

export function loadAuthSettings(): {
  geminiApiKey: string;
  geminiModel: string;
  byokStorage: KeyStorageMode;
  ownerKey: string;
} {
  if (typeof window === "undefined") {
    return { geminiApiKey: "", geminiModel: "", byokStorage: "local", ownerKey: "" };
  }
  const mode = (window.localStorage.getItem(BYOK_STORAGE_MODE) === "session" ? "session" : "local") as KeyStorageMode;
  const geminiApiKey =
    (mode === "session"
      ? window.sessionStorage.getItem(BYOK_KEY_NAME)
      : window.localStorage.getItem(BYOK_KEY_NAME)) ||
    window.sessionStorage.getItem(BYOK_KEY_NAME) ||
    window.localStorage.getItem(BYOK_KEY_NAME) ||
    "";
  const geminiModel = window.localStorage.getItem(BYOK_MODEL_NAME) || "";
  const ownerKey =
    window.sessionStorage.getItem(OWNER_KEY_NAME) ||
    window.localStorage.getItem(OWNER_KEY_NAME) ||
    "";
  return { geminiApiKey, geminiModel, byokStorage: mode, ownerKey };
}

export function saveByokSettings(
  geminiApiKey: string,
  geminiModel: string,
  storageMode: KeyStorageMode
): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(BYOK_STORAGE_MODE, storageMode);
  window.localStorage.removeItem(BYOK_KEY_NAME);
  window.sessionStorage.removeItem(BYOK_KEY_NAME);
  if (geminiApiKey.trim()) {
    const target = storageMode === "session" ? window.sessionStorage : window.localStorage;
    target.setItem(BYOK_KEY_NAME, geminiApiKey.trim());
  }
  if (geminiModel.trim()) {
    window.localStorage.setItem(BYOK_MODEL_NAME, geminiModel.trim());
  } else {
    window.localStorage.removeItem(BYOK_MODEL_NAME);
  }
}

export function saveOwnerKey(ownerKey: string): void {
  if (typeof window === "undefined") return;
  if (ownerKey.trim()) {
    window.sessionStorage.setItem(OWNER_KEY_NAME, ownerKey.trim());
  } else {
    window.sessionStorage.removeItem(OWNER_KEY_NAME);
    window.localStorage.removeItem(OWNER_KEY_NAME);
  }
}

export async function fetchArchiveStats(): Promise<ArchiveStats> {
  const res = await fetch(`${API_BASE_URL}/api/v1/stats`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Stats fetch failed: ${res.status}`);
  }
  return res.json();
}

export async function fetchPopularQuestions(limit = 3): Promise<PopularQuestionItem[]> {
  const res = await fetch(`${API_BASE_URL}/api/v1/popular-questions?limit=${limit}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Popular questions fetch failed: ${res.status}`);
  }
  const data = await res.json();
  return Array.isArray(data?.questions) ? data.questions : [];
}

export async function fetchQuotaStatus(opts?: {
  geminiApiKey?: string;
  ownerKey?: string;
}): Promise<QuotaStatus> {
  const headers: Record<string, string> = {};
  if (opts?.geminiApiKey?.trim()) headers["X-Gemini-Api-Key"] = opts.geminiApiKey.trim();
  if (opts?.ownerKey?.trim()) headers["X-Admin-Key"] = opts.ownerKey.trim();

  const res = await fetch(`${API_BASE_URL}/api/v1/quota`, {
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Quota fetch failed: ${res.status}`);
  }
  return res.json();
}

export async function fetchGeminiModels(geminiApiKey?: string): Promise<{
  source: string;
  default_model: string;
  models: GeminiModelOption[];
}> {
  const headers: Record<string, string> = {};
  if (geminiApiKey?.trim()) headers["X-Gemini-Api-Key"] = geminiApiKey.trim();

  const res = await fetch(`${API_BASE_URL}/api/v1/models`, {
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const errData = await res.json().catch(() => ({}));
    throw new Error(errData?.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchPostDetail(messageId: number): Promise<PostDetail> {
  const res = await fetch(`${API_BASE_URL}/api/v1/posts/${messageId}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Post #${messageId} fetch failed: ${res.status}`);
  }
  return res.json();
}

export async function deleteServerSession(sessionId: string): Promise<void> {
  if (!sessionId) return;
  try {
    await fetch(`${API_BASE_URL}/api/v1/sessions/${encodeURIComponent(sessionId)}`, {
      method: "DELETE",
    });
  } catch {
    /* Non-fatal if backend is offline */
  }
}

export async function streamChat(
  query: string,
  sessionId: string,
  filters: ChatFilters,
  callbacks: {
    onToken: (text: string) => void;
    onSources: (
      sources: SourceItem[],
      metadata: QueryMetadata,
      sessionId: string,
      quota?: QuotaStatus
    ) => void;
    onQuotaExceeded?: (detail: { message?: string; reset_in_seconds?: number }) => void;
    onError: (err: Error) => void;
  },
  auth?: {
    geminiApiKey?: string;
    geminiModel?: string;
    ownerKey?: string;
    signal?: AbortSignal;
  }
): Promise<void> {
  try {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (auth?.geminiApiKey?.trim()) headers["X-Gemini-Api-Key"] = auth.geminiApiKey.trim();
    if (auth?.geminiModel?.trim()) headers["X-Gemini-Model"] = auth.geminiModel.trim();
    if (auth?.ownerKey?.trim()) headers["X-Admin-Key"] = auth.ownerKey.trim();

    const response = await fetch(`${API_BASE_URL}/api/v1/chat/stream`, {
      method: "POST",
      headers,
      signal: auth?.signal,
      body: JSON.stringify({
        query,
        session_id: sessionId || undefined,
        filters: {
          year: filters.year ?? null,
          years: filters.years ?? [],
          content_types: filters.content_types ?? [],
        },
      }),
    });

    if (response.status === 429) {
      const errBody = await response.json().catch(() => ({}));
      const detail = errBody?.detail;
      if (detail && typeof detail === "object" && detail.code === "quota_exceeded") {
        callbacks.onQuotaExceeded?.(detail);
        return;
      }
      throw new Error("تعداد درخواست‌ها بیش از حد مجاز است. لطفاً کمی صبر کنید.");
    }

    if (!response.ok || !response.body) {
      const errBody = await response.json().catch(() => ({}));
      throw new Error(errBody?.detail || `HTTP ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let currentEvent = "message";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";

      for (const rawLine of lines) {
        const line = rawLine.trimEnd();
        if (!line) continue;
        if (line.startsWith("event:")) {
          currentEvent = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          const payloadStr = line.slice(5).trim();
          if (!payloadStr) continue;
          const payload = JSON.parse(payloadStr);
          if (currentEvent === "token" && typeof payload.text === "string") {
            callbacks.onToken(payload.text);
          } else if (currentEvent === "sources") {
            callbacks.onSources(
              payload.sources ?? [],
              payload.query_metadata ?? {},
              payload.session_id ?? sessionId,
              payload.quota
            );
          } else if (currentEvent === "error") {
            callbacks.onError(new Error(payload.message || "خطای سرور"));
          }
        }
      }
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      return;
    }
    callbacks.onError(err instanceof Error ? err : new Error(String(err)));
  }
}
