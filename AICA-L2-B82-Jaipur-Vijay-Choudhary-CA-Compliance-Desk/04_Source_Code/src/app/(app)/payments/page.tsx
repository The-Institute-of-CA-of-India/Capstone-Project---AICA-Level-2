import type { Metadata } from "next";
import Link from "next/link";
import { ActionForm } from "@/components/action-form";
import { Page } from "@/components/page";
import { requireOwner } from "@/lib/auth";
import { loadClients } from "@/lib/data";
import { todayInIndia } from "@/lib/dates";
import { periodLabel } from "@/lib/due-dates";
import { formatMoney, sumMoney } from "@/lib/ledger";
import { loadBalances } from "@/lib/balances";
import { queueAllPayments, raiseMonthlyBills, remindPayment, unbilledFees } from "./actions";

export const metadata: Metadata = { title: "Payments" };

export default async function PaymentsPage() {
  await requireOwner();
  const [clients, balances, unbilled] = await Promise.all([loadClients(), loadBalances(), unbilledFees()]);
  const byId = new Map(clients.map((c) => [c.id, c]));
  const debtors = balances.filter((b) => b.net_due > 0).sort((a, b) => b.net_due - a.net_due);
  const advances = sumMoney(balances.filter((b) => b.net_due < 0).map((b) => -b.net_due));
  const month = periodLabel(todayInIndia(), "monthly");

  return (
    <Page title="Payments">
      <div className="card">
        <p className="text-3xl font-bold">₹{formatMoney(sumMoney(debtors.map((d) => d.net_due)))}</p>
        <p className="text-sm text-slate-700">Total outstanding from {debtors.length} client(s)</p>
        {advances > 0 && <p className="text-sm text-slate-600">Advances held: ₹{formatMoney(advances)}</p>}
      </div>

      {unbilled.length > 0 && (
        <ActionForm
          action={raiseMonthlyBills}
          submit={`Raise ${month} bills: ${unbilled.length} × total ₹${formatMoney(sumMoney(unbilled.map((u) => u.monthly_fee)))}`}
        />
      )}
      {debtors.length > 0 && <ActionForm action={queueAllPayments} submit="Queue reminders for all who owe" />}

      <ul className="space-y-2">
        {debtors.map((debtor) => {
          const client = byId.get(debtor.client_id);
          if (!client) return null;
          return (
            <li key={client.id} className="card">
              <Link href={`/clients/${client.id}?tab=payments`} className="flex justify-between gap-3">
                <span className="font-semibold">
                  {client.firm_name}
                  {!client.active && " (inactive)"}
                </span>
                <span className="font-bold whitespace-nowrap">₹{formatMoney(debtor.net_due)}</span>
              </Link>
              <p className="text-sm text-slate-600">Open the name for the ledger or to add a receipt.</p>
              <form action={remindPayment} className="mt-2">
                <input type="hidden" name="client_id" value={client.id} />
                <button className="btn btn-secondary w-full" disabled={!client.mobile || !client.active}>
                  {client.mobile ? "Send payment reminder" : "No mobile number"}
                </button>
              </form>
            </li>
          );
        })}
      </ul>
    </Page>
  );
}
