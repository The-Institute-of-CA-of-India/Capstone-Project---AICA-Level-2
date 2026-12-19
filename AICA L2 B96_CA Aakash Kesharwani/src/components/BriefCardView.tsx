import { useState } from "react";
import { Copy, Pencil } from "lucide-react";
import type { BriefCard } from "@/types";
import { Button } from "./ct/button";
import { useToast } from "./ct/toast";

export function briefToText(b: BriefCard): string {
  return [
    `Consultation Brief — ${b.clientName} (${b.city}, ${b.language})`,
    `Issue: ${b.issueSummary}`, `Tags: ${b.domainTags.join(", ")}`,
    `Key facts:\n${b.keyFacts.map((x) => `- ${x}`).join("\n")}`,
    `Documents available: ${b.documentsAvailable.join(", ") || "—"}`, `Urgency: ${b.urgency}`,
    `Questions for the expert:\n${b.questionsForCA.map((x, i) => `${i + 1}. ${x}`).join("\n")}`,
    `Suggested document checklist:\n${b.documentChecklist.map((x) => `- ${x}`).join("\n")}`,
  ].join("\n\n");
}

export default function BriefCardView({ brief, onChange, readOnly }: { brief: BriefCard; onChange?: (b: BriefCard) => void; readOnly?: boolean }) {
  const toast = useToast();
  const [edit, setEdit] = useState(false);
  const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);

  if (brief.skipped) {
    return <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">Intake brief was skipped. The expert will ask the basics during the session (this uses paid minutes).</div>;
  }
  const upd = (p: Partial<BriefCard>) => onChange?.({ ...brief, ...p });

  return (
    <div className="card space-y-3 p-4 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div><h3 className="font-heading text-lg font-bold text-emerald-800">Consultation Brief</h3>
          <p className="text-xs text-slate-500">{brief.clientName} · {brief.city} · {brief.language}</p></div>
        {!readOnly && <div className="flex gap-1">
          <Button size="sm" variant="outline" onClick={() => setEdit(!edit)}><Pencil size={14} />{edit ? "Done" : "Edit"}</Button>
          <Button size="sm" variant="outline" onClick={() => navigator.clipboard?.writeText(briefToText(brief)).then(() => toast("Brief copied."))}><Copy size={14} />Copy</Button></div>}
      </div>

      <Sec title="Issue summary">{edit ? <textarea className="input" rows={3} value={brief.issueSummary} onChange={(e) => upd({ issueSummary: e.target.value })} /> : <p>{brief.issueSummary}</p>}</Sec>
      <Sec title="Domain tags"><div className="flex flex-wrap gap-1">{brief.domainTags.map((t) => <span key={t} className="chip">{t}</span>)}</div></Sec>
      <Sec title="Key facts (dates, details, amounts)">{edit ? <Ta v={brief.keyFacts} on={(v) => upd({ keyFacts: lines(v) })} /> : <ul className="list-disc pl-5">{brief.keyFacts.map((x, i) => <li key={i}>{x}</li>)}</ul>}</Sec>
      <Sec title="Documents available">{brief.documentsAvailable.length ? brief.documentsAvailable.join(", ") : "—"}</Sec>
      <Sec title="Urgency / deadline">{brief.urgency}</Sec>
      <Sec title="3 questions for the expert">{edit ? <Ta v={brief.questionsForCA} on={(v) => upd({ questionsForCA: lines(v) })} /> : <ol className="list-decimal pl-5">{brief.questionsForCA.map((x, i) => <li key={i}>{x}</li>)}</ol>}</Sec>
      <Sec title="Suggested document checklist">{edit ? <Ta v={brief.documentChecklist} on={(v) => upd({ documentChecklist: lines(v) })} /> : <ul className="list-disc pl-5">{brief.documentChecklist.map((x, i) => <li key={i}>{x}</li>)}</ul>}</Sec>
      <p className="border-t pt-2 text-xs text-slate-500">AI-generated summary — verify with the client during the session.</p>
    </div>
  );
}
const Sec = ({ title, children }: { title: string; children: React.ReactNode }) => <div><p className="mb-0.5 text-xs font-semibold uppercase tracking-wide text-emerald-700">{title}</p>{children}</div>;
const Ta = ({ v, on }: { v: string[]; on: (s: string) => void }) => <textarea className="input" rows={Math.max(3, v.length + 1)} defaultValue={v.join("\n")} onChange={(e) => on(e.target.value)} aria-label="One item per line" />;
