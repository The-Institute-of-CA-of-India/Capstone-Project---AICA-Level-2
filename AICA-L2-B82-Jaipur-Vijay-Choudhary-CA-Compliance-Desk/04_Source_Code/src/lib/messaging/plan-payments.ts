import { clampedDate, type IsoDate, parts, startOfMonth, todayInIndia } from "../dates";

export type Debtor = {
  client_id: string;
  net_due: number;
  mobile: string | null;
  bill_day: number;
};

export type PastPayment = { client_id: string; status: string; queued_at: string };

export const DEFAULT_BILL_DAY = 2;

/**
 * Chooses which clients get a payment reminder queued. Never two waiting at
 * once. When `automatic` (the daily job), only from the client's fee day, and
 * once a month.
 */
export function planPayments(
  debtors: readonly Debtor[],
  past: readonly PastPayment[],
  today: IsoDate,
  { automatic }: { automatic: boolean },
) {
  const month = startOfMonth(today);
  const { year, month: monthNumber } = parts(today);
  const blocked = new Set(
    past
      .filter((r) => r.status === "queued" || (automatic && todayInIndia(new Date(r.queued_at)) >= month))
      .map((r) => r.client_id),
  );
  const open = debtors.filter(
    (d) =>
      d.net_due > 0 &&
      !blocked.has(d.client_id) &&
      (!automatic || today >= clampedDate(year, monthNumber, d.bill_day)),
  );
  return {
    queue: open.filter((d) => d.mobile),
    withoutMobile: open.filter((d) => !d.mobile).length,
  };
}
