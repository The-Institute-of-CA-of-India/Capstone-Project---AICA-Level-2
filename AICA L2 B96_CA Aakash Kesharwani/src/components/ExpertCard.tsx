import { Link, useNavigate } from "@/lib/router-compat";
import { BellRing, Languages, MessageCircle, Phone } from "lucide-react";
import type { Expert } from "@/types";
import { getCategory } from "@/config";
import { Avatar, Stars, VerifiedBadge } from "./ct/misc";
import { Button } from "./ct/button";
import { useToast } from "./ct/toast";
import { formatINRShort } from "@/lib/utils";

export type CardMode = "both" | "chat" | "call";

/** Astrotalk-style expert card: avatar + status, skills, languages, experience, rating, ₹/min and Chat / Call buttons. */
export default function ExpertCard({ expert, why, mode = "both", canConsult = true }: { expert: Expert; why?: string; mode?: CardMode; canConsult?: boolean }) {
  const nav = useNavigate();
  const toast = useToast();
  const busy = expert.status === "Busy";
  const cat = getCategory(expert.category);
  const go = (kind: "chat" | "call") => nav(`/${kind}/${expert.id}`);

  return (
    <article className="card card-hover flex flex-col p-4">
      <div className="flex gap-3.5">
        <Link to={`/expert/${expert.id}`} className="flex flex-col items-center gap-1.5" aria-label={`View ${expert.name}`}>
          <Avatar name={expert.name} size={64} online={!busy} ring />
          <span className="flex items-center gap-1 text-[11px] font-semibold text-slate-600"><Stars value={expert.rating} size={10} /></span>
          <span className="text-[10px] text-slate-400">{expert.orders.toLocaleString("en-IN")} orders</span>
        </Link>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <Link to={`/expert/${expert.id}`} className="flex min-w-0 items-center gap-1 font-heading text-[15px] font-bold text-emerald-950 hover:text-emerald-700">
              <span className="truncate">{expert.name.replace(/\s*\(Demo\)/, "")}</span><VerifiedBadge size={15} />
            </Link>
          </div>
          <p className="mt-0.5 truncate text-xs font-semibold text-emerald-600">{cat.short} · {expert.specializations.slice(0, 2).join(", ")}</p>
          <p className="mt-1 flex items-center gap-1 truncate text-xs text-slate-500"><Languages size={12} className="shrink-0" />{expert.languages.slice(0, 3).join(", ")}</p>
          <p className="mt-0.5 text-xs text-slate-500">Exp: {expert.yearsExp} yrs · {expert.city}</p>
          <p className="mt-2 text-sm">
            <span className="font-heading text-base font-extrabold text-emerald-950">{formatINRShort(expert.rate)}</span>
            <span className="text-xs font-medium text-slate-500">/min</span>
            <span className="ml-2 rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-500">billed per minute</span>
          </p>
        </div>
      </div>
      {why && <p className="mt-3 rounded-lg bg-emerald-50 px-2.5 py-1.5 text-xs text-emerald-700"><b>Why matched:</b> {why}</p>}
      {canConsult && (
        <div className="mt-auto flex gap-2 pt-3">
          {busy ? (
            <Button size="sm" variant="outline" className="flex-1" onClick={() => toast(`We'll let you know when ${expert.name.split(" (")[0]} is online (demo).`, "info")}>
              <BellRing size={14} />Notify me · Busy
            </Button>
          ) : (
            <>
              {mode !== "call" && <Button size="sm" variant="chat" className="flex-1" onClick={() => go("chat")}><MessageCircle size={15} />Chat</Button>}
              {mode !== "chat" && <Button size="sm" variant="call" className="flex-1" onClick={() => go("call")}><Phone size={15} />Call</Button>}
            </>
          )}
        </div>
      )}
    </article>
  );
}
