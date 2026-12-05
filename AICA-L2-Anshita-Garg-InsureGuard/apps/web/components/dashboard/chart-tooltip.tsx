"use client";

import type { ReactNode } from "react";

type Row = { color?: string; label: string; value: ReactNode };

/** Shared tooltip box for Recharts, styled with the theme. */
export function ChartTooltipBox({ title, rows }: { title?: ReactNode; rows: Row[] }) {
  return (
    <div className="min-w-[9rem] rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      {title ? <div className="mb-1 font-medium">{title}</div> : null}
      <div className="flex flex-col gap-1">
        {rows.map((r) => (
          <div key={r.label} className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              {r.color ? (
                <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: r.color }} />
              ) : null}
              {r.label}
            </span>
            <span className="font-medium tabular-nums">{r.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
