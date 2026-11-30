import { useEffect, useRef, useState } from "react";
import { Printer, X } from "lucide-react";
import { useLetterhead } from "@/lib/letterhead/context";
import { buildPreviewHtml, printTemplate } from "@/lib/letterhead/print";

export function PrintPreviewModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { template, documentBody } = useLetterhead();
  const iframeRef = useRef<HTMLIFrameElement>(null);
  const [html, setHtml] = useState("");

  useEffect(() => {
    if (!open) return;
    setHtml(buildPreviewHtml(template, documentBody));
  }, [open, template, documentBody]);

  useEffect(() => {
    if (!open || !html) return;
    const iframe = iframeRef.current;
    if (!iframe) return;
    const doc = iframe.contentDocument;
    if (!doc) return;
    doc.open();
    doc.write(html);
    doc.close();
  }, [html, open]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-black/70">
      <div className="flex items-center justify-between border-b bg-surface px-4 py-2">
        <span className="text-sm font-semibold">Print Preview</span>
        <div className="flex items-center gap-2">
          <button
            onClick={() => printTemplate(template, documentBody)}
            className="inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary-hover"
          >
            <Printer className="h-3.5 w-3.5" /> Print
          </button>
          <button
            onClick={onClose}
            className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-xs hover:bg-muted"
          >
            <X className="h-3.5 w-3.5" /> Close
          </button>
        </div>
      </div>
      {/* Iframe fills the workspace; its own body provides the dark bg and
          scrolls as one preview surface — no page-level internal scrollbars. */}
      <iframe
        ref={iframeRef}
        title="Print preview"
        className="flex-1 w-full border-0"
        style={{ background: "#2a2a2a" }}
      />
    </div>
  );
}
