"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  KeyRound,
  Moon,
  PanelRight,
  Square,
  Sun,
} from "lucide-react";
import {
  type ArchiveStats,
  type ChatFilters,
  type ChatMessageItem,
  type KeyStorageMode,
  type QuotaStatus,
  type SourceItem,
  type StoredSessionSummary,
  fetchArchiveStats,
  fetchQuotaStatus,
  getOrCreateSessionId,
  loadAuthSettings,
  loadStoredSessions,
  loadUiPrefs,
  resetSessionId,
  saveByokSettings,
  saveOwnerKey,
  saveStoredSession,
  saveUiPrefs,
  setActiveSessionId,
  streamChat,
} from "@/lib/api";
import { ApiSettingsModal } from "./ApiSettingsModal";
import { DevTwitterLogo } from "./DevTwitterLogo";
import { FilterSidebar } from "./FilterSidebar";
import { MessageBubble } from "./MessageBubble";
import { PostInspectorDrawer } from "./PostInspectorDrawer";

const STARTER_PROMPTS = [
  {
    title: "ابزارهای مانیتورینگ Docker",
    subtitle: "معرفی ابزارهای سبک برای مشاهده لاگ و مصرف منابع کانتینرها",
    query: "چه ابزارهایی برای مانیتورینگ سبک کانتینرهای Docker در کانال معرفی شده؟",
  },
  {
    title: "نکات بهینه‌سازی Vite و بیلد",
    subtitle: "خلاصه تجربیات و ابزارهای سریع جاوااسکریپت در آرشیو",
    query: "خلاصه نکات مهم Vite و ابزارهای بیلد جاوااسکریپت در کانال چیست؟",
  },
];

const CONTENT_TYPE_CHIPS: Array<{ id: string; label: string }> = [
  { id: "link", label: "مقاله/وب" },
  { id: "photo", label: "تصویر" },
  { id: "video", label: "ویدیو" },
];

