import { useRef } from "react";
import { FileText, Paperclip, X } from "lucide-react";
import { Button } from "./ct/button";
import { useToast } from "./ct/toast";
import { ATTACH_ACCEPT, MAX_ATTACHMENT_MB, formatSize, readAttachment } from "@/lib/attachments";
import { cn } from "@/lib/utils";
import type { Attachment } from "@/types";

/** Paperclip button: pick a photo (camera/gallery on phones), PDF or document. */
export function AttachButton({ onPick, disabled, className }: { onPick: (a: Attachment) => void; disabled?: boolean; className?: string }) {
  const ref = useRef<HTMLInputElement>(null);
  const toast = useToast();
  return (
    <>
      <input ref={ref} type="file" accept={ATTACH_ACCEPT} className="sr-only" tabIndex={-1} aria-hidden
        onChange={async (e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (!f) return;
          try { onPick(await readAttachment(f)); } catch (err) { toast((err as Error).message || "Could not attach this file.", "error"); }
        }} />
      <Button type="button" variant="outline" size="icon" disabled={disabled} onClick={() => ref.current?.click()}
        aria-label={`Attach photo, PDF or document (max ${MAX_ATTACHMENT_MB} MB)`} title={`Attach photo, PDF or document (max ${MAX_ATTACHMENT_MB} MB)`}
        className={cn("h-11 w-11 shrink-0 rounded-full", className)}><Paperclip size={17} /></Button>
    </>
  );
}

/** Pending attachment shown above the composer before sending. */
export function AttachmentDraft({ a, onRemove }: { a: Attachment; onRemove: () => void }) {
  return (
    <div className="mb-2 flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-2">
      {a.thumb || (a.url && a.type.startsWith("image/")) ? <img src={a.url ?? a.thumb} alt="" className="h-10 w-10 rounded-lg object-cover" /> : <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-50 text-emerald-700"><FileText size={18} /></span>}
      <div className="min-w-0 flex-1"><p className="truncate text-xs font-semibold">{a.name}</p><p className="text-[10px] text-slate-500">{formatSize(a.size)} · ready to send</p></div>
      <button onClick={onRemove} aria-label="Remove attachment" className="rounded-full p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700"><X size={16} /></button>
    </div>
  );
}

/** Attachment inside a chat bubble. */
export function AttachmentBubble({ a, dark }: { a: Attachment; dark?: boolean }) {
  const src = a.url ?? a.thumb;
  if (a.type.startsWith("image/") && src)
    return <a href={a.url ?? a.thumb} target="_blank" rel="noopener noreferrer" className="mb-1 block"><img src={src} alt={a.name} className="max-h-56 w-auto max-w-full rounded-xl object-cover" /></a>;
  const body = (
    <span className={cn("mb-1 flex items-center gap-2 rounded-xl p-2", dark ? "bg-white/10" : "bg-slate-100")}>
      <FileText size={18} className="shrink-0" /><span className="min-w-0"><span className="block truncate text-xs font-semibold">{a.name}</span><span className={cn("text-[10px]", dark ? "text-white/60" : "text-slate-500")}>{formatSize(a.size)}</span></span>
    </span>
  );
  return a.url ? <a href={a.url} target="_blank" rel="noopener noreferrer" download={a.name}>{body}</a> : body;
}
