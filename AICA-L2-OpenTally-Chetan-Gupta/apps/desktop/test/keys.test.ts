/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { describe, expect, it } from "vitest";
import { isAltKey, isCompanyMenu, isFocusSearch, isFunctionKey, isKey } from "../renderer/keys.js";

/** KeyboardEvent bina DOM ke: matcher sirf fields padhta hai. */
function press(init: Partial<KeyboardEvent>): KeyboardEvent {
  return { altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, key: "", ...init } as KeyboardEvent;
}

describe("shell key matchers", () => {
  it("matches Alt+F only when Alt is the sole accelerator", () => {
    expect(isFocusSearch(press({ altKey: true, key: "f" }))).toBe(true);
    expect(isFocusSearch(press({ altKey: true, key: "F" }))).toBe(true);
    expect(isFocusSearch(press({ altKey: false, key: "f" }))).toBe(false);
    expect(isFocusSearch(press({ altKey: true, ctrlKey: true, key: "f" }))).toBe(false);
    expect(isFocusSearch(press({ altKey: true, metaKey: true, key: "f" }))).toBe(false);
    expect(isFocusSearch(press({ altKey: true, key: "g" }))).toBe(false);
  });

  it("opens the company menu with Alt+C and Alt+F3, not with plain keys", () => {
    expect(isCompanyMenu(press({ altKey: true, key: "c" }))).toBe(true);
    expect(isCompanyMenu(press({ altKey: true, key: "F3" }))).toBe(true);
    expect(isCompanyMenu(press({ altKey: true, shiftKey: true, key: "F3" }))).toBe(true);
    expect(isCompanyMenu(press({ key: "c" }))).toBe(false);
    expect(isCompanyMenu(press({ key: "F3" }))).toBe(false);
    expect(isCompanyMenu(press({ altKey: true, ctrlKey: true, key: "c" }))).toBe(false);
  });

  it("keeps plain single-key and function-key triggers modifier-free", () => {
    expect(isKey(press({ key: "q" }), "q")).toBe(true);
    expect(isKey(press({ altKey: true, key: "q" }), "q")).toBe(false);
    expect(isKey(press({ ctrlKey: true, key: "q" }), "q")).toBe(false);

    expect(isFunctionKey(press({ key: "F3" }), "F3")).toBe(true);
    expect(isFunctionKey(press({ altKey: true, key: "F3" }), "F3")).toBe(false);
    expect(isFunctionKey(press({ key: "F4" }), "F3")).toBe(false);
    expect(isFunctionKey(press({ key: "F1" }), "F1")).toBe(true);
  });

  it("treats Alt as the documented generic accelerator", () => {
    expect(isAltKey(press({ altKey: true, key: "x" }), "x")).toBe(true);
    expect(isAltKey(press({ altKey: true, ctrlKey: true, key: "x" }), "x")).toBe(false);
  });
});
