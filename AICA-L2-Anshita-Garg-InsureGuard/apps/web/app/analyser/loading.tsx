import { ScanSearch } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";

export default function AnalyserLoading() {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6" aria-busy="true" aria-live="polite">
      <span className="sr-only">Loading the AI Analyser…</span>
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-violet/10 text-brand-violet ring-1 ring-brand-violet/30">
          <ScanSearch className="h-6 w-6" />
        </span>
        <div className="space-y-2">
          <Skeleton className="h-7 w-36" />
          <Skeleton className="h-4 w-96 max-w-full" />
        </div>
      </div>
      <Skeleton className="h-16 w-full rounded-lg" />
      <Skeleton className="h-72 w-full rounded-xl" />
    </div>
  );
}
