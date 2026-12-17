"use client";

import type { ChatFilters } from "@/lib/api";

const CONTENT_TYPE_CHIPS: Array<{ id: string; label: string }> = [
  { id: "link", label: "مقاله/وب" },
  { id: "photo", label: "تصویر" },
  { id: "video", label: "ویدیو" },
];

interface FilterBarProps {
  availableYears: number[];
  filters: ChatFilters;
  onChangeFilters: (updater: (prev: ChatFilters) => ChatFilters) => void;
  compact?: boolean;
}

export function FilterBar({
  availableYears,
  filters,
  onChangeFilters,
  compact = false,
}: FilterBarProps) {
  const toggleContentType = (ct: string) => {
    onChangeFilters((prev) => {
      const current = prev.content_types ?? [];
      const next = current.includes(ct)
        ? current.filter((item) => item !== ct)
        : [...current, ct];
      return { ...prev, content_types: next };
    });
  };

  return (
    <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
      {compact && <span className="text-muted ml-0.5">فیلتر:</span>}
      <button
        type="button"
        onClick={() => onChangeFilters((f) => ({ ...f, year: null }))}
        className={`chip px-2 py-0.5 rounded-lg ${filters.year === null ? "active" : ""}`}
      >
        همه سال‌ها
      </button>
      {availableYears.slice(0, 4).map((yr) => (
        <button
          key={yr}
          type="button"
          onClick={() =>
            onChangeFilters((f) => ({ ...f, year: f.year === yr ? null : yr }))
          }
          className={`chip px-2 py-0.5 rounded-lg ${filters.year === yr ? "active" : ""}`}
        >
          {yr.toLocaleString("fa-IR", { useGrouping: false })}
        </button>
      ))}
      <span className="h-3.5 w-px bg-[var(--border-subtle)] mx-0.5" />
      {CONTENT_TYPE_CHIPS.map((ct) => (
        <button
          key={ct.id}
          type="button"
          onClick={() => toggleContentType(ct.id)}
          className={`chip px-2 py-0.5 rounded-lg ${
            filters.content_types?.includes(ct.id) ? "active" : ""
          }`}
        >
          {ct.label}
        </button>
      ))}
    </div>
  );
}
