import { DaysRemaining, RAG_STYLE, RagLegend } from "@/components/renewals/rag";
import { formatCrore, formatDate } from "@/lib/format";
import { monthTicks, WINDOW_DAYS, type RenewalRow } from "@/lib/renewals/compute";
import { cn } from "@/lib/utils";

const pct = (days: number) => `${(Math.min(Math.max(days, 0), WINDOW_DAYS) / WINDOW_DAYS) * 100}%`;

/** Faint bands behind every track so the RAG thresholds read at a glance. */
function Zones() {
  return (
    <>
      <div className="absolute inset-y-0 left-0 bg-brand-coral/[0.07]" style={{ width: pct(30) }} />
      <div className="absolute inset-y-0 bg-brand-amber/[0.08]" style={{ left: pct(30), width: `calc(${pct(60)} - ${pct(30)})` }} />
      <div className="absolute inset-y-0 bg-rag-yellow/[0.12]" style={{ left: pct(60), width: `calc(${pct(90)} - ${pct(60)})` }} />
    </>
  );
}

function Gridlines({ ticks }: { ticks: ReturnType<typeof monthTicks> }) {
  return (
    <>
      {ticks.map((t) => (
        <div key={t.key} className="absolute inset-y-0 w-px bg-border" style={{ left: `${t.offset * 100}%` }} aria-hidden />
      ))}
    </>
  );
}

export function RenewalTimeline({ rows, asOf }: { rows: RenewalRow[]; asOf: string }) {
  const ticks = monthTicks(asOf);

  return (
    <div className="flex flex-col gap-3">
      <RagLegend />

      {/* Month axis */}
      <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-[17rem_1fr]">
        <div className="hidden text-xs text-muted-foreground sm:block">Days remaining · policy</div>
        <div className="relative h-5 text-[11px] text-muted-foreground" aria-hidden>
          <span className="absolute left-0">Today</span>
          {ticks.map((t, i) => (
            <span
              key={t.key}
              className={cn(
                "absolute -translate-x-1/2 whitespace-nowrap",
                i % 3 !== 2 && "hidden md:inline",
                (t.offset < 0.05 || t.offset > 0.95) && "!hidden", // too close to "Today" or the right edge
              )}
              style={{ left: `${t.offset * 100}%` }}
            >
              {t.short}
            </span>
          ))}
        </div>
      </div>

      <ol className="flex flex-col divide-y rounded-lg border">
        {rows.map((r) => {
          const s = RAG_STYLE[r.rag];
          return (
            <li key={r.id}>
              <a
                href={`#renewal-${r.id}`}
                className="grid grid-cols-1 items-center gap-x-4 gap-y-2 px-3 py-3 transition-colors hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none sm:grid-cols-[17rem_1fr]"
                aria-label={`${r.policyNo}, ${r.className}: ${r.daysLeft < 0 ? `lapsed ${-r.daysLeft} days ago` : r.daysLeft === 0 ? "expires today" : `${r.daysLeft} days left`}, expires ${formatDate(r.termEnd)}, ${r.rag}. Open checklist.`}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <DaysRemaining days={r.daysLeft} rag={r.rag} size="md" />
                  <div className="min-w-0">
                    <div className="truncate font-mono text-xs font-medium">{r.policyNo}</div>
                    <div className="truncate text-sm">{r.className}</div>
                    <div className="truncate text-xs text-muted-foreground">
                      {formatDate(r.termEnd)} · {formatCrore(r.premium)}
                    </div>
                  </div>
                </div>

                <div className="relative h-9 overflow-hidden rounded-md bg-muted/40" aria-hidden>
                  <Zones />
                  <Gridlines ticks={ticks} />
                  {r.daysLeft > 0 ? (
                    <div className={cn("absolute left-0 top-1/2 h-2.5 -translate-y-1/2 rounded-r-full opacity-80", s.bar)} style={{ width: pct(r.daysLeft) }} />
                  ) : null}
                  <div
                    className={cn("absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-card", s.dot)}
                    style={{ left: `max(0.5rem, min(${pct(r.daysLeft)}, calc(100% - 0.5rem)))` }}
                  />
                  <div className="absolute right-2 top-1/2 flex -translate-y-1/2 items-center gap-2">
                    <span className="rounded bg-card/90 px-1.5 py-0.5 text-[11px] tabular-nums text-muted-foreground shadow-sm">
                      {r.doneCount}/{r.steps.length} steps
                      {r.overdueCount ? <span className="text-brand-coral"> · {r.overdueCount} late</span> : null}
                    </span>
                  </div>
                </div>
              </a>
            </li>
          );
        })}
      </ol>
      <p className="text-xs text-muted-foreground">
        Bars run from the as-at date to each expiry over the next {WINDOW_DAYS} days; shaded bands mark 30, 60 and 90 days. Select a
        policy to open its renewal checklist.
      </p>
    </div>
  );
}
