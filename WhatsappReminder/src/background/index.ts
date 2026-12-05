import {
  analyzeDeadlineEvent,
  isWithinUpcomingWeek,
  matchRulesForEvent,
  renderReminderMessage,
} from "../analyzer/complianceAnalyzer";
import { computeSetDiff, dispatchModeFor } from "../analyzer/setDiff";
import { handleExtra, trashIt } from "./extraActions";
import { findWhatsAppTab, tabHandlers } from "./tabs";
import { getBrowserApi } from "../shared/browser";
import { isTraceId, newTraceId, span } from "../shared/trace";
import { isNonEmptyString, validateDeadlineEvent, validateDeadlineRule, validateRecipientSet } from "../shared/schemas";
import type { DispatchQueueItem, RecipientMember } from "../shared/types";
import { EncryptedStore, type StorageBackend } from "../storage/encryptedStore";
import { createDispatcher, type SendResult, type TestResult } from "./dispatcher";
import { fetchPortalEvents } from "./portalSync";

/**
 * @fileoverview MV3 Background Service Worker / Script.
 * Vault lifecycle, origin/sender validation, dedup guard, aur serialized FIFO
 * WhatsApp dispatch manage karta hai.
 */

const api = getBrowserApi();
const DAILY_SEND_CAP = 150;
const KEY_DAILY_COUNT = "wcr_daily_send_count";

const storageBackend: StorageBackend = {
  localGet: (keys) => api.storage.local.get(keys),
  localSet: (items) => api.storage.local.set(items),
  sessionGet: (keys) => api.storage.session.get(keys),
  sessionSet: (items) => api.storage.session.set(items),
  sessionRemove: (keys) => api.storage.session.remove(keys),
};

const store = new EncryptedStore(storageBackend);

// 15 minute idle auto-lock
if (api.idle?.setDetectionInterval) {
  api.idle.setDetectionInterval(900);
  api.idle.onStateChanged.addListener((state) => {
    if (state === "locked" || state === "idle") {
      void store.lock().then(() => updateBadge(0));
    }
  });
}

// Har 6 ghante mein official portals refresh alarm
const PORTAL_REFRESH_ALARM = "wcr-portal-refresh";
if (api.alarms?.create) {
  // Dobara create karne se timer reset hota hai, isliye sirf na hone par banate hain
  void api.alarms.get(PORTAL_REFRESH_ALARM).then((existing) => {
    if (!existing) void api.alarms.create(PORTAL_REFRESH_ALARM, { periodInMinutes: 360 });
  });
  api.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === PORTAL_REFRESH_ALARM) {
      void handleMessage({ type: "SYNC_OFFICIAL_PORTALS" }, { id: api.runtime.id } as chrome.runtime.MessageSender);
    }
  });
}

async function updateBadge(pendingCount: number): Promise<void> {
  if (!api.action) return;
  await api.action.setBadgeText({ text: pendingCount > 0 ? String(pendingCount) : "" });
  if (pendingCount > 0) {
    await api.action.setBadgeBackgroundColor({ color: "#b45309" });
  }
}

async function checkChatOnWhatsApp(chatName: string): Promise<{ exists: boolean; headerMatched: boolean }> {
  const tab = await findWhatsAppTab();
  if (tab === "CHOOSE" || !tab?.id) return { exists: false, headerMatched: false };
  try {
    const res = (await api.tabs.sendMessage(tab.id, {
      type: "WA_CHECK_CHAT",
      payload: { chatName },
    })) as { exists?: boolean; headerMatched?: boolean } | undefined;
    return { exists: Boolean(res?.exists), headerMatched: Boolean(res?.headerMatched) };
  } catch {
    return { exists: false, headerMatched: false };
  }
}

async function canSendToday(): Promise<boolean> {
  const today = new Date().toISOString().slice(0, 10);
  const res = await api.storage.local.get([KEY_DAILY_COUNT]);
  const rec = res[KEY_DAILY_COUNT] as { date: string; count: number } | undefined;
  if (!rec || rec.date !== today) return true;
  return rec.count < DAILY_SEND_CAP;
}

