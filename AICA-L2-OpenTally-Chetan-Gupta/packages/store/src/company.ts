/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Company lifecycle: ek company = ek folder + ek SQLite database, isliye backup sirf folder copy hai.
 * Naye company ke saath 28 predefined groups aur "Main Location" godown usi transaction me seed hote hain.
 */
import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, rmSync } from "node:fs";
import { join } from "node:path";
import type { DatabaseSync } from "node:sqlite";
import type {
  BalanceSheet,
  Company,
  DateRange,
  DayBookRow,
  Godown,
  Group,
  Ledger,
  LedgerStatement,
  PostingsState,
  ProfitAndLoss,
  StockItem,
  StockSummaryRow,
  TrialBalance,
} from "@opentally/core";
import { appendAudit, listAudit, type AuditEntry, type AuditMoment } from "./audit.js";
import { openDatabase, transaction } from "./db.js";
import { StoreError } from "./errors.js";
import { migrate } from "./migrations.js";
import { PREDEFINED_GROUPS } from "./predefined-groups.js";
import {
  createGodown,
  createGroup,
  createLedger,
  createStockItem,
  listGodowns,
  listGroups,
  listLedgers,
  listStockItems,
  type CreateGodownInput,
  type CreateGroupInput,
  type CreateLedgerInput,
  type CreateStockItemInput,
} from "./repository.js";
import { normalizeGstin, requireIsoDate, requireName } from "./validate.js";
import {
  alterVoucher,
  getVoucher,
  listVouchers,
  postVoucher,
  reverseVoucher,
  type AlterVoucherInput,
  type ReverseVoucherOptions,
  type VoucherDraft,
  type VoucherRecord,
} from "./vouchers.js";
import type { OutstandingBillsReport } from "./bills.js";
import {
  balanceSheet,
  dayBook,
  fiscalYearPeriod,
  ledgerStatement,
  loadPostings,
  outstandingBills,
  profitAndLoss,
  stockSummary,
  trialBalance,
} from "./reports.js";

export const DEFAULT_GODOWN = "Main Location";

export interface CreateCompanyInput {
  name: string;
  /** Financial year start, YYYY-MM-DD. */
  fyStart: string;
  /** Books beginning, YYYY-MM-DD. */
  booksBegin: string;
  gstin?: string;
  stateCode?: string;
}

export interface CompanySummary {
  id: string;
  name: string;
  fyStart: string;
  booksBegin: string;
  /** Absolute path of the company folder. */
  folder: string;
  dbPath: string;
}

export interface StoreOptions {
  /** Audit log me kaun likha — default "system". */
  actor?: string;
  /** Test ke liye injectable clock; default real time. */
  now?: () => Date;
  /**
   * Ek hi user action ke saare audit rows ko jodne wala trace id. Registry ise per invoke set karta
   * hai; na diya jaye to har moment apna random id banata hai (purana behaviour).
   */
  traceId?: () => string;
  /** Migration SQL folder override (bundled app isme apna copied folder deta hai). */
  migrationsDir?: string;
}

interface ResolvedOptions {
  actor: string;
  now: () => Date;
  traceId: () => string;
  migrationsDir: string | undefined;
}

/**
 * Ek company ka poora handle. Repositories bound hain, isliye UI/CLI ko db ya SQL kabhi nahi chhuna padta.
 * `db` sirf store-level tests aur maintenance ke liye exposed hai.
 */
export interface CompanyHandle {
  readonly company: Company;
  readonly dataRoot: string;
  readonly folder: string;
  readonly dbPath: string;
  readonly db: DatabaseSync;
  readonly groups: {
    list(): Group[];
    create(input: CreateGroupInput): Group;
  };
  readonly ledgers: {
    list(): Ledger[];
    create(input: CreateLedgerInput): Ledger;
  };
  readonly items: {
    list(): StockItem[];
    create(input: CreateStockItemInput): StockItem;
  };
  readonly godowns: {
    list(): Godown[];
    create(input: CreateGodownInput): Godown;
  };
  readonly vouchers: {
    post(input: VoucherDraft): VoucherRecord;
    alter(id: string, changes: AlterVoucherInput): VoucherRecord;
    reverse(id: string, options?: ReverseVoucherOptions): VoucherRecord;
    get(id: string): VoucherRecord | undefined;
    list(range?: DateRange): VoucherRecord[];
  };
  readonly reports: {
    trialBalance(period: DateRange): TrialBalance;
    balanceSheet(asOf: string): BalanceSheet;
    profitAndLoss(period: DateRange): ProfitAndLoss;
    dayBook(period: DateRange): DayBookRow[];
    ledger(ledgerId: string, period: DateRange): LedgerStatement;
    stockSummary(asOf: string): StockSummaryRow[];
    outstandingBills(asOf: string): OutstandingBillsReport;
    fiscalYearPeriod(): DateRange;
  };
  readonly audit: {
    list(limit?: number): AuditEntry[];
  };
  /** Reports ke liye poora master snapshot; vouchers M2 me judenge. */
  readState(): PostingsState;
  close(): void;
}

