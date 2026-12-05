"use client";

import { useId } from "react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, YAxis } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { CHART_COLOR } from "@/lib/chart-colors";
import { formatCrore } from "@/lib/format";
import type { SparkPoint } from "@/lib/dashboard/compute";
import type { Accent } from "@/lib/nav";

export type SparkValueType = "crore" | "count";

export function Sparkline({
  data,
  accent,
  valueType,
  label,
}: {
  data: SparkPoint[];
  accent: Accent;
  valueType: SparkValueType;
  label: string;
}) {
  const gradientId = `spark-${useId().replace(/:/g, "")}`;
  const color = CHART_COLOR[accent];

  if (data.length < 2) {
    return <div className="h-12 rounded-md bg-muted/40" aria-hidden />;
  }

  const values = data.map((d) => d.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const pad = (max - min) * 0.15 || Math.abs(max) * 0.1 || 1;
  // Fit the line to the data range (never below zero) so modest growth is visible.
  const sparkDomain: [number, number] = [Math.max(0, min - pad), max + pad];

  const fmt = (v: number) => (valueType === "crore" ? formatCrore(v) : v.toLocaleString("en-IN"));
  const summary = `${label} trend: ${data.map((d) => `${d.label} ${fmt(d.value)}`).join(", ")}`;

  return (
    <div className="h-12" role="img" aria-label={summary}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 4, right: 2, bottom: 2, left: 2 }}>
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity={0.35} />
              <stop offset="100%" stopColor={color} stopOpacity={0} />
            </linearGradient>
          </defs>
          <YAxis hide domain={sparkDomain} />
          <Tooltip
            cursor={{ stroke: color, strokeOpacity: 0.3 }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <ChartTooltipBox
                  title={payload[0].payload.label}
                  rows={[{ color, label, value: fmt(Number(payload[0].value)) }]}
                />
              ) : null
            }
          />
          <Area
            type="monotone"
            dataKey="value"
            stroke={color}
            strokeWidth={2}
            fill={`url(#${gradientId})`}
            dot={false}
            activeDot={{ r: 3 }}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
