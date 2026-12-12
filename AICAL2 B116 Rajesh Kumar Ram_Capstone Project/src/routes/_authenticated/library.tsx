import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQueryClient, useSuspenseQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { templatesQuery } from "@/lib/data";
import { PageHeader } from "@/components/StatusBadge";
import { ExportMenu } from "@/components/ExportMenu";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const NEW = "__new__";

export const Route = createFileRoute("/_authenticated/library")({
  loader: ({ context }) => context.queryClient.ensureQueryData(templatesQuery),
  head: () => ({ meta: [{ title: "Task library — AI Age Financial Close" }, { name: "description", content: "Task library for AI Age financial close" }, { property: "og:title", content: "Task library — AI Age" }, { property: "og:description", content: "Task library for AI Age financial close" }, { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary" }] }),
  component: Library,
});

function Library() {
  const qc = useQueryClient();
  const { data: templates } = useSuspenseQuery(templatesQuery);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("");
  const [picked, setPicked] = useState("");
  const add = useMutation({
    mutationFn: async () => {
      const { error } = await supabase.from("task_templates").insert({ title: title.trim(), category: (picked === NEW ? category.trim() : picked) || "General" });
      if (error) throw error;
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["templates"] }); setTitle(""); setCategory(""); setPicked(""); toast.success("Task added to library"); },
    onError: (e: Error) => toast.error(e.message),
  });
  const del = useMutation({
    mutationFn: async (id: string) => { const { error } = await supabase.from("task_templates").delete().eq("id", id); if (error) throw error; },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["templates"] }),
  });
  const groups = templates.reduce<Record<string, typeof templates>>((a, t) => ({ ...a, [t.category]: [...(a[t.category] ?? []), t] }), {});
  return (
    <div>
      <PageHeader title="Task library" subtitle="Standard financial close tasks for a listed entity — pick these when allocating">
        <ExportMenu spec={() => ({
          title: "Standard Task Library",
          subtitle: `${templates.length} standard financial close tasks`,
          stats: [{ label: "Standard tasks", value: templates.length }, { label: "Categories", value: Object.keys(groups).length }],
          tables: [{ title: "Close task library", head: ["Category", "Task"], rows: Object.keys(groups).sort().flatMap((c) => (groups[c] ?? []).map((t) => [c, t.title])) }],
        })} />
      </PageHeader>
      <form onSubmit={(e) => { e.preventDefault(); add.mutate(); }} className="mb-6 flex flex-wrap gap-3 rounded-lg border bg-card p-4">
        <Input required placeholder="New task, e.g. Cash flow statement preparation" className="min-w-64 flex-1" value={title} onChange={(e) => setTitle(e.target.value)} />
        <div className="w-56">
          <Select value={picked} onValueChange={setPicked}>
            <SelectTrigger aria-label="Category"><SelectValue placeholder="Choose category" /></SelectTrigger>
            <SelectContent>
              {Object.keys(groups).sort().map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
              <SelectItem value={NEW}>+ New category…</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {picked === NEW && <Input required placeholder="New category name" className="w-48" value={category} onChange={(e) => setCategory(e.target.value)} />}
        <Button type="submit"><Plus className="size-4" /> Add task</Button>
      </form>
      <div className="grid gap-4 md:grid-cols-2">
        {Object.entries(groups).map(([cat, items]) => (
          <div key={cat} className="rounded-lg border bg-card p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-accent-foreground">{cat}</p>
            <ul className="mt-2 divide-y">
              {items.map((t) => (
                <li key={t.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                  <span>{t.title}</span>
                  <button aria-label="Delete" className="text-muted-foreground hover:text-destructive" onClick={() => del.mutate(t.id)}><Trash2 className="size-4" /></button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}