export function ChatWindow() {
  const [sessionId, setSessionId] = useState<string>("");
  const [sessions, setSessions] = useState<StoredSessionSummary[]>([]);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);

  const [filters, setFilters] = useState<ChatFilters>({
    year: null,
    content_types: [],
  });
  const [stats, setStats] = useState<ArchiveStats | null>(null);
  const [quota, setQuota] = useState<QuotaStatus | null>(null);

  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  const [activePostId, setActivePostId] = useState<number | null>(null);
  const [activeSources, setActiveSources] = useState<SourceItem[]>([]);
  const [apiModalOpen, setApiModalOpen] = useState(false);

  const [geminiApiKey, setGeminiApiKey] = useState("");
  const [geminiModel, setGeminiModel] = useState("");
  const [byokStorage, setByokStorage] = useState<KeyStorageMode>("local");
  const [ownerKey, setOwnerKey] = useState("");

  const bottomRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const heroInputRef = useRef<HTMLTextAreaElement>(null);
  const chatInputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const sid = getOrCreateSessionId();
    setSessionId(sid);
    setSessions(loadStoredSessions());

    const ui = loadUiPrefs();
    setTheme(ui.theme);
    setSidebarCollapsed(ui.sidebarCollapsed);
    document.documentElement.setAttribute("data-theme", ui.theme);

    const auth = loadAuthSettings();
    setGeminiApiKey(auth.geminiApiKey);
    setGeminiModel(auth.geminiModel);
    setByokStorage(auth.byokStorage);
    setOwnerKey(auth.ownerKey);

    fetchArchiveStats()
      .then(setStats)
      .catch(() => {});

    fetchQuotaStatus({
      geminiApiKey: auth.geminiApiKey,
      ownerKey: auth.ownerKey,
    })
      .then(setQuota)
      .catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isStreaming]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setSidebarCollapsed((prev) => {
          const next = !prev;
          saveUiPrefs({ theme, sidebarCollapsed: next });
          return next;
        });
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        handleNewChat();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [theme]);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    saveUiPrefs({ theme: next, sidebarCollapsed });
  };

  const toggleSidebar = () => {
    if (typeof window !== "undefined" && window.innerWidth < 1024) {
      setMobileSidebarOpen((v) => !v);
      return;
    }
    setSidebarCollapsed((prev) => {
      const next = !prev;
      saveUiPrefs({ theme, sidebarCollapsed: next });
      return next;
    });
  };

  const handleNewChat = () => {
    abortRef.current?.abort();
    const fresh = resetSessionId();
    setSessionId(fresh);
    setMessages([]);
    setActivePostId(null);
    setActiveSources([]);
    setMobileSidebarOpen(false);
    setTimeout(() => heroInputRef.current?.focus(), 60);
  };

  const handleSelectSession = (sess: StoredSessionSummary) => {
    abortRef.current?.abort();
    setActiveSessionId(sess.sessionId);
    setSessionId(sess.sessionId);
    setMessages(sess.messages);
    setActivePostId(null);
  };

  const toggleContentType = (ct: string) => {
    setFilters((prev) => {
      const current = prev.content_types ?? [];
      const next = current.includes(ct)
        ? current.filter((item) => item !== ct)
        : [...current, ct];
      return { ...prev, content_types: next };
    });
  };

  const persistMessagesToHistory = (sid: string, msgs: ChatMessageItem[]) => {
    const firstUser = msgs.find((m) => m.role === "user");
    if (!firstUser) return;
    const updated = saveStoredSession({
      sessionId: sid,
      title: firstUser.content.slice(0, 60),
      updatedAt: new Date().toISOString(),
      messages: msgs,
    });
    setSessions(updated);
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

    const nextBase = [...messages, userMsg, placeholder];
    setMessages(nextBase);
    if (!overrideText) {
      setInput("");
      if (chatInputRef.current) chatInputRef.current.style.height = "auto";
    }
    setIsStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    let latestMsgs = nextBase;

    await streamChat(
      text,
      activeSid,
      filters,
      {
        onToken: (tok) => {
          setMessages((prev) => {
            latestMsgs = prev.map((m) =>
              m.id === assistantId ? { ...m, content: m.content + tok } : m
            );
            return latestMsgs;
          });
        },
        onSources: (sources, metadata, returnedSid, updatedQuota) => {
          if (returnedSid && returnedSid !== activeSid) {
            setSessionId(returnedSid);
            setActiveSessionId(returnedSid);
          }
          if (updatedQuota) {
            setQuota(updatedQuota);
          }
          setMessages((prev) => {
            latestMsgs = prev.map((m) =>
              m.id === assistantId ? { ...m, sources, metadata } : m
            );
            return latestMsgs;
          });
        },
        onQuotaExceeded: () => {
          setMessages((prev) => prev.filter((m) => m.id !== assistantId && m.id !== userMsg.id));
          setQuota((q) => (q ? { ...q, remaining: 0 } : q));
          setApiModalOpen(true);
        },
        onError: (err) => {
          setMessages((prev) => {
            latestMsgs = prev.map((m) =>
              m.id === assistantId
                ? { ...m, content: `خطا در ارتباط با سرور: ${err.message}` }
                : m
            );
            return latestMsgs;
          });
        },
      },
      {
        geminiApiKey,
        geminiModel,
        ownerKey,
        signal: controller.signal,
      }
    );

    abortRef.current = null;
    setIsStreaming(false);
    persistMessagesToHistory(activeSid, latestMsgs);
  };

  const handleStopStream = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
  };

  const handleInspectPost = (postId: number, sourcesContext?: SourceItem[]) => {
    if (sourcesContext && sourcesContext.length > 0) {
      setActiveSources(sourcesContext);
    } else {
      const allSources = messages.flatMap((m) => m.sources ?? []);
      setActiveSources(allSources);
    }
    setActivePostId(postId);
  };

  const handleRegenerate = (assistantIdx: number) => {
    for (let i = assistantIdx - 1; i >= 0; i--) {
      if (messages[i].role === "user") {
        handleSend(messages[i].content);
        break;
      }
    }
  };

  const handleAutoGrow = (el: HTMLTextAreaElement) => {
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 144)}px`;
  };

  const availableYears = stats?.years?.map((y) => y.year) ?? [];
  const isHero = messages.length === 0;
  const isFreeExhausted = quota?.mode === "free" && quota.remaining === 0;

  const quotaHeaderText =
    quota?.mode === "owner"
      ? "مالک (نامحدود)"
      : quota?.mode === "byok"
      ? "کلید شخصی فعال"
      : quota
      ? `${(quota.remaining ?? 0).toLocaleString("fa-IR")}/${(quota.limit ?? 20).toLocaleString("fa-IR")} باقی‌مانده`
      : "سهمیه";

  const renderFilterChips = (compact = false) => (
    <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
      {compact && <span className="text-muted ml-0.5">فیلتر:</span>}
      <button
        type="button"
        onClick={() => setFilters((f) => ({ ...f, year: null }))}
        className={`chip px-2 py-0.5 rounded-lg ${filters.year === null ? "active" : ""}`}
      >
        همه سال‌ها
      </button>
      {availableYears.slice(0, 4).map((yr) => (
        <button
          key={yr}
          type="button"
          onClick={() => setFilters((f) => ({ ...f, year: f.year === yr ? null : yr }))}
          className={`chip px-2 py-0.5 rounded-lg ${filters.year === yr ? "active" : ""}`}
        >
          {yr.toLocaleString("fa-IR", { useGrouping: false })}
        </button>
      ))}
      <span className="h-3.5 w-px bg-[var(--border-subtle)] mx-0.5" />
      {CONTENT_TYPE_CHIPS.map((ct) => (
        <button
          key={ct.id}
          type="button"
          onClick={() => toggleContentType(ct.id)}
          className={`chip px-2 py-0.5 rounded-lg ${
            filters.content_types?.includes(ct.id) ? "active" : ""
          }`}
        >
          {ct.label}
        </button>
      ))}
    </div>
  );

  return (
    <div className="flex h-screen w-full overflow-hidden bg-app text-main">
      {/* Sidebar */}
      <FilterSidebar
        collapsed={sidebarCollapsed}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        activeSessionId={sessionId}
        sessions={sessions}
        onSelectSession={handleSelectSession}
        onNewChat={handleNewChat}
        stats={stats}
        quota={quota}
        onOpenApiModal={() => setApiModalOpen(true)}
      />

      {/* Main Workspace */}
      <div className="flex-1 flex flex-col min-w-0 h-full relative">
        {/* Top Header */}
        <header className="h-12 px-4 border-b border-subtle bg-header backdrop-blur flex items-center justify-between shrink-0 z-10">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleSidebar}
              className="btn-ghost p-1.5 rounded-lg flex items-center gap-1.5 text-xs"
              title="باز و بسته کردن سایدبار (Ctrl+B)"
            >
              <PanelRight className="w-4 h-4" />
              <kbd className="kbd-tag hidden lg:inline">Ctrl+B</kbd>
            </button>
            <span className="text-xs text-muted hidden sm:inline">
              {stats
                ? `آرشیو ${stats.total_posts.toLocaleString("fa-IR")} پست • پاسخ با استناد دقیق`
                : "دستیار هوشمند آرشیو @DevTwitter"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {/* Show Quota Pill in header only on mobile OR when desktop sidebar is collapsed */}
            <button
              type="button"
              onClick={() => setApiModalOpen(true)}
              className={`${
                sidebarCollapsed ? "flex" : "flex lg:hidden"
              } px-2.5 py-1 rounded-lg bg-surface border border-subtle hover:border-[var(--accent-border)] items-center gap-1.5 text-xs transition`}
              title="مدیریت سهمیه و کلید شخصی Gemini"
            >
              <KeyRound className="w-3.5 h-3.5 text-accent shrink-0" />
              <span
                className="text-[11.5px] font-medium"
                style={{
                  color:
                    quota?.mode === "owner" || quota?.mode === "byok"
                      ? "var(--verified-text)"
                      : "var(--text-secondary)",
                }}
              >
                {quotaHeaderText}
              </span>
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              className="px-2.5 py-1.5 rounded-lg bg-surface border border-subtle hover:border-[var(--border-strong)] flex items-center gap-1.5 text-xs text-secondary hover:text-main transition"
              title="تغییر تم تیره / روشن"
            >
              {theme === "dark" ? (
                <Moon className="w-3.5 h-3.5" />
              ) : (
                <Sun className="w-3.5 h-3.5" />
              )}
              <span className="hidden md:inline font-medium">
                {theme === "dark" ? "حالت تیره" : "حالت روشن"}
              </span>
            </button>
          </div>
        </header>

        {/* HERO SEARCH OR CHAT */}
        {isHero ? (
          <section className="relative flex-1 flex flex-col items-center justify-start sm:justify-center px-4 py-8 overflow-y-auto min-h-0">
            <div className="hero-binary-bg" dir="ltr" aria-hidden="true">
              1101101101010010100100000011001001100001010110100101001011100110010101
              <br />
              0110100100000011101000110010101111000011010011010100111010110010100100
              <br />
              0110100101101110011001110010000001100110110101101110010100101001110101
              <br />
              1010111001001100101011100100110011001101110100101101001011010001101011
              <br />
              0110010101110100101101100011011100110010011010101001101001001110010110
            </div>

            <div className="relative z-10 w-full max-w-2xl space-y-6">
              <div className="text-center space-y-3">
                <div className="mx-auto w-16 h-16 rounded-2xl bg-surface border border-subtle flex items-center justify-center p-2 shadow-sm">
                  <DevTwitterLogo className="w-12 h-12" />
                </div>
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[var(--accent-soft)] border border-[var(--accent-border)] text-accent text-xs font-semibold">
                  <span className="w-1.5 h-1.5 rounded-full bg-[var(--accent)]" />
                  جستجوی معنایی در آرشیو <span className="font-mono" dir="ltr">@DevTwitter</span>
                </div>
                <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-main">
                  از آرشیو {stats ? `${stats.total_posts.toLocaleString("fa-IR")}+` : "۱۰,۰۵۰+"} پست برنامه‌نویسی بپرسید
                </h1>
                <p className="text-sm text-muted max-w-lg mx-auto leading-relaxed">
                  پاسخ‌های دقیق فنی (فارسی و انگلیسی) همراه با استناد مستقیم به پست اصلی کانال و کدهای آماده.
                </p>
              </div>

              {isFreeExhausted && (
                <div
                  className="rounded-xl p-3.5 border flex flex-wrap items-center justify-between gap-3"
                  style={{ backgroundColor: "var(--warn-bg)", borderColor: "var(--warn-border)" }}
                >
                  <div className="flex items-start gap-2.5 text-xs">
                    <AlertTriangle
                      className="w-4 h-4 shrink-0 mt-0.5"
                      style={{ color: "var(--warn-text)" }}
                    />
                    <div className="space-y-0.5">
                      <div className="font-bold" style={{ color: "var(--warn-text)" }}>
                        سهمیه رایگان روزانه شما به پایان رسیده است
                      </div>
                      <div className="text-secondary">
                        برای ادامه نامحدود، کلید API شخصی Gemini خود را ثبت کنید.
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setApiModalOpen(true)}
                    className="btn-primary px-3.5 py-1.5 rounded-lg text-xs font-bold shrink-0"
                  >
                    ثبت کلید Gemini
                  </button>
                </div>
              )}

              <div className="composer-box rounded-2xl p-3.5 space-y-3 shadow-sm">
                <textarea
                  ref={heroInputRef}
                  rows={2}
                  dir="auto"
                  value={input}
                  onChange={(e) => {
                    setInput(e.target.value);
                    handleAutoGrow(e.target);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleSend();
                    }
                  }}
                  placeholder="سوال فنی خود را به فارسی یا انگلیسی بنویسید..."
                  className="w-full bg-transparent resize-none outline-none text-sm leading-7 text-main"
                />

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-subtle">
                  {renderFilterChips(false)}

                  <button
                    type="button"
                    onClick={() => handleSend()}
                    disabled={!input.trim() || isStreaming}
                    className="btn-primary px-4 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1.5 mr-auto"
                  >
                    جستجو
                    <ArrowLeft className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                {STARTER_PROMPTS.map((item) => (
                  <button
                    key={item.title}
                    type="button"
                    onClick={() => handleSend(item.query)}
                    className="source-card rounded-xl p-3 text-right space-y-1"
                  >
                    <div className="text-xs font-semibold text-main">{item.title}</div>
                    <div className="text-[11px] text-muted">{item.subtitle}</div>
                  </button>
                ))}
              </div>
            </div>
          </section>
        ) : (
          <section className="flex-1 flex flex-col min-h-0">
            <div className="flex-1 overflow-y-auto px-4 sm:px-8 py-6">
              <div className="max-w-3xl mx-auto space-y-8">
                {isFreeExhausted && (
                  <div
                    className="rounded-xl p-3.5 border flex flex-wrap items-center justify-between gap-3"
                    style={{ backgroundColor: "var(--warn-bg)", borderColor: "var(--warn-border)" }}
                  >
                    <div className="flex items-start gap-2.5 text-xs">
                      <AlertTriangle
                        className="w-4 h-4 shrink-0 mt-0.5"
                        style={{ color: "var(--warn-text)" }}
                      />
                      <div className="space-y-0.5">
                        <div className="font-bold" style={{ color: "var(--warn-text)" }}>
                          سهمیه رایگان روزانه شما به پایان رسیده است
                        </div>
                        <div className="text-secondary">
                          برای ادامه نامحدود می‌توانید کلید API شخصی Gemini خود را وارد کنید.
                        </div>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setApiModalOpen(true)}
                      className="btn-primary px-3.5 py-1.5 rounded-lg text-xs font-bold shrink-0"
                    >
                      ثبت کلید Gemini
                    </button>
                  </div>
                )}

                {messages.map((msg, idx) => (
                  <MessageBubble
                    key={msg.id}
                    message={msg}
                    activePostId={activePostId}
                    isStreaming={isStreaming && idx === messages.length - 1 && msg.role === "assistant"}
                    onInspectPost={(pid) => handleInspectPost(pid, msg.sources)}
                    onRegenerate={
                      msg.role === "assistant" && !isStreaming
                        ? () => handleRegenerate(idx)
                        : undefined
                    }
                  />
                ))}
                <div ref={bottomRef} />
              </div>
            </div>

            {/* Sticky Bottom Auto-Grow Composer */}
            <div className="px-4 sm:px-8 pb-4 pt-2 bg-app shrink-0">
              <div className="max-w-3xl mx-auto composer-box rounded-2xl p-2.5 space-y-2">
                <div className="flex items-end gap-2">
                  <textarea
                    ref={chatInputRef}
                    rows={1}
                    dir="auto"
                    value={input}
                    onChange={(e) => {
                      setInput(e.target.value);
                      handleAutoGrow(e.target);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        handleSend();
                      }
                    }}
                    placeholder="سوال بعدی خود را درباره آرشیو بپرسید... (Shift+Enter برای خط جدید)"
                    className="flex-1 bg-transparent resize-none outline-none text-sm px-2 py-1.5 max-h-36 leading-6 text-main"
                  />

                  {isStreaming ? (
                    <button
                      type="button"
                      onClick={handleStopStream}
                      className="btn-danger px-3 py-1.5 rounded-xl text-xs font-semibold shrink-0 flex items-center gap-1.5"
                    >
                      <Square className="w-3 h-3 fill-current" />
                      توقف
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleSend()}
                      disabled={!input.trim()}
                      className="btn-primary p-2 rounded-xl shrink-0 flex items-center justify-center"
                      title="ارسال (Enter)"
                    >
                      <ArrowLeft className="w-4 h-4" />
                    </button>
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-subtle px-1">
                  {renderFilterChips(true)}
                  <span className="text-muted hidden sm:inline font-mono text-[10px]" dir="ltr">
                    Enter ↵
                  </span>
                </div>
              </div>
            </div>
          </section>
        )}
      </div>

      {/* Post Inspector Drawer */}
      <PostInspectorDrawer
        activePostId={activePostId}
        sources={activeSources}
        onSelectPost={(pid) => setActivePostId(pid)}
        onClose={() => setActivePostId(null)}
      />

      {/* BYOK + Owner + Dynamic Gemini Models Modal */}
      <ApiSettingsModal
        isOpen={apiModalOpen}
        onClose={() => setApiModalOpen(false)}
        quota={quota}
        geminiApiKey={geminiApiKey}
        geminiModel={geminiModel}
        byokStorage={byokStorage}
        ownerKey={ownerKey}
        onSaveByok={(key, model, storage) => {
          setGeminiApiKey(key);
          setGeminiModel(model);
          setByokStorage(storage);
          saveByokSettings(key, model, storage);
        }}
        onRemoveByok={() => {
          setGeminiApiKey("");
          setGeminiModel("");
          saveByokSettings("", "", byokStorage);
          fetchQuotaStatus({ ownerKey }).then(setQuota).catch(() => {});
        }}
        onSaveOwnerKey={(key) => {
          setOwnerKey(key);
          saveOwnerKey(key);
        }}
        onQuotaRefresh={setQuota}
      />
    </div>
  );
}
