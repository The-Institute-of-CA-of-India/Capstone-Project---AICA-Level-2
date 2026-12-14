import { ActionForm } from "@/components/action-form";
import { type Filing, FILING_COLUMNS } from "@/lib/data";
import { addDays, formatDate, todayInIndia } from "@/lib/dates";
import { periodLabel } from "@/lib/due-dates";
import { LOOK_AHEAD_DAYS } from "@/lib/messaging/queue";
import { createClient } from "@/lib/supabase/server";
import { urgency } from "@/lib/urgency";
import { addAllDue, addSelected } from "./actions";

export async function AddList() {
  const today = todayInIndia();
  const db = await createClient();
  const { data, error } = await db
    .from("filings")
    .select(FILING_COLUMNS)
    .eq("status", "pending")
    .eq("clients.active", true)
    .lte("due_date", addDays(today, 14))
    .order("due_date")
    .order("id")
    .limit(200);
  if (error) throw new Error(error.message);
  const filings = data as unknown as Filing[];

  return (
    <div className="space-y-4">
      <ActionForm action={addAllDue} submit={`Add all overdue and due in ${LOOK_AHEAD_DAYS} days`} />
      <h2 className="text-lg font-semibold">Or pick filings (next 14 days)</h2>
      {filings.length ? (
        <ActionForm action={addSelected} submit="Add ticked to queue">
          <ul className="space-y-2">
            {filings.map((f) => (
              <li key={f.id}>
                <label className="card flex items-center gap-3">
                  <input
                    type="checkbox"
                    name="filing_id"
                    value={f.id}
                    disabled={!f.clients.mobile}
                    className="h-6 w-6 shrink-0 accent-teal-700"
                  />
                  <span>
                    <span className="block font-semibold">{f.clients.firm_name}</span>
                    <span className="block text-sm text-slate-600">
                      {f.compliance_types.name} · {periodLabel(f.period_start, f.compliance_types.frequency)} ·{" "}
                      {formatDate(f.due_date)} · {urgency(f.due_date, today).label}
                      {!f.clients.mobile && " · No mobile number"}
                    </span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </ActionForm>
      ) : (
        <p className="card text-slate-600">Nothing pending in the next 14 days.</p>
      )}
    </div>
  );
}
