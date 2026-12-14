import "server-only";
import { todayInIndia } from "./dates";
import { type ClientInfo, expectedFilings, type Rules } from "./due-dates";
import { fetchAll } from "./fetch-all";
import { type Existing, reconcile } from "./reconcile";
import { createAdminClient } from "./supabase/admin";

const BATCH = 200;

function batches<T>(items: T[]): T[][] {
  return Array.from({ length: Math.ceil(items.length / BATCH) }, (_, i) =>
    items.slice(i * BATCH, (i + 1) * BATCH),
  );
}

const check = ({ error }: { error: { message: string } | null }) => {
  if (error) throw new Error(error.message);
};

/**
 * Brings filings in line with the rules, for one client or all of them. Safe to
 * run repeatedly. Callers must already have checked who is asking.
 */
export async function syncFilings(clientId?: string) {
  const db = createAdminClient();
  const today = todayInIndia();

  const table = <T>(name: string, order: string[], clientColumn?: string) =>
    fetchAll<T>((from, to) => {
      let query = db.from(name).select("*");
      if (clientId && clientColumn) query = query.eq(clientColumn, clientId);
      for (const column of order) query = query.order(column);
      return query.range(from, to);
    });

  const [clients, compliances, typeCompliances, exceptions, clientRules, overrides, existing, reminders] =
    await Promise.all([
      table<ClientInfo>("clients", ["id"], "id"),
      table<Rules["compliances"][number]>("compliance_types", ["id"]),
      table<Rules["typeCompliances"][number]>("type_compliances", ["type_id", "compliance_id"]),
      table<Rules["exceptions"][number]>("compliance_due_exceptions", ["compliance_id", "period_month"]),
      table<Rules["clientRules"][number]>("client_compliances", ["client_id", "compliance_id"], "client_id"),
      table<Rules["overrides"][number]>("due_overrides", ["compliance_id", "period_start"]),
      table<Existing>("filings", ["id"], "client_id"),
      table<{ filing_id: string | null }>("reminders", ["id"], "client_id"),
    ]);

  const rules: Rules = { compliances, typeCompliances, exceptions, clientRules, overrides };
  const plan = reconcile(
    clients.flatMap((client) => expectedFilings(client, rules, today)),
    existing,
    today,
    new Set(reminders.flatMap((r) => (r.filing_id ? [r.filing_id] : []))),
  );

  for (const rows of batches(plan.insert)) {
    check(
      await db.from("filings").upsert(rows, {
        onConflict: "client_id,compliance_id,period_start",
        ignoreDuplicates: true,
      }),
    );
  }
  // "pending" is checked again so a filing marked meanwhile is left alone.
  for (const { ids, ...dates } of plan.update) {
    for (const group of batches(ids)) {
      check(await db.from("filings").update(dates).in("id", group).eq("status", "pending"));
    }
  }
  for (const group of batches(plan.remove)) {
    check(await db.from("filings").delete().in("id", group).eq("status", "pending"));
  }

  return {
    added: plan.insert.length,
    moved: plan.update.reduce((n, c) => n + c.ids.length, 0),
    removed: plan.remove.length,
  };
}

/** For actions: the change is saved even if date generation fails, so say so. */
export async function syncAfterSave(clientId?: string): Promise<string | null> {
  try {
    await syncFilings(clientId);
    return null;
  } catch (error) {
    console.error("syncFilings failed", error instanceof Error ? error.message : error);
    return "Saved, but due dates could not be updated. Try More > Rules > Refresh due dates.";
  }
}
