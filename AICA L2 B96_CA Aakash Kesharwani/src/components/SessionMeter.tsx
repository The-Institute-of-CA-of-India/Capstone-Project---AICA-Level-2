import { cn, formatINR, formatINRShort, formatMMSS } from "@/lib/utils";

/** Per-minute billing strip shown during chats and calls. */
export default function SessionMeter({ m, rate, dark }: {
  m: { elapsedSec: number; minutes: number; charged: number; remaining: number; minutesLeft: number; low: boolean; isLastMinute: boolean; nextChargeInSec: number };
  rate: number;
  dark?: boolean;
}) {
  const box = dark ? "bg-white/10 ring-1 ring-white/10" : "bg-slate-50 ring-1 ring-slate-200/70";
  const k = dark ? "text-white/60" : "text-slate-500";
  const v = dark ? "text-white" : "text-emerald-950";
  return (
    <div>
      <div className="grid grid-cols-3 gap-2 text-center">
        <div className={cn("rounded-xl p-2", box)}><p className={cn("text-[10px] font-semibold uppercase tracking-wide", k)}>Time</p><p className={cn("font-mono text-lg font-bold tabular-nums", v)} aria-label="Session timer">{formatMMSS(m.elapsedSec)}</p></div>
        <div className={cn("rounded-xl p-2", box)}><p className={cn("text-[10px] font-semibold uppercase tracking-wide", k)}>Minute {m.minutes} billed</p><p className={cn("text-lg font-bold", v)}>{formatINR(m.charged)}</p></div>
        <div className={cn("rounded-xl p-2", box)}><p className={cn("text-[10px] font-semibold uppercase tracking-wide", k)}>Wallet left</p><p className={cn("text-lg font-bold", v)}>{formatINR(m.remaining)}</p></div>
      </div>
      <p className={cn("mt-2 text-center text-[11px]", k)}>
        {formatINRShort(rate)}/min + GST · charged once per started minute ·{" "}
        {m.isLastMinute ? <b className="text-amber-500">last affordable minute — ends in {m.nextChargeInSec}s</b> : <>next minute starts in {m.nextChargeInSec}s</>}
      </p>
      {m.low && !m.isLastMinute && (
        <p role="alert" className="mt-2 rounded-xl bg-amber-100 px-3 py-2 text-center text-xs font-semibold text-amber-800">
          Low balance: about {m.minutesLeft} more minute{m.minutesLeft === 1 ? "" : "s"}. The session ends automatically when the wallet can't pay for the next minute.
        </p>
      )}
    </div>
  );
}
