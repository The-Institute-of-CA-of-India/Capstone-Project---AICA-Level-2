import { useState } from "react";
import { format } from "date-fns";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Pill } from "@/components/StatusBadge";
import { TaskDialog } from "@/components/TaskDialog";
import { isOverdue, type Employee, type Task } from "@/lib/data";

export function TaskTable({ tasks, employees, isAdmin }: { tasks: Task[]; employees: Employee[]; isAdmin: boolean }) {
  const [edit, setEdit] = useState<Task | null>(null);
  const name = (id: string | null) => employees.find((e) => e.id === id)?.full_name ?? "Unassigned";
  return (
    <div className="rounded-lg border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Task</TableHead>
            <TableHead>Category</TableHead>
            {isAdmin && <TableHead>Assigned to</TableHead>}
            <TableHead>Due</TableHead>
            <TableHead>Priority</TableHead>
            <TableHead>Status</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {tasks.length === 0 && (
            <TableRow><TableCell colSpan={6} className="py-10 text-center text-muted-foreground">No tasks here.</TableCell></TableRow>
          )}
          {tasks.map((t) => (
            <TableRow key={t.id} className="cursor-pointer" onClick={() => setEdit(t)}>
              <TableCell className="font-medium">{t.title}</TableCell>
              <TableCell className="text-muted-foreground">{t.category}</TableCell>
              {isAdmin && <TableCell>{name(t.assignee_id)}</TableCell>}
              <TableCell>{t.due_date ? format(new Date(t.due_date), "dd MMM yyyy") : "—"}</TableCell>
              <TableCell><Pill value={t.priority} /></TableCell>
              <TableCell className="space-x-1"><Pill value={t.status} />{isOverdue(t) && <Pill value="Overdue" />}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <TaskDialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} task={edit} isAdmin={isAdmin} />
    </div>
  );
}
