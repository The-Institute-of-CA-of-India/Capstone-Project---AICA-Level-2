import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "@/lib/router-compat";
import { Copy, ExternalLink, History, Mic, MicOff, Search, Sparkles } from "lucide-react";
import { Button } from "@/components/ct/button";
import { useToast } from "@/components/ct/toast";
import { AiDisclaimer, DemoAiChip, PageHeader, Skeleton } from "@/components/ct/misc";
import ExpertCard from "@/components/ExpertCard";
import { LANGUAGES, SPEECH_LANG } from "@/config";
import { useAuth } from "@/lib/auth";
import { buildBooleanQuery, buildOutreachNote, routeProblem } from "@/lib/ai";
import { cityFromText, rankExperts } from "@/lib/matching";
import { getExperts, setLastProblem } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";
import { cn } from "@/lib/utils";
import type { AiResult, RouterResult } from "@/types";

const SAMPLES = [
  { label: "CA · छत्तीसगढ़ी", text: "मोला GST के नोटिस आए हे, का करना चाही?" },
  { label: "Architect · Hindi", text: "रायपुर में 30x50 प्लॉट पर मकान का नक्शा बनवाना है" },
  { label: "Lawyer · Hinglish", text: "Zameen ke bantware ko lekar bhai se property dispute hai" },
  { label: "Agri · छत्तीसगढ़ी", text: "मोर धान के फसल म पत्ती पिवरा होवत हे, का करंव?" },
  { label: "SEBI RIA · English", text: "How should I start a mutual fund SIP for my child's education?" },
  { label: "Engineer · Hindi", text: "घर की दीवार में दरार और सीलन आ रही है" },
];

type SR = { start: () => void; stop: () => void; lang: string; interimResults: boolean; onresult: ((e: any) => void) | null; onend: (() => void) | null; onerror: (() => void) | null };