interface CompanyRow {
  id: string;
  name: string;
  fy_start: string;
  books_begin: string;
  gstin: string | null;
  state_code: string | null;
  currency: string;
}

export function createCompany(
  dataRoot: string,
  input: CreateCompanyInput,
  options: StoreOptions = {},
): CompanyHandle {
  const resolved = resolveOptions(options);
  const fields = validateCompanyInput(input);

  mkdirSync(dataRoot, { recursive: true });
  const existing = listCompanies(dataRoot);
  if (existing.some((summary) => summary.name.toLowerCase() === fields.name.toLowerCase())) {
    throw new StoreError("company.duplicate", `a company named "${fields.name}" already exists in ${dataRoot}`, {
      field: "name",
    });
  }

  const id = randomUUID();
  const folder = freeFolder(dataRoot, fields.name);
  mkdirSync(folder);
  const db = openDatabase(join(folder, "company.db"));

  try {
    const at = resolved.now().toISOString();
    migrate(db, resolved.migrationsDir);
    const company: Company = {
      id,
      name: fields.name,
      fyStart: fields.fyStart,
      booksBegin: fields.booksBegin,
      currency: "INR",
      ...(fields.gstin ? { gstin: fields.gstin } : {}),
      ...(fields.stateCode ? { stateCode: fields.stateCode } : {}),
    };
    const moment: AuditMoment = { at, actor: resolved.actor, traceId: resolved.traceId() };

    transaction(db, () => {
      db.prepare(
        `INSERT INTO company (id, name, fy_start, books_begin, gstin, state_code, currency, created_at, updated_at)
         VALUES (?, ?, ?, ?, ?, ?, 'INR', ?, ?)`,
      ).run(id, company.name, company.fyStart, company.booksBegin, fields.gstin ?? null, fields.stateCode ?? null, at, at);

      appendAudit(db, { ...moment, action: "create", entityType: "company", entityId: id, after: company });

      const groupIdByName = new Map<string, string>();
      for (const seed of PREDEFINED_GROUPS) {
        const parentId = seed.parent === null ? null : groupIdByName.get(seed.parent);
        if (seed.parent !== null && parentId === undefined) {
          throw new StoreError("seed.group", `predefined group ${seed.parent} must be seeded before ${seed.name}`);
        }
        const groupId = randomUUID();
        db.prepare("INSERT INTO groups (id, name, nature, parent_id, is_primary) VALUES (?, ?, ?, ?, ?)").run(
          groupId,
          seed.name,
          seed.nature,
          parentId ?? null,
          seed.isPrimary ? 1 : 0,
        );
        groupIdByName.set(seed.name, groupId);
        appendAudit(db, {
          ...moment,
          action: "create",
          entityType: "group",
          entityId: groupId,
          after: { id: groupId, name: seed.name, nature: seed.nature, parentId: parentId ?? null, isPrimary: seed.isPrimary },
        });
      }

      createGodown(db, { name: DEFAULT_GODOWN }, moment);
    });

    return makeHandle(company, dataRoot, folder, db, resolved);
  } catch (error) {
    try {
      db.close();
    } finally {
      // Aadha bana folder chhodna galat hoga — wapas list me dikhega aur duplicate naam block karega.
      rmSync(folder, { recursive: true, force: true });
    }
    throw error;
  }
}

export function openCompany(dataRoot: string, companyId: string, options: StoreOptions = {}): CompanyHandle {
  const resolved = resolveOptions(options);

  for (const folder of companyFolders(dataRoot)) {
    const dbPath = join(folder, "company.db");
    const probe = openDatabase(dbPath, { readOnly: true });
    const company = (() => {
      try {
        return readCompany(probe);
      } finally {
        probe.close();
      }
    })();
    if (company.id !== companyId) continue;

    const db = openDatabase(dbPath);
    try {
      migrate(db, resolved.migrationsDir);
      return makeHandle(readCompany(db), dataRoot, folder, db, resolved);
    } catch (error) {
      db.close();
      throw error;
    }
  }

  throw new StoreError("company.not-found", `company ${companyId} was not found in ${dataRoot}`);
}

export function listCompanies(dataRoot: string): CompanySummary[] {
  const summaries = companyFolders(dataRoot).map((folder) => {
    const dbPath = join(folder, "company.db");
    const db = openDatabase(dbPath, { readOnly: true });
    try {
      const company = readCompany(db);
      return {
        id: company.id,
        name: company.name,
        fyStart: company.fyStart,
        booksBegin: company.booksBegin,
        folder,
        dbPath,
      };
    } finally {
      db.close();
    }
  });
  return summaries.sort((a, b) => a.name.localeCompare(b.name));
}

