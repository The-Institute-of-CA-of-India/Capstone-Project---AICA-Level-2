import { useState } from "react";
import { Link } from "@/lib/router-compat";
import { ChevronRight, History, MessageCircle, Phone, Video } from "lucide-react";
import { Avatar, EmptyState, PageHeader, Stars } from "@/components/ct/misc";
import { Button } from "@/components/ct/button";
import { useAuth } from "@/lib/auth";
import { getExpert, getReceipts } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";
import { cn, formatINR, formatMMSS } from "@/lib/utils";

type Tab = "All" | "Chat" | "Call";

export default function HistoryPage() {
  const { user } = useAuth();
  useStoreVersion();
  const [tab, setTab] = useState<Tab>("All");
  if (!user) return null;
  const all = getReceipts(user.id);
  const list = all.filter((r) => tab === "All" || (tab === "Chat" ? r.callType === "Chat" : r.callType !== "Chat"));
  const spent = all.reduce((a, r) => a + r.total, 0);

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <PageHeader eyebrow="Order history" title="My consultations" sub={`${all.length} session${all.length === 1 ? "" : "s"} · ${formatINR(spent)} spent (demo money)`} />
      <div className="inline-flex rounded-full border border-slate-200 bg-white p-1 text-sm font-semibold" role="tablist">
        {(["All", "Chat", "Call"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={cn("rounded-full px-4 py-1.5", tab === t ? "bg-emerald-900 text-white" : "text-slate-600")}>{t}</button>
        ))}
      </div>
      {list.length === 0 ? (
        <EmptyState icon={<History className="text-emerald-300" size={36} />} title="No consultations yet" hint="Your chats and calls, receipts and AI summaries will appear here." action={<Button variant="accent" asChild><Link to="/experts">Find an expert</Link></Button>} />
      ) : (
        <ul className="space-y-3">
          {list.map((r) => {
            const e = getExpert(r.expertId);
            const I = r.callType === "Chat" ? MessageCircle : r.callType === "Video" ? Video : Phone;
            return (
              <li key={r.receiptNo}>
                <Link to={`/receipt/${r.receiptNo}`} className="card card-hover flex items-center gap-3 p-4">
                  <Avatar name={r.expertName} size={48} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-heading font-bold text-emerald-950">{r.expertName.replace(/\s*\(Demo\)/, "")}</p>
                    <p className="flex flex-wrap items-center gap-x-2 text-xs text-slate-500">
                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-700"><I size={12} />{r.callType}</span>
                      <span>{new Date(r.startedAt).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</span>
                      <span>{formatMMSS(r.durationSec)} → {r.billedMinutes} min billed</span>
                    </p>
                    {r.stars ? <Stars value={r.stars} size={11} className="mt-1" /> : <p className="mt-1 text-[11px] font-semibold text-amber-600">Rate this session</p>}
                  </div>
                  <div className="text-right"><p className="font-bold text-emerald-950">{formatINR(r.total)}</p><p className="text-[10px] text-slate-400">{r.receiptNo}</p></div>
                  <ChevronRight size={18} className="text-slate-300" />
                </Link>
                {e && e.status === "Online" && (
                  <div className="mt-1.5 flex justify-end gap-2 px-1">
                    <Button size="sm" variant="chat" asChild><Link to={`/chat/${e.id}`}><MessageCircle size={13} />Chat again</Link></Button>
                    <Button size="sm" variant="call" asChild><Link to={`/call/${e.id}`}><Phone size={13} />Call again</Link></Button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
