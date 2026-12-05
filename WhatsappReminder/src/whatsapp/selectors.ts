/**
 * @fileoverview Centralized WhatsApp Web DOM selectors (fallback-ordered).
 * WhatsApp DOM badalne par sirf is ek file ko update karna padta hai.
 */

export const WA_SELECTORS = {
  chatListRoot: ["#pane-side", '[data-testid="chat-list"]'],
  searchInput: [
    '#side input[data-tab="3"]',
    'input[data-testid="chat-list-search"]',
    '[data-testid="chat-list-search"][contenteditable="true"]',
    '#side [contenteditable="true"][data-tab="3"]',
    '#side input[type="text"]',
    '#side [role="textbox"]',
  ],
  /** Login (QR) screen ke nishaan */
  loginScreen: ['canvas[aria-label*="Scan" i]', '[data-testid="qrcode"]', '[data-testid="link-device-qrcode"]', "div[data-ref] canvas"],
  chatRow: ['#side [data-testid="cell-frame-container"]', "#pane-side span[title]"],
  rowTitle: '[data-testid="cell-frame-title"]',
  mainPanel: ["#main"],
  chatTitle: '#main header [data-testid="conversation-info-header-chat-title"]',
  youLabel: '#main header [data-testid="you-label"]',
  chatSubtitle: '[data-testid="chat-subtitle"]',
  /** chatTitle na mile tab ke fallbacks */
  mainHeaderTitle: ['#main header span[title]', '#main header [dir="auto"]'],
  composerInput: [
    '#main footer [contenteditable="true"][data-tab="10"]',
    '#main footer [role="textbox"][contenteditable="true"]',
  ],
  sendButton: [
    '#main footer button[data-testid="send"]',
    '#main footer button[aria-label*="Send" i]',
    '#main footer span[data-icon="send"]',
  ],
  /** Sirf group wala body; contact info panel is se match nahi hota */
  groupInfoDrawer: [
    '[data-testid="group-info-drawer-body"]',
    '[data-testid="group-info-drawer"]',
    'div[data-animate-drawer-right="true"]',
  ],
  groupMemberCount: '[data-testid="group-info-top-card-subtitle"] button',
} as const;
