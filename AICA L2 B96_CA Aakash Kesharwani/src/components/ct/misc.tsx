import type { ReactNode } from "react";
import { BadgeCheck, Sparkles, Star } from "lucide-react";
import { cn, initials } from "@/lib/utils";

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("skeleton h-4", className)} aria-hidden />;

export function EmptyState({ icon, title, hint, action }: { icon?: ReactNode; title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center gap-2 px-6 py-12 text-center">
      {icon}
      <p className="font-heading text-base font-bold text-emerald-900">{title}</p>
      {hint && <p className="max-w-sm text-sm text-slate-500">{hint}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function DemoAiChip({ source }: { source?: string | undefined }) {
  if (source !== "demo") return null;
  return <span className="chip-amber" title="Live AI unavailable — showing built-in demo output"><Sparkles size={12} /> Demo AI</span>;
}

export function VerifiedBadge({ size = 16 }: { size?: number }) {
  return <span title="Demo verification" className="inline-flex items-center text-sky-500" aria-label="Verified (demo verification)"><BadgeCheck size={size} fill="currentColor" stroke="white" /></span>;
}

// Deterministic, tasteful gradient per name (no photos of real people are used).
const GRADS = [
  ["oklch(0.55 0.17 276)", "oklch(0.35 0.13 280)"], ["oklch(0.72 0.15 60)", "oklch(0.56 0.16 40)"],
  ["oklch(0.62 0.13 170)", "oklch(0.42 0.1 190)"], ["oklch(0.6 0.18 330)", "oklch(0.42 0.15 300)"],
  ["oklch(0.62 0.15 240)", "oklch(0.42 0.13 255)"], ["oklch(0.6 0.16 20)", "oklch(0.45 0.15 10)"],
];
export function Avatar({ name, size = 40, online, ring }: { name: string; size?: number; online?: boolean | undefined; ring?: boolean }) {
  const clean = name.replace(/^(CA|CS|CMA|Adv\.|Ar\.|Er\.|Dr\.|Prof\.)\s+/, "").replace(/\s*\(Demo\)/, "");
  const h = [...name].reduce((a, c) => a + c.charCodeAt(0), 0) % GRADS.length;
  const [a, b] = GRADS[h]!;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} aria-hidden>
      <div style={{ fontSize: size * 0.36, background: `linear-gradient(135deg, ${a}, ${b})` }}
        className={cn("flex h-full w-full items-center justify-center rounded-full font-bold text-white", ring && "ring-[3px] ring-amber-300 ring-offset-2")}>{initials(clean)}</div>
      {online !== undefined && (
        <span className={cn("absolute bottom-0 right-0 rounded-full border-2 border-white", online ? "bg-green-500" : "bg-amber-500")}
          style={{ width: Math.max(10, size * 0.24), height: Math.max(10, size * 0.24) }} />
      )}
    </div>
  );
}

export function StatusPill({ status }: { status: "Online" | "Busy" }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-bold", status === "Online" ? "bg-green-50 text-green-700" : "bg-amber-50 text-amber-700")}>
      <span className={cn("h-1.5 w-1.5 rounded-full", status === "Online" ? "bg-green-500" : "bg-amber-500")} />{status === "Online" ? "Online" : "Busy"}
    </span>
  );
}

export function Stars({ value, size = 13, className }: { value: number; size?: number; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-0.5", className)} aria-label={`${value.toFixed(1)} out of 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Star key={i} size={size} className={i <= Math.round(value) ? "fill-amber-400 text-amber-400" : "fill-slate-200 text-slate-200"} />
      ))}
    </span>
  );
}

export function AiDisclaimer({ text = "AI-generated, for guidance only — not a professional opinion." }: { text?: string }) {
  return <p className="text-xs text-slate-500">{text}</p>;
}

export function DemoNote({ children }: { children: ReactNode }) {
  return <p className="rounded-xl border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-800">{children}</p>;
}

export function Logo({ light }: { light?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span className="relative flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-amber-300 to-amber-500 text-sm font-black text-emerald-950 shadow-sm">
        iE<span className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full bg-green-500 ring-2 ring-white" />
      </span>
      <span className={cn("font-heading text-lg font-extrabold tracking-tight", light ? "text-white" : "text-emerald-900")}>
        Indian<span className="text-amber-500">Expert</span><span className={cn("text-sm font-semibold", light ? "text-white/60" : "text-slate-400")}>.com</span>
      </span>
    </span>
  );
}

export function PageHeader({ eyebrow, title, sub, right }: { eyebrow?: string; title: string; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1 className="font-heading text-2xl font-extrabold text-emerald-950 md:text-3xl">{title}</h1>
        {sub && <p className="mt-1 text-sm text-slate-500">{sub}</p>}
      </div>
      {right}
    </div>
  );
}
