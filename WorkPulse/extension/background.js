// WorkPulse Companion — shares only the active tab's hostname with the local WorkPulse app.
const DEFAULTS = { port: 47811, token: "" };
let lastSent = { domain: null, ts: 0 };
let lastWarned = null;

async function cfg() {
  return Object.assign({}, DEFAULTS, await chrome.storage.local.get(["port", "token"]));
}

function hostnameOf(url) {
  try {
    const u = new URL(url);
    if (!["http:", "https:"].includes(u.protocol)) return null;   // skip chrome://, file:// etc.
    return u.hostname.replace(/^www\./, "");
  } catch { return null; }
}

async function report() {
  const { port, token } = await cfg();
  if (!token) return;
  let domain = null, incognito = false;
  try {
    const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    if (tab) { incognito = tab.incognito; domain = incognito ? null : hostnameOf(tab.url || ""); }
  } catch { /* no window focused */ }
  const now = Date.now();
  if (domain === lastSent.domain && now - lastSent.ts < 10000) return;
  lastSent = { domain, ts: now };
  try {
    const r = await fetch(`http://127.0.0.1:${port}/v1/tab`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-WorkPulse-Token": token },
      body: JSON.stringify({ domain, incognito, browser: navigator.userAgent.includes("Edg/") ? "edge" : "chrome" })
    });
    const reply = await r.json();
    // Focus guard: WorkPulse says this site is a distraction during an active focus session
    if (reply.warn && domain && domain !== lastWarned) {
      lastWarned = domain;
      chrome.notifications.create({ type: "basic", iconUrl: "icon128.png", title: "WorkPulse focus guard",
        message: reply.message || `${domain} is a distraction during your focus session.`, priority: 2 });
    }
    if (!reply.warn) lastWarned = null;
  } catch { /* WorkPulse not running — ignore */ }
}

chrome.tabs.onActivated.addListener(report);
chrome.tabs.onUpdated.addListener((_id, info, tab) => { if (info.url && tab.active) report(); });
chrome.windows.onFocusChanged.addListener(report);
chrome.alarms.create("wp-heartbeat", { periodInMinutes: 0.25 });
chrome.alarms.onAlarm.addListener(a => { if (a.name === "wp-heartbeat") { lastSent.ts = 0; report(); } });
