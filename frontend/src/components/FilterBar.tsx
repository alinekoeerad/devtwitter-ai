"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlignRight,
  BarChart3,
  Calendar,
  Check,
  ChevronDown,
  FileText,
  Globe,
  Image as ImageIcon,
  Mic,
  RotateCcw,
  SlidersHorizontal,
  Video,
  X,
} from "lucide-react";
import type { ChatFilters } from "@/lib/api";

export interface YearOption {
  year: number;
  count: number;
}

interface ContentTypeMeta {
  label: string;
  order: number;
  icon: typeof Globe;
}

const CONTENT_TYPE_META: Record<string, ContentTypeMeta> = {
  link: { label: "مقاله / وب", order: 1, icon: Globe },
  photo: { label: "تصویر", order: 2, icon: ImageIcon },
  video: { label: "ویدیو", order: 3, icon: Video },
  pdf: { label: "فایل PDF", order: 4, icon: FileText },
  audio: { label: "صوت / پادکست", order: 5, icon: Mic },
  poll: { label: "نظرسنجی", order: 6, icon: BarChart3 },
  text: { label: "متن", order: 7, icon: AlignRight },
};

interface FilterBarProps {
  yearOptions: YearOption[];
  contentTypeCounts?: Record<string, number>;
  filters: ChatFilters;
  onChangeFilters: (updater: (prev: ChatFilters) => ChatFilters) => void;
  placement?: "up" | "down";
}

