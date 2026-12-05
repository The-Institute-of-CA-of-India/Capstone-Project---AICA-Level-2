import { ShieldAlert } from "lucide-react";

import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

function Block({ height = "h-72" }: { height?: string }) {
  return (
    <Card>
      <CardHeader className="space-y-2">
        <Skeleton className="h-5 w-56" />
        <Skeleton className="h-3 w-72" />
      </CardHeader>
      <CardContent>
        <Skeleton className={`${height} w-full`} />
      </CardContent>
    </Card>
  );
}

export default function ClaimsLoading() {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6" aria-busy="true" aria-live="polite">
      <span className="sr-only">Loading claims…</span>
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-coral/10 text-brand-coral ring-1 ring-brand-coral/30">
          <ShieldAlert className="h-6 w-6" />
        </span>
        <div className="space-y-2">
          <Skeleton className="h-7 w-28" />
          <Skeleton className="h-4 w-80" />
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {[40, 32, 32, 36].map((w, i) => (
          <Skeleton key={i} className="h-9" style={{ width: `${w * 4}px` }} />
        ))}
      </div>
      <Skeleton className="h-20 w-full rounded-xl" />
      <div className="grid gap-4 xl:grid-cols-2">
        <Block />
        <Block />
      </div>
      <Block height="h-80" />
      <div className="grid gap-4 xl:grid-cols-2">
        <Block />
        <Block />
      </div>
      <Block height="h-64" />
      <Block height="h-96" />
    </div>
  );
}
