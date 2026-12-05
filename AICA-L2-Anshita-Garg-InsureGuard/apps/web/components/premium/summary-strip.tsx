import { TrendingDown, TrendingUp } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import type { Cagr } from "@/lib/premium/compute";
import { formatCrore } from "@/lib/format";
import { cn } from "@/lib/utils";

function rate(r: number | null): string {
  if (r === null || !Number.isFinite(r)) return "—";
  return `${r >= 0 ? "+" : "−"}${Math.abs(r * 100).toFixed(1)}%`;
}

function Stat({
  label,
  value,
  detail,
  trend,
}: {
  label: string;
  value: string;
  detail: string;
  trend?: number | null;
}) {
  const Icon = trend === undefined || trend === null ? null : trend >= 0 ? TrendingUp : TrendingDown;
  return (
    <div className="flex min-w-0 flex-col gap-1 bg-card px-4 py-3">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <span className="flex items-center gap-2 text-xl font-semibold tabular-nums tracking-tight">
        {value}
        {Icon ? (
          <Icon className={cn("h-4 w-4", (trend ?? 0) >= 0 ? "text-brand-amber" : "text-brand-teal")} aria-hidden />
        ) : null}
      </span>
      <span className="text-xs text-muted-foreground">{detail}</span>
    </div>
  );
}

export function SummaryStrip({ cagr, latestRol }: { cagr: Cagr | null; latestRol: number | null }) {
  if (!cagr) {
    return (
      <Card>
        <CardContent className="px-4 py-3 text-sm text-muted-foreground">
          Select at least two financial years to see compound annual growth.
        </CardContent>
      </Card>
    );
  }
  const span = `${cagr.fromFy} → ${cagr.toFy}, ${cagr.years} ${cagr.years === 1 ? "year" : "years"} of growth`;

  return (
    <Card>
      <CardContent className="grid grid-cols-1 gap-px overflow-hidden rounded-xl bg-border p-0 sm:grid-cols-2 xl:grid-cols-5 [&>*:last-child]:sm:col-span-2 [&>*:last-child]:xl:col-span-1">
        <Stat label="Premium CAGR" value={rate(cagr.premium.rate)} detail={span} trend={cagr.premium.rate} />
        <Stat label="Sum insured CAGR" value={rate(cagr.sumInsured.rate)} detail={span} trend={cagr.sumInsured.rate} />
        <Stat
          label={`Premium ${cagr.toFy}`}
          value={formatCrore(cagr.premium.to)}
          detail={`from ${formatCrore(cagr.premium.from)} in ${cagr.fromFy}`}
        />
        <Stat
          label={`Sum insured ${cagr.toFy}`}
          value={formatCrore(cagr.sumInsured.to)}
          detail={`from ${formatCrore(cagr.sumInsured.from)} in ${cagr.fromFy}`}
        />
        <Stat
          label={`Rate on line ${cagr.toFy}`}
          value={latestRol === null ? "—" : `${(latestRol * 100).toFixed(3)}%`}
          detail="premium ÷ sum insured, selected classes"
        />
      </CardContent>
    </Card>
  );
}
