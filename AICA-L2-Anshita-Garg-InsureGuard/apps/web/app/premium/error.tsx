"use client";

import { RouteError } from "@/components/route-error";

export default function PremiumError(props: { error: Error & { digest?: string }; reset: () => void }) {
  return <RouteError title="The premium page could not load" {...props} />;
}
