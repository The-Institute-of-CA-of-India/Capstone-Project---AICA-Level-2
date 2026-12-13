/* Keeps the toolbar badge showing the number of overdue + due-soon returns. */
importScripts("tracker-core.js");

async function refreshBadge() {
  try {
    const data = await TC.load();
    const c = TC.counts(data);
    const n = c.overdue + c.unverified + c.soon;
    await chrome.action.setBadgeText({ text: n ? String(n > 999 ? "999+" : n) : "" });
    await chrome.action.setBadgeBackgroundColor({ color: c.overdue ? "#B3261E" : "#F2A900" });
    await chrome.action.setTitle({ title: `GST Practice Helper — ${c.overdue} overdue, ${c.unverified} not checked, ${c.soon} due soon` });
  } catch (e) {
    /* ignore */
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("badge", { periodInMinutes: 60 });
  refreshBadge();
});
chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create("badge", { periodInMinutes: 60 });
  refreshBadge();
});
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "badge") refreshBadge(); });
chrome.storage.onChanged.addListener((ch, area) => {
  if (area === "local" && (ch.clients || ch.status || ch.overrides || ch.settings)) refreshBadge();
});
