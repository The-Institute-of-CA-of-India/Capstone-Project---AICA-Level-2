import { useState } from "react";
import { ModeSwitcher } from "./ModeSwitcher";
import { PrintPreviewModal } from "./PrintPreview";
import { useLetterhead } from "@/lib/letterhead/context";
import { printTemplate } from "@/lib/letterhead/print";
import { exportDocx } from "@/lib/letterhead/docx-export";
import { Lock, Unlock, Save, Undo2, Redo2, Printer, Eye, FileDown } from "lucide-react";



export function Ribbon() {
  const [previewOpen, setPreviewOpen] = useState(false);
  const {
    headerLocked,
    footerLocked,
    setHeaderLocked,
    setFooterLocked,
    saveCurrentTemplate,
    template,
    documentBody,
    undo,
    redo,
    canUndo,
    canRedo,
  } = useLetterhead();

  const onExportDocx = async () => {
    try {
      await exportDocx(template, documentBody);
    } catch (err) {
      console.error(err);
      alert("Word export failed. See console for details.");
    }
  };

  return (
    <>
      <div className="flex h-12 items-center gap-3 border-b bg-surface px-3">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-primary text-primary-foreground text-xs font-bold">
            LD
          </div>
          <span className="text-sm font-semibold">Letterhead Designer</span>
        </div>

        <div className="mx-2 h-6 w-px bg-border" />

        <ModeSwitcher />


        <div className="ml-auto flex items-center gap-2">
          <div className="flex items-center gap-0.5 rounded-md border border-border">
            <button
              onClick={undo}
              disabled={!canUndo}
              title="Undo (Ctrl+Z)"
              className="flex h-7 w-7 items-center justify-center rounded-l-md text-muted-foreground hover:bg-muted disabled:opacity-40"
            >
              <Undo2 className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={redo}
              disabled={!canRedo}
              title="Redo (Ctrl+Y)"
              className="flex h-7 w-7 items-center justify-center rounded-r-md text-muted-foreground hover:bg-muted disabled:opacity-40"
            >
              <Redo2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="flex items-center gap-0.5 rounded-md border border-border">
            <button
              onClick={() => setPreviewOpen(true)}
              title="Print Preview"
              className="flex items-center gap-1 rounded-l-md px-2 py-1.5 text-xs text-muted-foreground hover:bg-muted"
            >
              <Eye className="h-3.5 w-3.5" /> Preview
            </button>
            <button
              onClick={() => printTemplate(template, documentBody)}
              title="Print (Ctrl+P)"
              className="flex items-center gap-1 px-2 py-1.5 text-xs text-muted-foreground hover:bg-muted"
            >
              <Printer className="h-3.5 w-3.5" /> Print
            </button>
            <button
              onClick={onExportDocx}
              title="Export as Word (.docx)"
              className="flex items-center gap-1 rounded-r-md px-2 py-1.5 text-xs text-muted-foreground hover:bg-muted"
            >
              <FileDown className="h-3.5 w-3.5" /> Word
            </button>
          </div>

          <LockToggle label="Header" locked={headerLocked} onToggle={() => setHeaderLocked(!headerLocked)} />
          <LockToggle label="Footer" locked={footerLocked} onToggle={() => setFooterLocked(!footerLocked)} />
          <button
            onClick={() => saveCurrentTemplate(template.name)}
            className="flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary-hover"
          >
            <Save className="h-3.5 w-3.5" />
            Save
          </button>
        </div>
      </div>

      <PrintPreviewModal open={previewOpen} onClose={() => setPreviewOpen(false)} />
    </>
  );
}

function LockToggle({
  label,
  locked,
  onToggle,
}: {
  label: string;
  locked: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      onClick={onToggle}
      className={`flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs font-medium transition-colors ${
        locked
          ? "border-border bg-muted text-muted-foreground hover:bg-muted/70"
          : "border-primary/40 bg-accent text-accent-foreground"
      }`}
      title={`${locked ? "Unlock" : "Lock"} ${label.toLowerCase()}`}
    >
      {locked ? <Lock className="h-3.5 w-3.5" /> : <Unlock className="h-3.5 w-3.5 text-primary" />}
      {label}
    </button>
  );
}
