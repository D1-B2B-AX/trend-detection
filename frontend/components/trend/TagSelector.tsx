"use client";

import type { TagDef } from "@/lib/trend";

export function TagSelector({
  title,
  axis,
  options,
  selected,
  onToggle,
  disabled = false,
}: {
  title: string;
  axis: "discipline" | "industry";
  options: TagDef[];
  selected: string[];
  onToggle: (id: string) => void;
  disabled?: boolean;
}) {
  return (
    <div>
      <div className="flex items-baseline justify-between mb-2">
        <h3 className="text-sm font-semibold text-ink">{title}</h3>
        <span className="text-xs text-mute">{selected.length}개 선택</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {options.map((opt) => {
          const active = selected.includes(opt.id);
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => onToggle(opt.id)}
              disabled={disabled}
              title={opt.description}
              className={
                "px-3 py-1.5 rounded-full text-sm border transition " +
                (disabled ? "opacity-50 cursor-not-allowed " : "") +
                (active
                  ? "bg-accent text-white border-accent shadow-sm"
                  : "bg-white text-ink border-line " +
                    (disabled ? "" : "hover:border-accent/60 hover:bg-soft"))
              }
            >
              {opt.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
