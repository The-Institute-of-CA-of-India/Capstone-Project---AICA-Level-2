"use client";
import clsx from "clsx";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Loader2 } from "lucide-react";

export function Button({
  variant = "primary", size = "md", loading, className, children, ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "outline"; size?: "sm" | "md" | "lg"; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || loading}
      className={clsx(
        "inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition active:scale-[.98] disabled:opacity-50 disabled:active:scale-100",
        size === "sm" && "h-9 px-3 text-sm",
        size === "md" && "h-11 px-4 text-sm",
        size === "lg" && "h-14 px-5 text-base w-full",
        variant === "primary" && "bg-brand-600 text-white hover:bg-brand-700 shadow-sm",
        variant === "outline" && "border border-slate-200 bg-white text-slate-800 hover:bg-slate-50",
        variant === "ghost" && "text-slate-600 hover:bg-slate-100",
        variant === "danger" && "bg-red-600 text-white hover:bg-red-700",
        className,
      )}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  );
}

export const Card = ({ className, children }: { className?: string; children: ReactNode }) => (
  <div className={clsx("rounded-2xl bg-white shadow-card ring-1 ring-slate-900/5", className)}>{children}</div>
);

export const Badge = ({ tone = "slate", children }: { tone?: "slate" | "green" | "amber" | "red" | "blue"; children: ReactNode }) => (
  <span className={clsx(
    "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold",
    tone === "slate" && "bg-slate-100 text-slate-700",
    tone === "green" && "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/20",
    tone === "amber" && "bg-amber-50 text-amber-700 ring-1 ring-amber-600/20",
    tone === "red" && "bg-red-50 text-red-700 ring-1 ring-red-600/20",
    tone === "blue" && "bg-sky-50 text-sky-700 ring-1 ring-sky-600/20",
  )}>{children}</span>
);

export const Input = (p: React.InputHTMLAttributes<HTMLInputElement>) => (
  <input {...p} className={clsx("h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100", p.className)} />
);

export const Select = (p: React.SelectHTMLAttributes<HTMLSelectElement>) => (
  <select {...p} className={clsx("h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-brand-500", p.className)} />
);

export const FullScreenLoader = ({ label }: { label?: string }) => (
  <div className="grid min-h-dvh place-items-center text-slate-500">
    <div className="flex items-center gap-2"><Loader2 className="h-5 w-5 animate-spin" />{label}</div>
  </div>
);
