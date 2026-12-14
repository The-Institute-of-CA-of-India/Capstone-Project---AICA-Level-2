import type { Metadata } from "next";
import { ActionForm, Field, Select } from "@/components/action-form";
import { Page } from "@/components/page";
import { requireOwner } from "@/lib/auth";
import { loadRules } from "@/lib/data";
import { formatDate } from "@/lib/dates";
import { periodLabel } from "@/lib/due-dates";
import { createClient } from "@/lib/supabase/server";
import { removeExtension, saveExtension } from "../rules/actions";

export const metadata: Metadata = { title: "Deadline extensions" };

export default async function ExtensionsPage() {
  await requireOwner();
  const db = await createClient();
  const [{ compliances }, overrides] = await Promise.all([
    loadRules(),
    db.from("due_overrides").select("*").order("period_start", { ascending: false }),
  ]);
  if (overrides.error) throw new Error(overrides.error.message);

  return (
    <Page title="Deadline extensions">
      <p className="text-slate-600">Changes the due date of one compliance and period for every client.</p>
      <ActionForm action={saveExtension} submit="Apply to all clients" resetOnSuccess>
        <Select label="Compliance" name="compliance_id">
          {compliances.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
        <Field label="Period (any month inside it)" name="period" type="month" />
        <Field label="New due date" name="due_date" type="date" />
        <Field label="Reason (e.g. notification number)" name="reason" />
      </ActionForm>
      <ul className="space-y-2">
        {overrides.data.map((o) => {
          const rule = compliances.find((c) => c.id === o.compliance_id);
          return (
            <li key={`${o.compliance_id}-${o.period_start}`} className="card">
              <p className="font-semibold">
                {rule?.name} · {periodLabel(o.period_start, rule?.frequency ?? "monthly")}
              </p>
              <p>Now due {formatDate(o.due_date)}</p>
              <p className="text-sm text-slate-600">{o.reason}</p>
              <form action={removeExtension} className="mt-2">
                <input type="hidden" name="compliance_id" value={o.compliance_id} />
                <input type="hidden" name="period_start" value={o.period_start} />
                <button className="btn btn-secondary">Remove extension</button>
              </form>
            </li>
          );
        })}
      </ul>
    </Page>
  );
}
