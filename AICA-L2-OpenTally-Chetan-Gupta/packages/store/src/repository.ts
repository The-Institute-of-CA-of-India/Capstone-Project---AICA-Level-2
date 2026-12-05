/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Master repositories: groups, ledgers, stock items, godowns. Har write apna audit row usi
 * transaction me likhta hai, isliye caller ko "data likha, audit bhool gaya" ho hi nahi sakta.
 */
import { randomUUID } from "node:crypto";
import type { DatabaseSync } from "node:sqlite";
import type { Godown, Group, Ledger, Nature, StockItem, Unit } from "@opentally/core";
import { appendAudit, type AuditMoment } from "./audit.js";
import { StoreError } from "./errors.js";
import { normalizeGstin, requireInteger, requireName } from "./validate.js";

const NATURES = ["ASSETS", "LIABILITIES", "INCOME", "EXPENSES"] as const satisfies readonly Nature[];
const UNITS = ["NOS", "KG", "GMS", "LTR", "MTR", "BOX", "DOZ", "PKT"] as const satisfies readonly Unit[];

interface GroupRow {
  id: string;
  name: string;
  nature: string;
  parent_id: string | null;
  is_primary: number;
}

interface LedgerRow {
  id: string;
  name: string;
  group_id: string;
  opening_paise: number;
  is_bank: number;
  is_cash: number;
  bill_wise: number;
  gstin: string | null;
}

interface ItemRow {
  id: string;
  name: string;
  unit: string;
  hsn: string | null;
  gst_rate_bp: number;
  opening_qty_milli: number;
  opening_rate_paise: number;
}

interface GodownRow {
  id: string;
  name: string;
}

// ---------- row -> domain ----------

function asNature(value: string): Nature {
  const nature = NATURES.find((candidate) => candidate === value);
  if (!nature) throw new StoreError("schema.corrupt", `groups.nature has unknown value "${value}"`);
  return nature;
}

function asUnit(value: string): Unit {
  const unit = UNITS.find((candidate) => candidate === value);
  if (!unit) throw new StoreError("schema.corrupt", `stock_items.unit has unknown value "${value}"`);
  return unit;
}

function asInteger(value: number, column: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value)) {
    throw new StoreError("schema.corrupt", `${column} must be a safe integer`);
  }
  return value;
}

function mapGroup(row: GroupRow): Group {
  return {
    id: row.id,
    name: row.name,
    nature: asNature(row.nature),
    parentId: row.parent_id,
    isPrimary: row.is_primary === 1,
  };
}

function mapLedger(row: LedgerRow): Ledger {
  const gstin = row.gstin;
  return {
    id: row.id,
    name: row.name,
    groupId: row.group_id,
    opening: asInteger(row.opening_paise, "ledgers.opening_paise"),
    isBank: row.is_bank === 1,
    isCash: row.is_cash === 1,
    billWise: row.bill_wise === 1,
    ...(gstin ? { gstin } : {}),
  };
}

function mapItem(row: ItemRow): StockItem {
  const hsn = row.hsn;
  return {
    id: row.id,
    name: row.name,
    unit: asUnit(row.unit),
    ...(hsn ? { hsn } : {}),
    gstRateBp: asInteger(row.gst_rate_bp, "stock_items.gst_rate_bp"),
    openingQty: asInteger(row.opening_qty_milli, "stock_items.opening_qty_milli"),
    openingRate: asInteger(row.opening_rate_paise, "stock_items.opening_rate_paise"),
  };
}

function mapGodown(row: GodownRow): Godown {
  return { id: row.id, name: row.name };
}

// ---------- groups ----------

const GROUP_COLUMNS = "id, name, nature, parent_id, is_primary";

export function listGroups(db: DatabaseSync): Group[] {
  const rows = db.prepare(`SELECT ${GROUP_COLUMNS} FROM groups ORDER BY rowid`).all() as unknown as GroupRow[];
  return rows.map(mapGroup);
}

