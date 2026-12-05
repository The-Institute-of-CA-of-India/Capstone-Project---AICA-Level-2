import { Clock } from "lucide-react";

import { DELAY_DAYS } from "@/lib/claims/compute";

/** Text chip so the flag does not rely on colour alone. */
export function DelayChip({ delayed, days }: { delayed: boolean; days: number }) {
  if (!delayed) {
    return <span className="text-xs text-muted-foreground tabular-nums">{days}d</span>;
  }
  return (
    <span
      className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-brand-coral/10 px-2 py-0.5 text-xs font-medium text-brand-coral ring-1 ring-brand-coral/30"
      title={`Intimated ${days} days after the loss (more than ${DELAY_DAYS})`}
    >
      <Clock className="h-3 w-3" aria-hidden />
      Delayed · {days}d
    </span>
  );
}

export function StatusText({ status }: { status: string }) {
  const open = status === "intimated" || status === "under_survey" || status === "open";
  const nil = status === "repudiated" || status === "withdrawn";
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs">
      <span
        className={
          open ? "h-1.5 w-1.5 rounded-full bg-brand-amber" : nil ? "h-1.5 w-1.5 rounded-full bg-muted-foreground" : "h-1.5 w-1.5 rounded-full bg-brand-teal"
        }
        aria-hidden
      />
      {status.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())}
    </span>
  );
}
