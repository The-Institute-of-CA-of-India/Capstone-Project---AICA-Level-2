"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { AXIS_TICK, CHART_COLOR, GRID_STROKE } from "@/lib/chart-colors";
import { CRORE, formatCrore } from "@/lib/format";

type Row = { insurer: string; lead: number; follower: number; total: number; share: number };

const LEAD = CHART_COLOR.teal;
const FOLLOWER = CHART_COLOR.violet;

/** Short axis label: "Kestrel General Insurance Ltd" → "Kestrel". The tooltip shows the full name. */
function shortName(name: string): string {
  return name
    .replace(/\s*\b(Insurance|Assurance)\b.*$/i, "")
    .replace(/\s+(Co\.?|Ltd\.?|Limited)$/i, "")
    .replace(/\s+General$/i, "")
    .trim() || name;
}

export function InsurerShareBar({ data, fy }: { data: Row[]; fy: string }) {
  const rows = data.map((d) => ({
    ...d,
    short: shortName(d.insurer),
    leadCr: d.lead / CRORE,
    followerCr: d.follower / CRORE,
  }));
  const height = Math.max(180, rows.length * 48 + 40);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: LEAD }} />
          Lead
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: FOLLOWER }} />
          Follower
        </span>
      </div>
      <div
        style={{ height }}
        role="img"
        aria-label={`${fy} premium by insurer: ${rows
          .map((r) => `${r.insurer} ${formatCrore(r.total)} (lead ${formatCrore(r.lead)}, follower ${formatCrore(r.follower)})`)
          .join("; ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 0 }} barSize={20}>
            <CartesianGrid horizontal={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
            <XAxis
              type="number"
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => `₹${v.toLocaleString("en-IN")} Cr`}
            />
            <YAxis
              type="category"
              dataKey="short"
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={120}
            />
            <Tooltip
              cursor={{ fill: "hsl(var(--muted) / 0.6)" }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const r = payload[0].payload as (typeof rows)[number];
                return (
                  <ChartTooltipBox
                    title={r.insurer}
                    rows={[
                      { color: LEAD, label: "Lead", value: formatCrore(r.lead) },
                      { color: FOLLOWER, label: "Follower", value: formatCrore(r.follower) },
                      { label: "Total", value: formatCrore(r.total) },
                      { label: "Share of premium", value: `${(r.share * 100).toFixed(1)}%` },
                    ]}
                  />
                );
              }}
            />
            <Bar dataKey="leadCr" name="Lead" stackId="share" fill={LEAD} isAnimationActive={false} />
            <Bar
              dataKey="followerCr"
              name="Follower"
              stackId="share"
              fill={FOLLOWER}
              radius={[0, 4, 4, 0]}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
