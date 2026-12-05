/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Universal tool catalog: har registry action ek schema-validated tool ban jata hai. Naam me dot
 * allowed nahi hota (OpenAI function names), isliye `vouchers.post` -> `tally__vouchers__post`.
 * Wrapper patla hai — tool wahi action invoke karta hai jo UI karta hai, isliye state ek hi rehta hai.
 */
import type { JsonSchema, JsonSchemaProperty, ToolSpec } from "./types.js";

export const NAV_TOOL = "ui__navigate";
export const NAV_SCREENS = [
  "gateway",
  "chart",
  "dayBook",
  "trialBalance",
  "balanceSheet",
  "profitAndLoss",
  "stockSummary",
  "outstandingBills",
] as const;
export type NavScreen = (typeof NAV_SCREENS)[number];

export function actionToolName(action: string): string {
  return `tally__${action.replace(/\./g, "__")}`;
}

export function actionOfTool(toolName: string): string | undefined {
  if (!toolName.startsWith("tally__")) return undefined;
  return toolName.slice("tally__".length).replace(/__/g, ".");
}

type Prop = JsonSchemaProperty;

const str = (description: string, extra: Partial<Prop> = {}): Prop => ({ type: "string", description, ...extra });
const int = (description: string): Prop => ({ type: "integer", description });
const bool = (description: string): Prop => ({ type: "boolean", description });

const PERIOD = {
  from: str("Period start, YYYY-MM-DD"),
  to: str("Period end, YYYY-MM-DD"),
};

const ENTRY_ITEM: Prop = {
  type: "object",
  properties: { ledgerId: str("Ledger id"), dr: int("Debit paise (0 if credit)"), cr: int("Credit paise (0 if debit)") },
  required: ["ledgerId", "dr", "cr"],
};

const STOCK_ITEM: Prop = {
  type: "object",
  properties: {
    itemId: str("Stock item id"),
    godownId: str("Godown id"),
    direction: str("IN or OUT", { enum: ["IN", "OUT"] }),
    qty: int("Quantity in milli-units (2.5 => 2500)"),
    rate: int("Per-unit rate in paise"),
  },
  required: ["itemId", "godownId", "direction", "qty", "rate"],
};

const BILL_ITEM: Prop = {
  type: "object",
  properties: {
    ledgerId: str("Bill-wise party ledger id"),
    type: str("NEW, AGAINST_REF, ADVANCE, ON_ACCOUNT or OPENING", {
      enum: ["NEW", "AGAINST_REF", "ADVANCE", "ON_ACCOUNT", "OPENING"],
    }),
    reference: str("Bill reference; settlements use the same reference"),
    amount: int("Allocated amount in paise (positive)"),
    billDate: str("Optional bill date YYYY-MM-DD; defaults to the voucher date"),
    dueDate: str("Optional due date YYYY-MM-DD"),
  },
  required: ["ledgerId", "type", "reference", "amount"],
};

interface ActionDoc {
  description: string;
  parameters: JsonSchema;
}

function schema(properties: Record<string, JsonSchemaProperty>, required: string[] = []): JsonSchema {
  return required.length > 0
    ? { type: "object", properties, required, additionalProperties: false }
    : { type: "object", properties, additionalProperties: false };
}

const EMPTY = schema({});

