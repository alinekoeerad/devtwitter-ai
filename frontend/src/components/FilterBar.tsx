"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, SlidersHorizontal, X } from "lucide-react";
import type { ChatFilters } from "@/lib/api";

export interface YearOption {
  year: number;
  count: number;
}

const CONTENT_TYPE_LABELS: Record<string, { label: string; order: number }> = {
  link: { label: "مقاله/وب", order: 1 },
  photo: { label: "تصویر", order: 2 },
  video: { label: "ویدیو", order: 3 },
  pdf: { label: "PDF", order: 4 },
  audio: { label: "صوت", order: 5 },
  poll: { label: "نظرسنجی", order: 6 },
};

function toFaYear(y: number): string {
  return y.toLocaleString("fa-IR", { useGrouping: false });
}

function formatYearsSummary(years: number[]): string {
  if (years.length === 0) return "";
  const sorted = [...years].sort((a, b) => a - b);
  if (sorted.length === 1) return toFaYear(sorted[0]);
  const isConsecutive = sorted.every((y, i) => i === 0 || y === sorted[i - 1] + 1);
  if (isConsecutive) {
    return `${toFaYear(sorted[0])} تا ${toFaYear(sorted[sorted.length - 1])}`;
  }
  return [...sorted].reverse().map(toFaYear).join("، ");
}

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
    () => [...yearOptions].sort((a, b) => b.year - a.year).map((y) => y.year),
    [yearOptions]
  );

  const selectedYears = useMemo(() => {
    if (filters.years && filters.years.length > 0) return filters.years;
    if (filters.year != null) return [filters.year];
    return [];
  }, [filters.year, filters.years]);

  const dynamicContentTypes = useMemo(() => {
    if (contentTypeCounts && Object.keys(contentTypeCounts).length > 0) {
      return Object.entries(contentTypeCounts)
        .filter(([id, count]) => id !== "text" && count > 0)
        .map(([id]) => ({
          id,
          label: CONTENT_TYPE_LABELS[id]?.label ?? id,
          order: CONTENT_TYPE_LABELS[id]?.order ?? 99,
        }))
        .sort((a, b) => a.order - b.order);
    }
    return (["link", "photo", "video"] as const).map((id) => ({
      id,
      label: CONTENT_TYPE_LABELS[id].label,
      order: CONTENT_TYPE_LABELS[id].order,
    }));
  }, [contentTypeCounts]);

  const activeTypes = filters.content_types ?? [];
  const hasFilters = selectedYears.length > 0 || activeTypes.length > 0;

  const toggleYear = (yr: number) => {
    onChangeFilters((prev) => {
      const base =
        prev.years && prev.years.length > 0
          ? prev.years
          : prev.year != null
            ? [prev.year]
            : [];
      const next = base.includes(yr)
        ? base.filter((y) => y !== yr)
        : [...base, yr].sort((a, b) => b - a);
      return {
        ...prev,
        year: next.length === 1 ? next[0] : null,
        years: next,
      };
    });
  };

  const toggleContentType = (ct: string) => {
    onChangeFilters((prev) => {
      const current = prev.content_types ?? [];
      const next = current.includes(ct)
        ? current.filter((item) => item !== ct)
        : [...current, ct];
      return { ...prev, content_types: next };
    });
  };

  const clearAll = () => {
    onChangeFilters(() => ({ year: null, years: [], content_types: [] }));
  };

  const summaryParts: string[] = [];
  if (selectedYears.length > 0) summaryParts.push(formatYearsSummary(selectedYears));
  if (activeTypes.length > 0) {
    summaryParts.push(
      activeTypes.map((id) => CONTENT_TYPE_LABELS[id]?.label ?? id).join("، ")
    );
  }
  const summaryText = summaryParts.join(" · ");

  return (
    <div ref={containerRef} className="relative inline-flex items-center gap-1.5 text-[11px]">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl border transition ${
          open || hasFilters
            ? "bg-[var(--accent-soft)] border-[var(--accent-border)] text-accent font-medium"
            : "bg-surface border-subtle text-secondary hover:text-main hover:border-[var(--border-strong)]"
        }`}
      >
        <SlidersHorizontal className="w-3.5 h-3.5 shrink-0" />
        <span>{hasFilters ? summaryText : "فیلتر"}</span>
        <ChevronDown
          className={`w-3 h-3 shrink-0 transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {hasFilters && (
        <button
          type="button"
          onClick={clearAll}
          title="حذف فیلترها"
          className="p-1 rounded-lg text-muted hover:text-main hover:bg-surface transition"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      )}

      {open && (
        <div
          role="dialog"
          aria-label="فیلتر جستجو"
          className={`absolute right-0 z-50 w-64 sm:w-72 glass-panel rounded-2xl p-3 shadow-2xl border border-[var(--border-strong)] space-y-3 ${
            placement === "up" ? "bottom-full mb-2" : "top-full mt-2"
          }`}
        >
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-main">سال</span>
              <button
                type="button"
                onClick={() =>
                  onChangeFilters((prev) => ({ ...prev, year: null, years: [] }))
                }
                className={`text-[11px] px-2 py-0.5 rounded-lg transition ${
                  selectedYears.length === 0
                    ? "text-accent font-semibold bg-[var(--accent-soft)]"
                    : "text-muted hover:text-main"
                }`}
              >
                همه
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto">
              {sortedYears.map((yr) => {
                const active = selectedYears.includes(yr);
                return (
                  <button
                    key={yr}
                    type="button"
                    onClick={() => toggleYear(yr)}
                    className={`chip px-2.5 py-1 rounded-lg text-[11px] ${
                      active ? "active font-semibold" : ""
                    }`}
                  >
                    {toFaYear(yr)}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="space-y-1.5 pt-2.5 border-t border-subtle">
            <span className="text-[11px] font-semibold text-main block">نوع محتوا</span>
            <div className="flex flex-wrap gap-1.5">
              {dynamicContentTypes.map((ct) => {
                const active = activeTypes.includes(ct.id);
                return (
                  <button
                    key={ct.id}
                    type="button"
                    onClick={() => toggleContentType(ct.id)}
                    className={`chip px-2.5 py-1 rounded-lg text-[11px] ${
                      active ? "active font-semibold" : ""
                    }`}
                  >
                    {ct.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-subtle">
            <button
              type="button"
              onClick={clearAll}
              disabled={!hasFilters}
              className="text-[11px] text-muted hover:text-main disabled:opacity-40 transition"
            >
              پاک کردن
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="btn-primary px-3 py-1 rounded-lg text-[11px] font-semibold"
            >
              تأیید
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
