/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** Test harness ke UI helpers: journey aur screenshot tour dono live renderer ko inhi se chalate hain. */
import type { BrowserWindow } from "electron";

export const WAIT_POLL_MS = 100;
const WAIT_TIMEOUT_MS = 4_000;

export const pause = (ms: number): Promise<void> => new Promise((done) => setTimeout(done, ms));

export async function evaluate<T>(window: BrowserWindow, expression: string): Promise<T> {
  return (await window.webContents.executeJavaScript(expression, true)) as T;
}

/** Fixed sleep ki jagah actual UI state ka intezar — slow machine par bhi fail nahi hota. */
export async function waitFor(
  window: BrowserWindow,
  expression: string,
  label: string,
  timeoutMs: number = WAIT_TIMEOUT_MS,
): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await evaluate<boolean>(window, expression)) return;
    await pause(WAIT_POLL_MS);
  }
  throw new Error(`ui: timed out waiting for ${label}`);
}

export async function waitForTitle(window: BrowserWindow, title: string): Promise<void> {
  const includes = `document.querySelector('.context')?.innerText.includes(${JSON.stringify(title)}) ?? false`;
  await waitFor(window, includes, `screen ${title}`);
}

export function pressKey(window: BrowserWindow, key: string): Promise<unknown> {
  return evaluate(window, `window.dispatchEvent(new KeyboardEvent('keydown', { key: ${JSON.stringify(key)} }))`);
}

export function click(window: BrowserWindow, selector: string): Promise<unknown> {
  return evaluate(window, `document.querySelector(${JSON.stringify(selector)}).click()`);
}

/** React controlled input: native setter ke bina value state tak nahi pahunchti. */
export function setValue(window: BrowserWindow, selector: string, value: string): Promise<unknown> {
  return evaluate(
    window,
    `(() => {
      const node = document.querySelector(${JSON.stringify(selector)});
      const proto = Object.getPrototypeOf(node);
      Object.getOwnPropertyDescriptor(proto, 'value').set.call(node, ${JSON.stringify(value)});
      node.dispatchEvent(new Event(node.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
    })()`,
  );
}

/** Gateway se shuru karke menu item ya "Display More Reports" popover item kholta hai. */
export async function openFromGateway(window: BrowserWindow, target: { menu: string } | { popover: string }): Promise<void> {
  await pressKey(window, "Escape");
  await waitFor(window, "document.querySelector('.menu-item') !== null", "Gateway menu");
  if ("menu" in target) {
    await evaluate(window, clickItem(".menu-item", target.menu));
    return;
  }
  await evaluate(window, clickItem(".menu-item", "Display More Reports"));
  await waitFor(window, "document.querySelector('.popover-item') !== null", "reports overlay");
  await evaluate(window, clickItem(".popover-item", target.popover));
}

export function clickItem(selector: string, label: string): string {
  return `(() => {
    const item = [...document.querySelectorAll(${JSON.stringify(selector)})]
      .find((node) => node.textContent.trim() === ${JSON.stringify(label)});
    if (!item) throw new Error('item not found: ${label}');
    if (item.disabled) throw new Error('item disabled: ${label}');
    item.click();
    return true;
  })()`;
}
