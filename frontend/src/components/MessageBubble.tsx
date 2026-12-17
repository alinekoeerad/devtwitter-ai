"use client";

import { Bot, User } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import type { ChatMessageItem } from "@/lib/api";
import { SourceCard } from "./SourceCard";

const ALLOWED_IMAGE_ORIGIN = "https://media.dvtw.ir/";

export function MessageBubble({
  message,
  isStreaming,
}: {
  message: ChatMessageItem;
  isStreaming?: boolean;
}) {
  const isUser = message.role === "user";

  return (
    <div className={`flex gap-3 ${isUser ? "flex-row-reverse" : "flex-row"}`}>
      <div
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border ${
          isUser
            ? "border-sky-500/40 bg-sky-500/15 text-sky-300"
            : "border-slate-700 bg-slate-800/80 text-cyan-300"
        }`}
      >
        {isUser ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>

      <div className={`min-w-0 max-w-3xl flex-1 ${isUser ? "text-left" : "text-right"}`}>
        <div
          className={`inline-block w-full rounded-2xl px-4 py-3 text-sm leading-7 ${
            isUser
              ? "border border-sky-500/30 bg-sky-950/50 text-slate-100"
              : "border border-slate-800 bg-slate-900/90 text-slate-200"
          }`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap text-right" dir="auto">
              {message.content}
            </p>
          ) : (
            <div className="prose max-w-none break-words">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[rehypeHighlight]}
                components={{
                  p: ({ children }) => (
                    <p className="mb-2.5 last:mb-0" dir="auto">
                      {children}
                    </p>
                  ),
                  ul: ({ children }) => (
                    <ul className="my-2 list-disc space-y-1 pr-5" dir="auto">
                      {children}
                    </ul>
                  ),
                  ol: ({ children }) => (
                    <ol className="my-2 list-decimal space-y-1 pr-5" dir="auto">
                      {children}
                    </ol>
                  ),
                  a: ({ href, children }) => (
                    <a
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sky-400 underline decoration-sky-500/40 underline-offset-4 hover:text-sky-300"
                    >
                      {children}
                    </a>
                  ),
                  // Security guard: block arbitrary remote <img> tags to prevent Markdown exfiltration
                  img: ({ src, alt }) => {
                    if (typeof src === "string" && src.startsWith(ALLOWED_IMAGE_ORIGIN)) {
                      return (
                        <img
                          src={src}
                          alt={alt || "DevTwitter media"}
                          className="my-2 max-h-80 rounded-xl border border-slate-800"
                          loading="lazy"
                        />
                      );
                    }
                    return (
                      <span className="inline-block rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-400">
                        [تصویر خارجی مسدود شد]
                      </span>
                    );
                  },
                }}
              >
                {message.content || (isStreaming ? "..." : "")}
              </ReactMarkdown>
            </div>
          )}
        </div>

        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {message.sources.map((src) => (
              <SourceCard key={src.message_id} source={src} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
