// Clicking the toolbar icon opens the MAA GSTR Extractor side panel (docked inside the browser window).
// A side panel is used instead of a pop-up because a pop-up closes as soon as you click elsewhere
// (for example to type the GST captcha), which would stop a running download.
chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
});
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
