// @vitest-environment jsdom
import { readFileSync, readdirSync } from "node:fs";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { wireExtras } from "../src/popup/extras";

// Asli popup.html par asli wiring; sirf background ka jawab test fixture hai
const html = readFileSync("src/popup/popup.html", "utf8");
const parsed = new DOMParser().parseFromString(html, "text/html");
parsed.querySelectorAll("script").forEach((s) => s.remove());

describe("popup wiring", () => {
  beforeEach(() => {
    document.body.replaceChildren(...[...parsed.body.children].map((c) => document.importNode(c, true)));
  });

  it("Prepare message asks first, then queues the quick message", async () => {
    const send = vi.fn(async () => ({ ok: true }));
    const ctx = { send, notify: vi.fn(), refresh: vi.fn(async () => {}), openUrl: vi.fn(), attempt: (run: () => Promise<unknown>) => void run() };
    wireExtras(ctx as unknown as Parameters<typeof wireExtras>[0], () => {});
    (document.getElementById("quick-to") as HTMLInputElement).value = "Asha, Ravi";
    (document.getElementById("quick-text") as HTMLTextAreaElement).value = "Please share data";
    document.getElementById("quick-btn")!.click();
    expect(send).not.toHaveBeenCalled();
    [...document.querySelectorAll("dialog button")].find((b) => b.textContent === "Prepare")!.dispatchEvent(new MouseEvent("click"));
    await Promise.resolve();
    expect(send).toHaveBeenCalledWith("QUICK_MESSAGE", { names: ["Asha", "Ravi"], messageText: "Please share data", group: false });
  });

  it("every button in popup.html is referenced by popup code", () => {
    const code = readdirSync("src/popup")
      .filter((f) => f.endsWith(".ts"))
      .map((f) => readFileSync(`src/popup/${f}`, "utf8"))
      .join("\n");
    const ids = [...html.matchAll(/<button\b[^>]*\bid="([\w-]+)"/g)].map((m) => m[1]!);
    expect(ids.length).toBeGreaterThan(5);
    expect(ids.filter((id) => !code.includes(`"${id}"`))).toEqual([]);
  });
});
