/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * AI ke writes ka gate: model books badalne wala action maange to pehle user ko saaf shabdon me
 * dikhao aur haan ka intezar karo. Allowlist sirf reads ki hai, isliye naya action apne aap
 * approval maangta hai (fail closed).
 */
import { formatIndian } from "@opentally/core";
import type { ActionRegistry } from "../actions/registry.js";
import { AgentError } from "./config.js";
import type { ApprovalRequest } from "./types.js";

export type { ApprovalRequest } from "./types.js";

export type Approve = (request: ApprovalRequest) => Promise<boolean>;

export const READ_ONLY_ACTIONS: readonly string[] = [
  "company.list",
  "company.current",
  "company.open",
  "company.close",
  "masters.groups.list",
  "masters.ledgers.list",
  "masters.items.list",
  "masters.godowns.list",
  "vouchers.list",
  "vouchers.get",
  "reports.trialBalance",
  "reports.balanceSheet",
  "reports.profitAndLoss",
  "reports.dayBook",
  "reports.ledger",
  "reports.stockSummary",
  "reports.outstandingBills",
  "reports.fiscalYear",
  "audit.list",
  "tally.preview",
  "tally.reconcile",
];

/** Read ho to seedha lautta hai; write ho to approval ke bina throw karta hai. */
export async function requireApproval(
  registry: ActionRegistry,
  action: string,
  input: unknown,
  approve: Approve | undefined,
): Promise<void> {
  if (READ_ONLY_ACTIONS.includes(action)) return;
  const before = currentCompany(registry);
  const request = describeWrite(registry, action, input, before?.name ?? "(no company open)");
  let approved = false;
  try {
    approved = approve !== undefined && (await approve(request)) === true;
  } catch {
    approved = false;
  }
  if (!approved) {
    throw new AgentError("agent.declined", "the user did not approve this change, so nothing was changed. Do not retry it.");
  }
  // Intezar ke dauran company badli ho to haan purani books ke liye thi.
  if (currentCompany(registry)?.id !== before?.id) {
    throw new AgentError("agent.stale", "the open company changed while waiting for approval, so nothing was changed.");
  }
}

function describeWrite(registry: ActionRegistry, action: string, input: unknown, company: string): ApprovalRequest {
  const data = asRecord(input);
  return {
    action,
    company,
    title: titleOf(registry, action, data),
    lines: linesOf(registry, data),
    raw: JSON.stringify(input ?? {}, null, 2),
  };
}

function titleOf(registry: ActionRegistry, action: string, data: Record<string, unknown>): string {
  if (action === "vouchers.post") return `Post a new ${String(data.type ?? "")} voucher`;
  if (action === "vouchers.alter" || action === "vouchers.reverse") {
    const voucher = asRecord(dataOrUndefined(registry, "vouchers.get", { id: data.id }));
    const name = voucher.number === undefined ? "an unknown voucher" : `${String(voucher.type)} voucher ${String(voucher.number)}`;
    return `${action === "vouchers.alter" ? "Alter" : "Reverse"} ${name}`;
  }
  const [, kind = "record"] = action.split(".");
  return action === "company.create" ? "Create a new company" : `Create a new ${kind.replace(/s$/, "")}`;
}

/** Jo input me hai wahi dikhta hai; ledger id ki jagah naam, paise ki jagah rupaye. */
function linesOf(registry: ActionRegistry, data: Record<string, unknown>): string[] {
  const ledgers = new Map(
    asList(dataOrUndefined(registry, "masters.ledgers.list")).map((row) => [String(row.id), String(row.name)]),
  );
  const ledgerName = (id: unknown): string => ledgers.get(String(id)) ?? `unknown ledger ${String(id)}`;
  const lines: string[] = [];
  for (const key of ["name", "date", "unit"]) {
    if (data[key] !== undefined) lines.push(`${capital(key)}: ${String(data[key])}`);
  }
  for (const entry of asList(data.entries)) {
    const debit = Number(entry.dr) > 0;
    lines.push(`${debit ? "Dr" : "Cr"}  ${ledgerName(entry.ledgerId)}  ${rupees(debit ? entry.dr : entry.cr)}`);
  }
  for (const bill of asList(data.bills)) {
    lines.push(`Bill ${String(bill.type)} ${String(bill.reference)}  ${ledgerName(bill.ledgerId)}  ${rupees(bill.amount)}`);
  }
  const movements = asList(data.stock).length;
  if (movements > 0) lines.push(`Stock movements: ${movements} (see exact request)`);
  if (data.narration !== undefined) lines.push(`Narration: ${String(data.narration)}`);
  return lines;
}

function rupees(value: unknown): string {
  return Number.isSafeInteger(value) ? `₹${formatIndian(value as number)}` : `invalid amount ${String(value)}`;
}

function currentCompany(registry: ActionRegistry): { id: string; name: string } | undefined {
  const data = dataOrUndefined(registry, "company.current");
  return typeof data === "object" && data !== null ? (data as { id: string; name: string }) : undefined;
}

function dataOrUndefined(registry: ActionRegistry, action: string, input?: unknown): unknown {
  const result = registry.invoke(action, input);
  return result.ok ? result.data : undefined;
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {};
}

function asList(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.map(asRecord) : [];
}

function capital(word: string): string {
  return word.charAt(0).toUpperCase() + word.slice(1);
}
