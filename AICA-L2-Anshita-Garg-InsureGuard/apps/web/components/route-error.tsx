"use client";

import { AlertTriangle, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Shared body for route error.tsx boundaries. */
export function RouteError({
  title,
  error,
  reset,
}: {
  title: string;
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="mx-auto flex w-full max-w-xl flex-col items-center gap-3 rounded-xl border border-brand-coral/30 bg-brand-coral/5 px-6 py-10 text-center">
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-coral/15 text-brand-coral">
        <AlertTriangle className="h-5 w-5" />
      </span>
      <h1 className="text-base font-semibold">{title}</h1>
      <p className="text-sm text-muted-foreground">
        {process.env.NODE_ENV === "development" ? error.message : "Something went wrong while fetching data."}
      </p>
      <Button variant="outline" size="sm" onClick={reset} className="gap-2">
        <RotateCcw className="h-3.5 w-3.5" />
        Try again
      </Button>
    </div>
  );
}
