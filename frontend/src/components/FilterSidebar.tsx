"use client";

import { Database, Filter, PlusCircle, RotateCcw } from "lucide-react";
import type { ArchiveStats, ChatFilters } from "@/lib/api";
import { ChannelAttributionCard } from "./ChannelAttributionCard";

const CONTENT_TYPE_OPTIONS = [
  { id: "text", label: "متن" },
  { id: "link", label: "لینک وب" },
  { id: "photo", label: "تصویر" },
  { id: "pdf", label: "PDF" },
  { id: "audio", label: "صوت" },
  { id: "video", label: "ویدیو" },
];

export function FilterSidebar({
  stats,
  filters,
  onChangeFilters,
  onNewChat,
}: {
  stats: ArchiveStats | null;
  filters: ChatFilters;
  onChangeFilters: (next: ChatFilters) => void;
  onNewChat: () => void;
}) {
  const selectedTypes = filters.content_types ?? [];

  const toggleType = (id: string) => {
    const exists = selectedTypes.includes(id);
    const nextTypes = exists
      ? selectedTypes.filter((t) => t !== id)
      : [...selectedTypes, id];
    onChangeFilters({ ...filters, content_types: nextTypes });
  };

  return (
    <aside className="flex h-full w-full flex-col justify-between gap-4 border-l border-slate-800/80 bg-slate-950/95 p-4">
      <div className="space-y-5 overflow-y-auto">
        <button
          type="button"
          onClick={onNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-sky-500/40 bg-sky-500/15 px-3 py-2.5 text-sm font-medium text-sky-200 transition hover:bg-sky-500/25"
        >
          <PlusCircle className="h-4 w-4" />
          <span>گفتگوی جدید</span>
        </button>

        {/* Archive Stats */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-300">
            <Database className="h-4 w-4 text-sky-400" />
            <span>وضعیت آرشیو ایندکس‌شده</span>
          </div>
          <p className="mt-2 text-lg font-bold text-slate-100">
            {stats ? stats.total_posts.toLocaleString("fa-IR") : "—"} پست
          </p>
          {stats?.last_sync_at && (
            <p className="mt-1 text-[11px] text-slate-400" dir="ltr">
              Sync: {stats.last_sync_at.split("T")[0]}
            </p>
          )}
        </div>

        {/* Dynamic Year Filter from GET /api/v1/stats */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-300">
              <Filter className="h-3.5 w-3.5 text-sky-400" />
              فیلتر سال
            </span>
            {(filters.year || selectedTypes.length > 0) && (
              <button
                type="button"
                onClick={() => onChangeFilters({ year: null, content_types: [] })}
                className="inline-flex items-center gap-1 text-[11px] text-sky-400 hover:text-sky-300"
              >
                <RotateCcw className="h-3 w-3" />
                پاک کردن
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => onChangeFilters({ ...filters, year: null })}
              className={`rounded-lg px-2.5 py-1 text-xs transition ${
                !filters.year
                  ? "bg-sky-600 text-white"
                  : "border border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700"
              }`}
            >
              همه
            </button>
            {(stats?.years || []).map((y) => (
              <button
                key={y.year}
                type="button"
                onClick={() =>
                  onChangeFilters({
                    ...filters,
                    year: filters.year === y.year ? null : y.year,
                  })
                }
                className={`rounded-lg px-2.5 py-1 text-xs transition ${
                  filters.year === y.year
                    ? "bg-sky-600 text-white"
                    : "border border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700"
                }`}
              >
                {y.year} ({y.count})
              </button>
            ))}
          </div>
        </div>

        {/* Content Type Filter */}
        <div className="space-y-2">
          <span className="block text-xs font-semibold text-slate-300">
            نوع محتوا
          </span>
          <div className="flex flex-wrap gap-1.5">
            {CONTENT_TYPE_OPTIONS.map((opt) => {
              const active = selectedTypes.includes(opt.id);
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => toggleType(opt.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs transition ${
                    active
                      ? "bg-sky-600 text-white"
                      : "border border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <ChannelAttributionCard />
    </aside>
  );
}
