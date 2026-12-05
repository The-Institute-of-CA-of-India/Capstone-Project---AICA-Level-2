"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE } from "@/lib/chart-colors";
import { CRORE, formatCrore } from "@/lib/format";

type Row = { fy: string; sumInsured: number; premium: number };

const SI = CHART_COLOR.sky;
const PREMIUM = CHART_COLOR.teal;
const crTick = (v: number) => `₹${Math.round(v / CRORE).toLocaleString("en-IN")} Cr`;

export function SumInsuredPremiumChart({ data }: { data: Row[] }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: SI }} />
          Sum insured (left axis)
        </span>
        <span className="flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden>
            <line x1="1" y1="4" x2="17" y2="4" stroke={PREMIUM} strokeWidth="2" />
          </svg>
          Premium (right axis)
        </span>
      </div>
      <div
        className="h-72"
        role="img"
        aria-label={`Sum insured and premium by FY: ${data
          .map((d) => `${d.fy} sum insured ${formatCrore(d.sumInsured)}, premium ${formatCrore(d.premium)}`)
          .join("; ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 0, bottom: 0, left: 0 }} barCategoryGap="30%">
            <CartesianGrid vertical={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
            <XAxis dataKey="fy" tick={AXIS_TICK} tickLine={false} axisLine={false} />
            <YAxis yAxisId="si" tick={AXIS_TICK} tickLine={false} axisLine={false} width={104} tickFormatter={crTick} />
            <YAxis
              yAxisId="premium"
              orientation="right"
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={72}
              tickFormatter={crTick}
              domain={[0, "auto"]}
            />
            <Tooltip
              cursor={{ fill: "hsl(var(--muted) / 0.6)" }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const row = payload[0].payload as Row;
                return (
                  <ChartTooltipBox
                    title={label}
                    rows={[
                      { color: SI, label: "Sum insured", value: formatCrore(row.sumInsured) },
                      { color: PREMIUM, label: "Premium", value: formatCrore(row.premium) },
                      {
                        label: "Premium / sum insured",
                        value: row.sumInsured ? `${((row.premium / row.sumInsured) * 100).toFixed(3)}%` : "—",
                      },
                    ]}
                  />
                );
              }}
            />
            <Bar yAxisId="si" dataKey="sumInsured" name="Sum insured" fill={SI} fillOpacity={0.75} radius={[4, 4, 0, 0]} maxBarSize={40} isAnimationActive={false} />
            <Line
              yAxisId="premium"
              type="monotone"
              dataKey="premium"
              name="Premium"
              stroke={PREMIUM}
              strokeWidth={2.5}
              dot={{ r: 3.5, fill: PREMIUM }}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
