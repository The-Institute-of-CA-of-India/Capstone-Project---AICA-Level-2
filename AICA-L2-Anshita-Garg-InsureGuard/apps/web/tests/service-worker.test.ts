import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import manifest from "@/app/manifest";

// public/sw.js run in a fake service worker scope.
const here = path.dirname(fileURLToPath(import.meta.url));
const SOURCE = readFileSync(path.resolve(here, "../public/sw.js"), "utf8");
const ORIGIN = "https://insureguard.example";

function loadWorker(network: "online" | "offline") {
  const listeners: Record<string, (e: unknown) => void> = {};
  const store = new Map<string, Response>();
  const fetched: string[] = [];
  const caches = {
    open: async () => ({
      addAll: async (urls: string[]) => urls.forEach((u) => store.set(u, new Response(`cached ${u}`))),
    }),
    keys: async () => ["insureguard-v0-old", "insureguard-v1"],
    delete: async () => true,
    match: async (req: string | Request) => store.get(typeof req === "string" ? req : new URL(req.url).pathname)?.clone(),
  };
  const fetchFn = async (req: Request) => {
    fetched.push(req.url);
    if (network === "offline") throw new TypeError("Failed to fetch");
    return new Response(`live ${new URL(req.url).pathname}`);
  };
  const self = {
    location: { origin: ORIGIN },
    addEventListener: (type: string, fn: (e: unknown) => void) => (listeners[type] = fn),
    skipWaiting: async () => undefined,
    clients: { claim: async () => undefined },
  };
  new Function("self", "caches", "fetch", SOURCE)(self, caches, fetchFn);

  async function install() {
    let done: Promise<unknown> = Promise.resolve();
    listeners.install({ waitUntil: (p: Promise<unknown>) => (done = p) });
    await done;
  }
  /** Returns the response the worker gives, or null when it leaves the request to the browser. */
  async function request(url: string, init: { mode?: string; method?: string } = {}) {
    let responded: Promise<Response> | null = null;
    const req = { url: new URL(url, ORIGIN).href, method: init.method ?? "GET", mode: init.mode ?? "cors" } as unknown as Request;
    listeners.fetch({ request: req, respondWith: (p: Promise<Response>) => (responded = p) });
    return responded ? await (responded as Promise<Response>) : null;
  }
  return { install, request, fetched, store };
}

describe("service worker (public/sw.js)", () => {
  it("caches only the offline page and the icons", async () => {
    const w = loadWorker("online");
    await w.install();
    expect(Array.from(w.store.keys())).toEqual(["/offline.html", "/icons/icon-192.png", "/icons/icon-512.png"]);
  });

  it("loads pages from the network when online", async () => {
    const w = loadWorker("online");
    await w.install();
    expect(await (await w.request("/claims", { mode: "navigate" }))!.text()).toBe("live /claims");
  });

  it("shows the offline page when a page cannot be loaded", async () => {
    const w = loadWorker("offline");
    await w.install();
    expect(await (await w.request("/claims", { mode: "navigate" }))!.text()).toBe("cached /offline.html");
  });

  it("never handles data, API calls, posts or other sites", async () => {
    const w = loadWorker("online");
    await w.install();
    expect(await w.request("/api/assistant", { method: "POST" })).toBeNull();
    expect(await w.request("/claims/export")).toBeNull();
    expect(await w.request("/_next/static/chunks/app.js")).toBeNull();
    expect(await w.request("https://ai-api.example.com/health")).toBeNull();
    expect(w.fetched).toEqual([]);
  });
});

describe("web app manifest (app/manifest.ts)", () => {
  const m = manifest();
  it("has what browsers need to install the app", () => {
    expect(m.name).toContain("InsureGuard");
    expect(m.short_name).toBe("InsureGuard");
    expect(m.start_url).toBe("/dashboard");
    expect(m.display).toBe("standalone");
    expect(m.icons?.some((i) => i.sizes === "192x192")).toBe(true);
    expect(m.icons?.some((i) => i.sizes === "512x512" && i.purpose === "any")).toBe(true);
    expect(m.icons?.some((i) => i.purpose === "maskable")).toBe(true);
  });
});
