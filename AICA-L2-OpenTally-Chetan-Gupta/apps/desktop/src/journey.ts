/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Journey check: temp company seed + live renderer par screen-by-screen assertions.
 * Yahan sirf test harness hai — koi app path isse nahi guzarta. Har screen ka PNG bhi save hota hai.
 */
import type { BrowserWindow } from "electron";
import type { ActionRegistry } from "./actions/registry.js";
import { startFakeModel } from "./fake-model.js";
import { dataOf } from "./result.js";
import { click, clickItem, evaluate, openFromGateway, pause, pressKey, setValue, waitFor, waitForTitle, WAIT_POLL_MS } from "./ui-driver.js";


export interface JourneyOptions {
  /** PNG save karta hai; main capture/retry/cap handle karta hai. */
  shoot(path: string): Promise<void>;
  voucherCount(): number;
  ledgers(): { id: string; name: string }[];
}

type Navigation = { menu: string } | { popover: string };

interface ScreenCheck {
  name: string;
  /** Context bar title: iska intezar render ke liye readiness signal hai. */
  title: string;
  navigate: Navigation | null;
  file: string;
  /** [pattern, kya missing hai] — normalized innerText par match hota hai. */
  patterns: [RegExp, string][];
}

// Amounts seed se hi aate hain: Cash -44, Rent 44, Pen 10 NOS @ 600.00.
const SCREENS: ScreenCheck[] = [
  {
    name: "gateway",
    title: "Gateway of Tally",
    navigate: null,
    file: "journey-gateway.png",
    patterns: [
      [/journey co/, "company row"],
      [/© 2026 ca chetan gupta\. all rights reserved\./, "ownership watermark"],
      [/1-apr-26 to 31-mar-27/, "current period"],
      [/5-apr-26/, "last entry date"],
    ],
  },
  {
    name: "chart",
    title: "Chart of Accounts",
    navigate: { menu: "Chart of Accounts" },
    file: "journey-chart.png",
    patterns: [
      [/groups \(28\)/, "group count"],
      [/ledgers \(2\)/, "ledger count"],
      [/cash cash-in-hand/, "Cash ledger row"],
      [/rent indirect expenses/, "Rent ledger row"],
    ],
  },
  {
    name: "daybook",
    title: "Day Book",
    navigate: { menu: "Day Book" },
    file: "journey-daybook.png",
    patterns: [
      [/5-apr-26/, "voucher date"],
      [/payment/, "voucher type"],
      [/44\.00/, "voucher amount"],
      [/journey test/, "narration"],
    ],
  },
  {
    name: "balance-sheet",
    title: "Balance Sheet",
    navigate: { menu: "Balance Sheet" },
    file: "journey-balance-sheet.png",
    patterns: [
      [/assets -44\.00/, "assets"],
      [/liabilities 0\.00/, "liabilities"],
      [/profit & loss a\/c -44\.00/, "P&L balance"],
      [/difference 0\.00/, "tally difference"],
    ],
  },
  {
    name: "profit-and-loss",
    title: "Profit & Loss A/c",
    navigate: { menu: "Profit & Loss A/c" },
    file: "journey-profit-and-loss.png",
    patterns: [
      [/income 0\.00/, "income"],
      [/expenses 44\.00/, "expenses"],
      [/net profit -44\.00/, "net profit"],
    ],
  },
  {
    name: "stock-summary",
    title: "Stock Summary",
    navigate: { menu: "Stock Summary" },
    file: "journey-stock-summary.png",
    patterns: [[/pen nos 10 600\.00/, "stock row"]],
  },
  {
    name: "trial-balance",
    title: "Trial Balance",
    navigate: { popover: "Trial Balance" },
    file: "journey-trial-balance.png",
    patterns: [
      [/cash 0\.00 0\.00 44\.00 -44\.00/, "Cash row"],
      [/rent 0\.00 44\.00 0\.00 44\.00/, "Rent row"],
      [/difference 0\.00/, "tally difference"],
    ],
  },
];

/** Temp company + masters + ek payment; window banne se pehle chalta hai. */
export function seedJourney(registry: ActionRegistry): void {
  const run = <T,>(action: string, input?: unknown): T => dataOf<T>(registry.invoke(action, input), action);
  run("company.create", { name: "Journey Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" });

  const groups = run<{ id: string; name: string }[]>("masters.groups.list");
  const groupId = (name: string): string => {
    const group = groups.find((candidate) => candidate.name === name);
    if (!group) throw new Error(`journey: seeded group ${name} missing`);
    return group.id;
  };
  const cash = run<{ id: string }>("masters.ledgers.create", {
    name: "Cash",
    groupId: groupId("Cash-in-Hand"),
    isCash: true,
  }).id;
  const rent = run<{ id: string }>("masters.ledgers.create", {
    name: "Rent",
    groupId: groupId("Indirect Expenses"),
  }).id;
  run("masters.items.create", {
    name: "Pen",
    unit: "NOS",
    gstRateBp: 1800,
    // 10 units @ ₹60: Stock Summary me closing 10 NOS / ₹600.00.
    openingQty: 10_000,
    openingRate: 6_000,
  });
  run("vouchers.post", {
    type: "PAYMENT",
    date: "2026-04-05",
    narration: "Journey test",
    entries: [
      { ledgerId: rent, dr: 4400, cr: 0 },
      { ledgerId: cash, dr: 0, cr: 4400 },
    ],
  });
}

