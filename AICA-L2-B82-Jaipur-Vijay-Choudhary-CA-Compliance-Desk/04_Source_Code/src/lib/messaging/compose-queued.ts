import "server-only";
import type { SupabaseClient } from "@supabase/supabase-js";
import { type Filing, FILING_COLUMNS } from "../data";
import { formatDate, todayInIndia } from "../dates";
import { periodLabel } from "../due-dates";
import { balanceLabel } from "../ledger";
import { urgency } from "../urgency";
import { type Composed, composePayment, composeReminder, type Template } from "./compose";

export type QueuedRow = {
  id: string;
  kind: "compliance" | "payment";
  client_id: string;
  filing_id: string | null;
};

export type QueuedItem = { id: string; title: string; detail: string; message: Composed };

/**
 * Writes each queued reminder from current data. Staff get nothing for payment
 * rows: row-level security hides balances and payment templates from them.
 */
export async function composeQueued(db: SupabaseClient, rows: QueuedRow[]): Promise<QueuedItem[]> {
  const filingIds = rows.flatMap((r) => (r.filing_id ? [r.filing_id] : []));
  const payerIds = rows.filter((r) => r.kind === "payment").map((r) => r.client_id);
  const none = Promise.resolve({ data: [], error: null });

  const [templates, filings, payers, balances] = await Promise.all([
    db.from("templates").select("key, body"),
    filingIds.length
      ? db.from("filings").select(FILING_COLUMNS).in("id", filingIds).eq("clients.active", true)
      : none,
    payerIds.length
      ? db.from("clients").select("id, firm_name, proprietor_name, mobile").in("id", payerIds).eq("active", true)
      : none,
    payerIds.length
      ? db.from("client_balances").select("client_id, net_due").in("client_id", payerIds)
      : none,
  ]);
  for (const { error } of [templates, filings, payers, balances]) {
    if (error) throw new Error(error.message);
  }

  const today = todayInIndia();
  const filingById = new Map((filings.data as unknown as Filing[]).map((f) => [f.id, f]));
  const payerById = new Map(
    (payers.data as { id: string; firm_name: string; proprietor_name: string; mobile: string | null }[]).map(
      (c) => [c.id, c],
    ),
  );
  const netById = new Map(
    (balances.data as { client_id: string; net_due: number }[]).map((b) => [b.client_id, Number(b.net_due)]),
  );
  const list = templates.data as Template[];

  return rows.flatMap((row): QueuedItem[] => {
    if (row.kind === "payment") {
      const client = payerById.get(row.client_id);
      if (!client) return [];
      const net = netById.get(row.client_id) ?? 0;
      return [
        {
          id: row.id,
          title: client.firm_name,
          detail: `Payment reminder · ${balanceLabel(net)}`,
          message: composePayment(client, net, list),
        },
      ];
    }
    const filing = filingById.get(row.filing_id ?? "");
    if (!filing) return [];
    const { name, frequency } = filing.compliance_types;
    return [
      {
        id: row.id,
        title: filing.clients.firm_name,
        detail: `${name} · ${periodLabel(filing.period_start, frequency)} · due ${formatDate(filing.due_date)} · ${urgency(filing.due_date, today).label}`,
        message: composeReminder(filing, list),
      },
    ];
  });
}
