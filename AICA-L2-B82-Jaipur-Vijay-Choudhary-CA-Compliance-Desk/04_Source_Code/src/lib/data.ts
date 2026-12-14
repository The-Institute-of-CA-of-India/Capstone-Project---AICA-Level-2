import "server-only";
import { type ClientRule, type Compliance, type DueException, type Frequency } from "./due-dates";
import { fetchAll } from "./fetch-all";
import { createClient } from "./supabase/server";

export type ComplianceRow = Compliance & { code: string; name: string; sort_order: number; auto_remind: boolean };
export type ClientType = { id: string; name: string };

export type Client = {
  id: string;
  firm_name: string;
  proprietor_name: string;
  type_id: string | null;
  mobile: string | null;
  email: string | null;
  gstin: string | null;
  pan: string | null;
  gst_scheme: string | null;
  active: boolean;
  enrol_month: string | null;
  track_from: string;
};

export type Filing = {
  id: string;
  client_id: string;
  period_start: string;
  due_date: string;
  rule_due_date: string;
  override_reason: string | null;
  status: "pending" | "filed" | "not_applicable";
  filed_on: string | null;
  ack_no: string | null;
  clients: { firm_name: string; proprietor_name: string; mobile: string | null; active: boolean };
  compliance_types: { code: string; name: string; frequency: Frequency };
};

export const FILING_COLUMNS =
  "id, client_id, period_start, due_date, rule_due_date, override_reason, status, filed_on, ack_no, " +
  "clients!inner(firm_name, proprietor_name, mobile, active), compliance_types(code, name, frequency)";

export const FREQUENCY_LABELS: Record<Frequency, string> = {
  monthly: "Monthly",
  quarterly: "Quarterly",
  annual: "Yearly",
  per_client: "Yearly, date set per client",
};

/** Rules and types. All reads use the signed-in user, so row-level security applies. */
export async function loadRules() {
  const db = await createClient();
  const [compliances, types, typeCompliances, exceptions] = await Promise.all([
    db.from("compliance_types").select("*").order("sort_order").order("name"),
    db.from("client_types").select("id, name").order("name"),
    db.from("type_compliances").select("type_id, compliance_id"),
    db.from("compliance_due_exceptions").select("*").order("period_month"),
  ]);
  for (const { error } of [compliances, types, typeCompliances, exceptions]) {
    if (error) throw new Error(error.message);
  }
  return {
    compliances: compliances.data as ComplianceRow[],
    types: types.data as ClientType[],
    typeCompliances: typeCompliances.data as { type_id: string; compliance_id: string }[],
    exceptions: exceptions.data as DueException[],
  };
}

export async function loadClients() {
  const db = await createClient();
  return fetchAll<Client>((from, to) =>
    db.from("clients").select("*").order("firm_name").order("id").range(from, to),
  );
}

export async function loadClientRules(clientId?: string) {
  const db = await createClient();
  return fetchAll<ClientRule>((from, to) => {
    let query = db.from("client_compliances").select("*");
    if (clientId) query = query.eq("client_id", clientId);
    return query.order("client_id").order("compliance_id").range(from, to);
  });
}

export async function loadHolidays() {
  const db = await createClient();
  const { data, error } = await db.from("holidays").select("holiday_date, name").order("holiday_date");
  if (error) throw new Error(error.message);
  return new Map((data as { holiday_date: string; name: string }[]).map((h) => [h.holiday_date, h.name]));
}
