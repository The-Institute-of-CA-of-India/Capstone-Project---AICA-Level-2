import { isOverdue, type Employee, type Task } from "@/lib/data";

const cell = (v: string) => (/[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);

/** CSV of tasks with assignee name and role, due date, status and overdue flag. */
export function tasksToCsv(tasks: Task[], employees: Pick<Employee, "id" | "full_name" | "job_role">[]): string {
  const byId = new Map(employees.map((e) => [e.id, e]));
  const rows = [["Task", "Category", "Assigned to", "Job role", "Due date", "Priority", "Status", "Overdue", "Notes"]];
  for (const t of tasks) {
    const e = t.assignee_id ? byId.get(t.assignee_id) : undefined;
    rows.push([t.title, t.category, e?.full_name ?? "Unassigned", e?.job_role ?? "", t.due_date ?? "", t.priority, t.status, isOverdue(t) ? "Yes" : "No", t.notes ?? ""]);
  }
  return rows.map((r) => r.map(cell).join(",")).join("\r\n");
}

export function downloadCsv(csv: string, filename: string) {
  const url = URL.createObjectURL(new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
