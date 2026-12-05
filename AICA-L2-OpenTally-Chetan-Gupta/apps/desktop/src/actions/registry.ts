/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Typed action registry (THR-47): har user action ek naam + parser + run hai, aur UI/IPC dono
 * isi registry se guzarte hain. Input boundary par validate hota hai, errors typed code ke saath
 * wapas jate hain — message text par koi switch nahi karta.
 */
import { randomUUID } from "node:crypto";
import type { Issue } from "@opentally/core";
import {
  createCompany,
  listCompanies,
  openCompany,
  StoreError,
  type CompanyHandle,
  type CompanySummary,
  type StoreOptions,
} from "@opentally/store";
import { TallyXmlError } from "@opentally/tally-xml";
import { ActionInputError, fields, optionalText, text } from "./input.js";

export interface ActionError {
  code: string;
  message: string;
  field?: string;
  issues?: readonly Issue[];
}

/** `traceId` wahi id hai jo is action ke store audit rows me jaati hai, isliye UI log aur audit trail jud jate hain. */
export type ActionResult<T = unknown> =
  | { ok: true; traceId: string; data: T }
  | { ok: false; traceId: string; error: ActionError };

/** Actions ko session ke through khuli company aur data root milta hai. */
export interface Session {
  readonly dataRoot: string;
  current(): CompanyHandle | null;
  attach(handle: CompanyHandle): void;
  detach(): void;
  storeOptions(): StoreOptions;
}

export interface ActionDefinition<Input, Output> {
  name: string;
  /** UI me dikhne wala short label. */
  title: string;
  /** true hone par bina khuli company action reject hota hai. */
  requiresCompany: boolean;
  parse(input: unknown): Input;
  run(input: Input, session: Session): Output;
}

export interface ActionInfo {
  name: string;
  title: string;
  requiresCompany: boolean;
}

/** Type erasure sirf map me rakhne ke liye; asli boundary `parse` hai. */
interface ErasedAction {
  name: string;
  title: string;
  requiresCompany: boolean;
  parse(input: unknown): unknown;
  run(input: unknown, session: Session): unknown;
}

export function defineAction<Input, Output>(definition: ActionDefinition<Input, Output>): ErasedAction {
  return definition as unknown as ErasedAction;
}

export interface ActionRegistry {
  list(): ActionInfo[];
  invoke(name: string, input?: unknown): ActionResult;
}

export interface RegistryOptions extends StoreOptions {
  dataRoot: string;
  actions: readonly ErasedAction[];
}

export function createRegistry(options: RegistryOptions): ActionRegistry {
  let company: CompanyHandle | null = null;
  // Ek invoke ke andar store jo bhi audit row likhe, sab par yahi trace id lagi.
  let activeTraceId: string | null = null;

  const storeOptions: StoreOptions = {
    ...(options.actor !== undefined ? { actor: options.actor } : {}),
    ...(options.now !== undefined ? { now: options.now } : {}),
    ...(options.migrationsDir !== undefined ? { migrationsDir: options.migrationsDir } : {}),
    traceId: () => activeTraceId ?? randomUUID(),
  };

  const session: Session = {
    dataRoot: options.dataRoot,
    current: () => company,
    attach: (handle) => {
      // Company switch par purana SQLite handle band karna zaroori hai, warna file locked rehti hai
      // (Windows par folder delete bhi fail hota hai) aur do handles ek hi company par likh sakte hain.
      if (company !== null && company !== handle) company.close();
      company = handle;
    },
    detach: () => {
      company = null;
    },
    storeOptions: () => storeOptions,
  };

  const byName = new Map<string, ErasedAction>();
  for (const action of options.actions) {
    if (byName.has(action.name)) throw new Error(`duplicate action "${action.name}"`);
    byName.set(action.name, action);
  }

  return {
    list: () =>
      [...byName.values()]
        .map(({ name, title, requiresCompany }) => ({ name, title, requiresCompany }))
        .sort((a, b) => a.name.localeCompare(b.name)),

    invoke(name, rawInput) {
      const traceId = randomUUID();
      const fail = (code: string, message: string, field?: string): ActionResult<never> =>
        failure(traceId, code, message, field);

      const action = byName.get(name);
      if (!action) return fail("action.unknown", `unknown action "${name}"`);
      if (action.requiresCompany && company === null) {
        return fail("action.no-company", `action "${name}" needs an open company`);
      }

      let input: unknown;
      try {
        input = action.parse(rawInput);
      } catch (error) {
        if (error instanceof ActionInputError) return fail("action.input", error.message, error.field);
        throw error;
      }

      activeTraceId = traceId;
      try {
        return { ok: true, traceId, data: action.run(input, session) };
      } catch (error) {
        if (error instanceof StoreError) {
          return {
            ok: false,
            traceId,
            error: {
              code: error.code,
              message: error.message,
              ...(error.field !== undefined ? { field: error.field } : {}),
              ...(error.issues.length > 0 ? { issues: error.issues } : {}),
            },
          };
        }
        if (error instanceof TallyXmlError) return fail(error.code, error.message);
        // Unknown errors chhupate nahi — programming bug surface hona chahiye.
        throw error;
      } finally {
        activeTraceId = null;
      }
    },
  };
}

