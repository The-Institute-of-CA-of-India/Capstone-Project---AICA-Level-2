"use client";

import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE } from "@/lib/chart-colors";
import { CRORE, formatChange, formatCrore, formatRate } from "@/lib/format";
import type { HistoryRow } from "@/lib/policies/compute";

const PREMIUM = CHART_COLOR.violet;
const RATE = CHART_COLOR.amber;

const crTick = (v: number) => {
  const cr = v / CRORE;
  return `₹${cr.toLocaleString("en-IN", { maximumFractionDigits: cr < 10 ? 1 : 0 })} Cr`;
};

export function PremiumRateChart({ data }: { data: HistoryRow[] }) {
  const rows = data.map((d) => ({ ...d, ratePct: d.rateOnLine === null ? null : d.rateOnLine * 100 }));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: PREMIUM }} />
          Premium (left axis)
        </span>
        <span className="flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden>
            <line x1="1" y1="4" x2="17" y2="4" stroke={RATE} strokeWidth="2" />
          </svg>
          Rate on line (right axis)
        </span>
      </div>
      <div
        className="h-72"
        role="img"
        aria-label={`Premium and rate on line by FY: ${data
          .map((d) => `${d.fy} premium ${formatCrore(d.premium)}, rate ${formatRate(d.rateOnLine)}`)
          .join("; ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 0, bottom: 0, left: 0 }} barCategoryGap="30%">
            <CartesianGrid vertical={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
            <XAxis dataKey="fy" tick={AXIS_TICK} tickLine={false} axisLine={false} />
            <YAxis yAxisId="premium" tick={AXIS_TICK} tickLine={false} axisLine={false} width={80} tickFormatter={crTick} />
            <YAxis
              yAxisId="rate"
              orientation="right"
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={60}
              domain={[0, "auto"]}
              tickFormatter={(v: number) => `${v.toLocaleString("en-IN", { maximumFractionDigits: 3 })}%`}
            />
            <Tooltip
              cursor={{ fill: "hsl(var(--muted) / 0.6)" }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const r = payload[0].payload as HistoryRow;
                return (
                  <ChartTooltipBox
                    title={label}
                    rows={[
                      { color: PREMIUM, label: "Premium", value: formatCrore(r.premium) },
                      { label: "Change on last FY", value: formatChange(r.premiumChange) ?? "—" },
                      { color: RATE, label: "Rate on line", value: formatRate(r.rateOnLine) },
                      { label: "Sum insured", value: formatCrore(r.sumInsured) },
                      { label: "Deductible", value: formatCrore(r.deductible) },
                      { label: `Incurred (${r.claimCount} ${r.claimCount === 1 ? "claim" : "claims"})`, value: formatCrore(r.incurred) },
                      { label: "Loss ratio", value: r.lossRatio === null ? "—" : `${(r.lossRatio * 100).toFixed(1)}%` },
                    ]}
                  />
                );
              }}
            />
            <Bar
              yAxisId="premium"
              dataKey="premium"
              name="Premium"
              fill={PREMIUM}
              fillOpacity={0.8}
              radius={[4, 4, 0, 0]}
              maxBarSize={48}
              isAnimationActive={false}
            />
            <Line
              yAxisId="rate"
              type="monotone"
              dataKey="ratePct"
              name="Rate on line"
              stroke={RATE}
              strokeWidth={2.5}
              dot={{ r: 3.5, fill: RATE }}
              connectNulls
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