async function incrementDailySendCount(): Promise<void> {
  const today = new Date().toISOString().slice(0, 10);
  const res = await api.storage.local.get([KEY_DAILY_COUNT]);
  const rec = res[KEY_DAILY_COUNT] as { date: string; count: number } | undefined;
  const next = !rec || rec.date !== today ? { date: today, count: 1 } : { date: today, count: rec.count + 1 };
  await api.storage.local.set({ [KEY_DAILY_COUNT]: next });
}

const dispatcher = createDispatcher({
  store,
  findTabId: async () => {
    const found = await findWhatsAppTab();
    return found === "CHOOSE" ? "CHOOSE" : (found?.id ?? null);
  },
  send: async (tabId, target, messageText, resolution) =>
    (await api.tabs.sendMessage(tabId, {
      type: "WA_SEND_TO_CHAT",
      payload: { chatName: target, messageText, resolution },
    })) as SendResult,
  test: async (tabId, target, messageText, resolution) =>
    (await api.tabs.sendMessage(tabId, {
      type: "WA_TEST_CHAT",
      payload: { chatName: target, messageText, resolution },
    })) as TestResult,
  canSendToday,
  countSend: incrementDailySendCount,
  sleep: (ms) => new Promise((r) => setTimeout(r, ms)),
  now: () => Date.now(),
  onQueueChanged: (data) => updateBadge(data.queue.filter((q) => q.status === "PENDING_APPROVAL").length),
});

function reportError(err: unknown): void {
  // Sirf error ka naam log karte hain; client data kabhi nahi
  console.error("[wcr] background task failed:", err instanceof Error ? err.name : "unknown");
}

function recoverQueue(): void {
  void dispatcher.recover().catch(reportError);
}

async function registerWatcher(originPattern: string): Promise<void> {
  const scriptId = `watcher-${btoa(originPattern).replace(/[^a-zA-Z0-9]/g, "").slice(0, 24)}`;
  const existing = await api.scripting.getRegisteredContentScripts({ ids: [scriptId] });
  if (existing.length === 0) {
    await api.scripting.registerContentScripts([
      { id: scriptId, matches: [originPattern], js: ["deadline-watcher.js"], runAt: "document_idle" },
    ]);
  }
}

// Permission prompt popup band kar sakta hai, isliye grant hote hi yahin register karte hain
api.permissions.onAdded?.addListener((perms) => {
  for (const origin of perms.origins ?? []) {
    if (origin.startsWith("https://")) void registerWatcher(origin).catch(reportError);
  }
});

