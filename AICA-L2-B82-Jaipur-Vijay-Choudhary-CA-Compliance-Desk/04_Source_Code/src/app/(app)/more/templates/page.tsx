import type { Metadata } from "next";
import { ActionForm, Select } from "@/components/action-form";
import { Page } from "@/components/page";
import { requireOwner } from "@/lib/auth";
import { loadRules } from "@/lib/data";
import { fillTemplate, PLACEHOLDERS, type TemplateKind } from "@/lib/messaging/templates";
import { createClient } from "@/lib/supabase/server";
import { addTemplate, saveTemplate } from "./actions";

export const metadata: Metadata = { title: "Message templates" };

const SAMPLE = {
  name: "Sample Name",
  firm: "Example Traders",
  compliance: "GSTR-1",
  period: "Nov 2026",
  due_date: "11 Dec 2026",
  amount: "1,500",
};

function preview(body: string) {
  try {
    return fillTemplate(body, SAMPLE);
  } catch (error) {
    return error instanceof Error ? error.message : "Template error";
  }
}

export default async function TemplatesPage() {
  await requireOwner();
  const db = await createClient();
  const [{ compliances }, templates] = await Promise.all([
    loadRules(),
    db.from("templates").select("id, key, kind, name, body").order("kind").order("name"),
  ]);
  if (templates.error) throw new Error(templates.error.message);
  const without = compliances.filter((c) => c.active && !templates.data.some((t) => t.key === c.code));

  return (
    <Page title="Message templates">
      <p className="text-sm text-slate-600">
        Words in {"{braces}"} are filled in when sending. A compliance without its own template uses &quot;Any
        other compliance&quot;.
      </p>
      {templates.data.map((t) => (
        <details key={t.id} className="card">
          <summary className="min-h-8 cursor-pointer font-semibold">{t.name}</summary>
          <div className="mt-3 space-y-3">
            <ActionForm action={saveTemplate} submit="Save template">
              <input type="hidden" name="id" value={t.id} />
              <label className="block">
                <span className="mb-1 block text-sm text-slate-600">
                  You can use: {PLACEHOLDERS[t.kind as TemplateKind].map((p) => `{${p}}`).join(" ")}
                </span>
                <textarea name="body" required rows={10} defaultValue={t.body} className="field py-2" />
              </label>
            </ActionForm>
            <p className="text-sm font-medium">Saved version, with sample values:</p>
            <p className="rounded-lg bg-green-50 p-3 text-sm break-words whitespace-pre-wrap">{preview(t.body)}</p>
          </div>
        </details>
      ))}
      {without.length > 0 && (
        <section className="card">
          <ActionForm action={addTemplate} submit="Give it its own template">
            <Select label="Compliance using the general message" name="compliance_id">
              {without.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </ActionForm>
        </section>
      )}
    </Page>
  );
}
