"use client";

import { Children, isValidElement, useEffect, useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import { AlertCircle, BookOpen, Check, Copy, Pencil, RotateCcw } from "lucide-react";
import type { ChatMessageItem } from "@/lib/api";

interface MessageBubbleProps {
  message: ChatMessageItem;
  activePostId: number | null;
  isStreaming?: boolean;
  onInspectPost: (id: number) => void;
  onRegenerate?: () => void;
  onEditMessage?: (newText: string) => void;
  onNotify?: (msg: string) => void;
}

const CITE_SPLIT_RE = /(\[Post #\d+\])/g;
const CITE_ID_RE = /^\[Post #(\d+)\]$/;

const CONTENT_TYPE_LABELS: Record<string, string> = {
  link: "مقاله/وب",
  photo: "تصویر",
  video: "ویدیو",
};

function renderTextWithCitations(
  text: string,
  activePostId: number | null,
  onInspectPost: (id: number) => void
): ReactNode {
  const parts = text.split(CITE_SPLIT_RE);
  if (parts.length === 1) return text;

  return parts.map((part, idx) => {
    const match = CITE_ID_RE.exec(part);
    if (!match) return part;
    const pid = Number(match[1]);
    const isActive = activePostId === pid;
    return (
      <button
        key={`${pid}-${idx}`}
        type="button"
        onClick={() => onInspectPost(pid)}
        className={`cite-badge ${isActive ? "active-cite" : ""}`}
        title={`مشاهده پست #${pid}`}
      >
        Post #{pid}
      </button>
    );
  });
}

function injectCitationsIntoChildren(
  children: ReactNode,
  activePostId: number | null,
  onInspectPost: (id: number) => void
): ReactNode {
  return Children.map(children, (child) => {
    if (typeof child === "string") {
      return renderTextWithCitations(child, activePostId, onInspectPost);
    }
    if (isValidElement<{ children?: ReactNode }>(child) && child.props.children) {
      return {
        ...child,
        props: {
          ...child.props,
          children: injectCitationsIntoChildren(
            child.props.children,
            activePostId,
            onInspectPost
          ),
        },
      };
    }
    return child;
  });
}

function extractTextContent(node: ReactNode): string {
  if (typeof node === "string") return node;
  if (typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(extractTextContent).join("");
  if (isValidElement<{ children?: ReactNode }>(node)) {
    return extractTextContent(node.props.children);
  }
  return "";
}

function CodeBlock({
  className,
  children,
  onNotify,
}: {
  className?: string;
  children?: ReactNode;
  onNotify?: (msg: string) => void;
}) {
  const [copied, setCopied] = useState(false);
  const langMatch = /language-([a-zA-Z0-9_-]+)/.exec(className || "");
  const lang = langMatch ? langMatch[1] : "code";

  const handleCopy = () => {
    const raw = extractTextContent(children).replace(/\n$/, "");
    navigator.clipboard?.writeText(raw).catch(() => {});
    setCopied(true);
    onNotify?.("کد کپی شد ✓");
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="code-shell rounded-xl overflow-hidden my-4 shadow-md" dir="ltr">
      <div className="code-head flex items-center justify-between px-3.5 py-2 text-xs">
        <div className="flex items-center gap-2 font-mono">
          <span className="w-2 h-2 rounded-full bg-[var(--accent)]" />
          <span className="font-medium">{lang}</span>
        </div>
        <button
          type="button"
          onClick={handleCopy}
          className="code-copy-btn flex items-center gap-1.5 px-2.5 py-1 rounded-md font-sans text-[11px] font-medium"
        >
          {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
          <span>{copied ? "کپی شد ✓" : "کپی کد"}</span>
        </button>
      </div>
      <pre className="code-body p-4 text-[12.5px] font-mono leading-6 overflow-x-auto m-0">
        <code className={className}>{children}</code>
      </pre>
    </div>
  );
}

export function MessageBubble({
  message,
  activePostId,
  isStreaming = false,
  onInspectPost,
  onRegenerate,
  onEditMessage,
  onNotify,
}: MessageBubbleProps) {
  const [copiedAnswer, setCopiedAnswer] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editDraft, setEditDraft] = useState(message.content);
  const [streamStage, setStreamStage] = useState(0);

  useEffect(() => {
    if (!isStreaming || message.content) {
      setStreamStage(0);
      return;
    }
    const t1 = setTimeout(() => setStreamStage(1), 900);
    const t2 = setTimeout(() => setStreamStage(2), 2400);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [isStreaming, message.content]);

  if (message.role === "user") {
    const applied = message.appliedFilters;
    const hasFilters =
      Boolean(applied?.year) || Boolean(applied?.content_types && applied.content_types.length > 0);

    return (
      <div className="group space-y-2">
        <div className="flex items-center justify-between gap-2 text-[11px] text-muted">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-secondary">سوال شما</span>
            {hasFilters && (
              <div className="flex flex-wrap items-center gap-1">
                {applied?.year && (
                  <span className="px-2 py-0.5 rounded-full bg-[var(--accent-soft)] text-accent border border-[var(--accent-border)] text-[10px]">
                    سال {applied.year.toLocaleString("fa-IR", { useGrouping: false })}
                  </span>
                )}
                {applied?.content_types?.map((ct) => (
                  <span
                    key={ct}
                    className="px-2 py-0.5 rounded-full bg-surface border border-subtle text-[10px] text-secondary"
                  >
                    {CONTENT_TYPE_LABELS[ct] || ct}
                  </span>
                ))}
              </div>
            )}
          </div>

          {onEditMessage && !editing && (
            <button
              type="button"
              onClick={() => {
                setEditDraft(message.content);
                setEditing(true);
              }}
              className="opacity-0 group-hover:opacity-100 focus:opacity-100 btn-ghost px-2 py-0.5 rounded-md flex items-center gap-1 text-[11px] transition"
              title="ویرایش سوال"
            >
              <Pencil className="w-3 h-3" />
              <span>ویرایش</span>
            </button>
          )}
        </div>

        {editing ? (
          <div className="flagship-composer rounded-2xl p-3 space-y-2.5">
            <textarea
              autoFocus
              rows={2}
              dir={editDraft.trim() ? "auto" : "rtl"}
              value={editDraft}
              onChange={(e) => setEditDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  if (editDraft.trim()) {
                    setEditing(false);
                    onEditMessage?.(editDraft.trim());
                  }
                } else if (e.key === "Escape") {
                  setEditing(false);
                }
              }}
              className="w-full bg-transparent resize-none outline-none text-sm leading-7 text-main"
            />
            <div className="flex items-center justify-end gap-2 text-xs">
              <button
                type="button"
                onClick={() => setEditing(false)}
                className="btn-secondary px-3 py-1.5 rounded-lg"
              >
                انصراف
              </button>
              <button
                type="button"
                disabled={!editDraft.trim()}
                onClick={() => {
                  setEditing(false);
                  onEditMessage?.(editDraft.trim());
                }}
                className="btn-primary px-3.5 py-1.5 rounded-lg font-bold"
              >
                ذخیره و ارسال مجدد
              </button>
            </div>
          </div>
        ) : (
          <h2
            dir="auto"
            className="text-lg sm:text-xl font-bold leading-snug text-main whitespace-pre-wrap break-words"
          >
            {message.content}
          </h2>
        )}
      </div>
    );
  }

  const sources = message.sources ?? [];
  const abstained = Boolean(message.metadata?.abstained);
  const stageLabels = [
    "در حال تحلیل سوال و بازنویسی معنایی...",
    "در حال جستجوی هیبریدی در آرشیو @DevTwitter...",
    "در حال رتبه‌بندی منابع و نگارش پاسخ مستند...",
  ];

  const handleCopyAnswer = () => {
    navigator.clipboard?.writeText(message.content).catch(() => {});
    setCopiedAnswer(true);
    onNotify?.("پاسخ کپی شد ✓");
    setTimeout(() => setCopiedAnswer(false), 1500);
  };

  return (
    <div className="space-y-3.5">
      {/* Status Pill */}
      <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full glass-panel text-xs text-muted">
        <span
          className={`w-2 h-2 rounded-full ${isStreaming ? "stream-dot" : ""}`}
          style={{
            backgroundColor: message.isError
              ? "var(--danger-text)"
              : isStreaming
              ? "var(--accent)"
              : abstained
              ? "var(--status-warn)"
              : "var(--status-ok)",
          }}
        />
        <span>
          {message.isError
            ? "خطا در دریافت پاسخ"
            : isStreaming && !message.content
            ? stageLabels[streamStage]
            : isStreaming
            ? "در حال نگارش پاسخ مستند..."
            : abstained
            ? "پاسخ مستندی در آرشیو یافت نشد"
            : sources.length > 0
            ? `پاسخ مستند از ${sources.length.toLocaleString("fa-IR")} پست مرتبط در آرشیو @DevTwitter`
            : "پاسخ دستیار"}
        </span>
      </div>

      {/* Sources Management Grid */}
      {sources.length > 0 && (
        <div className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BookOpen className="w-3.5 h-3.5 text-accent" />
              <span className="text-xs font-bold text-main">منابع پاسخ</span>
              <span className="text-[11px] text-muted">
                • {sources.length.toLocaleString("fa-IR")} منبع از آرشیو
              </span>
            </div>

            <span className="verified-pill inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold">
              <Check className="w-3 h-3" />
              <span dir="ltr">Verified</span>
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {sources.map((src) => {
              const isActive = activePostId === src.message_id;
              return (
                <button
                  key={src.message_id}
                  type="button"
                  onClick={() => onInspectPost(src.message_id)}
                  className={`source-card rounded-xl p-3 text-right flex flex-col gap-1.5 ${
                    isActive ? "active-source" : ""
                  }`}
                >
                  <div className="flex items-center justify-between w-full gap-2">
                    <span
                      className="font-mono text-[11px] font-semibold text-accent"
                      dir="ltr"
                    >
                      Post #{src.message_id}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {typeof src.relevance_pct === "number" && (
                        <span className="px-1.5 py-0.5 rounded-md bg-[var(--accent-soft)] text-accent text-[10.5px] font-semibold">
                          مرتبط: {src.relevance_pct.toLocaleString("fa-IR")}٪
                        </span>
                      )}
                      <span className="text-[10.5px] text-muted" dir="ltr">
                        {src.date_iso.slice(0, 10)}
                      </span>
                    </div>
                  </div>
                  <div dir="auto" className="text-xs font-medium text-main line-clamp-1">
                    {src.snippet || "مشاهده جزئیات پست"}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Error Card with Retry OR Editorial Answer OR Skeleton */}
      {message.isError ? (
        <div
          className="rounded-xl p-4 border flex flex-wrap items-center justify-between gap-3"
          style={{
            backgroundColor: "var(--danger-bg)",
            borderColor: "var(--danger-border)",
          }}
        >
          <div className="flex items-start gap-2.5 text-xs">
            <AlertCircle
              className="w-4 h-4 shrink-0 mt-0.5"
              style={{ color: "var(--danger-text)" }}
            />
            <span style={{ color: "var(--danger-text)" }}>{message.content}</span>
          </div>
          {onRegenerate && (
            <button
              type="button"
              onClick={onRegenerate}
              className="btn-secondary px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 shrink-0"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              تلاش مجدد
            </button>
          )}
        </div>
      ) : message.content ? (
        <article
          dir="auto"
          className="prose prose-sm max-w-none text-[14.5px] leading-8 text-secondary"
        >
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            rehypePlugins={[rehypeHighlight]}
            components={{
              p: ({ children }) => (
                <p className="my-2.5 leading-8">
                  {injectCitationsIntoChildren(children, activePostId, onInspectPost)}
                </p>
              ),
              li: ({ children }) => (
                <li className="my-1.5 leading-7">
                  {injectCitationsIntoChildren(children, activePostId, onInspectPost)}
                </li>
              ),
              pre: ({ children }) => {
                const childArray = Children.toArray(children);
                const first = childArray[0];
                if (isValidElement<{ className?: string; children?: ReactNode }>(first)) {
                  return (
                    <CodeBlock className={first.props.className} onNotify={onNotify}>
                      {first.props.children}
                    </CodeBlock>
                  );
                }
                return <CodeBlock onNotify={onNotify}>{children}</CodeBlock>;
              },
              img: ({ src, alt }) => {
                const url = typeof src === "string" ? src : "";
                if (url.startsWith("https://media.dvtw.ir/")) {
                  return (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={url}
                      alt={alt || "DevTwitter Media"}
                      className="my-3 max-h-72 rounded-xl border border-subtle"
                    />
                  );
                }
                return null;
              },
              a: ({ href, children }) => (
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-accent underline decoration-dotted underline-offset-4 hover:opacity-80"
                >
                  {children}
                </a>
              ),
            }}
          >
            {message.content}
          </ReactMarkdown>
        </article>
      ) : (
        <div className="space-y-2.5 py-2">
          <div className="skeleton-line h-3.5 w-11/12 rounded-full" />
          <div className="skeleton-line h-3.5 w-4/5 rounded-full" />
          <div className="skeleton-line h-3.5 w-3/5 rounded-full" />
        </div>
      )}

      {/* Bottom Action Bar */}
      {!isStreaming && !message.isError && message.content && (
        <div className="flex items-center justify-between pt-3 border-t border-subtle text-xs text-muted">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={handleCopyAnswer}
              className="btn-ghost px-2.5 py-1.5 rounded-lg flex items-center gap-1.5 font-medium"
            >
              {copiedAnswer ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copiedAnswer ? "کپی شد ✓" : "کپی پاسخ"}</span>
            </button>

            {onRegenerate && (
              <button
                type="button"
                onClick={onRegenerate}
                className="btn-ghost px-2.5 py-1.5 rounded-lg flex items-center gap-1.5 font-medium"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>تولید مجدد</span>
              </button>
            )}
          </div>

          {typeof message.metadata?.ttft_ms === "number" && (
            <span className="text-[10.5px] font-mono text-muted" dir="ltr">
              {message.metadata.ttft_ms >= 1000
                ? `TTFT ${(message.metadata.ttft_ms / 1000).toFixed(1)}s`
                : `TTFT ${Math.round(message.metadata.ttft_ms)}ms`}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