// ---------- internals ----------

function resolveOptions(options: StoreOptions): ResolvedOptions {
  return {
    actor: options.actor ?? "system",
    now: options.now ?? (() => new Date()),
    traceId: options.traceId ?? (() => randomUUID()),
    migrationsDir: options.migrationsDir,
  };
}

function validateCompanyInput(input: CreateCompanyInput): {
  name: string;
  fyStart: string;
  booksBegin: string;
  gstin: string | undefined;
  stateCode: string | undefined;
} {
  const name = requireName(input.name, "company");
  const fyStart = requireIsoDate(input.fyStart, "company", "fyStart");
  const booksBegin = requireIsoDate(input.booksBegin, "company", "booksBegin");
  const gstin =
    input.gstin === undefined || input.gstin.trim() === "" ? undefined : normalizeGstin(input.gstin, "company");

  let stateCode: string | undefined;
  if (input.stateCode !== undefined && input.stateCode.trim() !== "") {
    stateCode = input.stateCode.trim();
    if (!/^\d{2}$/.test(stateCode)) {
      throw new StoreError("company.stateCode", "state code must be two digits", { field: "stateCode" });
    }
  }

  return { name, fyStart, booksBegin, gstin, stateCode };
}

function companyFolders(dataRoot: string): string[] {
  if (!existsSync(dataRoot)) return [];
  return readdirSync(dataRoot, { withFileTypes: true })
    .filter((entry) => entry.isDirectory() && existsSync(join(dataRoot, entry.name, "company.db")))
    .map((entry) => join(dataRoot, entry.name));
}

function readCompany(db: DatabaseSync): Company {
  const row = db
    .prepare("SELECT id, name, fy_start, books_begin, gstin, state_code, currency FROM company LIMIT 1")
    .get() as unknown as CompanyRow | undefined;
  if (!row) throw new StoreError("company.missing", "this database has no company record");
  if (row.currency !== "INR") {
    throw new StoreError("schema.corrupt", `unsupported currency "${row.currency}"`);
  }
  return {
    id: row.id,
    name: row.name,
    fyStart: row.fy_start,
    booksBegin: row.books_begin,
    currency: "INR",
    ...(row.gstin ? { gstin: row.gstin } : {}),
    ...(row.state_code ? { stateCode: row.state_code } : {}),
  };
}

function freeFolder(dataRoot: string, name: string): string {
  const base = slugify(name);
  let candidate = base;
  let counter = 2;
  while (existsSync(join(dataRoot, candidate))) {
    candidate = `${base}-${counter}`;
    counter += 1;
  }
  return join(dataRoot, candidate);
}

/** Folder name: lowercase ASCII slug; Hindi/other script naam ho to "company" fallback. */
function slugify(name: string): string {
  const base = name
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);
  return base.length > 0 ? base : "company";
}

function makeHandle(
  company: Company,
  dataRoot: string,
  folder: string,
  db: DatabaseSync,
  options: ResolvedOptions,
): CompanyHandle {
  const moment = (): AuditMoment => ({
    at: options.now().toISOString(),
    actor: options.actor,
    traceId: options.traceId(),
  });

  return {
    company,
    dataRoot,
    folder,
    dbPath: join(folder, "company.db"),
    db,
    groups: {
      list: () => listGroups(db),
      create: (input) => createGroup(db, input, moment()),
    },
    ledgers: {
      list: () => listLedgers(db),
      create: (input) => createLedger(db, input, moment()),
    },
    items: {
      list: () => listStockItems(db),
      create: (input) => createStockItem(db, input, moment()),
    },
    godowns: {
      list: () => listGodowns(db),
      create: (input) => createGodown(db, input, moment()),
    },
    vouchers: {
      post: (input) => postVoucher(db, company, input, moment()),
      alter: (id, changes) => alterVoucher(db, company, id, changes, moment()),
      reverse: (id, options) => reverseVoucher(db, company, id, options ?? {}, moment()),
      get: (id) => getVoucher(db, id),
      list: (range) => listVouchers(db, range),
    },
    reports: {
      trialBalance: (period) => trialBalance(db, company, period),
      balanceSheet: (asOf) => balanceSheet(db, company, asOf),
      profitAndLoss: (period) => profitAndLoss(db, company, period),
      dayBook: (period) => dayBook(db, company, period),
      ledger: (ledgerId, period) => ledgerStatement(db, company, ledgerId, period),
      stockSummary: (asOf) => stockSummary(db, company, asOf),
      outstandingBills: (asOf) => outstandingBills(db, company, asOf),
      fiscalYearPeriod: () => fiscalYearPeriod(company),
    },
    audit: {
      list: (limit?: number) => listAudit(db, limit),
    },
    readState: () => loadPostings(db, company),
    close: () => db.close(),
  };
}
