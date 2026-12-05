import { toIndiaCalendar } from "../analyzer/complianceAnalyzer";
import { isNonEmptyString, sanitizeMultiline, validateRecipientMember } from "../shared/schemas";
import type { ChatResolution, DispatchQueueItem, RecipientMember, TrashEntry } from "../shared/types";
import type { EncryptedStore, VaultData } from "../storage/encryptedStore";
import type { createDispatcher } from "./dispatcher";
import { addFound } from "./foundActions";
import { scanPortals } from "./portalScan";
import { PORTAL_SOURCES } from "../shared/portals";
import { getBrowserApi } from "../shared/browser";
import { completeText, draftRuleWithAi, listAiModels, pingAiModel, type AiConfig, type AiResult } from "./aiRule";
import { providerById, validateBaseUrl, validateKey } from "../shared/providers";
import { hasPhoneLike, isRewriteStyle, noticePrompt, rewritePrompt, type RewriteStyle } from "../shared/aiText";

/** @fileoverview Queue ke faisle, history (restore, send again, edit) aur seedha message. */

type TrashInput = TrashEntry extends infer E ? (E extends TrashEntry ? Omit<E, "id" | "at"> : never) : never;

const uid = (prefix: string) => `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

function log(data: VaultData, action: "DELETED" | "RESTORED" | "SENT_AGAIN" | "EDITED" | "QUICK_QUEUED", detail: string): void {
  data.audit.push({ id: uid("aud"), timestamp: Date.now(), action, detail });
}

function nameOf(entry: TrashInput): string {
  if (entry.kind === "set") return `Recipient set "${entry.value.name}"`;
  if (entry.kind === "rule") return `Rule for ${entry.value.categories.join(", ")}`;
  return `Reminder for "${entry.value.targetSetName}"`;
}

export function trashIt(data: VaultData, entry: TrashInput): void {
  data.trash.push({ ...entry, id: uid("del"), at: Date.now() } as TrashEntry);
  log(data, "DELETED", nameOf(entry));
}

function readResolution(raw: unknown): ChatResolution & { skip?: boolean } {
  const r = (raw ?? {}) as Record<string, unknown>;
  const action = r.draftAction;
  return {
    ...(r.skip === true ? { skip: true } : {}),
    ...(action === "together" || action === "restore" || action === "replace" ? { draftAction: action } : {}),
    ...(isNonEmptyString(r.openChat, 1000) ? { openChat: r.openChat } : {}),
    ...(isNonEmptyString(r.asName, 200) ? { asName: r.asName } : {}),
  };
}

export async function handleExtra(
  type: string | undefined,
  payload: unknown,
  store: EncryptedStore,
  dispatcher: ReturnType<typeof createDispatcher>
): Promise<unknown> {
  const p = (payload ?? {}) as Record<string, unknown>;
  const id = isNonEmptyString(p.id, 128) ? p.id : "";

  if (type === "RESOLVE_ITEM") {
    void dispatcher.resolve(id, readResolution(p.resolution)).catch(() => console.error("[wcr] resolve failed"));
    return { ok: true };
  }
  if (type === "TEST_RESOLVED") return dispatcher.dryRun(id, readResolution(p.resolution));

  if (type === "SCAN_PORTALS") {
    const asked = Array.isArray(p.sourceIds) ? p.sourceIds.filter((s): s is string => typeof s === "string") : [];
    const allowed: string[] = [];
    for (const s of PORTAL_SOURCES) {
      if (asked.includes(s.id) && (await getBrowserApi().permissions.contains({ origins: [s.pattern] }))) allowed.push(s.id);
    }
    if (allowed.length === 0) return { ok: false, error: "Allow at least one source first." };
    const w = (p.window ?? {}) as Record<string, unknown>;
    const days = (v: unknown, max: number) => (typeof v === "number" && Number.isFinite(v) ? Math.min(Math.max(Math.round(v), 0), max) : 0);
    const window = { aheadDays: days(w.aheadDays, 180), pastDays: days(w.pastDays, 365), publishedDays: days(w.publishedDays, 365) };
    return { ok: true, ...(await scanPortals({ sourceIds: allowed, window })) };
  }

  if (type === "ADD_FOUND") {
    if (!(await store.isUnlocked())) return { ok: false, error: "VAULT_LOCKED" };
    return addFound(store, p);
  }

  if (type === "EDIT_MESSAGE") {
    const text = typeof p.messageText === "string" ? sanitizeMultiline(p.messageText) : "";
    if (!text) return { ok: false, error: "Message is empty." };
    return store.update((data) => {
      const item = data.queue.find((q) => q.id === id);
      if (!item || item.status !== "PENDING_APPROVAL") return { ok: false, error: "Only a waiting reminder can be edited." };
      item.messageText = text;
      log(data, "EDITED", `Message of reminder for "${item.targetSetName}"`);
      return { ok: true };
    });
  }

  if (type === "SEND_AGAIN") {
    return store.update((data) => {
      const item = data.queue.find((q) => q.id === id);
      if (!item || item.status === "APPROVED" || item.status === "DISPATCHING") return { ok: false, error: "Not available now." };
      const copy: DispatchQueueItem = { ...structuredClone(item), id: uid("q"), status: "PENDING_APPROVAL", createdAt: Date.now(), updatedAt: Date.now() };
      delete copy.done;
      delete copy.skipped;
      delete copy.errorCode;
      delete copy.resolution;
      delete copy.draftBackup;
      data.queue.unshift(copy);
      log(data, "SENT_AGAIN", `Copy of reminder for "${item.targetSetName}" is waiting`);
      return { ok: true };
    });
  }

  if (type === "RESTORE") {
    return store.update((data) => {
      const entry = data.trash.find((t) => t.id === id);
      if (!entry) return { ok: false, error: "Nothing to restore." };
      if (entry.kind === "set") data.sets.push(entry.value);
      else if (entry.kind === "rule") data.rules.push(entry.value);
      else {
        // Bheja hua reminder wapas laane se dobara send nahi hota
        const value = entry.value;
        if (value.status === "APPROVED" || value.status === "DISPATCHING") value.status = "PENDING_APPROVAL";
        data.queue.unshift(value);
      }
      data.trash = data.trash.filter((t) => t.id !== id);
      log(data, "RESTORED", nameOf(entry));
      return { ok: true };
    });
  }

  if (type === "QUICK_MESSAGE") {
    const text = typeof p.messageText === "string" ? sanitizeMultiline(p.messageText) : "";
    const people: RecipientMember[] = (Array.isArray(p.names) ? p.names.slice(0, 50) : []).flatMap(
      (name) => validateRecipientMember({ name }) ?? []
    );
    const group = p.group === true;
    if (!text || people.length === 0 || (group && people.length !== 1)) return { ok: false, error: "Type who and what to send." };
    const day = toIndiaCalendar(new Date()).toISOString().slice(0, 10);
    const itemId = uid("q");
    return store.update((data) => {
      data.queue.unshift({
        id: itemId,
        dedupKey: itemId,
        quick: true,
        obligation: { category: "CUSTOM", title: "Quick message", dueDateIso: day, daysRemaining: 0, urgency: "DUE_TODAY", periodKey: day.slice(0, 7), dedupKey: itemId, confidence: "HIGH" },
        targetSetId: "quick",
        targetSetName: group ? people[0]!.name : people.map((m) => m.name).join(", ").slice(0, 120),
        dispatchMode: group ? "BROADCAST_CHAT" : "INDIVIDUAL_SET",
        broadcastExists: false,
        setDiff: { status: "UNVERIFIED", expectedCount: people.length, observedCount: 0, missing: [], extra: [] },
        recipients: people,
        messageText: text,
        status: "PENDING_APPROVAL",
        createdAt: Date.now(),
        updatedAt: Date.now(),
      });
      log(data, "QUICK_QUEUED", `Message to ${people.length} chat(s)`);
      return { ok: true };
    });
  }
  if (type === "SAVE_AI_CONFIG") {
    const prov = providerById(typeof p.providerId === "string" ? p.providerId : undefined);
    if (!prov) return { ok: false, error: "Unknown provider." };
    const url = validateBaseUrl(prov, typeof p.baseUrl === "string" ? p.baseUrl : "");
    if (!url.ok) return url;
    const key = typeof p.key === "string" ? p.key.trim() : "";
    if (key) {
      const shape = validateKey(key);
      if (!shape.ok) return { ok: false, error: "This does not look like an API key." };
    }
    return store.update((data) => {
      const changed = data.aiProvider !== prov.id || data.aiBaseUrl !== url.baseUrl || (key && key !== data.aiKey);
      data.aiProvider = prov.id;
      data.aiBaseUrl = url.baseUrl;
      if (key) data.aiKey = key;
      // Naya provider ya nayi key: pehle wala "verified" ab sach nahi
      if (changed) {
        delete data.aiVerified;
        delete data.aiModel;
        delete data.aiModels;
      }
      log(data, "EDITED", `AI connection saved: ${prov.label}`);
      return { ok: true };
    });
  }

  if (type === "AI_LIST_MODELS") {
    const cfg = await aiConfigFrom(store);
    if (!cfg.ok) return cfg;
    const found = await listAiModels(fetch, cfg.value);
    if (found.ok) await store.update((data) => void (data.aiModels = found.value));
    return found;
  }

  if (type === "AI_PING") {
    const model = typeof p.model === "string" ? p.model.trim().slice(0, 120) : "";
    if (!model) return { ok: false, error: "Pick a model first." };
    const cfg = await aiConfigFrom(store, model);
    if (!cfg.ok) return cfg;
    const res = await pingAiModel(fetch, cfg.value);
    if (!res.ok) return res;
    // Jawab aaya: ab yeh model verified connection hai
    await store.update((data) => {
      data.aiModel = model;
      data.aiVerified = { providerId: cfg.value.provider.id, baseUrl: cfg.value.baseUrl, model, at: Date.now() };
      log(data, "EDITED", `AI model verified: ${model}`);
    });
    return { ok: true, reply: res.value.slice(0, 40) };
  }

  if (type === "AI_REWRITE" || type === "AI_NOTICE") {
    const text = typeof p.text === "string" ? sanitizeMultiline(p.text, 2000) : "";
    if (!text) return { ok: false, error: "EMPTY_REQUEST" };
    if (hasPhoneLike(text)) return { ok: false, error: "HAS_NUMBER" };
    if (type === "AI_REWRITE" && !isRewriteStyle(p.style)) return { ok: false, error: "AI_ERROR" };
    const cfg = await aiConfigFrom(store, undefined, true);
    if (!cfg.ok) return cfg;
    const prompt = type === "AI_NOTICE" ? noticePrompt(text) : rewritePrompt(p.style as RewriteStyle, text);
    return completeText(fetch, cfg.value, prompt, type === "AI_NOTICE" ? 300 : 900);
  }

  if (type === "AI_DRAFT_RULE") {
    const cfg = await aiConfigFrom(store, undefined, true);
    if (!cfg.ok) return cfg;
    return draftRuleWithAi({ fetchFn: fetch, cfg: cfg.value, request: typeof p.request === "string" ? p.request : "" });
  }

  return null;
}

/** Store se AI config; `requireVerified` par sirf wahi connection chalega jo ping se pass hua ho. */
async function aiConfigFrom(store: EncryptedStore, model?: string, requireVerified = false): Promise<AiResult<AiConfig>> {
  if (!(await store.isUnlocked())) return { ok: false, error: "VAULT_LOCKED" };
  const data = await store.readData();
  const prov = providerById(data.aiProvider ?? "kado");
  if (!prov || !data.aiKey) return { ok: false, error: "NO_KEY" };
  const baseUrl = data.aiBaseUrl ?? prov.baseUrl;
  const chosen = model ?? data.aiModel;
  if (requireVerified) {
    const v = data.aiVerified;
    if (!v || v.providerId !== prov.id || v.baseUrl !== baseUrl || v.model !== chosen) return { ok: false, error: "NOT_VERIFIED" };
  }
  return { ok: true, value: { provider: prov, baseUrl, key: data.aiKey, ...(chosen ? { model: chosen } : {}) } };
}
