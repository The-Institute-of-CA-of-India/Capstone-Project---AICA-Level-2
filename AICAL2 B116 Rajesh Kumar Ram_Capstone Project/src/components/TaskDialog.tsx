import { useState } from "react";
import { useMutation, useQueryClient, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { employeesQuery, templatesQuery, PRIORITIES, STATUSES, suggestAssignee, type Task } from "@/lib/data";

type Props = { open: boolean; onOpenChange: (o: boolean) => void; task?: Task | null; isAdmin: boolean };

export function TaskDialog({ open, onOpenChange, task, isAdmin }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        {open && <TaskForm task={task ?? null} isAdmin={isAdmin} onDone={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function TaskForm({ task, isAdmin, onDone }: { task: Task | null; isAdmin: boolean; onDone: () => void }) {
  const qc = useQueryClient();
  const employees = useQuery({ ...employeesQuery, enabled: isAdmin });
  const templates = useQuery({ ...templatesQuery, enabled: isAdmin && !task });
  const [f, setF] = useState({
    title: task?.title ?? "",
    description: task?.description ?? "",
    category: task?.category ?? "General",
    assignee_id: task?.assignee_id ?? "",
    due_date: task?.due_date ?? "",
    priority: task?.priority ?? "Medium",
    status: task?.status ?? "Pending",
    notes: task?.notes ?? "",
  });
  const set = (k: keyof typeof f, v: string) => setF((p) => ({ ...p, [k]: v }));

  const save = useMutation({
    mutationFn: async () => {
      if (!isAdmin && task) {
        const { error } = await supabase.from("tasks").update({ status: f.status, notes: f.notes || null }).eq("id", task.id);
        if (error) throw error;
        return;
      }
      const row = {
        title: f.title.trim(),
        description: f.description || null,
        category: f.category || "General",
        assignee_id: f.assignee_id || null,
        due_date: f.due_date || null,
        priority: f.priority,
        status: f.status,
        notes: f.notes || null,
      };
      const { error } = task
        ? await supabase.from("tasks").update(row).eq("id", task.id)
        : await supabase.from("tasks").insert(row);
      if (error) throw error;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      toast.success("Task saved");
      onDone();
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const del = useMutation({
    mutationFn: async () => {
      const { error } = await supabase.from("tasks").delete().eq("id", task!.id);
      if (error) throw error;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      toast.success("Task deleted");
      onDone();
    },
  });

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
      className="space-y-4"
    >
      <DialogHeader>
        <DialogTitle className="font-serif text-2xl">{task ? (isAdmin ? "Edit task" : task.title) : "Allocate task"}</DialogTitle>
      </DialogHeader>
      {isAdmin ? (
        <>
          {!task && (templates.data?.length ?? 0) > 0 && (
            <div className="space-y-2">
              <Label>Pick from task library</Label>
              <Select
                onValueChange={(id) => {
                  const t = templates.data?.find((x) => x.id === id);
                  if (t) setF((p) => ({ ...p, title: t.title, category: t.category, assignee_id: suggestAssignee(t.category, employees.data ?? []) ?? p.assignee_id }));
                }}
              >
                <SelectTrigger><SelectValue placeholder="Choose a standard close task" /></SelectTrigger>
                <SelectContent>
                  {templates.data?.map((t) => (
                    <SelectItem key={t.id} value={t.id}>{t.title}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="t-title">Task title</Label>
            <Input id="t-title" required value={f.title} onChange={(e) => set("title", e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="t-cat">Category</Label>
              <Input id="t-cat" value={f.category} onChange={(e) => { const c = e.target.value; setF((p) => ({ ...p, category: c, assignee_id: suggestAssignee(c, employees.data ?? []) ?? p.assignee_id })); }} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="t-due">Due date</Label>
              <Input id="t-due" type="date" value={f.due_date} onChange={(e) => set("due_date", e.target.value)} />
            </div>
          </div>
          <div className="space-y-2">
            <Label>Assign to</Label>
            <Select value={f.assignee_id} onValueChange={(v) => set("assignee_id", v)}>
              <SelectTrigger><SelectValue placeholder="Select team member" /></SelectTrigger>
              <SelectContent>
                {employees.data?.map((e) => (
                  <SelectItem key={e.id} value={e.id}>{e.full_name} — {e.job_role}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label>Priority</Label>
              <Select value={f.priority} onValueChange={(v) => set("priority", v)}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>{PRIORITIES.map((p) => <SelectItem key={p} value={p}>{p}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <StatusSelect value={f.status} onChange={(v) => set("status", v)} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="t-desc">Description</Label>
            <Textarea id="t-desc" value={f.description} onChange={(e) => set("description", e.target.value)} />
          </div>
        </>
      ) : (
        <>
          {task?.description && <p className="text-sm text-muted-foreground">{task.description}</p>}
          <StatusSelect value={f.status} onChange={(v) => set("status", v)} />
        </>
      )}
      <div className="space-y-2">
        <Label htmlFor="t-notes">Notes / comments</Label>
        <Textarea id="t-notes" value={f.notes} onChange={(e) => set("notes", e.target.value)} />
      </div>
      <DialogFooter className="gap-2">
        {isAdmin && task && (
          <Button type="button" variant="destructive" onClick={() => del.mutate()}>Delete</Button>
        )}
        <Button type="submit" disabled={save.isPending}>Save</Button>
      </DialogFooter>
    </form>
  );
}

function StatusSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="space-y-2">
      <Label>Status</Label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger><SelectValue /></SelectTrigger>
        <SelectContent>{STATUSES.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
      </Select>
    </div>
  );
}