function summarize(handle: CompanyHandle): CompanySummary {
  const { company, folder, dbPath } = handle;
  return {
    id: company.id,
    name: company.name,
    fyStart: company.fyStart,
    booksBegin: company.booksBegin,
    folder,
    dbPath,
  };
}

function failure(traceId: string, code: string, message: string, field?: string): ActionResult<never> {
  return { ok: false, traceId, error: { code, message, ...(field !== undefined ? { field } : {}) } };
}

/** Company lifecycle actions: registry khud handle rakhta hai, isliye open/close yahin rehte hain. */
export function companyActions(): ErasedAction[] {
  const finish = (handle: CompanyHandle, session: Session): CompanySummary => {
    session.attach(handle);
    return summarize(handle);
  };

  return [
    defineAction<void, CompanySummary[]>({
      name: "company.list",
      title: "List companies",
      requiresCompany: false,
      parse: () => undefined,
      run: (_input, session) => listCompanies(session.dataRoot),
    }),
    defineAction<{ name: string; fyStart: string; booksBegin: string; gstin?: string; stateCode?: string }, CompanySummary>({
      name: "company.create",
      title: "Create company",
      requiresCompany: false,
      parse(raw) {
        const input = fields(raw);
        const name = text(input, "name");
        const fyStart = text(input, "fyStart");
        const booksBegin = text(input, "booksBegin");
        const gstin = optionalText(input, "gstin");
        const stateCode = optionalText(input, "stateCode");
        return { name, fyStart, booksBegin, ...(gstin ? { gstin } : {}), ...(stateCode ? { stateCode } : {}) };
      },
      run: (input, session) =>
        finish(createCompany(session.dataRoot, input, session.storeOptions()), session),
    }),
    defineAction<{ id: string }, CompanySummary>({
      name: "company.open",
      title: "Open company",
      requiresCompany: false,
      parse(raw) {
        return { id: text(fields(raw), "id") };
      },
      run: (input, session) => finish(openCompany(session.dataRoot, input.id, session.storeOptions()), session),
    }),
    defineAction<void, null>({
      name: "company.close",
      title: "Close company",
      requiresCompany: true,
      parse: () => undefined,
      run: (_input, session) => {
        session.current()?.close();
        session.detach();
        return null;
      },
    }),
    defineAction<void, CompanySummary | null>({
      name: "company.current",
      title: "Open company info",
      requiresCompany: false,
      parse: () => undefined,
      run: (_input, session) => {
        const handle = session.current();
        return handle === null ? null : summarize(handle);
      },
    }),
  ];
}
