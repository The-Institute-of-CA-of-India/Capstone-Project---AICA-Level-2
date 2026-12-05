import type { RenewalRag } from "@/lib/renewals/compute";
import { cn } from "@/lib/utils";

export const RAG_STYLE: Record<
  RenewalRag,
  { label: string; range: string; dot: string; chip: string; bar: string; text: string; tint: string }
> = {
  lapsed: {
    label: "Lapsed",
    range: "not renewed",
    dot: "bg-brand-coral",
    chip: "bg-brand-coral text-white ring-brand-coral",
    bar: "bg-brand-coral",
    text: "text-brand-coral",
    tint: "bg-brand-coral/10",
  },
  red: {
    label: "Red",
    range: "0–30 days",
    dot: "bg-brand-coral",
    chip: "bg-brand-coral/10 text-brand-coral ring-brand-coral/30",
    bar: "bg-brand-coral",
    text: "text-brand-coral",
    tint: "bg-brand-coral/10",
  },
  amber: {
    label: "Amber",
    range: "31–60 days",
    dot: "bg-brand-amber",
    chip: "bg-brand-amber/10 text-brand-amber ring-brand-amber/30",
    bar: "bg-brand-amber",
    text: "text-brand-amber",
    tint: "bg-brand-amber/10",
  },
  yellow: {
    label: "Yellow",
    range: "61–90 days",
    dot: "bg-rag-yellow",
    chip: "bg-rag-yellow/15 text-rag-yellow-ink ring-rag-yellow/50",
    bar: "bg-rag-yellow",
    text: "text-rag-yellow-ink",
    tint: "bg-rag-yellow/15",
  },
  green: {
    label: "Green",
    range: "over 90 days",
    dot: "bg-brand-teal",
    chip: "bg-brand-teal/10 text-brand-teal ring-brand-teal/30",
    bar: "bg-brand-teal",
    text: "text-brand-teal",
    tint: "bg-brand-teal/10",
  },
};

export function RagChip({ rag, className }: { rag: RenewalRag; className?: string }) {
  const s = RAG_STYLE[rag];
  return (
    <span
      className={cn("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1", s.chip, className)}
      title={`${s.label}: ${s.range}`}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", rag === "lapsed" ? "bg-white" : s.dot)} aria-hidden />
      {s.label}
    </span>
  );
}

export function RagLegend({ className }: { className?: string }) {
  return (
    <div className={cn("flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground", className)}>
      {(["red", "amber", "yellow", "green"] as const).map((r) => (
        <span key={r} className="flex items-center gap-1.5">
          <span className={cn("h-2 w-2 rounded-full", RAG_STYLE[r].dot)} aria-hidden />
          {RAG_STYLE[r].label} {RAG_STYLE[r].range}
        </span>
      ))}
    </div>
  );
}

/** The days-remaining figure, shown large; the caption says what it means in words. */
export function DaysRemaining({ days, rag, size = "lg" }: { days: number; rag: RenewalRag; size?: "md" | "lg" }) {
  const caption = days < 0 ? `day${days === -1 ? "" : "s"} overdue` : days === 0 ? "expires today" : `day${days === 1 ? "" : "s"} left`;
  return (
    <div className="flex min-w-[4.5rem] flex-col items-center leading-none" aria-label={days < 0 ? `${-days} ${caption}` : days === 0 ? "Expires today" : `${days} ${caption}`}>
      <span className={cn("font-semibold tabular-nums tracking-tight", size === "lg" ? "text-4xl" : "text-3xl", RAG_STYLE[rag].text)} aria-hidden>
        {Math.abs(days)}
      </span>
      <span className="mt-1 whitespace-nowrap text-[11px] font-medium uppercase tracking-wide text-muted-foreground" aria-hidden>
        {caption}
      </span>
    </div>
  );
}
