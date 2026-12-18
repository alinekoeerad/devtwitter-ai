import { ExternalLink, Github, Send } from "lucide-react";

import { BASE_PATH } from "@/lib/api";

export function ChannelAttributionCard() {
  return (
    <div className="rounded-xl border border-slate-800/90 bg-slate-900/80 p-3.5 shadow-sm">
      <div className="flex items-center gap-3">
        <img
          src={`${BASE_PATH}/images/devtwitter-logo.jpg`}
          alt="DevTwitter Channel Logo"
          className="h-11 w-11 rounded-lg border border-sky-500/40 object-cover"
        />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-slate-100">
            DevTwitter | توییت برنامه نویسی
          </p>
          <p className="truncate text-xs text-slate-400" dir="ltr">
            @DevTwitter Archive
          </p>
        </div>
      </div>

      <p className="mt-2.5 text-xs leading-5 text-slate-400">
        پاسخ‌ها بر پایهٔ آرشیو عمومی کانال تلگرامی دو توییتر و مخزن متن‌باز آن بازیابی می‌شوند.
      </p>

      <div className="mt-3 flex flex-wrap gap-2">
        <a
          href="https://t.me/DevTwitter"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/30 bg-sky-500/10 px-2.5 py-1.5 text-xs font-medium text-sky-300 transition hover:bg-sky-500/20"
        >
          <Send className="h-3.5 w-3.5" />
          <span>کانال تلگرام</span>
          <ExternalLink className="h-3 w-3 opacity-70" />
        </a>
        <a
          href="https://github.com/DevTwitter/devtwitter-data"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/70 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800"
        >
          <Github className="h-3.5 w-3.5" />
          <span>دیتاست گیت‌هاب</span>
        </a>
      </div>
    </div>
  );
}
