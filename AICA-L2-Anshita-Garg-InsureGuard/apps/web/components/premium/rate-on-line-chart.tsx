"use client";

import { useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartTooltipBox } from "@/components/dashboard/chart-tooltip";
import { Button } from "@/components/ui/button";
import { AXIS_TICK, GRID_STROKE } from "@/lib/chart-colors";
import { formatCrore } from "@/lib/format";
import type { ClassSeries, PremiumView } from "@/lib/premium/compute";
import { classStyle } from "@/lib/premium/colors";
import { cn } from "@/lib/utils";

type Mode = "rate" | "index";

const pct = (fraction: number) => {
  const p = fraction * 100;
  return `${p < 0.1 ? p.toFixed(3) : p.toFixed(2)}%`;
};

export function RateOnLineChart({
  data,
  series,
  classTotals,
}: {
  data: PremiumView["rateOnLine"];
  series: ClassSeries[];
  classTotals: PremiumView["classTotals"];
}) {
  const [mode, setMode] = useState<Mode>("rate");

  // Index mode: each class rebased to 100 at its first FY with a rate.
  const chartData = useMemo(() => {
    if (mode === "rate") return data;
    const base: Record<string, number> = {};
    return data.map((row) => {
      const out: Record<string, number | string | null> = { fy: row.fy };
      for (const s of series) {
        const v = row[s.name];
        if (typeof v === "number") {
          base[s.name] ??= v;
          out[s.name] = (v / base[s.name]) * 100;
        } else out[s.name] = null;
      }
      return out;
    });
  }, [data, series, mode]);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-1 self-start rounded-lg border p-0.5" role="group" aria-label="Rate on line view">
        {(["rate", "index"] as const).map((m) => (
          <Button
            key={m}
            size="sm"
            variant="ghost"
            aria-pressed={mode === m}
            onClick={() => setMode(m)}
            className={cn("h-7 px-2.5 text-xs", mode === m && "bg-accent text-accent-foreground")}
          >
            {m === "rate" ? "Rate % (log scale)" : "Index (first FY = 100)"}
          </Button>
        ))}
      </div>

      <div
        className="h-80"
        role="img"
        aria-label={`Rate on line by class: ${series
          .map((s) => `${s.name} ${data.map((r) => (typeof r[s.name] === "number" ? pct(r[s.name] as number) : "n/a")).join(" → ")}`)
          .join("; ")}`}
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={GRID_STROKE} strokeDasharray="3 3" />
            <XAxis dataKey="fy" tick={AXIS_TICK} tickLine={false} axisLine={false} />
            {mode === "rate" ? (
              <YAxis
                scale="log"
                domain={["auto", "auto"]}
                allowDataOverflow
                tick={AXIS_TICK}
                tickLine={false}
                axisLine={false}
                width={64}
                tickFormatter={(v: number) => pct(v)}
              />
            ) : (
              <YAxis
                domain={["auto", "auto"]}
                tick={AXIS_TICK}
                tickLine={false}
                axisLine={false}
                width={48}
                tickFormatter={(v: number) => v.toFixed(0)}
              />
            )}
            <Tooltip
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const fy = String(label);
                const rows = payload
                  .filter((p) => p.value !== null && p.value !== undefined)
                  .map((p) => {
                    const name = String(p.dataKey);
                    const totals = classTotals[fy]?.[name];
                    const rate = data.find((r) => r.fy === fy)?.[name];
                    const head = mode === "rate" ? pct(Number(p.value)) : `${Number(p.value).toFixed(1)} · ${typeof rate === "number" ? pct(rate) : ""}`;
                    return {
                      color: String(p.color),
                      label: name,
                      value: (
                        <span>
                          {head}
                          {totals ? (
                            <span className="ml-1.5 font-normal text-muted-foreground">
                              {formatCrore(totals.premium)} / {formatCrore(totals.sumInsured)}
                            </span>
                          ) : null}
                        </span>
                      ),
                    };
                  });
                return (
                  <ChartTooltipBox
                    title={
                      <span>
                        {fy}
                        <span className="ml-1.5 font-normal text-muted-foreground">rate · premium / sum insured</span>
                      </span>
                    }
                    rows={rows}
                  />
                );
              }}
            />
            {series.map((s) => {
              const st = classStyle(s.colorIndex);
              return (
                <Line
                  key={s.name}
                  type="monotone"
                  dataKey={s.name}
                  name={s.name}
                  stroke={st.color}
                  strokeWidth={2}
                  strokeDasharray={st.dash}
                  dot={{ r: 2.5 }}
                  activeDot={{ r: 4 }}
                  connectNulls
                  isAnimationActive={false}
                />
              );
            })}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
