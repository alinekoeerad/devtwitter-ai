export interface YearStat {
  year: number;
  count: number;
}

export interface ArchiveStats {
  total_posts: number;
  years: YearStat[];
  content_types: Record<string, number>;
  last_sync_at: string | null;
}

export interface SourceItem {
  message_id: number;
  year: number;
  date_iso: string;
  telegram_url: string;
  content_types: string[];
  external_urls: string[];
  snippet: string;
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

export interface ChatFilters {
  year?: number | null;
  content_types?: string[];
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceItem[];
  metadata?: QueryMetadata;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

const SESSION_STORAGE_KEY = "devtwitter_session_id";

export function getOrCreateSessionId(): string {
  if (typeof window === "undefined") {
    return "";
  }
  const existing = window.localStorage.getItem(SESSION_STORAGE_KEY);
  if (existing && /^[0-9a-f-]{36}$/i.test(existing)) {
    return existing;
  }
  const fresh = crypto.randomUUID();
  window.localStorage.setItem(SESSION_STORAGE_KEY, fresh);
  return fresh;
}

export function resetSessionId(): string {
  const fresh = crypto.randomUUID();
  if (typeof window !== "undefined") {
    window.localStorage.setItem(SESSION_STORAGE_KEY, fresh);
  }
  return fresh;
}

export async function fetchArchiveStats(): Promise<ArchiveStats> {
  const res = await fetch(`${API_BASE}/api/v1/stats`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Stats fetch failed: ${res.status}`);
  }
  return (await res.json()) as ArchiveStats;
}

export interface StreamHandlers {
  onToken: (text: string) => void;
  onSources: (
    sources: SourceItem[],
    metadata: QueryMetadata,
    sessionId: string
  ) => void;
  onError: (err: Error) => void;
}

export async function streamChat(
  query: string,
  sessionId: string,
  filters: ChatFilters,
  handlers: StreamHandlers
): Promise<void> {
  try {
    const bodyPayload: {
      query: string;
      session_id: string;
      filters?: { year?: number; content_types?: string[] };
    } = {
      query,
      session_id: sessionId,
    };

    if (filters.year || (filters.content_types && filters.content_types.length > 0)) {
      bodyPayload.filters = {
        ...(filters.year ? { year: filters.year } : {}),
        ...(filters.content_types && filters.content_types.length > 0
          ? { content_types: filters.content_types }
          : {}),
      };
    }

    const res = await fetch(`${API_BASE}/api/v1/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bodyPayload),
    });

    if (!res.ok || !res.body) {
      throw new Error(`Chat request failed (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";

      for (const block of blocks) {
        if (!block.trim()) continue;
        let eventName = "message";
        let dataLine = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLine += line.slice(5).trim();
          }
        }
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine);
        if (eventName === "token" && typeof parsed.text === "string") {
          handlers.onToken(parsed.text);
        } else if (eventName === "sources") {
          handlers.onSources(
            parsed.sources || [],
            parsed.query_metadata || {},
            parsed.session_id || sessionId
          );
        }
      }
    }
  } catch (err) {
    handlers.onError(err instanceof Error ? err : new Error(String(err)));
  }
}
