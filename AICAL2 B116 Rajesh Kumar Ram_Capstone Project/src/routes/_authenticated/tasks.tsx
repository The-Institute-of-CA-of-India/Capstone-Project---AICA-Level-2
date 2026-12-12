import { createFileRoute } from "@tanstack/react-router";
import { useSuspenseQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Download, Plus } from "lucide-react";
import { downloadCsv, tasksToCsv } from "@/lib/report";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { employeesQuery, meQuery, tasksQuery, STATUSES } from "@/lib/data";
import { PageHeader } from "@/components/StatusBadge";
import { TaskTable } from "@/components/TaskTable";
import { TaskDialog } from "@/components/TaskDialog";

export const Route = createFileRoute("/_authenticated/tasks")({
  loader: ({ context }) => Promise.all([context.queryClient.ensureQueryData(tasksQuery), context.queryClient.ensureQueryData(employeesQuery)]),
  head: () => ({ meta: [{ title: "Tasks — AI Age Financial Close" }, { name: "description", content: "Tasks for AI Age financial close" }, { property: "og:title", content: "Tasks — AI Age" }, { property: "og:description", content: "Tasks for AI Age financial close" }, { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary" }] }),
  component: TasksPage,
});

function TasksPage() {
  const { data: me } = useSuspenseQuery(meQuery);
  const { data: tasks } = useSuspenseQuery(tasksQuery);
  const { data: employees } = useSuspenseQuery(employeesQuery);
  const isAdmin = !!me?.isAdmin;
  const [status, setStatus] = useState("All");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const shown = tasks.filter((t) => (status === "All" || t.status === status) && t.title.toLowerCase().includes(q.toLowerCase()));
  return (
    <div>
      <PageHeader title={isAdmin ? "Task-wise view" : "My tasks"} subtitle="Click a task to update it">
        <Button variant="outline" onClick={() => downloadCsv(tasksToCsv(shown, employees), `financial-close-tasks-${new Date().toISOString().slice(0, 10)}.csv`)}><Download className="size-4" /> Download report</Button>
        {isAdmin && <Button onClick={() => setOpen(true)}><Plus className="size-4" /> Allocate task</Button>}
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs value={status} onValueChange={setStatus}>
          <TabsList>
            {["All", ...STATUSES].map((s) => <TabsTrigger key={s} value={s}>{s}</TabsTrigger>)}
          </TabsList>
        </Tabs>
        <Input placeholder="Search tasks" className="max-w-xs" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <TaskTable tasks={shown} employees={employees} isAdmin={isAdmin} />
      <TaskDialog open={open} onOpenChange={setOpen} isAdmin={isAdmin} />
    </div>
  );
}
