import { createFileRoute, Link, Outlet, redirect, useNavigate } from "@tanstack/react-router";
import { useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { BarChart3, BookOpen, LayoutDashboard, ListChecks, LogOut, Users } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { meQuery } from "@/lib/data";

export const Route = createFileRoute("/_authenticated")({
  ssr: false,
  beforeLoad: async () => {
    const { data } = await supabase.auth.getUser();
    if (!data.user) throw redirect({ to: "/auth" });
  },
  loader: ({ context }) => context.queryClient.ensureQueryData(meQuery),
  component: Layout,
});

function Layout() {
  const { data: me } = useSuspenseQuery(meQuery);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const isAdmin = !!me?.isAdmin;
  const links = [
    { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, show: true },
    { to: "/tasks", label: isAdmin ? "Task-wise" : "My tasks", icon: ListChecks, show: true },
    { to: "/team", label: "Team members", icon: Users, show: isAdmin },
    { to: "/analytics", label: "Analytics", icon: BarChart3, show: isAdmin },
    { to: "/library", label: "Task library", icon: BookOpen, show: isAdmin },
  ] as const;

  async function signOut() {
    await qc.cancelQueries();
    qc.clear();
    await supabase.auth.signOut();
    navigate({ to: "/auth", replace: true });
  }

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col bg-sidebar text-sidebar-foreground">
        <div className="px-6 py-6 font-serif text-xl font-bold">
          AI Age<span className="text-sidebar-primary">.</span>
          <p className="font-sans text-[11px] font-normal uppercase tracking-[0.2em] text-sidebar-foreground/60">Financial close</p>
        </div>
        <nav className="flex-1 space-y-1 px-3">
          {links.filter((l) => l.show).map((l) => (
            <Link
              key={l.to}
              to={l.to}
              className="flex items-center gap-3 rounded-md px-3 py-2 text-sm text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              activeProps={{ className: "bg-sidebar-accent text-sidebar-primary" }}
            >
              <l.icon className="size-4" /> {l.label}
            </Link>
          ))}
        </nav>
        <div className="border-t border-sidebar-border p-4 text-xs">
          <p className="truncate font-medium">{me?.employee?.full_name ?? me?.email}</p>
          <p className="text-sidebar-foreground/60">{isAdmin ? "Admin" : me?.employee?.job_role ?? "Employee"}</p>
          <button onClick={signOut} className="mt-3 flex items-center gap-2 text-sidebar-foreground/70 hover:text-sidebar-primary">
            <LogOut className="size-3.5" /> Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-8">
        <Outlet />
      </main>
    </div>
  );
}