/** Har action ka contract; missing action generic (open) schema se register hota hai, chhupta nahi. */
const DOCS: Record<string, ActionDoc> = {
  "company.list": { description: "List companies in the data folder.", parameters: EMPTY },
  "company.create": {
    description: "Create a new company with its chart of accounts.",
    parameters: schema(
      {
        name: str("Company name"),
        fyStart: str("Financial year start, YYYY-MM-DD"),
        booksBegin: str("Books beginning, YYYY-MM-DD"),
        gstin: str("Optional GSTIN"),
        stateCode: str("Optional two-digit state code"),
      },
      ["name", "fyStart", "booksBegin"],
    ),
  },
  "company.open": {
    description: "Open a company by id; every company-scoped tool needs this first.",
    parameters: schema({ id: str("Company id from company.list") }, ["id"]),
  },
  "company.close": { description: "Close the open company.", parameters: EMPTY },
  "company.current": { description: "Return the open company, if any.", parameters: EMPTY },
  "masters.groups.list": { description: "List account groups.", parameters: EMPTY },
  "masters.groups.create": {
    description: "Create a group. A primary group needs a nature; a subgroup needs parentId.",
    parameters: schema({
      name: str("Group name"),
      nature: str("ASSETS, LIABILITIES, INCOME or EXPENSES", {
        enum: ["ASSETS", "LIABILITIES", "INCOME", "EXPENSES"],
      }),
      parentId: str("Optional parent group id for a subgroup"),
    }, ["name"]),
  },
  "masters.ledgers.list": { description: "List ledgers.", parameters: EMPTY },
  "masters.ledgers.create": {
    description: "Create a ledger. Set billWise=true to enable bill-wise tracking on a party ledger.",
    parameters: schema(
      {
        name: str("Ledger name"),
        groupId: str("Group id from masters.groups.list"),
        opening: int("Signed opening balance in paise (debit positive)"),
        isBank: bool("Bank ledger?"),
        isCash: bool("Cash ledger?"),
        billWise: bool("Maintain balances bill-by-bill?"),
        gstin: str("Optional GSTIN"),
      },
      ["name", "groupId"],
    ),
  },
  "masters.items.list": { description: "List stock items.", parameters: EMPTY },
  "masters.items.create": {
    description: "Create a stock item.",
    parameters: schema(
      {
        name: str("Item name"),
        unit: str("Unit", { enum: ["NOS", "KG", "GMS", "LTR", "MTR", "BOX", "DOZ", "PKT"] }),
        hsn: str("Optional HSN 4-8 digits"),
        gstRateBp: int("GST rate in basis points (18% => 1800)"),
        openingQty: int("Opening quantity in milli-units"),
        openingRate: int("Opening rate in paise per unit"),
      },
      ["name", "unit"],
    ),
  },
  "masters.godowns.list": { description: "List godowns.", parameters: EMPTY },
  "masters.godowns.create": {
    description: "Create a godown.",
    parameters: schema({ name: str("Godown name") }, ["name"]),
  },
  "vouchers.list": {
    description: "List live vouchers, optionally in a date range.",
    parameters: schema({ from: PERIOD.from, to: PERIOD.to }),
  },
  "vouchers.get": {
    description: "Read one voucher by id.",
    parameters: schema({ id: str("Voucher id") }, ["id"]),
  },
  "vouchers.post": {
    description:
      "Post a balanced voucher. Debits must equal credits to the paisa. bills are optional bill-wise allocations on bill-wise ledgers.",
    parameters: schema(
      {
        type: str("Voucher type", {
          enum: ["SALES", "PURCHASE", "PAYMENT", "RECEIPT", "CONTRA", "JOURNAL", "CREDIT_NOTE", "DEBIT_NOTE", "STOCK_JOURNAL"],
        }),
        date: str("Voucher date, YYYY-MM-DD"),
        number: str("Optional manual number; allocated from the sequence if omitted"),
        narration: str("Optional narration"),
        entries: { type: "array", description: "Ledger entries", items: ENTRY_ITEM },
        stock: { type: "array", description: "Optional stock movements", items: STOCK_ITEM },
        bills: { type: "array", description: "Optional bill allocations", items: BILL_ITEM },
      },
      ["type", "date", "entries"],
    ),
  },
  "vouchers.alter": {
    description: "Alter a posted voucher; creates a new revision and keeps the old one as history.",
    parameters: schema(
      {
        id: str("Voucher id"),
        changes: {
          type: "object",
          description: "At least one of date, narration, entries, stock, bills",
          properties: {
            date: str("New date YYYY-MM-DD"),
            narration: str("New narration"),
            entries: { type: "array", items: ENTRY_ITEM },
            stock: { type: "array", items: STOCK_ITEM },
            bills: { type: "array", items: BILL_ITEM },
          },
        },
      },
      ["id", "changes"],
    ),
  },
  "vouchers.reverse": {
    description: "Reverse a posted voucher by posting its mirror image.",
    parameters: schema({ id: str("Voucher id"), date: str("Optional reversal date"), narration: str("Optional narration") }, ["id"]),
  },
  "reports.trialBalance": { description: "Trial balance for a period.", parameters: schema(PERIOD, ["from", "to"]) },
  "reports.balanceSheet": { description: "Balance sheet as on a date.", parameters: schema({ asOf: str("As-on date YYYY-MM-DD") }, ["asOf"]) },
  "reports.profitAndLoss": { description: "Profit & loss for a period.", parameters: schema(PERIOD, ["from", "to"]) },
  "reports.dayBook": { description: "Day book for a period.", parameters: schema(PERIOD, ["from", "to"]) },
  "reports.ledger": {
    description: "Ledger statement for one ledger and period.",
    parameters: schema({ ledgerId: str("Ledger id"), ...PERIOD }, ["ledgerId", "from", "to"]),
  },
  "reports.stockSummary": { description: "Stock summary as on a date.", parameters: schema({ asOf: str("As-on date YYYY-MM-DD") }, ["asOf"]) },
  "reports.outstandingBills": {
    description: "Bills receivable and payable with ageing as on a date.",
    parameters: schema({ asOf: str("As-on date YYYY-MM-DD") }, ["asOf"]),
  },
  "reports.fiscalYear": { description: "Current company financial year period.", parameters: EMPTY },
  "audit.list": { description: "Read the append-only audit trail.", parameters: schema({ limit: int("Maximum rows (1-10000)") }) },
  "tally.preview": {
    description: "Preview a Tally XML export file without writing anything.",
    parameters: schema({ path: str("File path") }, ["path"]),
  },
  "tally.reconcile": {
    description: "Read-only reconcile of a Tally XML export against the open company.",
    parameters: schema(
      {
        path: str("File path"),
        identity: str("Voucher identity", { enum: ["number-date-type", "number-date"] }),
      },
      ["path"],
    ),
  },
};

/** Registry actions se tool list; order stable (name sort) taaki prompt cache aur tests deterministic rahein. */
export function buildActionTools(actions: readonly { name: string; title: string; requiresCompany: boolean }[]): ToolSpec[] {
  return actions
    .map((action) => {
      const doc = DOCS[action.name];
      return {
        name: actionToolName(action.name),
        description:
          doc?.description ??
          `${action.title}. Registry action ${action.name}${action.requiresCompany ? " (needs an open company)" : ""}.`,
        parameters: doc?.parameters ?? { type: "object", properties: {}, additionalProperties: true },
      } satisfies ToolSpec;
    })
    .sort((a, b) => a.name.localeCompare(b.name));
}

export function navigateTool(): ToolSpec {
  return {
    name: NAV_TOOL,
    description: "Move the application window to an existing screen.",
    parameters: schema({ screen: str("Screen to show", { enum: [...NAV_SCREENS] }) }, ["screen"]),
  };
}
