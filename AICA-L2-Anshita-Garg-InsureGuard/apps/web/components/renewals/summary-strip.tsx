import { RAG_STYLE } from "@/components/renewals/rag";
import { Card, CardContent } from "@/components/ui/card";
import { formatCrore } from "@/lib/format";
import type { RenewalRag, RenewalSummary } from "@/lib/renewals/compute";
import { cn } from "@/lib/utils";

function RagTile({ rag, count }: { rag: RenewalRag; count: number }) {
  const s = RAG_STYLE[rag];
  return (
    <div className="flex min-w-0 flex-col gap-1 bg-card px-4 py-3">
      <span className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
        <span className={cn("h-2 w-2 rounded-full", s.dot)} aria-hidden />
        {s.label}
      </span>
      <span className={cn("text-2xl font-semibold tabular-nums tracking-tight", count ? s.text : "text-muted-foreground")}>{count}</span>
      <span className="truncate text-xs text-muted-foreground">{s.range}</span>
    </div>
  );
}

export function RenewalSummaryStrip({ summary }: { summary: RenewalSummary }) {
  const showLapsed = summary.counts.lapsed > 0;
  return (
    <Card>
      <CardContent
        className={cn(
          "grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-border p-0 sm:grid-cols-3",
          showLapsed
            ? "lg:grid-cols-[repeat(5,minmax(0,1fr))_minmax(0,1.5fr)_minmax(0,1.5fr)]"
            : "lg:grid-cols-[repeat(4,minmax(0,1fr))_minmax(0,1.5fr)_minmax(0,1.5fr)]",
        )}
      >
        {showLapsed ? <RagTile rag="lapsed" count={summary.counts.lapsed} /> : null}
        <RagTile rag="red" count={summary.counts.red} />
        <RagTile rag="amber" count={summary.counts.amber} />
        <RagTile rag="yellow" count={summary.counts.yellow} />
        <RagTile rag="green" count={summary.counts.green} />
        <div className="flex min-w-0 flex-col gap-1 bg-card px-4 py-3">
          <span className="text-xs font-medium text-muted-foreground">Premium due in 90 days</span>
          <span className="truncate text-2xl font-semibold tabular-nums tracking-tight">{formatCrore(summary.premiumWithin90)}</span>
          <span className="truncate text-xs text-muted-foreground">
            {summary.countWithin90} {summary.countWithin90 === 1 ? "policy" : "policies"} · {summary.readyWithin90} ready
          </span>
        </div>
        <div className="flex min-w-0 flex-col gap-1 bg-card px-4 py-3">
          <span className="text-xs font-medium text-muted-foreground">Checklist steps overdue</span>
          <span className={cn("text-2xl font-semibold tabular-nums tracking-tight", summary.overdueSteps ? "text-brand-coral" : "text-brand-teal")}>
            {summary.overdueSteps}
          </span>
          <span className="truncate text-xs text-muted-foreground">open, past target date</span>
        </div>
      </CardContent>
    </Card>
  );
}
