"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, GRID_STROKE } from "@/lib/chart-colors";
import { CRORE, formatCrore } from "@/lib/format";
import type { ClassSeries } from "@/lib/premium/compute";
import { classStyle } from "@/lib/premium/colors";

type Row = Record<string, number | string>;

export function PremiumByClassChart({ data, series }: { data: Row[]; series: ClassSeries[] }) {
  const summary = data
    .map((row) => `${row.fy}: ${formatCrore(series.reduce((s, c) => s + Number(row[c.name] ?? 0), 0))}`)
    .join(", ");

  return (
    <div className="h-72" role="img" aria-label={`Premium by class by financial year. Totals ${summary}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap="25%">
          <CartesianGrid vertical={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
          <XAxis dataKey="fy" tick={AXIS_TICK} tickLine={false} axisLine={false} />
          <YAxis
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={72}
            tickFormatter={(v: number) => `₹${(v / CRORE).toLocaleString("en-IN")} Cr`}
          />
          <Tooltip
            cursor={{ fill: "hsl(var(--muted) / 0.6)" }}
            content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              const rows = payload
                .filter((p) => Number(p.value) > 0)
                .sort((a, b) => Number(b.value) - Number(a.value))
                .map((p) => ({
                  color: String(p.color),
                  label: String(p.name),
                  value: formatCrore(Number(p.value)),
                }));
              const total = payload.reduce((s, p) => s + Number(p.value ?? 0), 0);
              return <ChartTooltipBox title={label} rows={[...rows, { label: "Total", value: formatCrore(total) }]} />;
            }}
          />
          {series.map((s, i) => {
            const st = classStyle(s.colorIndex);
            return (
              <Bar
                key={s.name}
                dataKey={s.name}
                name={s.name}
                stackId="premium"
                fill={st.color}
                fillOpacity={st.opacity}
                radius={i === series.length - 1 ? [4, 4, 0, 0] : 0}
                isAnimationActive={false}
              />
            );
          })}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
