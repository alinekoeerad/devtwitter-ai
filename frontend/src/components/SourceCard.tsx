import {
  Calendar,
  ExternalLink,
  FileText,
  Globe,
  Image as ImageIcon,
  MessageSquare,
  Mic,
  Video,
} from "lucide-react";
import type { SourceItem } from "@/lib/api";

const TYPE_LABELS: Record<string, { label: string; icon: typeof FileText }> = {
  text: { label: "متن", icon: MessageSquare },
  link: { label: "لینک وب", icon: Globe },
  photo: { label: "تصویر", icon: ImageIcon },
  pdf: { label: "PDF", icon: FileText },
  file: { label: "فایل", icon: FileText },
  audio: { label: "صوت", icon: Mic },
  video: { label: "ویدیو", icon: Video },
};

export function SourceCard({ source }: { source: SourceItem }) {
  const dateDisplay = source.date_iso ? source.date_iso.split("T")[0] : String(source.year);

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs transition hover:border-sky-500/40">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <a
          href={source.telegram_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 font-semibold text-sky-400 hover:text-sky-300"
        >
          <span>پست #{source.message_id}</span>
          <ExternalLink className="h-3 w-3" />
        </a>
        <span className="inline-flex items-center gap-1 text-slate-400" dir="ltr">
          <Calendar className="h-3 w-3" />
          {dateDisplay}
        </span>
      </div>

      {source.content_types.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {source.content_types.map((ct) => {
            const meta = TYPE_LABELS[ct] || { label: ct, icon: FileText };
            const Icon = meta.icon;
            return (
              <span
                key={ct}
                className="inline-flex items-center gap-1 rounded-md bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300"
              >
                <Icon className="h-3 w-3 text-sky-400" />
                {meta.label}
              </span>
            );
          })}
        </div>
      )}

      {source.snippet && (
        <p className="mt-2 line-clamp-3 leading-5 text-slate-300" dir="auto">
          {source.snippet}
        </p>
      )}

      {source.external_urls.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5 border-t border-slate-800/80 pt-2">
          {source.external_urls.slice(0, 2).map((url) => (
            <a
              key={url}
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              dir="ltr"
              className="inline-flex max-w-full items-center gap-1 truncate rounded bg-slate-800/70 px-2 py-0.5 text-[11px] text-sky-300 hover:bg-slate-800"
            >
              <Globe className="h-3 w-3 shrink-0" />
              <span className="truncate">{url.replace(/^https?:\/\//, "")}</span>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
