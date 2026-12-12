import { createFileRoute } from "@tanstack/react-router";
import { useSuspenseQuery } from "@tanstack/react-query";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { employeesQuery, isOverdue, meQuery, tasksQuery } from "@/lib/data";
import { PageHeader, Stat } from "@/components/StatusBadge";
import { ExportMenu } from "@/components/ExportMenu";
import { TaskTable } from "@/components/TaskTable";

export const Route = createFileRoute("/_authenticated/dashboard")({
  loader: ({ context }) => Promise.all([context.queryClient.ensureQueryData(tasksQuery), context.queryClient.ensureQueryData(employeesQuery)]),
  head: () => ({ meta: [{ title: "Dashboard — AI Age Financial Close" }, { name: "description", content: "Dashboard for AI Age financial close" }, { property: "og:title", content: "Dashboard — AI Age" }, { property: "og:description", content: "Dashboard for AI Age financial close" }, { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary" }] }),
  component: Dashboard,
});

const COLORS = ["var(--warning)", "var(--chart-5)", "var(--success)"];

function Dashboard() {
  const { data: me } = useSuspenseQuery(meQuery);
  const { data: tasks } = useSuspenseQuery(tasksQuery);
  const { data: employees } = useSuspenseQuery(employeesQuery);
  const isAdmin = !!me?.isAdmin;
  const count = (s: string) => tasks.filter((t) => t.status === s).length;
  const done = count("Completed");
  const pct = tasks.length ? Math.round((done / tasks.length) * 100) : 0;
  const statusData = ["Pending", "In Progress", "Completed"].map((s) => ({ name: s, value: count(s) }));
  const byCat = Object.entries(tasks.reduce<Record<string, number>>((a, t) => ({ ...a, [t.category]: (a[t.category] ?? 0) + 1 }), {})).map(([name, value]) => ({ name, value }));
  const open = tasks.filter((t) => t.status !== "Completed");

  return (
    <div>
      <PageHeader
        title={isAdmin ? "Close dashboard" : `Hello, ${me?.employee?.full_name ?? "there"}`}
        subtitle={isAdmin ? "Month-end close progress across the finance team" : "Your allocated close tasks"}
      >
        <ExportMenu spec={() => {
          const nameOf = (id: string | null) => employees.find((e) => e.id === id)?.full_name ?? "Unassigned";
          return {
            title: "Close Dashboard",
            subtitle: "Month-end close progress",
            stats: [{ label: "Total tasks", value: tasks.length }, { label: "Pending", value: count("Pending") }, { label: "In progress", value: count("In Progress") }, { label: "Overdue", value: tasks.filter(isOverdue).length }, { label: "Close progress", value: `${pct}%` }],
            charts: [
              { title: "Status mix", labels: statusData.map((d) => d.name), series: [{ name: "Tasks", values: statusData.map((d) => d.value) }] },
              { title: "Tasks by category", labels: byCat.map((d) => d.name), series: [{ name: "Tasks", values: byCat.map((d) => d.value) }] },
            ],
            tables: [{ title: "Open tasks", head: ["Task", "Category", "Assigned to", "Due date", "Priority", "Status"], rows: open.map((t) => [t.title, t.category, nameOf(t.assignee_id), t.due_date ?? "", t.priority, isOverdue(t) ? `${t.status} (overdue)` : t.status]) }],
          };
        }} />
      </PageHeader>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat label="Total tasks" value={tasks.length} />
        <Stat label="Pending" value={count("Pending")} />
        <Stat label="In progress" value={count("In Progress")} />
        <Stat label="Overdue" value={tasks.filter(isOverdue).length} tone="text-destructive" />
        <Stat label="Close progress" value={`${pct}%`} tone="text-success" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border bg-card p-5">
          <h3 className="font-serif text-lg font-bold">Status mix</h3>
          <div className="h-64">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={statusData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={2}>
                  {statusData.map((_, i) => <Cell key={i} fill={COLORS[i]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex justify-center gap-4 text-xs">
            {statusData.map((s, i) => <span key={s.name} className="flex items-center gap-1"><span className="size-2 rounded-full" style={{ background: COLORS[i] }} />{s.name} ({s.value})</span>)}
          </div>
        </div>
        <div className="rounded-lg border bg-card p-5">
          <h3 className="font-serif text-lg font-bold">Tasks by category</h3>
          <div className="h-72">
            <ResponsiveContainer>
              <BarChart data={byCat} layout="vertical" margin={{ left: 20 }}>
                <XAxis type="number" allowDecimals={false} />
                <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="value" fill="var(--chart-1)" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
      <h3 className="mt-8 mb-3 font-serif text-xl font-bold">{isAdmin ? "Open tasks" : "My pending tasks"}</h3>
      <TaskTable tasks={open} employees={employees} isAdmin={isAdmin} />
    </div>
  );
}