async function handleMessage(message: unknown, sender: chrome.runtime.MessageSender): Promise<unknown> {
  if (sender.id !== api.runtime.id) {
    return { ok: false, error: "UNAUTHORIZED_SENDER" };
  }
  if (!message || typeof message !== "object") {
    return { ok: false, error: "INVALID_MESSAGE" };
  }
  const msg = message as { type?: string; payload?: unknown };

  switch (msg.type) {
    case "VAULT_STATUS": {
      return {
        initialized: await store.isInitialized(),
        unlocked: await store.isUnlocked(),
        build: __BUILD_ID__,
      };
    }

    case "VAULT_SETUP": {
      const p = msg.payload as { passphrase?: unknown } | undefined;
      if (!isNonEmptyString(p?.passphrase, 256)) {
        return { ok: false, error: "Invalid passphrase" };
      }
      try {
        await store.setup(p.passphrase);
        return { ok: true };
      } catch (err) {
        return { ok: false, error: err instanceof Error ? err.message : "Setup failed" };
      }
    }

    case "VAULT_UNLOCK": {
      const p = msg.payload as { passphrase?: unknown } | undefined;
      if (!isNonEmptyString(p?.passphrase, 256)) {
        return { ok: false, error: "Invalid passphrase" };
      }
      try {
        await store.unlock(p.passphrase);
        recoverQueue();
        const data = await store.readData();
        await updateBadge(data.queue.filter((q) => q.status === "PENDING_APPROVAL").length);
        return { ok: true };
      } catch {
        return { ok: false, error: "Wrong passphrase ya corrupted vault." };
      }
    }

    case "VAULT_LOCK": {
      await store.lock();
      await updateBadge(0);
      return { ok: true };
    }

    case "GET_STATE": {
      const unlocked = await store.isUnlocked();
      if (!unlocked) {
        return { unlocked: false, sets: [], rules: [], queue: [], audit: [], trash: [], authorizedOrigins: [] };
      }
      const data = await store.readData();
      const perms = await api.permissions.getAll();
      return {
        unlocked: true,
        sets: data.sets,
        rules: data.rules,
        queue: data.queue,
        audit: data.audit,
        trash: data.trash,
        ai: {
          hasKey: Boolean(data.aiKey),
          providerId: data.aiProvider ?? "kado",
          baseUrl: data.aiBaseUrl ?? "",
          model: data.aiModel ?? "",
          models: data.aiModels ?? [],
          verified: data.aiVerified ?? null,
        },
        authorizedOrigins: perms.origins ?? [],
      };
    }

    case "SAVE_SET": {
      const valid = validateRecipientSet(msg.payload);
      if (!valid) return { ok: false, error: "Invalid RecipientSet payload" };
      await store.update((data) => {
        const idx = data.sets.findIndex((s) => s.id === valid.id);
        if (idx >= 0) data.sets[idx] = valid;
        else data.sets.push(valid);
        data.audit.push({
          id: `aud-${Date.now()}`,
          timestamp: Date.now(),
          action: "SET_SAVED",
          detail: `${valid.name} (${valid.members.length} members)`,
        });
      });
      return { ok: true };
    }

    case "DELETE_SET": {
      const p = msg.payload as { id?: unknown } | undefined;
      if (!isNonEmptyString(p?.id, 128)) return { ok: false };
      await store.update((data) => {
        for (const value of data.sets.filter((x) => x.id === p.id)) trashIt(data, { kind: "set", value });
        data.sets = data.sets.filter((s) => s.id !== p.id);
      });
      return { ok: true };
    }

    case "SAVE_RULE": {
      const valid = validateDeadlineRule(msg.payload);
      if (!valid) return { ok: false, error: "Invalid DeadlineRule payload" };
      await store.update((data) => {
        const idx = data.rules.findIndex((r) => r.id === valid.id);
        if (idx >= 0) data.rules[idx] = valid;
        else data.rules.push(valid);
      });
      return { ok: true };
    }

    case "DELETE_RULE": {
      const p = msg.payload as { id?: unknown } | undefined;
      if (!isNonEmptyString(p?.id, 128)) return { ok: false };
      await store.update((data) => {
        for (const value of data.rules.filter((x) => x.id === p.id)) trashIt(data, { kind: "rule", value });
        data.rules = data.rules.filter((r) => r.id !== p.id);
      });
      return { ok: true };
    }

    case "CAPTURE_OPEN_GROUP": {
      const tab = await findWhatsAppTab();
      if (tab === "CHOOSE") return { ok: false, error: "Kai WhatsApp tabs khule hain. Pehle upar se ek chunein." };
      if (!tab?.id) {
        return { ok: false, error: "web.whatsapp.com tab open nahi hai." };
      }
      return api.tabs.sendMessage(tab.id, { type: "CAPTURE_OPEN_GROUP" });
    }

    case "AUTHORIZE_ORIGIN": {
      const p = msg.payload as { originPattern?: unknown } | undefined;
      if (!isNonEmptyString(p?.originPattern, 256) || !p.originPattern.startsWith("https://")) {
        return { ok: false, error: "Sirf valid https:// origin pattern allowed hai." };
      }
      // Permission popup ke user click se maangi jaati hai; yahan sirf verify karte hain
      if (!(await api.permissions.contains({ origins: [p.originPattern] }))) {
        return { ok: false, error: "Permission denied by user." };
      }
      await registerWatcher(p.originPattern);
      return { ok: true };
    }

    case "SYNC_OFFICIAL_PORTALS": {
      if (!(await store.isUnlocked())) {
        return { ok: false, queuedCount: 0, fetchedCount: 0, error: "VAULT_LOCKED" };
      }
      const hasGst = await api.permissions.contains({ origins: ["https://www.gst.gov.in/*"] });
      const hasIt = await api.permissions.contains({ origins: ["https://www.incometax.gov.in/*"] });
      const { events, failures } = await fetchPortalEvents({ gst: hasGst, incomeTax: hasIt, now: new Date() });

      let queuedCount = 0;
      for (const ev of events) {
        const res = (await handleMessage({ type: "INGEST_DEADLINE", payload: ev }, sender)) as {
          queuedCount?: number;
        };
        queuedCount += res.queuedCount ?? 0;
      }

      return {
        ok: true,
        fetchedCount: events.length,
        queuedCount,
        failures,
        authorizedGst: hasGst,
        authorizedIt: hasIt,
      };
    }

    case "INGEST_DEADLINE": {
      if (!(await store.isUnlocked())) {
        return { ok: false, queuedCount: 0, error: "VAULT_LOCKED" };
      }
      const event = validateDeadlineEvent(msg.payload);
      if (!event) {
        return { ok: false, queuedCount: 0, error: "INVALID_EVENT" };
      }
      // Content script (portal page) se aaya ho toh origin authorized hona chahiye.
      // Extension ke apne pages (popup, Expand tab) bhi "tab" hote hain, unhe yeh check nahi chahiye.
      const fromExtensionPage = Boolean(sender.url?.startsWith(api.runtime.getURL("")));
      if (sender.tab?.url && !fromExtensionPage) {
        const allowed = await api.permissions.contains({ origins: [`${event.sourceOrigin}/*`] });
        if (!allowed) {
          return { ok: false, queuedCount: 0, error: "ORIGIN_NOT_AUTHORIZED" };
        }
      }

      const data = await store.readData();
      const matchedRules = matchRulesForEvent(event, data.rules);
      const fresh: DispatchQueueItem[] = [];
      // Kuch add na ho toh popup ko wajah batani hai
      let skipped = matchedRules.length === 0 ? "NO_RULE" : undefined;

      for (const rule of matchedRules) {
        const targetSet = data.sets.find((s) => s.id === rule.targetSetId);
        if (!targetSet) continue;

        const obligation = analyzeDeadlineEvent(event, targetSet.id);
        if (!obligation) {
          return { ok: true, queuedCount: 0, skipped: "NO_DUE_DATE" };
        }
        if (!isWithinUpcomingWeek(obligation, 7)) {
          skipped = "OUTSIDE_7_DAYS";
          continue;
        }
        if (data.dedupKeys.includes(obligation.dedupKey)) {
          skipped = "ALREADY_QUEUED";
          continue;
        }

        const chatCheck = await checkChatOnWhatsApp(targetSet.name);
        const dispatchMode = dispatchModeFor(targetSet);

        // Group diff check agar group capture available hai
        let observedMembers: RecipientMember[] | null = null;
        if (targetSet.sourceGroupName) {
          const tab = await findWhatsAppTab();
          if (tab !== "CHOOSE" && tab?.id) {
            try {
              const cap = (await api.tabs.sendMessage(tab.id, { type: "CAPTURE_OPEN_GROUP" })) as {
                ok?: boolean;
                groupName?: string;
                members?: RecipientMember[];
              };
              if (cap?.ok && cap.groupName === targetSet.sourceGroupName && cap.members) {
                observedMembers = cap.members;
              }
            } catch {
              // Group Info open nahi hai -> UNVERIFIED
            }
          }
        }

        const setDiff = computeSetDiff(targetSet.members, observedMembers);
        const item: DispatchQueueItem = {
          id: `q-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          dedupKey: obligation.dedupKey,
          obligation,
          targetSetId: targetSet.id,
          targetSetName: targetSet.name,
          dispatchMode,
          broadcastExists: chatCheck.exists,
          setDiff,
          recipients: targetSet.members,
          messageText: renderReminderMessage(rule.messageTemplate, obligation),
          // Rule kuch bhi kahe, har send user approval se hi hota hai
          status: "PENDING_APPROVAL",
          createdAt: Date.now(),
          updatedAt: Date.now(),
        };

        fresh.push(item);
      }

      // Chat checks ke beech data badal sakta hai, isliye dedup update ke andar dobara check
      const added = await store.update((latest) => {
        const accepted = fresh.filter((item) => !latest.dedupKeys.includes(item.dedupKey));
        for (const item of accepted) {
          latest.dedupKeys.push(item.dedupKey);
          latest.queue.unshift(item);
          latest.audit.push({
            id: `aud-${Date.now()}`,
            timestamp: Date.now(),
            action: "DEADLINE_QUEUED",
            detail: `${item.obligation.category} (${item.obligation.dueDateIso}) -> ${item.targetSetName}`,
          });
        }
        return { accepted, pending: latest.queue.filter((q) => q.status === "PENDING_APPROVAL").length };
      });
      await updateBadge(added.pending);
      return { ok: true, queuedCount: added.accepted.length, ...(added.accepted.length ? {} : { skipped }) };
    }

    case "APPROVE_QUEUE_ITEM": {
      const p = msg.payload as { id?: unknown } | undefined;
      if (!isNonEmptyString(p?.id, 128)) return { ok: false, error: "Invalid ID" };
      // Popup ko turant jawab; send FIFO line mein background mein chalta hai
      void dispatcher.approve(p.id).catch(reportError);
      return { ok: true };
    }

    case "TEST_QUEUE_ITEM": {
      const p = msg.payload as { id?: unknown } | undefined;
      if (!isNonEmptyString(p?.id, 128)) return { status: "TEST_FAILED", errorCode: "INVALID_ID" };
      return dispatcher.dryRun(p.id);
    }

    case "REJECT_QUEUE_ITEM": {
      const p = msg.payload as { id?: unknown } | undefined;
      if (!isNonEmptyString(p?.id, 128)) return { ok: false };
      const pending = await store.update((data) => {
        for (const value of data.queue.filter((x) => x.id === p.id)) trashIt(data, { kind: "reminder", value });
        data.queue = data.queue.filter((q) => q.id !== p.id);
        return data.queue.filter((q) => q.status === "PENDING_APPROVAL").length;
      });
      await updateBadge(pending);
      return { ok: true };
    }

    default: {
      const handled = (await tabHandlers(msg.type, msg.payload)) ?? (await handleExtra(msg.type, msg.payload, store, dispatcher));
      return handled ?? { ok: false, error: "UNKNOWN_MESSAGE_TYPE" };
    }
  }
}

// Worker beech mein band hua tha toh atke hue items yahan sambhalte hain
recoverQueue();

api.runtime.onMessage.addListener((message, sender, sendResponse) => {
  const envelope = (message ?? {}) as { type?: unknown; trace?: unknown };
  const trace = isTraceId(envelope.trace) ? envelope.trace : newTraceId();
  const type = typeof envelope.type === "string" ? envelope.type.slice(0, 40) : "UNKNOWN";
  span({ trace, file: "background/index.ts", fn: `handle:${type}`, touched: ["storage"] }, () =>
    handleMessage(message, sender)
  )
    .then(sendResponse)
    .catch((err) => {
      sendResponse({ ok: false, error: err instanceof Error ? err.message : "Internal error" });
    });
  return true;
});
