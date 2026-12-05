/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Screenshot tour (sirf documentation harness): fictional "Demo Traders" books seed karke asli app
 * chalata hai, `.env` wale asli AI se baat karta hai, aur har screen ka PNG + annotation boxes
 * docs/screenshots/raw me likhta hai. `scripts/annotate.py` unpar numbered callouts banata hai.
 */
import type { BrowserWindow } from "electron";
import { writeFileSync } from "node:fs";
import type { ActionRegistry } from "./actions/registry.js";
import { dataOf } from "./result.js";
import { click, clickItem, evaluate, openFromGateway, pause, pressKey, setValue, waitFor, waitForTitle } from "./ui-driver.js";

const RAW = "docs/screenshots/raw";
const AI_TIMEOUT_MS = 150_000;

/** Annotation target: CSS selector, optionally text se filter; saare matches ka union box banta hai. */
interface Target {
  css: string;
  text?: string;
  label: string;
}

export function seedTour(registry: ActionRegistry): void {
  const run = <T,>(action: string, input?: unknown): T => dataOf<T>(registry.invoke(action, input), action);
  run("company.create", { name: "Demo Traders (fictional)", fyStart: "2026-04-01", booksBegin: "2026-04-01" });
  const groups = run<{ id: string; name: string }[]>("masters.groups.list");
  const ledger = (name: string, group: string, extra: Record<string, unknown> = {}): string =>
    run<{ id: string }>("masters.ledgers.create", { name, groupId: groups.find((g) => g.name === group)!.id, ...extra }).id;

  const cash = ledger("Cash", "Cash-in-Hand", { isCash: true, opening: 10_000_000 });
  const bank = ledger("Demo Bank", "Bank Accounts", { isBank: true, opening: 40_000_000 });
  ledger("Owner Capital", "Capital Account", { opening: -50_000_000 });
  const sales = ledger("Sales", "Sales Accounts");
  const purchases = ledger("Purchases", "Purchase Accounts");
  const rent = ledger("Office Rent", "Indirect Expenses");
  const salary = ledger("Salaries", "Indirect Expenses");
  const customer = ledger("Sample Customer", "Sundry Debtors", { billWise: true });
  const supplier = ledger("Sample Supplier", "Sundry Creditors", { billWise: true });
  run("masters.items.create", { name: "Sample Pen", unit: "NOS", gstRateBp: 1800, openingQty: 100_000, openingRate: 6_000 });

  const post = (type: string, date: string, dr: string, cr: string, amount: number, narration: string, bill?: object): void => {
    run("vouchers.post", {
      type,
      date,
      narration,
      entries: [
        { ledgerId: dr, dr: amount, cr: 0 },
        { ledgerId: cr, dr: 0, cr: amount },
      ],
      ...(bill !== undefined ? { bills: [bill] } : {}),
    });
  };
  const opened = (ledgerId: string, reference: string, amount: number, dueDate: string): object => ({
    ledgerId,
    type: "NEW",
    reference,
    amount,
    dueDate,
  });
  post("SALES", "2026-04-10", customer, sales, 11_800_000, "Invoice INV-101", opened(customer, "INV-101", 11_800_000, "2026-05-10"));
  post("RECEIPT", "2026-04-25", bank, customer, 5_000_000, "Part receipt", {
    ledgerId: customer,
    type: "AGAINST_REF",
    reference: "INV-101",
    amount: 5_000_000,
  });
  post("PURCHASE", "2026-04-28", purchases, supplier, 7_080_000, "Bill PB-7", opened(supplier, "PB-7", 7_080_000, "2026-05-28"));
  post("PAYMENT", "2026-05-01", rent, bank, 2_500_000, "May office rent");
  post("PAYMENT", "2026-05-31", salary, bank, 4_000_000, "May salaries");
  post("SALES", "2026-11-20", customer, sales, 5_900_000, "Invoice INV-102", opened(customer, "INV-102", 5_900_000, "2026-12-20"));
}

