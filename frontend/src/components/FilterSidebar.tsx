"use client";

import { Clock, KeyRound, Plus, X } from "lucide-react";
import type { ArchiveStats, QuotaStatus, StoredSessionSummary } from "@/lib/api";
import { DevTwitterLogo } from "./DevTwitterLogo";

interface FilterSidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  activeSessionId: string;
  sessions: StoredSessionSummary[];
  onSelectSession: (session: StoredSessionSummary) => void;
  onNewChat: () => void;
  stats: ArchiveStats | null;
  quota: QuotaStatus | null;
  onOpenApiModal: () => void;
}

function formatResetTime(seconds: number): string {
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  return `${hrs.toLocaleString("fa-IR")}:${String(mins).padStart(2, "0")}`;
}

export function FilterSidebar({
  collapsed,
  mobileOpen,
  onCloseMobile,
  activeSessionId,
  sessions,
  onSelectSession,
  onNewChat,
  stats,
  quota,
  onOpenApiModal,
}: FilterSidebarProps) {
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

  const sidebarContent = (
    <div className="flex flex-col justify-between h-full select-none">
      {/* Top Section */}
      <div className="p-3.5 flex flex-col gap-3.5 min-h-0 flex-1">
        <div className="flex items-center justify-between gap-2 px-1">
          <button
            type="button"
            onClick={onNewChat}
            className="flex items-center gap-2.5 text-right group"
          >
            <div className="w-9 h-9 rounded-xl flex items-center justify-center bg-surface border border-subtle p-1 shrink-0 group-hover:border-[var(--accent-border)] transition">
              <DevTwitterLogo className="w-7 h-7" />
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
          className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-surface border border-subtle hover:border-[var(--border-strong)] transition text-xs font-medium text-main"
        >
          <span className="flex items-center gap-2">
            <Plus className="w-3.5 h-3.5 text-accent" />
            گفتگوی جدید
          </span>
          <kbd className="kbd-tag hidden sm:inline">Ctrl+K</kbd>
        </button>

        {/* Recent Chat History */}
        <div className="flex-1 overflow-y-auto space-y-1 pr-0.5">
          <div className="text-[11px] font-semibold text-muted px-2.5 pb-1">
            گفتگوهای اخیر
          </div>
          {sessions.length === 0 ? (
            <div className="text-[11px] text-muted px-2.5 py-2">
              هنوز گفتگویی ثبت نشده است.
            </div>
          ) : (
            sessions.map((sess) => {
              const isActive = sess.sessionId === activeSessionId;
              return (
                <button
                  key={sess.sessionId}
                  type="button"
                  onClick={() => {
                    onSelectSession(sess);
                    onCloseMobile();
                  }}
                  className={`w-full flex items-center gap-2 text-right text-xs px-2.5 py-2 rounded-lg transition ${
                    isActive
                      ? "bg-[var(--bg-active)] text-main font-semibold"
                      : "text-secondary hover-surface hover:text-main"
                  }`}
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
              );
            })
          )}
        </div>
      </div>

      {/* Footer: Quota + BYOK + Minimal @DevTwitter Attribution */}
      <div className="p-3 border-t border-subtle space-y-2.5">
        <div className="rounded-xl bg-surface border border-subtle p-3 space-y-2.5">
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
                  : `بازنشانی در ${formatResetTime(quota.reset_in_seconds)}`}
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
          className="rounded-xl bg-surface border border-subtle px-3 py-2.5 flex items-center justify-between gap-2 hover:border-[var(--accent-border)] transition"
        >
          <div className="flex items-center gap-2 min-w-0">
            <DevTwitterLogo className="w-4 h-4 shrink-0" />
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
      {/* Desktop Collapsible Sidebar */}
      <aside
        className={`hidden lg:block bg-sidebar border-l border-subtle shrink-0 h-full transition-all duration-200 overflow-hidden ${
          collapsed ? "w-0 border-l-0 opacity-0 pointer-events-none" : "w-[274px]"
        }`}
      >
        <div className="w-[274px] h-full">{sidebarContent}</div>
      </aside>

      {/* Mobile Overlay Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            onClick={onCloseMobile}
            className="fixed inset-0 bg-[var(--backdrop-bg)] backdrop-blur-sm"
            aria-hidden="true"
          />
          <aside className="relative z-10 w-[280px] max-w-[85vw] h-full bg-sidebar border-l border-subtle shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      )}
    </>
  );
}
