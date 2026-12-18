"use client";

import { useMemo, useState } from "react";
import {
  Check,
  Clock,
  KeyRound,
  Pencil,
  Pin,
  PinOff,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import {
  type ArchiveStats,
  type QuotaStatus,
  type StoredSessionSummary,
  formatResetTimeFa,
} from "@/lib/api";
import { DevTwitterLogo } from "./DevTwitterLogo";

interface FilterSidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  activeSessionId: string;
  sessions: StoredSessionSummary[];
  onSelectSession: (session: StoredSessionSummary) => void;
  onNewChat: () => void;
  onTogglePin: (sessionId: string) => void;
  onRenameSession: (sessionId: string, newTitle: string) => void;
  onDeleteSession: (sessionId: string) => void;
  onClearAll: () => void;
  stats: ArchiveStats | null;
  quota: QuotaStatus | null;
  onOpenApiModal: () => void;
}

type SessionGroupKey = "pinned" | "today" | "week" | "older";

const GROUP_LABELS: Record<SessionGroupKey, string> = {
  pinned: "پین‌شده‌ها",
  today: "امروز",
  week: "۷ روز گذشته",
  older: "قدیمی‌تر",
};

function classifySessionGroup(sess: StoredSessionSummary, nowMs: number): SessionGroupKey {
  if (sess.pinned) return "pinned";
  const ts = Date.parse(sess.updatedAt || "");
  if (Number.isNaN(ts)) return "older";
  const diffDays = (nowMs - ts) / (1000 * 60 * 60 * 24);
  if (diffDays < 1) return "today";
  if (diffDays <= 7) return "week";
  return "older";
}