export async function runTour(
  window: BrowserWindow,
  shoot: (path: string) => Promise<void>,
  model: string,
): Promise<string> {
  const done: string[] = [];
  const snap = async (name: string, targets: Target[]): Promise<void> => {
    await pause(400);
    const layout = await evaluate<{ width: number; marks: unknown[] }>(window, measure(targets));
    await shoot(`${RAW}/${name}.png`);
    writeFileSync(`${RAW}/${name}.json`, `${JSON.stringify(layout, null, 2)}\n`);
    done.push(name);
  };
  const report = async (name: string, title: string, menu: string, targets: Target[]): Promise<void> => {
    await openFromGateway(window, { menu });
    await waitForTitle(window, title);
    await snap(name, targets);
  };
  const ask = async (prompt: string): Promise<void> => {
    await setValue(window, ".chat-form input", prompt);
    await click(window, ".chat-form button[type=submit]");
  };
  const turnEnded = "!document.body.innerText.includes('Thinking…') && document.querySelector('.approval') === null";

  await snap("01-gateway", [
    { css: ".menu-item", text: "Chart of Accounts", label: "Gateway menu: move with arrows, press Enter" },
    { css: ".nav-trigger", text: "Company", label: "K or Alt+F3: create or open a company" },
    { css: ".ai-trigger", label: "AI Setup: connect your own AI model" },
    { css: ".ai-cell", label: "I: AI Chat (grey until a model is connected)" },
  ]);

  await pressKey(window, "c");
  await waitFor(window, "document.querySelector('#company-name') !== null", "company form");
  await setValue(window, "#company-name", "My New Company");
  await snap("02-create-company", [
    { css: "#company-name", label: "Type the company name" },
    { css: "#company-fy", label: "Financial year start" },
    { css: "#company-books", label: "First date vouchers may carry" },
    { css: ".drawer .button.primary", label: "Accept to create it" },
  ]);
  await pressKey(window, "Escape");

  await report("03-chart", "Chart of Accounts", "Chart of Accounts", [
    { css: ".context", label: "Current screen and company; Esc goes back" },
  ]);
  await report("04-day-book", "Day Book", "Day Book", [{ css: "table", label: "Every voucher in date order" }]);
  await report("05-balance-sheet", "Balance Sheet", "Balance Sheet", [{ css: "dl.figures", label: "Computed live from posted vouchers; Difference must be 0.00" }]);
  await report("06-profit-and-loss", "Profit & Loss A/c", "Profit & Loss A/c", [{ css: "dl.figures", label: "Income, expenses and net result" }]);
  await report("07-bills", "Bills Receivable", "Bills Receivable / Payable", [
    { css: "table", label: "Open bills with due date and days overdue" },
  ]);

  await pressKey(window, "Escape");
  await click(window, ".ai-trigger");
  await waitFor(window, "document.querySelector('#ai-base') !== null", "AI setup");
  await click(window, ".drawer button[type=submit]");
  await waitFor(window, "document.querySelector('#ai-model') !== null", "model list", AI_TIMEOUT_MS);
  await setValue(window, "#ai-model", model);
  await evaluate(window, clickItem(".drawer button", "Connect & ping"));
  await waitFor(window, "document.querySelector('.ai-cell')?.disabled === false", "AI connected", AI_TIMEOUT_MS);
  await snap("08-ai-setup", [
    { css: "#ai-provider", label: "1. Choose the API format" },
    { css: "#ai-base", label: "2. Base URL (prefilled from .env)" },
    { css: "#ai-key", label: "3. API key (blank uses the saved or .env key)" },
    { css: "#ai-model", label: "4. Pick a model, then Connect & ping" },
    { css: ".ai-state", label: "Live status after a successful ping" },
  ]);

  await pressKey(window, "Escape");
  await pressKey(window, "i");
  await waitFor(window, "document.querySelector('.chat-form input') !== null", "AI chat");
  await ask("Which bills are still open, and how many days overdue is each? Keep it short, plain text, no tables.");
  await waitFor(window, turnEnded, "AI answer", AI_TIMEOUT_MS);
  await snap("09-ai-chat", [
    { css: ".chat-msg.user", label: "Ask in plain language" },
    { css: ".chat-msg.assistant .chat-text", label: "AI answer built from your own books" },
    { css: ".chat-meta", label: "Trace: which real actions the AI ran" },
  ]);

  await ask("Record a payment of office rent Rs 15,000 from Demo Bank dated 2026-12-01 with narration December rent.");
  await waitFor(window, "document.querySelector('.approval') !== null", "AI approval dialog", AI_TIMEOUT_MS);
  await snap("10-ai-approval", [
    { css: "#approval-title", label: "What the AI wants to do" },
    { css: ".approval-body ul", label: "Check date, ledgers and amounts" },
    { css: ".approval-reject", label: "Reject is the default (Enter or Esc)" },
    { css: ".approval-accept", label: "Nothing is written until you approve" },
  ]);
  await click(window, ".approval-accept");
  await waitFor(window, turnEnded, "AI confirms the entry", AI_TIMEOUT_MS);
  await snap("11-ai-done", [{ css: ".chat-msg.assistant:last-of-type", label: "Result after your approval" }]);

  await pressKey(window, "Escape");
  await waitFor(window, "document.querySelector('.chat-drawer') === null", "chat closes");
  await report("12-day-book-after", "Day Book", "Day Book", [
    { css: "tr", text: "December rent", label: "The approved AI entry, in the books" },
  ]);

  await pressKey(window, "Escape");
  await waitForTitle(window, "Gateway of Tally");
  await pressKey(window, "F1");
  await waitFor(window, "document.body.innerText.includes('MRN')", "help with ownership");
  await snap("13-help", [{ css: ".help-note", text: "Author", label: "Ownership and author details (F1)" }]);
  return done.join(",");
}

function measure(targets: Target[]): string {
  return `(() => {
    const marks = ${JSON.stringify(targets)}.map((target) => {
      const nodes = [...document.querySelectorAll(target.css)]
        .filter((node) => !target.text || node.innerText.includes(target.text));
      const node = nodes[nodes.length - 1];
      if (!node) return null;
      const r = node.getBoundingClientRect();
      return { x: r.x, y: r.y, w: r.width, h: r.height, label: target.label };
    }).filter(Boolean);
    return { width: window.innerWidth, height: window.innerHeight, marks };
  })()`;
}
