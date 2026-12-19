import { useState } from "react";
import { Sparkles } from "lucide-react";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { DemoAiChip, DemoNote } from "@/components/ct/misc";
import { getCategory } from "@/config";
import { useAuth } from "@/lib/auth";
import { polishPost, polishToBody } from "@/lib/ai";
import { savePost } from "@/lib/storage";
import { uid } from "@/lib/utils";
import type { PolishResult } from "@/types";
import { useNavigate } from "@/lib/router-compat";

export default function Studio() {
  const { user } = useAuth();
  const toast = useToast();
  const nav = useNavigate();
  const [title, setTitle] = useState("");
  const tags = getCategory(user?.category).specializations;
  const [tag, setTag] = useState<string>(user?.specializations?.[0] ?? tags[0] ?? "General Consultation");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [polished, setPolished] = useState<{ data: PolishResult; source: string } | null>(null);
  const [edit, setEdit] = useState("");
  const [editing, setEditing] = useState(false);
  if (!user) return null;

  async function polish() {
    if (body.trim().length < 20) return toast("Write at least a few lines of rough notes first.", "error");
    setBusy(true);
    const r = await polishPost(title, body);
    setPolished(r); setEdit(polishToBody(r.data)); setEditing(false); setBusy(false);
  }
  function publish(finalTitle: string, finalBody: string) {
    if (!finalTitle.trim() || finalBody.trim().length < 20) return toast("Add a title and some content before publishing.", "error");
    savePost({ id: uid("post"), authorId: user!.id, title: finalTitle.trim(), tag, body: finalBody.trim(), createdAt: Date.now(), helpful: [] });
    toast("Post published to the feed.");
    setTitle(""); setBody(""); setPolished(null);
    nav("/feed");
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold text-emerald-800">Post Studio</h1>
      <DemoNote>Educational knowledge-sharing only — no advertising, rankings, fee claims or guarantees of outcome (as your professional code of ethics requires).</DemoNote>
      <section className="card space-y-3 p-5">
        <div><label className="label" htmlFor="t">Title</label><input id="t" className="input" value={title} onChange={(e) => setTitle(e.target.value)} /></div>
        <div><label className="label" htmlFor="tag">Specialization tag</label>
          <select id="tag" className="input" value={tag} onChange={(e) => setTag(e.target.value)}>{[...new Set([...(user?.specializations ?? []), ...tags])].map((s) => <option key={s}>{s}</option>)}</select></div>
        <div><label className="label" htmlFor="b">Body (use blank lines for paragraphs, “•” for bullets)</label>
          <textarea id="b" rows={8} className="input font-sans" value={body} onChange={(e) => setBody(e.target.value)} placeholder="Rough notes — e.g. what to check when a notice arrives…" /></div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={polish} disabled={busy}><Sparkles size={16} />{busy ? "Polishing…" : "Polish with Gemini AI"}</Button>
          <Button variant="accent" onClick={() => publish(title, body)}>Publish</Button>
        </div>
      </section>

      {polished && (
        <section className="card p-5">
          <div className="mb-3 flex items-center gap-2"><h2 className="font-bold text-emerald-800">Original vs Polished</h2><DemoAiChip source={polished.source} /></div>
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-md border bg-alabaster p-3"><p className="mb-1 text-xs font-semibold uppercase text-slate-500">Original</p><h3 className="font-bold">{title || "(no title)"}</h3><p className="mt-1 whitespace-pre-line text-sm">{body}</p></div>
            <div className="rounded-md border border-emerald-300 bg-emerald-50 p-3"><p className="mb-1 text-xs font-semibold uppercase text-emerald-700">Polished</p>
              <h3 className="font-bold">{polished.data.title}</h3>
              {editing ? <textarea className="input mt-2" rows={12} value={edit} onChange={(e) => setEdit(e.target.value)} aria-label="Edit polished text" /> : <p className="mt-1 whitespace-pre-line text-sm">{edit}</p>}</div>
          </div>
          <p className="mt-2 text-xs text-slate-500">AI-generated, for guidance only — review facts before publishing.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button onClick={() => { setTitle(polished.data.title); setBody(edit); setPolished(null); toast("Polished text accepted into the composer."); }}>Accept</Button>
            <Button variant="outline" onClick={() => setEditing(!editing)}>{editing ? "Done editing" : "Edit"}</Button>
            <Button variant="ghost" onClick={() => setPolished(null)}>Discard</Button>
          </div>
        </section>
      )}
    </div>
  );
}
