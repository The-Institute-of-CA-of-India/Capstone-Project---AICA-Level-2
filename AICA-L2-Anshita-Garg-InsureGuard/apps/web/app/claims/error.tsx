"use client";

import { RouteError } from "@/components/route-error";

export default function ClaimsError(props: { error: Error & { digest?: string }; reset: () => void }) {
  return <RouteError title="The claims page could not load" {...props} />;
}
