import Link from "next/link";
import { ActionForm, Field, Select } from "@/components/action-form";
import { FiledBanner } from "@/components/filed-banner";
import { FilingCard } from "@/components/filing-card";
import { type Client, type Filing, FILING_COLUMNS, loadClientRules, loadHolidays, loadRules } from "@/lib/data";
import { addDays, monthName, todayInIndia } from "@/lib/dates";
import { applicableCompliances } from "@/lib/due-dates";
import { createClient } from "@/lib/supabase/server";
import { saveClientRules } from "../actions";

export async function Compliances({
  client,
  isOwner,
  filed,
  all,
}: {
  client: Client;
  isOwner: boolean;
  filed?: string;
  all: boolean;
}) {
  const today = todayInIndia();
  const db = await createClient();
  const base = () => db.from("filings").select(FILING_COLUMNS).eq("client_id", client.id);

  let pending = base().eq("status", "pending");
  if (!all) pending = pending.lte("due_date", addDays(today, 45));

  const [open, closed, holidays, rules, clientRules] = await Promise.all([
    pending.order("due_date").order("id"),
    base().neq("status", "pending").order("due_date", { ascending: false }).limit(12),
    loadHolidays(),
    loadRules(),
    loadClientRules(client.id),
  ]);
  for (const { error } of [open, closed]) if (error) throw new Error(error.message);

  const applying = new Set(
    applicableCompliances(client, rules.compliances, rules.typeCompliances, clientRules).map((a) => a.compliance.id),
  );
  const fromType = new Set(
    rules.typeCompliances.filter((t) => t.type_id === client.type_id).map((t) => t.compliance_id),
  );
  const card = (filing: Filing) => (
    <FilingCard key={filing.id} filing={filing} today={today} holidays={holidays} returnTo={`/clients/${client.id}`} />
  );
  const openFilings = open.data as unknown as Filing[];
  const closedFilings = closed.data as unknown as Filing[];

  return (
    <div className="space-y-4">
      <FiledBanner filingId={filed} />
      <h2 className="text-lg font-semibold">{all ? "All pending" : "Pending, next 45 days"}</h2>
      {openFilings.length ? (
        <ul className="space-y-3">{openFilings.map(card)}</ul>
      ) : (
        <p className="card text-slate-600">Nothing pending.</p>
      )}
      <Link href={`/clients/${client.id}${all ? "" : "?all=1"}`} className="btn btn-secondary w-full">
        {all ? "Show next 45 days only" : "Show next 12 months"}
      </Link>

      {closedFilings.length > 0 && (
        <details>
          <summary className="btn btn-secondary w-full cursor-pointer">Recently filed</summary>
          <ul className="mt-3 space-y-3">{closedFilings.map(card)}</ul>
        </details>
      )}

      <section className="card">
        <h2 className="mb-2 text-lg font-semibold">Compliances for this client</h2>
        <p className="mb-3 text-sm text-slate-600">
          {rules.compliances.filter((c) => applying.has(c.id)).map((c) => c.name).join(", ") || "None yet."}
        </p>
        {isOwner && (
          <details>
            <summary className="btn btn-secondary w-full cursor-pointer">Change or set own dates</summary>
            <div className="mt-3">
              <ActionForm action={saveClientRules} submit="Save compliances">
                <input type="hidden" name="client_id" value={client.id} />
                {rules.compliances
                  .filter((c) => c.active)
                  .map((c) => {
                    const rule = clientRules.find((r) => r.compliance_id === c.id);
                    const mode = rule?.applies == null ? "inherit" : rule.applies ? "add" : "remove";
                    return (
                      <fieldset key={c.id} className="space-y-2 border-t border-slate-200 pt-3">
                        <legend className="font-medium">{c.name}</legend>
                        <input type="hidden" name="compliance_id" value={c.id} />
                        <Select label="Applies" name={`mode_${c.id}`} defaultValue={mode}>
                          <option value="inherit">As per type ({fromType.has(c.id) ? "yes" : "no"})</option>
                          <option value="add">Yes for this client</option>
                          <option value="remove">No for this client</option>
                        </Select>
                        <div className="grid grid-cols-2 gap-2">
                          <Field
                            label="Own due day"
                            name={`day_${c.id}`}
                            type="number"
                            min={1}
                            max={31}
                            defaultValue={rule?.due_day ?? ""}
                            required={false}
                          />
                          {c.frequency === "per_client" && (
                            <Select label="Due month" name={`month_${c.id}`} defaultValue={rule?.due_month ?? ""}>
                              <option value="">Not set</option>
                              {Array.from({ length: 12 }, (_, i) => (
                                <option key={i} value={i + 1}>
                                  {monthName(i + 1)}
                                </option>
                              ))}
                            </Select>
                          )}
                        </div>
                      </fieldset>
                    );
                  })}
              </ActionForm>
            </div>
          </details>
        )}
      </section>
    </div>
  );
}
