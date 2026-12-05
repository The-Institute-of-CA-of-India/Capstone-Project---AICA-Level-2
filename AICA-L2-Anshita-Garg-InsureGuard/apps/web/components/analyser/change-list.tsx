import { ProvenanceChip, DirectionChip, RatingBadge } from "@/components/analyser/bits";
import { fieldLabel } from "@/lib/analyser/rows";
import type { Change, ProvenanceCheck } from "@/lib/analyser/types";
import { cn } from "@/lib/utils";

function Side({
  label,
  filename,
  summary,
  quote,
  page,
  check,
  tone,
}: {
  label: string;
  filename: string;
  summary: string | null;
  quote: string | null;
  page: number | null;
  check: ProvenanceCheck | null;
  tone: "old" | "new";
}) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-2 rounded-md border p-3", tone === "new" ? "bg-brand-sky/[0.04]" : "bg-muted/30")}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{label}</span>
        <span className="truncate text-[11px] text-muted-foreground" title={filename}>
          {filename}
          {page ? ` · page ${page}` : ""}
        </span>
      </div>
      {summary ? <p className="text-sm font-medium">{summary}</p> : <p className="text-sm italic text-muted-foreground">Not in this version</p>}
      {quote ? (
        <>
          <blockquote className="border-l-2 border-border pl-2 text-xs leading-relaxed text-foreground/90">{quote}</blockquote>
          <ProvenanceChip check={check} />
        </>
      ) : null}
    </div>
  );
}

export function ChangeList({ changes, oldName, newName }: { changes: Change[]; oldName: string; newName: string }) {
  if (changes.length === 0) {
    return (
      <p className="rounded-md border border-dashed px-4 py-6 text-center text-sm text-muted-foreground">
        No material changes found between the two wordings. Check the extracted terms below to confirm.
      </p>
    );
  }
  return (
    <ol className="flex flex-col gap-3">
      {changes.map((c, i) => (
        <li key={`${c.field}-${i}`} className="flex flex-col gap-3 rounded-lg border bg-card p-4">
          <div className="flex flex-wrap items-center gap-2">
            <RatingBadge rating={c.rating} />
            <DirectionChip direction={c.direction} />
            <h3 className="text-sm font-semibold">{fieldLabel(c.field)}</h3>
          </div>
          <p className="text-sm">
            <span className="font-medium">Why it matters: </span>
            {c.reason}
          </p>
          <div className="grid gap-3 md:grid-cols-2">
            <Side label="Old wording" filename={oldName} summary={c.old} quote={c.old_source_clause} page={c.old_page} check={c.old_provenance_check} tone="old" />
            <Side label="New wording" filename={newName} summary={c.new} quote={c.new_source_clause} page={c.new_page} check={c.new_provenance_check} tone="new" />
          </div>
        </li>
      ))}
    </ol>
  );
}
