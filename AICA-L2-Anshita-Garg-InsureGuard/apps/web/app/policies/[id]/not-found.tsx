import { ArrowLeft, FileQuestion } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/empty-state";
import { Button } from "@/components/ui/button";

export default function PolicyNotFound() {
  return (
    <div className="mx-auto flex w-full max-w-xl flex-col items-center gap-4 py-10">
      <EmptyState
        icon={FileQuestion}
        title="Policy not found"
        description="No policy has this id. It may have been removed, or the link may be incomplete."
        className="w-full"
      />
      <Button asChild variant="outline" size="sm" className="gap-1.5">
        <Link href="/policies">
          <ArrowLeft className="h-4 w-4" />
          All policies
        </Link>
      </Button>
    </div>
  );
}
