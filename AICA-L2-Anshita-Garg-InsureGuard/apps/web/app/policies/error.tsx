"use client";

import { RouteError } from "@/components/route-error";

export default function PoliciesError(props: { error: Error & { digest?: string }; reset: () => void }) {
  return <RouteError title="The policies page could not load" {...props} />;
}
