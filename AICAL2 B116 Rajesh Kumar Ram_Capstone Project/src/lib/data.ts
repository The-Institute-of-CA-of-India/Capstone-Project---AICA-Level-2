import { queryOptions } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";

export const JOB_ROLES = [
  "Chief Financial Officer",
  "Financial Controller",
  "Finance Manager",
  "Manager",
  "General Accountant",
  "Cost Accountant",
  "Treasury Ops",
  "Tax Specialist",
  "Accounts Payable Executive",
  "Accounts Receivable Executive",
  "Internal Auditor",
  "Company Secretary",
];
export const STATUSES = ["Pending", "In Progress", "Completed"] as const;
export const PRIORITIES = ["Low", "Medium", "High", "Critical"] as const;

export type Employee = { id: string; full_name: string; email: string; job_role: string; user_id: string | null; created_at: string };
export type Task = {
  id: string; title: string; description: string | null; category: string; assignee_id: string | null;
  due_date: string | null; priority: string; status: string; notes: string | null; created_at: string; updated_at: string;
};
export type Template = { id: string; title: string; category: string };

export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: async () => {
    const { data: u } = await supabase.auth.getUser();
    const user = u.user;
    if (!user) return null;
    const { data: roles } = await supabase.from("user_roles").select("role").eq("user_id", user.id);
    const isAdmin = (roles ?? []).some((r) => r.role === "admin");
    const { data: emp } = await supabase.from("employees").select("*").eq("user_id", user.id).maybeSingle();
    return { id: user.id, email: user.email ?? "", isAdmin, employee: emp as Employee | null };
  },
});

export const employeesQuery = queryOptions({
  queryKey: ["employees"],
  queryFn: async () => {
    const { data, error } = await supabase.from("employees").select("*").order("full_name");
    if (error) throw error;
    return data as Employee[];
  },
});

export const tasksQuery = queryOptions({
  queryKey: ["tasks"],
  queryFn: async () => {
    const { data, error } = await supabase.from("tasks").select("*").order("due_date", { ascending: true, nullsFirst: false });
    if (error) throw error;
    return data as Task[];
  },
});

export const templatesQuery = queryOptions({
  queryKey: ["templates"],
  queryFn: async () => {
    const { data, error } = await supabase.from("task_templates").select("*").order("category");
    if (error) throw error;
    return data as Template[];
  },
});

export const authEventsQuery = queryOptions({
  queryKey: ["auth_events"],
  queryFn: async () => {
    const { data, error } = await supabase.from("auth_events").select("*").order("created_at", { ascending: false }).limit(50);
    if (error) throw error;
    return data;
  },
});

export function isOverdue(t: Task) {
  return t.status !== "Completed" && !!t.due_date && new Date(t.due_date) < new Date(new Date().toDateString());
}

/** Which job roles normally own each close-task category, in order of preference. */
export const CATEGORY_ROLES: Record<string, string[]> = {
  Treasury: ["Treasury Ops", "Finance Manager", "Financial Controller"],
  Payables: ["Accounts Payable Executive", "General Accountant"],
  Receivables: ["Accounts Receivable Executive", "General Accountant"],
  "Fixed Assets": ["General Accountant", "Finance Manager"],
  Costing: ["Cost Accountant", "Finance Manager"],
  Consolidation: ["Financial Controller", "Finance Manager", "Manager"],
  "General Ledger": ["General Accountant", "Financial Controller"],
  Payroll: ["General Accountant", "Finance Manager"],
  Tax: ["Tax Specialist", "Finance Manager"],
  Revenue: ["Financial Controller", "General Accountant"],
  Reporting: ["Financial Controller", "Chief Financial Officer", "Company Secretary", "Manager"],
};

/** Suggest an employee for a category: first preferred role that has someone. */
export function suggestAssignee(category: string, employees: Pick<Employee, "id" | "job_role">[]): string | null {
  for (const role of CATEGORY_ROLES[category] ?? []) {
    const e = employees.find((x) => x.job_role === role);
    if (e) return e.id;
  }
  return null;
}
