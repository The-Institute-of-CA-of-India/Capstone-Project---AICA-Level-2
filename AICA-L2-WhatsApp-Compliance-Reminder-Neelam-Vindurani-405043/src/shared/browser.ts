/**
 * @fileoverview Cross-browser WebExtension API shim (Chrome + Firefox MV3).
 * Firefox mein `browser.*` promises natively milte hain, Chrome mein `chrome.*`
 * (MV3 mein promise-based hai). Yeh shim dono ko ek uniform interface deta hai.
 */

export interface BrowserApi {
  runtime: typeof chrome.runtime;
  storage: typeof chrome.storage;
  alarms: typeof chrome.alarms;
  idle: typeof chrome.idle;
  notifications: typeof chrome.notifications;
  permissions: typeof chrome.permissions;
  tabs: typeof chrome.tabs;
  scripting: typeof chrome.scripting;
  action: typeof chrome.action;
}

export function getBrowserApi(): BrowserApi {
  const g = globalThis as unknown as { browser?: BrowserApi; chrome?: BrowserApi };
  const api = g.browser ?? g.chrome;
  if (!api) {
    throw new Error("WebExtension API unavailable in current environment.");
  }
  return api;
}
