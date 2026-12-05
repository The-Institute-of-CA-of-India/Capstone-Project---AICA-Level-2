/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Tally-style shell keys. Sirf woh keys jo humne khud implement ki hain; jo screens nahi hain unki
 * keys registered nahi (guessed parity nahi). Alt+F12 (filter) isliye nahi hai kyunki filter UI
 * maujood nahi — claim bhi nahi karte.
 */

/** Alt + key, bina Ctrl/Meta. Shift allowed hai (Tally Alt+F3 par shift ka role nahi). */
export function isAltKey(event: KeyboardEvent, key: string): boolean {
  return event.altKey && !event.ctrlKey && !event.metaKey && event.key.toLowerCase() === key.toLowerCase();
}

/** Alt+F: global find box par focus. */
export function isFocusSearch(event: KeyboardEvent): boolean {
  return isAltKey(event, "f");
}

/** Alt+C ya Alt+F3: company menu (create/open/shut). */
export function isCompanyMenu(event: KeyboardEvent): boolean {
  return isAltKey(event, "c") || isAltKey(event, "F3");
}

export function isEscape(event: KeyboardEvent): boolean {
  return event.key === "Escape";
}

/** Navbar/rail single-letter triggers: modifier ke bina hi. */
export function isKey(event: KeyboardEvent, key: string): boolean {
  return !event.altKey && !event.ctrlKey && !event.metaKey && event.key.toLowerCase() === key;
}

export function isFunctionKey(event: KeyboardEvent, key: "F1" | "F2" | "F3" | "F12"): boolean {
  return !event.altKey && !event.ctrlKey && !event.metaKey && event.key === key;
}