function findGroup(db: DatabaseSync, id: string): Group | undefined {
  const row = db.prepare(`SELECT ${GROUP_COLUMNS} FROM groups WHERE id = ?`).get(id) as unknown as GroupRow | undefined;
  return row ? mapGroup(row) : undefined;
}

export interface CreateGroupInput {
  name: string;
  /** Primary group banate waqt zaroori; subgroup parent se inherit karta hai. */
  nature?: Nature;
  parentId?: string | null;
}

export function createGroup(db: DatabaseSync, input: CreateGroupInput, moment: AuditMoment): Group {
  const name = requireName(input.name, "group");
  assertNameFree(db, "groups", name, "group.duplicate");

  let nature: Nature;
  let parentId: string | null = null;
  let isPrimary: boolean;

  if (input.parentId === undefined || input.parentId === null) {
    if (input.nature === undefined) {
      throw new StoreError("group.nature", "a primary group needs a nature", { field: "nature" });
    }
    if (!NATURES.includes(input.nature)) {
      throw new StoreError("group.nature", `unknown nature "${String(input.nature)}"`, { field: "nature" });
    }
    nature = input.nature;
    isPrimary = true;
  } else {
    const parent = findGroup(db, input.parentId);
    if (!parent) {
      throw new StoreError("group.parent", `parent group ${input.parentId} does not exist`, { field: "parentId" });
    }
    nature = parent.nature; // subgroup ka nature hamesha parent se aata hai
    parentId = parent.id;
    isPrimary = false;
  }

  const id = randomUUID();
  db.prepare(`INSERT INTO groups (${GROUP_COLUMNS}) VALUES (?, ?, ?, ?, ?)`).run(
    id,
    name,
    nature,
    parentId,
    isPrimary ? 1 : 0,
  );

  const group: Group = { id, name, nature, parentId, isPrimary };
  appendAudit(db, { ...moment, action: "create", entityType: "group", entityId: id, after: group });
  return group;
}

// ---------- ledgers ----------

const LEDGER_COLUMNS = "id, name, group_id, opening_paise, is_bank, is_cash, bill_wise, gstin";

export function listLedgers(db: DatabaseSync): Ledger[] {
  const rows = db.prepare(`SELECT ${LEDGER_COLUMNS} FROM ledgers ORDER BY rowid`).all() as unknown as LedgerRow[];
  return rows.map(mapLedger);
}

export interface CreateLedgerInput {
  name: string;
  groupId: string;
  /** Signed paise: positive = debit, negative = credit. */
  opening?: number;
  isBank?: boolean;
  isCash?: boolean;
  /** Bill-wise details maintain karni hain? Default false. */
  billWise?: boolean;
  gstin?: string;
}