export async function checkJourney(window: BrowserWindow, options: JourneyOptions): Promise<string> {
  await checkAltShortcuts(window);
  await checkAiGate(window);
  for (const screen of SCREENS) {
    if (screen.navigate !== null) await openFromGateway(window, screen.navigate);
    await waitForTitle(window, screen.title);
    const text = normalize(await body(window));
    await options.shoot(`Target/screenshots/${screen.file}`);
    for (const [pattern, reason] of screen.patterns) {
      if (!pattern.test(text)) {
        throw new Error(`${screen.name}: ${reason} missing; body=${text.slice(0, 300)}`);
      }
    }
  }
  await checkAiApproval(window, options);
  return [...SCREENS.map((screen) => screen.name), "ai-approval"].join(",");
}

/** AI chat tabhi live hona chahiye jab model connected ho; setup panel hamesha khulta hai. */
async function checkAiGate(window: BrowserWindow): Promise<void> {
  await waitFor(
    window,
    "document.querySelector('.ai-cell')?.disabled === true",
    "AI chat greyed out without a connection",
  );
  await evaluate(window, "document.querySelector('.ai-trigger').click()");
  await waitFor(
    window,
    "document.querySelector('.drawer h2')?.innerText.trim() === 'AI Setup'",
    "AI setup panel",
  );
  await evaluate(window, "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))");
  await waitFor(window, "document.querySelector('.drawer h2') === null", "AI setup close");

  // `I` sirf AI Chat advertise karta hai, aur bina connection ke press karne par kuch nahi khulta.
  const advertised = await evaluate<number>(
    window,
    "[...document.querySelectorAll('button')].filter((node) => /^\s*I:/.test(node.innerText)).length",
  );
  if (advertised !== 1) throw new Error(`journey: expected one "I:" shortcut, found ${advertised}`);
  await evaluate(window, "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'i' }))");
  // Negative check: React ko render ka mauka do, phir confirm karo ki chat nahi khula.
  await pause(WAIT_POLL_MS * 3);
  const opened = await evaluate<boolean>(
    window,
    "[...document.querySelectorAll('h2')].some((node) => node.innerText.trim() === 'AI Chat')",
  );
  if (opened) throw new Error("journey: I opened AI chat without a connection");
}

/**
 * Connected AI (local nakli model, sirf harness) se ek write: dialog aana chahiye, focus Reject par,
 * Esc se kuch na badle, aur Approve par hi voucher bane.
 */
async function checkAiApproval(window: BrowserWindow, options: JourneyOptions): Promise<void> {
  const model = await startFakeModel(options.ledgers);
  try {
    await pressKey(window, "Escape");
    await click(window, ".ai-trigger");
    await waitFor(window, "document.querySelector('#ai-base') !== null", "AI setup form");
    await setValue(window, "#ai-base", model.url);
    await setValue(window, "#ai-key", "journey-fixture-key");
    await click(window, ".drawer button[type=submit]");
    await waitFor(window, "document.querySelector('#ai-model') !== null", "model list");
    await evaluate(window, clickItem(".drawer button", "Connect & ping"));
    await waitFor(window, "document.querySelector('.ai-cell')?.disabled === false", "AI connected");
    await pressKey(window, "Escape");
    await pressKey(window, "i");
    await waitFor(window, "document.querySelector('.chat-form input') !== null", "I opens AI chat when connected");

    for (const approve of [false, true]) {
      const before = options.voucherCount();
      await setValue(window, ".chat-form input", "record rent");
      await click(window, ".chat-form button[type=submit]");
      await waitFor(window, "document.querySelector('.approval') !== null", "approval dialog");
      await waitFor(window, "document.activeElement?.classList.contains('approval-reject') ?? false", "focus on Reject");
      if (options.voucherCount() !== before) throw new Error("journey: AI wrote before approval");
      await options.shoot(`Target/screenshots/journey-ai-approval.png`);
      if (approve) await click(window, ".approval-accept");
      // Asli keyboard jaisa: event focused button se bubble hota hai, tabhi dialog ka capture pehle chalta hai.
      else
        await evaluate(
          window,
          "document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))",
        );
      await waitFor(window, "document.querySelector('.approval') === null", "approval closes");
      await waitFor(window, "document.querySelector('.chat-form input') !== null", `chat stays open after approve=${approve}`);
      await waitFor(window, "!document.body.innerText.includes('Thinking…')", "AI turn ends");
      const expected = before + (approve ? 1 : 0);
      if (options.voucherCount() !== expected) throw new Error(`journey: expected ${expected} vouchers after approve=${approve}`);
    }
    await pressKey(window, "Escape");
    await waitFor(window, "document.querySelector('.chat-drawer') === null", "Esc closes AI chat");
  } finally {
    await model.close();
  }
}

/** Alt shortcuts live renderer me: Alt+F find par focus, Alt+C/Alt+F3 company overlay. */
async function checkAltShortcuts(window: BrowserWindow): Promise<void> {
  await evaluate(window, "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'f', altKey: true }))");
  await waitFor(window, "document.activeElement?.classList.contains('find') ?? false", "Alt+F search focus");
  await evaluate(window, "document.activeElement?.blur()");

  for (const key of ["c", "F3"]) {
    await evaluate(window, `window.dispatchEvent(new KeyboardEvent('keydown', { key: ${JSON.stringify(key)}, altKey: true }))`);
    await waitFor(
      window,
      "document.querySelector('.popover-head')?.innerText.trim() === 'Company'",
      `Alt+${key} company menu`,
    );
    await evaluate(window, "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))");
    await waitFor(window, "document.querySelector('.popover-head') === null", `Alt+${key} menu close`);
  }
}

function body(window: BrowserWindow): Promise<string> {
  return evaluate<string>(window, "document.body.innerText");
}

/** innerText me line breaks/tabs hote hain; patterns ke liye ek space me normalize karo. */
function normalize(text: string): string {
  return text.replace(/\s+/g, " ").trim().toLowerCase();
}
