"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE } from "@/lib/chart-colors";
import { CRORE, formatCrore } from "@/lib/format";

type Row = { fy: string; paid: number; outstanding: number; count: number };

const PAID = CHART_COLOR.teal;
const OUT = CHART_COLOR.coral;

export function PaidOutstandingChart({ data }: { data: Row[] }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: PAID }} /> Paid
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: OUT }} /> Outstanding
        </span>
      </div>
      <div
        className="h-72"
        role="img"
        aria-label={`Paid and outstanding by FY of loss: ${data
          .map((d) => `${d.fy} paid ${formatCrore(d.paid)}, outstanding ${formatCrore(d.outstanding)}`)
          .join("; ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap="20%">
            <CartesianGrid vertical={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
            <XAxis dataKey="fy" tick={AXIS_TICK} tickLine={false} axisLine={false} interval="preserveStartEnd" />
            <YAxis
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={76}
              tickFormatter={(v: number) => `₹${Math.round(v / CRORE).toLocaleString("en-IN")} Cr`}
            />
            <Tooltip
              cursor={{ fill: "hsl(var(--muted) / 0.6)" }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const r = payload[0].payload as Row;
                return (
                  <ChartTooltipBox
                    title={label}
                    rows={[
                      { color: PAID, label: "Paid", value: formatCrore(r.paid) },
                      { color: OUT, label: "Outstanding", value: formatCrore(r.outstanding) },
                      { label: "Incurred", value: formatCrore(r.paid + r.outstanding) },
                      { label: "Claims", value: r.count },
                    ]}
                  />
                );
              }}
            />
            <Bar dataKey="paid" name="Paid" stackId="inc" fill={PAID} isAnimationActive={false} />
            <Bar dataKey="outstanding" name="Outstanding" stackId="inc" fill={OUT} radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
