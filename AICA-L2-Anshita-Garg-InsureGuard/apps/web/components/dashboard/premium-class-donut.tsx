"use client";

import { Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { OTHER_COLOR, SERIES_COLORS } from "@/lib/chart-colors";
import { formatCrore } from "@/lib/format";

type Slice = { name: string; value: number; share: number };

const pct = (s: number) => `${(s * 100).toFixed(1)}%`;

export function PremiumClassDonut({ data, total, fy }: { data: Slice[]; total: number; fy: string }) {
  const slices = data.map((d, i) => ({
    ...d,
    fill: d.name.startsWith("Other") ? OTHER_COLOR : SERIES_COLORS[i % SERIES_COLORS.length],
  }));

  return (
    <div className="flex flex-wrap items-center justify-center gap-6">
      <div
        className="relative h-52 w-52 shrink-0"
        role="img"
        aria-label={`${fy} premium by class: ${slices.map((s) => `${s.name} ${formatCrore(s.value)} (${pct(s.share)})`).join(", ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={slices}
              dataKey="value"
              nameKey="name"
              innerRadius="62%"
              outerRadius="92%"
              paddingAngle={2}
              stroke="hsl(var(--card))"
              strokeWidth={2}
              isAnimationActive={false}
            />
            <Tooltip
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const s = payload[0].payload as Slice & { fill: string };
                return (
                  <ChartTooltipBox
                    title={s.name}
                    rows={[
                      { color: s.fill, label: "Premium", value: formatCrore(s.value) },
                      { label: "Share", value: pct(s.share) },
                    ]}
                  />
                );
              }}
            />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-xs text-muted-foreground">{fy}</span>
          <span className="text-lg font-semibold tabular-nums">{formatCrore(total)}</span>
        </div>
      </div>

      <ul className="flex min-w-[15rem] flex-1 flex-col gap-2 text-sm">
        {slices.map((s) => (
          <li key={s.name} className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: s.fill }} />
            <span className="min-w-0 flex-1 leading-snug">{s.name}</span>
            <span className="tabular-nums text-muted-foreground">{pct(s.share)}</span>
            <span className="w-24 text-right font-medium tabular-nums">{formatCrore(s.value)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
