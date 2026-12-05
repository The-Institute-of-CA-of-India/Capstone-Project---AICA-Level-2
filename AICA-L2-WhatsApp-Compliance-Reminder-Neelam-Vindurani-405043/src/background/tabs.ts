import { getBrowserApi } from "../shared/browser";
import { isNonEmptyString } from "../shared/schemas";
import { createConnector } from "./connect";

/**
 * @fileoverview WhatsApp tab chunna. Kai tabs hon toh khud nahi chunte; user ki choice
 * sirf session mein rehti hai. Popup ke chat lookups bhi yahin se chune hue tab ko jaate hain.
 */

const api = getBrowserApi();
const KEY_TAB = "wcr_wa_tab";
const WA_URL = "https://web.whatsapp.com/";

const connect = createConnector({
  ping: async (tabId) => {
    if (!(await api.tabs.sendMessage(tabId, { type: "WA_STATE" }))) throw new Error("NO_REPLY");
  },
  inject: (tabId) => api.scripting.executeScript({ target: { tabId }, files: ["whatsapp.js"] }),
});

/** Chuna hua tab lautata hai aur pehle uska connection pakka karta hai. */
export async function findWhatsAppTab(): Promise<chrome.tabs.Tab | "CHOOSE" | null> {
  const tabs = await api.tabs.query({ url: `${WA_URL}*` });
  const chosen = (await api.storage.session.get([KEY_TAB]))[KEY_TAB] as number | undefined;
  const tab = tabs.find((t) => t.id === chosen) ?? (tabs.length > 1 ? "CHOOSE" : (tabs[0] ?? null));
  // Connect na ho paye tab bhi tab lautate hain; aage ka call saaf error dega
  if (tab && tab !== "CHOOSE" && tab.id !== undefined) await connect(tab.id);
  return tab;
}

async function useTab(id: number): Promise<void> {
  await api.storage.session.set({ [KEY_TAB]: id });
  const tab = await api.tabs.update(id, { active: true });
  const chrome_ = globalThis as unknown as { browser?: typeof chrome; chrome?: typeof chrome };
  const windows = (chrome_.browser ?? chrome_.chrome)?.windows;
  if (tab?.windowId !== undefined) await windows?.update(tab.windowId, { focused: true });
}

const FORWARD = new Set(["WA_STATE", "WA_PEEK", "WA_CANDIDATES", "WA_OPEN_CANDIDATE"]);

/** Tab wale actions; null matlab yeh message yahan ka nahi. */
export async function tabHandlers(type: string | undefined, payload: unknown): Promise<unknown> {
  const p = (payload ?? {}) as { id?: unknown; chatName?: unknown; index?: unknown };

  if (type === "WA_TABS") {
    const tabs = await api.tabs.query({ url: `${WA_URL}*` });
    const found = await findWhatsAppTab();
    return {
      ok: true,
      chosen: found === "CHOOSE" ? null : (found?.id ?? null),
      tabs: tabs.map((t) => ({ id: t.id, windowId: t.windowId, title: (t.title ?? "WhatsApp").slice(0, 60), active: t.active })),
    };
  }
  if (type === "WA_USE_TAB") {
    if (typeof p.id !== "number") return { ok: false, error: "Invalid tab" };
    await useTab(p.id);
    return { ok: true };
  }
  if (type === "WA_NEW_TAB") {
    const tab = await api.tabs.create({ url: WA_URL, active: true });
    if (tab.id !== undefined) await useTab(tab.id);
    return { ok: true };
  }
  if (type && FORWARD.has(type)) {
    const tab = await findWhatsAppTab();
    if (tab === "CHOOSE") return { ok: false, error: "CHOOSE_TAB" };
    if (!tab?.id) return { ok: false, error: "WHATSAPP_TAB_NOT_OPEN" };
    const forward = {
      ...(isNonEmptyString(p.chatName, 120) ? { chatName: p.chatName } : {}),
      ...(typeof p.index === "number" ? { index: p.index } : {}),
    };
    try {
      return { ok: true, ...((await api.tabs.sendMessage(tab.id, { type, payload: forward })) as object) };
    } catch {
      return { ok: false, error: "RELOAD_WHATSAPP_TAB" };
    }
  }
  return null;
}
