"use client";

import { AlertCircle, Check, ChevronDown, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import { saveRenewalTask } from "@/app/renewals/actions";
import { DaysRemaining, RagChip } from "@/components/renewals/rag";
import { Button } from "@/components/ui/button";
import { formatCrore, formatDate } from "@/lib/format";
import { NOTE_MAX, type RenewalRow, type StepState } from "@/lib/renewals/compute";
import { cn } from "@/lib/utils";

/** A timestamptz shown as an Indian calendar date. */
function istDate(ts: string): string {
  return new Date(ts).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric" });
}

function dueText(s: StepState): string {
  if (s.done) return `Target ${formatDate(s.dueDate)}`;
  if (s.dueInDays < 0) return `${-s.dueInDays} ${s.dueInDays === -1 ? "day" : "days"} overdue (target ${formatDate(s.dueDate)})`;
  if (s.dueInDays === 0) return `Due today`;
  return `Due ${formatDate(s.dueDate)} · in ${s.dueInDays} ${s.dueInDays === 1 ? "day" : "days"}`;
}

function StepItem({
  row,
  step,
  readOnly,
  onSaved,
  onPersisted,
}: {
  row: RenewalRow;
  step: StepState;
  readOnly: boolean;
  /** Local (optimistic or confirmed) state for this step. */
  onSaved: (next: StepState) => void;
  /** Called once the database has the change. */
  onPersisted: () => void;
}) {
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState(step.note ?? "");
  useEffect(() => setNote(step.note ?? ""), [step.note]);

  const save = (patch: { done?: boolean; note?: string }, optimistic: StepState) => {
    const before = step;
    setError(null);
    onSaved(optimistic);
    startTransition(async () => {
      const res = await saveRenewalTask({ policyId: row.id, termEnd: row.termEnd, step: step.key, ...patch });
      if (res.ok) {
        onSaved({ ...optimistic, done: res.task.done, doneAt: res.task.doneAt, note: res.task.note, overdue: !res.task.done && optimistic.dueInDays < 0 });
        onPersisted();
      } else {
        onSaved(before);
        if (patch.note !== undefined) setNote(before.note ?? "");
        setError(res.error);
      }
    });
  };

  const toggle = (done: boolean) =>
    save({ done }, { ...step, done, doneAt: done ? new Date().toISOString() : null, overdue: !done && step.dueInDays < 0 });

  const commitNote = () => {
    const clean = note.trim();
    if (clean === (step.note ?? "")) return;
    save({ note: clean }, { ...step, note: clean || null });
  };

  const id = `step-${row.id}-${step.key}`;
  return (
    <li className={cn("flex gap-3 py-3", step.overdue && "-mx-3 rounded-md bg-brand-coral/5 px-3")}>
      <div className="pt-0.5">
        <input
          id={id}
          type="checkbox"
          checked={step.done}
          disabled={readOnly || pending}
          onChange={(e) => toggle(e.target.checked)}
          className="h-4 w-4 cursor-pointer rounded border-input accent-[hsl(var(--brand-teal))] disabled:cursor-not-allowed"
          aria-describedby={`${id}-due`}
        />
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
          <label htmlFor={id} className={cn("cursor-pointer text-sm font-medium", step.done && "text-muted-foreground line-through decoration-1")}>
            {step.label}
          </label>
          <span id={`${id}-due`} className={cn("text-xs tabular-nums", step.overdue ? "font-medium text-brand-coral" : "text-muted-foreground")}>
            {pending ? (
              <span className="inline-flex items-center gap-1">
                <Loader2 className="h-3 w-3 animate-spin" aria-hidden /> Saving…
              </span>
            ) : step.done && step.doneAt ? (
              <span className="inline-flex items-center gap-1 text-brand-teal">
                <Check className="h-3 w-3" aria-hidden /> Done {istDate(step.doneAt)}
              </span>
            ) : (
              dueText(step)
            )}
          </span>
        </div>
        <p className="text-xs text-muted-foreground">{step.hint}</p>
        <input
          type="text"
          value={note}
          disabled={readOnly || pending}
          maxLength={NOTE_MAX}
          onChange={(e) => setNote(e.target.value)}
          onBlur={commitNote}
          onKeyDown={(e) => {
            if (e.key === "Enter") (e.target as HTMLInputElement).blur();
            if (e.key === "Escape") setNote(step.note ?? "");
          }}
          placeholder={readOnly ? "" : "Add a note (saved when you leave the field)"}
          aria-label={`Note for ${step.label}`}
          className="h-8 w-full rounded-md border border-input bg-background px-2 text-xs placeholder:text-muted-foreground/70 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:opacity-60"
        />
        {error ? (
          <p role="alert" className="flex items-center gap-1 text-xs text-brand-coral">
            <AlertCircle className="h-3 w-3" aria-hidden /> {error}
          </p>
        ) : null}
      </div>
    </li>
  );
}

function RenewalCard({
  row: initial,
  open,
  onToggle,
  readOnly,
  asOfParam,
}: {
  row: RenewalRow;
  open: boolean;
  onToggle: () => void;
  readOnly: boolean;
  asOfParam: string | null;
}) {
  const router = useRouter();
  // Local state is the source of truth once loaded; server refreshes after a
  // save only update the summary, timeline and calendar around it.
  const [steps, setSteps] = useState(initial.steps);

  const doneCount = steps.filter((s) => s.done).length;
  const overdue = steps.filter((s) => s.overdue).length;
  const next = steps.find((s) => !s.done);
  const pct = Math.round((doneCount / steps.length) * 100);
  const bodyId = `renewal-body-${initial.id}`;

  const onSaved = (s: StepState) => setSteps((all) => all.map((x) => (x.key === s.key ? s : x)));

  return (
    <li id={`renewal-${initial.id}`} className="scroll-mt-20 rounded-lg border bg-card">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={bodyId}
        className="flex w-full items-center gap-4 rounded-lg px-4 py-3 text-left hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <DaysRemaining days={initial.daysLeft} rag={initial.rag} />
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-mono text-sm font-semibold">{initial.policyNo}</span>
            <RagChip rag={initial.rag} />
            {overdue ? (
              <span className="rounded-full bg-brand-coral/10 px-2 py-0.5 text-xs font-medium text-brand-coral">{overdue} overdue</span>
            ) : null}
          </div>
          <span className="truncate text-sm">
            {initial.className} <span className="text-muted-foreground">· {initial.insuredEntity}</span>
          </span>
          <span className="truncate text-xs text-muted-foreground">
            Expires {formatDate(initial.termEnd)} · premium {formatCrore(initial.premium)}
            {initial.latestFy ? ` (${initial.latestFy})` : ""}
            {initial.brokerName ? ` · ${initial.brokerName}` : ""}
          </span>
        </div>
        <div className="hidden w-44 shrink-0 flex-col gap-1.5 md:flex">
          <div className="flex justify-between text-xs">
            <span className="font-medium tabular-nums">
              {doneCount} of {steps.length} done
            </span>
            <span className="text-muted-foreground tabular-nums">{pct}%</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={doneCount} aria-valuemin={0} aria-valuemax={steps.length} aria-label="Checklist progress">
            <div className={cn("h-full rounded-full", doneCount === steps.length ? "bg-brand-teal" : "bg-brand-sky")} style={{ width: `${pct}%` }} />
          </div>
          <span className="truncate text-xs text-muted-foreground">{next ? `Next: ${next.label}` : "Ready to renew"}</span>
        </div>
        <ChevronDown className={cn("h-4 w-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} aria-hidden />
      </button>

      {open ? (
        <div id={bodyId} className="border-t px-4 pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2 pt-3 text-xs text-muted-foreground md:hidden">
            <span>
              {doneCount} of {steps.length} done{next ? ` · next: ${next.label}` : ""}
            </span>
          </div>
          <ol className="divide-y">
            {steps.map((s) => (
              <StepItem
                key={s.key}
                row={initial}
                step={s}
                readOnly={readOnly}
                onSaved={onSaved}
                onPersisted={() => router.refresh()}
              />
            ))}
          </ol>
          <div className="flex justify-end py-2">
            <Button asChild variant="ghost" size="sm" className="h-7 text-xs">
              <Link href={`/policies/${initial.id}${asOfParam ? `?asOf=${asOfParam}` : ""}`}>Open policy</Link>
            </Button>
          </div>
        </div>
      ) : null}
    </li>
  );
}

export function RenewalChecklists({ rows, readOnly, asOfParam }: { rows: RenewalRow[]; readOnly: boolean; asOfParam: string | null }) {
  const [open, setOpen] = useState<Set<string>>(new Set());

  // Links from the timeline and calendar (#renewal-<id>) open that checklist.
  useEffect(() => {
    const fromHash = () => {
      const id = window.location.hash.replace(/^#renewal-/, "");
      if (!id || id === window.location.hash) return;
      setOpen((s) => new Set(s).add(id));
      requestAnimationFrame(() => document.getElementById(`renewal-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" }));
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);

  const toggle = (id: string) =>
    setOpen((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const allOpen = rows.length > 0 && rows.every((r) => open.has(r.id));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex justify-end">
        <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={() => setOpen(allOpen ? new Set() : new Set(rows.map((r) => r.id)))}>
          {allOpen ? "Collapse all" : "Expand all"}
        </Button>
      </div>
      <ol className="flex flex-col gap-2">
        {rows.map((r) => (
          <RenewalCard key={r.id} row={r} open={open.has(r.id)} onToggle={() => toggle(r.id)} readOnly={readOnly} asOfParam={asOfParam} />
        ))}
      </ol>
    </div>
  );
}
