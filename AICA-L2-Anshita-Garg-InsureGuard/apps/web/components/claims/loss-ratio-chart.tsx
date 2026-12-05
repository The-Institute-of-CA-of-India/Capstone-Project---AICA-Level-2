"use client";

import {
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE } from "@/lib/chart-colors";
import { formatCrore } from "@/lib/format";

type Row = { fy: string; premium: number; incurred: number; ratio: number };

const pct = (r: number) => `${(r * 100).toFixed(1)}%`;

export function LossRatioChart({ data }: { data: Row[] }) {
  const rows = data.map((d) => ({ ...d, pct: d.ratio * 100 }));
  const max = Math.max(110, ...rows.map((r) => r.pct));

  return (
    <div
      className="h-64"
      role="img"
      aria-label={`Loss ratio by FY: ${rows.map((r) => `${r.fy} ${pct(r.ratio)}`).join(", ")}`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={rows} margin={{ top: 24, right: 24, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
          <XAxis dataKey="fy" tick={AXIS_TICK} tickLine={false} axisLine={false} padding={{ left: 28, right: 28 }} />
          <YAxis
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={48}
            domain={[0, Math.ceil(max / 25) * 25]}
            tickFormatter={(v: number) => `${v}%`}
          />
          <ReferenceLine
            y={100}
            stroke={CHART_COLOR.coral}
            strokeDasharray="4 4"
            label={{ value: "100%", position: "insideTopRight", fill: CHART_COLOR.coral, fontSize: 11 }}
          />
          <Tooltip
            content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              const r = payload[0].payload as Row;
              return (
                <ChartTooltipBox
                  title={label}
                  rows={[
                    { color: CHART_COLOR.violet, label: "Loss ratio", value: pct(r.ratio) },
                    { label: "Incurred", value: formatCrore(r.incurred) },
                    { label: "Premium", value: formatCrore(r.premium) },
                  ]}
                />
              );
            }}
          />
          <Line
            type="monotone"
            dataKey="pct"
            stroke={CHART_COLOR.violet}
            strokeWidth={2.5}
            dot={{ r: 4, fill: CHART_COLOR.violet }}
            isAnimationActive={false}
          >
            <LabelList dataKey="pct" position="top" offset={10} formatter={(v: unknown) => `${Number(v).toFixed(0)}%`} style={{ fill: "hsl(var(--foreground))", fontSize: 11 }} />
          </Line>
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
