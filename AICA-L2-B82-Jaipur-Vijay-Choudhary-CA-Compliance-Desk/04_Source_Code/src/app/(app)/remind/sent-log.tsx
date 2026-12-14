import Link from "next/link";
import type { Profile } from "@/lib/auth";
import { formatDate, todayInIndia } from "@/lib/dates";
import { createClient } from "@/lib/supabase/server";

type Sent = {
  id: string;
  kind: "compliance" | "payment";
  message: string;
  sent_at: string;
  sent_by: string | null;
  client_id: string;
  clients: { firm_name: string };
};

const time = new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit" });

export async function SentLog({ me }: { me: Profile }) {
  const db = await createClient();
  const [sent, people] = await Promise.all([
    db
      .from("reminders")
      .select("id, kind, message, sent_at, sent_by, client_id, clients(firm_name)")
      .eq("status", "sent")
      .order("sent_at", { ascending: false })
      .limit(100),
    // Row-level security returns everyone to the owner, only themselves to staff.
    db.from("profiles").select("id, full_name, email"),
  ]);
  if (sent.error) throw new Error(sent.error.message);
  const names = new Map((people.data ?? []).map((p) => [p.id, p.full_name || p.email]));
  const rows = sent.data as unknown as Sent[];

  if (!rows.length) return <p className="card text-slate-600">No reminders sent yet.</p>;

  return (
    <ul className="space-y-2">
      {rows.map((r) => {
        const at = new Date(r.sent_at);
        const by = r.sent_by === me.id ? "you" : (r.sent_by && names.get(r.sent_by)) || "a colleague";
        return (
          <li key={r.id} className="card">
            <Link href={`/clients/${r.client_id}`} className="font-semibold">
              {r.clients.firm_name}
            </Link>
            <p className="text-sm text-slate-600">
              {r.kind === "payment" ? "Payment reminder sent" : "Sent"} {formatDate(todayInIndia(at))}, {time.format(at)} by {by}
            </p>
            <details>
              <summary className="min-h-10 cursor-pointer py-2 text-sm text-teal-800">Message</summary>
              <p className="text-sm break-words whitespace-pre-wrap">{r.message}</p>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
