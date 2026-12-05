import { Card, CardContent } from "@/components/ui/card";
import { DELAY_DAYS, type ClaimsView } from "@/lib/claims/compute";
import { formatCrore } from "@/lib/format";

function Stat({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1 bg-card px-4 py-3">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <span className="truncate text-xl font-semibold tabular-nums tracking-tight">{value}</span>
      {detail ? <span className="truncate text-xs text-muted-foreground">{detail}</span> : null}
    </div>
  );
}

export function ClaimsKpiStrip({ kpis }: { kpis: ClaimsView["kpis"] }) {
  const pct = (part: number) => (kpis.incurred ? `${((part / kpis.incurred) * 100).toFixed(1)}% of incurred` : undefined);
  return (
    <Card>
      <CardContent className="grid grid-cols-1 gap-px overflow-hidden rounded-xl bg-border p-0 sm:grid-cols-2 xl:grid-cols-5 [&>*:last-child]:sm:col-span-2 [&>*:last-child]:xl:col-span-1">
        <Stat
          label="Claims"
          value={kpis.count.toLocaleString("en-IN")}
          detail={`${kpis.openCount} open · ${kpis.delayedCount} intimated late (over ${DELAY_DAYS} days)`}
        />
        <Stat label="Total incurred" value={formatCrore(kpis.incurred)} detail="paid + outstanding" />
        <Stat label="Paid" value={formatCrore(kpis.paid)} detail={pct(kpis.paid)} />
        <Stat label="Outstanding" value={formatCrore(kpis.outstanding)} detail={pct(kpis.outstanding)} />
        <Stat
          label="Largest loss"
          value={kpis.largest ? formatCrore(kpis.largest.incurred) : "—"}
          detail={kpis.largest ? `${kpis.largest.claimNo} · ${kpis.largest.className}` : "No losses in this selection"}
        />
      </CardContent>
    </Card>
  );
}
