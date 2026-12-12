import { createFileRoute } from "@tanstack/react-router";
import { useSuspenseQuery } from "@tanstack/react-query";
import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { employeesQuery, isOverdue, tasksQuery, PRIORITIES } from "@/lib/data";
import { PageHeader, Stat } from "@/components/StatusBadge";
import { ExportMenu } from "@/components/ExportMenu";

export const Route = createFileRoute("/_authenticated/analytics")({
  loader: ({ context }) => Promise.all([context.queryClient.ensureQueryData(tasksQuery), context.queryClient.ensureQueryData(employeesQuery)]),
  head: () => ({ meta: [{ title: "Analytics — AI Age Financial Close" }, { name: "description", content: "Analytics for AI Age financial close" }, { property: "og:title", content: "Analytics — AI Age" }, { property: "og:description", content: "Analytics for AI Age financial close" }, { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary" }] }),
  component: Analytics,
});

function Analytics() {
  const { data: tasks } = useSuspenseQuery(tasksQuery);
  const { data: employees } = useSuspenseQuery(employeesQuery);
  const byMember = employees.map((e) => {
    const mine = tasks.filter((t) => t.assignee_id === e.id);
    return {
      name: e.full_name,
      Pending: mine.filter((t) => t.status === "Pending").length,
      "In Progress": mine.filter((t) => t.status === "In Progress").length,
      Completed: mine.filter((t) => t.status === "Completed").length,
    };
  });
  const byRole = Object.values(
    employees.reduce<Record<string, { name: string; tasks: number }>>((a, e) => {
      const n = tasks.filter((t) => t.assignee_id === e.id).length;
      a[e.job_role] = { name: e.job_role, tasks: (a[e.job_role]?.tasks ?? 0) + n };
      return a;
    }, {}),
  );
  const byPriority = PRIORITIES.map((p) => ({ name: p, open: tasks.filter((t) => t.priority === p && t.status !== "Completed").length, done: tasks.filter((t) => t.priority === p && t.status === "Completed").length }));
  const done = tasks.filter((t) => t.status === "Completed");
  const onTime = done.filter((t) => !t.due_date || new Date(t.updated_at) <= new Date(t.due_date + "T23:59:59")).length;
  return (
    <div>
      <PageHeader title="Analytics" subtitle="Workload, throughput and risk across the close">
        <ExportMenu spec={() => ({
          title: "Close Analytics",
          subtitle: "Workload, throughput and risk",
          stats: [{ label: "Team members", value: employees.length }, { label: "Unassigned tasks", value: tasks.filter((t) => !t.assignee_id).length }, { label: "Overdue", value: tasks.filter(isOverdue).length }, { label: "On-time completion", value: done.length ? `${Math.round((onTime / done.length) * 100)}%` : "—" }],
          charts: [
            { title: "Workload by team member", labels: byMember.map((m) => m.name), series: (["Pending", "In Progress", "Completed"] as const).map((k) => ({ name: k, values: byMember.map((m) => m[k]) })) },
            { title: "Tasks by job role", labels: byRole.map((r) => r.name), series: [{ name: "Tasks", values: byRole.map((r) => r.tasks) }] },
            { title: "Priority: open vs completed", labels: byPriority.map((p) => p.name), series: [{ name: "Open", values: byPriority.map((p) => p.open) }, { name: "Completed", values: byPriority.map((p) => p.done) }] },
          ],
          tables: [],
        })} />
      </PageHeader>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Team members" value={employees.length} />
        <Stat label="Unassigned tasks" value={tasks.filter((t) => !t.assignee_id).length} />
        <Stat label="Overdue" value={tasks.filter(isOverdue).length} tone="text-destructive" />
        <Stat label="On-time completion" value={done.length ? `${Math.round((onTime / done.length) * 100)}%` : "—"} tone="text-success" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Chart title="Workload by team member">
          <BarChart data={byMember}>
            <XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
            <Bar dataKey="Pending" stackId="a" fill="var(--warning)" />
            <Bar dataKey="In Progress" stackId="a" fill="var(--chart-5)" />
            <Bar dataKey="Completed" stackId="a" fill="var(--success)" />
          </BarChart>
        </Chart>
        <Chart title="Tasks by job role">
          <BarChart data={byRole}>
            <XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} /><Tooltip />
            <Bar dataKey="tasks" fill="var(--chart-1)" radius={[4, 4, 0, 0]} />
          </BarChart>
        </Chart>
        <Chart title="Priority: open vs completed">
          <BarChart data={byPriority}>
            <XAxis dataKey="name" /><YAxis allowDecimals={false} /><Tooltip /><Legend />
            <Bar dataKey="open" fill="var(--chart-2)" />
            <Bar dataKey="done" fill="var(--chart-3)" />
          </BarChart>
        </Chart>
      </div>
    </div>
  );
}

function Chart({ title, children }: { title: string; children: React.ReactElement }) {
  return (
    <div className="rounded-lg border bg-card p-5">
      <h3 className="font-serif text-lg font-bold">{title}</h3>
      <div className="mt-3 h-72"><ResponsiveContainer>{children}</ResponsiveContainer></div>
    </div>
  );
}
