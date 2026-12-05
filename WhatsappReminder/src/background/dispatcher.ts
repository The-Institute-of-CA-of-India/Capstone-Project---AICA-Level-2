import type { ChatResolution, DispatchQueueItem, QueueStatus, SendOutcome } from "../shared/types";
import type { VaultData } from "../storage/encryptedStore";
import { newTraceId, span } from "../shared/trace";

/**
 * @fileoverview Serialized FIFO dispatch queue. Ek time par ek hi item bhejta hai,
 * vault ko sirf atomic update se badalta hai, aur ambiguous send ko kabhi retry nahi karta.
 */

export const INTER_CONTACT_DELAY_MS = 8500;

export type SendResult = SendOutcome;

/** In codes par kuch click nahi hua tha, isliye user ke faisle ke baad aage badhna safe hai */
export const RESOLVABLE = new Set([
  "DUPLICATE_CHATS", "CHAT_NOT_FOUND", "CONTACT_CONTEXT_UNVERIFIED", "CHAT_CHANGED",
  "USER_DRAFT_PRESENT", "SEARCH_IN_USE", "DRAFT_NOT_REMOVED", "CHOOSE_TAB", "WHATSAPP_TAB_NOT_OPEN",
]);

export function targetsOf(item: DispatchQueueItem): string[] {
  return item.dispatchMode === "BROADCAST_CHAT" ? [item.targetSetName] : item.recipients.map((r) => r.name);
}

export interface TestResult {
  status: "TEST_OK" | "TEST_FAILED";
  errorCode?: string;
  headerSeen?: string;
}

export interface DispatchPorts {
  store: {
    isUnlocked(): Promise<boolean>;
    readData(): Promise<VaultData>;
    update<T>(mutate: (data: VaultData) => T): Promise<T>;
  };
  /** "CHOOSE" = kai WhatsApp tabs, user ne abhi nahi chuna */
  findTabId(): Promise<number | "CHOOSE" | null>;
  send(tabId: number, target: string, messageText: string, resolution?: ChatResolution): Promise<SendResult>;
  test(tabId: number, target: string, messageText: string, resolution?: ChatResolution): Promise<TestResult>;
  canSendToday(): Promise<boolean>;
  countSend(): Promise<void>;
  sleep(ms: number): Promise<void>;
  now(): number;
  onQueueChanged(data: VaultData): Promise<void>;
}

