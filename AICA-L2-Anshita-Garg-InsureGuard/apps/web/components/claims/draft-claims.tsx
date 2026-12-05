"use client";

import { AlertTriangle, CheckCircle2, ChevronDown, FileWarning, Loader2, MailWarning, Send } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, useTransition } from "react";

import { markDraftIntimated } from "@/app/claims/actions";
import { Button } from "@/components/ui/button";
import { AI_FIELDS, croreInput, type DraftRow, type DraftUrgency } from "@/lib/claims/drafts";
import { formatCrore, formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const URGENCY: Record<DraftUrgency, { chip: string; text: (d: number | null) => string }> = {
  overdue: {
    chip: "bg-brand-coral text-white ring-brand-coral",
    text: (d) => `Overdue by ${-(d ?? 0)} day${d === -1 ? "" : "s"}`,
  },
  urgent: { chip: "bg-brand-coral/10 text-brand-coral ring-brand-coral/30", text: (d) => (d === 0 ? "Due today" : `${d} day${d === 1 ? "" : "s"} left`) },
  soon: { chip: "bg-brand-amber/10 text-brand-amber ring-brand-amber/30", text: (d) => `${d} days left` },
  ok: { chip: "bg-brand-teal/10 text-brand-teal ring-brand-teal/30", text: (d) => `${d} days left` },
  unknown: { chip: "bg-muted text-muted-foreground ring-border", text: () => "No deadline" },
};

const INPUT =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:opacity-60";

function todayIst(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}

function aiValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "not stated";
  if (key === "estimated_loss" && typeof value === "number") return formatCrore(value);
  if (key === "date_of_loss" && typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) return formatDate(value);
  return String(value);
}

type FieldErrors = Partial<Record<"claimNo" | "intimationDate" | "reserveCrore" | "form", string>>;

