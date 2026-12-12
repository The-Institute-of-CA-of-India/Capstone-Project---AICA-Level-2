import { useState } from "react";
import { Download, FileText, Presentation } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { exportPdf, exportPptx, type ReportSpec } from "@/lib/export";

export function ExportMenu({ spec }: { spec: () => ReportSpec }) {
  const [busy, setBusy] = useState(false);
  const run = async (fn: (s: ReportSpec) => Promise<void>) => {
    setBusy(true);
    try { await fn(spec()); } catch (e) { toast.error(e instanceof Error ? e.message : "Download failed"); } finally { setBusy(false); }
  };
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" disabled={busy}><Download className="size-4" /> {busy ? "Preparing…" : "Download"}</Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => run(exportPdf)}><FileText className="size-4" /> PDF</DropdownMenuItem>
        <DropdownMenuItem onSelect={() => run(exportPptx)}><Presentation className="size-4" /> PowerPoint (PPT)</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
