"use client";

import { RouteError } from "@/components/route-error";

export default function PolicyError(props: { error: Error & { digest?: string }; reset: () => void }) {
  return <RouteError title="This policy could not load" {...props} />;
}
