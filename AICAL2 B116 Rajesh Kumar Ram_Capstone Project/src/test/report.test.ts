import { describe, expect, it } from "vitest";
import { tasksToCsv } from "@/lib/report";
import type { Task } from "@/lib/data";

const base: Task = { id: "1", title: "Bank reconciliation", description: null, category: "Treasury", assignee_id: "e1", due_date: "2000-01-01", priority: "High", status: "Pending", notes: null, created_at: "", updated_at: "" } as Task;

describe("tasksToCsv", () => {
  it("lists assignee, due date, status and overdue", () => {
    const csv = tasksToCsv([base, { ...base, id: "2", assignee_id: null, status: "Completed", notes: 'said "done", ok' }], [{ id: "e1", full_name: "Asha", job_role: "Treasury Ops" }]);
    const lines = csv.split("\r\n");
    expect(lines[1]).toBe("Bank reconciliation,Treasury,Asha,Treasury Ops,2000-01-01,High,Pending,Yes,");
    expect(lines[2]).toBe('Bank reconciliation,Treasury,Unassigned,,2000-01-01,High,Completed,No,"said ""done"", ok"');
  });
});
