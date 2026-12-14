import "server-only";
import { fetchAll } from "./fetch-all";
import { createClient } from "./supabase/server";

export type Balance = { client_id: string; net_due: number };

/** Empty for anyone but the owner. */
export async function loadBalances(): Promise<Balance[]> {
  const db = await createClient();
  const rows = await fetchAll<Balance>((from, to) =>
    db.from("client_balances").select("client_id, net_due").order("client_id").range(from, to),
  );
  return rows.map((r) => ({ client_id: r.client_id, net_due: Number(r.net_due) }));
}
