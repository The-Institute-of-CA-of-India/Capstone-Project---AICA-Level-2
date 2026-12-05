import type { LucideIcon } from "lucide-react";

import { Sparkline, type SparkValueType } from "@/components/dashboard/sparkline";
import { Card, CardContent } from "@/components/ui/card";
import type { Kpi } from "@/lib/dashboard/compute";
import { formatChange, formatCrore } from "@/lib/format";
import { ACCENT_CLASSES, type Accent } from "@/lib/nav";
import { cn } from "@/lib/utils";

export function KpiTile({
  title,
  kpi,
  icon: Icon,
  accent,
  valueType,
  secondaryLabel,
  sparkLabel,
}: {
  title: string;
  kpi: Kpi;
  icon: LucideIcon;
  accent: Accent;
  /** How the headline value is shown. Sparkline units are set by sparkType. */
  valueType: SparkValueType;
  secondaryLabel?: string;
  sparkLabel: string;
}) {
  const a = ACCENT_CLASSES[accent];
  const value = valueType === "crore" ? formatCrore(kpi.value) : kpi.value.toLocaleString("en-IN");
  const change = formatChange(kpi.change);
  const sparkType: SparkValueType =
    valueType === "crore" || kpi.secondary !== undefined ? "crore" : "count";

  return (
    <Card className="flex flex-col overflow-hidden">
      <CardContent className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="text-sm font-medium text-muted-foreground">{title}</span>
          <span className={cn("flex h-8 w-8 items-center justify-center rounded-lg", a.bg, a.text)}>
            <Icon className="h-4 w-4" />
          </span>
        </div>

        <div>
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <span className="text-2xl font-semibold tracking-tight tabular-nums">{value}</span>
            {kpi.secondary !== undefined ? (
              <span className="text-sm font-medium tabular-nums text-muted-foreground">
                {formatCrore(kpi.secondary)}
                {secondaryLabel ? ` ${secondaryLabel}` : ""}
              </span>
            ) : null}
            {change ? (
              <span
                className={cn(
                  "rounded-full px-1.5 py-0.5 text-xs font-medium tabular-nums",
                  (kpi.change ?? 0) >= 0
                    ? "bg-brand-teal/10 text-brand-teal"
                    : "bg-brand-coral/10 text-brand-coral",
                )}
              >
                {change}
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{kpi.caption}</p>
        </div>

        <div className="mt-auto">
          <Sparkline data={kpi.spark} accent={accent} valueType={sparkType} label={sparkLabel} />
        </div>
      </CardContent>
    </Card>
  );
}