export function createLedger(db: DatabaseSync, input: CreateLedgerInput, moment: AuditMoment): Ledger {
  const name = requireName(input.name, "ledger");
  if (!findGroup(db, input.groupId)) {
    throw new StoreError("ledger.group", `group ${input.groupId} does not exist`, { field: "groupId" });
  }
  assertNameFree(db, "ledgers", name, "ledger.duplicate");

  const opening = requireInteger(input.opening ?? 0, "ledger", "opening", -Number.MAX_SAFE_INTEGER);
  const gstin =
    input.gstin === undefined || input.gstin.trim() === "" ? undefined : normalizeGstin(input.gstin, "ledger");

  const id = randomUUID();
  db.prepare(
    `INSERT INTO ledgers (${LEDGER_COLUMNS}, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
  ).run(
    id,
    name,
    input.groupId,
    opening,
    input.isBank ? 1 : 0,
    input.isCash ? 1 : 0,
    input.billWise ? 1 : 0,
    gstin ?? null,
    moment.at,
  );

  const ledger: Ledger = {
    id,
    name,
    groupId: input.groupId,
    opening,
    isBank: input.isBank ?? false,
    isCash: input.isCash ?? false,
    billWise: input.billWise ?? false,
    ...(gstin ? { gstin } : {}),
  };
  appendAudit(db, { ...moment, action: "create", entityType: "ledger", entityId: id, after: ledger });
  return ledger;
}

// ---------- stock items ----------

const ITEM_COLUMNS = "id, name, unit, hsn, gst_rate_bp, opening_qty_milli, opening_rate_paise";

export function listStockItems(db: DatabaseSync): StockItem[] {
  const rows = db.prepare(`SELECT ${ITEM_COLUMNS} FROM stock_items ORDER BY rowid`).all() as unknown as ItemRow[];
  return rows.map(mapItem);
}

export interface CreateStockItemInput {
  name: string;
  unit: Unit;
  hsn?: string;
  /** GST rate basis points me: 18% => 1800. */
  gstRateBp?: number;
  openingQty?: number;
  openingRate?: number;
}

export function createStockItem(db: DatabaseSync, input: CreateStockItemInput, moment: AuditMoment): StockItem {
  const name = requireName(input.name, "stock item");
  if (!UNITS.includes(input.unit)) {
    throw new StoreError("item.unit", `unknown unit "${String(input.unit)}"`, { field: "unit" });
  }
  assertNameFree(db, "stock_items", name, "item.duplicate");

  let hsn: string | undefined;
  if (input.hsn !== undefined && input.hsn.trim() !== "") {
    hsn = input.hsn.trim();
    if (!/^\d{4,8}$/.test(hsn)) {
      throw new StoreError("item.hsn", "HSN must be 4 to 8 digits", { field: "hsn" });
    }
  }

  const gstRateBp = requireInteger(input.gstRateBp ?? 0, "item", "gstRateBp", 0, 10_000);
  const openingQty = requireInteger(input.openingQty ?? 0, "item", "openingQty", 0);
  const openingRate = requireInteger(input.openingRate ?? 0, "item", "openingRate", 0);

  const id = randomUUID();
  db.prepare(
    `INSERT INTO stock_items (${ITEM_COLUMNS}, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
  ).run(id, name, input.unit, hsn ?? null, gstRateBp, openingQty, openingRate, moment.at);

  const item: StockItem = {
    id,
    name,
    unit: input.unit,
    ...(hsn ? { hsn } : {}),
    gstRateBp,
    openingQty,
    openingRate,
  };
  appendAudit(db, { ...moment, action: "create", entityType: "stock_item", entityId: id, after: item });
  return item;
}

// ---------- godowns ----------

export function listGodowns(db: DatabaseSync): Godown[] {
  const rows = db.prepare("SELECT id, name FROM godowns ORDER BY rowid").all() as unknown as GodownRow[];
  return rows.map(mapGodown);
}

export interface CreateGodownInput {
  name: string;
}

export function createGodown(db: DatabaseSync, input: CreateGodownInput, moment: AuditMoment): Godown {
  const name = requireName(input.name, "godown");
  assertNameFree(db, "godowns", name, "godown.duplicate");

  const id = randomUUID();
  db.prepare("INSERT INTO godowns (id, name, created_at) VALUES (?, ?, ?)").run(id, name, moment.at);

  const godown: Godown = { id, name };
  appendAudit(db, { ...moment, action: "create", entityType: "godown", entityId: id, after: godown });
  return godown;
}

// ---------- shared ----------

type MasterTable = "groups" | "ledgers" | "stock_items" | "godowns";

/** Name unique hai case-insensitive (column COLLATE NOCASE); yahan bhi pre-check, error code clear. */
function assertNameFree(db: DatabaseSync, table: MasterTable, name: string, code: string): void {
  const existing = db.prepare(`SELECT 1 AS hit FROM ${table} WHERE name = ?`).get(name);
  if (existing !== undefined) {
    throw new StoreError(code, `"${name}" already exists`, { field: "name" });
  }
}
