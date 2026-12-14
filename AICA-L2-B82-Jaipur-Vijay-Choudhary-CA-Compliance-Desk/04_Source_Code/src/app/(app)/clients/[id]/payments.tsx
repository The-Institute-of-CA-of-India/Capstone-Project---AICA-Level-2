import { ActionForm, Field, Select } from "@/components/action-form";
import type { Client } from "@/lib/data";
import { formatDate, todayInIndia } from "@/lib/dates";
import { balanceLabel, type Bill, buildLedger, formatMoney, type Receipt } from "@/lib/ledger";
import { DEFAULT_BILL_DAY } from "@/lib/messaging/plan-payments";
import { createClient } from "@/lib/supabase/server";
import {
  addBill,
  addReceipt,
  deleteEntry,
  remindPayment,
  saveBilling,
  saveOpening,
} from "../../payments/actions";

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <details className="card">
      <summary className="min-h-8 cursor-pointer font-semibold">{title}</summary>
      <div className="mt-3">{children}</div>
    </details>
  );
}

export async function Payments({ client }: { client: Client }) {
  const db = await createClient();
  const [bills, receipts, billing] = await Promise.all([
    db.from("bills").select("id, kind, bill_date, amount, description").eq("client_id", client.id),
    db.from("receipts").select("id, received_on, amount, mode, reference").eq("client_id", client.id),
    db.from("client_billing").select("monthly_fee, bill_day").eq("client_id", client.id).maybeSingle(),
  ]);
  for (const { error } of [bills, receipts, billing]) if (error) throw new Error(error.message);

  const lines = buildLedger(bills.data as Bill[], receipts.data as Receipt[]);
  const net = lines.at(-1)?.balance ?? 0;
  const opening = (bills.data as Bill[]).find((b) => b.kind === "opening");
  const today = todayInIndia();
  const hidden = <input type="hidden" name="client_id" value={client.id} />;

  return (
    <div className="space-y-4">
      <div className="card">
        <p className="text-2xl font-bold">{balanceLabel(net)}</p>
        {net > 0 && (
          <form action={remindPayment} className="mt-3">
            {hidden}
            <button className="btn btn-secondary w-full" disabled={!client.mobile || !client.active}>
              {client.mobile ? "Send payment reminder" : "No mobile number"}
            </button>
          </form>
        )}
      </div>

      <Panel title="+ Add receipt">
        <ActionForm action={addReceipt} submit="Save receipt" resetOnSuccess>
          {hidden}
          <Field label="Received on" name="received_on" type="date" defaultValue={today} max={today} />
          <Field label="Amount (₹)" name="amount" type="number" inputMode="decimal" step="0.01" min="0.01" />
          <Select label="Mode" name="mode">
            <option>UPI</option>
            <option>Bank</option>
            <option>Cash</option>
            <option>Cheque</option>
          </Select>
          <Field label="Reference (optional)" name="reference" required={false} autoComplete="off" />
        </ActionForm>
      </Panel>

      <Panel title="+ Add bill">
        <ActionForm action={addBill} submit="Save bill" resetOnSuccess>
          {hidden}
          <Field label="Bill date" name="bill_date" type="date" defaultValue={today} max={today} />
          <Field label="Amount (₹)" name="amount" type="number" inputMode="decimal" step="0.01" min="0.01" />
          <Field label="What for (optional)" name="description" required={false} />
        </ActionForm>
      </Panel>

      <Panel title="Monthly fee">
        <ActionForm action={saveBilling} submit="Save fee">
          {hidden}
          <Field label="Fee per month (₹)" name="monthly_fee" type="number" inputMode="decimal" step="0.01" min="0" defaultValue={billing.data?.monthly_fee ?? 0} />
          <Field label="Reminder day of month" name="bill_day" type="number" min={1} max={31} defaultValue={billing.data?.bill_day ?? DEFAULT_BILL_DAY} />
        </ActionForm>
      </Panel>

      <Panel title="Opening balance">
        <ActionForm action={saveOpening} submit="Save opening balance">
          {hidden}
          <Field label="As on" name="bill_date" type="date" defaultValue={opening?.bill_date ?? today} max={today} />
          <Field label="Amount (₹, minus for an advance)" name="amount" type="number" inputMode="decimal" step="0.01" defaultValue={opening?.amount ?? 0} />
        </ActionForm>
      </Panel>

      <h2 className="text-lg font-semibold">Ledger</h2>
      {lines.length === 0 && <p className="card text-slate-600">No entries yet.</p>}
      <ul className="space-y-2">
        {[...lines].reverse().map((line) => (
          <li key={line.id} className="card">
            <div className="flex justify-between gap-3">
              <span className="font-medium">{line.label}</span>
              <span className={`font-bold whitespace-nowrap ${line.type === "receipt" ? "text-green-800" : ""}`}>
                {line.type === "receipt" ? "− " : ""}₹{formatMoney(line.amount)}
              </span>
            </div>
            <p className="text-sm text-slate-600">
              {formatDate(line.date)} · {balanceLabel(line.balance)} after this
            </p>
            <details>
              <summary className="min-h-10 cursor-pointer py-2 text-sm text-red-800">Delete entry</summary>
              <form action={deleteEntry}>
                <input type="hidden" name="id" value={line.id} />
                <input type="hidden" name="type" value={line.type} />
                <button className="btn btn-secondary w-full">Yes, delete (kept in audit log)</button>
              </form>
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}
