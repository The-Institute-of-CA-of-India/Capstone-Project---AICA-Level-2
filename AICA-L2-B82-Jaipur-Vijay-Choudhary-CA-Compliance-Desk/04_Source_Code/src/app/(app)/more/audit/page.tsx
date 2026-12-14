import type { Metadata } from "next";
import Link from "next/link";
import { Page } from "@/components/page";
import { requireOwner } from "@/lib/auth";
import { loadClients } from "@/lib/data";
import { formatDate, todayInIndia } from "@/lib/dates";
import { formatMoney } from "@/lib/ledger";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Audit log" };

const FILTERS: Record<string, { label: string; actions: string[] }> = {
  all: { label: "All", actions: [] },
  filing: { label: "Filings", actions: ["filing.filed", "filing.pending", "filing.not_applicable"] },
  reminder: { label: "Reminders", actions: ["reminder.sent"] },
  vault: { label: "Vault", actions: ["vault.reveal", "vault.insert", "vault.delete", "vault.update", "vault.wrong_password"] },
  money: {
    label: "Money",
    actions: ["bill.insert", "bill.update", "bill.delete", "receipt.insert", "receipt.update", "receipt.delete"],
  },
};

const LABELS: Record<string, string> = {
  "filing.filed": "Marked filed",
  "filing.pending": "Put back to pending",
  "filing.not_applicable": "Marked not applicable",
  "reminder.sent": "Sent a reminder",
  "vault.reveal": "Viewed a login",
  "vault.insert": "Added a login",
  "vault.update": "Changed a login",
  "vault.delete": "Deleted a login",
  "vault.wrong_password": "Wrong password for the vault",
  "bill.insert": "Added a bill",
  "bill.update": "Changed a bill",
  "bill.delete": "Deleted a bill",
  "receipt.insert": "Added a receipt",
  "receipt.update": "Changed a receipt",
  "receipt.delete": "Deleted a receipt",
  "user.access_changed": "Changed a user's access",
};

const time = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit" });

type Entry = {
  id: number;
  at: string;
  actor_id: string | null;
  action: string;
  details: { client_id?: string; label?: string; amount?: number; ack_no?: string };
};

export default async function AuditPage({ searchParams }: { searchParams: Promise<{ type?: string }> }) {
  await requireOwner();
  const { type = "all" } = await searchParams;
  const current = Object.hasOwn(FILTERS, type) ? type : "all";
  const db = await createClient();

  let query = db.from("audit_log").select("id, at, actor_id, action, details");
  if (current !== "all") query = query.in("action", FILTERS[current].actions);
  const [log, people, clients] = await Promise.all([
    query.order("id", { ascending: false }).limit(200),
    db.from("profiles").select("id, full_name, email"),
    loadClients(),
  ]);
  if (log.error) throw new Error(log.error.message);
  const names = new Map((people.data ?? []).map((p) => [p.id, p.full_name || p.email]));
  const firms = new Map(clients.map((c) => [c.id, c.firm_name]));

  return (
    <Page title="Audit log">
      <nav aria-label="Filter" className="flex flex-wrap gap-2">
        {Object.entries(FILTERS).map(([key, filter]) => (
          <Link
            key={key}
            href={`/more/audit?type=${key}`}
            aria-current={key === current ? "page" : undefined}
            className={`btn ${key === current ? "btn-primary" : "btn-secondary"}`}
          >
            {filter.label}
          </Link>
        ))}
      </nav>
      <p className="text-sm text-slate-600">Latest 200. Entries cannot be edited or removed from the app.</p>
      <ul className="space-y-2">
        {(log.data as Entry[]).map((e) => {
          const at = new Date(e.at);
          const about = [
            e.details.client_id && (firms.get(e.details.client_id) ?? "Deleted client"),
            e.details.label,
            e.details.amount !== undefined && `₹${formatMoney(Number(e.details.amount))}`,
            e.details.ack_no && `Ack ${e.details.ack_no}`,
          ].filter(Boolean);
          return (
            <li key={e.id} className="card">
              <p className="font-semibold">{LABELS[e.action] ?? e.action}</p>
              {about.length > 0 && <p className="break-words">{about.join(" · ")}</p>}
              <p className="text-sm text-slate-600">
                {formatDate(todayInIndia(at))}, {time.format(at)} · {(e.actor_id && names.get(e.actor_id)) || "System"}
              </p>
            </li>
          );
        })}
      </ul>
    </Page>
  );
}