export default function ClientDashboard() {
  const { user } = useAuth();
  const toast = useToast();
  useStoreVersion();
  const [text, setText] = useState("");
  const [lang, setLang] = useState("Auto-detect");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<AiResult<RouterResult> | null>(null);
  const [tab, setTab] = useState<"internal" | "external">("internal");
  const [listening, setListening] = useState(false);
  const recRef = useRef<SR | null>(null);
  const SRClass = typeof window !== "undefined" ? ((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition) : null;

  useEffect(() => () => recRef.current?.stop(), []);

  function toggleMic() {
    if (listening) { recRef.current?.stop(); return; }
    const r: SR = new SRClass();
    const effective = lang === "Auto-detect" ? (user?.language ?? "Hindi") : lang;
    r.lang = SPEECH_LANG[effective] ?? "hi-IN"; // Chhattisgarhi => hi-IN
    r.interimResults = false;
    r.onresult = (e: any) => setText((t) => `${t} ${e.results[0][0].transcript}`.trim());
    r.onend = () => setListening(false);
    r.onerror = () => { setListening(false); toast("Could not use the microphone. Please type instead.", "error"); };
    recRef.current = r; r.start(); setListening(true);
  }

  async function analyse(t = text) {
    if (!t.trim()) return toast("Please describe your problem first.", "error");
    setBusy(true); setRes(null);
    const r = await routeProblem(t, lang);
    setRes(r); setLastProblem({ text: t, router: r.data, source: r.source, at: Date.now() });
    setTab("internal"); setBusy(false);
  }

  const ranked = useMemo(() => res ? rankExperts(getExperts(), res.data, { clientCity: user?.city, clientLanguage: user?.language, textCity: cityFromText(text) }) : [], [res, user, text]);
  const top3 = ranked.slice(0, 3);
  const noneOnline = res ? !top3.some((m) => m.expert.status === "Online") : false;

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <PageHeader eyebrow="AI Expert Match" title="Tell us your problem" sub="Type or speak in any language — tax, law, house plan, health, farming, career… AI finds the right expert."
        right={<Link to="/history" className="flex items-center gap-1 text-sm font-semibold text-emerald-700 hover:underline"><History size={15} />My consultations</Link>} />

      <section className="card space-y-3 p-5">
        <label htmlFor="prob" className="sr-only">Your problem</label>
        <div className="relative">
          <Search size={16} className="pointer-events-none absolute left-3 top-3 text-slate-400" />
          <textarea id="prob" rows={4} value={text} onChange={(e) => setText(e.target.value)} className="input pl-9 text-base" placeholder="जैसे: मकान का नक्शा बनवाना है / GST नोटिस आया है / धान की फसल में रोग…" />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select aria-label="Language" className="input w-auto" value={lang} onChange={(e) => setLang(e.target.value)}>
            {["Auto-detect", ...LANGUAGES].map((l) => <option key={l}>{l}</option>)}
          </select>
          {SRClass && <Button variant={listening ? "danger" : "outline"} size="icon" onClick={toggleMic} aria-label={listening ? "Stop recording" : "Speak your problem"}>{listening ? <MicOff size={16} /> : <Mic size={16} />}</Button>}
          <Button variant="accent" className="ml-auto" onClick={() => analyse()} disabled={busy}><Sparkles size={16} />{busy ? "Analysing…" : "Find experts"}</Button>
        </div>
        <div className="flex flex-wrap gap-2" aria-label="Sample prompts">
          {SAMPLES.map((s) => <button key={s.label} onClick={() => { setText(s.text); analyse(s.text); }} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 transition hover:border-amber-300 hover:bg-amber-50"><b className="text-emerald-800">{s.label}:</b> {s.text.length > 32 ? s.text.slice(0, 32) + "…" : s.text}</button>)}
        </div>
      </section>

      {busy && <div className="card space-y-3 p-4"><Skeleton className="h-5 w-1/2" /><Skeleton className="h-20 w-full" /><Skeleton className="h-20 w-full" /></div>}

      {res && !busy && (
        <section className="space-y-3" aria-live="polite">
          <div className="card space-y-2 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="chip">Language: {res.data.detected_language}</span>
              {res.data.is_chhattisgarhi_likely && <span className="chip">Chhattisgarhi-likely</span>}
              {res.data.domain_tags.map((t) => <span key={t} className="chip-amber">{t}</span>)}
              <span className={cn("chip", res.data.urgency === "high" && "!border-brick-500 !bg-brick-50 !text-brick-600")}>Urgency: {res.data.urgency}</span>
              <DemoAiChip source={res.source} />
            </div>
            <p className="text-sm"><b>Understood as:</b> {res.data.intent_summary}</p>
            {res.data.detected_language !== "English" && <p className="text-xs text-slate-500">English: {res.data.english_translation}</p>}
            {res.data.suggested_documents.length > 0 && <p className="text-xs text-slate-600"><b>Documents to keep ready:</b> {res.data.suggested_documents.join(" · ")}</p>}
            <AiDisclaimer />
          </div>

          <div className="grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-sm font-semibold" role="tablist">
            <button role="tab" aria-selected={tab === "internal"} onClick={() => setTab("internal")} className={cn("rounded-lg py-2", tab === "internal" ? "bg-white text-emerald-900 shadow-sm" : "text-slate-500")}>Experts on IndianExpert.com</button>
            <button role="tab" aria-selected={tab === "external"} onClick={() => setTab("external")} className={cn("rounded-lg py-2", tab === "external" ? "bg-white text-emerald-900 shadow-sm" : "text-slate-500", noneOnline && tab !== "external" && "ring-2 ring-amber-400")}>Search the web</button>
          </div>

          {tab === "internal" && (
            <div className="grid gap-3 md:grid-cols-2">
              {noneOnline && <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-700 md:col-span-2">No matching expert is online right now. <button className="font-semibold underline" onClick={() => setTab("external")}>Try the external search</button>.</div>}
              {top3.map((m) => <ExpertCard key={m.expert.id} expert={m.expert} why={m.why} />)}
            </div>
          )}
          {tab === "external" && <External tags={res.data.domain_tags} city={user?.city ?? cityFromText(text)} lang={res.data.detected_language} highlight={noneOnline} />}
        </section>
      )}

    </div>
  );
}

function External({ tags, city, lang, highlight }: { tags: string[]; city?: string | undefined; lang: string; highlight: boolean }) {
  const toast = useToast();
  const query = buildBooleanQuery(tags, city);
  const note = buildOutreachNote(tags, city, lang);
  const url = `https://www.google.com/search?q=${encodeURIComponent(query)}`;
  const copy = (s: string) => navigator.clipboard?.writeText(s).then(() => toast("Copied.")).catch(() => toast("Copy failed — select and copy manually.", "error"));
  return (
    <div className={cn("space-y-3", highlight && "rounded-lg ring-2 ring-amber-300 ring-offset-2")}>
      <div className="card space-y-2 p-4">
        <h3 className="font-bold text-emerald-800">1. Google search query</h3>
        <code className="block break-words rounded-md bg-alabaster p-2 text-xs">{query}</code>
        <div className="flex gap-2"><Button asChild variant="accent" size="sm"><a href={url} target="_blank" rel="noopener noreferrer"><ExternalLink size={14} />Open search in new tab</a></Button>
          <Button variant="outline" size="sm" onClick={() => copy(query)}><Copy size={14} />Copy</Button></div>
      </div>
      <div className="card space-y-2 p-4">
        <h3 className="font-bold text-emerald-800">2. Connection note (≤ 200 characters)</h3>
        <NoteRow label={lang === "English" ? "English" : lang} text={note.local} onCopy={copy} />
        {lang !== "English" && <NoteRow label="English" text={note.en} onCopy={copy} />}
      </div>
      <p className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">IndianExpert.com does not scrape or message anyone. You send any message yourself.</p>
    </div>
  );
}
function NoteRow({ label, text, onCopy }: { label: string; text: string; onCopy: (s: string) => void }) {
  return <div className="rounded-md bg-alabaster p-2"><div className="mb-1 flex items-center justify-between text-xs text-slate-500"><span>{label} · {text.length}/200</span><button onClick={() => onCopy(text)} className="font-semibold text-emerald-700">Copy</button></div><p className="text-sm">{text}</p></div>;
}
