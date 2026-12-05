import { BadgeCheck, FileSearch, Quote } from "lucide-react";

import { CRORE, formatCrore, formatDate, formatINR } from "@/lib/format";
import type { HistoryRow, PolicyDetail, SubLimit } from "@/lib/policies/compute";
import { cn } from "@/lib/utils";

/** Crore figures like the rest of the app; smaller ones in lakh or rupees. */
function money(rupees: number): string {
  return rupees >= CRORE ? formatCrore(rupees) : formatINR(rupees);
}

function subLimitValue(v: unknown): string {
  if (typeof v === "number") return money(v);
  if (typeof v === "string" && /^\d+(\.\d+)?$/.test(v.trim())) return money(Number(v));
  if (v === null || v === undefined) return "—";
  return typeof v === "string" ? v : JSON.stringify(v);
}

function SubLimitRow({ s }: { s: SubLimit }) {
  return (
    <li className="flex flex-col gap-1 py-2.5 first:pt-0 last:pb-0">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm">{s.label}</span>
        <span className="whitespace-nowrap text-sm font-medium tabular-nums">{subLimitValue(s.value)}</span>
      </div>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
        <Quote className="h-3 w-3 shrink-0" aria-hidden />
        <span className="min-w-0 flex-1 truncate" title={s.sourceClause}>
          {s.sourceClause}
        </span>
        <span className="whitespace-nowrap">p. {s.page}</span>
        <span
          className={cn("whitespace-nowrap", s.verified ? "text-brand-teal" : "text-brand-amber")}
          title={`Extracted ${formatDate(s.extractedOn)}`}
        >
          {s.verified ? "Verified" : "Not yet verified"}
        </span>
      </div>
    </li>
  );
}

export function DeductiblePanel({ deductible, history, subLimits }: {
  deductible: PolicyDetail["deductible"];
  history: HistoryRow[];
  subLimits: SubLimit[];
}) {
  const latest = history.at(-1);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <span className="text-xs font-medium text-muted-foreground">Deductible{latest ? ` · ${latest.fy}` : ""}</span>
        <span className="text-2xl font-semibold tabular-nums tracking-tight">
          {deductible.current === 0 ? "Nil" : formatINR(deductible.current, { empty: "Not recorded" })}
        </span>
        <span className="text-xs text-muted-foreground">
          {deductible.pctOfSumInsured !== null && deductible.current
            ? `${(deductible.pctOfSumInsured * 100).toLocaleString("en-IN", { maximumSignificantDigits: 2 })}% of the sum insured`
            : deductible.current === 0
              ? "No deductible on this policy"
              : "Sum insured not recorded"}
        </span>
      </div>

      {history.length > 1 ? (
        <div className="flex flex-col gap-2">
          <span className="text-xs font-medium text-muted-foreground">By financial year</span>
          <ol className="grid grid-cols-[repeat(auto-fill,minmax(5.25rem,1fr))] gap-1.5">
            {history.map((h) => {
              const changed = deductible.changes.some((c) => c.fy === h.fy);
              return (
                <li
                  key={h.fy}
                  className={cn(
                    "flex flex-col rounded-md border px-2 py-1.5",
                    changed && "border-brand-amber/50 bg-brand-amber/5",
                  )}
                  title={changed ? "Deductible changed at this renewal" : undefined}
                >
                  <span className="text-[11px] text-muted-foreground">{h.fy}</span>
                  <span className="text-xs font-medium tabular-nums">{h.deductible === 0 ? "Nil" : formatINR(h.deductible)}</span>
                </li>
              );
            })}
          </ol>
          <span className="text-xs text-muted-foreground">
            {deductible.changes.length
              ? `Changed at ${deductible.changes.length} ${deductible.changes.length === 1 ? "renewal" : "renewals"} (highlighted).`
              : "Unchanged across these renewals."}
          </span>
        </div>
      ) : null}

      <div className="flex flex-col gap-2 border-t pt-4">
        <span className="text-xs font-medium text-muted-foreground">Sub-limits</span>
        {subLimits.length ? (
          <ul className="divide-y">
            {subLimits.map((s) => (
              <SubLimitRow key={s.key} s={s} />
            ))}
          </ul>
        ) : (
          <div className="flex gap-3 rounded-lg border border-dashed px-3 py-3 text-xs text-muted-foreground">
            <FileSearch className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span>
              No sub-limits recorded yet. They are read from the policy wording by the AI Analyser, and each one is shown
              with its source clause and page number.
            </span>
          </div>
        )}
        {subLimits.some((s) => s.verified) ? (
          <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
            <BadgeCheck className="h-3 w-3 text-brand-teal" aria-hidden /> Verified = checked by the risk cell against the wording.
          </span>
        ) : null}
      </div>
    </div>
  );
}
