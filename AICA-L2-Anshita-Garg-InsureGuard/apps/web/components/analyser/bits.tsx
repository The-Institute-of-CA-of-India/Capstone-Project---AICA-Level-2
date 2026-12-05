import { AlertTriangle, ArrowDownRight, ArrowUpRight, CheckCircle2, FileWarning, ShieldAlert } from "lucide-react";

import type { Direction, ProvenanceCheck, Rating } from "@/lib/analyser/types";
import { cn } from "@/lib/utils";

/** Always-visible warning: AI output is a draft until someone checks it against the wording. */
export function AiCheckBanner({ className }: { className?: string }) {
  return (
    <div
      role="note"
      className={cn("flex gap-3 rounded-lg border border-brand-amber/50 bg-brand-amber/10 px-4 py-3 text-sm", className)}
    >
      <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-brand-amber" aria-hidden />
      <div className="flex flex-col gap-0.5">
        <span className="font-semibold">AI output must be checked against the original wording</span>
        <span className="text-muted-foreground">
          These terms are extracted by Claude and can be wrong or incomplete. Before relying on any value, open the
          policy PDF, read the quoted clause on the stated page, and only then mark the analysis verified.
        </span>
      </div>
    </div>
  );
}

const PROVENANCE: Record<ProvenanceCheck, { label: string; title: string; className: string; icon: typeof CheckCircle2 }> = {
  verified: {
    label: "Quote found",
    title: "The quoted text was found on this page of the PDF.",
    className: "text-brand-teal",
    icon: CheckCircle2,
  },
  page_corrected: {
    label: "Page corrected",
    title: "The quote was found on a different page than Claude stated; the page shown is where it actually is.",
    className: "text-brand-amber",
    icon: AlertTriangle,
  },
  not_found: {
    label: "Quote not found",
    title: "This quote does not appear in the PDF text. Treat the item as unverified.",
    className: "font-medium text-brand-coral",
    icon: FileWarning,
  },
};

export function ProvenanceChip({ check }: { check: ProvenanceCheck | null | undefined }) {
  if (!check) return null;
  const p = PROVENANCE[check];
  const Icon = p.icon;
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap text-[11px]", p.className)} title={p.title}>
      <Icon className="h-3 w-3" aria-hidden />
      {p.label}
    </span>
  );
}

const RATING: Record<Rating, string> = {
  High: "bg-brand-coral text-white ring-brand-coral",
  Medium: "bg-brand-amber/15 text-[hsl(30_90%_32%)] ring-brand-amber/60 dark:text-brand-amber",
  Low: "bg-brand-sky/10 text-brand-sky ring-brand-sky/40",
};

export function RatingBadge({ rating }: { rating: Rating }) {
  return (
    <span className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1", RATING[rating])}>
      {rating}
    </span>
  );
}

export function DirectionChip({ direction }: { direction: Direction }) {
  const narrower = direction === "narrower";
  const Icon = narrower ? ArrowDownRight : ArrowUpRight;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1",
        narrower ? "bg-brand-coral/10 text-brand-coral ring-brand-coral/30" : "bg-brand-teal/10 text-brand-teal ring-brand-teal/30",
      )}
      title={narrower ? "Less cover, more cost or stricter conditions for the insured" : "More or easier cover for the insured"}
    >
      <Icon className="h-3 w-3" aria-hidden />
      {narrower ? "Narrower cover" : "Broader cover"}
    </span>
  );
}
