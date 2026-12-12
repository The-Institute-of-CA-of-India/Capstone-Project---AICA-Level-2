import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { useState } from "react";
import { format } from "date-fns";
import { Trash2, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { authEventsQuery, employeesQuery, isOverdue, tasksQuery, JOB_ROLES } from "@/lib/data";
import { PageHeader } from "@/components/StatusBadge";
import { TaskTable } from "@/components/TaskTable";

export const Route = createFileRoute("/_authenticated/team")({
  loader: ({ context }) => Promise.all([context.queryClient.ensureQueryData(tasksQuery), context.queryClient.ensureQueryData(employeesQuery), context.queryClient.ensureQueryData(authEventsQuery)]),
  head: () => ({ meta: [{ title: "Team members — AI Age Financial Close" }, { name: "description", content: "Team members for AI Age financial close" }, { property: "og:title", content: "Team members — AI Age" }, { property: "og:description", content: "Team members for AI Age financial close" }, { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary" }] }),
  component: Team,
});

function Team() {
  const qc = useQueryClient();
  const { data: tasks } = useSuspenseQuery(tasksQuery);
  const { data: employees } = useSuspenseQuery(employeesQuery);
  const { data: events } = useSuspenseQuery(authEventsQuery);
  const [f, setF] = useState({ full_name: "", email: "", job_role: "" });
  const [selected, setSelected] = useState<string | null>(null);

  const add = useMutation({
    mutationFn: async () => {
      if (!f.job_role) throw new Error("Choose a role");
      const { error } = await supabase.from("employees").insert(f);
      if (error) throw new Error(error.code === "23505" ? "That email is already added" : error.message);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["employees"] });
      setF({ full_name: "", email: "", job_role: "" });
      toast.success("Employee added — they can now sign up with this email");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const remove = useMutation({
    mutationFn: async (id: string) => {
      const { error } = await supabase.from("employees").delete().eq("id", id);
      if (error) throw error;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["employees"] }),
  });

  const sel = employees.find((e) => e.id === selected);

  return (
    <div>
      <PageHeader title="Team members" subtitle="Add employees and track each person's close tasks" />
      <form
        onSubmit={(e) => { e.preventDefault(); add.mutate(); }}
        className="mb-8 grid items-end gap-3 rounded-lg border bg-card p-5 md:grid-cols-[1fr_1fr_1fr_auto]"
      >
        <div className="space-y-2"><Label htmlFor="e-name">Full name</Label><Input id="e-name" required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></div>
        <div className="space-y-2"><Label htmlFor="e-email">Email</Label><Input id="e-email" type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
        <div className="space-y-2">
          <Label>Role</Label>
          <Select value={f.job_role} onValueChange={(v) => setF({ ...f, job_role: v })}>
            <SelectTrigger><SelectValue placeholder="Select role" /></SelectTrigger>
            <SelectContent>{JOB_ROLES.map((r) => <SelectItem key={r} value={r}>{r}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <Button type="submit" disabled={add.isPending}><UserPlus className="size-4" /> Add employee</Button>
      </form>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {employees.length === 0 && <p className="text-muted-foreground">No employees yet. Add your first team member above.</p>}
        {employees.map((e) => {
          const mine = tasks.filter((t) => t.assignee_id === e.id);
          const done = mine.filter((t) => t.status === "Completed").length;
          const pct = mine.length ? Math.round((done / mine.length) * 100) : 0;
          return (
            <div key={e.id} className={`rounded-lg border bg-card p-5 transition-shadow hover:shadow-md ${selected === e.id ? "ring-2 ring-accent" : ""}`}>
              <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-2">
                <button className="min-w-0 text-left" onClick={() => setSelected(selected === e.id ? null : e.id)}>
                  <p className="truncate font-serif text-lg font-bold">{e.full_name}</p>
                  <p className="truncate text-xs text-muted-foreground">{e.job_role} · {e.email}</p>
                </button>
                <button aria-label="Remove employee" className="text-muted-foreground hover:text-destructive" onClick={() => confirm(`Remove ${e.full_name}?`) && remove.mutate(e.id)}>
                  <Trash2 className="size-4" />
                </button>
              </div>
              <div className="mt-4 flex justify-between text-xs text-muted-foreground">
                <span>{done}/{mine.length} completed</span>
                <span>{mine.filter(isOverdue).length} overdue</span>
              </div>
              <Progress value={pct} className="mt-2" />
              <p className="mt-3 text-xs">{e.user_id ? "✓ Account active" : "Awaiting sign-up"}</p>
            </div>
          );
        })}
      </div>

      {sel && (
        <div className="mt-8">
          <h3 className="mb-3 font-serif text-xl font-bold">Tasks for {sel.full_name}</h3>
          <TaskTable tasks={tasks.filter((t) => t.assignee_id === sel.id)} employees={employees} isAdmin />
        </div>
      )}

      <h3 className="mt-10 mb-3 font-serif text-xl font-bold">Sign-in & sign-up log</h3>
      <div className="rounded-lg border bg-card divide-y text-sm">
        {events.length === 0 && <p className="p-4 text-muted-foreground">No activity yet.</p>}
        {events.map((ev) => (
          <div key={ev.id} className="flex justify-between gap-4 px-4 py-2">
            <span className="truncate">{ev.email}</span>
            <span className="text-muted-foreground">{ev.event === "sign_up" ? "Signed up" : "Signed in"} · {format(new Date(ev.created_at), "dd MMM yyyy, HH:mm")}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
