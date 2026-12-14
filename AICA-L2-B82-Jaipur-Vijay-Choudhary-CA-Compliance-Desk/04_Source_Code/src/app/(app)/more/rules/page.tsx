import type { Metadata } from "next";
import { ActionForm, Check, Field, Select } from "@/components/action-form";
import { Page } from "@/components/page";
import { requireOwner } from "@/lib/auth";
import { type ComplianceRow, FREQUENCY_LABELS, loadRules } from "@/lib/data";
import { monthName } from "@/lib/dates";
import type { DueException } from "@/lib/due-dates";
import { addException, deleteType, refreshDueDates, removeException, saveCompliance, saveType } from "./actions";

export const metadata: Metadata = { title: "Rules and types" };

const MONTH_OPTIONS = Array.from({ length: 12 }, (_, i) => (
  <option key={i} value={i + 1}>
    {monthName(i + 1)}
  </option>
));

function summary(c: ComplianceRow) {
  const day = c.due_day ? `day ${c.due_day}` : "date per client";
  return `${FREQUENCY_LABELS[c.frequency]} · ${day}${c.active ? "" : " · off"}`;
}

function ComplianceFields({ rule }: { rule?: ComplianceRow }) {
  return (
    <>
      {rule && <input type="hidden" name="id" value={rule.id} />}
      <Field label="Name" name="name" defaultValue={rule?.name} />
      <Select label="How often" name="frequency" defaultValue={rule?.frequency ?? "monthly"}>
        {Object.entries(FREQUENCY_LABELS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </Select>
      <Field label="Due day of month" name="due_day" type="number" min={1} max={31} defaultValue={rule?.due_day ?? ""} required={false} />
      <Field
        label="Months after the period ends"
        name="due_month_offset"
        type="number"
        min={0}
        max={12}
        defaultValue={rule?.due_month_offset ?? 1}
      />
      <Check label="In use" name="active" defaultChecked={rule?.active ?? true} />
      <Check label="Remind clients automatically" name="auto_remind" defaultChecked={rule?.auto_remind ?? true} />
    </>
  );
}

function Exceptions({ rule, exceptions }: { rule: ComplianceRow; exceptions: DueException[] }) {
  return (
    <div className="mt-4 space-y-3 border-t border-slate-200 pt-3">
      <p className="font-medium">Different date for one month</p>
      {exceptions.map((e) => (
        <form key={e.period_month} action={removeException} className="flex items-center justify-between gap-2">
          <input type="hidden" name="compliance_id" value={rule.id} />
          <input type="hidden" name="period_month" value={e.period_month} />
          <span className="text-sm">
            Period starting {monthName(e.period_month)}: day {e.due_day}, {e.due_month_offset} month(s) after
          </span>
          <button className="btn btn-secondary">Remove</button>
        </form>
      ))}
      <ActionForm action={addException} submit="Add month rule" resetOnSuccess>
        <input type="hidden" name="compliance_id" value={rule.id} />
        <Select label="Period starting in" name="period_month">
          {MONTH_OPTIONS}
        </Select>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Due day" name="due_day" type="number" min={1} max={31} />
          <Field label="Months after" name="due_month_offset" type="number" min={0} max={12} defaultValue={1} />
        </div>
      </ActionForm>
    </div>
  );
}

export default async function RulesPage() {
  await requireOwner();
  const { compliances, types, typeCompliances, exceptions } = await loadRules();

  const checks = (typeId?: string) =>
    compliances.map((c) => (
      <Check
        key={c.id}
        label={c.name}
        name="compliance_id"
        value={c.id}
        defaultChecked={typeCompliances.some((t) => t.type_id === typeId && t.compliance_id === c.id)}
      />
    ));

  return (
    <Page title="Rules and types">
      <h2 className="text-lg font-semibold">Client types</h2>
      <p className="text-sm text-slate-600">A client gets the compliances ticked for its type.</p>
      {types.map((type) => (
        <details key={type.id} className="card">
          <summary className="min-h-8 cursor-pointer font-semibold">{type.name}</summary>
          <div className="mt-3 space-y-3">
            <ActionForm action={saveType} submit="Save type">
              <input type="hidden" name="id" value={type.id} />
              <Field label="Type name" name="name" defaultValue={type.name} />
              <div>{checks(type.id)}</div>
            </ActionForm>
            <ActionForm action={deleteType} submit="Delete this type">
              <input type="hidden" name="id" value={type.id} />
            </ActionForm>
          </div>
        </details>
      ))}
      <details className="card">
        <summary className="min-h-8 cursor-pointer font-semibold text-teal-800">+ Add client type</summary>
        <div className="mt-3">
          <ActionForm action={saveType} submit="Add type" resetOnSuccess>
            <Field label="Type name" name="name" />
            <div>{checks()}</div>
          </ActionForm>
        </div>
      </details>

      <h2 className="pt-2 text-lg font-semibold">Due-date rules</h2>
      {compliances.map((rule) => (
        <details key={rule.id} className="card">
          <summary className="min-h-8 cursor-pointer">
            <span className="font-semibold">{rule.name}</span>
            <span className="block text-sm text-slate-600">{summary(rule)}</span>
          </summary>
          <div className="mt-3">
            <ActionForm action={saveCompliance} submit="Save rule">
              <ComplianceFields rule={rule} />
            </ActionForm>
            {(rule.frequency === "monthly" || rule.frequency === "quarterly") && (
              <Exceptions rule={rule} exceptions={exceptions.filter((e) => e.compliance_id === rule.id)} />
            )}
          </div>
        </details>
      ))}
      <details className="card">
        <summary className="min-h-8 cursor-pointer font-semibold text-teal-800">+ Add compliance</summary>
        <div className="mt-3">
          <ActionForm action={saveCompliance} submit="Add compliance" resetOnSuccess>
            <ComplianceFields />
          </ActionForm>
        </div>
      </details>

      <ActionForm action={refreshDueDates} submit="Refresh due dates" />
    </Page>
  );
}
