"use client";

import { BadgeCheck, Loader2, UserCheck } from "lucide-react";
import { useState, useTransition } from "react";

import { setAnalysisReview } from "@/app/analyser/actions";
import { Button } from "@/components/ui/button";
import type { ReviewState } from "@/lib/analyser/types";
import { cn } from "@/lib/utils";

function when(ts: string): string {
  return new Date(ts).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

/**
 * "Verified by reviewer" sign-off, saved to policy_analyses (verified,
 * verified_by, verified_at) for every saved analysis of this run.
 */
export function ReviewPanel({
  analysisIds,
  disabledReason,
}: {
  analysisIds: string[];
  /** Why sign-off isn't possible yet (not saved, migration missing), or null. */
  disabledReason: string | null;
}) {
  const [state, setState] = useState<ReviewState>({ verified: false, verifiedBy: null, verifiedAt: null });
  const [checked, setChecked] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const disabled = Boolean(disabledReason) || pending;

  const save = (verified: boolean) => {
    setError(null);
    startTransition(async () => {
      const res = await setAnalysisReview({ analysisIds, verified, reviewer: name });
      if (!res.ok) {
        setError(res.error);
        return;
      }
      const row = res.rows[0];
      setState({ verified: row.verified, verifiedBy: row.verified_by, verifiedAt: row.verified_at });
      if (!verified) setChecked(false);
    });
  };

  return (
    <section
      aria-labelledby="review-title"
      className={cn(
        "flex flex-col gap-3 rounded-lg border p-4",
        state.verified ? "border-brand-teal/40 bg-brand-teal/5" : "border-border bg-card",
      )}
    >
      <div className="flex items-center gap-2">
        <UserCheck className="h-4 w-4 text-brand-violet" aria-hidden />
        <h3 id="review-title" className="text-sm font-semibold">
          Reviewer sign-off
        </h3>
      </div>

      {state.verified ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="flex items-center gap-2 text-sm">
            <BadgeCheck className="h-4 w-4 text-brand-teal" aria-hidden />
            Verified by <span className="font-semibold">{state.verifiedBy}</span>
            {state.verifiedAt ? <span className="text-muted-foreground">on {when(state.verifiedAt)}</span> : null}
          </p>
          <Button variant="outline" size="sm" onClick={() => save(false)} disabled={pending}>
            {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
            Mark as not verified
          </Button>
        </div>
      ) : (
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            save(true);
          }}
        >
          <p className="text-xs text-muted-foreground">
            Tick only after reading each quoted clause in the original PDF. The sign-off is saved with the analysis
            {analysisIds.length > 1 ? "es of both documents" : ""}.
          </p>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <label className="flex items-center gap-2 text-sm font-medium sm:pb-2">
              <input
                type="checkbox"
                checked={checked}
                onChange={(e) => setChecked(e.target.checked)}
                disabled={disabled}
                className="h-4 w-4 accent-[hsl(var(--brand-teal))]"
              />
              Verified by reviewer
            </label>
            <label className="flex flex-1 flex-col gap-1 text-xs font-medium text-muted-foreground">
              Reviewer name
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={100}
                autoComplete="name"
                disabled={disabled}
                placeholder="Full name"
                className="h-9 rounded-md border border-input bg-background px-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:opacity-60"
              />
            </label>
            <Button type="submit" size="sm" className="h-9" disabled={disabled || !checked || name.trim().length < 2}>
              {pending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
              Save sign-off
            </Button>
          </div>
          {disabledReason ? <p className="text-xs text-muted-foreground">{disabledReason}</p> : null}
        </form>
      )}
      {error ? (
        <p role="alert" className="text-xs text-brand-coral">
          {error}
        </p>
      ) : null}
    </section>
  );
}
