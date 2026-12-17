"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Menu, SendHorizontal, Sparkles, X } from "lucide-react";
import {
  type ArchiveStats,
  type ChatFilters,
  type ChatMessageItem,
  fetchArchiveStats,
  getOrCreateSessionId,
  resetSessionId,
  streamChat,
} from "@/lib/api";
import { FilterSidebar } from "./FilterSidebar";
import { MessageBubble } from "./MessageBubble";

const STARTER_PROMPTS = [
  "چه ابزارهایی برای مانیتورینگ Postgres یا Docker در کانال معرفی شده؟",
  "خلاصهٔ نکات مهم Vite و ابزارهای بیلد جاوااسکریپت چیست؟",
  "آموزش نصب و راه‌اندازی داکر در لینوکس چطور توضیح داده شده؟",
];

export function ChatWindow() {
  const [sessionId, setSessionId] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [filters, setFilters] = useState<ChatFilters>({
    year: null,
    content_types: [],
  });
  const [stats, setStats] = useState<ArchiveStats | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setSessionId(getOrCreateSessionId());
    fetchArchiveStats()
      .then(setStats)
      .catch(() => {
        /* Backend might not be started yet */
      });
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isStreaming]);

  const handleNewChat = () => {
    const fresh = resetSessionId();
    setSessionId(fresh);
    setMessages([]);
    setSidebarOpen(false);
  };

  const handleSend = async (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    if (!text || isStreaming) return;

    const activeSid = sessionId || getOrCreateSessionId();
    if (!sessionId) setSessionId(activeSid);

    const userMsg: ChatMessageItem = {
      id: `u-${Date.now()}`,
      role: "user",
      content: text,
    };
    const assistantId = `a-${Date.now()}`;
    const placeholder: ChatMessageItem = {
      id: assistantId,
      role: "assistant",
      content: "",
      sources: [],
    };

    setMessages((prev) => [...prev, userMsg, placeholder]);
    if (!overrideText) setInput("");
    setIsStreaming(true);

    await streamChat(text, activeSid, filters, {
      onToken: (tok) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: m.content + tok } : m
          )
        );
      },
      onSources: (sources, metadata, returnedSid) => {
        if (returnedSid && returnedSid !== activeSid) {
          setSessionId(returnedSid);
        }
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, sources, metadata } : m
          )
        );
      },
      onError: (err) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: `خطا در ارتباط با سرور: ${err.message}`,
                }
              : m
          )
        );
      },
    });

    setIsStreaming(false);
  };

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[#090d16]">
      {/* Desktop Sidebar */}
      <div className="hidden w-80 shrink-0 lg:block">
        <FilterSidebar
          stats={stats}
          filters={filters}
          onChangeFilters={setFilters}
          onNewChat={handleNewChat}
        />
      </div>

      {/* Mobile Drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-80 max-w-[85vw] bg-slate-950">
            <FilterSidebar
              stats={stats}
              filters={filters}
              onChangeFilters={setFilters}
              onNewChat={handleNewChat}
            />
          </div>
          <button
            type="button"
            aria-label="بستن منو"
            className="flex-1 bg-black/60"
            onClick={() => setSidebarOpen(false)}
          />
        </div>
      )}

      {/* Main Chat Area */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-800/80 bg-slate-950/70 px-4 py-3 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              className="rounded-lg border border-slate-800 p-2 text-slate-300 hover:bg-slate-800 lg:hidden"
              aria-label="باز کردن فیلترها"
            >
              {sidebarOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
            <div>
              <h1 className="text-base font-bold text-slate-100">
                دستیار هوشمند DevTwitter AI
              </h1>
              <p className="text-xs text-slate-400">
                جستجوی معنایی و چندرسانه‌ای در آرشیو مهندسی نرم‌افزار
              </p>
            </div>
          </div>

          {filters.year && (
            <span className="rounded-full border border-sky-500/40 bg-sky-500/15 px-3 py-1 text-xs text-sky-300">
              سال {filters.year}
            </span>
          )}
        </header>

        <div className="flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto max-w-4xl space-y-6">
            {messages.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-12 text-center">
                <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-sky-500/30 bg-sky-500/10 text-sky-400">
                  <Sparkles className="h-7 w-7" />
                </div>
                <h2 className="text-xl font-bold text-slate-100">
                  از آرشیو DevTwitter بپرسید
                </h2>
                <p className="mt-2 max-w-lg text-sm leading-6 text-slate-400">
                  سؤالات فنی خود را به فارسی یا انگلیسی بپرسید تا پاسخ مستند همراه با لینک مستقیم به پست‌های اصلی و مقالات مرتبط دریافت کنید.
                </p>

                <div className="mt-6 grid w-full max-w-2xl gap-2.5 sm:grid-cols-3">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt)}
                      className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-right text-xs leading-5 text-slate-300 transition hover:border-sky-500/40 hover:bg-slate-900"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg, idx) => (
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  isStreaming={isStreaming && idx === messages.length - 1}
                />
              ))
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        <footer className="border-t border-slate-800/80 bg-slate-950/80 p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="mx-auto flex max-w-4xl items-end gap-2"
          >
            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              placeholder="سؤال فنی خود را بنویسید... (Enter برای ارسال)"
              className="max-h-36 min-h-[48px] flex-1 resize-none rounded-xl border border-slate-800 bg-slate-900 px-4 py-3 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={isStreaming || !input.trim()}
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-sky-600 text-white transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
              aria-label="ارسال پیام"
            >
              {isStreaming ? (
                <Loader2 className="h-5 w-5 animate-spin" />
              ) : (
                <SendHorizontal className="h-5 w-5 rotate-180" />
              )}
            </button>
          </form>
        </footer>
      </main>
    </div>
  );
}
