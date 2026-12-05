"use client";

import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE } from "@/lib/chart-colors";
import { formatCrore } from "@/lib/format";

type Bucket = { label: string; count: number; outstanding: number; claims: string[] };

// Older buckets get warmer colours.
const COLORS = [CHART_COLOR.teal, CHART_COLOR.sky, CHART_COLOR.amber, CHART_COLOR.coral];

export function AgeingChart({ data }: { data: Bucket[] }) {
  const rows = data.map((d, i) => ({ ...d, fill: COLORS[i % COLORS.length] }));
  return (
    <div className="flex flex-col gap-3">
      <div
        className="h-56"
        role="img"
        aria-label={`Open claims by age: ${rows.map((r) => `${r.label} ${r.count} ${r.count === 1 ? "claim" : "claims"}, ${formatCrore(r.outstanding)} outstanding`).join("; ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 20, right: 8, bottom: 0, left: 0 }} barCategoryGap="25%">
            <CartesianGrid vertical={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
            <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={false} interval={0} />
            <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} width={32} allowDecimals={false} />
            <Tooltip
              cursor={{ fill: "hsl(var(--muted) / 0.6)" }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const b = payload[0].payload as Bucket & { fill: string };
                return (
                  <ChartTooltipBox
                    title={b.label}
                    rows={[
                      { color: b.fill, label: "Open claims", value: b.count },
                      { label: "Outstanding", value: formatCrore(b.outstanding) },
                      ...b.claims.slice(0, 8).map((c) => ({ label: c, value: "" })),
                      ...(b.claims.length > 8 ? [{ label: `+${b.claims.length - 8} more`, value: "" }] : []),
                    ]}
                  />
                );
              }}
            />
            <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={false}>
              <LabelList dataKey="count" position="top" style={{ fill: "hsl(var(--foreground))", fontSize: 12, fontWeight: 600 }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
        {rows.map((r) => (
          <li key={r.label} className="flex flex-col rounded-lg border px-3 py-2">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: r.fill }} />
              {r.label}
            </span>
            <span className="font-medium tabular-nums">{formatCrore(r.outstanding)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