export function FilterBar({
  yearOptions,
  contentTypeCounts,
  filters,
  onChangeFilters,
  placement = "up",
}: FilterBarProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const sortedYears = useMemo(
    () => [...yearOptions].sort((a, b) => b.year - a.year),
    [yearOptions]
  );

  const dynamicContentTypes = useMemo(() => {
    if (contentTypeCounts && Object.keys(contentTypeCounts).length > 0) {
      return Object.entries(contentTypeCounts)
        .filter(([, count]) => count > 0)
        .map(([id, count]) => {
          const meta = CONTENT_TYPE_META[id];
          return {
            id,
            count,
            label: meta?.label ?? id,
            order: meta?.order ?? 99,
            icon: meta?.icon ?? FileText,
          };
        })
        .sort((a, b) => a.order - b.order || b.count - a.count);
    }
    return (["link", "photo", "video"] as const).map((id) => ({
      id,
      count: 0,
      label: CONTENT_TYPE_META[id].label,
      order: CONTENT_TYPE_META[id].order,
      icon: CONTENT_TYPE_META[id].icon,
    }));
  }, [contentTypeCounts]);

  const activeTypes = filters.content_types ?? [];
  const activeCount = (filters.year ? 1 : 0) + activeTypes.length;

  const toggleContentType = (ct: string) => {
    onChangeFilters((prev) => {
      const current = prev.content_types ?? [];
      const next = current.includes(ct)
        ? current.filter((item) => item !== ct)
        : [...current, ct];
      return { ...prev, content_types: next };
    });
  };

  const resetAll = () => {
    onChangeFilters(() => ({ year: null, content_types: [] }));
  };

  return (
    <div ref={containerRef} className="relative flex flex-wrap items-center gap-1.5 text-[11px]">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl border transition ${
          open || activeCount > 0
            ? "bg-[var(--accent-soft)] border-[var(--accent-border)] text-accent font-semibold"
            : "bg-surface border-subtle text-secondary hover:text-main hover:border-[var(--border-strong)]"
        }`}
      >
        <SlidersHorizontal className="w-3.5 h-3.5" />
        <span>فیلترها</span>
        {activeCount > 0 && (
          <span className="px-1.5 py-0.2 rounded-md bg-[var(--accent)] text-[var(--accent-contrast)] text-[10px] font-bold leading-4">
            {activeCount.toLocaleString("fa-IR")}
          </span>
        )}
        <ChevronDown
          className={`w-3 h-3 transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {activeCount === 0 ? (
        <span className="text-muted text-[11px] hidden sm:inline">
          همه سال‌ها · همه محتواها
        </span>
      ) : (
        <div className="flex flex-wrap items-center gap-1">
          {filters.year != null && (
            <button
              type="button"
              onClick={() => onChangeFilters((f) => ({ ...f, year: null }))}
              className="chip active inline-flex items-center gap-1 px-2 py-0.5 rounded-lg"
              title="حذف فیلتر سال"
            >
              <Calendar className="w-3 h-3" />
              <span>{filters.year.toLocaleString("fa-IR", { useGrouping: false })}</span>
              <X className="w-3 h-3 opacity-75" />
            </button>
          )}
          {activeTypes.map((ct) => {
            const label = CONTENT_TYPE_META[ct]?.label ?? ct;
            return (
              <button
                key={ct}
                type="button"
                onClick={() => toggleContentType(ct)}
                className="chip active inline-flex items-center gap-1 px-2 py-0.5 rounded-lg"
                title={`حذف فیلتر ${label}`}
              >
                <span>{label}</span>
                <X className="w-3 h-3 opacity-75" />
              </button>
            );
          })}
          {activeCount >= 2 && (
            <button
              type="button"
              onClick={resetAll}
              className="text-[11px] text-muted hover:text-main px-1.5 py-0.5 rounded-lg transition"
            >
              پاک کردن
            </button>
          )}
        </div>
      )}

      {open && (
        <div
          role="dialog"
          aria-label="تنظیمات فیلتر جستجو"
          className={`absolute right-0 z-50 w-72 sm:w-80 glass-panel rounded-2xl p-3.5 shadow-2xl border border-[var(--border-strong)] space-y-3.5 ${
            placement === "up" ? "bottom-full mb-2.5" : "top-full mt-2.5"
          }`}
        >
          {/* Year Filter Section */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-main flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-accent" />
                سال انتشار
              </span>
              <button
                type="button"
                onClick={() => onChangeFilters((f) => ({ ...f, year: null }))}
                className={`text-[11px] px-2 py-0.5 rounded-lg border transition ${
                  filters.year === null || filters.year === undefined
                    ? "bg-[var(--accent-soft)] border-[var(--accent-border)] text-accent font-semibold"
                    : "border-subtle text-muted hover:text-main"
                }`}
              >
                همه سال‌ها
              </button>
            </div>

            {sortedYears.length > 0 ? (
              <div className="grid grid-cols-3 gap-1.5 max-h-40 overflow-y-auto pl-0.5">
                {sortedYears.map((item) => {
                  const isActive = filters.year === item.year;
                  return (
                    <button
                      key={item.year}
                      type="button"
                      onClick={() =>
                        onChangeFilters((f) => ({
                          ...f,
                          year: f.year === item.year ? null : item.year,
                        }))
                      }
                      className={`flex flex-col items-start px-2.5 py-1.5 rounded-xl border text-right transition ${
                        isActive
                          ? "bg-[var(--accent-soft)] border-[var(--accent-border)] text-accent"
                          : "bg-surface border-subtle text-secondary hover:text-main hover:border-[var(--border-strong)]"
                      }`}
                    >
                      <div className="w-full flex items-center justify-between">
                        <span className="text-xs font-bold">
                          {item.year.toLocaleString("fa-IR", { useGrouping: false })}
                        </span>
                        {isActive && <Check className="w-3 h-3 shrink-0" />}
                      </div>
                      <span className="text-[10px] text-muted">
                        {item.count.toLocaleString("fa-IR")} پست
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="text-[11px] text-muted py-1">در حال بارگذاری سال‌ها...</div>
            )}
          </div>

          {/* Content Type Section */}
          <div className="space-y-2 pt-2.5 border-t border-subtle">
            <span className="text-[11px] font-bold text-main block">نوع محتوا</span>
            <div className="grid grid-cols-2 gap-1.5 max-h-40 overflow-y-auto pl-0.5">
              {dynamicContentTypes.map((ct) => {
                const isActive = activeTypes.includes(ct.id);
                const Icon = ct.icon;
                return (
                  <button
                    key={ct.id}
                    type="button"
                    onClick={() => toggleContentType(ct.id)}
                    className={`flex items-center justify-between gap-1.5 px-2.5 py-1.5 rounded-xl border text-right transition ${
                      isActive
                        ? "bg-[var(--accent-soft)] border-[var(--accent-border)] text-accent font-semibold"
                        : "bg-surface border-subtle text-secondary hover:text-main hover:border-[var(--border-strong)]"
                    }`}
                  >
                    <span className="flex items-center gap-1.5 truncate">
                      <Icon className="w-3.5 h-3.5 shrink-0" />
                      <span className="truncate">{ct.label}</span>
                    </span>
                    {isActive ? (
                      <Check className="w-3 h-3 shrink-0" />
                    ) : ct.count > 0 ? (
                      <span className="text-[10px] text-muted shrink-0">
                        {ct.count.toLocaleString("fa-IR")}
                      </span>
                    ) : null}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Footer */}
          <div className="flex items-center justify-between pt-2.5 border-t border-subtle">
            <button
              type="button"
              onClick={resetAll}
              disabled={activeCount === 0}
              className="inline-flex items-center gap-1 text-[11px] text-muted hover:text-main disabled:opacity-40 transition"
            >
              <RotateCcw className="w-3 h-3" />
              بازنشانی
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="btn-primary px-3 py-1 rounded-lg text-[11px] font-bold"
            >
              تأیید
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
