"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE, OTHER_COLOR } from "@/lib/chart-colors";
import { CRORE, formatCrore } from "@/lib/format";

type Row = { cause: string; incurred: number; count: number };

const truncate = (s: string, n = 24) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

export function CauseChart({ data }: { data: Row[] }) {
  const total = data.reduce((s, r) => s + r.incurred, 0);
  const rows = data.map((r) => ({ ...r, fill: r.cause.startsWith("Other (") ? OTHER_COLOR : CHART_COLOR.violet }));
  const height = Math.max(200, rows.length * 30 + 40);

  return (
    <div
      style={{ height }}
      role="img"
      aria-label={`Incurred by cause of loss: ${rows.map((r) => `${r.cause} ${formatCrore(r.incurred)} (${r.count} ${r.count === 1 ? "claim" : "claims"})`).join("; ")}`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }} barSize={16}>
          <CartesianGrid horizontal={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
          <XAxis
            type="number"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => `₹${Math.round(v / CRORE).toLocaleString("en-IN")} Cr`}
          />
          <YAxis
            type="category"
            dataKey="cause"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={190}
            interval={0}
            tickFormatter={(v: string) => truncate(v)}
          />
          <Tooltip
            cursor={{ fill: "hsl(var(--muted) / 0.6)" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const r = payload[0].payload as Row & { fill: string };
              return (
                <ChartTooltipBox
                  title={r.cause}
                  rows={[
                    { color: r.fill, label: "Incurred", value: formatCrore(r.incurred) },
                    { label: "Share", value: total ? `${((r.incurred / total) * 100).toFixed(1)}%` : "—" },
                    { label: "Claims", value: r.count },
                  ]}
                />
              );
            }}
          />
          <Bar dataKey="incurred" radius={[0, 4, 4, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