export function createDispatcher(ports: DispatchPorts) {
  let tail: Promise<unknown> = Promise.resolve();
  let lastSendAt: number | null = null;
  /** Is worker ki line mein khade items; recover inhe nahi chhedta */
  const queued = new Set<string>();

  function inLine<T>(job: () => Promise<T>): Promise<T> {
    const run = tail.then(job);
    tail = run.catch(() => undefined);
    return run;
  }

  async function change(id: string, from: QueueStatus, apply: (item: DispatchQueueItem) => void): Promise<DispatchQueueItem | null> {
    const result = await ports.store.update((data) => {
      const item = data.queue.find((q) => q.id === id);
      if (!item || item.status !== from) return { item: null, data };
      apply(item);
      item.updatedAt = ports.now();
      return { item: structuredClone(item), data };
    });
    await ports.onQueueChanged(result.data);
    return result.item;
  }

  type Outcome = Pick<DispatchQueueItem, "status" | "errorCode" | "done" | "draftBackup">;

  async function deliver(item: DispatchQueueItem): Promise<Outcome> {
    const targets = targetsOf(item);
    let done = item.done ?? 0;
    let draftBackup = item.draftBackup;
    const stop = (status: QueueStatus, errorCode?: string): Outcome => ({ status, errorCode, done, draftBackup });

    const tabId = await ports.findTabId();
    if (tabId === null) return stop("ABORTED", "WHATSAPP_TAB_NOT_OPEN");
    if (tabId === "CHOOSE") return stop("ABORTED", "CHOOSE_TAB");

    for (let resolution = item.resolution; done < targets.length; resolution = undefined) {
      const target = targets[done]!;
      if (!(await ports.canSendToday())) return stop("ABORTED", "DAILY_CAP_REACHED");
      if (lastSendAt !== null) {
        const wait = INTER_CONTACT_DELAY_MS - (ports.now() - lastSendAt);
        if (wait > 0) await ports.sleep(wait);
      }
      let res: SendResult;
      try {
        res = await span({ trace: newTraceId(), file: "background/dispatcher.ts", fn: "send", touched: ["tab"] }, () =>
          ports.send(tabId, target, item.messageText, resolution)
        );
      } catch {
        // Jawab kho gaya: message gaya ya nahi pata nahi
        return stop("VERIFICATION_PENDING", "NO_REPLY_FROM_WHATSAPP_TAB");
      }
      if (res.draftBackup) draftBackup = res.draftBackup;
      if (res.status !== "ABORTED") lastSendAt = ports.now();
      if (res.status !== "SENT") return stop(res.status, res.errorCode);
      done++;
      await ports.countSend();
    }
    return stop("SENT");
  }

  async function run(id: string): Promise<void> {
    await span({ trace: newTraceId(), file: "background/dispatcher.ts", fn: "run", touched: ["storage"] }, () => runItem(id));
  }

  async function runItem(id: string): Promise<void> {
    try {
      if (!(await ports.store.isUnlocked())) return;
      const item = await change(id, "APPROVED", (q) => void (q.status = "DISPATCHING"));
      if (!item) return;
      const outcome = await deliver(item);
      await ports.store.update((data) => {
        const current = data.queue.find((q) => q.id === id);
        if (!current) return;
        Object.assign(current, outcome);
        delete current.resolution;
        current.updatedAt = ports.now();
        data.audit.push({
          id: `aud-${ports.now()}`,
          timestamp: ports.now(),
          action: outcome.status === "SENT" ? "DISPATCH_SENT" : "DISPATCH_ABORTED",
          detail: `${current.obligation.category} -> ${outcome.errorCode ?? outcome.status}`,
        });
      });
      await ports.onQueueChanged(await ports.store.readData());
    } finally {
      queued.delete(id);
    }
  }

  function enqueue(id: string): Promise<void> {
    queued.add(id);
    return inLine(() => run(id));
  }

  return {
    enqueue,

    /** Ruke hue send par user ka faisla: skip, ya resolution ke saath wahi se aage. */
    async resolve(id: string, choice: ChatResolution & { skip?: boolean }): Promise<boolean> {
      const { skip, ...resolution } = choice;
      queued.add(id);
      const result = await ports.store.update((data) => {
        const item = data.queue.find((q) => q.id === id);
        if (!item || item.status !== "ABORTED" || !RESOLVABLE.has(item.errorCode ?? "")) return { ok: false, data };
        if (skip) {
          const skippedName = targetsOf(item)[item.done ?? 0];
          if (skippedName) item.skipped = [...(item.skipped ?? []), skippedName];
          item.done = (item.done ?? 0) + 1;
          delete item.resolution;
        } else item.resolution = resolution;
        item.status = "APPROVED";
        delete item.errorCode;
        item.updatedAt = ports.now();
        return { ok: true, data };
      });
      if (!result.ok) {
        queued.delete(id);
        return false;
      }
      await ports.onQueueChanged(result.data);
      await enqueue(id);
      return true;
    },

    /** Bina bheje check: sirf agla recipient; queue, count aur status kuch nahi badalta. */
    dryRun(id: string, resolution?: ChatResolution): Promise<TestResult> {
      return inLine(async () => {
        const failed = (errorCode: string): TestResult => ({ status: "TEST_FAILED", errorCode });
        if (!(await ports.store.isUnlocked())) return failed("VAULT_LOCKED");
        const item = (await ports.store.readData()).queue.find((q) => q.id === id);
        const target = item && targetsOf(item)[item.done ?? 0];
        const open = item && (item.status === "PENDING_APPROVAL" || (item.status === "ABORTED" && RESOLVABLE.has(item.errorCode ?? "")));
        if (!item || !open || !target) return failed("NOT_PENDING");
        const tabId = await ports.findTabId();
        if (tabId === null) return failed("WHATSAPP_TAB_NOT_OPEN");
        if (tabId === "CHOOSE") return failed("CHOOSE_TAB");
        try {
          return (await ports.test(tabId, target, item.messageText, resolution)) ?? failed("RELOAD_WHATSAPP_TAB");
        } catch (err) {
          // Asli wajah console mein dikhao: sirf error ka naam aur message, client data kabhi nahi
          console.error(
            "[wcr] WhatsApp tab test call failed:",
            err instanceof Error ? err.name : "unknown",
            err instanceof Error ? err.message : ""
          );
          return failed("RELOAD_WHATSAPP_TAB");
        }
      });
    },

    /** Sirf PENDING_APPROVAL item approve hota hai, phir FIFO line mein lagta hai. */
    async approve(id: string): Promise<boolean> {
      queued.add(id);
      const approved = await change(id, "PENDING_APPROVAL", (q) => void (q.status = "APPROVED")).catch((err) => {
        queued.delete(id);
        throw err;
      });
      if (!approved) {
        queued.delete(id);
        return false;
      }
      await enqueue(id);
      return true;
    },

    /** Band hue worker ke atke items: APPROVED dobara approval maangta hai, DISPATCHING verify karna padta hai. */
    recover(): Promise<void> {
      return inLine(async () => {
        if (!(await ports.store.isUnlocked())) return;
        const data = await ports.store.update((d) => {
          for (const item of d.queue) {
            if (queued.has(item.id)) continue;
            if (item.status === "APPROVED") item.status = "PENDING_APPROVAL";
            else if (item.status === "DISPATCHING") {
              item.status = "VERIFICATION_PENDING";
              item.errorCode = "INTERRUPTED";
            }
          }
          return d;
        });
        await ports.onQueueChanged(data);
      });
    },
  };
}
