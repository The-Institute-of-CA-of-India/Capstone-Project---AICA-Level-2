import Link from "next/link";
import type { Filing } from "@/lib/data";
import { dayNote, formatDate, type IsoDate } from "@/lib/dates";
import { periodLabel } from "@/lib/due-dates";
import { type Tone, urgency } from "@/lib/urgency";
import { markFiled, setFilingStatus } from "@/app/(app)/filing-actions";
import { remindNow } from "@/app/(app)/remind/actions";
import { ActionForm, Field } from "./action-form";

const CHIP: Record<Tone, string> = {
  red: "border-red-700 bg-red-100 text-red-900",
  orange: "border-orange-600 bg-orange-100 text-orange-900",
  yellow: "border-yellow-600 bg-yellow-100 text-yellow-900",
  green: "border-green-700 bg-green-100 text-green-900",
  grey: "border-slate-300 bg-slate-100 text-slate-700",
};

const EDGE: Record<Tone, string> = {
  red: "border-l-red-600",
  orange: "border-l-orange-500",
  yellow: "border-l-yellow-400",
  green: "border-l-green-600",
  grey: "border-l-slate-300",
};

export function FilingCard({
  filing,
  today,
  holidays,
  returnTo,
  showClient = false,
}: {
  filing: Filing;
  today: IsoDate;
  holidays: ReadonlyMap<IsoDate, string>;
  returnTo: string;
  showClient?: boolean;
}) {
  const state =
    filing.status === "filed"
      ? { tone: "green" as const, label: filing.filed_on ? `Filed ${formatDate(filing.filed_on)}` : "Filed" }
      : filing.status === "not_applicable"
        ? { tone: "grey" as const, label: "Not applicable" }
        : urgency(filing.due_date, today);
  const note = dayNote(filing.due_date, holidays);
  const title = `${filing.compliance_types.name} · ${periodLabel(filing.period_start, filing.compliance_types.frequency)}`;

  return (
    <li className={`card border-l-8 ${EDGE[state.tone]}`}>
      {showClient && (
        <Link href={`/clients/${filing.client_id}`} className="block text-lg font-bold underline-offset-2 hover:underline">
          {filing.clients.firm_name}
        </Link>
      )}
      <p className="font-medium">{title}</p>
      <p className="text-sm text-slate-600">
        Due {formatDate(filing.due_date)}
        {note && ` · ${note}`}
      </p>
      {filing.override_reason && (
        <p className="text-sm text-slate-600">
          Moved from {formatDate(filing.rule_due_date)}: {filing.override_reason}
        </p>
      )}
      {filing.ack_no && <p className="text-sm break-all text-slate-600">Ack / ARN: {filing.ack_no}</p>}
      <p className={`mt-2 inline-block rounded-full border px-3 py-1 text-sm font-semibold ${CHIP[state.tone]}`}>
        {state.label}
      </p>

      {filing.status === "pending" && (
        <form action={remindNow} className="mt-3">
          <input type="hidden" name="filing_id" value={filing.id} />
          <button className="btn btn-secondary w-full" disabled={!filing.clients.mobile}>
            {filing.clients.mobile ? "Remind" : "Remind (no mobile number)"}
          </button>
        </form>
      )}

      {filing.status === "pending" ? (
        <details className="mt-3">
          <summary className="btn btn-primary w-full cursor-pointer list-none">Mark filed</summary>
          <div className="mt-3 space-y-3">
            <ActionForm action={markFiled} submit="Confirm filed">
              <input type="hidden" name="id" value={filing.id} />
              <input type="hidden" name="return_to" value={returnTo} />
              <Field label="Filed on" name="filed_on" type="date" defaultValue={today} max={today} required={false} />
              <Field label="Acknowledgment / ARN (optional)" name="ack_no" required={false} autoComplete="off" />
            </ActionForm>
            <StatusButton id={filing.id} status="not_applicable" label="Not applicable for this period" />
          </div>
        </details>
      ) : (
        <div className="mt-3">
          <StatusButton id={filing.id} status="pending" label="Undo (back to pending)" />
        </div>
      )}
    </li>
  );
}

export function StatusButton({
  id,
  status,
  label,
}: {
  id: string;
  status: "pending" | "not_applicable";
  label: string;
}) {
  return (
    <form action={setFilingStatus}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="status" value={status} />
      <button className="btn btn-secondary w-full">{label}</button>
    </form>
  );
}
