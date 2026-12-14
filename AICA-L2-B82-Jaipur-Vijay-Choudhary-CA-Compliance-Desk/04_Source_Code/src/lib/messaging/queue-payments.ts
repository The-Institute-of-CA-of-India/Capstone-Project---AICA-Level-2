import "server-only";
import type { SupabaseClient } from "@supabase/supabase-js";
import type { IsoDate } from "../dates";
import { fetchAll } from "../fetch-all";
import { activeChannel } from "./channel";
import { type Debtor, DEFAULT_BILL_DAY, type PastPayment, planPayments } from "./plan-payments";

/** Owner (row-level security) or the daily job (server client) only. */
export async function queuePaymentReminders(
  db: SupabaseClient,
  today: IsoDate,
  { automatic, clientId }: { automatic: boolean; clientId?: string },
) {
  const [balances, clients, billing, past] = await Promise.all([
    fetchAll<{ client_id: string; net_due: number }>((from, to) =>
      db.from("client_balances").select("client_id, net_due").gt("net_due", 0).order("client_id").range(from, to),
    ),
    fetchAll<{ id: string; mobile: string | null }>((from, to) =>
      db.from("clients").select("id, mobile").eq("active", true).order("id").range(from, to),
    ),
    fetchAll<{ client_id: string; bill_day: number }>((from, to) =>
      db.from("client_billing").select("client_id, bill_day").order("client_id").range(from, to),
    ),
    fetchAll<PastPayment>((from, to) =>
      db.from("reminders").select("client_id, status, queued_at").eq("kind", "payment").order("id").range(from, to),
    ),
  ]);

  const mobiles = new Map(clients.map((c) => [c.id, c.mobile]));
  const billDays = new Map(billing.map((b) => [b.client_id, b.bill_day]));
  const debtors: Debtor[] = balances
    .filter((b) => mobiles.has(b.client_id) && (!clientId || b.client_id === clientId))
    .map((b) => ({
      client_id: b.client_id,
      net_due: Number(b.net_due),
      mobile: mobiles.get(b.client_id) ?? null,
      bill_day: billDays.get(b.client_id) ?? DEFAULT_BILL_DAY,
    }));

  const plan = planPayments(debtors, past, today, { automatic });
  if (plan.queue.length) {
    const { error } = await db.from("reminders").insert(
      plan.queue.map((d) => ({
        client_id: d.client_id,
        kind: "payment",
        channel: activeChannel.id,
        phone: d.mobile,
        message: "",
      })),
    );
    if (error) throw new Error(error.message);
  }
  return { added: plan.queue.length, withoutMobile: plan.withoutMobile };
}
