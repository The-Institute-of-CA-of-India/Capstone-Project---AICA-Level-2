"use client";

import {
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE } from "@/lib/chart-colors";
import { CRORE, formatCrore } from "@/lib/format";

type Point = { fy: string; count: number; nonNilCount: number; avgSeverity: number | null; incurred: number };

export function FrequencySeverityScatter({ data }: { data: Point[] }) {
  const points = data
    .filter((d) => d.avgSeverity !== null)
    .map((d) => ({ ...d, short: d.fy.replace(/^FY20/, "") }));

  return (
    <div
      className="h-72"
      role="img"
      aria-label={`Claim count vs average severity by FY: ${points
        .map((p) => `${p.fy} ${p.count} claims, average ${formatCrore(p.avgSeverity)}`)
        .join("; ")}`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 16, right: 24, bottom: 16, left: 0 }}>
          <CartesianGrid stroke={GRID_STROKE} strokeDasharray="3 3" />
          <XAxis
            type="number"
            dataKey="count"
            name="Claims"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            allowDecimals={false}
            domain={["dataMin - 1", "dataMax + 1"]}
            label={{ value: "Claim count", position: "insideBottom", offset: -8, fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
          />
          <YAxis
            type="number"
            dataKey="avgSeverity"
            name="Average severity"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={88}
            tickFormatter={(v: number) => `₹${(v / CRORE).toLocaleString("en-IN", { maximumFractionDigits: 1 })} Cr`}
          />
          <ZAxis range={[80, 80]} />
          <Tooltip
            cursor={{ strokeDasharray: "3 3" }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0].payload as Point;
              return (
                <ChartTooltipBox
                  title={p.fy}
                  rows={[
                    { label: "Claims", value: p.count },
                    { color: CHART_COLOR.sky, label: "Average severity", value: formatCrore(p.avgSeverity) },
                    { label: "Total incurred", value: formatCrore(p.incurred) },
                    ...(p.count !== p.nonNilCount
                      ? [{ label: "Nil claims excluded", value: p.count - p.nonNilCount }]
                      : []),
                  ]}
                />
              );
            }}
          />
          <Scatter data={points} fill={CHART_COLOR.sky} fillOpacity={0.85} isAnimationActive={false}>
            <LabelList dataKey="short" position="top" offset={8} style={{ fill: "hsl(var(--muted-foreground))", fontSize: 11 }} />
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}
