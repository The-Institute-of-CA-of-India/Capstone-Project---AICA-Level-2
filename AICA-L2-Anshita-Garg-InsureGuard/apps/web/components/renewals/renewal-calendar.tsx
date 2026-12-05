import { RAG_ORDER, calendarMonths, type RenewalRow } from "@/lib/renewals/compute";
import { RAG_STYLE, RagChip, RagLegend } from "@/components/renewals/rag";
import { cn } from "@/lib/utils";

const WEEKDAYS = ["M", "T", "W", "T", "F", "S", "S"];
const WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** The most urgent RAG among the policies expiring on one day. */
function worst(rows: RenewalRow[]) {
  return RAG_ORDER.find((r) => rows.some((x) => x.rag === r))!;
}

function daysText(d: number) {
  return d === 0 ? "today" : d === 1 ? "1 day" : `${d} days`;
}

export function RenewalCalendar({ rows, asOf }: { rows: RenewalRow[]; asOf: string }) {
  const months = calendarMonths(rows, asOf);

  return (
    <div className="flex flex-col gap-3">
      <RagLegend />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
        {months.map((m) => (
          <section key={m.key} aria-label={`${m.label}: ${m.rows.length} ${m.rows.length === 1 ? "expiry" : "expiries"}`} className="flex flex-col gap-3 rounded-lg border p-3">
            <header className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold">{m.label}</h3>
              <span className={cn("rounded-full px-2 py-0.5 text-[11px] tabular-nums", m.rows.length ? "bg-brand-sky/10 text-brand-sky" : "text-muted-foreground")}>
                {m.rows.length ? `${m.rows.length} ${m.rows.length === 1 ? "expiry" : "expiries"}` : "None"}
              </span>
            </header>

            <div className="grid grid-cols-7 gap-0.5 text-center text-[11px]" aria-hidden>
              {WEEKDAYS.map((w, i) => (
                <span key={i} className="pb-1 text-muted-foreground" title={WEEKDAY_NAMES[i]}>
                  {w}
                </span>
              ))}
              {Array.from({ length: m.lead }, (_, i) => (
                <span key={`b${i}`} />
              ))}
              {m.days.map((d) => {
                const rag = d.rows.length ? worst(d.rows) : null;
                return (
                  <span
                    key={d.iso}
                    title={d.rows.length ? d.rows.map((r) => `${r.policyNo} (${r.className})`).join("\n") : undefined}
                    className={cn(
                      "relative flex aspect-square items-center justify-center rounded-md tabular-nums",
                      !d.inWindow && "text-muted-foreground/40",
                      d.isAsOf && "ring-1 ring-brand-sky",
                      rag && cn("font-semibold", rag === "lapsed" ? "bg-brand-coral text-white" : RAG_STYLE[rag].tint, rag !== "lapsed" && RAG_STYLE[rag].text),
                    )}
                  >
                    {d.day}
                    {d.rows.length > 1 ? (
                      <span className="absolute -right-0.5 -top-0.5 flex h-3.5 min-w-[0.875rem] items-center justify-center rounded-full bg-foreground px-0.5 text-[9px] font-semibold text-background">
                        {d.rows.length}
                      </span>
                    ) : null}
                  </span>
                );
              })}
            </div>

            {m.rows.length ? (
              <ul className="flex flex-col gap-1 border-t pt-2">
                {m.rows.map((r) => (
                  <li key={r.id}>
                    <a
                      href={`#renewal-${r.id}`}
                      className="flex items-center gap-2 rounded px-1 py-0.5 text-xs hover:bg-muted/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <span className="w-6 shrink-0 text-right font-semibold tabular-nums">{Number(r.termEnd.slice(8))}</span>
                      <span className="min-w-0 flex-1 truncate">
                        <span className="font-mono">{r.policyNo}</span>
                        <span className="text-muted-foreground"> · {r.className}</span>
                      </span>
                      <span className={cn("shrink-0 font-medium tabular-nums", RAG_STYLE[r.rag].text)}>{daysText(r.daysLeft)}</span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="border-t pt-2 text-xs text-muted-foreground">No expiries this month.</p>
            )}
          </section>
        ))}
      </div>
      {rows.some((r) => r.rag === "lapsed") ? (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <RagChip rag="lapsed" /> Lapsed policies are not on the calendar; they are listed first in the checklists below.
        </p>
      ) : null}
    </div>
  );
}
