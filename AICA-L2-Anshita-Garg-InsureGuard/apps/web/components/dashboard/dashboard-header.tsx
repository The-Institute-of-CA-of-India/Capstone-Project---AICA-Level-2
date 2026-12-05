import { CalendarDays, LayoutDashboard } from "lucide-react";
import type { ReactNode } from "react";

export function DashboardHeader({ children }: { children?: ReactNode }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-teal/10 text-brand-teal ring-1 ring-brand-teal/30">
          <LayoutDashboard className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Programme health at a glance. All amounts in INR crore.
          </p>
        </div>
      </div>
      {children}
    </div>
  );
}

export function AsOfChip({ label, note }: { label: string; note: string }) {
  return (
    <div className="flex items-center gap-2 self-start rounded-full border bg-card px-3 py-1.5 text-xs sm:self-auto">
      <CalendarDays className="h-3.5 w-3.5 text-brand-sky" />
      <span className="font-medium">As at {label}</span>
      <span className="text-muted-foreground">· {note}</span>
    </div>
  );
}
