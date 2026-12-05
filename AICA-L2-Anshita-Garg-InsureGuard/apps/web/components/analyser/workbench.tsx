"use client";

import { AlertCircle, CheckCircle2, CircleOff, FileSearch, GitCompareArrows, Loader2, RotateCcw, ScanSearch, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { ChangeList } from "@/components/analyser/change-list";
import { ExtractedTable } from "@/components/analyser/extracted-table";
import { FileDrop } from "@/components/analyser/file-drop";
import { ReviewPanel } from "@/components/analyser/review-panel";
import { SaveStatus } from "@/components/analyser/save-status";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { AI_API_URL, AiApiError, DEFAULT_MAX_MB, getHealth, postForm } from "@/lib/analyser/client";
import type { AnalyseResult, CompareResult, Health, PolicyOption, SaveInfo } from "@/lib/analyser/types";
import { cn } from "@/lib/utils";

type Mode = "single" | "compare";
type Phase = { kind: "idle" } | { kind: "uploading"; progress: number } | { kind: "analysing"; since: number };
type Result = { kind: "single"; data: AnalyseResult } | { kind: "compare"; data: CompareResult };
type HealthState = { kind: "checking" } | { kind: "ok"; health: Health } | { kind: "down"; message: string };

/** "" = match by policy number (service default), "none" = don't save, else a policies.id */
type SaveChoice = string;

function ServiceStatus({ state, onRetry }: { state: HealthState; onRetry: () => void }) {
  if (state.kind === "checking") {
    return (
      <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> Checking the AI service…
      </span>
    );
  }
  if (state.kind === "down") {
    return (
      <div role="alert" className="flex flex-wrap items-start gap-2 rounded-lg border border-brand-coral/40 bg-brand-coral/5 px-3 py-2 text-xs">
        <CircleOff className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-coral" aria-hidden />
        <span className="flex-1">
          <span className="font-medium">AI service offline.</span> {state.message} In a terminal:{" "}
          <code className="rounded bg-muted px-1 font-mono">cd services/ai-api; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --port 8000</code>
        </span>
        <Button variant="outline" size="sm" className="h-7 text-xs" onClick={onRetry}>
          Check again
        </Button>
      </div>
    );
  }
  const h = state.health;
  if (!h.anthropic_key_set) {
    return (
      <p role="alert" className="flex items-center gap-1.5 text-xs text-brand-coral">
        <AlertCircle className="h-3.5 w-3.5" aria-hidden /> The AI service is running but ANTHROPIC_API_KEY is not set in the repo-root .env.
      </p>
    );
  }
  return (
    <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
      <CheckCircle2 className="h-3.5 w-3.5 text-brand-teal" aria-hidden /> AI service online · {h.model} · effort {h.effort}
    </span>
  );
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const s = Math.max(0, Math.round((now - since) / 1000));
  return <span className="tabular-nums">{s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`}</span>;
}

function Progress({ phase, mode, onCancel }: { phase: Exclude<Phase, { kind: "idle" }>; mode: Mode; onCancel: () => void }) {
  return (
    <div role="status" aria-live="polite" className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <div className="flex items-center justify-between gap-3">
        <span className="flex items-center gap-2 text-sm font-medium">
          <Loader2 className="h-4 w-4 animate-spin text-brand-violet" aria-hidden />
          {phase.kind === "uploading"
            ? `Uploading… ${Math.round(phase.progress * 100)}%`
            : mode === "single"
              ? "Claude is reading the policy"
              : "Claude is reading both policies, then comparing them"}
        </span>
        <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={onCancel}>
          Cancel
        </Button>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted">
        {phase.kind === "uploading" ? (
          <div className="h-full rounded-full bg-brand-violet transition-[width]" style={{ width: `${Math.round(phase.progress * 100)}%` }} />
        ) : (
          <div className="h-full w-1/3 animate-[analyser-indeterminate_1.4s_ease-in-out_infinite] rounded-full bg-brand-violet" />
        )}
      </div>
      {phase.kind === "analysing" ? (
        <p className="text-xs text-muted-foreground">
          <Elapsed since={phase.since} /> elapsed. {mode === "single" ? "This usually takes 1 to 2 minutes." : "This usually takes 2 to 3 minutes."} You can keep
          this tab open and read elsewhere; leaving the page stops the wait.
        </p>
      ) : null}
    </div>
  );
}

export function AnalyserWorkbench({
  policies,
  reviewerColumnsMissing,
  supabaseConfigured,
}: {
  policies: PolicyOption[];
  reviewerColumnsMissing: boolean;
  supabaseConfigured: boolean;
}) {
  const [mode, setMode] = useState<Mode>("single");
  const [single, setSingle] = useState<File | null>(null);
  const [oldFile, setOldFile] = useState<File | null>(null);
  const [newFile, setNewFile] = useState<File | null>(null);
  const [saveChoice, setSaveChoice] = useState<SaveChoice>("");
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<AiApiError | null>(null);
  const [health, setHealth] = useState<HealthState>({ kind: "checking" });
  const abort = useRef<AbortController | null>(null);
  const resultsRef = useRef<HTMLDivElement>(null);

  const running = phase.kind !== "idle";
  const maxMb = health.kind === "ok" ? health.health.max_upload_mb : DEFAULT_MAX_MB;
  const ready = mode === "single" ? Boolean(single) : Boolean(oldFile && newFile);

  const checkHealth = useCallback(() => {
    const ctl = new AbortController();
    setHealth({ kind: "checking" });
    getHealth(ctl.signal)
      .then((h) => setHealth({ kind: "ok", health: h }))
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setHealth({ kind: "down", message: e instanceof AiApiError ? e.message : "No reply." });
      });
    return () => ctl.abort();
  }, []);
  useEffect(() => checkHealth(), [checkHealth]);

  // Warn before leaving while a request is in flight.
  useEffect(() => {
    if (!running) return;
    const h = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [running]);

  const run = async () => {
    if (!ready || running) return;
    setError(null);
    setResult(null);
    const ctl = new AbortController();
    abort.current = ctl;
    const form = new FormData();
    const save = saveChoice !== "none";
    form.set("save", String(save));
    if (mode === "single") {
      form.set("file", single!);
      if (save && saveChoice) form.set("policy_id", saveChoice);
    } else {
      form.set("old_file", oldFile!);
      form.set("new_file", newFile!);
      if (save && saveChoice) {
        form.set("old_policy_id", saveChoice);
        form.set("new_policy_id", saveChoice);
      }
    }
    setPhase({ kind: "uploading", progress: 0 });
    try {
      const opts = {
        signal: ctl.signal,
        timeoutMs: mode === "single" ? 6 * 60_000 : 10 * 60_000,
        onUploadProgress: (p: number) => setPhase((cur) => (cur.kind === "uploading" ? { kind: "uploading", progress: p } : cur)),
        onUploaded: () => setPhase({ kind: "analysing", since: Date.now() }),
      };
      if (mode === "single") {
        setResult({ kind: "single", data: await postForm<AnalyseResult>("/analyse-policy", form, opts) });
      } else {
        setResult({ kind: "compare", data: await postForm<CompareResult>("/compare-policies", form, opts) });
      }
      requestAnimationFrame(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    } catch (e) {
      const err = e instanceof AiApiError ? e : new AiApiError("unknown", "Something went wrong. Try again.");
      if (err.code !== "cancelled") setError(err);
      if (err.code === "service_unreachable") checkHealth();
    } finally {
      setPhase({ kind: "idle" });
      abort.current = null;
    }
  };

  const setSaved = (which: "single" | "old" | "new", info: SaveInfo) =>
    setResult((r) => {
      if (!r) return r;
      if (r.kind === "single") return { ...r, data: { ...r.data, saved: info } };
      return { ...r, data: { ...r.data, [which]: { ...r.data[which as "old" | "new"], saved: info } } };
    });

  const savedIds =
    result?.kind === "single"
      ? [result.data.saved.analysis_id].filter((x): x is string => Boolean(x))
      : result?.kind === "compare"
        ? [result.data.old.saved.analysis_id, result.data.new.saved.analysis_id].filter((x): x is string => Boolean(x))
        : [];
  const expectedSaves = result?.kind === "compare" ? 2 : 1;
  const reviewBlocked = reviewerColumnsMissing
    ? "Sign-off can't be saved yet: run db/migrations/002_analysis_reviewer.sql in the Supabase SQL Editor, then reload."
    : savedIds.length < expectedSaves
      ? "Save the analysis to a policy first (above) to record a sign-off."
      : null;

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader className="flex flex-col gap-3 space-y-0 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex flex-col gap-1.5">
            <CardTitle className="text-base">Upload</CardTitle>
            <CardDescription>Text-based PDFs only (scanned images can&apos;t be read). Files go to the InsureGuard AI service at {AI_API_URL}.</CardDescription>
          </div>
          <div role="tablist" aria-label="What to do" className="flex shrink-0 items-center gap-1 rounded-lg border p-0.5">
            {(
              [
                ["single", "Analyse one policy", FileSearch],
                ["compare", "Compare two years", GitCompareArrows],
              ] as const
            ).map(([m, label, Icon]) => (
              <button
                key={m}
                role="tab"
                type="button"
                aria-selected={mode === m}
                disabled={running}
                onClick={() => {
                  setMode(m);
                  setError(null);
                }}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60",
                  mode === m && "bg-accent text-accent-foreground",
                )}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden />
                {label}
              </button>
            ))}
          </div>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          <ServiceStatus state={health} onRetry={checkHealth} />

          {mode === "single" ? (
            <FileDrop label="Policy wording" hint="One policy document" file={single} onChange={setSingle} disabled={running} maxMb={maxMb} />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              <FileDrop label="Old wording (expiring year)" hint="For example FY2024-25" file={oldFile} onChange={setOldFile} disabled={running} maxMb={maxMb} />
              <FileDrop label="New wording (renewal or proposal)" hint="For example FY2025-26" file={newFile} onChange={setNewFile} disabled={running} maxMb={maxMb} />
            </div>
          )}

          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <label className="flex max-w-md flex-1 flex-col gap-1 text-xs font-medium text-muted-foreground">
              Save the {mode === "single" ? "analysis" : "analyses"} to
              <select
                value={saveChoice}
                onChange={(e) => setSaveChoice(e.target.value)}
                disabled={running || !supabaseConfigured}
                className="h-9 rounded-md border border-input bg-background px-2 text-sm text-foreground"
              >
                <option value="">The policy whose number is in the document</option>
                {policies.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.policyNo} · {p.className}
                  </option>
                ))}
                <option value="none">Don&apos;t save</option>
              </select>
            </label>
            <Button onClick={run} disabled={!ready || running || health.kind === "down"} className="gap-2">
              {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <ScanSearch className="h-4 w-4" />}
              {mode === "single" ? "Analyse policy" : "Compare policies"}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            Each run calls Claude and is charged to the project&apos;s Anthropic account: one call to analyse, three to compare.
          </p>
        </CardContent>
      </Card>

      {running ? <Progress phase={phase} mode={mode} onCancel={() => abort.current?.abort()} /> : null}

      {error ? (
        <div role="alert" className="flex gap-3 rounded-lg border border-brand-coral/40 bg-brand-coral/5 px-4 py-3 text-sm">
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-brand-coral" aria-hidden />
          <div className="flex flex-1 flex-col gap-1">
            <span className="font-medium">{error.code === "file_too_large" || error.code === "too_many_pages" ? "The file is too large" : "The analysis didn't finish"}</span>
            <span className="text-muted-foreground">{error.message}</span>
            {error.status ? <span className="text-[11px] text-muted-foreground">Code: {error.code} (HTTP {error.status})</span> : null}
          </div>
          <Button variant="outline" size="sm" className="h-8 gap-1.5 self-start" onClick={run} disabled={!ready}>
            <RotateCcw className="h-3.5 w-3.5" /> Try again
          </Button>
        </div>
      ) : null}

      <div ref={resultsRef} className="scroll-mt-20">
        {result?.kind === "single" ? (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Extracted terms</CardTitle>
              <CardDescription>
                {result.data.document.filename} · {result.data.document.pages} pages · read by {result.data.model}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <SaveStatus analysis={result.data.analysis} saved={result.data.saved} policies={policies} onSaved={(i) => setSaved("single", i)} />
              <Warnings items={result.data.warnings} />
              <ExtractedTable analysis={result.data.analysis} caption={`Terms extracted from ${result.data.document.filename}`} />
              <ReviewPanel key={savedIds.join()} analysisIds={savedIds} disabledReason={reviewBlocked} />
            </CardContent>
          </Card>
        ) : null}

        {result?.kind === "compare" ? (
          <div className="flex flex-col gap-6">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Changes from old to new</CardTitle>
                <CardDescription>
                  {result.data.old.document.filename} → {result.data.new.document.filename} · {result.data.summary.total}{" "}
                  {result.data.summary.total === 1 ? "change" : "changes"}: {result.data.summary.high} High, {result.data.summary.medium} Medium,{" "}
                  {result.data.summary.low} Low · {result.data.summary.narrower} narrower, {result.data.summary.broader} broader for the insured
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <Warnings items={[...result.data.warnings, ...result.data.old.warnings.map((w) => `Old: ${w}`), ...result.data.new.warnings.map((w) => `New: ${w}`)]} />
                <ChangeList changes={result.data.changes} oldName={result.data.old.document.filename} newName={result.data.new.document.filename} />
                <div className="flex flex-col gap-2">
                  <SaveStatus label="Old" analysis={result.data.old.analysis} saved={result.data.old.saved} policies={policies} onSaved={(i) => setSaved("old", i)} />
                  <SaveStatus label="New" analysis={result.data.new.analysis} saved={result.data.new.saved} policies={policies} onSaved={(i) => setSaved("new", i)} />
                </div>
                <ReviewPanel key={savedIds.join()} analysisIds={savedIds} disabledReason={reviewBlocked} />
              </CardContent>
            </Card>
            {(["old", "new"] as const).map((side) => (
              <details key={side} className="group rounded-lg border bg-card">
                <summary className="cursor-pointer list-none px-4 py-3 text-sm font-semibold marker:hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                  <span className="mr-2 inline-block transition-transform group-open:rotate-90">›</span>
                  Extracted terms: {side === "old" ? "old" : "new"} wording ({result.data[side].document.filename})
                </summary>
                <div className="px-4 pb-4">
                  <ExtractedTable analysis={result.data[side].analysis} caption={`Terms extracted from ${result.data[side].document.filename}`} />
                </div>
              </details>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function Warnings({ items }: { items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="rounded-md border border-brand-amber/40 bg-brand-amber/5 px-3 py-2 text-xs">
      <p className="mb-1 font-medium">Check these items carefully</p>
      <ul className="list-disc space-y-0.5 pl-4 text-muted-foreground">
        {items.map((w, i) => (
          <li key={i}>{w}</li>
        ))}
      </ul>
    </div>
  );
}
