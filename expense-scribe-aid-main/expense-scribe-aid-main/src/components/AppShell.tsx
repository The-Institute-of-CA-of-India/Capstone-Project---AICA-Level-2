import type { ReactNode } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { supabase } from "@/integrations/supabase/client";
import { initials, useAuth } from "@/hooks/use-auth";

export function AppShell({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="relative min-h-screen w-full overflow-hidden bg-paper text-ink">
      <div className="pointer-events-none absolute -top-24 -left-24 size-80 rounded-full bg-accent/25 blur-3xl floaty" />
      <div className="pointer-events-none absolute top-40 -right-20 size-96 rounded-full bg-brand/20 blur-3xl floaty" />
      <div className="pointer-events-none absolute bottom-0 left-1/3 size-72 rounded-full bg-mint/20 blur-3xl" />

      <header className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <Link to="/" className="flex items-center gap-3">
          <div className="chk grid size-11 place-items-center rounded-xl font-display text-sm font-extrabold text-primary-foreground shadow-lg">
            TR
          </div>
          <div>
            <div className="font-display text-lg leading-none font-extrabold tracking-wide">TripRecon</div>
            <div className="mt-0.5 text-[11px] text-ink/50">Auto-capture expense ledger</div>
          </div>
        </Link>

        <div className="flex items-center gap-3">
          {user ? (
            <>
              <Link
                to="/settings"
                className="rounded-full bg-card/70 px-3 py-1.5 text-[11px] font-semibold text-ink/60"
              >
                Settings
              </Link>
              <button
                onClick={async () => {
                  await supabase.auth.signOut();
                  navigate({ to: "/auth" });
                }}
                className="hidden rounded-full bg-card/70 px-3 py-1.5 text-[11px] font-semibold text-ink/60 sm:block"
              >
                Sign out
              </button>
              <div className="chk grid size-9 place-items-center rounded-full text-xs font-bold text-primary-foreground">
                {initials(user.email)}
              </div>
            </>
          ) : (
            <Link
              to="/auth"
              className="chk rounded-full px-4 py-2 text-xs font-bold text-primary-foreground shadow-lg"
            >
              Sign in
            </Link>
          )}
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-6xl px-6 pb-16">{children}</main>
    </div>
  );
}

export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-2xl border border-border bg-card/70 p-5 shadow-sm ${className}`}>{children}</div>
  );
}
