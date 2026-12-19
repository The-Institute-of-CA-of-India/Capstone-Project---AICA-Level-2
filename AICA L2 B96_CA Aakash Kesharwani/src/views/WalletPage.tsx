import { useState } from "react";
import { ArrowDownLeft, ArrowUpRight, Plus, Receipt, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ct/button";
import { EmptyState } from "@/components/ct/misc";
import { useToast } from "@/components/ct/toast";
import { RECHARGE_AMOUNTS } from "@/config";
import { useAuth } from "@/lib/auth";
import { addTxn, getTxns } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";
import { cn, formatINR } from "@/lib/utils";

export default function WalletPage() {
  const { user, balance } = useAuth();
  const toast = useToast();
  useStoreVersion();
  const [pick, setPick] = useState<number>(500);
  const [custom, setCustom] = useState("");
  if (!user) return null;
  const txns = getTxns(user.id);
  const amount = custom ? Math.floor(Number(custom)) : pick;
  const valid = Number.isFinite(amount) && amount >= 1 && amount <= 1_000_000;
  const add = () => {
    if (!valid) return toast("Enter an amount between ₹1 and ₹10,00,000.", "error");
    addTxn(user.id, "credit", amount, "Wallet recharge (demo money)");
    toast(`₹${amount.toLocaleString("en-IN")} demo money added.`);
    setCustom("");
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <section className="hero-bg relative overflow-hidden rounded-3xl p-6 text-white shadow-xl shadow-emerald-950/20">
        <div className="pointer-events-none absolute -right-10 -top-10 h-48 w-48 rounded-full bg-amber-400/25 blur-3xl" />
        <p className="relative text-xs font-semibold uppercase tracking-[0.18em] text-amber-200">Available balance · demo money</p>
        <p className="relative mt-1 font-heading text-4xl font-extrabold">{formatINR(balance)}</p>
        <p className="relative mt-2 flex items-center gap-1.5 text-xs text-white/60"><ShieldCheck size={13} />Prototype wallet — no real payment gateway, nothing here is real money.</p>
      </section>

      <section className="card p-5">
        <h2 className="font-heading text-lg font-extrabold text-emerald-950">Add money</h2>
        <div className="mt-3 grid grid-cols-4 gap-2">
          {RECHARGE_AMOUNTS.map((n) => (
            <button key={n} onClick={() => { setPick(n); setCustom(""); }} aria-pressed={!custom && pick === n}
              className={cn("rounded-2xl border py-3 text-sm font-bold transition", !custom && pick === n ? "border-amber-400 bg-amber-50 text-emerald-950 ring-4 ring-amber-100" : "border-slate-200 text-slate-700 hover:border-amber-300")}>
              ₹{n.toLocaleString("en-IN")}
            </button>
          ))}
        </div>
        <div className="mt-3 flex gap-2">
          <div className="relative flex-1">
            <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-sm font-bold text-slate-400">₹</span>
            <input className="input pl-8" inputMode="numeric" value={custom} onChange={(e) => setCustom(e.target.value.replace(/[^\d]/g, ""))} placeholder="Any other amount" aria-label="Custom amount" />
          </div>
          <Button variant="accent" onClick={add} disabled={!valid}><Plus size={16} />Add ₹{valid ? amount.toLocaleString("en-IN") : "—"}</Button>
        </div>
      </section>

      <section>
        <h2 className="mb-2 font-heading text-lg font-extrabold text-emerald-950">Transactions</h2>
        {txns.length === 0 ? <EmptyState icon={<Receipt className="text-emerald-300" size={32} />} title="No transactions yet" /> : (
          <ul className="card divide-y divide-slate-100">{txns.map((t) => (
            <li key={t.id} className="flex items-center gap-3 p-4">
              <span className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-xl", t.type === "credit" ? "bg-green-50 text-green-700" : "bg-amber-50 text-amber-700")}>{t.type === "credit" ? <ArrowDownLeft size={16} /> : <ArrowUpRight size={16} />}</span>
              <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold">{t.label}</p><p className="text-xs text-slate-500">{new Date(t.createdAt).toLocaleString("en-IN")} · {t.type === "gst" ? "GST" : t.type === "debit" ? "Session debit" : "Credit"}</p></div>
              <div className="text-right"><p className={cn("text-sm font-bold", t.type === "credit" ? "text-green-700" : "text-emerald-950")}>{t.type === "credit" ? "+" : "−"}{formatINR(t.amount)}</p><p className="text-xs text-slate-400">Bal {formatINR(t.balanceAfter)}</p></div>
            </li>))}</ul>)}
      </section>
    </div>
  );
}