export function FilterSidebar({
  collapsed,
  mobileOpen,
  onCloseMobile,
  activeSessionId,
  sessions,
  onSelectSession,
  onNewChat,
  onTogglePin,
  onRenameSession,
  onDeleteSession,
  onClearAll,
  stats,
  quota,
  onOpenApiModal,
}: FilterSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [confirmClear, setConfirmClear] = useState(false);

  const grouped = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = q
      ? sessions.filter((s) => s.title.toLowerCase().includes(q))
      : sessions;
    const nowMs = Date.now();
    const buckets: Record<SessionGroupKey, StoredSessionSummary[]> = {
      pinned: [],
      today: [],
      week: [],
      older: [],
    };
    for (const s of filtered) {
      buckets[classifySessionGroup(s, nowMs)].push(s);
    }
    return buckets;
  }, [sessions, searchQuery]);

  const startRename = (sess: StoredSessionSummary) => {
    setEditingId(sess.sessionId);
    setEditingTitle(sess.title);
  };

  const commitRename = () => {
    if (editingId && editingTitle.trim()) {
      onRenameSession(editingId, editingTitle.trim());
    }
    setEditingId(null);
    setEditingTitle("");
  };

  const isUnlimited = quota?.mode === "owner" || quota?.mode === "byok";
  const limit = quota?.limit ?? 20;
  const remaining = quota?.remaining ?? limit;
  const pct = isUnlimited
    ? 100
    : Math.max(0, Math.min(100, Math.round((remaining / Math.max(1, limit)) * 100)));

  const barColor = isUnlimited
    ? "var(--status-ok)"
    : remaining === 0
    ? "var(--danger-text)"
    : remaining <= 5
    ? "var(--status-warn)"
    : "var(--accent)";

  const groupOrder: SessionGroupKey[] = ["pinned", "today", "week", "older"];

  const sidebarContent = (
    <div className="flex flex-col justify-between h-full select-none">
      {/* Top Section */}
      <div className="p-3.5 flex flex-col gap-3 min-h-0 flex-1">
        <div className="flex items-center justify-between gap-2 px-1">
          <button
            type="button"
            onClick={onNewChat}
            className="flex items-center gap-2.5 text-right group"
          >
            <div className="w-10 h-10 rounded-xl overflow-hidden shrink-0 ring-1 ring-[var(--border-subtle)] shadow-sm group-hover:ring-[var(--accent-border)] transition">
              <DevTwitterLogo className="w-full h-full" />
            </div>
            <div className="leading-tight">
              <div className="font-bold text-sm tracking-tight" dir="ltr">
                @DevTwitter <span className="text-accent">AI</span>
              </div>
              <div className="text-[11px] text-muted">دستیار هوشمند آرشیو</div>
            </div>
          </button>

          <button
            type="button"
            onClick={onCloseMobile}
            className="lg:hidden btn-ghost p-1.5 rounded-lg"
            title="بستن منو"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <button
          type="button"
          onClick={onNewChat}
          className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-surface border border-subtle hover:border-[var(--border-strong)] shadow-sm transition text-xs font-medium text-main"
        >
          <span className="flex items-center gap-2">
            <Plus className="w-3.5 h-3.5 text-accent" />
            گفتگوی جدید
          </span>
          <kbd className="kbd-tag hidden sm:inline">Ctrl+K</kbd>
        </button>

        {/* Search Sessions */}
        {sessions.length > 0 && (
          <div className="input-box rounded-xl px-2.5 py-1.5 flex items-center gap-2">
            <Search className="w-3.5 h-3.5 text-muted shrink-0" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="جستجو در گفتگوها..."
              className="w-full bg-transparent outline-none text-xs text-main"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="text-muted hover:text-main"
              >
                <X className="w-3 h-3" />
              </button>
            )}
          </div>
        )}

        {/* Grouped Recent Chat History */}
        <div className="flex-1 overflow-y-auto space-y-3.5 pr-0.5">
          {sessions.length === 0 ? (
            <div className="text-[11px] text-muted px-2.5 py-2">
              هنوز گفتگویی ثبت نشده است.
            </div>
          ) : (
            groupOrder.map((gKey) => {
              const items = grouped[gKey];
              if (items.length === 0) return null;
              return (
                <div key={gKey} className="space-y-1">
                  <div className="text-[10.5px] font-semibold text-muted px-2.5 pb-0.5 flex items-center gap-1.5">
                    {gKey === "pinned" && <Pin className="w-2.5 h-2.5 text-accent" />}
                    <span>{GROUP_LABELS[gKey]}</span>
                  </div>

                  {items.map((sess) => {
                    const isActive = sess.sessionId === activeSessionId;
                    const isEditing = editingId === sess.sessionId;

                    if (isEditing) {
                      return (
                        <div
                          key={sess.sessionId}
                          className="flex items-center gap-1 px-2 py-1 rounded-lg bg-surface border border-[var(--accent-border)]"
                        >
                          <input
                            type="text"
                            autoFocus
                            value={editingTitle}
                            onChange={(e) => setEditingTitle(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") commitRename();
                              if (e.key === "Escape") setEditingId(null);
                            }}
                            className="flex-1 bg-transparent outline-none text-xs text-main min-w-0"
                          />
                          <button
                            type="button"
                            onClick={commitRename}
                            className="p-1 text-accent hover:opacity-80"
                            title="ذخیره"
                          >
                            <Check className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            className="p-1 text-muted hover:text-main"
                            title="انصراف"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      );
                    }

                    return (
                      <div
                        key={sess.sessionId}
                        className={`group flex items-center gap-1 rounded-lg px-2 py-1.5 transition ${
                          isActive
                            ? "bg-[var(--bg-active)] text-main font-semibold"
                            : "text-secondary hover-surface hover:text-main"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => {
                            onSelectSession(sess);
                            onCloseMobile();
                          }}
                          className="flex-1 flex items-center gap-2 text-right text-xs min-w-0"
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                              isActive ? "bg-[var(--accent)]" : "bg-transparent"
                            }`}
                          />
                          <span dir="auto" className="truncate">
                            {sess.title}
                          </span>
                        </button>

                        <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition shrink-0">
                          <button
                            type="button"
                            onClick={() => onTogglePin(sess.sessionId)}
                            className="p-1 rounded hover:bg-[var(--bg-elevated)] text-muted hover:text-accent"
                            title={sess.pinned ? "برداشتن پین" : "پین کردن"}
                          >
                            {sess.pinned ? (
                              <PinOff className="w-3 h-3 text-accent" />
                            ) : (
                              <Pin className="w-3 h-3" />
                            )}
                          </button>
                          <button
                            type="button"
                            onClick={() => startRename(sess)}
                            className="p-1 rounded hover:bg-[var(--bg-elevated)] text-muted hover:text-main"
                            title="تغییر نام"
                          >
                            <Pencil className="w-3 h-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => onDeleteSession(sess.sessionId)}
                            className="p-1 rounded hover:bg-[var(--danger-bg)] text-muted hover:text-[var(--danger-text)]"
                            title="حذف گفتگو"
                          >
                            <Trash2 className="w-3 h-3" />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              );
            })
          )}

          {sessions.length > 1 && (
            <div className="pt-2 px-1">
              {!confirmClear ? (
                <button
                  type="button"
                  onClick={() => setConfirmClear(true)}
                  className="w-full text-right text-[11px] text-muted hover:text-[var(--danger-text)] px-2 py-1 rounded transition"
                >
                  پاک کردن تاریخچه گفتگوها
                </button>
              ) : (
                <div className="flex items-center justify-between gap-2 px-2 py-1.5 rounded-lg bg-[var(--danger-bg)] border border-[var(--danger-border)] text-[11px]">
                  <span style={{ color: "var(--danger-text)" }}>حذف همه؟</span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        onClearAll();
                        setConfirmClear(false);
                      }}
                      className="font-bold underline"
                      style={{ color: "var(--danger-text)" }}
                    >
                      بله
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmClear(false)}
                      className="text-muted hover:text-main"
                    >
                      خیر
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Footer: Quota + BYOK + Minimal @DevTwitter Attribution */}
      <div className="p-3 border-t border-subtle space-y-2.5">
        <div className="rounded-xl glass-panel p-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold text-main flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5 text-accent" />
              سهمیه روزانه
            </span>
            <span className="text-[11px] font-semibold" style={{ color: barColor }}>
              {quota?.mode === "owner"
                ? "نامحدود (مالک)"
                : quota?.mode === "byok"
                ? "نامحدود (BYOK)"
                : `${remaining.toLocaleString("fa-IR")} از ${limit.toLocaleString("fa-IR")}`}
            </span>
          </div>

          <div className="space-y-1.5">
            <div className="w-full h-1.5 rounded-full quota-bar-track overflow-hidden">
              <div
                className="h-full rounded-full quota-bar-fill"
                style={{ width: `${pct}%`, backgroundColor: barColor }}
              />
            </div>
            {!isUnlimited && quota && (
              <div className="text-[10.5px] text-muted">
                {remaining === 0
                  ? "سهمیه امروز به پایان رسید"
                  : `بازنشانی در ${formatResetTimeFa(quota.reset_in_seconds)}`}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onOpenApiModal}
            className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-elevated border border-subtle hover:border-[var(--accent-border)] transition text-[11px] font-medium text-secondary hover:text-main"
          >
            <span className="flex items-center gap-1.5 truncate">
              <KeyRound className="w-3.5 h-3.5 text-accent shrink-0" />
              <span className="truncate">
                {quota?.mode === "owner"
                  ? "دسترسی مالک فعال"
                  : quota?.mode === "byok"
                  ? "کلید Gemini فعال است"
                  : "کلید Gemini شخصی"}
              </span>
            </span>
            <span
              className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-surface border border-subtle shrink-0"
              style={{
                color: isUnlimited ? "var(--verified-text)" : "var(--text-muted)",
              }}
              dir="ltr"
            >
              {isUnlimited ? "Active" : "BYOK"}
            </span>
          </button>
        </div>

        {/* Minimal Attribution Footer */}
        <a
          href="https://t.me/DevTwitter"
          target="_blank"
          rel="noopener noreferrer"
          className="rounded-xl glass-panel px-3 py-2.5 flex items-center justify-between gap-2 hover:border-[var(--accent-border)] transition"
        >
          <div className="flex items-center gap-2 min-w-0">
            <span className="w-5 h-5 rounded-md overflow-hidden shrink-0 ring-1 ring-[var(--border-subtle)]">
              <DevTwitterLogo className="w-full h-full" />
            </span>
            <span className="font-mono text-[11px] font-semibold text-accent truncate" dir="ltr">
              @DevTwitter
            </span>
          </div>
          <span className="text-[10.5px] text-muted shrink-0">
            {stats ? `${stats.total_posts.toLocaleString("fa-IR")} پست` : "آرشیو کانال"}
          </span>
        </a>
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden lg:block bg-sidebar border-l border-subtle shrink-0 h-full transition-all duration-200 overflow-hidden ${
          collapsed ? "w-0 border-l-0 opacity-0 pointer-events-none" : "w-[280px]"
        }`}
      >
        <div className="w-[280px] h-full">{sidebarContent}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            onClick={onCloseMobile}
            className="fixed inset-0 bg-[var(--backdrop-bg)] backdrop-blur-sm"
            aria-hidden="true"
          />
          <aside className="relative z-10 w-[285px] max-w-[85vw] h-full bg-sidebar border-l border-subtle shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      )}
    </>
  );
}
