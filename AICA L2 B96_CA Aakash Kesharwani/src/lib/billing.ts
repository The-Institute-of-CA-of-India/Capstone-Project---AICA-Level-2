import { GST_RATE } from "@/config";

const round2 = (n: number) => Math.round((n + Number.EPSILON) * 100) / 100;
export const MINUTE_MS = 60_000;

/*
 * PER-MINUTE BILLING (Astrotalk-style).
 * The rate is per minute, and every *started* minute is charged in full:
 *   0:01 – 1:00 => 1 minute, 1:01 – 2:00 => 2 minutes, and so on.
 * Nothing is charged per second; the wallet moves only once per minute.
 */

/** Billed minutes for a session that has started (always ≥ 1). `billedElapsedMs` is demo-scaled time. */
export function billedMinutes(billedElapsedMs: number): number {
  return Math.max(1, Math.ceil(Math.max(0, billedElapsedMs) / MINUTE_MS - 1e-9));
}

/** Cost of one minute including GST. */
export const grossPerMinute = (rate: number, gstRate: number = GST_RATE) => round2(rate * (1 + gstRate));

/** Whole minutes the wallet can pay for (fee + GST). */
export function maxAffordableMinutes(balance: number, rate: number, gstRate: number = GST_RATE): number {
  if (rate <= 0) return 0;
  return Math.max(0, Math.floor(balance / (rate * (1 + gstRate)) + 1e-9));
}

/** A session can start only if the wallet covers `minMinutes` full minutes incl. GST. */
export function canStartSession(balance: number, rate: number, minMinutes: number, gstRate: number = GST_RATE): boolean {
  return rate > 0 && maxAffordableMinutes(balance, rate, gstRate) >= minMinutes;
}

/** Billed time (ms) at which the session must end because the next minute can't be paid for. */
export function sessionLimitMs(balance: number, rate: number, gstRate: number = GST_RATE): number {
  return maxAffordableMinutes(balance, rate, gstRate) * MINUTE_MS;
}

/** Billed time in ms for a wall-clock elapsed time at a given demo speed (30x => 2s = 1 min). */
export function billedMs(realMs: number, speed: number): number {
  return realMs * (speed === 1 ? 1 : 30);
}

export interface ReceiptCalc {
  billedMinutes: number; // whole minutes
  fee: number;
  gst: number;
  total: number;
}

export function receipt(rate: number, billedElapsedMs: number, gstRate: number = GST_RATE): ReceiptCalc {
  const mins = billedMinutes(billedElapsedMs);
  const fee = round2(rate * mins);
  const gst = round2(fee * gstRate);
  return { billedMinutes: mins, fee, gst, total: round2(fee + gst) };
}

export function receiptNo(now = Date.now()) {
  return `IE-${new Date(now).toISOString().slice(0, 10).replace(/-/g, "")}-${Math.floor(1000 + Math.random() * 9000)}`;
}
