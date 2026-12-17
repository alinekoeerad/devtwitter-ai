"use client";

import { Children, isValidElement, useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import { BookOpen, Check, Copy, RotateCcw } from "lucide-react";
import type { ChatMessageItem } from "@/lib/api";

interface MessageBubbleProps {
  message: ChatMessageItem;
  activePostId: number | null;
  isStreaming?: boolean;
  onInspectPost: (id: number) => void;
  onRegenerate?: () => void;
}

const CITE_SPLIT_RE = /(\[Post #\d+\])/g;
const CITE_ID_RE = /^\[Post #(\d+)\]$/;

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
}: {
  className?: string;
  children?: ReactNode;
}) {
  const [copied, setCopied] = useState(false);
  const langMatch = /language-([a-zA-Z0-9_-]+)/.exec(className || "");
  const lang = langMatch ? langMatch[1] : "code";

  const handleCopy = () => {
    const raw = extractTextContent(children).replace(/\n$/, "");
    navigator.clipboard?.writeText(raw).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="code-shell rounded-xl overflow-hidden my-4" dir="ltr">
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
}: MessageBubbleProps) {
  const [copiedAnswer, setCopiedAnswer] = useState(false);

  if (message.role === "user") {
    return (
      <div className="space-y-2 pb-4 border-b border-subtle">
        <div className="flex items-center gap-2 text-[11px] text-muted">
          <span className="font-semibold text-secondary">سوال شما</span>
        </div>
        <h2
          dir="auto"
          className="text-lg sm:text-xl font-bold leading-snug text-main whitespace-pre-wrap break-words"
        >
          {message.content}
        </h2>
      </div>
    );
  }

  const sources = message.sources ?? [];
  const abstained = Boolean(message.metadata?.abstained);

  const handleCopyAnswer = () => {
    navigator.clipboard?.writeText(message.content).catch(() => {});
    setCopiedAnswer(true);
    setTimeout(() => setCopiedAnswer(false), 1500);
  };

  return (
    <div className="space-y-5">
      {/* Status Pill */}
      <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-surface border border-subtle text-xs text-muted">
        <span
          className={`w-2 h-2 rounded-full ${isStreaming ? "stream-dot" : ""}`}
          style={{
            backgroundColor: isStreaming
              ? "var(--accent)"
              : abstained
              ? "var(--status-warn)"
              : "var(--status-ok)",
          }}
        />
        <span>
          {isStreaming
            ? "در حال جستجو و نگارش پاسخ مستند..."
            : abstained
            ? "پاسخ مستندی در آرشیو یافت نشد"
            : sources.length > 0
            ? `پاسخ مستند از ${sources.length.toLocaleString("fa-IR")} پست مرتبط در آرشیو @DevTwitter`
            : "پاسخ دستیار"}
        </span>
      </div>

      {/* Sources Management Grid (Above Editorial Answer) */}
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

      {/* Editorial Assistant Answer */}
      <article
        dir="auto"
        className="prose prose-sm max-w-none text-[14.5px] leading-8 text-secondary"
      >
        {message.content ? (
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
                    <CodeBlock className={first.props.className}>
                      {first.props.children}
                    </CodeBlock>
                  );
                }
                return <CodeBlock>{children}</CodeBlock>;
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
        ) : (
          <span className="text-xs text-muted">در حال دریافت پاسخ...</span>
        )}
      </article>

      {/* Bottom Action Bar */}
      {!isStreaming && message.content && (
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
              TTFT {Math.round(message.metadata.ttft_ms)}ms
            </span>
          )}
        </div>
      )}
    </div>
  );
}
