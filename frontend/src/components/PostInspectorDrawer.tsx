"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Heart,
  Link2,
  Loader2,
  MessageSquare,
  X,
} from "lucide-react";
import { type PostDetail, type SourceItem, fetchPostDetail } from "@/lib/api";
import { DevTwitterLogo } from "./DevTwitterLogo";

interface PostInspectorDrawerProps {
  activePostId: number | null;
  sources: SourceItem[];
  onSelectPost: (id: number) => void;
  onClose: () => void;
}

function renderHighlightedBody(text: string, matchedExcerpt?: string | null) {
  if (!matchedExcerpt || matchedExcerpt.trim().length < 18) {
    return <span>{text}</span>;
  }
  const needle = matchedExcerpt.trim().slice(0, 90);
  const idx = text.indexOf(needle);
  if (idx === -1) {
    return <span>{text}</span>;
  }
  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + Math.min(matchedExcerpt.trim().length, text.length - idx));
  const after = text.slice(idx + match.length);
  return (
    <>
      <span>{before}</span>
      <mark className="used-excerpt">{match}</mark>
      <span>{after}</span>
    </>
  );
}

export function PostInspectorDrawer({
  activePostId,
  sources,
  onSelectPost,
  onClose,
}: PostInspectorDrawerProps) {
  const [detail, setDetail] = useState<PostDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const closeBtnRef = useRef<HTMLButtonElement>(null);

  const sourceMeta = useMemo(
    () => sources.find((s) => s.message_id === activePostId) ?? null,
    [sources, activePostId]
  );

  const navIndex = useMemo(
    () => sources.findIndex((s) => s.message_id === activePostId),
    [sources, activePostId]
  );

  useEffect(() => {
    if (activePostId === null) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchPostDetail(activePostId)
      .then((data) => {
        if (!cancelled) setDetail(data);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "خطا در دریافت پست");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    const t = setTimeout(() => closeBtnRef.current?.focus(), 60);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [activePostId]);

  useEffect(() => {
    if (activePostId === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [activePostId, onClose]);

  if (activePostId === null) return null;

  const tgUrl = detail?.telegram_url || sourceMeta?.telegram_url || `https://t.me/DevTwitter/${activePostId}`;

  const handleCopyLink = () => {
    navigator.clipboard?.writeText(tgUrl).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  const handleNavigate = (delta: number) => {
    if (navIndex === -1 || sources.length === 0) return;
    const next = navIndex + delta;
    if (next >= 0 && next < sources.length) {
      onSelectPost(sources[next].message_id);
    }
  };

  return (
    <>
      <div
        onClick={onClose}
        className="fixed inset-0 z-30 bg-[var(--backdrop-bg)] backdrop-blur-sm"
        aria-hidden="true"
      />

      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-badge"
        className="fixed z-40 bg-surface border-subtle flex flex-col justify-between shadow-2xl
          bottom-0 left-0 right-0 h-[88vh] rounded-t-2xl border-t
          sm:top-0 sm:bottom-auto sm:right-auto sm:left-0 sm:h-full sm:w-[420px] sm:max-w-[92vw] sm:rounded-none sm:border-t-0 sm:border-r"
      >
        <div className="sm:hidden flex justify-center pt-2.5 pb-1 shrink-0">
          <span className="w-10 h-1 rounded-full bg-[var(--border-strong)]" />
        </div>

        {/* Drawer Header */}
        <div className="px-5 py-3 border-b border-subtle flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <span
              id="drawer-badge"
              className="font-mono text-xs font-bold px-2.5 py-1 rounded-lg bg-[var(--accent-soft)] text-accent border border-[var(--accent-border)] shrink-0"
              dir="ltr"
            >
              Post #{activePostId}
            </span>
            {typeof sourceMeta?.relevance_pct === "number" && (
              <span className="px-2 py-0.5 rounded-md bg-elevated border border-subtle text-[11px] font-semibold text-secondary shrink-0">
                مرتبط: {sourceMeta.relevance_pct.toLocaleString("fa-IR")}٪
              </span>
            )}
          </div>

          <div className="flex items-center gap-1 shrink-0">
            {sources.length > 1 && navIndex !== -1 && (
              <div className="inline-flex items-center rounded-lg bg-elevated border border-subtle p-0.5 ml-1">
                <button
                  onClick={() => handleNavigate(-1)}
                  disabled={navIndex <= 0}
                  className="btn-ghost p-1 rounded-md"
                  title="پست قبلی"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
                <span className="px-1.5 text-[10.5px] font-mono text-muted" dir="ltr">
                  {navIndex + 1}/{sources.length}
                </span>
                <button
                  onClick={() => handleNavigate(1)}
                  disabled={navIndex >= sources.length - 1}
                  className="btn-ghost p-1 rounded-md"
                  title="پست بعدی"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
              </div>
            )}

            <button
              ref={closeBtnRef}
              onClick={onClose}
              className="btn-ghost p-1.5 rounded-lg flex items-center gap-1 text-xs"
              title="بستن (Esc)"
            >
              <kbd className="kbd-tag hidden sm:inline">Esc</kbd>
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {loading ? (
            <div className="flex items-center justify-center py-12 gap-2 text-xs text-muted">
              <Loader2 className="w-4 h-4 animate-spin text-accent" />
              <span>در حال بارگذاری جزئیات پست...</span>
            </div>
          ) : error ? (
            <div className="rounded-xl p-4 text-xs border border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-text)]">
              {error}
            </div>
          ) : (
            <>
              {/* Metadata */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                <span dir="ltr" className="font-mono text-[11px]">
                  {detail?.date_iso?.replace("T", " ").slice(0, 16) || sourceMeta?.date_iso?.slice(0, 10)}
                </span>
                {typeof detail?.reaction_score === "number" && (
                  <span className="inline-flex items-center gap-1 font-mono text-[11px]" dir="ltr">
                    <Heart className="w-3.5 h-3.5 text-accent" />
                    {Math.round(detail.reaction_score)} reactions
                  </span>
                )}
              </div>

              {/* Post Body Card */}
              <div className="rounded-xl bg-elevated border border-subtle p-4 space-y-3">
                <div className="flex items-center justify-between pb-2.5 border-b border-subtle">
                  <div className="flex items-center gap-2">
                    <div className="w-7 h-7 rounded-lg bg-surface border border-subtle flex items-center justify-center p-0.5 shrink-0">
                      <DevTwitterLogo className="w-5 h-5" />
                    </div>
                    <span className="text-xs font-semibold text-main" dir="ltr">
                      @DevTwitter
                    </span>
                  </div>
                  {sourceMeta?.matched_excerpt && (
                    <span className="inline-flex items-center gap-1 text-[10.5px] text-accent font-medium">
                      بخش مرتبط هایلایت شده
                    </span>
                  )}
                </div>

                <div
                  dir="auto"
                  className="text-[13.5px] leading-7 text-secondary whitespace-pre-line break-words"
                >
                  {renderHighlightedBody(
                    detail?.clean_text || sourceMeta?.snippet || "",
                    sourceMeta?.matched_excerpt
                  )}
                </div>

                {detail?.hashtags && detail.hashtags.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1" dir="ltr">
                    {detail.hashtags.map((tag) => (
                      <span
                        key={tag}
                        className="px-2 py-0.5 rounded-md bg-surface border border-subtle text-[11px] font-mono font-medium text-accent"
                      >
                        {tag.startsWith("#") ? tag : `#${tag}`}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* External URLs */}
              {detail?.external_urls && detail.external_urls.length > 0 && (
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-main">لینک‌های ضمیمه پست</div>
                  <div className="space-y-1.5">
                    {detail.external_urls.map((u) => (
                      <a
                        key={u}
                        href={u}
                        target="_blank"
                        rel="noopener noreferrer"
                        dir="ltr"
                        className="source-card block rounded-xl px-3 py-2 text-[11px] font-mono text-accent truncate"
                      >
                        {u}
                      </a>
                    ))}
                  </div>
                </div>
              )}

              {/* Reply Thread */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-main flex items-center gap-1.5">
                    <MessageSquare className="w-3.5 h-3.5 text-accent" />
                    رشته پاسخ‌ها و اصلاحات (Reply Thread)
                  </span>
                  {detail?.replies && detail.replies.length > 0 && (
                    <span className="text-muted text-[11px]">
                      {detail.replies.length.toLocaleString("fa-IR")} پیام
                    </span>
                  )}
                </div>

                {detail?.replies && detail.replies.length > 0 ? (
                  <div className="thread-branch space-y-2.5">
                    {detail.replies.map((rep) => (
                      <div key={rep.message_id} className="thread-node">
                        <div className="rounded-lg bg-elevated border border-subtle p-3 text-xs leading-6 text-secondary space-y-1">
                          <div className="flex items-center justify-between text-[10.5px] text-muted">
                            <span className="font-mono font-medium text-accent" dir="ltr">
                              Reply #{rep.message_id}
                            </span>
                            <span dir="ltr">{rep.date_iso.slice(0, 10)}</span>
                          </div>
                          <div dir="auto" className="whitespace-pre-line">
                            {rep.clean_text}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-xs text-muted py-1">
                    ریپلایی برای این پست ثبت نشده است.
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        {/* Drawer Footer */}
        <div className="p-4 border-t border-subtle bg-surface shrink-0 flex items-center gap-2">
          <a
            href={tgUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-primary flex-1 py-2.5 rounded-xl text-xs font-bold flex items-center justify-center gap-2"
          >
            <span>مشاهده در تلگرام</span>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>

          <button
            onClick={handleCopyLink}
            className="btn-secondary px-3.5 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 shrink-0"
          >
            <Link2 className="w-3.5 h-3.5" />
            <span>{copied ? "کپی شد ✓" : "کپی لینک"}</span>
          </button>
        </div>
      </aside>
    </>
  );
}
