"use client";

import { RouteError } from "@/components/route-error";

export default function RenewalsError(props: { error: Error & { digest?: string }; reset: () => void }) {
  return <RouteError title="The renewals page could not load" {...props} />;
}
