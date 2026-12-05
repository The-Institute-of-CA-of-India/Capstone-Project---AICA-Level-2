"use client";

import { CheckCircle2, Database, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { AiApiError, saveAnalysis } from "@/lib/analyser/client";
import type { Analysis, PolicyOption, SaveInfo } from "@/lib/analyser/types";

/** Shows where an analysis was saved, or lets the user pick a policy and save it (no new Claude call). */
export function SaveStatus({
  label,
  analysis,
  saved,
  policies,
  onSaved,
}: {
  label?: string;
  analysis: Analysis;
  saved: SaveInfo;
  policies: PolicyOption[];
  onSaved: (info: SaveInfo) => void;
}) {
  const [policyId, setPolicyId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const policy = policies.find((p) => p.id === saved.policy_id);

  if (saved.saved) {
    return (
      <p className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
        <CheckCircle2 className="h-3.5 w-3.5 text-brand-teal" aria-hidden />
        {label ? <span className="font-medium text-foreground">{label}:</span> : null} Saved to policy
        {saved.policy_id ? (
          <Link href={`/policies/${saved.policy_id}`} className="font-mono text-primary underline-offset-4 hover:underline">
            {policy?.policyNo ?? saved.policy_id}
          </Link>
        ) : null}
        <span>(not yet verified).</span>
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-2 rounded-md border border-dashed px-3 py-2.5">
      <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
        <Database className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
        <span>
          {label ? <span className="font-medium text-foreground">{label}: </span> : null}
          Not saved. {saved.reason}
        </span>
      </p>
      {policies.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor={`save-${label ?? "one"}`}>
            Policy to save against
          </label>
          <select
            id={`save-${label ?? "one"}`}
            value={policyId}
            onChange={(e) => setPolicyId(e.target.value)}
            disabled={busy}
            className="h-8 max-w-full rounded-md border border-input bg-background px-2 text-xs"
          >
            <option value="">Choose a policy…</option>
            {policies.map((p) => (
              <option key={p.id} value={p.id}>
                {p.policyNo} · {p.className}
              </option>
            ))}
          </select>
          <Button
            size="sm"
            variant="outline"
            className="h-8 text-xs"
            disabled={!policyId || busy}
            onClick={async () => {
              setBusy(true);
              setError(null);
              try {
                onSaved(await saveAnalysis(analysis, policyId));
              } catch (e) {
                setError(e instanceof AiApiError ? e.message : "Could not save. Try again.");
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
            Save to this policy
          </Button>
          <span className="text-[11px] text-muted-foreground">No new AI call is made.</span>
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="text-xs text-brand-coral">
          {error}
        </p>
      ) : null}
    </div>
  );
}
