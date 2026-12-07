import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/hooks/use-auth";
import { AppShell, Panel } from "@/components/AppShell";

export const Route = createFileRoute("/auth")({
  head: () => ({
    meta: [
      { title: "Sign in — TripRecon travel claims" },
      {
        name: "description",
        content:
          "Sign in to TripRecon to capture travel receipts, keep your trip ledger updated and export reimbursement claims as PDF.",
      },
      { property: "og:title", content: "Sign in — TripRecon travel claims" },
      {
        property: "og:description",
        content: "Capture receipts, track daily travel expenses and export a reimbursement claim PDF.",
      },
    ],
  }),
  component: AuthPage,
});

function AuthPage() {
  const { user, loading } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"signin" | "signup" | "forgot">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);


  useEffect(() => {
    if (!loading && user) navigate({ to: "/" });
  }, [loading, user, navigate]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();

    if (mode === "forgot") {
      if (!email.trim()) {
        toast.error("Enter the email you signed up with.");
        return;
      }
      setBusy(true);
      const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), {
        redirectTo: `${window.location.origin}/reset-password`,
      });
      setBusy(false);
      if (error) {
        toast.error(error.message);
        return;
      }
      setSent(true);
      toast.success("Reset link sent — check your inbox.");
      return;
    }

    if (!email.trim() || password.length < 6) {
      toast.error("Enter a valid email and a password of at least 6 characters.");
      return;
    }
    setBusy(true);
    const fn =
      mode === "signin"
        ? supabase.auth.signInWithPassword({ email: email.trim(), password })
        : supabase.auth.signUp({
            email: email.trim(),
            password,
            options: { emailRedirectTo: window.location.origin },
          });
    const { data, error } = await fn;
    setBusy(false);
    if (error) {
      toast.error(error.message);
      return;
    }
    if (mode === "signup" && !data.session) {
      toast.success("Account created — confirm your email, then sign in.");
      setMode("signin");
      return;
    }
    toast.success(mode === "signin" ? "Welcome back" : "Account created");
    navigate({ to: "/" });
  }

  const heading = mode === "signin" ? "Sign in" : mode === "signup" ? "Create account" : "Reset password";

  return (
    <AppShell>
      <div className="mx-auto max-w-md pt-10">
        <Panel>
          <div className="chk gloss-top mb-4 h-1.5 w-full rounded-full" />
          <h1 className="font-display text-2xl font-extrabold">{heading}</h1>
          <p className="mt-1 text-sm text-ink/55">
            {mode === "forgot"
              ? "We'll email you a link to set a new password."
              : "Your trips, receipts and claim PDFs stay private to your account."}
          </p>

          <form onSubmit={submit} className="mt-5 space-y-3">
            <input
              type="email"
              autoComplete="email"
              value={email}
              maxLength={255}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              className="w-full rounded-xl border border-input bg-card px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-ring"
            />
            {mode !== "forgot" && (
              <input
                type="password"
                autoComplete={mode === "signin" ? "current-password" : "new-password"}
                value={password}
                maxLength={72}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password"
                className="w-full rounded-xl border border-input bg-card px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-ring"
              />
            )}
            <button
              type="submit"
              disabled={busy}
              className="btn-shine w-full rounded-full px-5 py-3 text-sm font-bold text-primary-foreground shadow-xl shadow-accent/30 ring-2 ring-card/60 disabled:opacity-60"
            >
              {busy ? "Please wait…" : mode === "forgot" ? "Email me a reset link" : heading}
            </button>
          </form>

          {sent && mode === "forgot" && (
            <p className="mt-3 text-center text-xs text-mint">
              Link sent. It opens the “set a new password” page.
            </p>
          )}

          <div className="mt-4 flex flex-col items-center gap-2 text-xs font-semibold">
            {mode === "signin" && (
              <button onClick={() => { setMode("forgot"); setSent(false); }} className="text-ink/50">
                Forgot your password?
              </button>
            )}
            <button
              onClick={() => setMode(mode === "signin" ? "signup" : "signin")}
              className="text-brand"
            >
              {mode === "signin" ? "No account yet? Create one" : "Back to sign in"}
            </button>
          </div>
        </Panel>

      </div>
    </AppShell>
  );
}
