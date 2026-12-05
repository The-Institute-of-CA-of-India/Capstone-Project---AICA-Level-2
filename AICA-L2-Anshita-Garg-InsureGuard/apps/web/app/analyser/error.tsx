"use client";

import { RouteError } from "@/components/route-error";

export default function AnalyserError(props: { error: Error & { digest?: string }; reset: () => void }) {
  return <RouteError title="The AI Analyser could not load" {...props} />;
}
