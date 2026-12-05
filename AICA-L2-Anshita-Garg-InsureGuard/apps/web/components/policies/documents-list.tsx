import { FileText, FolderOpen } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { formatDate } from "@/lib/format";
import type { DocumentRecord } from "@/lib/policies/compute";

export function DocumentsList({ documents }: { documents: DocumentRecord[] }) {
  if (documents.length === 0) {
    return (
      <EmptyState
        icon={FolderOpen}
        title="No documents yet"
        description="Policy wordings, schedules, endorsements and claim papers will be listed here once they are uploaded."
      />
    );
  }

  return (
    <ul className="divide-y">
      {documents.map((d) => (
        <li key={d.id} className="flex items-start gap-3 py-2.5 first:pt-0 last:pb-0">
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-brand-sky/10 text-brand-sky">
            <FileText className="h-4 w-4" aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium" title={d.name}>
              {d.name}
            </div>
            <div className="flex flex-wrap gap-x-2 text-xs text-muted-foreground">
              <span>{d.docType ? d.docType.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()) : "Document"}</span>
              <span aria-hidden>·</span>
              <span>{d.claimNo ? `Claim ${d.claimNo}` : "Policy"}</span>
              <span aria-hidden>·</span>
              <span>Added {formatDate(d.createdAt.slice(0, 10))}</span>
            </div>
            <div className="truncate font-mono text-[11px] text-muted-foreground/80" title={d.storagePath}>
              {d.storagePath}
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}
