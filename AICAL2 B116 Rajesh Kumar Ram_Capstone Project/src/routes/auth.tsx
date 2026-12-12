import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export const Route = createFileRoute("/auth")({
  component: AuthPage,
  head: () => ({
    meta: [
      { title: "Sign in — AI Age Financial Close" },
      { name: "description", content: "Sign in to AI Age financial close task management" },
      { property: "og:title", content: "Sign in — AI Age Financial Close" },
      { property: "og:description", content: "Sign in to AI Age financial close task management" },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
});

function AuthPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const { data, error } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    if (error || !data.user) {
      setBusy(false);
      toast.error("Incorrect email or password");
      return;
    }
    await supabase.from("auth_events").insert({ user_id: data.user.id, email: email.trim().toLowerCase(), event: "sign_in" });
    navigate({ to: "/dashboard", replace: true });
  }

  async function signUp(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const { data, error } = await supabase.auth.signUp({
      email: email.trim(),
      password,
      options: { emailRedirectTo: window.location.origin },
    });
    setBusy(false);
    if (error) {
      toast.error(
        /admin|database error/i.test(error.message)
          ? "This email has not been added by the admin. Ask your admin to add you first."
          : error.message,
      );
      return;
    }
    if (data.session) navigate({ to: "/dashboard", replace: true });
    else toast.success("Account created. Please sign in.");
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-sidebar p-12 text-sidebar-foreground lg:flex">
        <div className="font-serif text-2xl font-bold">
          AI Age<span className="text-sidebar-primary">.</span>
        </div>
        <div>
          <p className="text-sm uppercase tracking-[0.2em] text-sidebar-primary">Financial Close</p>
          <h1 className="mt-4 font-serif text-5xl leading-tight font-bold">
            Close the books on time, every period.
          </h1>
          <p className="mt-4 max-w-md text-sidebar-foreground/70">
            Allocate reconciliations, accruals and reporting tasks across the finance team and track every step to sign-off.
          </p>
        </div>
        <p className="text-xs text-sidebar-foreground/50">AI Age Limited · Listed entity</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <h2 className="font-serif text-3xl font-bold">Welcome</h2>
          <p className="mt-1 text-sm text-muted-foreground">Use the email your admin registered for you.</p>
          <Tabs defaultValue="signin" className="mt-6">
            <TabsList className="grid w-full grid-cols-2">
              <TabsTrigger value="signin">Sign in</TabsTrigger>
              <TabsTrigger value="signup">Sign up</TabsTrigger>
            </TabsList>
            {(["signin", "signup"] as const).map((mode) => (
              <TabsContent key={mode} value={mode}>
                <form onSubmit={mode === "signin" ? signIn : signUp} className="mt-4 space-y-4">
                  <div className="space-y-2">
                    <Label htmlFor={`${mode}-email`}>Email</Label>
                    <Input id={`${mode}-email`} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor={`${mode}-password`}>Password</Label>
                    <Input id={`${mode}-password`} type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
                  </div>
                  <Button type="submit" className="w-full" disabled={busy}>
                    {mode === "signin" ? "Sign in" : "Create account"}
                  </Button>
                  {mode === "signup" && (
                    <p className="text-xs text-muted-foreground">
                      The first person to sign up becomes the admin. Everyone else must be added by the admin first.
                    </p>
                  )}
                </form>
              </TabsContent>
            ))}
          </Tabs>
        </div>
      </div>
    </div>
  );
}