function IntimateForm({ draft, onDone, onCancel }: { draft: DraftRow; onDone: (claimNo: string) => void; onCancel: () => void }) {
  const id = useId();
  const today = todayIst();
  const [claimNo, setClaimNo] = useState(draft.suggestedClaimNo);
  const [date, setDate] = useState(today < draft.dateOfLoss ? draft.dateOfLoss : today);
  const [reserve, setReserve] = useState(croreInput(draft.estimatedLoss));
  const [errors, setErrors] = useState<FieldErrors>({});
  const [pending, startTransition] = useTransition();

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setErrors({});
    startTransition(async () => {
      const res = await markDraftIntimated({ claimId: draft.id, claimNo, intimationDate: date, reserveCrore: reserve });
      if (res.ok) onDone(res.claimNo);
      else if (res.field && res.field !== "claimId") setErrors({ [res.field]: res.error });
      else setErrors({ form: res.error });
    });
  }

  const err = (k: keyof FieldErrors) =>
    errors[k] ? (
      <span id={`${id}-${k}-err`} className="text-xs font-normal text-brand-coral">
        {errors[k]}
      </span>
    ) : null;

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 rounded-lg border border-brand-teal/30 bg-brand-teal/5 p-3" aria-label={`Mark ${draft.claimNo} as intimated`}>
      <p className="text-xs text-muted-foreground">
        Record this only <span className="font-medium text-foreground">after you have sent the intimation</span> to the insurer yourself. The claim then leaves the drafts list and counts in the claim totals.
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
          Claim number
          <input
            className={INPUT}
            value={claimNo}
            onChange={(e) => setClaimNo(e.target.value)}
            maxLength={40}
            required
            disabled={pending}
            aria-invalid={Boolean(errors.claimNo)}
            aria-describedby={errors.claimNo ? `${id}-claimNo-err` : undefined}
          />
          {err("claimNo")}
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
          Date intimated to the insurer
          <input
            type="date"
            className={INPUT}
            value={date}
            min={draft.dateOfLoss}
            max={today}
            onChange={(e) => setDate(e.target.value)}
            required
            disabled={pending}
            aria-invalid={Boolean(errors.intimationDate)}
            aria-describedby={errors.intimationDate ? `${id}-intimationDate-err` : undefined}
          />
          {err("intimationDate")}
        </label>
        <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
          Opening reserve (₹ crore)
          <input
            inputMode="decimal"
            className={INPUT}
            value={reserve}
            onChange={(e) => setReserve(e.target.value)}
            required
            disabled={pending}
            aria-invalid={Boolean(errors.reserveCrore)}
            aria-describedby={errors.reserveCrore ? `${id}-reserveCrore-err` : undefined}
          />
          {err("reserveCrore")}
        </label>
      </div>
      {draft.notificationDeadline && date > draft.notificationDeadline ? (
        <p className="flex items-center gap-1.5 text-xs text-brand-coral">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden />
          This date is after the notification deadline ({formatDate(draft.notificationDeadline)}). Record it anyway if that is when it was sent.
        </p>
      ) : null}
      {errors.form ? <p className="text-xs text-brand-coral">{errors.form}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" className="gap-1.5" disabled={pending}>
          {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> : <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />}
          Save as intimated
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function DraftCard({ draft, onIntimated }: { draft: DraftRow; onIntimated: (draftNo: string, claimNo: string) => void }) {
  const [open, setOpen] = useState(false);
  const u = URGENCY[draft.urgency];
  const aiItems = AI_FIELDS.filter((f) => draft.ai[f.key]);
  const unverified = aiItems.filter((f) => draft.ai[f.key].check && draft.ai[f.key].check !== "verified");

  return (
    <li className="flex flex-col gap-3 rounded-xl border bg-card p-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="break-words text-sm font-semibold">
            {draft.cause ?? "Loss"} at {draft.location ?? "location not stated"}
          </p>
          <p className="break-words text-xs text-muted-foreground">
            <span className="font-mono">{draft.claimNo}</span> ·{" "}
            <Link href={`/policies/${draft.policyId}`} className="underline-offset-2 hover:underline">
              {draft.policyNo}
            </Link>{" "}
            ({draft.className}) · {draft.insured}
          </p>
        </div>
        <span className={cn("inline-flex w-fit shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ring-1", u.chip)}>
          {draft.urgency === "overdue" || draft.urgency === "urgent" ? <AlertTriangle className="h-3.5 w-3.5" aria-hidden /> : null}
          {u.text(draft.daysLeft)}
        </span>
      </div>

      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm md:grid-cols-4">
        <div>
          <dt className="text-xs text-muted-foreground">Date of loss</dt>
          <dd className="font-medium tabular-nums">{formatDate(draft.dateOfLoss)}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Notify insurer by</dt>
          <dd className="font-medium tabular-nums">{draft.notificationDeadline ? formatDate(draft.notificationDeadline) : "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Estimated loss</dt>
          <dd className="font-medium tabular-nums">{formatCrore(draft.estimatedLoss, "Not given")}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Deadline basis</dt>
          <dd className="text-xs">
            {draft.notificationDays ? `${draft.notificationDays} days, ` : ""}
            {draft.notificationBasis ?? "—"}
          </dd>
        </div>
      </dl>

      {draft.description ? <p className="text-sm text-muted-foreground">{draft.description}</p> : null}

      {aiItems.length ? (
        <details className="group rounded-lg border bg-muted/30 px-3 py-2 text-sm">
          <summary className="flex cursor-pointer list-none items-center gap-1.5 text-xs font-medium">
            <ChevronDown className="h-3.5 w-3.5 transition-transform group-open:rotate-180" aria-hidden />
            Where the AI found each fact in the incident email
            {unverified.length ? (
              <span className="ml-1 rounded-full bg-brand-coral/10 px-1.5 py-0.5 text-brand-coral">{unverified.length} not found in the email</span>
            ) : null}
          </summary>
          <ul className="mt-2 flex flex-col gap-2">
            {aiItems.map(({ key, label }) => {
              const item = draft.ai[key];
              return (
                <li key={key} className="text-xs">
                  <span className="font-medium">{label}:</span> {aiValue(key, item.value)}
                  <span className="block text-muted-foreground">
                    &ldquo;{item.sourceText}&rdquo;
                    {item.check && item.check !== "verified" ? <span className="ml-1 font-medium text-brand-coral">(not found in the email: check by hand)</span> : null}
                  </span>
                </li>
              );
            })}
          </ul>
        </details>
      ) : null}

      {open ? (
        <IntimateForm
          draft={draft}
          onCancel={() => setOpen(false)}
          onDone={(claimNo) => {
            setOpen(false);
            onIntimated(draft.claimNo, claimNo);
          }}
        />
      ) : (
        <div>
          <Button size="sm" variant="outline" className="gap-1.5" onClick={() => setOpen(true)}>
            <Send className="h-3.5 w-3.5" aria-hidden />
            Mark as intimated
          </Button>
        </div>
      )}
    </li>
  );
}

export function DraftClaims({ drafts, asOfLabel }: { drafts: DraftRow[]; asOfLabel: string }) {
  const router = useRouter();
  const [done, setDone] = useState<string | null>(null);
  const overdue = drafts.filter((d) => d.urgency === "overdue").length;

  if (drafts.length === 0) {
    return (
      <section aria-labelledby="drafts-title" className="flex flex-col gap-2 rounded-xl border bg-card px-4 py-3">
        <h2 id="drafts-title" className="flex items-center gap-2 text-sm font-medium">
          <MailWarning className="h-4 w-4 text-muted-foreground" aria-hidden />
          No draft claims awaiting intimation
        </h2>
        {done ? (
          <p role="status" className="flex items-center gap-2 text-sm text-brand-teal">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden />
            {done}
          </p>
        ) : (
          <p className="text-xs text-muted-foreground">Drafts appear here when the n8n incident intake workflow reads an incident report email.</p>
        )}
      </section>
    );
  }

  return (
    <section aria-labelledby="drafts-title" className="flex flex-col gap-3 rounded-xl border border-brand-amber/40 bg-brand-amber/5 p-4">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-amber/15 text-brand-amber">
            <MailWarning className="h-5 w-5" aria-hidden />
          </span>
          <div>
            <h2 id="drafts-title" className="text-base font-semibold">
              Draft claims awaiting intimation{" "}
              <span className="ml-1 inline-flex min-w-[1.5rem] items-center justify-center rounded-full bg-brand-amber/15 px-1.5 py-0.5 align-middle text-xs font-semibold text-brand-amber">
                {drafts.length}
              </span>
            </h2>
            <p className="text-sm text-muted-foreground">
              Made from incident report emails by the n8n workflow. Not yet notified to insurers and not counted in the totals below.
              Days left are as at {asOfLabel}.
            </p>
          </div>
        </div>
        {overdue ? (
          <span className="w-fit whitespace-nowrap rounded-full bg-brand-coral px-2.5 py-1 text-xs font-semibold text-white">{overdue} overdue</span>
        ) : null}
      </div>

      <p className="flex gap-2 rounded-lg border bg-background px-3 py-2 text-xs text-muted-foreground">
        <FileWarning className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-amber" aria-hidden />
        <span>
          InsureGuard never sends intimations. Check each draft against the incident email and the approval email you received, send the
          intimation to the insurer yourself, then record it here. AI output must be checked against the original email.
        </span>
      </p>

      {done ? (
        <p role="status" className="flex items-center gap-2 rounded-lg bg-brand-teal/10 px-3 py-2 text-sm text-brand-teal">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden />
          {done}
        </p>
      ) : null}

      <ul className="flex flex-col gap-3">
        {drafts.map((d) => (
          <DraftCard
            key={d.id}
            draft={d}
            onIntimated={(draftNo, claimNo) => {
              setDone(`${draftNo} is now claim ${claimNo}, intimated. It appears in the claims register and totals.`);
              router.refresh();
            }}
          />
        ))}
      </ul>
    </section>
  );
}
