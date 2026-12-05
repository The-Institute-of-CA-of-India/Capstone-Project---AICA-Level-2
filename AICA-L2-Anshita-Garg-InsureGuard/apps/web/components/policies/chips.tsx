import type { ExpiryRag } from "@/lib/policies/compute";
import { cn } from "@/lib/utils";

const RAG_STYLE: Record<ExpiryRag, { dot: string; chip: string; label: string }> = {
  expired: { label: "Expired", dot: "bg-muted-foreground", chip: "bg-muted text-muted-foreground ring-border" },
  red: { label: "Red", dot: "bg-brand-coral", chip: "bg-brand-coral/10 text-brand-coral ring-brand-coral/30" },
  amber: { label: "Amber", dot: "bg-brand-amber", chip: "bg-brand-amber/10 text-brand-amber ring-brand-amber/30" },
  green: { label: "Green", dot: "bg-brand-teal", chip: "bg-brand-teal/10 text-brand-teal ring-brand-teal/30" },
};

export function daysToExpiryText(days: number): string {
  if (days < 0) return days === -1 ? "Expired 1 day ago" : `Expired ${-days} days ago`;
  if (days === 0) return "Expires today";
  return days === 1 ? "1 day" : `${days.toLocaleString("en-IN")} days`;
}

/** Days to expiry with the dashboard's RAG colours; the text carries the meaning, not only the colour. */
export function ExpiryChip({ days, rag, className }: { days: number; rag: ExpiryRag; className?: string }) {
  const s = RAG_STYLE[rag];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium tabular-nums ring-1",
        s.chip,
        className,
      )}
      title={rag === "expired" ? "Past the policy end date" : `RAG ${s.label}: red ≤ 30 days, amber 31–60, green over 60`}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", s.dot)} aria-hidden />
      {daysToExpiryText(days)}
    </span>
  );
}

const STATUS_DOT: Record<string, string> = {
  active: "bg-brand-teal",
  renewed: "bg-brand-sky",
  draft: "bg-brand-amber",
  expired: "bg-brand-coral",
  cancelled: "bg-muted-foreground",
};

export function policyStatusLabel(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function PolicyStatus({ status }: { status: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs">
      <span className={cn("h-1.5 w-1.5 rounded-full", STATUS_DOT[status] ?? "bg-muted-foreground")} aria-hidden />
      {policyStatusLabel(status)}
    </span>
  );
}
