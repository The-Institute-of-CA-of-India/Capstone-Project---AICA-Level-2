/**
 * @fileoverview Har step ka trace (P9). Console mein ek line jaati hai:
 * trace id, file, function, kitna time laga, status, aur kaunsa resource chhua.
 * Redaction yahin hota hai: naam, phone, message text, token kabhi nahi jaate;
 * error ka sirf naam (message nahi, kyunki woh data le sakta hai).
 */

export type Touch = "storage" | "session" | "dom" | "network" | "tab" | "permission" | "crypto";

export interface SpanRecord {
  trace: string;
  file: string;
  fn: string;
  ms: number;
  status: "ok" | "error";
  errorName?: string;
  /** Kitni cheezein (count), naam nahi */
  count?: number;
  touched?: Touch[];
  /** Fallback ladder ka rung, jaise "beforeinput" */
  rung?: string;
}

const PREFIX = "[wcr]";

/** Trace id: ek action ke liye ek hi id, popup se background tak chalta hai. */
export function newTraceId(): string {
  const bytes = new Uint8Array(6);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function isTraceId(value: unknown): value is string {
  return typeof value === "string" && /^[0-9a-f]{12}$/.test(value);
}

function emit(level: "debug" | "info" | "error", record: SpanRecord): void {
  // Sirf whitelisted fields: koi bhi extra property console tak nahi pahunchti
  const safe: SpanRecord = {
    trace: record.trace,
    file: record.file,
    fn: record.fn,
    ms: Math.round(record.ms),
    status: record.status,
    ...(record.errorName ? { errorName: record.errorName } : {}),
    ...(record.count !== undefined ? { count: record.count } : {}),
    ...(record.touched?.length ? { touched: [...new Set(record.touched)] } : {}),
    ...(record.rung ? { rung: record.rung } : {}),
  };
  const line = `${PREFIX} ${JSON.stringify(safe)}`;
  if (level === "error") console.error(line);
  else if (level === "info") console.info(line);
  else console.debug(line);
}

export interface SpanOptions {
  trace: string;
  file: string;
  fn: string;
  count?: number;
  touched?: Touch[];
}

/** Ek step chalaye, time naapé, aur ok ya error record kare. Error dobara throw hota hai. */
export async function span<T>(opts: SpanOptions, job: () => Promise<T> | T): Promise<T> {
  const started = performance.now();
  try {
    const result = await job();
    emit("debug", { ...opts, ms: performance.now() - started, status: "ok" });
    return result;
  } catch (err) {
    const errorName = err instanceof Error ? err.name : "UnknownError";
    emit("error", { ...opts, ms: performance.now() - started, status: "error", errorName });
    throw err;
  }
}

/** Fallback ladder ka rung lene ka record: kyun liya, yeh bataata hai. */
export function rung(opts: { trace: string; file: string; fn: string; rung: string; reason: string }): void {
  emit("info", {
    trace: opts.trace,
    file: opts.file,
    fn: opts.fn,
    ms: 0,
    status: "ok",
    rung: `${opts.rung}:${opts.reason}`,
  });
}
